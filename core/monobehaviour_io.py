#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.monobehaviour_io - Shared, verified TypeTree I/O for Unity MonoBehaviour assets.

Zero Tk, zero ``misora`` imports, and lazy UnityPy (through ``core.bundle_io.get_unitypy``).
Reused by ``core/lipsync_others.py`` (Elements.LipSyncOthersData) and intended for verbatim
reuse by the future ``core/subtitle_io.py`` (Elements.SubtitleData).

Save pipeline (``save_monobehaviour_typetree``) mirrors ``save_bundle_story`` invariants:
optional source SHA-256 preflight -> shared re-entry guard -> save_typetree -> same-dir .tmp ->
reopen tmp -> verify target identity, ``m_Script`` (namespace, class_name), TypeTree parity
(default exact equality or caller ``verify_tree_fn``), object count and every non-target
object's raw bytes -> optional backup -> guarded atomic replace. On any failure after the
in-memory TypeTree write, the live target object is rolled back to its original raw bytes.
"""
from __future__ import annotations

import hashlib
import math
import shutil
import uuid
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from . import bundle_io
from .bundle_io import (
    BundleIOError,
    ExternalBundleModifiedError,
    FileFingerprint,
    _get_raw_bytes,
    _obj_key,
    compute_file_fingerprint,
    dispose_unity_env,
)

_GENERIC_MB_BASE_FIELDS = frozenset({"m_GameObject", "m_Enabled", "m_Script", "m_Name"})

VerifyTreeFn = Callable[[Dict[str, Any], Dict[str, Any]], Any]


class MonoBehaviourNotFoundError(BundleIOError):
    """Raised when a bundle contains no MonoBehaviour of the requested script class."""


# -----------------------------------------------------------------------------
# Header / MonoScript / TypeTree inspection
# -----------------------------------------------------------------------------
def _node_attr(node: Any, *names: str) -> Any:
    for name in names:
        if isinstance(node, Mapping):
            if name in node:
                return node.get(name)
        else:
            val = getattr(node, name, None)
            if val is not None:
                return val
    return None


def _top_level_field_names(node: Any) -> List[str]:
    """Return top-level custom field names of a serialized TypeTree root node."""
    if isinstance(node, (list, tuple)):
        names: List[str] = []
        for item in node:
            level = _node_attr(item, "m_Level", "level")
            if level == 1:
                nm = _node_attr(item, "m_Name", "name")
                if nm:
                    names.append(str(nm))
        return names
    nodes = _node_attr(node, "m_Nodes")
    if isinstance(nodes, (list, tuple)):
        names = []
        for item in nodes:
            level = _node_attr(item, "m_Level", "level")
            if level == 1:
                nm = _node_attr(item, "m_Name", "name")
                if nm:
                    names.append(str(nm))
        if names:
            return names
    children = _node_attr(node, "m_Children", "children")
    if isinstance(children, (list, tuple)):
        out: List[str] = []
        for child in children:
            nm = _node_attr(child, "m_Name", "name")
            if nm:
                out.append(str(nm))
        return out
    return []


def has_embedded_game_typetree(obj: Any) -> bool:
    """True if obj carries an embedded TypeTree with fields beyond the generic MonoBehaviour header."""
    serialized_type = getattr(obj, "serialized_type", None)
    node = getattr(serialized_type, "node", None)
    if node is None:
        return False
    names = _top_level_field_names(node)
    if not names:
        return False
    return bool(set(names) - _GENERIC_MB_BASE_FIELDS)


def read_monobehaviour_header_safe(obj: Any) -> Any:
    """Read the MonoBehaviour object/header without strict read-length checking."""
    parse_head = getattr(obj, "parse_monobehaviour_head", None)
    if callable(parse_head):
        return parse_head()
    try:
        return obj.read(check_read=False)
    except TypeError:
        return obj.read()


def read_monoscript_metadata(mb_obj: Any, *, head: Any = None) -> Tuple[str, str, str]:
    """Resolve a MonoBehaviour's ``m_Script`` to ``(class_name, namespace, assembly)``.

    Returns empty strings when the header or script reference cannot be resolved.
    """
    if head is None:
        try:
            head = read_monobehaviour_header_safe(mb_obj)
        except Exception:
            return "", "", ""
    ref = head.get("m_Script") if isinstance(head, Mapping) else getattr(head, "m_Script", None)
    if ref is None:
        return "", "", ""
    script = None
    for method_name in ("deref_parse_as_object", "read"):
        method = getattr(ref, method_name, None)
        if callable(method):
            try:
                script = method()
            except Exception:
                script = None
            if script is not None:
                break
    if script is None:
        return "", "", ""
    if isinstance(script, Mapping):
        get = script.get
    else:
        def get(key: str, default: Any = "") -> Any:
            return getattr(script, key, default)
    return (
        str(get("m_ClassName", "") or "").strip(),
        str(get("m_Namespace", "") or "").strip(),
        str(get("m_AssemblyName", "") or "").strip(),
    )


def validate_finite_typetree(value: Any, *, path: str = "$") -> None:
    """Reject non-finite floats and non-string mapping keys anywhere in a TypeTree."""
    if isinstance(value, bool):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise BundleIOError(f"TypeTree value at {path} is not finite ({value!r}).")
        return
    if isinstance(value, Mapping):
        for k, v in value.items():
            if not isinstance(k, str):
                raise BundleIOError(f"TypeTree key at {path} is not a string ({k!r}).")
            validate_finite_typetree(v, path=f"{path}.{k}")
        return
    if isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            validate_finite_typetree(v, path=f"{path}[{i}]")


# -----------------------------------------------------------------------------
# Loading
# -----------------------------------------------------------------------------
def load_unity_env_with_fingerprint(path: Union[str, Path]) -> Tuple[Any, FileFingerprint]:
    """Load a bundle into a UnityPy Environment from a single-FD fingerprinted read.

    Caller owns the returned env and must call ``dispose_unity_env(env)``.
    """
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"File not found: {p}")
    try:
        raw, fp = bundle_io.read_bundle_bytes_with_fingerprint(p)
        env = bundle_io.get_unitypy().load(raw)
    except BundleIOError:
        raise
    except Exception as exc:
        raise BundleIOError(f"Failed to open Unity3D bundle '{p.name}': {exc}") from exc
    return env, fp


def find_unique_monobehaviour(
    env: Any,
    *,
    namespace: str,
    class_name: str,
    bundle_name: str = "",
) -> Tuple[Any, str, str, int, Dict[str, Any]]:
    """Locate exactly one MonoBehaviour whose ``m_Script`` is ``namespace.class_name``.

    Fails closed on zero matches (``MonoBehaviourNotFoundError``), ambiguous matches,
    non-integral ``path_id``, missing/generic embedded TypeTree, or unreadable TypeTree.

    Returns ``(mb_obj, m_name, serialized_file_name, path_id, typetree_dict)``.
    """
    label = bundle_name or "<bundle>"
    full = f"{namespace}.{class_name}" if namespace else class_name
    matches: List[Any] = []
    for obj in env.objects:
        if getattr(getattr(obj, "type", None), "name", None) != "MonoBehaviour":
            continue
        cls, ns, _asm = read_monoscript_metadata(obj)
        if (ns, cls) == (namespace, class_name):
            matches.append(obj)
    if not matches:
        raise MonoBehaviourNotFoundError(f"No {full} MonoBehaviour found inside bundle '{label}'.")
    if len(matches) > 1:
        raise BundleIOError(f"Bundle '{label}' contains {len(matches)} {full} MonoBehaviours (ambiguous).")
    obj = matches[0]
    pid = getattr(obj, "path_id", None)
    if isinstance(pid, bool) or not isinstance(pid, int):
        raise BundleIOError(f"Bundle '{label}' {full} has non-integral path_id {pid!r}.")
    if not has_embedded_game_typetree(obj):
        raise BundleIOError(f"Bundle '{label}' {full} has no embedded game-specific TypeTree.")
    try:
        tree = obj.read_typetree()
    except Exception as exc:
        raise BundleIOError(f"Failed to read {full} TypeTree in '{label}': {exc}") from exc
    if not isinstance(tree, Mapping):
        raise BundleIOError(f"{full} TypeTree in '{label}' is not a mapping.")
    tree_dict = dict(tree)
    m_name = str(tree_dict.get("m_Name") or "")
    af = getattr(obj, "assets_file", None)
    sf_name = str(getattr(af, "name", "") or "") if af is not None else ""
    return obj, m_name, sf_name, pid, tree_dict


# -----------------------------------------------------------------------------
# Verified atomic save
# -----------------------------------------------------------------------------
def _rollback_target(mb_obj: Any, orig_raw: bytes, original_tree: Optional[Dict[str, Any]]) -> None:
    setter = getattr(mb_obj, "set_raw_data", None)
    if callable(setter):
        try:
            setter(orig_raw)
            return
        except Exception:
            pass
    if original_tree is not None:
        try:
            mb_obj.save_typetree(original_tree)
        except Exception:
            pass


def _find_check_target(env_check: Any, target_key: Any, target_path_id: Any) -> Any:
    fallback = None
    for o in env_check.objects:
        if _obj_key(o) == target_key:
            return o
        if fallback is None and getattr(o, "path_id", None) == target_path_id:
            fallback = o
    return fallback if not isinstance(target_key, tuple) else None


def save_monobehaviour_typetree(
    env: Any,
    mb_obj: Any,
    patched_tree: Dict[str, Any],
    out_path: Union[str, Path],
    *,
    original_tree: Optional[Dict[str, Any]] = None,
    expected_script: Optional[Tuple[str, str]] = None,
    verify_tree_fn: Optional[VerifyTreeFn] = None,
    backup_dir: Optional[Path] = None,
    expected_source_sha256: Optional[str] = None,
    verify_raw_noop: bool = False,
) -> int:
    """Write ``patched_tree`` into ``mb_obj`` and atomically repack the bundle to ``out_path``.

    - ``expected_script``: ``(namespace, class_name)``; auto-derived from ``mb_obj`` when omitted.
      Verified on the target object of the reopened temporary bundle whenever known.
    - ``verify_tree_fn(patched_tree, reopened_tree)``: optional TypeTree parity predicate
      (e.g. float32-tolerant timestamps). Raising, or returning exactly ``False``, fails the save.
      Defaults to exact ``reopened_tree == patched_tree``.
    - ``verify_raw_noop``: when ``patched_tree == original_tree``, also require the reopened
      target raw bytes to equal the pre-save raw bytes.

    Returns the written bundle size in bytes. Never replaces ``out_path`` before verification.
    """
    out_path = Path(out_path)
    if not isinstance(patched_tree, Mapping):
        raise BundleIOError("patched_tree must be a mapping.")

    with bundle_io.acquire_save_slot():
        tmp_path: Optional[Path] = None
        try:
            source_fingerprint: Optional[Tuple[int, int]] = None
            if expected_source_sha256 is not None:
                expected_norm = expected_source_sha256.lower()
                if not out_path.is_file():
                    raise ExternalBundleModifiedError(
                        f"Source bundle '{out_path.name}' no longer exists on disk.",
                        path=out_path, expected_sha256=expected_norm, actual_sha256=None,
                    )
                try:
                    live_fp = compute_file_fingerprint(out_path)
                except FileNotFoundError as exc:
                    raise ExternalBundleModifiedError(
                        f"Source bundle '{out_path.name}' no longer exists on disk.",
                        path=out_path, expected_sha256=expected_norm, actual_sha256=None,
                    ) from exc
                if live_fp.sha256 != expected_norm:
                    raise ExternalBundleModifiedError(
                        f"Source bundle '{out_path.name}' was modified externally on disk before save.",
                        path=out_path, expected_sha256=expected_norm, actual_sha256=live_fp.sha256,
                    )
                source_fingerprint = (live_fp.mtime_ns, live_fp.size)

            if not has_embedded_game_typetree(mb_obj):
                raise BundleIOError("Target MonoBehaviour has no embedded game-specific TypeTree.")
            validate_finite_typetree(patched_tree)

            target_name = str(patched_tree.get("m_Name") or "")
            if original_tree is not None and str(original_tree.get("m_Name") or "") != target_name:
                raise BundleIOError("patched_tree m_Name differs from original_tree m_Name.")

            resolved_script: Optional[Tuple[str, str]] = None
            if expected_script is not None:
                resolved_script = (str(expected_script[0]), str(expected_script[1]))
            else:
                cls, ns, _asm = read_monoscript_metadata(mb_obj)
                if cls:
                    resolved_script = (ns, cls)

            target_key = _obj_key(mb_obj)
            target_path_id = getattr(mb_obj, "path_id", None)
            source_objects = list(env.objects)
            source_obj_count = len(source_objects)
            orig_raw = _get_raw_bytes(mb_obj)
            non_target_hashes: Dict[Any, str] = {}
            for o in source_objects:
                key = _obj_key(o)
                if key == target_key:
                    continue
                non_target_hashes[key] = hashlib.sha256(_get_raw_bytes(o)).hexdigest()

            if source_fingerprint is None and out_path.is_file():
                st = out_path.stat()
                source_fingerprint = (st.st_mtime_ns, st.st_size)

            out_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = out_path.with_name(f"{out_path.name}.{uuid.uuid4().hex}.tmp")

            wrote_in_memory = False
            try:
                mb_obj.save_typetree(dict(patched_tree))
                wrote_in_memory = True
                saved_bytes = env.file.save(packer="original")
                tmp_path.write_bytes(saved_bytes)

                env_check = bundle_io.get_unitypy().load(tmp_path.read_bytes())
                try:
                    target = _find_check_target(env_check, target_key, target_path_id)
                    if target is None:
                        raise BundleIOError("Verification failed: target MonoBehaviour not found in repacked bundle.")

                    if resolved_script is not None:
                        r_cls, r_ns, _r_asm = read_monoscript_metadata(target)
                        if (r_ns, r_cls) != resolved_script:
                            raise BundleIOError(
                                f"Verification failed: m_Script mismatch ({r_ns}.{r_cls} != "
                                f"{resolved_script[0]}.{resolved_script[1]})."
                            )

                    reopened = target.read_typetree()
                    if not isinstance(reopened, Mapping):
                        raise BundleIOError("Verification failed: reopened TypeTree is not a mapping.")
                    reopened_tree = dict(reopened)
                    if str(reopened_tree.get("m_Name") or "") != target_name:
                        raise BundleIOError("Verification failed: target m_Name changed in repacked bundle.")

                    if verify_tree_fn is not None:
                        try:
                            verdict = verify_tree_fn(dict(patched_tree), reopened_tree)
                        except BundleIOError:
                            raise
                        except Exception as exc:
                            raise BundleIOError(f"Verification failed: verify_tree_fn raised: {exc}") from exc
                        if verdict is False:
                            raise BundleIOError("Verification failed: verify_tree_fn rejected the reopened TypeTree.")
                    elif reopened_tree != dict(patched_tree):
                        raise BundleIOError("Verification failed: reopened TypeTree does not match patched TypeTree.")

                    if verify_raw_noop and original_tree is not None and dict(patched_tree) == dict(original_tree):
                        if _get_raw_bytes(target) != orig_raw:
                            raise BundleIOError("Verification failed: no-op save changed target raw bytes.")

                    check_objects = list(env_check.objects)
                    if len(check_objects) != source_obj_count:
                        raise BundleIOError(
                            f"Verification failed: object count mismatch ({len(check_objects)} != {source_obj_count})."
                        )
                    seen: set = set()
                    for o in check_objects:
                        key = _obj_key(o)
                        if key == target_key:
                            continue
                        if key not in non_target_hashes:
                            raise BundleIOError(f"Verification failed: unexpected non-target object {key}.")
                        if hashlib.sha256(_get_raw_bytes(o)).hexdigest() != non_target_hashes[key]:
                            raise BundleIOError(f"Verification failed: non-target object {key} raw data modified.")
                        seen.add(key)
                    missing = set(non_target_hashes) - seen
                    if missing:
                        raise BundleIOError(f"Verification failed: non-target objects missing: {missing}")
                finally:
                    dispose_unity_env(env_check)

                if backup_dir is not None and out_path.is_file():
                    bdir = Path(backup_dir)
                    bdir.mkdir(parents=True, exist_ok=True)
                    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                    shutil.copy2(out_path, bdir / f"{out_path.stem}.bak_{ts}{out_path.suffix}")

                bundle_io.replace_file_with_retry(tmp_path, out_path, source_fingerprint)
            except Exception as exc:
                if wrote_in_memory:
                    _rollback_target(mb_obj, orig_raw, original_tree)
                if isinstance(exc, BundleIOError):
                    raise
                raise BundleIOError(f"Bundle write verification failed for '{out_path.name}': {exc}") from exc

            return out_path.stat().st_size
        finally:
            if tmp_path is not None and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except Exception:
                    pass


__all__ = [
    "MonoBehaviourNotFoundError",
    "VerifyTreeFn",
    "find_unique_monobehaviour",
    "has_embedded_game_typetree",
    "load_unity_env_with_fingerprint",
    "read_monobehaviour_header_safe",
    "read_monoscript_metadata",
    "save_monobehaviour_typetree",
    "validate_finite_typetree",
]
