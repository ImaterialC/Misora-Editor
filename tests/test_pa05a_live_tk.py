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
from ui.xuat_cache import Review, ENGINE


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
    def test_cache(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(misora, "CONFIG_PATH", Path(folder)/"prefs.json"):
            ref = self.exercise(Path(folder))
            gc.collect()
            self.assertIsNone(ref())

    def exercise(self, folder):
        original = tk.Tk.__init__

        def start(root, *args, **kwargs):
            original(root, *args, **kwargs)
            root.tk.call("tk", "scaling", 120/72)

        with patch.object(tk.Tk, "__init__", start):
            app = misora.MisoraApp(restore_session=False, show_splash=False)
        try:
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
            app._get_or_build_xuat_index()
            card = app._mtl_drawer_cards[ENGINE]
            for i, (title, value) in enumerate((("story_0000011.txt", "Sky"), ("Misora Backup", "Snow"),
                                                ("XUAT Archive", "Sea"), ("No match", ""))):
                app.current_box_idx = i
                app._refresh_mtl_drawer_box()
                app.update()
                self.assertEqual(card["pill"].cget("text"), title)
                self.assertEqual(card["scratchpad"].get("1.0", "end-1c"), value)
                self.assertEqual(card["btn_open"].instate(["disabled"]), i==3)
                capture(app, f"pill-{i}", card["frame"])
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
                        capture(tip.tip_window, f"tooltip-{j}")
                        tip.on_leave()
                    card["btn_open"].invoke()
                    app.update()
                    viewer = next(w for w in app.winfo_children() if isinstance(w, tk.Toplevel)
                                  and "Read only" in w.title())
                    viewer.destroy()
            card["btn_config"].invoke()
            app.update()
            modal = app._options_modal
            self.assertEqual(modal._category_buttons["mtl"].cget("style"), "Pink.TButton")
            self.assertEqual(len(modal._category_buttons), 5)
            self.assertGreaterEqual(len(modal._trace_ids), 3)
            capture(modal.window, "settings")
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
                    capture(dialog, "conflict")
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
                time.sleep(.08)
                app.update()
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
            batch.var_engine.set(ENGINE)
            batch.var_scope.set("all")
            batch.var_delay.set(0.0)

            def review_batch():
                review = next((w for w in batch.winfo_children() if isinstance(w, Review)), None)
                if review:
                    reviewed.append(len(review.items))
                    review.grid_rows.selection_set("1")
                    review.pick(True)
                    review.finish()

            batch.after(80, review_batch)
            batch._start_batch()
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
