"""Installed bundle tools. Only UI-thread functions receive the editor host."""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from tkinter import messagebox

from core import story_config as config
from core.inject_workflow import canonical_path_key
from core.installed_bundles import Audit
from core.story_family import installed_identity
from ui.kernels import persistence_kernel
from ui.legacy_seam import legacy_host as legacy

DIALOGS = ("_bundle_integrity_dialog", "_translation_inspector_dialog")
SCOPES = ("All installed", "Current file", "Custom folder")
LINKED_FILE = "Linked file"


def dialogs(app):
    return tuple(vars(app)[key] for key in DIALOGS if vars(app).get(key) is not None)


def open_dialog(app, *, inspect, scope=None):
    from ui.dialogs.bundle_integrity_dialog import BundleIntegrityDialog
    from ui.dialogs.translation_inspector_dialog import TranslationInspectorDialog

    key = DIALOGS[inspect]
    dialog = vars(app).get(key)
    if dialog is None:
        cls = TranslationInspectorDialog if inspect else BundleIntegrityDialog
        dialog = cls(app)
        setattr(app, key, dialog)
    dialog.show(scope)
    return dialog


@dataclass(frozen=True)
class Selection:
    paths: config.WorkflowPaths
    config_path: Path
    backups: Path | None
    root: Path
    scope: Path

    @property
    def installed(self):
        return self.root.name.casefold() == "redirectedresources"

    @property
    def sync_available(self):
        return bool(self.installed and self.paths.cdn_root and self.paths.kyouka_root)

    def audit(self, cancel, progress):
        return Audit(self.paths, config_path=self.config_path, backup_dir=self.backups,
                     resources=self.root, progress=progress, cancel_event=cancel)


def selection(app, mode, folder, linked_file=None):
    """Use the live Inject destination. Never infer an installation from a loose filename."""
    app.get_cdn_folder()  # Refresh the desktop's saved Auto Story settings.
    cfg = Path(legacy.CONFIG_PATH)
    paths, _ = config.resolve_workflow_paths(vars(app).get("_story_workflow_config"), allow_auto=False)
    if not paths.work_dir:
        paths = replace(paths, work_dir=cfg.parent / config.DEFAULT_WORK_DIR_NAME)
    if mode == SCOPES[0]:
        path = app._resolve_inject_destination_info().path
        if not path and paths.translation_root:
            path = paths.translation_root / config._RESOURCES
        if not path or not path.is_dir():
            raise ValueError("Set RedirectedResources in Paths & Folders or browse a folder.")
    elif mode in (SCOPES[1], LINKED_FILE):
        path = app.current_file_path if mode == SCOPES[1] else linked_file
        if not path or not installed_identity(path) or not Path(path).is_file():
            raise ValueError("Open an ADV, LipSync or Movie bundle first, or browse a folder.")
    else:
        if not folder or not Path(folder).is_dir():
            raise ValueError("Browse to a folder containing installed bundles.")
        path = Path(folder)
    path = Path(path).absolute()
    base = path.parent if mode in (SCOPES[1], LINKED_FILE) else path
    root = next((p for p in (base, *base.parents) if p.name.casefold() == "redirectedresources"), base)
    if root.name.casefold() != "redirectedresources":
        # A CDN file is not its own pristine reference.
        if paths.cdn_root and config._paths_overlap_resolved(paths.cdn_root, root):
            paths = replace(paths, cdn_root=None, manifest=None)
    return Selection(paths, cfg, vars(app).get("backup_folder"), root, path)


def _open_key(app, path):
    key = canonical_path_key(Path(path).resolve())
    return next((p for p in app.open_documents if canonical_path_key(p) == key), None)


def _editing(app):
    return (vars(app).get("_raw_edit_mode") or vars(app).get("_speaker_focus_out_after_id")
            or getattr(vars(app).get("adv_inspector"), "editing", None) is not None)


