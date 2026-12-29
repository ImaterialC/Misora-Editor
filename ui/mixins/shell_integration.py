"""OS and shell integration handlers for MisoraApp."""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import List, Optional, Tuple

if sys.platform == "win32":
    import winreg
    from ctypes import wintypes

from core.inject_workflow import resolve_redirected_resources_dir
from core.workspace import MISORA_WORKSPACE_EXT
from ui.dialogs.common import safe_grab_release
from ui.legacy_seam import resolve_legacy_callable, resolve_legacy_symbol
from ui.theme_utils import best_contrast_fg

_DEFAULT_SCRIPT_DIR = Path(__file__).resolve().parents[2]
_DEFAULT_CONFIG_PATH = _DEFAULT_SCRIPT_DIR / "misora_config.json"
_DEFAULT_DEBUG_LOG_PATH = _DEFAULT_SCRIPT_DIR / "misora_debug.log"


class ShellIntegrationMixin:
    """Drag/drop, filesystem, external-editor, and OS shell integration."""

    # ------------------------------------------------------------------
    # A. Native Drag & Drop
    # ------------------------------------------------------------------

    def _init_drag_and_drop(self) -> None:
        """Register native Win32 WM_DROPFILES handler safely on the top-level outer HWND."""
        if sys.platform != "win32":
            return

        try:
            self.update_idletasks()
            user32 = ctypes.windll.user32
            shell32 = ctypes.windll.shell32

            is_64bit = ctypes.sizeof(ctypes.c_void_p) == 8
            GWLP_WNDPROC = -4
            WM_DROPFILES = 0x0233
            WM_COPYDATA = 0x004A
            WM_COPYGLOBALDATA = 0x0049
            MSGFLT_ALLOW = 1

            LRESULT = ctypes.c_ssize_t
            LONG_PTR = ctypes.c_ssize_t

            user32.GetParent.argtypes = [wintypes.HWND]
            user32.GetParent.restype = wintypes.HWND

            shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
            shell32.DragAcceptFiles.restype = None

            shell32.DragQueryFileW.argtypes = [
                wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT
            ]
            shell32.DragQueryFileW.restype = wintypes.UINT

            shell32.DragQueryPoint.argtypes = [
                wintypes.HANDLE, ctypes.POINTER(wintypes.POINT)
            ]
            shell32.DragQueryPoint.restype = wintypes.BOOL

            user32.ClientToScreen.argtypes = [
                wintypes.HWND, ctypes.POINTER(wintypes.POINT)
            ]
            user32.ClientToScreen.restype = wintypes.BOOL

            shell32.DragFinish.argtypes = [wintypes.HANDLE]
            shell32.DragFinish.restype = None

            user32.CallWindowProcW.argtypes = [
                LONG_PTR, wintypes.HWND, wintypes.UINT,
                wintypes.WPARAM, wintypes.LPARAM
            ]
            user32.CallWindowProcW.restype = LRESULT

            get_wnd_proc = user32.GetWindowLongPtrW if is_64bit else user32.GetWindowLongW
            get_wnd_proc.argtypes = [wintypes.HWND, ctypes.c_int]
            get_wnd_proc.restype = LONG_PTR

            set_wnd_proc = user32.SetWindowLongPtrW if is_64bit else user32.SetWindowLongW
            set_wnd_proc.argtypes = [wintypes.HWND, ctypes.c_int, LONG_PTR]
            set_wnd_proc.restype = LONG_PTR

            inner_hwnd = int(self.winfo_id())
            parent_hwnd = int(user32.GetParent(inner_hwnd) or 0)
            target_hwnd = parent_hwnd if parent_hwnd else inner_hwnd
            self._drop_hwnd = target_hwnd

            try:
                user32.ChangeWindowMessageFilterEx.argtypes = [
                    wintypes.HWND, wintypes.UINT, wintypes.DWORD, ctypes.c_void_p
                ]
                user32.ChangeWindowMessageFilterEx.restype = wintypes.BOOL
                for hwnd in {h for h in (target_hwnd, inner_hwnd) if h}:
                    for msg_id in (WM_DROPFILES, WM_COPYDATA, WM_COPYGLOBALDATA):
                        user32.ChangeWindowMessageFilterEx(hwnd, msg_id, MSGFLT_ALLOW, None)
            except Exception as filter_exc:
                self.logger.debug("Drag & Drop", f"ChangeWindowMessageFilterEx skipped: {filter_exc}")

            WNDPROC = ctypes.WINFUNCTYPE(
                LRESULT, wintypes.HWND, wintypes.UINT,
                wintypes.WPARAM, wintypes.LPARAM
            )

            self._wndprocs = {}

            def _make_wndproc(orig_proc_addr: int):
                def _wndproc(hwnd, msg, wparam, lparam):
                    try:
                        if msg == WM_DROPFILES:
                            hdrop = wintypes.HANDLE(wparam)
                            dropped: List[Path] = []
                            drop_screen_xy: Optional[Tuple[int, int]] = None
                            try:
                                pt = wintypes.POINT()
                                if shell32.DragQueryPoint(hdrop, ctypes.byref(pt)):
                                    if user32.ClientToScreen(hwnd, ctypes.byref(pt)):
                                        drop_screen_xy = (int(pt.x), int(pt.y))
                                count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
                                for idx in range(count):
                                    length = shell32.DragQueryFileW(hdrop, idx, None, 0)
                                    if length > 0:
                                        buf = ctypes.create_unicode_buffer(length + 1)
                                        shell32.DragQueryFileW(hdrop, idx, buf, length + 1)
                                        if buf.value:
                                            dropped.append(Path(buf.value))
                            finally:
                                shell32.DragFinish(hdrop)

                            if dropped and not self._dnd_in_progress:
                                self._dnd_in_progress = True
                                self._dnd_movie_target = vars(self).get("subtitle_session")
                                self._dnd_drop_screen_xy = drop_screen_xy
                                self._dnd_after_job = self.after(50, self._handle_dropped_paths, dropped)
                            return 0
                    except Exception as cb_exc:
                        self.logger.exception("Drag & Drop WNDPROC error:", cb_exc)
                        return 0

                    return user32.CallWindowProcW(orig_proc_addr, hwnd, msg, wparam, lparam)

                return WNDPROC(_wndproc)

            shell32.DragAcceptFiles(target_hwnd, True)
            orig_addr = int(get_wnd_proc(target_hwnd, GWLP_WNDPROC) or 0)
            if orig_addr:
                cb = _make_wndproc(orig_addr)
                cb_addr = ctypes.cast(cb, ctypes.c_void_p).value
                set_wnd_proc(target_hwnd, GWLP_WNDPROC, cb_addr)
                self._wndprocs[target_hwnd] = (cb, orig_addr)
                self.logger.debug("Drag & Drop", f"Subclassed top-level HWND={hex(target_hwnd)}")
        except Exception as e:
            self.logger.warning("Drag & Drop", f"Drag-and-drop hook warning: {e}")

    def _cleanup_drag_and_drop(self) -> None:
        """Restore original WNDPROC on registered HWNDs prior to window destruction."""
        if sys.platform != "win32" or not self._wndprocs:
            return
        try:
            user32 = ctypes.windll.user32
            is_64bit = ctypes.sizeof(ctypes.c_void_p) == 8
            GWLP_WNDPROC = -4
            LONG_PTR = ctypes.c_ssize_t
            set_wnd_proc = user32.SetWindowLongPtrW if is_64bit else user32.SetWindowLongW
            set_wnd_proc.argtypes = [wintypes.HWND, ctypes.c_int, LONG_PTR]
            set_wnd_proc.restype = LONG_PTR

            for hwnd, (_cb, orig_addr) in list(self._wndprocs.items()):
                try:
                    if user32.IsWindow(hwnd) and orig_addr:
                        set_wnd_proc(hwnd, GWLP_WNDPROC, orig_addr)
                except Exception:
                    pass
            self._wndprocs.clear()
        except Exception:
            pass

    def _check_batch_safety(self, files: List[Path]) -> bool:
        """Prompt confirmation if dropping many files or very large files."""
        batch_thresh = getattr(self, "dnd_batch_threshold", 10)
        size_thresh_mb = getattr(self, "dnd_size_threshold_mb", 25.0)

        # 1. Batch count check
        if batch_thresh > 0 and len(files) > batch_thresh:
            ok = messagebox.askyesno(
                "Confirm Large Batch",
                f"You are about to open {len(files)} files at once.\n\n"
                f"Opening many files may take a few moments. Proceed?",
                default=messagebox.YES,
            )
            if not ok:
                return False

        # 2. File size check
        if size_thresh_mb > 0:
            large_files: List[Tuple[Path, float]] = []
            for f in files:
                try:
                    sz_mb = f.stat().st_size / (1024 * 1024)
                    if sz_mb >= size_thresh_mb:
                        large_files.append((f, sz_mb))
                except Exception:
                    pass
            if large_files:
                sample_list = "\n".join(f"• {f.name} ({sz:.1f} MB)" for f, sz in large_files[:5])
                if len(large_files) > 5:
                    sample_list += f"\n• ... and {len(large_files) - 5} more"
                ok = messagebox.askyesno(
                    "Confirm Large File(s)",
                    f"The following file(s) exceed {size_thresh_mb:g} MB:\n\n"
                    f"{sample_list}\n\n"
                    f"Opening very large files may consume extra memory. Proceed?",
                    default=messagebox.YES,
                )
                if not ok:
                    return False
        return True

    def _on_dnd_settings_dialog(self) -> None:
        """Dialog to configure Drag & Drop safety thresholds and filters."""
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        _legacy_safe_grab_release = resolve_legacy_callable("safe_grab_release", safe_grab_release)
        t = self.theme
        dlg = tk.Toplevel(self)
        dlg.title("Drag & Drop Safety Settings")
        dlg.geometry("480x280")
        dlg.minsize(440, 240)
        dlg.transient(self)
        dlg.grab_set()
        dlg.configure(bg=t["bg_panel"])

        fg_panel = _legacy_best_contrast_fg(t["bg_panel"])
        fg_editor = _legacy_best_contrast_fg(t["bg_editor"])

        content = tk.Frame(dlg, bg=t["bg_panel"], padx=18, pady=16)
        content.pack(fill="both", expand=True)

        tk.Label(
            content,
            text="Drag & Drop Safety Settings",
            font=("Segoe UI", 11, "bold"),
            bg=t["bg_panel"],
            fg=t["misora_pink"],
        ).pack(anchor="w", pady=(0, 10))

        var_filter = tk.BooleanVar(master=dlg, value=getattr(self, "dnd_filter_binary", True))
        cb = tk.Checkbutton(
            content,
            text="Filter out binary files (.exe, .dll, images, media, archives) on drop",
            variable=var_filter,
            font=("Segoe UI", 9),
            bg=t["bg_panel"],
            fg=fg_panel,
            selectcolor=t["bg_dark"],
        )
        cb.pack(anchor="w", pady=(0, 10))

        # Row 1: Batch threshold
        r1 = tk.Frame(content, bg=t["bg_panel"])
        r1.pack(fill="x", pady=4)
        tk.Label(r1, text="Batch prompt threshold (files):", font=("Segoe UI", 9), bg=t["bg_panel"], fg=fg_panel, width=28, anchor="w").pack(side="left")
        var_batch = tk.StringVar(master=dlg, value=str(getattr(self, "dnd_batch_threshold", 10)))
        ent_batch = tk.Entry(r1, textvariable=var_batch, width=8, font=("Segoe UI", 9), bg=t["bg_editor"], fg=fg_editor, bd=1, relief="solid")
        ent_batch.pack(side="left", padx=4)
        tk.Label(r1, text="(0 = never prompt)", font=("Segoe UI", 8), bg=t["bg_panel"], fg=t["fg_muted"]).pack(side="left", padx=4)

        # Row 2: Size threshold
        r2 = tk.Frame(content, bg=t["bg_panel"])
        r2.pack(fill="x", pady=4)
        tk.Label(r2, text="Large file threshold (MB):", font=("Segoe UI", 9), bg=t["bg_panel"], fg=fg_panel, width=28, anchor="w").pack(side="left")
        var_size = tk.StringVar(master=dlg, value=str(getattr(self, "dnd_size_threshold_mb", 25.0)))
        ent_size = tk.Entry(r2, textvariable=var_size, width=8, font=("Segoe UI", 9), bg=t["bg_editor"], fg=fg_editor, bd=1, relief="solid")
        ent_size.pack(side="left", padx=4)
        tk.Label(r2, text="(0 = never prompt)", font=("Segoe UI", 8), bg=t["bg_panel"], fg=t["fg_muted"]).pack(side="left", padx=4)

        # Bottom buttons
        btn_bar = tk.Frame(dlg, bg=t["bg_panel"], padx=18, pady=12)
        btn_bar.pack(fill="x", side="bottom")

        def _safe_close(_e: Optional[tk.Event] = None):
            _legacy_safe_grab_release(dlg)
            dlg.destroy()

        def _save():
            try:
                b_val = max(0, int(var_batch.get().strip()))
            except ValueError:
                b_val = 10
            try:
                s_val = max(0.0, float(var_size.get().strip()))
            except ValueError:
                s_val = 25.0
            self.dnd_batch_threshold = b_val
            self.dnd_size_threshold_mb = s_val
            self.dnd_filter_binary = bool(var_filter.get())
            self._save_user_prefs(silent=True)
            self.lbl_status.config(text="Drag & Drop safety settings saved.")
            _legacy_safe_grab_release(dlg)
            dlg.destroy()
            messagebox.showinfo(
                "Settings Saved",
                "Drag & Drop safety settings have been saved.",
                parent=self,
            )

        dlg.protocol("WM_DELETE_WINDOW", _safe_close)
        dlg.bind("<Escape>", _safe_close)
        ttk.Button(btn_bar, text="Save Settings", style="Accent.TButton", command=_save).pack(side="left", padx=(0, 6))
        ttk.Button(btn_bar, text="Cancel", style="TButton", command=_safe_close).pack(side="left")

    def _handle_dropped_paths(self, paths: List[Path]) -> None:
        """Process files or folders dropped onto the Misora window safely."""
        if getattr(self, "_destroyed", False) or (
            hasattr(self, "winfo_exists") and not self.winfo_exists()
        ):
            return
        self._dnd_after_job = None
        _legacy_workspace_ext = resolve_legacy_symbol("MISORA_WORKSPACE_EXT", MISORA_WORKSPACE_EXT)
        self._dnd_in_progress = False  # reset early so crashes don't lock DnD
        try:
            drop_screen_xy = vars(self).pop("_dnd_drop_screen_xy", None)
            if not paths:
                return
            self.logger.info("Drag & Drop", f"Received {len(paths)} dropped item(s): {[str(p) for p in paths]}")

            target = vars(self).pop("_dnd_movie_target", vars(self).get("subtitle_session"))
            if target or vars(self).get("subtitle_session"):
                from core.subtitle_scripts import script_format
                if any(script_format(p) and not p.is_dir() for p in paths):
                    if self.grab_current() is not None or target is not vars(self).get("subtitle_session"):
                        self.set_status("Drop cancelled. Return to the movie and drop the script again.")
                        return
                    if len(paths) != 1 or not paths[0].is_file():
                        messagebox.showwarning("Import subtitles", "Drop one subtitle script at a time.", parent=self)
                        return
                    self._dnd_in_progress = True
                    if self._check_batch_safety(paths) and target is vars(self).get("subtitle_session"):
                        self.on_import_script(paths[0])
                    return

            known_binary_exts = {
                ".exe", ".dll", ".so", ".dylib", ".bin", ".dat",
                ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".tga",
                ".zip", ".7z", ".rar", ".tar", ".gz", ".bz2",
                ".db", ".sqlite", ".db3",
                ".mp3", ".wav", ".ogg", ".flac", ".aac",
                ".mp4", ".mkv", ".avi", ".mov", ".usm",
                ".pdf", ".doc", ".docx", ".xls", ".xlsx"
            }

            files = [p for p in paths if p.is_file()]
            dirs = [p for p in paths if p.is_dir()]

            # Guard: check for completely empty files (0 bytes)
            if files:
                empty_files = [f for f in files if f.stat().st_size == 0]
                if empty_files and len(empty_files) == len(files):
                    self.lbl_status.config(text="Dropped file(s) are empty (0 bytes). Scope and documents unchanged.")
                    messagebox.showwarning(
                        "Empty File(s)",
                        f"The dropped file(s) are completely empty (0 bytes).\n\n"
                        f"No files were opened, and the search scope and Game Folder were left unchanged.",
                        parent=self
                    )
                    return

            # Single .unity3d/.asset dropped on editor workspace -> disambiguation prompt (WISH-06)
            if (
                len(paths) == 1
                and len(files) == 1
                and not dirs
                and files[0].suffix.lower() in (".unity3d", ".asset")
                and files[0].stat().st_size > 0
            ):
                ws_handler = getattr(self, "_handle_workspace_unity3d_drop", None)
                if callable(ws_handler) and ws_handler(files[0], drop_screen_xy):
                    return

            # 1. Process dropped files
            if files:
                misora_files = [f for f in files if f.suffix.lower() == _legacy_workspace_ext and f.stat().st_size > 0]
                regular_files = [f for f in files if f.suffix.lower() != _legacy_workspace_ext]
                if misora_files:
                    self.open_project(misora_files[0])
                files = regular_files

            if files:
                filter_bin = getattr(self, "dnd_filter_binary", True)
                if filter_bin:
                    to_open = [f for f in files if f.suffix.lower() not in known_binary_exts and f.stat().st_size > 0]
                    skipped = [f for f in files if f.suffix.lower() in known_binary_exts or f.stat().st_size == 0]
                else:
                    to_open = [f for f in files if f.stat().st_size > 0]
                    skipped = [f for f in files if f.stat().st_size == 0]

                if skipped and not to_open:
                    self.lbl_status.config(
                        text=f"Skipped {len(skipped)} binary/unsupported file(s). Use 'File -> Force Open Any File...' to override."
                    )
                    self.logger.warning("Drag & Drop", f"Skipped binary/empty files: {[f.name for f in skipped]}")
                elif to_open:
                    if self._check_batch_safety(to_open):
                        opened = 0
                        for f in to_open:
                            try:
                                self.open_file(f)
                                opened += 1
                            except Exception as exc:  # noqa: BLE001
                                self.logger.error("Drag & Drop", f"Could not open {f.name}: {exc}")
                        msg = f"Opened {opened} file(s) via drag & drop."
                        if skipped:
                            msg += f" ({len(skipped)} binary file(s) skipped)"
                        self.lbl_status.config(text=msg)
                    else:
                        self.lbl_status.config(text="File drop cancelled by user.")

            # 2. Process dropped folder(s)
            if dirs:
                if len(dirs) > 1:
                    extra_count = len(dirs) - 1
                    extra_names = ", ".join(f"'{d.name}'" for d in dirs[1:4])
                    if extra_count > 3:
                        extra_names += f" and {extra_count - 3} more"
                    warn_msg = f"Multiple folders dropped ({len(dirs)}). Opened first folder '{dirs[0].name}'; remaining {extra_count} folder(s) ignored."
                    self.lbl_status.config(text=warn_msg)
                    self.show_toast(f"⚠ Only 1 folder opened. {extra_count} ignored: {extra_names}")
                    self.logger.warning("Drag & Drop", warn_msg)
                self._process_opened_folder(dirs[0], source_label="Drag & Drop")
        except Exception as exc:
            self.logger.exception("Error while handling dropped path(s):", exc)
            messagebox.showerror("Drag & Drop Error", f"Failed to open dropped item:\n{exc}")
        finally:
            self._dnd_in_progress = False

    # ------------------------------------------------------------------
    # B. Debug log opener
    # ------------------------------------------------------------------

    def _on_open_debug_log_file(self) -> None:
        _legacy_debug_log_path = resolve_legacy_symbol("DEBUG_LOG_PATH", _DEFAULT_DEBUG_LOG_PATH)
        if not _legacy_debug_log_path.is_file():
            messagebox.showinfo("Debug Log", "Debug log file does not exist yet.")
            return
        try:
            if sys.platform == "win32":
                os.startfile(str(_legacy_debug_log_path))  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["xdg-open", str(_legacy_debug_log_path)])
        except Exception as exc:
            self.logger.error("Errors & Exceptions", f"Failed to open log file: {exc}")

    # ------------------------------------------------------------------
    # C. External editor and file-list context menus
    # ------------------------------------------------------------------

    def _on_results_right_click(self, event: tk.Event) -> str:
        """Right-click in search results shows file actions context menu."""
        idx_str = self.txt_results.index(f"@{event.x},{event.y}")
        line_no = int(idx_str.split(".")[0])
        entry = self._result_line_map.get(line_no)
        target_path: Optional[Path] = None
        if entry:
            kind, payload = entry
            if kind == "header":
                target_path = Path(payload)
            elif kind == "item":
                res_idx = int(payload)
                if 0 <= res_idx < len(self.active_search_results):
                    target_path = self.active_search_results[res_idx].file_path
        if target_path and target_path.exists():
            self._show_file_context_menu(event, target_path)
        return "break"

    def _on_opened_files_right_click(self, event: tk.Event) -> str:
        """Right-click in opened files list shows file actions context menu."""
        idx_str = self.txt_opened_files.index(f"@{event.x},{event.y}")
        line_no = int(idx_str.split(".")[0])
        fpath = getattr(self, "_opened_files_line_map", {}).get(line_no)
        if fpath and fpath.exists():
            self._show_file_context_menu(event, fpath)
        return "break"

    def _show_file_context_menu(self, event: tk.Event, target_path: Path) -> None:
        """Show right-click context menu with Close, Close Others, Reveal in Explorer, etc."""
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        t = self.theme
        panel_fg = _legacy_best_contrast_fg(t["bg_panel"], t["fg_text"], "#ffffff")
        accent_fg = _legacy_best_contrast_fg(t["misora_pink"])

        menu = tk.Menu(self, tearoff=0, bg=t["bg_panel"], fg=panel_fg, activebackground=t["misora_pink"], activeforeground=accent_fg)

        menu.add_command(label=f"Switch to '{target_path.name}'", command=lambda: self.open_file(target_path))
        if target_path in self.open_documents:
            menu.add_command(label="Close File", command=lambda: self.close_file(target_path))
            menu.add_command(label="Close Others", command=lambda: self.close_others(target_path))
            menu.add_command(label="Close All Unmodified", command=self.close_all_unmodified)
            menu.add_command(label="Close All", command=self.close_all_files)
            menu.add_separator()
            doc_info = self.open_documents.get(target_path, {})
            is_bundle_target = (
                (isinstance(doc_info, dict) and bool(doc_info.get("is_bundle", False)))
                or target_path.suffix.lower() == ".unity3d"
            )
            inject_label = (
                "Inject File... (Ctrl+Shift+S)"
                if is_bundle_target
                else "Inject / Save File... (Ctrl+Shift+S)"
            )
            menu.add_command(
                label=inject_label,
                command=lambda p=target_path: self.on_inject(default_scope="current", target_path=p),
            )
            save_label = (
                "Save Source File In-Place (Ctrl+Alt+S)"
                if is_bundle_target
                else "Save File In-Place (Ctrl+Alt+S)"
            )
            save_cmd = (
                self.on_save
                if target_path == self.current_file_path
                else (lambda p=target_path: self._save_document_entry(p))
            )
            menu.add_command(label=save_label, command=save_cmd)

        menu.add_separator()
        menu.add_command(label="Reveal in File Explorer", command=lambda: self._open_containing_folder(target_path))

        open_with = tk.Menu(menu, tearoff=0, bg=t["bg_panel"], fg=panel_fg, activebackground=t["misora_pink"], activeforeground=accent_fg)
        open_with.add_command(label="Notepad", command=lambda: self._launch_editor_on_file("notepad.exe", target_path))
        if self.notepadpp_path and Path(self.notepadpp_path).exists():
            open_with.add_command(label="Notepad++", command=lambda: self._launch_editor_on_file(str(self.notepadpp_path), target_path))
        if self.external_editor_path and Path(self.external_editor_path).exists():
            open_with.add_command(label=f"Custom: {Path(self.external_editor_path).stem}", command=lambda: self._launch_editor_on_file(str(self.external_editor_path), target_path))
        open_with.add_separator()
        open_with.add_command(label="Choose another app...", command=lambda: self._choose_app_and_open(target_path))
        menu.add_cascade(label="Open With", menu=open_with)

        menu.add_separator()
        menu.add_command(label="Copy Full Path", command=lambda: self._copy_to_clipboard(str(target_path)))
        menu.add_command(label="Copy File Name", command=lambda: self._copy_to_clipboard(target_path.name))

        from ui.dark_menubar import popup
        popup(menu, event.x_root, event.y_root)

    def _open_containing_folder(self, target_path: Path) -> None:
        """Reveal file in Windows Explorer."""
        try:
            if target_path.exists():
                subprocess.Popen(["explorer.exe", f"/select,{target_path}"])
            else:
                subprocess.Popen(["explorer.exe", str(target_path.parent)])
        except Exception as e:
            self.logger.error("File I/O", f"Failed to reveal in explorer: {e}")

    def _launch_editor_on_file(self, exe: str, target_path: Path) -> None:
        """Launch an external editor on target_path, warning if unsaved in Misora."""
        is_active_file = target_path == getattr(self, "current_file_path", None)
        has_unsaved_changes = bool(is_active_file and getattr(self, "is_dirty", False))
        open_documents = getattr(self, "open_documents", {})
        matched_k = None
        find_key = getattr(self, "_find_open_doc_key", None)
        if callable(find_key):
            matched_k = find_key(target_path)
        elif target_path in open_documents:
            matched_k = target_path
        if not is_active_file and matched_k is not None:
            has_unsaved_changes = bool(open_documents.get(matched_k, {}).get("dirty", False))

        if has_unsaved_changes:
            warn = messagebox.askokcancel(
                "Unsaved Changes",
                f"'{target_path.name}' has unsaved changes in Misora.\nOpening in an external editor will show the version currently on disk.\nContinue?"
            )
            if not warn:
                return
        try:
            subprocess.Popen([exe, str(target_path)], shell=False)
            self.logger.info("External Tools", f"Opened {target_path.name} in {exe}")
        except Exception as ex:
            self.logger.exception(f"Failed to launch {exe}:", ex)
            messagebox.showerror("Launch Error", f"Failed to launch external editor:\n{ex}")

    def _choose_app_and_open(self, target_path: Path) -> None:
        """One-time browse for application to open file."""
        app = filedialog.askopenfilename(title="Choose Application to Open File", filetypes=[("Executables", "*.exe;*.bat;*.cmd"), ("All Files", "*.*")])
        if app:
            self._launch_editor_on_file(app, target_path)

    def _copy_to_clipboard(self, text: str) -> None:
        safe_set = getattr(self, "safe_clipboard_set", None)
        if callable(safe_set):
            try:
                copied = safe_set(text)
            except tk.TclError:
                copied = False
        else:
            try:
                self.clipboard_clear()
                self.clipboard_append(text)
                copied = True
            except tk.TclError:
                copied = False

        if copied is False:
            message = "Clipboard copy failed."
            if hasattr(self, "lbl_status"):
                self.lbl_status.config(text=message)
            show_toast = getattr(self, "show_toast", None)
            if callable(show_toast):
                show_toast("⚠ " + message)
            return

        self.lbl_status.config(text=f"Copied to clipboard: {text}")

    def on_set_external_editor(self) -> None:
        f = filedialog.askopenfilename(
            title="Select External Text Editor Executable",
            filetypes=[("Executables", "*.exe;*.bat;*.cmd"), ("All Files", "*.*")]
        )
        if f:
            self.external_editor_path = Path(f)
            self._save_user_prefs(silent=True)
            self.lbl_status.config(text=f"External editor set to: {self.external_editor_path.name}")
            self.logger.info("External Tools", f"Configured external editor: {self.external_editor_path}")

    def on_clear_external_editor(self) -> None:
        self.external_editor_path = None
        self._save_user_prefs(silent=True)
        self.lbl_status.config(text="External editor selection cleared.")

    # ------------------------------------------------------------------
    # D. Datamine launcher, folder openers, and Paths dialog
    # ------------------------------------------------------------------

    def on_launch_datamine(self) -> None:
        """Launch the external Datamine executable or Python script with confirmation."""
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        _legacy_safe_grab_release = resolve_legacy_callable("safe_grab_release", safe_grab_release)
        if not self.datamine_exe or not Path(self.datamine_exe).exists():
            ans = messagebox.askyesno("Datamine Tool Not Set", "No datamine executable has been configured yet.\nWould you like to select one now?")
            if ans:
                self.on_select_datamine_exe()
            return

        exe_path = Path(self.datamine_exe)
        if not self._datamine_confirm_skip:
            dlg = tk.Toplevel(self)
            dlg.title("Confirm Datamine Launch")
            dlg.geometry("440x180")
            dlg.transient(self)
            dlg.grab_set()
            dlg.resizable(False, False)
            t = self.theme
            dlg.configure(bg=t["bg_panel"])

            confirmed = [False]
            skip_var = tk.BooleanVar(master=dlg, value=False)

            msg = f"Launch external datamine tool?\n\nProgram: {exe_path.name}\nPath: {exe_path}"
            tk.Label(dlg, text=msg, bg=t["bg_panel"], fg=_legacy_best_contrast_fg(t["bg_panel"]), justify="left", wraplength=400).pack(padx=16, pady=(16, 8), fill="x")

            cb = tk.Checkbutton(dlg, text="Don't ask again this session", variable=skip_var, bg=t["bg_panel"], fg=_legacy_best_contrast_fg(t["bg_panel"]), selectcolor=t["bg_dark"])
            cb.pack(padx=16, pady=4, anchor="w")

            btn_frame = tk.Frame(dlg, bg=t["bg_panel"])
            btn_frame.pack(fill="x", padx=16, pady=(8, 12), side="bottom")

            def _cancel(_e: Optional[tk.Event] = None) -> None:
                _legacy_safe_grab_release(dlg)
                if dlg.winfo_exists():
                    dlg.destroy()

            def _ok() -> None:
                confirmed[0] = True
                if skip_var.get():
                    self._datamine_confirm_skip = True
                _legacy_safe_grab_release(dlg)
                if dlg.winfo_exists():
                    dlg.destroy()

            dlg.protocol("WM_DELETE_WINDOW", _cancel)
            dlg.bind("<Escape>", _cancel)

            btn_cancel = ttk.Button(btn_frame, text="Cancel", style="TButton", command=_cancel)
            btn_cancel.pack(side="right", padx=4)
            btn_ok = ttk.Button(btn_frame, text="Launch Tool", style="Pink.TButton", command=_ok)
            btn_ok.pack(side="right", padx=4)
            btn_cancel.focus_set()

            self.wait_window(dlg)
            if not confirmed[0]:
                return

        try:
            cwd = str(exe_path.parent)
            if exe_path.suffix.lower() == ".py":
                interpreter = shutil.which("python.exe") if getattr(sys, "frozen", False) else sys.executable
                if not interpreter:
                    raise FileNotFoundError("Install Python to launch an external .py script.")
                cmd = [interpreter, str(exe_path)]
            else:
                cmd = [str(exe_path)]
            subprocess.Popen(cmd, cwd=cwd, shell=False)
            self.logger.info("External Tools", f"Launched datamine tool: {exe_path}")
            self.lbl_status.config(text=f"Launched datamine tool: {exe_path.name}")
        except Exception as exc:
            self.logger.exception("Failed to launch datamine tool:", exc)
            messagebox.showerror("Datamine Launch Failed", f"Could not launch {exe_path.name}:\n{exc}")

    def on_select_datamine_exe(self) -> None:
        f = filedialog.askopenfilename(
            title="Select Datamine Executable or Script",
            filetypes=[
                ("Executables & Scripts", "*.exe;*.py;*.bat;*.cmd"),
                ("Applications", "*.exe"),
                ("Python Scripts", "*.py"),
                ("All Files", "*.*")
            ]
        )
        if f:
            self.datamine_exe = Path(f)
            self._save_user_prefs(silent=True)
            self.lbl_status.config(text=f"Datamine tool set to: {self.datamine_exe.name}")
            self.logger.info("External Tools", f"Configured datamine executable: {self.datamine_exe}")

    def on_open_datamine_folder(self) -> None:
        if self.datamine_exe and Path(self.datamine_exe).exists():
            subprocess.Popen(["explorer.exe", str(Path(self.datamine_exe).parent)])
        else:
            messagebox.showinfo("Datamine Folder", "No datamine executable is currently configured.")

    def on_open_backups_folder(self) -> None:
        bak_dir = self._get_backup_dir()
        subprocess.Popen(["explorer.exe", str(bak_dir)])

    def on_open_project_folder(self) -> None:
        """Open the Game Folder in Windows Explorer."""
        p = getattr(self, "project_folder", None) or getattr(self, "bepinex_project_folder", None)
        if not p or not Path(p).exists():
            if getattr(self, "xuat_search_roots", None) and self.xuat_search_roots:
                p = self.xuat_search_roots[0]
        if p and Path(p).exists():
            subprocess.Popen(["explorer.exe", str(p)])
        else:
            ans = messagebox.askyesno("Game Folder", "Game Folder is not set. Configure it now?")
            if ans:
                self.on_open_paths_dialog()

    def on_open_bepinex_folder(self) -> None:
        """Backward-compatible alias for on_open_project_folder."""
        self.on_open_project_folder()

    def on_open_program_folder(self) -> None:
        _legacy_script_dir = resolve_legacy_symbol("SCRIPT_DIR", _DEFAULT_SCRIPT_DIR)
        subprocess.Popen(["explorer.exe", str(_legacy_script_dir)])

    def on_open_xuat_text_folder(self) -> None:
        """Open the Text translation directory in Windows Explorer (supports XUAT, MelonLoader, BepInEx)."""
        p: Optional[Path] = None
        proj = getattr(self, "project_folder", None) or getattr(self, "bepinex_project_folder", None)
        if proj:
            proj_path = Path(proj)
            candidates = [
                proj_path / "Text",
                proj_path if proj_path.name.lower() == "text" else None,
                proj_path / "BepInEx" / "Translation" / "en" / "Text",
                proj_path / "Translation" / "en" / "Text",
                proj_path / "UserData" / "Text",
            ]
            for cand in candidates:
                if cand and cand.is_dir():
                    p = cand
                    break
        if not p and getattr(self, "xuat_search_roots", None):
            for r in self.xuat_search_roots:
                if r.is_dir():
                    if r.name.lower() == "text":
                        p = r
                        break
                    if (r / "Text").is_dir():
                        p = r / "Text"
                        break
        if p and p.exists():
            subprocess.Popen(["explorer.exe", str(p)])
        else:
            messagebox.showinfo("Text Translation Folder", "Text translation folder could not be found. Configure the Game Folder in 'Configure Paths & Backups...'.")

    def on_open_redirected_resources_folder(self) -> None:
        """Open the RedirectedResources directory in Windows Explorer (supports BepInEx, MelonLoader, custom)."""
        proj = getattr(self, "project_folder", None) or getattr(self, "bepinex_project_folder", None)
        wf_cfg = getattr(self, "_story_workflow_config", None)
        wf_root = wf_cfg.get("translation_root") if isinstance(wf_cfg, dict) else None
        info = resolve_redirected_resources_dir(
            configured_dest=getattr(self, "inject_destination_dir", None),
            project_folder=proj,
            story_workflow_translation_root=wf_root,
            xuat_search_roots=getattr(self, "xuat_search_roots", ()),
        )
        p = info.path
        if p and p.exists():
            subprocess.Popen(["explorer.exe", str(p)])
        else:
            messagebox.showinfo("Redirected Resources Folder", "RedirectedResources folder could not be found. Configure the Game Folder in 'Configure Paths & Backups...' or set Inject Destination in Options -> Paths & Folders.")

    def on_open_selected_search_folder(self) -> None:
        """Open the currently selected search folder in Windows Explorer."""
        if getattr(self, "selected_search_folder", None) and Path(self.selected_search_folder).is_dir():
            subprocess.Popen(["explorer.exe", str(self.selected_search_folder)])
        else:
            messagebox.showinfo("Search Folder", "No search folder is currently set. Choose one using the [...] button in the search bar or drag & drop a folder.")

    def on_open_paths_dialog(self) -> None:
        """Dialog to configure Backup Folder, Game Folder, Datamine Tool, External Editors, Config, and Debug Log."""
        _legacy_script_dir = resolve_legacy_symbol("SCRIPT_DIR", _DEFAULT_SCRIPT_DIR)
        _legacy_config_path = resolve_legacy_symbol("CONFIG_PATH", _DEFAULT_CONFIG_PATH)
        _legacy_debug_log_path = resolve_legacy_symbol("DEBUG_LOG_PATH", _DEFAULT_DEBUG_LOG_PATH)
        _legacy_best_contrast_fg = resolve_legacy_callable("best_contrast_fg", best_contrast_fg)
        _legacy_safe_grab_release = resolve_legacy_callable("safe_grab_release", safe_grab_release)
        t = self.theme
        dlg = tk.Toplevel(self)
        dlg.title("Configure Paths, Backups & Folders")
        dlg.geometry("660x540")
        dlg.minsize(600, 480)
        previous_grab = self.grab_current()
        dlg.transient(previous_grab or self)
        dlg.grab_set()
        dlg.configure(bg=t["bg_panel"])
        self._apply_windows_title_bar_theme(dlg)

        fg_panel = _legacy_best_contrast_fg(t["bg_panel"])
        fg_editor = _legacy_best_contrast_fg(t["bg_editor"])

        # 1. Pack bottom button bar FIRST so it stays anchored and visible
        btn_bar = tk.Frame(dlg, bg=t["bg_panel"], padx=16, pady=12)
        btn_bar.pack(side="bottom", fill="x")

        # 2. Main content frame
        content = tk.Frame(dlg, bg=t["bg_panel"], padx=16, pady=12)
        content.pack(side="top", fill="both", expand=True)

        def make_row(parent, label_text: str, browse_cmd=None, open_cmd=None, browse_text="Browse..."):
            r = tk.Frame(parent, bg=t["bg_panel"])
            r.pack(fill="x", pady=4)
            lbl = tk.Label(r, text=label_text, font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=t["misora_pink"], width=24, anchor="w")
            lbl.pack(side="left")
            if browse_cmd:
                btn_b = ttk.Button(r, text=browse_text, style="Small.TButton", command=browse_cmd)
                btn_b.pack(side="right", padx=(4, 0))
            if open_cmd:
                btn_o = ttk.Button(r, text="Open", style="Small.TButton", command=open_cmd)
                btn_o.pack(side="right", padx=(4, 0))
            ent = tk.Entry(r, font=("Segoe UI", 9), bg=t["bg_editor"], fg=fg_editor, bd=1, relief="solid")
            ent.pack(side="left", fill="x", expand=True, padx=4)
            return r, ent

        # 1. Backup Folder
        def _browse_bak():
            d = filedialog.askdirectory(title="Select Backup Folder")
            if d:
                ent_backup.delete(0, tk.END)
                ent_backup.insert(0, d)
                var_use_default_bak.set(False)

        def _open_bak_folder():
            b = ent_backup.get().strip() or str(_legacy_script_dir / "backups")
            p = Path(b)
            p.mkdir(parents=True, exist_ok=True)
            subprocess.Popen(["explorer.exe", str(p)])

        r1, ent_backup = make_row(content, "Backup Folder:", browse_cmd=_browse_bak, open_cmd=_open_bak_folder)
        cur_bak = str(self.backup_folder) if self.backup_folder else str(_legacy_script_dir / "backups")
        ent_backup.insert(0, cur_bak)
        var_use_default_bak = tk.BooleanVar(master=dlg, value=(self.backup_folder is None))

        cb_bak = tk.Checkbutton(
            content,
            text="Use default backups folder (SCRIPT_DIR/backups)",
            variable=var_use_default_bak,
            bg=t["bg_panel"],
            fg=fg_panel,
            selectcolor=t["bg_dark"],
            activebackground=t["bg_panel"],
            activeforeground=fg_panel,
        )
        cb_bak.pack(anchor="w", padx=(170, 0), pady=(0, 6))

        # 2. Project / Mod Root Folder (BepInEx, MelonLoader, XUAT, custom)
        def _browse_project():
            init_d = ent_project.get().strip() or self._get_project_display_path()
            d = filedialog.askdirectory(initialdir=init_d, title="Select Game Folder")
            if d:
                ent_project.delete(0, tk.END)
                ent_project.insert(0, d)

        def _open_project_folder_ui():
            b = ent_project.get().strip()
            if b and Path(b).exists():
                subprocess.Popen(["explorer.exe", str(b)])
            else:
                messagebox.showinfo("Game Folder", "Folder does not exist.")

        r2, ent_project = make_row(content, "Game Folder:", browse_cmd=_browse_project, open_cmd=_open_project_folder_ui)
        cur_proj = self._get_project_display_path(browse=False)
        ent_project.insert(0, cur_proj)

        lbl_proj_hint = tk.Label(
            content,
            text=r"Game install or BepInEx\Translation\en\Text folder.",
            font=("Segoe UI", 8),
            bg=t["bg_panel"],
            fg=t["fg_muted"]
        )
        lbl_proj_hint.pack(anchor="w", padx=(170, 0), pady=(0, 6))

        # 3. Universal Datamine Tool
        def _browse_datamine():
            f = filedialog.askopenfilename(
                title="Select Datamine Tool",
                filetypes=[("Executables & Scripts", "*.exe;*.py;*.bat;*.cmd"), ("All Files", "*.*")]
            )
            if f:
                ent_datamine.delete(0, tk.END)
                ent_datamine.insert(0, f)

        r3, ent_datamine = make_row(content, "Datamine Tool:", browse_cmd=_browse_datamine)
        if self.datamine_exe:
            ent_datamine.insert(0, str(self.datamine_exe))

        # 4. Notepad++ Path
        def _browse_npp():
            f = filedialog.askopenfilename(
                title="Select Notepad++ Executable",
                filetypes=[("Executables", "*.exe"), ("All Files", "*.*")]
            )
            if f:
                ent_npp.delete(0, tk.END)
                ent_npp.insert(0, f)

        r4, ent_npp = make_row(content, "Notepad++ Executable:", browse_cmd=_browse_npp)
        if self.notepadpp_path:
            ent_npp.insert(0, str(self.notepadpp_path))

        # 5. External Text Editor
        def _browse_editor():
            f = filedialog.askopenfilename(
                title="Select External Text Editor",
                filetypes=[("Executables & Scripts", "*.exe;*.bat;*.cmd"), ("All Files", "*.*")]
            )
            if f:
                ent_editor.delete(0, tk.END)
                ent_editor.insert(0, f)

        r5, ent_editor = make_row(content, "External Text Editor:", browse_cmd=_browse_editor)
        if self.external_editor_path:
            ent_editor.insert(0, str(self.external_editor_path))

        # Separator & File references
        ttk.Separator(content, orient="horizontal").pack(fill="x", pady=10)

        # 6. Config File
        r_cfg = tk.Frame(content, bg=t["bg_panel"])
        r_cfg.pack(fill="x", pady=2)
        tk.Label(r_cfg, text="Config File:", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=t["fg_muted"], width=24, anchor="w").pack(side="left")
        ttk.Button(r_cfg, text="Reveal", style="Small.TButton", command=lambda: subprocess.Popen(["explorer.exe", f"/select,{_legacy_config_path}"])).pack(side="right", padx=(4, 0))
        tk.Label(r_cfg, text=str(_legacy_config_path), font=("Consolas", 8), bg=t["bg_panel"], fg=fg_panel, anchor="w").pack(side="left", fill="x", expand=True)

        # 7. Debug Log
        r_log = tk.Frame(content, bg=t["bg_panel"])
        r_log.pack(fill="x", pady=2)
        tk.Label(r_log, text="Debug Log:", font=("Segoe UI", 9, "bold"), bg=t["bg_panel"], fg=t["fg_muted"], width=24, anchor="w").pack(side="left")
        ttk.Button(r_log, text="Open", style="Small.TButton", command=self._on_open_debug_log_file).pack(side="right", padx=(4, 0))
        tk.Label(r_log, text=str(_legacy_debug_log_path), font=("Consolas", 8), bg=t["bg_panel"], fg=fg_panel, anchor="w").pack(side="left", fill="x", expand=True)

        # Buttons at bottom
        def _safe_close(_e: Optional[tk.Event] = None) -> None:
            _legacy_safe_grab_release(dlg)
            if dlg.winfo_exists():
                dlg.destroy()
            if previous_grab is not None and previous_grab.winfo_exists():
                previous_grab.grab_set()

        def _save_and_close():
            if var_use_default_bak.get():
                self.backup_folder = None
            else:
                b_val = ent_backup.get().strip()
                self.backup_folder = Path(b_val) if b_val else None

            proj_val = ent_project.get().strip()
            if proj_val:
                p = Path(proj_val)
                self._set_project_folder(p)
            else:
                self.project_folder = None
                self.bepinex_project_folder = None
                self.xuat_search_roots = []
                self._refresh_xuat_index_async(show_progress=False)
            if self.scope_var.get() == "project":
                self._sync_scope_widgets()

            dm_val = ent_datamine.get().strip()
            self.datamine_exe = Path(dm_val) if dm_val else None

            npp_val = ent_npp.get().strip()
            self.notepadpp_path = Path(npp_val) if npp_val else None

            ed_val = ent_editor.get().strip()
            self.external_editor_path = Path(ed_val) if ed_val else None

            self._save_user_prefs()
            self.lbl_status.config(text="Updated paths and backup configuration.")
            self.show_toast("Paths and backup settings saved successfully!")
            _safe_close()
            modal = vars(self).get("_options_modal")
            if modal and modal.window is previous_grab and modal._active_category == "paths":
                modal.show_category("paths")
            messagebox.showinfo(
                "Settings Saved",
                "Paths, backups, and preferences have been saved successfully.",
                parent=previous_grab or self,
            )

        dlg.protocol("WM_DELETE_WINDOW", _safe_close)
        dlg.bind("<Escape>", _safe_close)

        ttk.Button(btn_bar, text="Cancel", style="TButton", command=_safe_close).pack(side="right", padx=4)
        ttk.Button(btn_bar, text="Save & Apply", style="Pink.TButton", command=_save_and_close).pack(side="right", padx=4)

    # ------------------------------------------------------------------
    # E. .unity3d file association
    # ------------------------------------------------------------------

    def on_register_unity3d_association(self) -> None:
        """Register or verify .unity3d file association for current Windows user (#8)."""
        if sys.platform != "win32":
            messagebox.showinfo(
                "Windows Only",
                ".unity3d file association is available only on Windows.",
            )
            return
        _legacy_script_dir = resolve_legacy_symbol("SCRIPT_DIR", _DEFAULT_SCRIPT_DIR)
        bat_path = Path(sys.executable) if getattr(sys, "frozen", False) else _legacy_script_dir / "misora.bat"
        if not bat_path.exists():
            messagebox.showerror("Association Error", f"Cannot find {bat_path}")
            return

        cmd_str = f'"{bat_path}" "%1"'
        try:
            already_registered = False
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\.unity3d") as key:
                    val, _ = winreg.QueryValueEx(key, "")
                    if val == "Misora.Unity3dBundle":
                        already_registered = True
            except OSError:
                pass

            if already_registered:
                ans = messagebox.askyesno(
                    ".unity3d File Association",
                    ".unity3d files are currently associated with Misora.\n\nDo you want to unregister (remove) this association?"
                )
                if ans:
                    try:
                        # Remove only Misora-owned ProgID keys. The shared .unity3d
                        # extension key may contain other applications' OpenWithList.
                        prog_id_keys = (
                            r"Software\Classes\Misora.Unity3dBundle\shell\open\command",
                            r"Software\Classes\Misora.Unity3dBundle\shell\open",
                            r"Software\Classes\Misora.Unity3dBundle\shell",
                            r"Software\Classes\Misora.Unity3dBundle",
                        )
                        for subkey in prog_id_keys:
                            try:
                                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, subkey)
                            except FileNotFoundError:
                                pass

                        try:
                            with winreg.OpenKey(
                                winreg.HKEY_CURRENT_USER,
                                r"Software\Classes\.unity3d",
                                0,
                                winreg.KEY_SET_VALUE,
                            ) as extension_key:
                                try:
                                    extension_value, _ = winreg.QueryValueEx(extension_key, "")
                                except FileNotFoundError:
                                    extension_value = None
                                if extension_value == "Misora.Unity3dBundle":
                                    winreg.DeleteValue(extension_key, "")
                        except FileNotFoundError:
                            pass

                        self.show_toast("✓ Removed .unity3d file association")
                        messagebox.showinfo("Success", ".unity3d association removed successfully.")
                    except Exception as exc:
                        self.logger.exception("Failed to remove .unity3d association:", exc)
                        messagebox.showerror("Error", f"Failed to remove association:\n{exc}")
                return

            ans = messagebox.askyesno(
                "Register .unity3d File Association",
                f"Associate .unity3d story files with Misora for the current user?\n\nTarget launcher:\n{bat_path}\n\nThis does not require Administrator privileges."
            )
            if not ans:
                return

            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\.unity3d") as k1:
                winreg.SetValueEx(k1, "", 0, winreg.REG_SZ, "Misora.Unity3dBundle")

            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\Misora.Unity3dBundle") as k2:
                winreg.SetValueEx(k2, "", 0, winreg.REG_SZ, "Unity3D Story Bundle (Misora)")

            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\Misora.Unity3dBundle\shell\open\command") as k3:
                winreg.SetValueEx(k3, "", 0, winreg.REG_SZ, cmd_str)

            try:
                ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, 0, 0)
            except Exception:
                pass

            self.logger.info("Config", "Registered .unity3d file association for HKCU")
            self.show_toast("✓ Registered .unity3d file association")
            messagebox.showinfo("Success", ".unity3d story bundles are now associated with Misora!")
        except Exception as exc:
            self.logger.exception("Failed to register .unity3d association:", exc)
            messagebox.showerror("Registration Failed", f"Could not write registry keys:\n{exc}")
