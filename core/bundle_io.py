#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.bundle_io - In-memory loading, extraction, and verified atomic saving of Unity3D bundles.
Self-contained module utilizing UnityPy for verified asset modification.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import sys
import threading
import time
import warnings
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, NamedTuple, Optional, Tuple, Union

from .story_ast import StoryDocument

# Shared UnityPy fallback for bundles whose UnityFS header engine string is "0.0.0"
# (UnityFS v8: lipsyncothers_*, storydata_movie_*, modern CDN storydata_*).
# Process-global: applied once inside get_unitypy().
DEFAULT_FALLBACK_UNITY_VERSION = "6000.0.58f2"

_unitypy: Any = None
_unitypy_lock = threading.Lock()


def get_unitypy() -> Any:
    """Lazy-load UnityPy under lock with Priconne fallback version (Rule 22)."""
    global _unitypy
    if _unitypy is None:
        with _unitypy_lock:
            if _unitypy is None:
                try:
                    import UnityPy  # type: ignore
                    UnityPy.config.FALLBACK_UNITY_VERSION = DEFAULT_FALLBACK_UNITY_VERSION
                    main = getattr(sys.modules.get("__main__"), "__spec__", None)
                    if getattr(main, "name", None) == "core.story_workflow":
                        category = getattr(UnityPy.config, "UnityVersionFallbackWarning", None)
                        if category is not None:
                            warnings.filterwarnings("ignore", category=category)
                    _unitypy = UnityPy
                except ImportError as e:
                    raise BundleIOError(
                        f"UnityPy is required to load and save Unity3D bundles: {e}"
                    ) from e
    return _unitypy


# Module-level save guard to prevent re-entrant saves
_save_lock = threading.Lock()
_is_saving = False


class BundleIOError(Exception):
    pass


class NoTextAssetBundleError(BundleIOError):
    """Raised when a readable Unity3D bundle contains no TextAsset objects.

    Callers may use this narrow subclass to fall back to a MonoBehaviour adapter
    (e.g. Elements.LipSyncOthersData) without swallowing corrupted-story errors.
    """


@contextmanager
def acquire_save_slot() -> Iterator[None]:
    """Acquire the module-wide re-entrant save guard shared by all bundle writers.

    Raises BundleIOError if another bundle save is already in progress. Always
    releases the guard in ``finally`` (mirrors save_bundle_story semantics).
    """
    global _is_saving
    with _save_lock:
        if _is_saving:
            raise BundleIOError("A bundle save operation is already in progress.")
        _is_saving = True
    try:
        yield
    finally:
        with _save_lock:
            _is_saving = False


def read_bundle_bytes_with_fingerprint(path: Union[str, Path]) -> Tuple[bytes, "FileFingerprint"]:
    """Read a bundle from a single FD with a zero-TOCTOU (size, mtime_ns, sha256) fingerprint.

    Retries once if the file changes mid-read; raises BundleIOError otherwise.
    """
    p = Path(path)
    for _attempt in range(2):
        with open(p, "rb") as fh:
            st_before = os.fstat(fh.fileno())
            buf = fh.read()
            st_after = os.fstat(fh.fileno())
        if (
            (st_before.st_size, st_before.st_mtime_ns) == (st_after.st_size, st_after.st_mtime_ns)
            and len(buf) == st_after.st_size
        ):
            return buf, FileFingerprint(
                size=len(buf),
                mtime_ns=st_after.st_mtime_ns,
                sha256=hashlib.sha256(buf).hexdigest(),
            )
    raise BundleIOError(f"Bundle '{p.name}' was modified concurrently while loading.")


