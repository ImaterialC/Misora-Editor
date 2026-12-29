#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Live Windows Tk verification suite for 2-mode bottom-anchored game-accurate Dialogue Preview."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import ImageTk

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import misora
from core.story_ast import Record, StoryDocument
from ui import live_preview


class TestPreview2ModeLiveTk(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="misora_preview_2mode_"))
        self.cfg_path = self.tmp_dir / "misora_config.json"
        self.cfg_path.write_text('{"adv_command_editing": true}', encoding="utf-8")
        self.patches = [
            patch.object(misora.messagebox, "askyesno", return_value=True),
            patch.object(misora.messagebox, "askyesnocancel", return_value=True),
            patch.object(misora.messagebox, "showinfo", return_value=None),
            patch.object(misora.messagebox, "showwarning", return_value=None),
            patch.object(misora.messagebox, "showerror", return_value=None),
            patch.object(misora, "CONFIG_PATH", self.cfg_path),
        ]
        for p in self.patches:
            p.start()
        self.app = misora.MisoraApp(restore_session=False, show_splash=False)
        self.app._test_bypass_dialogs = True
        self.app.geometry("1366x840+20+20")
        self.app.deiconify()
        self.app.update_idletasks()
        self.app.update()

    def tearDown(self) -> None:
        try:
            self.app.destroy()
        except Exception:
            pass
        for p in reversed(self.patches):
            try:
                p.stop()
            except Exception:
                pass
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _open_records(self, records, name="preview_2mode.v2.txt"):
        doc = StoryDocument(records)
        p = self.tmp_dir / name
        p.write_text(doc.to_v2_text(), encoding="utf-8")
        self.app.open_file(p, reload_from_disk=True)
        self.app.update_idletasks()
        self.app.update()
        return doc

    def test_01_fixed_game_frame_never_shrinks_and_hscroll_toggles(self) -> None:
        self._open_records([
            Record(cmd_id=12, cmd_name="touch", args=["vo_adv_0000260_000"]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Line 1\nLine 2\nLine 3"]),
        ])
        self.app.var_preview_compiled.set(True)
        self.app._on_toggle_preview_compiled()
        self.app.update_idletasks()
        self.app.update()

        self.assertEqual(live_preview.get_effective_mode(self.app), "split")
        self.assertTrue(self.app.var_preview_compiled.get())
        canvas = self.app.dialogue_preview_canvas
        cap = canvas.find_withtag("preview_capsule")
        self.assertEqual(len(cap), 1)
        x1, y1, x2, y2 = canvas.bbox(cap[0])
        base_px = int(self.app.txt_dialogue_preview._preview_px)
        self.assertEqual(x2 - x1, live_preview.PREVIEW_FRAME_W)
        self.assertEqual(y2 - y1, live_preview.PREVIEW_FRAME_H)

        # Narrow window slightly (< 852px stage width) -> frame size & preview_px stay constant, hscroll appears
        self.app.geometry("760x820+20+20")
        self.app.update_idletasks()
        self.app.update()
        live_preview.sync_split(self.app, render=True)
        self.app.update_idletasks()
        cx1, cy1, cx2, cy2 = canvas.bbox(canvas.find_withtag("preview_capsule")[0])
        self.assertEqual(cx2 - cx1, live_preview.PREVIEW_FRAME_W)
        self.assertEqual(cy2 - cy1, live_preview.PREVIEW_FRAME_H)
        self.assertEqual(int(self.app.txt_dialogue_preview._preview_px), base_px)

    def test_02_game_accurate_visuals_no_musical_note_and_live_actor_sync(self) -> None:
        self._open_records([
            Record(cmd_id=12, cmd_name="touch", args=["vo_adv_0000260_000"]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Hello actual game!"]),
        ])
        self.app.var_preview_compiled.set(True)
        self.app._on_toggle_preview_compiled()
        self.app.update_idletasks()
        self.app.update()

        canvas = self.app.dialogue_preview_canvas
        plate_items = canvas.find_withtag("preview_nameplate")
        text_items = [it for it in plate_items if canvas.type(it) == "text"]
        self.assertEqual(len(text_items), 1)
        # ZERO musical note even when voice_cue is attached
        self.assertEqual(canvas.itemcget(text_items[0], "text"), "Kokkoro")
        self.assertNotIn("♪", canvas.itemcget(text_items[0], "text"))
        self.assertEqual(canvas.itemcget(text_items[0], "fill").upper(), "#FFFFFF")

        # Z-order: nameplate raised above capsule
        order = list(canvas.find_all())
        cap_id = canvas.find_withtag("preview_capsule")[0]
        self.assertGreater(order.index(text_items[0]), order.index(cap_id))

        # Calibrated colors from actual game screenshots
        pil_cap = ImageTk.getimage(self.app._dialogue_preview_images[0])
        cr, cg, cb = pil_cap.getpixel((pil_cap.width // 2, pil_cap.height // 2))[:3]
        self.assertGreater(cg, 230)
        pil_plate = ImageTk.getimage(self.app._dialogue_preview_images[1])
        pr, pg, pb = pil_plate.getpixel((pil_plate.width // 2, pil_plate.height // 2))[:3]
        self.assertGreater(pr, 150)
        self.assertGreater(pr, pg + 40)
        self.assertGreater(pr, pb + 20)
        self.assertEqual(str(self.app.txt_dialogue_preview.cget("fg")).upper(), "#2F363E")

        # Live Actor -> Nameplate sync
        self.app.speaker_var.set("Pecorine")
        self.app.update_idletasks()
        live_preview.render_now(self.app)
        plate_text_after = [it for it in canvas.find_withtag("preview_nameplate") if canvas.type(it) == "text"][0]
        self.assertEqual(canvas.itemcget(plate_text_after, "text"), "Pecorine")

    def test_03_mode_cycle_bottom_anchored_and_3_condition_legacy_fallback(self) -> None:
        self._open_records([
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "Line 1\nLine 2\nLine 3"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "\n".join(f"Overflow {i}" for i in range(1, 25))]),
        ])
        self.app.txt_dialogue.focus_set()
        self.app.txt_dialogue.mark_set("insert", "2.3")
        self.app.txt_dialogue.tag_add("sel", "2.0", "2.4")

        # 1st click: Off -> Split (bottom-anchored outside gd_canvas)
        self.app.var_preview_compiled.set(True)
        self.app._on_toggle_preview_compiled()
        self.app.update_idletasks()
        self.app.update()
        self.assertEqual(live_preview.get_effective_mode(self.app), "split")
        self.assertIs(self.app.preview_dock_frame.master, self.app.gd_scroll_wrap)
        self.assertEqual(self.app.preview_dock_frame.pack_info().get("side"), "bottom")
        self.assertEqual(self.app.lbl_gd_title.cget("text"), "Dialogue + Preview (Split)")
        self.assertEqual(str(self.app.txt_dialogue.cget("state")), "normal")
        self.assertTrue(self.app.var_preview_compiled.get())

        # Condition 1: 2nd click -> Legacy Full (read-only)
        self.app._on_toggle_preview_compiled()
        self.app.update_idletasks()
        self.app.update()
        self.assertEqual(live_preview.get_effective_mode(self.app), "legacy")
        self.assertEqual(live_preview.get_fallback_reason(self.app), "manual")
        self.assertEqual(self.app.lbl_gd_title.cget("text"), "Dialogue Preview (Full)")
        self.assertEqual(str(self.app.txt_dialogue.cget("state")), "disabled")
        self.assertTrue(self.app.var_preview_compiled.get())

        # 3rd click: Legacy Full -> Off (restores caret & selection)
        self.app._on_toggle_preview_compiled()
        self.app.update_idletasks()
        self.assertEqual(live_preview.get_effective_mode(self.app), "off")
        self.assertFalse(self.app.var_preview_compiled.get())
        self.assertEqual(str(self.app.txt_dialogue.cget("state")), "normal")
        self.assertEqual(self.app.txt_dialogue.index("insert"), "2.3")
        self.assertEqual(self.app.txt_dialogue.get("sel.first", "sel.last"), "Line")

        # Condition 2: Editor workspace full -> auto Legacy Full on Box 2, restores Split on Box 1
        self.app.var_preview_compiled.set(True)
        self.app._on_toggle_preview_compiled()
        self.app.update_idletasks()
        self.assertEqual(live_preview.get_effective_mode(self.app), "split")
        self.app.current_box_idx = 1
        self.app._update_views()
        self.app.update_idletasks()
        self.assertEqual(live_preview.get_effective_mode(self.app), "legacy")
        self.assertEqual(live_preview.get_fallback_reason(self.app), "editor_full")
        self.app.current_box_idx = 0
        self.app._update_views()
        self.app.update_idletasks()
        self.assertEqual(live_preview.get_effective_mode(self.app), "split")

        # Condition 3: Window too small -> auto Legacy Full, restores Split when enlarged
        self.app.geometry("620x560+20+20")
        self.app.update_idletasks()
        self.app.update()
        live_preview.sync_split(self.app, render=True)
        self.assertEqual(live_preview.get_effective_mode(self.app), "legacy")
        self.assertEqual(live_preview.get_fallback_reason(self.app), "viewport_small")
        self.app.geometry("1366x840+20+20")
        self.app.update_idletasks()
        self.app.update()
        live_preview.sync_split(self.app, render=True)
        self.assertEqual(live_preview.get_effective_mode(self.app), "split")

    def test_04_adv_change_window_text_size_and_ruby_live_parity(self) -> None:
        doc = self._open_records([
            Record(cmd_id=36, cmd_name="size", args=["23"]),
            Record(cmd_id=85, cmd_name="window", args=["1"]),
            Record(cmd_id=6, cmd_name="print", args=["Kokkoro", "[rub:こっころ]心[/rub]です"]),
        ])
        self.app.var_preview_compiled.set(True)
        self.app._on_toggle_preview_compiled()
        self.app.update_idletasks()
        self.app.update()

        canvas = self.app.dialogue_preview_canvas
        self.assertGreaterEqual(len(canvas.find_withtag("preview_ruby")), 1)
        px_23 = int(self.app.txt_dialogue_preview._preview_px)

        # Mutate CHANGE_WINDOW=2 (Feeling) and TEXT_SIZE=36 via _refresh_native_adv in Mode 1 & Mode 2
        live_doc = self.app.current_doc
        live_doc.records[0].args[0] = "36"
        live_doc.records[1].args[0] = "2"
        self.app._refresh_native_adv()
        self.app.update_idletasks()
        self.assertGreater(int(self.app.txt_dialogue_preview._preview_px), px_23)
        self.assertEqual(str(self.app.txt_dialogue_preview.cget("bg")).upper(), "#F7F8FC")

        # Mode 2 (Legacy Full) keeps live ADV parity + Ruby
        self.app._on_toggle_preview_compiled()
        self.app.update_idletasks()
        self.assertEqual(live_preview.get_effective_mode(self.app), "legacy")
        live_doc.records[1].args[0] = "3"
        self.app._refresh_native_adv()
        self.app.update_idletasks()
        self.assertEqual(str(self.app.txt_dialogue_preview.cget("bg")).upper(), "#FFFFFF")
        self.assertGreaterEqual(len(canvas.find_withtag("preview_ruby")), 1)


if __name__ == "__main__":
    unittest.main()
