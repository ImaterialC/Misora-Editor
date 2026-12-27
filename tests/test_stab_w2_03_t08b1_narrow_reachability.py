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
        """minsize(620, 560) honors h_paned 602px floor while permitting 946, 768, and 620 widths."""
        app = self.app
        min_w, min_h = app.minsize()
        self.assertEqual((min_w, min_h), (620, 560))
        left_min = int(app.h_paned.panecget(app.left_frame, "minsize"))
        right_min = int(app.h_paned.panecget(app.right_frame, "minsize"))
        sash_w = int(app.h_paned.cget("sashwidth"))
        h_floor = left_min + right_min + sash_w + 16
        self.assertGreaterEqual(min_w, h_floor)
        self.assertLessEqual(min_w, 768)

        for req_w, req_h in ((946, 720), (768, 720), (620, 560)):
            app.geometry(f"{req_w}x{req_h}+40+40")
            app.update_idletasks()
            app.update()
            self.assertEqual(app.winfo_width(), req_w, f"Width {req_w} must not be forced back")
            self.assertEqual(app.winfo_height(), req_h, f"Height {req_h} must not be forced back")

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
        """PA-01: rails collapse < 1000px; Row 1 keeps labels; Row 3/4 & footer compact < 760px."""
        app = self.app

        app.geometry("1280x820+40+40")
        app.update_idletasks()
        app.update()
        self.assertFalse(app._pa01_narrow_mode)
        self.assertFalse(app._pa01_compact_mode)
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

        for geo, expect_compact in (("946x720+40+40", False), ("768x720+40+40", False), ("620x560+40+40", True)):
            app.geometry(geo)
            app.update_idletasks()
            app.update()
            self.assertTrue(app._pa01_narrow_mode, f"{geo} should activate PA-01 snap mode")
            self.assertEqual(app._pa01_compact_mode, expect_compact, f"{geo} compact mode mismatch")
            self.assertTrue(app._dock_collapsed, f"{geo} should collapse the left dock")
            self.assertEqual(app.left_rail.winfo_manager(), "pack")
            self.assertEqual(app.right_rail.winfo_manager(), "pack")

            # Row 1 NEVER collapses to icon-only at 768px or 620px.
            self.assertEqual(app.btn_prev.cget("text"), "Prev")
            self.assertEqual(app.btn_next.cget("text"), "Next")
            self.assertIn("Box ", app.lbl_box_counter.cget("text"))
            self.assertEqual(app.cb_compiled.cget("text"), "Preview")
            self.assertIn(app.cb_cont.cget("text"), ("Dialogue", "All Script"))

            # Footer adapts < 760px and restores >= 760px while keeping Dialogue Box tooltip,
            # and remains vertically/horizontally reachable inside the window.
            if expect_compact:
                self.assertEqual(app.cb_sync_xuat.cget("text"), "Sync XUAT")
                self.assertEqual(app.btn_revert.cget("text"), "Revert")
                self.assertEqual(app.btn_save.cget("text"), "Inject")
            else:
                self.assertEqual(app.cb_sync_xuat.cget("text"), "Also update matching XUAT .txt dictionary on Save")
                self.assertEqual(app.btn_revert.cget("text"), " Revert Box")
                self.assertEqual(app.btn_save.cget("text"), " Inject / Export... (Ctrl+Shift+S)")
            self.assertIn("dialogue box", app.btn_revert._tooltip.text.lower())
            self._assert_widget_reachable(app.btn_save, f"btn_save@{geo}", min_width=30)
            self._assert_widget_reachable(app.btn_revert, f"btn_revert@{geo}", min_width=30)
            self._assert_widget_reachable(app.cb_sync_xuat, f"cb_sync_xuat@{geo}", min_width=30)
            self.assertLessEqual(
                app.btn_save.winfo_rooty() + app.btn_save.winfo_height(),
                app.winfo_rooty() + app.winfo_height(),
                f"footer clipped below bottom at {geo}",
            )
            self.assertLessEqual(
                app.btn_ribbon_redo.winfo_rootx() + app.btn_ribbon_redo.winfo_width(),
                app.actions_bar.winfo_rootx() + app.actions_bar.winfo_width(),
                f"Row 3 Redo clipped right at {geo}",
            )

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
                self.assertGreater(app.gd_header.winfo_height(), app.edit_toolbar_row.winfo_height())
                self.assertGreater(app.edit_toolbar_row.winfo_height(), app.ribbon_actions_row.winfo_height())
                if expect_compact:
                    for name in app._pa01_adaptive_button_names:
                        widget = getattr(app, name)
                        if widget.winfo_class() in {"Button", "Checkbutton"} and str(widget.cget("image")):
                            image_width = int(widget.tk.call("image", "width", str(widget.cget("image"))))
                            tier_pady = int(getattr(widget, "_pa01_pady", 0) or 0)
                            min_px_w = 26 if tier_pady >= 4 else 24
                            with self.subTest(geometry=geo, widget=name):
                                self.assertEqual(int(widget.cget("width")), max(min_px_w, image_width + 8))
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
                    # Row 4 compact square footprint (>= 24px wide and >= button_height, equal child heights)
                    r4_heights = set()
                    for r4_btn in (
                        app.btn_player, app.btn_color, app.btn_grad, app.btn_clear_color,
                        app.btn_ruby, app.btn_size, *app.btn_format_buttons.values(),
                    ):
                        if r4_btn.winfo_ismapped():
                            self.assertGreaterEqual(r4_btn.winfo_width(), 24)
                            self.assertGreaterEqual(r4_btn.winfo_width(), r4_btn.winfo_height())
                            if r4_btn is not app.btn_player:
                                r4_heights.add(r4_btn.winfo_height())
                    self.assertEqual(len(r4_heights), 1, f"Row 4 ribbon children must share equal height: {r4_heights}")
                else:
                    self.assertEqual(app.btn_box_select_toggle.cget("text"), "Select")
                    self.assertEqual(app.btn_box_cut.cget("text"), "Cut")
                    self.assertEqual(app.btn_box_copy.cget("text"), "Copy")
                    self.assertEqual(app.btn_box_insert.cget("text"), "Insert")
                    self.assertEqual(app.btn_box_replace.cget("text"), "Replace")
                    self.assertEqual(int(app.btn_format_buttons["Sub"].cget("width")), 0)
            finally:
                app.var_show_ngui_ribbon.set(prev_ribbon)
                app._on_toggle_ngui_ribbon()
                app.update_idletasks()

            # Grid tracks must remain non-overlapping at all snapped widths.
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
        self.assertFalse(app._side_drawer_visible)
        self.assertEqual(app.left_rail.winfo_manager(), "")
        self.assertEqual(app.right_rail.winfo_manager(), "pack")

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

        src_path = REPO_ROOT / "ui" / "kernels" / "adv_host_kernel.py"
        src = src_path.read_text(encoding="utf-8-sig")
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
        host_src = (REPO_ROOT / "misora.py").read_text(encoding="utf-8-sig")
        host_tree = ast.parse(host_src)
        app = next(node for node in host_tree.body if isinstance(node, ast.ClassDef) and node.name == "MisoraApp")
        wrapper = next(node for node in app.body if isinstance(node, ast.FunctionDef) and node.name == "_redraw_pixel_rulers")
        self.assertIn(
            "adv_host_kernel._redraw_pixel_rulers(self)",
            ast.get_source_segment(host_src, wrapper) or "",
        )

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

    def test_08_right_rail_wide_close_reopen_symmetry_and_narrow_auto_collapse(self) -> None:
        """Right rail stays visible when drawer is closed at all widths and keeps left panel open on wide screens."""
        app = self.app

        app.geometry("1280x820+40+40")
        app.update_idletasks()
        app.update()
        self.assertFalse(app._pa01_narrow_mode)
        self.assertFalse(app._dock_collapsed)
        self.assertFalse(app._side_drawer_visible)
        self.assertEqual(app.right_rail.winfo_manager(), "pack")
        self._assert_widget_reachable(app.right_rail, "right_rail@1280", min_width=24)
        self._assert_widget_reachable(app.btn_rail_mtl, "btn_rail_mtl@1280", min_width=20)
        self._assert_widget_reachable(app.btn_rail_options, "btn_rail_options@1280", min_width=16)

        # Wide screen: opening drawer via right_rail hides right_rail and keeps left panel open
        app.btn_rail_mtl.invoke()
        app.update_idletasks()
        app.update()
        self.assertTrue(app._side_drawer_visible)
        self.assertEqual(app._side_drawer_tab, "mtl")
        self.assertFalse(app._dock_collapsed, "wide right_rail must NOT auto-close left panel")
        self.assertEqual(app.right_rail.winfo_manager(), "")

        # Wide screen: closing drawer via X button restores right_rail so user can reopen it
        app.btn_close_drawer.invoke()
        app.update_idletasks()
        app.update()
        self.assertFalse(app._side_drawer_visible)
        self.assertEqual(app.right_rail.winfo_manager(), "pack")
        self._assert_widget_reachable(app.btn_rail_ai, "btn_rail_ai@1280-after-close", min_width=16)

        # Reopen via right_rail again while wide
        app.btn_rail_ai.invoke()
        app.update_idletasks()
        app.update()
        self.assertTrue(app._side_drawer_visible)
        self.assertEqual(app._side_drawer_tab, "ai_prompt")
        self.assertFalse(app._dock_collapsed)
        self.assertEqual(app.right_rail.winfo_manager(), "")

        # Close drawer, verify right_rail Options button does not close left panel on wide screen
        app.btn_close_drawer.invoke()
        app.update_idletasks()
        app.update()
        self.assertEqual(app.right_rail.winfo_manager(), "pack")
        app.btn_rail_options.invoke()
        app.update_idletasks()
        app.update()
        self.assertFalse(app._dock_collapsed)
        self.assertIsNotNone(app._options_modal)
        app._options_modal.close()
        app.update_idletasks()
        app.update()

        # Narrow screen: right_rail buttons auto-close left panel if open, then hide right_rail while drawer is open
        app.geometry("946x720+40+40")
        app.update_idletasks()
        app.update()
        self.assertTrue(app._pa01_narrow_mode)
        self.assertTrue(app._dock_collapsed)
        self.assertEqual(app.right_rail.winfo_manager(), "pack")

        # Temporarily expand left panel in narrow mode, then click right_rail MTL -> auto-closes left panel
        app._set_left_panel_visible(True)
        app.update_idletasks()
        app.update()
        self.assertFalse(app._dock_collapsed)
        app.btn_rail_mtl.invoke()
        app.update_idletasks()
        app.update()
        self.assertTrue(app._dock_collapsed, "narrow right_rail must auto-close left panel")
        self.assertTrue(app._side_drawer_visible)
        self.assertEqual(app.right_rail.winfo_manager(), "")

        # Closing drawer in narrow mode brings right_rail back
        app.btn_close_drawer.invoke()
        app.update_idletasks()
        app.update()
        self.assertFalse(app._side_drawer_visible)
        self.assertEqual(app.right_rail.winfo_manager(), "pack")

        # Restore wide geometry for clean teardown
        app.geometry("1280x820+40+40")
        app.update_idletasks()
        app.update()
        self.assertFalse(app._pa01_narrow_mode)
        self.assertEqual(app.right_rail.winfo_manager(), "pack")


if __name__ == "__main__":
    unittest.main()
