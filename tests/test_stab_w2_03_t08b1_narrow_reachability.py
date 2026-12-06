#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_stab_w2_03_t08b1_narrow_reachability.py
===================================================
Regression suite for STAB-W2-03 (T-08b-1 / MAP-043, MAP-045, MAP-046):
  - Lowered MisoraApp.minsize(720, 620) honoring h_paned 602px floor while
    allowing 946x720 (100% DPI) and 768x720 (125% DPI) snap-half widths.
  - Bottom action_bar critical-first pack priority (btn_save -> btn_revert ->
    cb_sync_xuat -> lbl_status with width=1, anchor="w", expand=True) keeping
    Save/Revert reachable even with 200-char status + active status_progress_bar.
  - Top gd_header view_group (All Script / Preview) reachability with dock
    collapsed and preserved test_v15_s04 horizontal X-order.
  - MAP-045 withdrawn-root cb_dialogue_select single-pack idempotency and exact
    live winfo_ismapped() site disposition (3 _redraw_pixel_rulers lines kept).
  - STAB-W2-02 sanitize_window_geometry() snap-half interoperability.
  - Uses ONE shared real MAPPED MisoraApp(restore_session=False, show_splash=False)
    root at +40+40 in setUpClass/tearDownClass.
"""

from __future__ import annotations

import ast
import gc
import shutil
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import misora  # noqa: E402
from core.story_ast import Record, StoryDocument  # noqa: E402


class TestStabW203T08b1NarrowReachability(unittest.TestCase):
    """Mapped shared-root bbox and MAP-045 regression tests for STAB-W2-03."""

    tmp_dir: Path
    config_path: Path
    orig_config_path: Path
    patches: list
    app: misora.MisoraApp

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = Path(tempfile.mkdtemp(prefix="misora_w2_03_"))
        cls.config_path = cls.tmp_dir / "misora_config.json"
        cls.config_path.write_text("{}", encoding="utf-8")
        cls.orig_config_path = misora.CONFIG_PATH
        cls.patches = [
            patch.object(misora, "CONFIG_PATH", cls.config_path),
            patch.object(misora.messagebox, "askyesno", return_value=True),
            patch.object(misora.messagebox, "askyesnocancel", return_value=False),
            patch.object(misora.messagebox, "showinfo", return_value=None),
            patch.object(misora.messagebox, "showwarning", return_value=None),
            patch.object(misora.messagebox, "showerror", return_value=None),
        ]
        for p in cls.patches:
            p.start()
        try:
            cls.app = misora.MisoraApp(restore_session=False, show_splash=False)
            cls.app._test_bypass_dialogs = True
            cls.app.backup_folder = str(cls.tmp_dir / "backups")
            cls.app.geometry("1280x820+40+40")
            cls.app.update_idletasks()
            cls.app.update()
        except Exception:
            for p in reversed(cls.patches):
                try:
                    p.stop()
                except Exception:
                    pass
            misora.CONFIG_PATH = cls.orig_config_path
            shutil.rmtree(cls.tmp_dir, ignore_errors=True)
            raise

    @classmethod
    def tearDownClass(cls) -> None:
        app = getattr(cls, "app", None)
        if app is not None:
            try:
                if hasattr(app, "logger") and app.logger:
                    app.logger.close()
            except Exception:
                pass
            try:
                for job_id in app.tk.call("after", "info"):
                    try:
                        app.after_cancel(job_id)
                    except Exception:
                        pass
            except Exception:
                pass
            try:
                app.destroy()
            except Exception:
                pass
        tk._default_root = None
        for p in reversed(getattr(cls, "patches", [])):
            try:
                p.stop()
            except Exception:
                pass
        misora.CONFIG_PATH = cls.orig_config_path
        shutil.rmtree(cls.tmp_dir, ignore_errors=True)
        gc.collect()

    @staticmethod
    def _sample_doc() -> StoryDocument:
        return StoryDocument([
            Record(cmd_id=0, cmd_name="title", args=["Story Title"]),
            Record(cmd_id=1, cmd_name="outline", args=["Story Summary"]),
            Record(cmd_id=6, cmd_name="print", args=["Pecorine", "おはよう！"]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "主さま、準備は整っております。"]),
        ])

    def setUp(self) -> None:
        app = self.app
        if app.state() != "normal":
            app.deiconify()
        if getattr(app, "_dock_collapsed", False):
            app._toggle_dock_collapse()
        if app.var_continuous_view.get():
            app.var_continuous_view.set(False)
            app._on_toggle_continuous_view()
        if app.var_preview_compiled.get():
            app.var_preview_compiled.set(False)
            app._on_toggle_preview_compiled()
        if app.var_select_box_mode.get():
            app.var_select_box_mode.set(False)
            app._on_toggle_select_box_mode()
        if app.status_progress_bar.winfo_manager():
            app.status_progress_bar.pack_forget()
        app.lbl_status.config(text=app._default_status_text)

        doc = self._sample_doc()
        fpath = self.tmp_dir / "w2_03_sample.unity3d"
        app.open_documents.clear()
        app.open_documents[fpath] = {"doc": doc, "plain_text": ""}
        app.current_file_path = fpath
        app.current_doc = doc
        app.current_box_idx = 0
        app.is_box0_active = False
        app.is_dirty = False
        app._update_views()
        app.geometry("1280x820+40+40")
        app.update_idletasks()
        app.update()

    def tearDown(self) -> None:
        app = self.app
        if app.status_progress_bar.winfo_manager():
            app.status_progress_bar.pack_forget()
        app.lbl_status.config(text=app._default_status_text)
        if app.state() != "normal":
            app.deiconify()
            app.update_idletasks()
            app.update()

    def _assert_widget_reachable(self, widget: tk.Widget, name: str, min_width: int = 2) -> None:
        app = self.app
        self.assertEqual(app.winfo_ismapped(), 1, "MisoraApp root must stay mapped for bbox checks")
        self.assertTrue(widget.winfo_exists(), f"{name} must exist")
        self.assertNotEqual(widget.winfo_manager(), "", f"{name} must remain managed")
        w = widget.winfo_width()
        self.assertGreaterEqual(w, min_width, f"{name} width={w} must be >= {min_width}")
        root_left = app.winfo_rootx()
        root_right = root_left + app.winfo_width()
        rx = widget.winfo_rootx()
        right = rx + w
        self.assertGreaterEqual(rx, root_left, f"{name} clipped left: rx={rx} < root_left={root_left}")
        self.assertLessEqual(right, root_right, f"{name} clipped right: right={right} > root_right={root_right}")

    def test_01_minsize_honors_hpaned_floor_and_allows_snap_widths(self) -> None:
        """minsize(720, 620) honors h_paned 602px floor while permitting 946x720 and 768x720."""
        app = self.app
        min_w, min_h = app.minsize()
        self.assertEqual((min_w, min_h), (720, 620))
        left_min = int(app.h_paned.panecget(app.left_frame, "minsize"))
        right_min = int(app.h_paned.panecget(app.right_frame, "minsize"))
        sash_w = int(app.h_paned.cget("sashwidth"))
        h_floor = left_min + right_min + sash_w + 16
        self.assertGreaterEqual(min_w, h_floor)
        self.assertLessEqual(min_w, 768)

        for req_w in (946, 768):
            app.geometry(f"{req_w}x720+40+40")
            app.update_idletasks()
            app.update()
            self.assertEqual(app.winfo_width(), req_w, f"Width {req_w} must not be forced back to 980")

    def test_02_snap_half_946x720_status_bar_and_progress_bar_reachability(self) -> None:
        """At 946x720 with 200-char status + active progress bar, all bottom actions stay inside bounds."""
        app = self.app
        long_msg = "X" * 200
        app.geometry("946x720+40+40")
        app.set_status(long_msg)
        app.status_progress_bar.pack(side="left", padx=(4, 8), pady=4, after=app.lbl_status)
        app.update_idletasks()
        app.update()

        self.assertEqual(app.lbl_status.cget("text"), long_msg)
        for name, widget in (
            ("btn_save", app.btn_save),
            ("btn_revert", app.btn_revert),
            ("cb_sync_xuat", app.cb_sync_xuat),
            ("status_progress_bar", app.status_progress_bar),
            ("lbl_status", app.lbl_status),
        ):
            self._assert_widget_reachable(widget, name, min_width=2)

    def test_03_narrow_768x720_critical_actions_reachability(self) -> None:
        """At 768x720 with 200-char status + active progress bar, Save and Revert stay reachable."""
        app = self.app
        long_msg = "Y" * 200
        app.geometry("768x720+40+40")
        app.set_status(long_msg)
        app.status_progress_bar.pack(side="left", padx=(4, 8), pady=4, after=app.lbl_status)
        app.update_idletasks()
        app.update()

        self.assertEqual(app.lbl_status.cget("text"), long_msg)
        self._assert_widget_reachable(app.btn_save, "btn_save", min_width=40)
        self._assert_widget_reachable(app.btn_revert, "btn_revert", min_width=40)
        self._assert_widget_reachable(app.lbl_status, "lbl_status", min_width=2)
        self._assert_widget_reachable(app.status_progress_bar, "status_progress_bar", min_width=2)

    def test_04_pa01_snap_rails_centered_navigation_and_adaptive_controls(self) -> None:
        """PA-01: centered navigation and compact side rails stay reachable at 946px and 768px."""
        app = self.app

        app.geometry("1280x820+40+40")
        app.update_idletasks()
        app.update()
        self.assertFalse(app._pa01_narrow_mode)
        self.assertEqual(app.view_group.master, app.header_left)
        self.assertEqual(app.nav_capsule.master, app.header_center)
        self.assertEqual(app.btn_prev.master, app.nav_capsule)
        self.assertEqual(app.btn_next.master, app.nav_capsule)
        nav_center = (app.btn_prev.winfo_rootx() + app.btn_next.winfo_rootx() + app.btn_next.winfo_width()) / 2
        header_center = app.header_center.winfo_rootx() + app.header_center.winfo_width() / 2
        self.assertLessEqual(abs(nav_center - header_center), 6)
        parent_center = app.gd_header.winfo_rootx() + app.gd_header.winfo_width() / 2
        self.assertLessEqual(abs(header_center - parent_center), 6, "wide-grid navigation must be centered in the entire header")
        for name in app._pa01_adaptive_button_names:
            widget = getattr(app, name)
            if widget.winfo_class() in {"Button", "Checkbutton"} and str(widget.cget("image")):
                image_width = int(widget.tk.call("image", "width", str(widget.cget("image"))))
                self.assertEqual(int(widget.cget("width")), 0, f"{name} must use natural pixel width on wide layout")
                self.assertGreater(widget.winfo_reqwidth(), image_width, f"{name} must not clip its source image on wide layout")
        self.assertEqual(app.header_center.winfo_manager(), "grid")
        self.assertEqual(app.header_center.place_info(), {})
        self.assertEqual(app.btn_translate.winfo_manager(), "")
        self.assertEqual(app.btn_ai_prompt.winfo_manager(), "")

        for geo in ("946x720+40+40", "768x720+40+40"):
            app.geometry(geo)
            app.update_idletasks()
            app.update()
            self.assertTrue(app._pa01_narrow_mode, f"{geo} should activate PA-01 snap mode")
            self.assertTrue(app._dock_collapsed, f"{geo} should collapse the left dock")
            self.assertEqual(app.left_rail.winfo_manager(), "pack")
            self.assertEqual(app.right_rail.winfo_manager(), "pack")

            for name, widget in (
                ("view_group", app.view_group),
                ("center navigation", app.header_center),
                ("edit toolbar", app.edit_toolbar_row),
                ("metric pill", app.lbl_char_overflow),
            ):
                self._assert_widget_reachable(widget, f"{name}@{geo}", min_width=2)

            # Classic Tk image-bearing controls interpret width as PIXELS, not characters.
            prev_ribbon = bool(app.var_show_ngui_ribbon.get())
            app.var_show_ngui_ribbon.set(True)
            app._on_toggle_ngui_ribbon()
            app.update_idletasks()
            app.update()
            try:
                self._assert_widget_reachable(app.ribbon_actions_row, f"NGUI row@{geo}", min_width=2)
                self._assert_widget_reachable(app.btn_player, f"Player@{geo}", min_width=2)
                for name in app._pa01_adaptive_button_names:
                    widget = getattr(app, name)
                    if widget.winfo_class() in {"Button", "Checkbutton"} and str(widget.cget("image")):
                        image_width = int(widget.tk.call("image", "width", str(widget.cget("image"))))
                        with self.subTest(geometry=geo, widget=name):
                            self.assertEqual(int(widget.cget("width")), max(26, image_width + 8))
                            self.assertGreater(int(widget.cget("width")), 12)
                            self.assertGreater(
                                widget.winfo_reqwidth(), image_width,
                                "requested control width must exceed the source icon width",
                            )
                            if widget.winfo_ismapped():
                                self.assertGreater(
                                    widget.winfo_width(), image_width,
                                    "rendered control must exceed the source icon width and cannot pixel-clip it",
                                )
            finally:
                app.var_show_ngui_ribbon.set(prev_ribbon)
                app._on_toggle_ngui_ribbon()
                app.update_idletasks()
            self.assertLessEqual(int(app.btn_format_buttons["Sub"].cget("width")), 3)

            # Grid tracks must remain non-overlapping at both snapped widths.
            left_right = app.header_left.winfo_rootx() + app.header_left.winfo_width()
            center_left = app.header_center.winfo_rootx()
            center_right = center_left + app.header_center.winfo_width()
            right_left = app.header_right.winfo_rootx()
            self.assertLessEqual(left_right, center_left, f"header left/center overlap at {geo}")
            self.assertLessEqual(center_right, right_left, f"header center/right overlap at {geo}")

            for use_all_script in (False, True):
                app.var_continuous_view.set(use_all_script)
                app._on_toggle_continuous_view()
                app.update_idletasks()
                app.update()
                self._assert_widget_reachable(app.view_group, f"view mode@{geo}", min_width=24)
                self._assert_widget_reachable(app.cb_cont, f"All Script@{geo}", min_width=2)
                self._assert_widget_reachable(app.cb_compiled, f"Preview@{geo}", min_width=2)

        app.var_continuous_view.set(False)
        app._on_toggle_continuous_view()
        app.geometry("1280x820+40+40")
        app.update_idletasks()
        app.update()
        self.assertFalse(app._pa01_narrow_mode)
        self.assertFalse(app._dock_collapsed)
        self.assertEqual(app.left_rail.winfo_manager(), "")
        self.assertEqual(app.right_rail.winfo_manager(), "")

    def test_05_wide_1280x820_visual_order_preserved(self) -> None:
        """At 1280x820, action_bar maintains lbl_status < cb_sync_xuat < btn_revert < btn_save."""
        app = self.app
        for name, widget in (
            ("lbl_status", app.lbl_status),
            ("cb_sync_xuat", app.cb_sync_xuat),
            ("btn_revert", app.btn_revert),
            ("btn_save", app.btn_save),
        ):
            self._assert_widget_reachable(widget, name, min_width=20)

        self.assertLess(app.lbl_status.winfo_rootx(), app.cb_sync_xuat.winfo_rootx())
        self.assertLess(app.cb_sync_xuat.winfo_rootx(), app.btn_revert.winfo_rootx())
        self.assertLess(app.btn_revert.winfo_rootx(), app.btn_save.winfo_rootx())

    def test_06_map045_withdrawn_select_box_and_ruler_disposition(self) -> None:
        """MAP-045: withdrawn always-active selector stays single-packed in the default fallback strip."""
        app = self.app
        self.assertFalse(app.var_select_box_mode.get())
        self.assertEqual(app.cb_sel_box_fallback.winfo_manager(), "pack")
        app.update_idletasks()
        app.update()
        self.assertEqual(app.cb_sel_box_fallback.winfo_ismapped(), 1)
        self.assertEqual(app.cb_dialogue_select.winfo_manager(), "canvas")

        app.withdraw()
        app.update_idletasks()
        self.assertEqual(app.cb_sel_box_fallback.winfo_ismapped(), 0)
        for _ in range(3):
            app._update_dialogue_select_box_ui()
        self.assertEqual(app.cb_sel_box_fallback.winfo_manager(), "pack")
        self.assertEqual(app.cb_dialogue_select.winfo_manager(), "canvas")

        app.deiconify()
        app.update_idletasks()
        app.update()
        self.assertEqual(app.cb_sel_box_fallback.winfo_ismapped(), 1)

        src = (REPO_ROOT / "misora.py").read_text(encoding="utf-8-sig")
        tree = ast.parse(src)
        hits: list[tuple[int, str]] = []
        method_spans: list[tuple[int, int, str]] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and hasattr(node, "end_lineno"):
                method_spans.append((node.lineno, node.end_lineno or node.lineno, node.name))

        def _owner(ln: int) -> str:
            cands = [(end - start, name) for start, end, name in method_spans if start <= ln <= end]
            return min(cands)[1] if cands else "<module>"

        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "winfo_ismapped":
                hits.append((node.lineno, _owner(node.lineno)))

        self.assertEqual(len(hits), 4, f"Expected 4 winfo_ismapped calls in _redraw_pixel_rulers, got {hits}")
        self.assertEqual(len({ln for ln, _ in hits}), 3, f"Expected 3 source lines, got {hits}")
        self.assertTrue(all(fn == "_redraw_pixel_rulers" for _, fn in hits), f"Unexpected owner(s): {hits}")

    def test_07_w202_sanitize_geometry_snap_half_interop(self) -> None:
        """STAB-W2-02 sanitize_window_geometry preserves snap-half geometries alongside minsize(720, 620)."""
        wa = (0, 0, 1920, 1040)
        for sample in ("946x720+0+0", "946x720+974+0", "768x720+0+0"):
            with self.subTest(sample=sample):
                self.assertEqual(
                    misora.sanitize_window_geometry(sample, 1920, 1080, work_area=wa),
                    sample,
                )
        self.assertLessEqual(self.app.minsize()[0], 768)


if __name__ == "__main__":
    unittest.main()