def prepare_open_document_for_disk_mutation(app, path):
    """Flush before checking dirty state. Use the host close path to dispose Unity handles."""
    key = _open_key(app, path)
    active = bool(app.current_file_path and
                  canonical_path_key(app.current_file_path) == canonical_path_key(path))
    if active:
        if _editing(app):
            raise ValueError("Finish the pending raw, speaker or ADV edit before recovery.")
        if not app._flush_active_widget() or (vars(app).get("_qe_session") or {}).get("dirty"):
            raise ValueError("Finish editing the active document before recovery.")
    if (active and app.is_dirty) or (key is not None and app.open_documents[key].get("dirty")):
        raise ValueError("This file has unsaved edits. Save or discard them before recovery.")
    if key is None:
        if active:
            raise ValueError("The active document is not registered. Close it before recovery.")
        return False, False
    if not app.close_file(key) or _open_key(app, path) is not None:
        raise ValueError("The document could not be closed. Recovery cancelled.")
    return True, active


def reserve(app, row, action):
    """Keep both names closed across the background transaction, including Inject."""
    if vars(app).get("_bundle_mutating"):
        raise ValueError("Another recovery is running.")
    item = row.item
    paths = (item.path,)
    if action == "rename":
        if _open_key(app, item.canonical) is not None:
            raise ValueError("Close the destination file before renaming.")
        paths += (item.canonical,)
    app._bundle_mutating = frozenset(canonical_path_key(p.resolve()) for p in paths)
    try:
        opened, active = prepare_open_document_for_disk_mutation(app, item.path)
        return paths, opened, active, app.current_file_path
    except Exception:
        app._bundle_mutating = ()
        raise


def invalidate_after_bundle_mutation(app, paths, *, renamed=False):
    # Core evicts the ledger under the same lock as publication.
    for path in paths:
        persistence_kernel._invalidate_search_cache_path(app, path)
    for dialog in dialogs(app):
        dialog.invalidate("Bundle recovery finished. Scan again to refresh results.",
                          rename=paths if renamed else None)


def finish(app, reservation, action, success):
    paths, opened, active, previous = reservation
    app._bundle_mutating = ()
    # Even a reported failure can follow publication (e.g. retiring a receipt).
    invalidate_after_bundle_mutation(app, paths, renamed=success and action == "rename")
    if not opened or (action == "quarantine" and success):
        return
    path = paths[-1] if success else paths[0]
    if not path.is_file() or app.current_file_path != previous or _editing(app):
        return
    if previous and (not app._flush_active_widget() or app.is_dirty
                     or (vars(app).get("_qe_session") or {}).get("dirty")):
        return
    if app.open_file(path) and not active and previous:
        app.open_file(previous)


def reserve_paths(app, raw_paths, action):
    """Validate all targeted open tabs upfront (including detached/restored paths), lock, and close clean tabs."""
    if vars(app).get("_bundle_mutating"):
        raise ValueError("Another recovery is running.")
    paths = []
    seen = set()
    for raw in raw_paths:
        p = Path(raw)
        key = canonical_path_key(p.resolve())
        if key not in seen:
            seen.add(key)
            paths.append(p)
    if not paths:
        raise ValueError("No eligible bundles selected.")

    # Validate ALL targeted open tabs before closing ANY tab.
    previous = app.current_file_path
    active_key = canonical_path_key(Path(previous).resolve()) if previous else None
    if active_key in seen:
        if _editing(app):
            raise ValueError("Finish the pending raw, speaker or ADV edit before recovery.")
        if not app._flush_active_widget() or (vars(app).get("_qe_session") or {}).get("dirty"):
            raise ValueError("Finish editing the active document before recovery.")
        if app.is_dirty:
            raise ValueError("One or more targeted files have unsaved edits. Save or discard them before recovery.")
        if _open_key(app, previous) is None:
            raise ValueError("The active document is not registered. Close it before recovery.")

    for p in paths:
        open_k = _open_key(app, p)
        if open_k is not None and app.open_documents[open_k].get("dirty"):
            raise ValueError(f"'{p.name}' has unsaved edits. Save or discard them before recovery.")

    app._bundle_mutating = frozenset(seen)
    closed_paths = []
    active_closed = None
    try:
        for p in paths:
            open_k = _open_key(app, p)
            if open_k is None:
                continue
            was_active = bool(active_key is not None and canonical_path_key(p.resolve()) == active_key)
            if not app.close_file(open_k) or _open_key(app, p) is not None:
                raise ValueError(f"The document '{p.name}' could not be closed. Recovery cancelled.")
            closed_paths.append(p)
            if was_active:
                active_closed = p
        return tuple(paths), tuple(closed_paths), active_closed, app.current_file_path
    except Exception:
        app._bundle_mutating = ()
        for p in (*closed_paths, active_closed):
            try:
                if p and p.is_file():
                    app.open_file(p)
            except Exception as exc:
                import logging
                logging.getLogger(__name__).warning("Could not reopen %s: %s", p, exc)
        raise