def _backup_bundle(out_path: Path, backup_dir: Path) -> None:
    """Reserve the backup exclusively, even when two writers use the same timestamp."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    counter = 0
    while True:
        suffix = f"_{counter}" if counter else ""
        candidate = backup_dir / f"{out_path.stem}.bak_{stamp}{suffix}{out_path.suffix}"
        counter += 1
        if candidate.exists():
            continue
        try:
            backup = candidate.open("xb")
        except FileExistsError:
            continue
        break

    try:
        with backup, out_path.open("rb") as source:
            shutil.copyfileobj(source, backup)
        shutil.copystat(out_path, candidate)
    except Exception:
        candidate.unlink(missing_ok=True)
        raise


def _rollback_error(env: Any, save_error: Exception, rollback_error: Exception) -> BundleIOError:
    try:
        setattr(env, "_misora_poisoned", True)
    except Exception:
        pass
    return BundleIOError(f"{save_error}; in-memory rollback failed; reload required ({rollback_error})")


def replace_file_with_retry(
    tmp_path: Path,
    out_path: Path,
    source_fingerprint: Optional[Tuple[int, int]],
) -> None:
    """Atomically os.replace tmp_path over out_path with an intra-save (mtime_ns, size)
    guard and bounded retry for Windows sharing violations."""
    for attempt in range(5):
        try:
            if source_fingerprint is not None:
                if not out_path.is_file():
                    raise BundleIOError(f"Target bundle '{out_path.name}' was deleted externally before save")
                current_stat = out_path.stat()
                if (current_stat.st_mtime_ns, current_stat.st_size) != source_fingerprint:
                    raise BundleIOError(
                        f"Source file '{out_path.name}' was modified concurrently on disk during save."
                    )
            os.replace(tmp_path, out_path)
            return
        except BundleIOError:
            raise
        except (PermissionError, OSError) as e:
            if attempt == 4:
                raise BundleIOError(
                    f"Failed to replace bundle '{out_path.name}' after 5 attempts (Windows sharing violation): {e}"
                )
            time.sleep(0.05 * (2 ** attempt))


class FileFingerprint(NamedTuple):
    """Immutable file identity combining size, mtime_ns, and lowercase SHA-256."""

    size: int
    mtime_ns: int
    sha256: str


class ExternalBundleModifiedError(BundleIOError):
    """Raised when a target .unity3d bundle on disk changed externally since load."""

    def __init__(
        self,
        message: str,
        path: Optional[Union[str, Path]] = None,
        expected_sha256: Optional[str] = None,
        actual_sha256: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.path: Optional[Path] = Path(path) if path is not None else None
        self.expected_sha256: Optional[str] = expected_sha256
        self.actual_sha256: Optional[str] = actual_sha256


def compute_file_fingerprint(path: Union[str, Path]) -> FileFingerprint:
    """Compute a single-FD stable (size, mtime_ns, sha256) fingerprint by 64 KiB streaming."""
    p = Path(path)
    for _attempt in range(2):
        with open(p, "rb") as fh:
            st_before = os.fstat(fh.fileno())
            h = hashlib.sha256()
            total_size = 0
            while True:
                chunk = fh.read(65536)
                if not chunk:
                    break
                h.update(chunk)
                total_size += len(chunk)
            st_after = os.fstat(fh.fileno())
        if (
            (st_before.st_size, st_before.st_mtime_ns) == (st_after.st_size, st_after.st_mtime_ns)
            and total_size == st_after.st_size
        ):
            return FileFingerprint(
                size=total_size,
                mtime_ns=st_after.st_mtime_ns,
                sha256=h.hexdigest(),
            )
    raise BundleIOError(f"Bundle '{p.name}' was modified while computing its fingerprint.")


def dispose_unity_env(env: Any) -> None:
    """Explicitly break circular reference cycles and release UnityPy Environment resources (S8b-2)."""
    if env is None:
        return
    try:
        if hasattr(env, "files") and isinstance(env.files, dict):
            for f in list(env.files.values()):
                try:
                    if hasattr(f, "files") and isinstance(f.files, dict):
                        for sf in list(f.files.values()):
                            if hasattr(sf, "objects") and isinstance(sf.objects, dict):
                                sf.objects.clear()
                            if hasattr(sf, "reader"):
                                sf.reader = None
                            if hasattr(sf, "environment"):
                                sf.environment = None
                            if hasattr(sf, "parent"):
                                sf.parent = None
                        f.files.clear()
                    if hasattr(f, "environment"):
                        f.environment = None
                    if hasattr(f, "parent"):
                        f.parent = None
                except Exception:
                    pass
            env.files.clear()
        if hasattr(env, "assets") and isinstance(env.assets, (list, dict)):
            if hasattr(env.assets, "clear"):
                env.assets.clear()
        if hasattr(env, "cabs") and isinstance(env.cabs, dict):
            env.cabs.clear()
        if hasattr(env, "container") and isinstance(env.container, dict):
            env.container.clear()
        if hasattr(env, "file"):
            env.file = None
    except Exception:
        pass


def _script_attr_of(asset_data: Any) -> Tuple[str, Union[str, bytes]]:
    """Determine the text/script attribute name on a TextAsset."""
    for attr in ("m_Script", "script", "text"):
        val = getattr(asset_data, attr, None)
        if val is not None:
            return attr, val
    raise BundleIOError("TextAsset has no valid script or m_Script attribute.")


def extract_raw_story_bytes(text_asset_obj: Any) -> bytes:
    """Extract binary story script bytes from a TextAsset object."""
    d = text_asset_obj.read()
    _, val = _script_attr_of(d)
    if isinstance(val, str):
        return val.encode("utf-8", "surrogateescape")
    return bytes(val)


def load_bundle_story_with_fingerprint(
    path: Union[str, Path],
) -> Tuple[StoryDocument, Any, Any, str, FileFingerprint]:
    """
    Load a .unity3d bundle file directly into memory from a single FD with zero-TOCTOU
    FileFingerprint capture.
    Returns:
        (StoryDocument, UnityPy.Environment, TextAsset_Object, asset_name, FileFingerprint)
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")

    try:
        raw_bundle_bytes, fp = read_bundle_bytes_with_fingerprint(path)
        env = get_unitypy().load(raw_bundle_bytes)
    except BundleIOError:
        raise
    except Exception as e:
        raise BundleIOError(f"Failed to open Unity3D bundle '{path.name}': {e}") from e

    try:
        seen_text_assets = 0
        read_errors: List[str] = []
        tier1: List[Tuple[Any, str]] = []
        tier2: List[Tuple[Any, str]] = []
        tier3: List[Tuple[Any, str]] = []

        for obj in env.objects:
            obj_type = getattr(obj, "type", None)
            if getattr(obj_type, "name", None) != "TextAsset":
                continue
            seen_text_assets += 1
            try:
                data = obj.read()
                nm = getattr(data, "m_Name", "") or ""
            except Exception as read_exc:
                read_errors.append(f"path_id={getattr(obj, 'path_id', '?')}: {read_exc}")
                continue
            if nm.startswith("storydata"):
                tier1.append((obj, nm))
            elif "story" in nm.lower():
                tier2.append((obj, nm))
            else:
                tier3.append((obj, nm))

        if seen_text_assets == 0:
            raise NoTextAssetBundleError(f"No TextAsset found inside bundle '{path.name}'.")

        candidates = tier1 or tier2 or tier3
        if not candidates:
            raise BundleIOError(
                f"Failed to read TextAsset(s) inside bundle '{path.name}': {'; '.join(read_errors)}"
            )
        if read_errors and not (tier1 or tier2):
            raise BundleIOError(
                f"Bundle '{path.name}' has unreadable TextAsset(s) and no unambiguous story asset: "
                f"{'; '.join(read_errors)}"
            )
        if len(candidates) > 1:
            names = ", ".join(repr(nm) for _o, nm in candidates)
            raise BundleIOError(
                f"Bundle '{path.name}' contains {len(candidates)} ambiguous story TextAssets: [{names}]."
            )

        target_obj, target_name = candidates[0]

        raw_bytes = extract_raw_story_bytes(target_obj)
        try:
            doc = StoryDocument.from_binary(raw_bytes)
        except ValueError as ex:
            raise BundleIOError(f"Corrupted or invalid binary story data: {ex}") from ex
        doc._source_fingerprint = fp
        return doc, env, target_obj, target_name, fp
    except Exception:
        dispose_unity_env(env)
        raise


