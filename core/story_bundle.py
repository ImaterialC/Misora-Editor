"""Strict ADV TextAsset selection and round-trip validation."""
from __future__ import annotations

from contextlib import nullcontext, redirect_stdout
from dataclasses import dataclass
import hashlib
import io
import os
from pathlib import Path
import stat
import threading
from typing import Any, List, Optional, Tuple, Union

from . import bundle_io, story_resilience as _resilience
from .story_ast import StoryDocument
from .story_files import (
    StoryError, StoryIOError, StoryValidationError,
    assert_no_reparse_in_path, normalize_cli_absolute_path,
)


class NoTextAssetError(StoryValidationError):
    """An enumerated ADV inventory contains no TextAssets."""


@dataclass(frozen=True)
class LoadedBundleStory:
    """In-memory handle to a strictly validated story TextAsset inside a loaded UnityPy env."""

    doc: StoryDocument
    env: Any
    text_asset_obj: Any
    asset_name: str
    asset_path_id: str
    raw_script_bytes: bytes
    raw_script_sha256: str
    fingerprint: bundle_io.FileFingerprint


def _read_bundle_bytes_with_fingerprint(path: Path) -> Tuple[bytes, bundle_io.FileFingerprint]:
    """Single-FD zero-TOCTOU read of a non-reparse regular bundle file."""
    target = assert_no_reparse_in_path(path, must_exist=True)
    if not stat.S_ISREG(target.lstat().st_mode):
        raise StoryValidationError(f"Bundle path '{target}' is not a regular file.")
    open_flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    if nofollow:
        open_flags |= nofollow

    for _attempt in range(2):
        try:
            fd = os.open(str(target), open_flags)
        except OSError as exc:
            raise StoryIOError(f"Failed to open bundle '{target}': {exc}") from exc
        try:
            with os.fdopen(fd, "rb", closefd=True) as fh:
                st_before = os.fstat(fh.fileno())
                if not stat.S_ISREG(st_before.st_mode):
                    raise StoryValidationError(f"Bundle path '{target}' is not a regular file.")
                if st_before.st_size > _resilience.MAX_BUNDLE_BYTES:
                    raise StoryValidationError(
                        f"Bundle '{target.name}' exceeds {_resilience.MAX_BUNDLE_BYTES // (1024 * 1024)} MiB safety limit."
                    )
                buf = fh.read()
                st_after = os.fstat(fh.fileno())
        except StoryError:
            raise
        except OSError as exc:
            raise StoryIOError(f"Failed to read bundle '{target}': {exc}") from exc

        if (
            (st_before.st_size, st_before.st_mtime_ns) == (st_after.st_size, st_after.st_mtime_ns)
            and len(buf) == st_after.st_size
        ):
            fp = bundle_io.FileFingerprint(
                size=len(buf),
                mtime_ns=st_after.st_mtime_ns,
                sha256=hashlib.sha256(buf).hexdigest(),
            )
            return buf, fp

    raise StoryIOError(f"Bundle '{target.name}' was modified concurrently while reading.")


def _format_text_asset_inventory(items: List[Tuple[Optional[str], str, bool, Any]]) -> str:
    formatted = []
    for name, pid_str, readable, _obj in items:
        label = repr(name) if readable else "<unreadable>"
        formatted.append(f"({label}, path_id={pid_str})")
    return ", ".join(formatted)


def open_bundle_story(
    path: Union[str, Path],
    *,
    sid: Optional[str] = None,
    asset_name: Optional[str] = None,
    verify_roundtrip: bool = True,
) -> LoadedBundleStory:
    """Open a `.unity3d` bundle via lazy UnityPy and strictly validate its `TextAsset` inventory.

    Caller MUST call `core.bundle_io.dispose_unity_env(loaded.env)` in a `finally:` block.

    Guarantees:
    - Routes UnityPy loading through `bundle_io.get_unitypy()`.
    - Counts ALL `TextAsset` objects in `env.objects`, including unreadable ones.
    - Requires unique non-bool integral `path_id` across all `TextAsset` objects; serializes as
      canonical signed decimal string.
    - Without an explicit binding, use the SID only to disambiguate multiple assets.
    - When `asset_name` is given: requires an exact unique readable `m_Name == asset_name` match
      (rejecting duplicate `m_Name`s and unreadable `TextAsset`s).
    - Verifies `extract_raw_story_bytes(selected) == doc.to_binary()` when `verify_roundtrip=True`.
    """
    bundle_path = normalize_cli_absolute_path(path, allow_relative=True, must_exist=True, field_name="bundle_path")
    raw_bundle_bytes, fp = _read_bundle_bytes_with_fingerprint(bundle_path)
    return load_story_bytes(bundle_path, raw_bundle_bytes, fp, sid=sid, asset_name=asset_name,
                            verify_roundtrip=verify_roundtrip)