def reserve_many(app, rows, action):
    """Validate all targeted open tabs upfront, lock all paths, and close clean open tabs."""
    return reserve_paths(app, (row.item.path for row in rows), action)


def finish_many(app, reservation, action, success_paths=None):
    """Release multi-file mutation lock, invalidate caches, and reopen clean tabs."""
    all_paths, closed_paths, active_closed, expected_current = reservation
    app._bundle_mutating = ()
    mutated = tuple(dict.fromkeys(success_paths)) if success_paths is not None else all_paths
    if mutated:
        invalidate_after_bundle_mutation(app, mutated, renamed=False)
    if not closed_paths:
        return
    def skipped(paths):
        app.set_status("Reopen manually: " + ", ".join(str(p) for p in paths), is_error=True)

    if (app.current_file_path != expected_current or _editing(app)
            or (expected_current and (not app._flush_active_widget() or app.is_dirty
                                      or (vars(app).get("_qe_session") or {}).get("dirty")))):
        skipped(closed_paths)
        return
    focus = active_closed or expected_current
    failed = []
    for p in [p for p in closed_paths if p != focus] + ([focus] if focus else []):
        try:
            if Path(p).is_file() and app.open_file(p) is not False:
                continue
        except Exception:
            pass
        failed.append(p)
    if failed:
        skipped(failed)


def open_bundle_and_jump(app, path, *, target=None, sha=None):
    if _editing(app):
        app.set_status("Finish the pending raw, speaker or ADV edit before opening a bundle.", is_error=True)
        return
    if not app.open_file(path):
        return
    app.lift()
    if target is None:
        return
    entry = app.open_documents.get(_open_key(app, path), {})
    if app.is_dirty or (sha and getattr(entry.get("source_fingerprint"), "sha256", None) != sha):
        app.set_status("The open document differs from the scan. Save or reload and scan again.")
        return
    slot = target.slot
    session = vars(app).get("subtitle_session")
    if session:
        workspace = vars(app).get("_subtitle_workspace")
        if workspace and 0 <= slot.index < len(session.doc.rows):
            workspace.clear_filter()
            workspace.go(slot.index)
            return
    elif app.current_doc:
        doc = app.current_doc
        if app._is_lipsync_doc(doc):
            index = next((i for i, box in enumerate(doc.boxes)
                          if box.record_index == slot.index), None)
        else:
            index = slot.box - 1 if slot.box is not None else None
        if index == -1 and doc.has_metadata():
            app.is_box0_active = True
        elif index is not None and 0 <= index < len(doc.boxes):
            app.is_box0_active = False
            app.current_box_idx = index
        else:
            app.set_status(f"Record {slot.index + 1} has no editable box. See the inspector for details.")
            return
        app._update_views()
        if app.var_continuous_view.get():
            app._focus_continuous_box(index, move_cursor=True)
        return
    app.set_status("This issue has no editable row in the current view.")


def handoff_retranslate(app, parent, item, parked, pristine):
    command = f"story.bat new --type {item.family.name} --ids {item.sid}"
    title = "Bundle quarantined"
    detail = f"Preserved at {parked}\n\n{command}\n\n"
    if pristine:
        choice = messagebox.askyesnocancel(
            title, detail + "Yes — Open pristine CDN in the editor. Use Inject to install edits.\n"
            "No — Copy Auto Story command.\nCancel — Close.", parent=parent)
        if choice is True:
            open_bundle_and_jump(app, pristine)
            return
        if choice is None:
            return
    elif not messagebox.askyesno(title, detail + "No verified CDN file. Copy Auto Story command?",
                                 parent=parent):
        return
    if app.safe_clipboard_set(command):
        app.show_toast("Copied " + command)
    else:
        messagebox.showerror(title, "Could not copy the command.\n" + command, parent=parent)
