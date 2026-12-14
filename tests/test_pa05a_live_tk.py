"""Windows live Tk contract. PA05A_CAPTURE_DIR enables Win32 evidence collection."""
import ctypes
import gc
import os
from pathlib import Path
import sys
import tempfile
import time
import tkinter as tk
import unittest
from unittest.mock import patch
import weakref

import misora
from core.story_ast import Record, StoryDocument
from core.xuat_cleanup import _build_archive_header
from core.text_encoding import detect_encoding_and_decode
from core.xuat_index import CacheSnapshot, CacheSources, ScanHealth, build_xuat_index, read_indexed_source
from ui.xuat_cache import Review, ENGINE, review_matches, lookup, card_valid


def capture(top, name, widget=None):
    if not os.getenv("PA05A_CAPTURE_DIR"):
        return
    from PIL import Image
    from ctypes import wintypes as w
    top.update()
    time.sleep(.12)
    top.update()
    print(name, top.winfo_width(), top.winfo_height(), top.winfo_ismapped())
    user, gdi = ctypes.windll.user32, ctypes.windll.gdi32
    user.GetParent.restype = w.HWND
    hwnd = w.HWND(user.GetParent(w.HWND(top.winfo_id())))
    rect = w.RECT()
    assert user.GetClientRect(hwnd, ctypes.byref(rect))
    width, height = rect.right, rect.bottom
    user.GetDC.restype = gdi.CreateCompatibleDC.restype = gdi.CreateCompatibleBitmap.restype = gdi.SelectObject.restype = w.HANDLE
    dc = w.HANDLE(user.GetDC(hwnd))
    mem = w.HANDLE(gdi.CreateCompatibleDC(dc))
    bmp = w.HANDLE(gdi.CreateCompatibleBitmap(dc, width, height))
    old = w.HANDLE(gdi.SelectObject(mem, bmp))
    try:
        assert user.PrintWindow(hwnd, mem, 3)
        gdi.SelectObject(mem, old)
        info = (ctypes.c_int * 10)(40, width, -height, 0x200001, 0, 0, 0, 0, 0, 0)
        data = ctypes.create_string_buffer(width * height * 4)
        assert gdi.GetDIBits(mem, bmp, 0, height, data, info, 0) == height
        image = Image.frombytes("RGB", (width, height), data.raw, "raw", "BGRX")
        if widget:
            x, y = widget.winfo_rootx() - top.winfo_rootx(), widget.winfo_rooty() - top.winfo_rooty()
            image = image.crop((x, y, x + widget.winfo_width(), y + widget.winfo_height()))
        if image.getextrema()[0][0] == image.getextrema()[0][1]:
            gdi.SelectObject(mem, bmp)
            assert user.PrintWindow(hwnd, mem, 1)
            gdi.SelectObject(mem, old)
            assert gdi.GetDIBits(mem, bmp, 0, height, data, info, 0) == height
            image = Image.frombytes("RGB", (width, height), data.raw, "raw", "BGRX")
            assert image.getextrema()[0][0] != image.getextrema()[0][1]
        folder = Path(os.environ["PA05A_CAPTURE_DIR"])
        folder.mkdir(parents=True, exist_ok=True)
        image.save(folder / (name + ".png"))
    finally:
        gdi.SelectObject(mem, old)
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(mem)
        user.ReleaseDC(hwnd, dc)