def load_story_bytes(bundle_path, raw_bundle_bytes, fp, *, sid=None, asset_name=None,
                     verify_roundtrip=True, require_unityfs=False) -> LoadedBundleStory:
    """Parse the same immutable bytes used for hashing, including on an empty inventory."""
    try:
        unity = bundle_io.get_unitypy()
        # UnityPy prints the same parse error it raises. Only suppress stdout on the
        # main thread because redirect_stdout mutates process-global sys.stdout.
        use_redirect = sid is not None and threading.current_thread() is threading.main_thread()
        with redirect_stdout(io.StringIO()) if use_redirect else nullcontext():
            env = unity.load(raw_bundle_bytes)
    except bundle_io.BundleIOError as exc:
        raise StoryIOError(str(exc)) from exc
    except Exception as exc:
        raise StoryIOError(f"Failed to open Unity3D bundle '{bundle_path.name}': {exc}") from exc

    try:
        if require_unityfs:
            container = getattr(env, "file", None)
            if getattr(container, "signature", None) != "UnityFS":
                raise StoryValidationError("UnityPy did not open a UnityFS container")
            # UnityPy may expose an unrecognized serialized CAB as an opaque reader.
            for name, member in container.files.items():
                if getattr(member, "is_dependency", False):
                    raise StoryValidationError("Incomplete UnityFS object inventory")
                if not hasattr(member, "objects") and not name.endswith((".resS", ".resource")):
                    raise StoryValidationError("Unreadable UnityFS member")
        text_assets: List[Tuple[Optional[str], str, bool, Any]] = []
        seen_path_ids: set[int] = set()

        for obj in env.objects:
            obj_type = getattr(obj, "type", None)
            if require_unityfs and not getattr(obj_type, "name", None):
                raise StoryValidationError("Unreadable UnityFS object type")
            if getattr(obj_type, "name", None) != "TextAsset":
                continue

            raw_pid = getattr(obj, "path_id", None)
            if isinstance(raw_pid, bool) or not isinstance(raw_pid, int):
                raise StoryValidationError(
                    f"Bundle '{bundle_path.name}' contains a TextAsset with non-integral path_id {raw_pid!r}."
                )
            if raw_pid in seen_path_ids:
                raise StoryValidationError(
                    f"Bundle '{bundle_path.name}' contains duplicate TextAsset path_id {raw_pid}."
                )
            seen_path_ids.add(raw_pid)
            pid_str = str(raw_pid)

            try:
                data = obj.read()
                nm = getattr(data, "m_Name", "")
                nm_str = "" if nm is None else str(nm)
                text_assets.append((nm_str, pid_str, True, obj))
            except Exception:
                text_assets.append((None, pid_str, False, obj))

        if not text_assets:
            raise NoTextAssetError(f"No TextAsset found inside bundle '{bundle_path.name}'.")

        unreadable = [item for item in text_assets if not item[2]]
        if unreadable:
            inv = _format_text_asset_inventory(text_assets)
            raise StoryValidationError(
                f"Bundle '{bundle_path.name}' contains {len(unreadable)} unreadable TextAsset(s); "
                f"inventory: [{inv}]."
            )

        if asset_name is None and len(text_assets) > 1 and sid is not None:
            asset_name = f"storydata_{sid}"
        if asset_name is None:
            if len(text_assets) != 1:
                inv = _format_text_asset_inventory(text_assets)
                raise StoryValidationError(
                    f"Bundle '{bundle_path.name}' contains {len(text_assets)} TextAssets; "
                    f"refusing ambiguous selection (pass asset_name NAME). Inventory: [{inv}]."
                )
            sel_name, sel_pid_str, _ok, sel_obj = text_assets[0]
        else:
            matches = [item for item in text_assets if item[0] == asset_name]
            if len(matches) != 1:
                inv = _format_text_asset_inventory(text_assets)
                if not matches:
                    raise StoryValidationError(
                        f"Bundle '{bundle_path.name}' has no TextAsset matching asset_name {asset_name!r}. "
                        f"Inventory: [{inv}]."
                    )
                raise StoryValidationError(
                    f"Bundle '{bundle_path.name}' has {len(matches)} duplicate TextAssets matching "
                    f"asset_name {asset_name!r}. Inventory: [{inv}]."
                )
            sel_name, sel_pid_str, _ok, sel_obj = matches[0]

        try:
            raw_script_bytes = bundle_io.extract_raw_story_bytes(sel_obj)
        except bundle_io.BundleIOError as exc:
            raise StoryValidationError(
                f"Failed to extract script bytes from TextAsset {sel_name!r} (path_id={sel_pid_str}): {exc}"
            ) from exc

        try:
            doc = StoryDocument.from_binary(raw_script_bytes)
        except ValueError as exc:
            raise StoryValidationError(
                f"Corrupted or non-story binary data in TextAsset {sel_name!r} (path_id={sel_pid_str}): {exc}"
            ) from exc

        if verify_roundtrip:
            rt_bytes = doc.to_binary()
            if rt_bytes != raw_script_bytes:
                raise StoryValidationError(
                    f"Source bundle '{bundle_path.name}' TextAsset {sel_name!r} failed binary round-trip "
                    f"verification ({len(rt_bytes)} != {len(raw_script_bytes)} bytes)."
                )

        doc._source_fingerprint = fp
        return LoadedBundleStory(
            doc=doc,
            env=env,
            text_asset_obj=sel_obj,
            asset_name=sel_name or "",
            asset_path_id=sel_pid_str,
            raw_script_bytes=raw_script_bytes,
            raw_script_sha256=hashlib.sha256(raw_script_bytes).hexdigest(),
            fingerprint=fp,
        )
    except (StoryError, ValueError):
        bundle_io.dispose_unity_env(env)
        raise
    except Exception as exc:
        bundle_io.dispose_unity_env(env)
        raise StoryIOError(f"Failed to inspect bundle '{bundle_path.name}': {exc}") from exc
