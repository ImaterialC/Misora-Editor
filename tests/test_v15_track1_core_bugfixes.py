"""Focused regression coverage for the v1.5 Track 1 core fixes."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import misora  # noqa: E402
from core.story_ast import Record, StoryDocument  # noqa: E402


class TestV15Track1CoreBugfixes(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="misora_track1_"))
        self.config_path = self.tmp / "config.json"
        self.config_path.write_text("{}", encoding="utf-8")
        self.patches = [
            patch.object(misora, "CONFIG_PATH", self.config_path),
            patch.object(misora.messagebox, "askyesno", return_value=True),
            patch.object(misora.messagebox, "askyesnocancel", return_value=False),
            patch.object(misora.messagebox, "showinfo", return_value=None),
            patch.object(misora.messagebox, "showwarning", return_value=None),
            patch.object(misora.messagebox, "showerror", return_value=None),
        ]
        for item in self.patches:
            item.start()
        self.app = misora.MisoraApp(restore_session=False, show_splash=False)
        self.app._test_bypass_dialogs = True
        self.app.backup_folder = str(self.tmp / "backups")
        self.app.geometry("1280x820+40+40")
        self.app.update_idletasks()
        self.app.update()

    def tearDown(self) -> None:
        try:
            if getattr(self.app, "logger", None):
                self.app.logger.close()
            self.app.destroy()
        finally:
            tk._default_root = None
            for item in reversed(self.patches):
                item.stop()
            shutil.rmtree(self.tmp, ignore_errors=True)

    def attach(self, doc: StoryDocument, name: str = "track1.txt") -> Path:
        path = self.tmp / name
        self.app.open_documents[path] = {
            "doc": doc, "plain_text": "", "dirty": False,
            "current_box_idx": 0, "is_box0_active": False,
            "locked_box_uids": set(), "modified_box_uids": set(),
            "original_jp_by_uid": {},
        }
        self.app.current_file_path = path
        self.app.current_doc = doc
        self.app.current_box_idx = 0
        self.app.is_box0_active = False
        self.app.is_dirty = False
        self.app._selected_boxes = set()
        self.app._locked_box_uids = set()
        self.app._box_clipboard = None
        self.app._box_clipboard_text = None
        self.app._update_views()
        self.app.update_idletasks()
        return path

    @staticmethod
    def doc(texts: tuple[str, ...] = ("One", "Two", "Three")) -> StoryDocument:
        records = [Record(cmd_id=0, cmd_name="title", args=["Track 1"]),
                   Record(cmd_id=1, cmd_name="log", args=["Summary"])]
        for i, text in enumerate(texts):
            records.extend((Record(cmd_id=6, cmd_name="print", args=[f"Speaker {i + 1}", text]),
                            Record(cmd_id=10, cmd_name="touch", args=[])))
        return StoryDocument(records)

    def set_preset(self, preset: str) -> None:
        self.app.dialogue_font_family = preset
        self.app._dialogue_measure_font = None
        self.app._get_dialogue_measure_font()

    def test_54d_global_and_jp_fit_and_overflow_at_55(self) -> None:
        for preset in (misora.PRESET_GLOBAL, misora.PRESET_JP):
            with self.subTest(preset=preset):
                self.set_preset(preset)
                f = self.app._get_dialogue_measure_font()
                sample54 = "1234567890" * 5 + "1234"
                self.assertEqual(self.app._get_54d_reference_safe_w(), f.measure(sample54))
                self.assertFalse(self.app._measure_dialogue_metrics(sample54)["has_width_overflow"])
                metrics55 = self.app._measure_dialogue_metrics(sample54 + "5")
                self.assertTrue(metrics55["has_width_overflow"])
                self.assertEqual(metrics55["lines"][0]["overflow_raw_start"], 54)

    def test_jp_all_script_card_fits_54_digits_and_wrap_uses_active_font(self) -> None:
        sample = "1234567890" * 5 + "1234"
        self.attach(self.doc((sample,)))
        self.set_preset(misora.PRESET_JP)
        self.app.var_continuous_view.set(True)
        self.app._update_views()
        self.app.update_idletasks()
        card = self.app._as_visible_cards.get(0)
        self.assertIsNotNone(card)
        body = card.txt_body
        self.assertIsNotNone(body.bbox("1.53"))
        self.assertLessEqual(body.bbox("1.53")[0] + body.bbox("1.53")[2], body.winfo_width())

        doc = self.doc(("1234567890" * 5 + "12345",))
        self.attach(doc, "wrap.txt")
        self.set_preset(misora.PRESET_JP)
        stats = self.app.apply_auto_word_wrap(scope="current")
        self.assertEqual(stats["wrapped"], 1)
        self.assertEqual(doc.boxes[0].clean_text, sample + "\n5")

    def test_cross_box_undo_redo_and_file_stack_isolation(self) -> None:
        doc_a = self.doc()
        path_a = self.attach(doc_a, "a.txt")
        for index, text in enumerate(("One edit", "Two edit", "Three edit")):
            self.app.current_box_idx = index
            self.app._update_views()
            self.app.txt_dialogue.delete("1.0", "end")
            self.app.txt_dialogue.insert("1.0", text)
            self.app._commit_widget_edit(self.app.txt_dialogue)
        self.assertEqual(self.app.current_box_idx, 2)
        self.app.on_undo()
        self.assertEqual(self.app.current_box_idx, 2)
        self.assertEqual(doc_a.boxes[2].clean_text, "Three")
        self.assertEqual(self.app.txt_dialogue.get("1.0", "end-1c"), "Three")
        self.app.on_undo()
        self.assertEqual(self.app.current_box_idx, 1)
        self.assertEqual(doc_a.boxes[1].clean_text, "Two")
        self.assertEqual(self.app.txt_dialogue.get("1.0", "end-1c"), "Two")
        self.app.on_undo()
        self.assertEqual(self.app.current_box_idx, 0)
        self.assertEqual(doc_a.boxes[0].clean_text, "One")
        self.assertEqual(self.app.txt_dialogue.get("1.0", "end-1c"), "One")
        self.app.on_redo()
        self.assertEqual(self.app.current_box_idx, 0)
        self.assertEqual(doc_a.boxes[0].clean_text, "One edit")
        self.assertEqual(self.app.txt_dialogue.get("1.0", "end-1c"), "One edit")
        self.app.on_redo()
        self.assertEqual(self.app.current_box_idx, 1)
        self.assertEqual(doc_a.boxes[1].clean_text, "Two edit")
        self.assertEqual(self.app.txt_dialogue.get("1.0", "end-1c"), "Two edit")
        self.app.on_redo()
        self.assertEqual(self.app.current_box_idx, 2)
        self.assertEqual(doc_a.boxes[2].clean_text, "Three edit")
        self.assertEqual(self.app.txt_dialogue.get("1.0", "end-1c"), "Three edit")

        doc_b = self.doc(("Other file",))
        path_b = self.attach(doc_b, "b.txt")
        self.assertFalse(self.app.undo_journal.can_undo(str(path_b)))
        self.assertTrue(self.app.undo_journal.can_undo(str(path_a)))

    def test_meta_undo_transitions_and_navigation_flush(self) -> None:
        doc = self.doc()
        self.attach(doc)
        self.app.current_box_idx = 1
        self.app._update_views()
        self.app.txt_dialogue.delete("1.0", "end")
        self.app.txt_dialogue.insert("1.0", "pending next")
        self.app.on_next_box()
        self.assertEqual(doc.boxes[1].clean_text, "pending next")
        self.app.txt_dialogue.delete("1.0", "end")
        self.app.txt_dialogue.insert("1.0", "pending prev")
        self.app.on_prev_box()
        self.assertEqual(doc.boxes[2].clean_text, "pending prev")

        self.app.is_box0_active = True
        self.app._update_views()
        self.app.txt_box0_summary.delete("1.0", "end")
        self.app.txt_box0_summary.insert("1.0", "Edited summary")
        self.app._commit_widget_edit(self.app.txt_box0_summary)
        self.assertTrue(self.app.is_box0_active)
        self.assertEqual(self.app.lbl_box_counter.cget("text"), "Meta")
        self.app.on_undo()
        self.assertTrue(self.app.is_box0_active)
        self.assertEqual(self.app.lbl_box_counter.cget("text"), "Meta")
        self.app.on_undo()
        self.assertFalse(self.app.is_box0_active)

    def test_select_all_copy_paste_round_trips_editor_text(self) -> None:
        widgets = (self.app.txt_dialogue, self.app.txt_box0_summary, self.app.txt_quick_edit)
        samples = ("", "single line", "line one\nline two", "trailing\n")
        for widget in widgets:
            for original in samples:
                with self.subTest(widget=str(widget), original=original):
                    widget.configure(state="normal")
                    widget.delete("1.0", "end")
                    widget.insert("1.0", original)
                    if original == "":
                        self.app.safe_clipboard_set("KEEP_EXISTING")
                        widget.event_generate("<<SelectAll>>")
                        self.assertEqual(widget.tag_ranges("sel"), ())
                        widget.event_generate("<<Copy>>")
                        self.app.update()
                        self.assertEqual(self.app.safe_clipboard_get(), "KEEP_EXISTING")
                        self.app.safe_clipboard_set("")
                        widget.event_generate("<<Paste>>")
                        self.app.update()
                        self.assertEqual(widget.get("1.0", "end-1c"), "")
                    else:
                        widget.event_generate("<<SelectAll>>")
                        widget.event_generate("<<Copy>>")
                        self.app.update()
                        self.assertEqual(self.app.safe_clipboard_get(), original)
                        widget.delete("1.0", "end")
                        widget.event_generate("<<Paste>>")
                        self.app.update()
                        self.assertEqual(widget.get("1.0", "end-1c"), original)
                    time.sleep(0.03)

    def test_eof_selection_copy_and_cut_exclude_text_sentinel(self) -> None:
        widget = self.app.txt_dialogue
        widget.delete("1.0", "end")
        widget.insert("1.0", "last line")
        widget.tag_add("sel", "1.0", "end")
        widget.event_generate("<<Copy>>")
        self.app.update()
        self.assertEqual(self.app.safe_clipboard_get(), "last line")
        widget.tag_add("sel", "1.0", "end")
        widget.event_generate("<<Cut>>")
        self.app.update()
        self.assertEqual(widget.get("1.0", "end-1c"), "")

    @unittest.skipUnless(sys.platform == "win32", "Win32 clipboard contract")
    def test_two_process_clipboard_uses_eager_os_unicode_text(self) -> None:
        # Subprocess test: B first owns Tk's local clipboard; A publishes CSIF
        # through the Win32 helper while B remains alive, then A exits.
        payload = "ASCII\n@@\u30da\u30b3\u30ea\u30fc\u30cc\n\u3084\u3070\u3044\u3067\u3059\u306d\u2606\n"
        cfg_a = self.tmp / "cfg_a.json"
        cfg_b = self.tmp / "cfg_b.json"
        cfg_a.write_text("{}", encoding="utf-8")
        cfg_b.write_text("{}", encoding="utf-8")
        script = self.tmp / "clip_child.py"
        script.write_text(
            "import json, pathlib, queue, sys, threading, time\n"
            "from unittest.mock import patch\n"
            "sys.path.insert(0, %r)\n"
            "import misora\n"
            "cfg = pathlib.Path(sys.argv[2])\n"
            "def _wait_signal(app_obj, sig_q):\n"
            "    while True:\n"
            "        try:\n"
            "            sig_q.get_nowait()\n"
            "            return\n"
            "        except queue.Empty:\n"
            "            app_obj.update()\n"
            "            time.sleep(0.01)\n"
            "with patch.object(misora, 'CONFIG_PATH', cfg):\n"
            "    app = misora.MisoraApp(restore_session=False, show_splash=False)\n"
            "    app._test_bypass_dialogs = True\n"
            "    app.backup_folder = str(cfg.parent / 'backups')\n"
            "    app.withdraw()\n"
            "    if sys.argv[1] == 'B':\n"
            "        sig_q = queue.Queue()\n"
            "        def _reader():\n"
            "            for _line in sys.stdin:\n"
            "                sig_q.put(True)\n"
            "        threading.Thread(target=_reader, daemon=True).start()\n"
            "        app.clipboard_clear()\n"
            "        app.clipboard_append('STALE_FROM_B')\n"
            "        app.update()\n"
            "        pathlib.Path(sys.argv[3]).write_text('ready', encoding='utf-8')\n"
            "        _wait_signal(app, sig_q)\n"
            "        print('RESULT:' + json.dumps(app.safe_clipboard_get()), flush=True)\n"
            "        _wait_signal(app, sig_q)\n"
            "        print('RESULT:' + json.dumps(app.safe_clipboard_get()), flush=True)\n"
            "    else:\n"
            "        ok = app.safe_clipboard_set(json.loads(sys.argv[3]))\n"
            "        print('RESULT:' + json.dumps(bool(ok)), flush=True)\n"
            "        input()\n"
            "    app.destroy()\n" % str(ROOT),
            encoding="utf-8",
        )
        ready = self.tmp / "ready"

        def _read_result(proc: subprocess.Popen[str], timeout_s: float = 20.0) -> str:
            deadline = time.monotonic() + timeout_s
            while time.monotonic() < deadline:
                line = proc.stdout.readline()
                if not line:
                    break
                if line.startswith("RESULT:"):
                    return line[len("RESULT:"):].rstrip("\r\n")
            raise AssertionError(f"Missing RESULT line (rc={proc.poll()} stderr={proc.stderr.read()!r})")

        proc_b = subprocess.Popen(
            [sys.executable, "-B", str(script), "B", str(cfg_b), str(ready)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        proc_a: subprocess.Popen[str] | None = None
        try:
            deadline = time.monotonic() + 30.0
            while time.monotonic() < deadline and not ready.exists() and proc_b.poll() is None:
                time.sleep(0.1)
            self.assertTrue(ready.exists(), f"Process B did not initialize (rc={proc_b.poll()} stderr={proc_b.stderr.read() if proc_b.poll() is not None else ''})")
            proc_a = subprocess.Popen(
                [sys.executable, "-B", str(script), "A", str(cfg_a), json.dumps(payload)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            self.assertTrue(json.loads(_read_result(proc_a)), "Process A safe_clipboard_set returned False")
            proc_b.stdin.write("\n")
            proc_b.stdin.flush()
            first_read = json.loads(_read_result(proc_b))
            self.assertEqual(first_read, payload)
            proc_a.stdin.write("\n")
            proc_a.stdin.flush()
            proc_a.wait(timeout=20)
            self.assertEqual(proc_a.returncode, 0, proc_a.stderr.read())
            proc_b.stdin.write("\n")
            proc_b.stdin.flush()
            second_read = json.loads(_read_result(proc_b))
            err_b = proc_b.stderr.read()
            proc_b.wait(timeout=20)
            self.assertEqual(proc_b.returncode, 0, err_b)
            self.assertEqual(second_read, payload)
        finally:
            for proc in (proc_a, proc_b):
                if proc is not None and proc.poll() is None:
                    proc.kill()
                    proc.communicate(timeout=5)

    def test_os_clipboard_only_box_paste_handles_meta_and_xu003_guard(self) -> None:
        doc = self.doc()
        self.attach(doc)
        self.app._box_clipboard = None
        self.app._box_clipboard_text = None
        with patch.object(self.app, "safe_clipboard_get", return_value="@@!title\nNew Title\n@@!summary\nNew Summary\n"):
            self.app.on_box_paste(confirm=False, mode="replace")
        self.assertEqual(doc.get_metadata().get("title"), "New Title")
        self.assertEqual(doc.get_metadata().get("summary"), "New Summary")

        for mode in ("insert", "replace"):
            self.app._box_clipboard = None
            self.app._box_clipboard_text = None
            self.app._selected_boxes = {0} if mode == "replace" else set()
            count_before = len(doc.boxes)
            with patch.object(self.app, "safe_clipboard_get", return_value="@@Pecorine\nFresh line\n"):
                self.app.on_box_paste(confirm=False, mode=mode)
            self.assertEqual(len(doc.boxes), count_before + (mode == "insert"))
            if mode == "replace":
                self.assertEqual(doc.boxes[0].clean_text, "Fresh line")

        self.app._is_glossary_armed = lambda: True
        with patch.object(self.app, "safe_clipboard_get", return_value="@@Pecorine\n[[G_F_0001]]\n"), \
             patch.object(misora.messagebox, "showerror") as showerror:
            self.app.on_box_paste(confirm=False, mode="insert")
        showerror.assert_called_once()


if __name__ == "__main__":
    unittest.main()