@unittest.skipUnless(sys.platform == "win32", "Windows live Tk")
class TestCacheTk(unittest.TestCase):
    def wait_for(self, app, predicate):
        deadline = time.monotonic() + 10
        while not predicate() and time.monotonic() < deadline:
            app.update()
            time.sleep(.02)
        self.assertTrue(predicate())

    def test_ntfs_junction(self):
        import _winapi
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            backup = base / "BackUp Translation"
            nested = backup / "story"
            other = base / "outside"
            nested.mkdir(parents=True)
            other.mkdir()
            for path in (nested, other):
                (path / "jp.txt").write_text("A=B")
            sources = CacheSources(False, backup)
            first = CacheSnapshot.build(sources, build_xuat_index([]))
            row, = first.lookup_provenance("A")
            nested.rename(backup / "original")
            try:
                _winapi.CreateJunction(str(other), str(nested))
            except OSError as exc:
                if exc.winerror in (5, 1314):
                    self.skipTest(f"NTFS junction denied: {exc!s}")
                raise
            try:
                self.assertTrue(os.path.isjunction(nested))
                with self.assertRaises(ValueError):
                    read_indexed_source(first.backup, row)
                scan = CacheSnapshot.build(sources, first.game, first)
                self.assertEqual(scan.backup.health, ScanHealth.EXCLUDED)
                self.assertEqual(len(scan.lookup_provenance("A")), 1)
                self.assertNotIn(row.file_path, scan.backup.file_rows)
            finally:
                nested.rmdir()

    def test_ntfs_symlink(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            backup = base / "BackUp Translation"
            real_file = backup / "real.txt"
            linked_file = backup / "linked.txt"
            outside_file = base / "outside.txt"
            linked_dir = backup / "linked_dir"
            outside_dir = base / "outside_dir"
            backup.mkdir(parents=True)
            outside_dir.mkdir()
            real_file.write_text("Real=Survives", encoding="utf8")
            linked_file.write_text("Link=Original", encoding="utf8")
            outside_file.write_text("Link=Outside", encoding="utf8")
            (outside_dir / "nested.txt").write_text("Dir=Outside", encoding="utf8")

            sources = CacheSources(False, backup)
            first = CacheSnapshot.build(sources, build_xuat_index([]))
            row = next(r for r in first.lookup_provenance("Link") if r.file_path == linked_file)
            linked_file.unlink()
            try:
                os.symlink(str(outside_file), str(linked_file))
                os.symlink(str(outside_dir), str(linked_dir), target_is_directory=True)
            except OSError as exc:
                if exc.winerror in (5, 1314):
                    self.skipTest(f"NTFS symlink denied (winerror={exc.winerror}): {exc!s}")
                raise
            try:
                self.assertTrue(os.path.islink(linked_file))
                self.assertTrue(os.path.islink(linked_dir))
                with self.assertRaises(ValueError):
                    read_indexed_source(first.backup, row)
                scan = CacheSnapshot.build(sources, first.game, first)
                self.assertEqual(scan.backup.health, ScanHealth.EXCLUDED)
                self.assertFalse(scan.lookup_provenance("Link"))
                self.assertFalse(scan.lookup_provenance("Dir"))
                self.assertEqual(scan.lookup_provenance("Real")[0].value, "Survives")
            finally:
                if linked_dir.is_symlink():
                    linked_dir.rmdir()
                if linked_file.is_symlink():
                    linked_file.unlink()

    def test_review_shutdown(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(misora, "CONFIG_PATH", Path(folder)/"prefs.json"):
            ref = self.shutdown(Path(folder))
            gc.collect()
            self.assertIsNone(ref())

    def shutdown(self, folder):
        app = misora.MisoraApp(restore_session=False, show_splash=False)
        errors = []
        app.report_callback_exception = lambda *exc: errors.append(str(exc[1]))
        try:
            game = folder / "Translation" / "en" / "Text"
            game.mkdir(parents=True)
            (game / "test.txt").write_text("A=B\nA=C")
            app.xuat_search_roots = [game]
            app.backup_folder, app.xuat_archive_dir = folder, folder / "archive"
            app._refresh_xuat_index_async()
            self.wait_for(app, lambda: not app._xuat_loading)
            app.current_doc = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["Yui", "A"])])
            items = [(1, lookup(app, app.current_doc.boxes[0]))]
            for mode in ("dialog", "parent", "app"):
                parent = tk.Toplevel(app)
                parent.app = app
                parent.grab_set()

                def close():
                    review = next(w for w in parent.winfo_children() if isinstance(w, Review))
                    {"dialog": review, "parent": parent, "app": app}[mode].destroy()

                parent.after(60, close)
                self.assertIsNone(review_matches(parent, items))
                if mode == "dialog":
                    self.assertIs(parent.grab_current(), parent)
                    parent.destroy()
            self.assertFalse(errors, errors)
            return weakref.ref(app)
        finally:
            if not getattr(app, "_destroyed", False):
                app.destroy()

    def test_cache(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(misora, "CONFIG_PATH", Path(folder)/"prefs.json"):
            for theme, preset in (("light", "Misora Purple & White"), ("dark", "Misora Classic (Dark)")):
                with self.subTest(theme=theme):
                    ref = self.exercise(Path(folder) / theme, theme, preset)
                    gc.collect()
                    self.assertIsNone(ref())

    def exercise(self, folder, theme, preset):
        def shot(top, name, widget=None):
            capture(top, f"r1-{theme}-{name}", widget)

        original = tk.Tk.__init__

        def start(root, *args, **kwargs):
            original(root, *args, **kwargs)
            root.tk.call("tk", "scaling", 120/72)

        with patch.object(tk.Tk, "__init__", start):
            app = misora.MisoraApp(restore_session=False, show_splash=False)
        try:
            app.theme.update(misora.THEME_PRESETS[preset])
            app._apply_theme_and_fonts_live(save=False)
            app.geometry("1480x920+20+20")
            app._test_bypass_dialogs = True
            app.backup_folder = folder
            app.xuat_archive_dir = folder/"archive"
            game = folder/"BepInEx"/"Translation"/"en"/"Text"
            backup = folder/"BackUp Translation"
            for directory in (game, backup, app.xuat_archive_dir):
                directory.mkdir(parents=True)
            (game/"story_0000011.txt").write_text("空=Sky\n朝=Morning\n", encoding="utf8")
            (backup/"export.txt").write_text("雪=Snow\n朝=Dawn\n", encoding="utf8")
            header = _build_archive_header("2026-12-14", "qa", "story.txt",
                                           detect_encoding_and_decode(b"A=B"), "QA", "cleanup")
            (app.xuat_archive_dir/"old.xuat.old").write_text(header + "\n海=Sea\n", encoding="utf8")
            app.xuat_search_roots = [game]
            records = []
            for word in ["空", "雪", "海", "月"] + ["朝"] * 20:
                records.extend([Record(cmd_id=6, cmd_name="print", args=["Yui", word]),
                                Record(cmd_id=10, cmd_name="touch", args=[])])
            story = folder/"story.txt"
            story.write_text(StoryDocument(records).to_v2_text(), encoding="utf8")
            app.open_file(story)
            app.is_box0_active = False
            app._open_side_drawer("mtl")
            app._set_mtl_drawer_mode("dialogue")
            app.update()
            print("Native DPI", ctypes.windll.user32.GetDpiForWindow(app.winfo_id()),
                  "Tk DPI", app.winfo_fpixels("1i"))
            self.assertAlmostEqual(app.winfo_fpixels("1i"), 120, delta=1)
            app._refresh_xuat_index_async()
            self.wait_for(app, lambda: not app._xuat_loading)
            card = app._mtl_drawer_cards[ENGINE]
            for i, (title, value) in enumerate((("story_0000011.txt", "Sky"), ("Misora Backup", "Snow"),
                                                ("XUAT Archive", "Sea"), ("No match", ""))):
                app.current_box_idx = i
                app._refresh_mtl_drawer_box()
                app.update()
                self.assertEqual(card["pill"].cget("text"), title)
                self.assertEqual(card["scratchpad"].get("1.0", "end-1c"), value)
                self.assertEqual(card["btn_open"].instate(["disabled"]), i==3)
                shot(app, f"pill-{i}", card["frame"])
                if i == 2:
                    tips = [card[k]._tooltip for k in ("pill", "btn_open")]
                    self.assertIsNot(*tips)
                    for j, tip in enumerate(tips):
                        self.assertEqual(tip.delay_ms, 350)
                        self.assertIn("line 2", tip.text)
                        self.assertIn("story.txt", tip.text)
                        tip.on_enter()
                        time.sleep(.25)
                        app.update()
                        self.assertIsNone(tip.tip_window)
                        time.sleep(.14)
                        app.update()
                        self.assertIsNotNone(tip.tip_window)
                        shot(tip.tip_window, f"tooltip-{j}")
                        tip.on_leave()
                    card["btn_open"].invoke()
                    self.wait_for(app, lambda: any(isinstance(w, tk.Toplevel) and "Read only" in w.title()
                                                   for w in app.winfo_children()))
                    viewer = next(w for w in app.winfo_children() if isinstance(w, tk.Toplevel)
                                  and "Read only" in w.title())
                    view = next(w for w in viewer.winfo_children() if isinstance(w, tk.Text))
                    self.assertEqual(view.cget("state"), "disabled")
                    self.assertEqual(view.cget("background"), app.theme["bg_editor"])
                    self.assertEqual(viewer.cget("background"), app.theme["bg_panel"])
                    shot(viewer, "viewer")
                    viewer.destroy()
            # Deny sharing on an already indexed auxiliary file. Even an
            # unchanged stat stamp must not make the active match selectable.
            from ctypes import wintypes
            kernel = ctypes.windll.kernel32
            kernel.CreateFileW.restype = wintypes.HANDLE
            handle = kernel.CreateFileW(str(backup/"export.txt"), 0x80000000, 0, None, 3, 0, None)
            self.assertNotEqual(handle, ctypes.c_void_p(-1).value)
            app.current_box_idx = 0
            app._refresh_mtl_drawer_box()
            try:
                card["btn_refresh"].invoke()
                self.wait_for(app, lambda: not app._xuat_loading)
                self.assertEqual(app.xuat_entries.backup.health, ScanHealth.ERROR)
                self.assertIn("BackUp Translation", card["pill"]._tooltip.text)
                self.assertTrue(card["btn_apply"].instate(["disabled"]))
                self.assertTrue(card["btn_open"].instate(["disabled"]))
                for key in ("btn_config", "btn_refresh"):
                    self.assertTrue(card[key].instate(["!disabled"]))
                self.assertFalse(card_valid(app, app.current_doc.boxes[0], card))
                match = lookup(app, app.current_doc.boxes[0])
                self.assertIsNone(match.preferred)
                diagnostic = Review(app, [(1, match)])
                try:
                    diagnostic.grid_rows.selection_set("0")
                    diagnostic.preview()
                    diagnostic.pick(False)
                    self.assertTrue(diagnostic.one.instate(["disabled"]))
                    self.assertTrue(diagnostic.group.instate(["disabled"]))
                    self.assertIsNone(diagnostic.choices.selected(match))
                    self.assertIn("Sky", diagnostic.detail.get("1.0", "end"))
                    shot(diagnostic, "incomplete")
                finally:
                    diagnostic.destroy()
            finally:
                kernel.CloseHandle(wintypes.HANDLE(handle))
            card["btn_refresh"].invoke()
            self.wait_for(app, lambda: not app._xuat_loading)
            self.assertTrue(card["btn_apply"].instate(["!disabled"]))
            card["btn_config"].invoke()
            app.update()
            modal = app._options_modal
            self.assertEqual(modal._category_buttons["mtl"].cget("style"), "Pink.TButton")
            self.assertEqual(len(modal._category_buttons), 5)
            self.assertGreaterEqual(len(modal._trace_ids), 3)
            shot(modal.window, "settings")
            modal.show_category("debug")
            self.assertFalse(modal._trace_ids)
            modal.close()
            app._set_mtl_drawer_mode("all_script")
            app.var_mtl_all_engine.set(ENGINE)
            app._on_mtl_all_engine_changed()
            reviewed = []
            errors = []
            deadline = time.monotonic()+10

            def choose():
                dialog = next((w for w in app.winfo_children() if isinstance(w, Review)), None)
                if not dialog:
                    if time.monotonic() < deadline:
                        app.after(40, choose)
                    return
                try:
                    reviewed.append(len(dialog.items))
                    dialog.grid_rows.selection_set("0")
                    dialog.preview()
                    self.assertEqual(dialog.cget("background"), app.theme["bg_panel"])
                    self.assertEqual(dialog.detail.cget("background"), app.theme["bg_editor"])
                    self.assertEqual(dialog.detail.cget("foreground"), app.theme["fg_text"])
                    shot(dialog, "conflict")
                    dialog.pick(True)
                    dialog.move(6)
                    dialog.grid_rows.selection_set("1")
                    dialog.pick(False)
                    dialog.finish()
                except Exception as exc:
                    errors.append(exc)
                    dialog.destroy()

            app.after(60, choose)
            app._on_mtl_all_script_translate_all()
            while time.monotonic()<deadline and not reviewed:
                app.update()
                time.sleep(.02)
            if errors:
                raise errors[0]
            self.assertEqual(reviewed, [20])
            self.assertEqual(app._on_mtl_all_script_apply_all(), 23)
            values = [b.clean_text for b in app.current_doc.boxes]
            self.assertEqual(values[10], "Dawn")
            self.assertEqual(values.count("Morning"), 19)
            self.assertEqual(values[3], "月")
            # Both dialog paths must still look up the original JP after Apply All.
            app.current_box_idx = 0
            app.mtl_config.use_xuat_cache = True
            app.current_doc.inject_box(0, "Yui", "Already edited")
            assistant = misora.TranslatorAssistantDialog(app)
            assistant.var_engine.set(ENGINE)
            with patch.object(misora.MTLEngine, "translate") as network:
                assistant._on_fetch_all()
                self.wait_for(app, lambda: ENGINE in assistant._comp_widgets
                              and assistant._comp_widgets[ENGINE][1].instate(["!disabled"]))
                button = assistant._comp_widgets[ENGINE][1]
                self.assertTrue(button.instate(["!disabled"]))
                button.invoke()
                self.assertEqual(assistant.txt_trans.get("1.0", "end-1c"), "Sky")
                app._get_or_build_xuat_index()
                self.assertFalse(assistant._on_apply())
                assistant.txt_trans.delete("1.0", "end")
                button.invoke()
                self.assertEqual(assistant.txt_trans.get("1.0", "end-1c"), "")
                network.assert_not_called()
            assistant._on_close()

            batch = misora.BatchTranslateDialog(app)
            self.assertEqual((batch._cache_skipped, batch._cache_stale, batch._cache_fallbacks), (0, 0, 0))
            batch.var_engine.set(ENGINE)
            batch.var_scope.set("all")
            batch.var_delay.set(0.0)

            def review_batch():
                review = next((w for w in batch.winfo_children() if isinstance(w, Review)), None)
                if not review and time.monotonic() < deadline:
                    batch.after(30, review_batch)
                if review:
                    reviewed.append(len(review.items))
                    review.grid_rows.selection_set("1")
                    review.pick(True)
                    review.finish()

            deadline = time.monotonic() + 10
            batch.after(80, review_batch)
            batch._start_batch()
            self.assertTrue(batch.btn_start.instate(["disabled"]))
            self.wait_for(app, lambda: len(reviewed) == 2)
            self.assertEqual(reviewed, [20, 20])
            self.assertIs(batch.grab_current(), batch)
            deadline = time.monotonic() + 5
            while batch._is_running and time.monotonic() < deadline:
                app.update()
                time.sleep(.02)
            self.assertFalse(batch._is_running)
            self.assertEqual(batch._applied_count, 23)
            self.assertEqual(app.current_doc.boxes[0].clean_text, "Sky")
            self.assertEqual(sum(b.clean_text == "Dawn" for b in app.current_doc.boxes), 20)
            batch._on_close()
            return weakref.ref(app)
        finally:
            app.destroy()