def load_bundle_story(path: Union[str, Path]) -> Tuple[StoryDocument, Any, Any, str]:
    """
    Load a .unity3d bundle file directly into memory.
    Locks onto the story TextAsset with its path_id.
    Returns:
        (StoryDocument, UnityPy.Environment, TextAsset_Object, asset_name)
    """
    doc, env, target_obj, target_name, _fp = load_bundle_story_with_fingerprint(path)
    return doc, env, target_obj, target_name


def _obj_key(o: Any) -> Any:
    """Derive stable object identity key for bundle object verification."""
    af = getattr(o, "assets_file", None)
    af_name = getattr(af, "name", "") if af else ""
    pid = getattr(o, "path_id", None)
    return (af_name, pid) if af_name else pid


def _get_raw_bytes(o: Any) -> bytes:
    """Extract raw bytes from a UnityPy ObjectReader or mock container; fail closed on errors or non-bytes."""
    get_raw = getattr(o, "get_raw_data", None)
    if callable(get_raw):
        try:
            raw = get_raw()
        except BundleIOError:
            raise
        except Exception as exc:
            raise BundleIOError(
                f"Failed to read raw bytes from bundle object {_obj_key(o)}: {exc}"
            ) from exc
        if not isinstance(raw, (bytes, bytearray, memoryview)):
            raise BundleIOError(
                f"Bundle object {_obj_key(o)} get_raw_data() returned invalid type {type(raw).__name__}; expected bytes."
            )
        return bytes(raw)

    if hasattr(o, "raw_data"):
        try:
            raw = getattr(o, "raw_data")
        except BundleIOError:
            raise
        except Exception as exc:
            raise BundleIOError(
                f"Failed to access raw_data on bundle object {_obj_key(o)}: {exc}"
            ) from exc
        if not isinstance(raw, (bytes, bytearray, memoryview)):
            raise BundleIOError(
                f"Bundle object {_obj_key(o)} raw_data has invalid type {type(raw).__name__}; expected bytes."
            )
        return bytes(raw)

    raise BundleIOError(
        f"Bundle object {_obj_key(o)} exposes neither get_raw_data() nor raw_data."
    )


