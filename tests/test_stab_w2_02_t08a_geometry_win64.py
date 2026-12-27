#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tests/test_stab_w2_02_t08a_geometry_win64.py
=============================================
Regression suite for STAB-W2-02 (T-08a Open Sub-Item / MAP-042 & MAP-044):
  - Signed Tk geometry parsing (+N, +-N, legacy -N, invalid/zero -> "").
  - Full-containment clamping within monitor work area (incl. small work areas & top/left taskbar).
  - Multi-monitor center-point selection, negative-X +X+Y formatting, and disconnected-monitor recovery.
  - Legacy 3-arg compatibility (S9c) and invalid work_area / callback fallbacks.
  - MAP-044 delegation from MisoraApp._get_monitor_work_area() to _get_work_area() with
    explicit ctypes HMONITOR prototypes handling 64-bit handles > 2**32 cleanly.
  - _clamp_window_to_work_area() and _save_user_prefs() geometry preservation across
    zoomed / iconic / withdrawn / degenerate states (ZERO MisoraApp() instantiations).
"""

from __future__ import annotations

import ctypes
import gc
import inspect
import json
import shutil
import sys
import tempfile
import tkinter as tk
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import misora  # noqa: E402
from misora import MisoraApp, _get_work_area, sanitize_window_geometry  # noqa: E402


class TestStabW202T08aGeometryWin64(unittest.TestCase):
    """Low-GDI unit and Win64 ctypes tests for MAP-042 & MAP-044."""

    def test_01_signed_offset_parsing_invalid_and_idempotency(self) -> None:
        """Signed +-N, legacy -N, zero/malformed -> empty string, and idempotency."""
        wa_primary = (0, 0, 1920, 1040)
        wa_left = (-1920, 0, 0, 1040)

        self.assertEqual(
            sanitize_window_geometry("1200x800+-1920+0", 1920, 1080, work_area=wa_left),
            "1200x800+-1920+0",
        )
        self.assertEqual(
            sanitize_window_geometry("1936x1056+-8+-8", 1920, 1080, work_area=wa_primary),
            "1920x1040+0+0",
        )
        self.assertEqual(
            sanitize_window_geometry("1280x820-600-300", 1920, 1080, work_area=wa_primary),
            "1280x820+40+0",
        )
        self.assertEqual(
            sanitize_window_geometry("1280x820+-600+-300", 1920, 1080, work_area=wa_primary),
            "1280x820+0+0",
        )
        self.assertEqual(
            sanitize_window_geometry("1200x800+100+-50", 1920, 1080, work_area=wa_primary),
            "1200x800+100+0",
        )

        # Invalid / empty / missing offsets / zero dims must return "" (never passed raw to .geometry)
        for bad in ("", "   ", "1280x820", "invalid", "0x800+10+10", "1200x0+10+10", "1200x800--10+0"):
            with self.subTest(bad=bad):
                self.assertEqual(sanitize_window_geometry(bad, 1920, 1080, work_area=wa_primary), "")
        self.assertEqual(sanitize_window_geometry(None, 1920, 1080, work_area=wa_primary), "")  # type: ignore[arg-type]

        # Idempotency check
        for sample in ("1936x1056+-8+-8", "1280x820+1790+100", "1200x800+100+-50", "3000x2000+-50+-50"):
            first = sanitize_window_geometry(sample, 1920, 1080, work_area=wa_primary)
            second = sanitize_window_geometry(first, 1920, 1080, work_area=wa_primary)
            self.assertEqual(first, second)

    def test_02_primary_work_area_full_containment_and_small_bounds(self) -> None:
        """Full containment prevents off-screen right leak (x+120 bug) and honors top/left taskbars & small bounds."""
        wa_primary = (0, 0, 1920, 1040)
        self.assertEqual(
            sanitize_window_geometry("1280x820+1790+100", 1920, 1080, work_area=wa_primary),
            "1280x820+640+100",
        )
        self.assertEqual(
            sanitize_window_geometry("1200x800+100+-50", 1920, 1080, work_area=wa_primary),
            "1200x800+100+0",
        )
        # Top/left taskbar work area
        wa_taskbar = (60, 40, 1920, 1080)
        self.assertEqual(
            sanitize_window_geometry("1200x800+10+10", 1920, 1080, work_area=wa_taskbar),
            "1200x800+60+40",
        )
        self.assertEqual(
            sanitize_window_geometry("3000x2000+10+10", 1920, 1080, work_area=wa_taskbar),
            "1860x1040+60+40",
        )
        # Tiny work area smaller than 400x300 never over-expands
        self.assertEqual(
            sanitize_window_geometry("800x600+50+50", 320, 240, work_area=(0, 0, 320, 240)),
            "320x240+0+0",
        )

    def test_03_multi_monitor_center_selection_and_disconnected_recovery(self) -> None:
        """Center-point query preserves left/right/stacked monitors and clamps disconnected ones cleanly."""
        queried_points: list[tuple[int, int]] = []

        def fake_dual_horizontal(x: int, y: int) -> tuple[int, int, int, int]:
            queried_points.append((x, y))
            if x < 0:
                return (-1920, 0, 0, 1040)
            if x >= 1920:
                return (1920, 0, 3840, 1040)
            return (0, 0, 1920, 1040)

        # Left monitor emits "+-1920+0" (strict Tk signed form, not "-1920")
        self.assertEqual(
            sanitize_window_geometry("1200x800+-1920+0", 1920, 1080, work_area_fn=fake_dual_horizontal),
            "1200x800+-1920+0",
        )
        self.assertEqual(queried_points[-1], (-1320, 400))

        # Right monitor preserves +2000+50
        self.assertEqual(
            sanitize_window_geometry("1200x800+2000+50", 1920, 1080, work_area_fn=fake_dual_horizontal),
            "1200x800+2000+50",
        )

        # Vertically stacked monitors: top-clipped window on bottom monitor checks center (700, 380) -> stays on bottom!
        def fake_stacked(x: int, y: int) -> tuple[int, int, int, int]:
            queried_points.append((x, y))
            if y < 0:
                return (0, -1080, 1920, 0)
            return (0, 0, 1920, 1040)

        self.assertEqual(
            sanitize_window_geometry("1200x820+100+-30", 1920, 1080, work_area_fn=fake_stacked),
            "1200x820+100+0",
        )
        self.assertEqual(queried_points[-1], (700, 380))

        # Disconnected monitor: MonitorFromPoint nearest returns primary (0, 0, 1920, 1040)
        res_disconn = sanitize_window_geometry(
            "1200x800+-1920+0", 1920, 1080, work_area_fn=lambda _x, _y: (0, 0, 1920, 1040)
        )
        self.assertEqual(res_disconn, "1200x800+0+0")

    def test_04_legacy_3arg_compat_and_invalid_wa_fallbacks(self) -> None:
        """All 5 legacy 3-arg test_s9c assertions and bad work_area/callback fallbacks hold."""
        self.assertEqual(sanitize_window_geometry("1280x820+2500+200", 1920, 1080), "1280x820+640+200")
        self.assertEqual(sanitize_window_geometry("1280x820+100+1500", 1920, 1080), "1280x820+100+260")
        self.assertEqual(sanitize_window_geometry("1280x820-600-300", 1920, 1080), "1280x820+40+0")
        self.assertEqual(sanitize_window_geometry("3000x2000+0+0", 1920, 1080), "1920x1080+0+0")
        self.assertEqual(sanitize_window_geometry("1280x820+100+100", 1920, 1080), "1280x820+100+100")

        # Invalid work_area or raising work_area_fn falls back cleanly to (0, 0, screen_w, screen_h)
        self.assertEqual(
            sanitize_window_geometry("1280x820+2500+200", 1920, 1080, work_area=(100, 100, 50, 200)),
            "1280x820+640+200",
        )
        self.assertEqual(
            sanitize_window_geometry(
                "1280x820+2500+200",
                1920,
                1080,
                work_area_fn=mock.Mock(side_effect=RuntimeError("boom")),
            ),
            "1280x820+640+200",
        )

    def test_05_map044_win64_hmonitor_and_delegation(self) -> None:
        """MisoraApp._get_monitor_work_area delegates to _get_work_area without ctypes.windll and preserves >2**32 HMONITOR."""
        src = inspect.getsource(MisoraApp._get_monitor_work_area)
        self.assertNotIn("ctypes.windll", src)

        from ctypes import wintypes as _wt

        hmon_type = getattr(_wt, "HMONITOR", _wt.HANDLE)
        self.assertEqual(ctypes.sizeof(hmon_type), ctypes.sizeof(ctypes.c_void_p))

        high_handle = 0x00007FF812340001
        captured: dict[str, object] = {}

        class _FakeMonitorFromPoint:
            argtypes = None
            restype = None

            def __call__(self, pt, flags):
                captured["pt"] = (pt.x, pt.y)
                captured["flags"] = flags
                return high_handle

        class _FakeGetMonitorInfoW:
            argtypes = None
            restype = None

            def __call__(self, hmon, mi_ptr):
                # Emulate pointer-sized argtypes conversion before GetMonitorInfoW receives arg0
                conv = self.argtypes[0](hmon).value
                captured["hmon_value"] = conv
                mi = mi_ptr._obj
                mi.rcWork.left = -1920
                mi.rcWork.top = 0
                mi.rcWork.right = 0
                mi.rcWork.bottom = 1040
                return 1

        fake_u32 = mock.Mock()
        fake_u32.MonitorFromPoint = _FakeMonitorFromPoint()
        fake_u32.GetMonitorInfoW = _FakeGetMonitorInfoW()

        stub = MisoraApp.__new__(MisoraApp)
        stub.winfo_screenwidth = mock.Mock(return_value=1280)
        stub.winfo_screenheight = mock.Mock(return_value=720)

        with (
            mock.patch.object(misora.sys, "platform", "win32"),
            mock.patch.object(misora.ctypes, "WinDLL", return_value=fake_u32),
        ):
            wa = stub._get_monitor_work_area(-500, 200)

        self.assertEqual(wa, (-1920, 0, 0, 1040))
        self.assertEqual(captured["hmon_value"], high_handle)
        self.assertEqual(fake_u32.MonitorFromPoint.restype, hmon_type)
        self.assertEqual(fake_u32.GetMonitorInfoW.argtypes[0], hmon_type)

        # Fallback contracts on _get_monitor_work_area (never raises even on ArgumentError),
        # while _get_work_area itself still propagates ctypes.ArgumentError (test_t08a test_probe_7(e)).
        with mock.patch.object(misora.sys, "platform", "linux"):
            self.assertEqual(stub._get_monitor_work_area(10, 20), (0, 0, 1280, 720))

        with mock.patch.object(misora, "_get_work_area", side_effect=ctypes.ArgumentError("bad")):
            self.assertEqual(stub._get_monitor_work_area(10, 20), (0, 0, 1280, 720))

        fake_argerr = mock.Mock()
        fake_argerr.MonitorFromPoint = mock.Mock(side_effect=ctypes.ArgumentError("bad"))
        fake_argerr.GetMonitorInfoW = mock.Mock(return_value=1)
        with (
            mock.patch.object(misora.sys, "platform", "win32"),
            mock.patch.object(misora.ctypes, "WinDLL", return_value=fake_argerr),
        ):
            with self.assertRaises(ctypes.ArgumentError):
                _get_work_area(10, 20, fallback_widget=stub)

    def test_06_clamp_window_to_work_area_guards_and_noops(self) -> None:
        """_clamp_window_to_work_area clamps normal off-screen windows, skips non-normal/withdrawn/valid, and preserves caller size."""
        def make_stub(cur_geom: str, state: str = "normal", withdrew: bool = False, destroyed: bool = False, exists: bool = True):
            app = MisoraApp.__new__(MisoraApp)
            applied: list[str] = []
            app.winfo_exists = lambda: exists
            app._destroyed = destroyed
            app._caller_withdrew = withdrew
            app.state = lambda: state
            app.update_idletasks = lambda: None
            app.winfo_screenwidth = lambda: 1920
            app.winfo_screenheight = lambda: 1080
            app._get_monitor_work_area = lambda _x, _y: (0, 0, 1920, 1040)
            app.logger = mock.Mock()
            app._saved_geometry = "800x600+0+0"

            def fake_geometry(val=None):
                if val is None:
                    return cur_geom
                applied.append(val)
                return ""

            app.geometry = fake_geometry
            return app, applied

        # 1. Off-screen right clamped
        a1, applied1 = make_stub("1280x720+1790+100")
        a1._clamp_window_to_work_area()
        self.assertEqual(applied1, ["1280x720+640+100"])

        # 2. Valid caller override preserved (no-op, does NOT revert to _saved_geometry)
        a2, applied2 = make_stub("1280x720+50+50")
        a2._clamp_window_to_work_area()
        self.assertEqual(applied2, [])

        # 3. Degenerate 1x1+0+0 skipped
        a3, applied3 = make_stub("1x1+0+0")
        a3._clamp_window_to_work_area()
        self.assertEqual(applied3, [])

        # 4. Non-normal states (zoomed / iconic / withdrawn) and _caller_withdrew skipped
        for st in ("zoomed", "iconic", "withdrawn"):
            ax, appliedx = make_stub("1936x1056+-8+-8", state=st)
            ax._clamp_window_to_work_area()
            self.assertEqual(appliedx, [], f"state={st} must skip clamping")

        a4, applied4 = make_stub("1280x720+1790+100", withdrew=True)
        a4._clamp_window_to_work_area()
        self.assertEqual(applied4, [])

    def test_07_bare_tk_real_geometry_roundtrip(self) -> None:
        """One bare withdrawn tk.Tk() verifies real wm_geometry('1200x800+-1920+0') parse & clamp roundtrip."""
        root = tk.Tk()
        try:
            root.withdraw()
            root.wm_geometry("1200x800+-1920+0")
            root.update_idletasks()
            raw_g = root.geometry()
            # Keep left-monitor position when left monitor exists
            kept = sanitize_window_geometry(raw_g, 1920, 1080, work_area=(-1920, 0, 0, 1040))
            self.assertEqual(kept, "1200x800+-1920+0")
            # Clamp back onto primary when left monitor disconnected
            clamped = sanitize_window_geometry(raw_g, 1920, 1080, work_area=(0, 0, 1920, 1040))
            self.assertEqual(clamped, "1200x800+0+0")
            root.wm_geometry(clamped)
            root.update_idletasks()
            self.assertEqual(root.geometry(), "1200x800+0+0")
        finally:
            try:
                root.destroy()
            except Exception:
                pass
            tk._default_root = None
            gc.collect()

    def test_08_save_user_prefs_preserves_geometry_when_minimized_withdrawn_or_degenerate(self) -> None:
        """_save_user_prefs never overwrites valid _saved_geometry with minimized (-32000), withdrawn, or 1x1."""
        tmp = Path(tempfile.mkdtemp(prefix="misora_w2_02_prefs_"))
        orig_cfg = misora.CONFIG_PATH
        try:
            cfg = tmp / "misora_config.json"
            misora.CONFIG_PATH = cfg

            app = types.SimpleNamespace()
            app._save_user_prefs = MisoraApp._save_user_prefs.__get__(app)
            app.prefs = dict(misora.DEFAULT_PREFS)
            app.theme = dict(misora.DEFAULT_PREFS["theme"])
            app.logger = mock.Mock()
            app.logger.get_config_snapshot.return_value = {"log_to_file": False, "level": "Info", "categories": {}}
            app.backup_folder = ""
            app.datamine_exe = ""
            app.external_editor_path = ""
            app.notepadpp_path = ""
            app.show_line_numbers = True
            app.show_column_ruler = True
            app.xuat_archive_strategy = "combined"
            app._saved_geometry = "1200x800+100+100"
            app._cleanup_config_tmp_file = lambda _p: False

            for st, g in (
                ("iconic", "160x28+-32000+-32000"),
                ("withdrawn", "1x1+0+0"),
                ("normal", "1x1+0+0"),
                ("normal", "160x28+-32000+-32000"),
            ):
                app.state = lambda _st=st: _st
                app.geometry = lambda _g=g: _g
                self.assertTrue(app._save_user_prefs(silent=True))
                data = json.loads(cfg.read_text(encoding="utf-8"))
                self.assertEqual(data["window_geometry"], "1200x800+100+100", f"Failed on state={st} geom={g}")

            # Valid negative-X left-monitor normal geometry DOES persist & update _saved_geometry
            app.state = lambda: "normal"
            app.geometry = lambda: "1200x800+-1920+0"
            self.assertTrue(app._save_user_prefs(silent=True))
            data = json.loads(cfg.read_text(encoding="utf-8"))
            self.assertEqual(data["window_geometry"], "1200x800+-1920+0")
            self.assertEqual(app._saved_geometry, "1200x800+-1920+0")
        finally:
            misora.CONFIG_PATH = orig_cfg
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