def save_bundle_story(
    env: Any,
    text_asset_obj: Any,
    doc: StoryDocument,
    out_path: Union[str, Path],
    backup_dir: Optional[Path] = None,
    expected_source_sha256: Optional[str] = None,
) -> int:
    """
    Repack the modified StoryDocument back into the Unity3D bundle file in-place.
    Follows verified atomic save pipeline:
    optional expected_source_sha256 preflight -> same-dir .tmp -> reopen tmp ->
    verify exact target TextAsset by path_id/name -> verify object count and non-target bytes ->
    intra-save (mtime_ns, size) fingerprint check -> bounded retry os.replace.
    Never overwrites original before verification succeeds.
    """
    global _is_saving

    with _save_lock:
        if _is_saving:
            raise BundleIOError("A bundle save operation is already in progress.")
        _is_saving = True

    tmp_path: Optional[Path] = None

    try:
        out_path = Path(out_path)
        source_fingerprint: Optional[Tuple[int, int]] = None
        if expected_source_sha256 is not None:
            expected_norm = expected_source_sha256.lower()
            if not out_path.is_file():
                raise ExternalBundleModifiedError(
                    f"Source bundle '{out_path.name}' no longer exists on disk.",
                    path=out_path,
                    expected_sha256=expected_norm,
                    actual_sha256=None,
                )
            try:
                live_fp = compute_file_fingerprint(out_path)
            except FileNotFoundError as exc:
                raise ExternalBundleModifiedError(
                    f"Source bundle '{out_path.name}' no longer exists on disk.",
                    path=out_path,
                    expected_sha256=expected_norm,
                    actual_sha256=None,
                ) from exc
            if live_fp.sha256 != expected_norm:
                raise ExternalBundleModifiedError(
                    f"Source bundle '{out_path.name}' was modified externally on disk before save.",
                    path=out_path,
                    expected_sha256=expected_norm,
                    actual_sha256=live_fp.sha256,
                )
            source_fingerprint = (live_fp.mtime_ns, live_fp.size)

        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = out_path.with_name(f"{out_path.name}.{os.getpid()}_{id(doc)}.tmp")

        if source_fingerprint is None:
            source_stat = out_path.stat() if out_path.is_file() else None
            source_fingerprint = (source_stat.st_mtime_ns, source_stat.st_size) if source_stat else None
        target_path_id = getattr(text_asset_obj, "path_id", None)
        target_name = getattr(text_asset_obj.read(), "m_Name", "")
        source_obj_count = len(list(env.objects))

        # Record pre-save SHA-256 hashes of all non-target objects for integrity verification
        non_target_hashes = {}
        for o in env.objects:
            pid = getattr(o, "path_id", None)
            if pid is not None and pid != target_path_id:
                key = _obj_key(o)
                non_target_hashes[key] = hashlib.sha256(_get_raw_bytes(o)).hexdigest()

        new_data = doc.to_binary()
        d = text_asset_obj.read()
        attr, orig_val = _script_attr_of(d)

        modes = ["str", "bytes"] if isinstance(orig_val, str) else ["bytes", "str"]
        success = False
        last_err = ""
        wrote_in_memory = False

        try:
            for mode in modes:
                try:
                    val_to_set = new_data.decode("utf-8", "surrogateescape") if mode == "str" else new_data
                    setattr(d, attr, val_to_set)
                    wrote_in_memory = True
                    d.save()

                    saved_bytes = env.file.save(packer="original")
                    tmp_path.write_bytes(saved_bytes)

                    # Reopen tmp bytes and verify exact target asset & object count
                    check_tmp_bytes = tmp_path.read_bytes()
                    env_check = get_unitypy().load(check_tmp_bytes)
                    try:
                        target_in_check = None

                        for o in env_check.objects:
                            if o.type.name == "TextAsset":
                                if target_path_id is not None and getattr(o, "path_id", None) == target_path_id:
                                    target_in_check = o
                                    break
                                elif getattr(o.read(), "m_Name", "") == target_name:
                                    target_in_check = o
                                    break

                        if not target_in_check:
                            raise BundleIOError("Verification failed: Target TextAsset not found in repacked bundle.")

                        check_bytes = extract_raw_story_bytes(target_in_check)
                        if check_bytes != new_data:
                            raise BundleIOError("Verification failed: Repacked bytes do not match expected binary output.")

                        if len(list(env_check.objects)) != source_obj_count:
                            raise BundleIOError(
                                f"Verification failed: Object count mismatch ({len(list(env_check.objects))} != {source_obj_count})."
                            )

                        # Verify all non-target objects are preserved identically without modifications or drops
                        seen_non_target_keys = set()
                        for o in env_check.objects:
                            pid = getattr(o, "path_id", None)
                            if pid is not None and pid != target_path_id:
                                key = _obj_key(o)
                                if key not in non_target_hashes:
                                    raise BundleIOError(f"Verification failed: Unexpected non-target object {key} in repacked bundle.")
                                h = hashlib.sha256(_get_raw_bytes(o)).hexdigest()
                                if h != non_target_hashes[key]:
                                    raise BundleIOError(f"Verification failed: Non-target object {key} raw data modified during save.")
                                seen_non_target_keys.add(key)

                        missing_keys = set(non_target_hashes.keys()) - seen_non_target_keys
                        if missing_keys:
                            raise BundleIOError(f"Verification failed: Non-target objects missing in repacked bundle: {missing_keys}")

                        success = True
                        break
                    finally:
                        dispose_unity_env(env_check)
                except Exception as ex:
                    last_err = str(ex)

            if not success:
                raise BundleIOError(f"Bundle write verification failed for '{out_path.name}': {last_err}")

            # Verification succeeded! Perform backup if requested
            if backup_dir is not None and out_path.is_file():
                _backup_bundle(out_path, Path(backup_dir))

            # Atomic replace with fingerprint check and bounded retry for Windows sharing violations
            replace_file_with_retry(tmp_path, out_path, source_fingerprint)
        except Exception as exc:
            if wrote_in_memory:
                try:
                    setattr(d, attr, orig_val)
                    d.save()
                except Exception as rollback_exc:
                    raise _rollback_error(env, exc, rollback_exc) from rollback_exc
            raise

        # Capture resets the receipt before each attempt. Missing proof disables
        # the secondary write and must never enter primary rollback handling.
        try:
            if getattr(doc, "_tier2_tracking", False):
                doc._tier2_verified_sha = hashlib.sha256(check_tmp_bytes).hexdigest()
        except Exception:
            pass
        return out_path.stat().st_size

    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass
        with _save_lock:
            _is_saving = False
