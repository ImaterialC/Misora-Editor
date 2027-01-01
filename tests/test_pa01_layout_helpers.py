"""Pure-Python/headless tests for PA-01 adaptive presentation helpers."""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from ui.pa01_layout import (
    BOX0_SUMMARY_MAX_DIGITS,
    BOX0_SUMMARY_MAX_LINES,
    PA01_COMPACT_TOOLBAR_WIDTH,
    PA01_NARROW_WIDTH,
    apply_pa01_adaptive_controls,
    apply_pa01_responsive_panels,
    box_action_state,
    cancel_drawer_restore,
    collapse_left_panel_if_narrow,
    delete_artificial_action_state,
    drawer_pin_icon,
    format_box_counter_text,
    get_pa01_box_cluster_palette,
    get_pa01_select_state,
    is_pa01_narrow_mode,
    measure_box0_summary_metrics,
    select_active_editor_text,
    set_tooltip_text,
    sync_pa01_box_select_toggle,
    sync_pa01_footer_labels,
    sync_pa01_nav_capsule,
    sync_pa01_preview_button,
    sync_pa01_view_segments,
    sync_box_actions,
    sync_right_rail_visibility,
    sync_select_box_placement,
    toggle_pa01_box_selection,
    update_voice_cue_badge,
)
from ui.theme_utils import THEME_PRESETS, wcag_contrast_ratio


class FakeWidget:
    def __init__(self, *, manager: str = "", text: str = "", image: str = "", klass: str = "Button"):
        self.manager = manager
        self.options = {"text": text, "image": image}
        self.options.update({"state": "normal", "cursor": "arrow"})
        self.klass = klass
        self.pack_calls = []
        self.config_calls = []
        self.grid_configures = {}

    def winfo_exists(self):
        return True

    def winfo_manager(self):
        return self.manager

    def winfo_class(self):
        return self.klass

    def cget(self, name):
        return self.options.get(name, "")

    def configure(self, **kwargs):
        self.options.update(kwargs)
        self.config_calls.append(kwargs)

    config = configure

    def pack(self, **kwargs):
        self.manager = "pack"
        self.pack_calls.append(kwargs)

    def pack_forget(self):
        self.manager = ""

    def grid_columnconfigure(self, index, **kwargs):
        self.grid_configures[index] = kwargs


class FakeCanvas(FakeWidget):
    def __init__(self):
        super().__init__(klass="Canvas")
        self.item_configures = []

    def itemconfigure(self, item_id, **kwargs):
        self.item_configures.append((item_id, kwargs))


class FakeMenu:
    def __init__(self, entries):
        self.entries = dict(entries)
        self.configure_calls = []

    def entrycget(self, index, option):
        return self.entries[index][option]

    def entryconfigure(self, index, **kwargs):
        self.entries[index].update(kwargs)
        self.configure_calls.append((index, kwargs))


class FakeTooltip:
    def __init__(self, text):
        self.text = text
        self.calls = []

    def set_text(self, text):
        self.text = text
        self.calls.append(text)


class TestPA01LayoutHelpers(unittest.TestCase):
    def test_delete_artificial_action_state_and_sync_box_actions(self):
        from core.continuation_box import insert_continuation_box
        from core.story_ast import Record, StoryDocument

        doc = StoryDocument([
            Record(cmd_id=6, cmd_name="print", args=["A", "original"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["B", "second"]),
        ])
        insert_continuation_box(doc, 0)
        insert_continuation_box(doc, 2)
        app = SimpleNamespace(current_doc=doc, current_box_idx=1, is_box0_active=False, _selected_boxes=set())
        self.assertEqual(delete_artificial_action_state(app), (None, True, True))
        app._locked_boxes = {1}
        self.assertFalse(delete_artificial_action_state(app)[2])
        app._selected_boxes = {0, 1, 2, 3}
        app.is_box_locked = lambda i: i == 1
        self.assertEqual(delete_artificial_action_state(app), (None, True, True))
        button = FakeWidget(text="Delete Box")
        badge = FakeWidget()
        app.btn_delete_artificial_box = button
        app.lbl_inserted_badge = badge
        app.btn_box_insert = FakeWidget()
        sync_box_actions(app)
        self.assertEqual(button.cget("text"), "Delete Selected (1)")
        app._selected_boxes = {0, 2}
        self.assertFalse(delete_artificial_action_state(app)[2])
        sync_box_actions(app)
        self.assertEqual(button.winfo_manager(), "")

    def test_empirical_tier_matrix_palette_and_tolerance_wrap(self):
        from core.ruler_tiers import compute_dialogue_tier, get_tier_palette
        from core.word_wrap import wrap_text
        from ui.theme_utils import wcag_contrast_ratio

        widths = {54: 540, 59: 590, 66: 660, 74: 740}
        cases = ((540, 3, 1), (590, 3, 2), (600, 3, 3), (700, 3, 4), (741, 3, 5), (1, 4, 3), (1, 5, 5))
        for px, lines, expected in cases:
            self.assertEqual(compute_dialogue_tier(px, lines, widths).tier, expected)
        for light in (True, False):
            palette = get_tier_palette(light)
            for tier in range(2, 6):
                self.assertGreaterEqual(wcag_contrast_ratio(palette[tier]["hl_fg"], palette[tier]["hl_bg"]), 4.5)
        measure = lambda text: len(text) * 10
        text = "x" * 56
        self.assertFalse(wrap_text(text, measure, safe_width=540, tolerance_max_width_px=590).changed)
        self.assertTrue(wrap_text(text, measure, safe_width=540, tolerance_max_width_px=590).still_overflows_width)
        self.assertTrue(wrap_text("x" * 61, measure, safe_width=540, tolerance_max_width_px=590).changed)

    def test_box_action_state_covers_document_and_selection_reasons(self):
        app = SimpleNamespace()
        self.assertEqual(box_action_state(app), ("Open a story file first", False))

        app.subtitle_session = True
        self.assertEqual(box_action_state(app), ("Unavailable in Movie Subtitle mode", False))
        app.subtitle_session = False

        app.current_doc = SimpleNamespace(boxes=[], supports_structural_edits=True)
        app.current_box_idx = 0
        app.is_box0_active = False
        self.assertEqual(box_action_state(app), ("This story has no dialogue box to continue", True))

        app.current_doc = SimpleNamespace(boxes=[object(), object()], supports_structural_edits=True)
        app.is_box0_active = True
        self.assertEqual(box_action_state(app), ("Select a dialogue box after Meta (Dialogue Box #0)", True))

        app.is_box0_active = False
        app.current_box_idx = 9
        self.assertEqual(box_action_state(app), ("Select a dialogue box to continue", False))
        app.current_box_idx = 0
        self.assertEqual(box_action_state(app), (None, True))

        app.current_doc = SimpleNamespace(
            boxes=[object()], supports_structural_edits=False, doc_kind="lipsync_others",
        )
        self.assertEqual(box_action_state(app), ("Unavailable for LipSyncOthers bundles", True))

    def test_box_action_sync_updates_live_controls_independently_and_idempotently(self):
        button = FakeWidget()
        button.options["state"] = "disabled"
        tooltip = FakeTooltip("old tip")
        button._tooltip = tooltip
        menu = FakeMenu({4: {"state": "disabled"}, 5: {"state": "disabled"}})
        app = SimpleNamespace(
            current_doc=SimpleNamespace(boxes=[object()], supports_structural_edits=True),
            current_box_idx=0,
            is_box0_active=False,
            btn_box_insert=button,
            edit_menu=menu,
            _idx_edit_insert_continuation=4,
            _idx_edit_paste_boxes=5,
        )

        sync_box_actions(app)
        self.assertEqual(button.cget("state"), "normal")
        self.assertEqual(button.cget("cursor"), "hand2")
        self.assertEqual(tooltip.text, "Insert Continuation Box — Add a blank dialogue box after this one with the same speaker and no audio or lip-sync")
        self.assertEqual(menu.entries[4]["state"], "normal")
        self.assertEqual(menu.entries[5]["state"], "normal")
        first_tip_count = len(tooltip.calls)
        first_menu_count = len(menu.configure_calls)
        sync_box_actions(app)
        self.assertEqual(len(tooltip.calls), first_tip_count)
        self.assertEqual(len(menu.configure_calls), first_menu_count)

        app.is_box0_active = True
        sync_box_actions(app)
        self.assertEqual(button.cget("state"), "disabled")
        self.assertEqual(button.cget("cursor"), "arrow")
        self.assertEqual(menu.entries[4]["state"], "disabled")
        self.assertEqual(menu.entries[5]["state"], "normal")

        # Missing/destroyed button does not prevent the live menu from syncing.
        app.btn_box_insert = None
        app.is_box0_active = False
        app.current_box_idx = -1
        sync_box_actions(app)
        self.assertEqual(menu.entries[4]["state"], "disabled")
        self.assertEqual(menu.entries[5]["state"], "disabled")

        # Missing menu indices and menu do not prevent button availability/tip updates.
        app.edit_menu = None
        app.current_box_idx = 0
        sync_box_actions(app)

    def test_select_box_gutter_and_fallback_placements_are_deterministic(self):
        canvas = FakeCanvas()
        fallback = FakeWidget()
        clean_editor = FakeWidget(manager="pack")
        box0_panel = FakeWidget(manager="pack")
        app = SimpleNamespace(
            ruler_clean=canvas,
            _pa01_select_box_canvas_item=17,
            selection_fallback_strip=fallback,
            clean_editor_row=clean_editor,
            panel_box0_metadata=box0_panel,
            show_line_numbers=True,
            show_column_ruler=True,
            is_box0_active=False,
            var_continuous_view=SimpleNamespace(get=lambda: False),
        )

        sync_select_box_placement(app)
        self.assertEqual(canvas.item_configures[-1], (17, {"state": "normal"}))
        self.assertEqual(fallback.winfo_manager(), "")

        app.show_line_numbers = False
        sync_select_box_placement(app)
        self.assertEqual(canvas.item_configures[-1], (17, {"state": "hidden"}))
        self.assertEqual(fallback.winfo_manager(), "pack")
        self.assertIs(fallback.pack_calls[-1]["before"], clean_editor)

        fallback.pack_forget()
        app.show_line_numbers = True
        app.is_box0_active = True
        sync_select_box_placement(app)
        self.assertEqual(canvas.item_configures[-1], (17, {"state": "hidden"}))
        self.assertIs(fallback.pack_calls[-1]["before"], box0_panel)

        fallback.pack_forget()
        app.is_box0_active = False
        app.var_continuous_view = SimpleNamespace(get=lambda: True)
        sync_select_box_placement(app)
        self.assertEqual(canvas.item_configures[-1], (17, {"state": "hidden"}))
        self.assertEqual(fallback.winfo_manager(), "")

    def test_adaptive_controls_compact_then_restore_with_pixel_safe_image_widths(self):
        with_image = FakeWidget(text="Select All", image="photo", klass="Button")
        image_check = FakeWidget(text="Select Boxes", image="photo", klass="Checkbutton")
        dpi_image = FakeWidget(text="Replace", image="photo", klass="Button")
        dpi_image.tk = SimpleNamespace(call=lambda *_args: 30)
        no_image = FakeWidget(text="Cut", image="", klass="Button")
        ttk_button = FakeWidget(text="All", image="", klass="TButton")
        app = SimpleNamespace(
            _pa01_adaptive_button_names=(
                "with_image", "image_check", "dpi_image", "no_image", "ttk_button",
            ),
            with_image=with_image,
            image_check=image_check,
            dpi_image=dpi_image,
            no_image=no_image,
            ttk_button=ttk_button,
            winfo_width=lambda: 800,
        )

        self.assertEqual(PA01_NARROW_WIDTH, 1000)
        self.assertEqual(PA01_COMPACT_TOOLBAR_WIDTH, 760)
        self.assertFalse(apply_pa01_adaptive_controls(app, 800))
        self.assertTrue(apply_pa01_adaptive_controls(app, 700))
        for widget in (with_image, image_check, dpi_image):
            # Classic Tk image-bearing controls use pixel units for width.
            expected_width = 38 if widget is dpi_image else 26
            self.assertEqual(widget.options["width"], expected_width)
            self.assertGreater(widget.options["width"], 12, "image buttons must not be clipped to character-count pixels")
            self.assertEqual(widget.options["text"], "")
            self.assertEqual(widget.options["compound"], "none")
        self.assertEqual(no_image.options["text"], "C")
        self.assertEqual(no_image.options["width"], 2)
        self.assertNotIn("padx", ttk_button.config_calls[-1])
        self.assertNotIn("pady", ttk_button.config_calls[-1])

        self.assertFalse(apply_pa01_adaptive_controls(app, 1280))
        for widget in (with_image, image_check, dpi_image):
            self.assertEqual(widget.options["width"], 0, "wide image-bearing classic widgets must use natural width")
            self.assertEqual(
                widget.options["text"],
                "Select All" if widget is with_image else ("Select Boxes" if widget is image_check else "Replace"),
            )
        self.assertEqual(no_image.options["text"], "Cut")
        self.assertEqual(no_image.options["width"], 5)
        self.assertEqual(ttk_button.options["text"], "All")
        self.assertEqual(ttk_button.options["width"], 5)

    def test_header_grid_uses_balanced_tracks_wide_and_relaxed_tracks_narrow(self):
        from ui.pa01_layout import sync_pa01_header_grid

        header = FakeWidget()
        app = SimpleNamespace(gd_header=header, winfo_width=lambda: 1280)
        self.assertTrue(sync_pa01_header_grid(app, 1280))
        self.assertEqual(header.grid_configures[0], {"weight": 1, "uniform": "hdr_side"})
        self.assertEqual(header.grid_configures[1], {"weight": 0, "uniform": ""})
        self.assertEqual(header.grid_configures[2], {"weight": 1, "uniform": "hdr_side"})

        self.assertFalse(sync_pa01_header_grid(app, 768))
        self.assertEqual(header.grid_configures[0], {"weight": 1, "uniform": ""})
        self.assertEqual(header.grid_configures[2], {"weight": 1, "uniform": ""})

    def test_snap_mode_collapses_and_restores_only_previously_visible_panels(self):
        left = FakeWidget()
        right = FakeWidget()
        transitions = []
        app = SimpleNamespace(
            _dock_collapsed=False,
            _side_drawer_visible=True,
            _side_drawer_tab="glossary",
            left_rail=left,
            right_rail=right,
            winfo_width=lambda: 946,
            _set_left_panel_visible=lambda visible: (transitions.append(("left", visible)), setattr(app, "_dock_collapsed", not visible)),
            _close_side_drawer=lambda: (transitions.append(("right-close",)), setattr(app, "_side_drawer_visible", False)),
            _open_side_drawer=lambda tab: (transitions.append(("right-open", tab)), setattr(app, "_side_drawer_visible", True)),
        )

        self.assertTrue(apply_pa01_responsive_panels(app, 946))
        self.assertEqual(transitions, [("left", False), ("right-close",)])
        self.assertEqual(right.winfo_manager(), "pack")
        self.assertTrue(app._pa01_restore_left_on_wide)
        self.assertTrue(app._pa01_restore_right_on_wide)

        self.assertFalse(apply_pa01_responsive_panels(app, 1280))
        self.assertEqual(transitions[-2:], [("left", True), ("right-open", "glossary")])
        self.assertEqual(right.winfo_manager(), "")
        self.assertFalse(app._pa01_restore_left_on_wide)
        self.assertFalse(app._pa01_restore_right_on_wide)

    def test_session_pin_keeps_drawer_until_editor_would_drop_below_420(self):
        restored = []
        app = SimpleNamespace(
            _side_drawer_visible=True, _side_drawer_tab="mtl", _dock_collapsed=False,
            _set_left_panel_visible=lambda visible: setattr(app, "_dock_collapsed", not visible),
            _close_side_drawer=lambda: setattr(app, "_side_drawer_visible", False),
            _open_side_drawer=lambda tab: (restored.append(tab), setattr(app, "_side_drawer_visible", True)),
        )
        app._side_drawer_pinned = False
        self.assertEqual(drawer_pin_icon(app), "📍")
        app._side_drawer_pinned = True
        self.assertEqual(drawer_pin_icon(app), "📌")
        apply_pa01_responsive_panels(app, 1280)
        apply_pa01_responsive_panels(app, 946)
        self.assertTrue(app._dock_collapsed)
        self.assertTrue(app._side_drawer_visible)
        app._side_drawer_tab = "ai_prompt"
        # 420 editor + 330 drawer + 54 padding, rail, borders and sash.
        apply_pa01_responsive_panels(app, 804)
        self.assertTrue(app._side_drawer_visible)
        apply_pa01_responsive_panels(app, 803)
        self.assertFalse(app._side_drawer_visible)
        app._side_drawer_tab = "mtl"
        apply_pa01_responsive_panels(app, 804)
        self.assertEqual(restored, ["ai_prompt"])
        apply_pa01_responsive_panels(app, 1280)
        self.assertFalse(app._dock_collapsed)
        self.assertEqual(restored, ["ai_prompt"])

    def test_widened_drawer_does_not_reopen_on_repeated_configure(self):
        restored = []
        app = SimpleNamespace(
            _side_drawer_pinned=True, _side_drawer_visible=True, _dock_collapsed=True,
            _side_drawer_tab="glossary", side_drawer=object(),
            h_paned=SimpleNamespace(panecget=lambda pane, option: "480"),
            _close_side_drawer=lambda: setattr(app, "_side_drawer_visible", False),
            _open_side_drawer=restored.append,
        )
        apply_pa01_responsive_panels(app, 946)
        self.assertFalse(app._side_drawer_visible)
        apply_pa01_responsive_panels(app, 946)
        self.assertEqual(restored, [])
        apply_pa01_responsive_panels(app, 1280)
        self.assertEqual(restored, ["glossary"])

    def test_manual_close_cancels_snap_restore_even_when_pinned(self):
        class Drawer(SimpleNamespace):
            def _open_side_drawer(self, tab):
                self._side_drawer_visible = True

            def _close_side_drawer(self):
                cancel_drawer_restore(self)
                self._side_drawer_visible = False

        for pinned in (False, True):
            with self.subTest(pinned=pinned):
                app = Drawer(
                    _side_drawer_pinned=pinned, _side_drawer_visible=True,
                    _side_drawer_tab="glossary", _dock_collapsed=True,
                )
                apply_pa01_responsive_panels(app, 740)
                self.assertTrue(app._pa01_restore_right_on_wide)
                app._close_side_drawer()
                self.assertFalse(app._pa01_restore_right_on_wide)
                self.assertIsNone(app._pa01_restore_right_tab)
                apply_pa01_responsive_panels(app, 946)
                apply_pa01_responsive_panels(app, 1280)
                self.assertFalse(app._side_drawer_visible)

    def test_right_rail_stays_visible_when_drawer_closed_across_wide_and_narrow(self):
        left = FakeWidget()
        right = FakeWidget()
        v_paned = FakeWidget(manager="pack")
        transitions = []
        app = SimpleNamespace(
            _dock_collapsed=False,
            _side_drawer_visible=False,
            _side_drawer_tab="mtl",
            left_rail=left,
            right_rail=right,
            v_paned=v_paned,
            winfo_width=lambda: 1280,
            _set_left_panel_visible=lambda visible: (transitions.append(("left", visible)), setattr(app, "_dock_collapsed", not visible)),
            _close_side_drawer=lambda: (transitions.append(("right-close",)), setattr(app, "_side_drawer_visible", False), sync_right_rail_visibility(app)),
            _open_side_drawer=lambda tab: (transitions.append(("right-open", tab)), setattr(app, "_side_drawer_visible", True), sync_right_rail_visibility(app)),
        )

        # Wide startup with drawer closed: right_rail must be packed before v_paned
        self.assertFalse(apply_pa01_responsive_panels(app, 1280))
        self.assertEqual(right.winfo_manager(), "pack")
        self.assertIs(right.pack_calls[-1]["before"], v_paned)

        # Wide -> narrow -> wide with drawer closed keeps right_rail visible throughout
        self.assertTrue(apply_pa01_responsive_panels(app, 946))
        self.assertEqual(right.winfo_manager(), "pack")
        self.assertFalse(app._pa01_restore_right_on_wide)

        self.assertFalse(apply_pa01_responsive_panels(app, 1280))
        self.assertEqual(right.winfo_manager(), "pack")
        self.assertFalse(app._side_drawer_visible)
        self.assertEqual([t for t in transitions if t[0] == "right-open"], [])

        # Wide open -> hides right_rail; wide close -> restores right_rail
        app._open_side_drawer("mtl")
        self.assertEqual(right.winfo_manager(), "")
        app._close_side_drawer()
        self.assertEqual(right.winfo_manager(), "pack")

    def test_collapse_left_panel_if_narrow_only_collapses_below_threshold(self):
        calls = []
        wide_app = SimpleNamespace(
            _dock_collapsed=False,
            _pa01_narrow_mode=False,
            winfo_width=lambda: 1280,
            _set_left_panel_visible=lambda visible: (calls.append(visible), setattr(wide_app, "_dock_collapsed", not visible)),
        )
        self.assertFalse(is_pa01_narrow_mode(wide_app))
        self.assertFalse(collapse_left_panel_if_narrow(wide_app))
        self.assertEqual(calls, [])
        self.assertFalse(wide_app._dock_collapsed)

        narrow_app = SimpleNamespace(
            _dock_collapsed=False,
            _pa01_narrow_mode=True,
            winfo_width=lambda: 946,
            _set_left_panel_visible=lambda visible: (calls.append(visible), setattr(narrow_app, "_dock_collapsed", not visible)),
        )
        self.assertTrue(is_pa01_narrow_mode(narrow_app))
        self.assertTrue(collapse_left_panel_if_narrow(narrow_app))
        self.assertEqual(calls, [False])
        self.assertTrue(narrow_app._dock_collapsed)
        self.assertFalse(collapse_left_panel_if_narrow(narrow_app))
        self.assertEqual(calls, [False])

        unrealized_narrow = SimpleNamespace(
            _dock_collapsed=False,
            _pa01_narrow_mode=True,
            winfo_width=lambda: 1,
            _set_left_panel_visible=lambda visible: (calls.append(("unrealized", visible)), setattr(unrealized_narrow, "_dock_collapsed", not visible)),
        )
        self.assertTrue(is_pa01_narrow_mode(unrealized_narrow))
        self.assertTrue(collapse_left_panel_if_narrow(unrealized_narrow))
        self.assertEqual(calls[-1], ("unrealized", False))

    def test_text_select_all_targets_active_editor_and_preserves_widget_api(self):
        class TextWidget:
            def __init__(self):
                self.calls = []

            def winfo_exists(self):
                return True

            def focus_set(self):
                self.calls.append(("focus",))

            def tag_add(self, *args):
                self.calls.append(("tag_add", *args))

            def mark_set(self, *args):
                self.calls.append(("mark_set", *args))

            def see(self, *args):
                self.calls.append(("see", *args))

        widget = TextWidget()
        app = SimpleNamespace(_get_active_text_widget=lambda: widget)
        select_active_editor_text(app)
        self.assertIn(("tag_add", "sel", "1.0", "end-1c"), widget.calls)
        self.assertIn(("mark_set", "insert", "end-1c"), widget.calls)
        self.assertIn(("focus",), widget.calls)

    def test_voice_cue_is_ellipsized_but_tooltip_keeps_full_source(self):
        class Tooltip:
            text = ""

        label = FakeWidget(text="")
        label._tooltip = Tooltip()
        segs = FakeWidget(text="")

        app = SimpleNamespace(lbl_voice_cue=label, lbl_segs_badge=segs)
        full_cue = "vo_adv_a_very_long_voice_cue_identifier_that_should_be_ellipsized"
        update_voice_cue_badge(app, full_cue, 3)

        self.assertTrue(label.options["text"].startswith("🔊 "))
        self.assertIn("…", label.options["text"])
        self.assertTrue(label.options["text"].endswith("(3 segs)"))
        self.assertIn(full_cue, label._tooltip.text)
        self.assertEqual(segs.options["text"], "")

    def test_segmented_view_mode_uses_readable_selected_and_unselected_colors(self):
        toggle = FakeWidget(text="Dialogue")
        app = SimpleNamespace(
            theme={"bg_editor": "#f4f4f4", "fg_text": "#202020", "bg_panel": "#ffffff"},
            var_continuous_view=SimpleNamespace(get=lambda: False),
            cb_dialogue_mode=toggle,
            cb_cont=toggle,
        )
        sync_pa01_view_segments(app)
        self.assertEqual(toggle.options["bg"], "#673b90")
        self.assertEqual(toggle.options["fg"], "#ffffff")
        self.assertEqual(toggle.options["text"], "Dialogue")
        self.assertEqual(toggle.options["relief"], "flat")

        app.var_continuous_view = SimpleNamespace(get=lambda: True)
        sync_pa01_view_segments(app)
        self.assertEqual(toggle.options["bg"], "#673b90")
        self.assertEqual(toggle.options["fg"], "#ffffff")
        self.assertEqual(toggle.options["text"], "All Script")
        self.assertEqual(toggle.options["relief"], "flat")

    def test_nav_counter_format_and_three_mode_select_toggle_helpers(self):
        self.assertEqual(format_box_counter_text(0, 4, is_box0=True, compact=False), "Meta")
        self.assertEqual(format_box_counter_text(0, 4, is_box0=True, compact=True), "Meta")
        self.assertEqual(format_box_counter_text(0, 4, is_box0=False, compact=False), "Box 1 / 4")
        self.assertEqual(format_box_counter_text(0, 4, is_box0=False, compact=True), "1/4")

        # Row 1 capsule and footer helpers: Row 1 keeps text even when _pa01_compact_mode=True;
        # footer shortens below 760 and restores at >= 760.
        lbl_counter = FakeWidget(text="Box 0 / 0")
        cb_xuat = FakeWidget(text="Also update matching XUAT .txt dictionary on Save")
        btn_rev = FakeWidget(text=" Revert Box")
        btn_sav = FakeWidget(text=" Inject / Export... (Ctrl+Shift+S)")
        nav_app = SimpleNamespace(
            _pa01_compact_mode=True,
            _pa01_nav_state=(0, 4, False),
            lbl_box_counter=lbl_counter,
            cb_sync_xuat=cb_xuat,
            btn_revert=btn_rev,
            btn_save=btn_sav,
        )
        sync_pa01_nav_capsule(nav_app)
        self.assertEqual(lbl_counter.options["text"], "Box 1 / 4")
        self.assertEqual(lbl_counter.options["width"], 11)
        self.assertTrue(sync_pa01_footer_labels(nav_app, 620))
        self.assertEqual(cb_xuat.options["text"], "Sync XUAT")
        self.assertEqual(btn_rev.options["text"], "Revert")
        self.assertEqual(btn_sav.options["text"], "Inject")
        self.assertFalse(sync_pa01_footer_labels(nav_app, 768))
        self.assertEqual(cb_xuat.options["text"], "Also update matching XUAT .txt dictionary on Save")
        self.assertEqual(btn_rev.options["text"], " Revert Box")
        self.assertEqual(btn_sav.options["text"], " Inject / Export... (Ctrl+Shift+S)")

        events = []
        btn = FakeWidget(text="Select")
        btn._tooltip = SimpleNamespace(set_text=lambda t: setattr(btn._tooltip, "text", t), text="")
        doc = SimpleNamespace(boxes=[object(), object()], has_metadata=lambda: True)
        app = SimpleNamespace(
            theme=THEME_PRESETS["Misora Purple & White"],
            current_doc=doc,
            _selected_boxes=set(),
            btn_box_select_toggle=btn,
            _on_select_all_boxes=lambda: (
                events.append("all"),
                app._selected_boxes.update({-1, 0, 1}),
            ),
            _on_deselect_all_boxes=lambda: (
                events.append("none"),
                app._selected_boxes.clear(),
            ),
        )
        self.assertEqual(get_pa01_select_state(app), ("none", 0, 3))
        sync_pa01_box_select_toggle(app)
        self.assertEqual(btn._tooltip.text, "Select All Dialogue Boxes — 0 selected")

        app._selected_boxes = {0}
        self.assertEqual(get_pa01_select_state(app), ("partial", 1, 3))
        sync_pa01_box_select_toggle(app)
        self.assertEqual(
            btn._tooltip.text,
            "Some selected — 1/3 dialogue boxes selected (click to select all dialogue boxes)",
        )
        self.assertNotIn("One selected", btn._tooltip.text)

        toggle_pa01_box_selection(app)
        self.assertEqual(events[-1], "all")
        self.assertEqual(get_pa01_select_state(app), ("all", 3, 3))
        sync_pa01_box_select_toggle(app)
        self.assertEqual(
            btn._tooltip.text,
            "Deselect All Dialogue Boxes — All 3/3 dialogue boxes selected",
        )

        toggle_pa01_box_selection(app)
        self.assertEqual(events[-1], "none")
        self.assertEqual(get_pa01_select_state(app), ("none", 0, 3))

    def test_box0_summary_57d_5l_measurement_and_tooltip_helper(self):
        self.assertEqual(BOX0_SUMMARY_MAX_DIGITS, 57)
        self.assertEqual(BOX0_SUMMARY_MAX_LINES, 5)
        d, lines, ov = measure_box0_summary_metrics("Short summary.", lambda s: len(s) * 10, 540)
        self.assertEqual((d, lines, ov), (14, 1, False))
        d2, lines2, ov2 = measure_box0_summary_metrics("\n".join(["Hello"] * 6), lambda s: len(s) * 10, 540)
        self.assertEqual((d2, lines2, ov2), (5, 6, True))

        called = []
        w1 = FakeWidget()
        w1._tooltip = SimpleNamespace(set_text=lambda t: called.append(t), text="")
        set_tooltip_text(w1, "via_method")
        self.assertEqual(called, ["via_method"])

        w2 = FakeWidget()
        w2._tooltip = SimpleNamespace(text="")
        set_tooltip_text(w2, "via_attr")
        self.assertEqual(w2._tooltip.text, "via_attr")

    def test_summary_preserves_spaces_and_mixed_palette_contrast(self):
        from ui.theme_utils import get_all_script_card_palette, best_contrast_fg

        self.assertEqual(measure_box0_summary_metrics(" " * 80, len, 54), (57, 2, False))
        self.assertEqual(measure_box0_summary_metrics(" x ", len, 54)[0], 3)
        for bg in ("#888888", "#7a7a7a"):
            theme = dict.fromkeys(("fg_text", "bg_panel", "accent_blue", "highlight_bg"), bg)
            pal = get_all_script_card_palette(theme, is_active=False, is_selected=True)
            self.assertGreaterEqual(wcag_contrast_ratio(bg, best_contrast_fg(bg)), 4.5)
            self.assertGreaterEqual(wcag_contrast_ratio(pal["card_bg"], pal["fg"]), 4.5)
            self.assertNotEqual(pal["rail_bg"], pal["card_bg"])

    def test_box_cluster_palette_is_theme_aware_and_wcag_accessible(self):
        light_pal = get_pa01_box_cluster_palette(THEME_PRESETS["Misora Purple & White"], is_light=True)
        dark_pal = get_pa01_box_cluster_palette(THEME_PRESETS["Misora Classic (Dark)"], is_light=False)
        self.assertNotEqual(light_pal["cluster_bg"], dark_pal["cluster_bg"])
        self.assertNotEqual(light_pal["cluster_bg"], "#4b2e68")
        for name, theme in THEME_PRESETS.items():
            pal = get_pa01_box_cluster_palette(theme)
            self.assertGreaterEqual(wcag_contrast_ratio(pal["btn_fg"], pal["btn_bg"]), 4.5, name)
            self.assertGreaterEqual(wcag_contrast_ratio(pal["cluster_fg"], pal["cluster_bg"]), 4.5, name)

    def test_unrealized_sentinel_width_does_not_trigger_compact_or_narrow_mode(self):
        btn = FakeWidget(text="All", image="photo", klass="TButton")
        app = SimpleNamespace(
            _pa01_adaptive_button_names=("btn",),
            _pa01_compact_mode=False,
            _pa01_narrow_mode=False,
            btn=btn,
            winfo_width=lambda: 1,
        )
        self.assertFalse(apply_pa01_adaptive_controls(app))
        self.assertFalse(apply_pa01_responsive_panels(app))
        self.assertEqual(btn.config_calls, [])


class TestV153DialogueResize(unittest.TestCase):
    """V153-STEP1 calibrated Normal resize profile (core/ruler_tiers.py)."""

    @staticmethod
    def _widths():
        from core.ruler_tiers import measure_resize_widths, PROFILE_CALIBRATED_S23_NORMAL

        return measure_resize_widths(lambda s: len(s) * 10, PROFILE_CALIBRATED_S23_NORMAL)

    def test_measure_resize_widths_and_invalid_measure(self):
        from core.ruler_tiers import (
            PROFILE_CALIBRATED_S23_NORMAL, PROFILE_LEGACY_54,
            compute_tier_reference_widths, measure_resize_widths,
        )

        widths = self._widths()
        self.assertEqual(widths, {57: 570, 60: 600, 67: 670, 72: 720, 96: 960, 115: 1150, 144: 1440})

        # Non-monotonic or non-positive measurements invalidate the whole profile.
        self.assertEqual(measure_resize_widths(lambda s: 0, PROFILE_CALIBRATED_S23_NORMAL), {})
        self.assertEqual(
            measure_resize_widths(lambda s: -len(s), PROFILE_CALIBRATED_S23_NORMAL), {})
        decreasing = iter([1000, 500, 400, 300, 200, 100, 50])
        self.assertEqual(
            measure_resize_widths(lambda s: next(decreasing), PROFILE_CALIBRATED_S23_NORMAL), {})
        # Non-decreasing (flat) measurements remain valid; only regressions invalidate.
        flat = measure_resize_widths(lambda s: 10, PROFILE_CALIBRATED_S23_NORMAL)
        self.assertEqual(flat, {d: 10 for d in (57, 60, 67, 72, 96, 115, 144)})

        legacy = measure_resize_widths(lambda s: len(s) * 10, PROFILE_LEGACY_54)
        self.assertEqual(legacy, compute_tier_reference_widths(lambda s: len(s) * 10))

    def test_profile_validation(self):
        from core.ruler_tiers import (
            PROFILE_LEGACY_54, ResizeStepSpec, RulerCalibrationProfile,
        )

        with self.assertRaises(ValueError):
            RulerCalibrationProfile("empty", ())
        with self.assertRaises(ValueError):
            RulerCalibrationProfile("bad", (ResizeStepSpec(1, 1, 0, 1, 1),))
        with self.assertRaises(ValueError):
            RulerCalibrationProfile("bad", (ResizeStepSpec(1, 1, 10, 1, 6),))
        with self.assertRaises(ValueError):
            RulerCalibrationProfile("bad", (ResizeStepSpec(1, 1, 10, 1, 1),
                                             ResizeStepSpec(1, 1, 9, 1, 1)))
        with self.assertRaises(ValueError):
            RulerCalibrationProfile("legacy-54", (ResizeStepSpec(1, 1, 10, 1, 1),))
        self.assertEqual(PROFILE_LEGACY_54.profile_id, "legacy-54")

    def test_horizontal_boundaries_exact_and_pm1(self):
        from core.ruler_tiers import PROFILE_CALIBRATED_S23_NORMAL, evaluate_dialogue_resize

        widths = self._widths()
        edges = [(570, 1), (571, 2), (600, 2), (601, 3), (670, 3), (671, 4),
                 (720, 4), (721, 5), (960, 5), (961, 6), (1150, 6), (1151, 7),
                 (1440, 7), (1441, None)]
        for px, expected in edges:
            with self.subTest(px=px):
                result = evaluate_dialogue_resize(px, 1, widths, PROFILE_CALIBRATED_S23_NORMAL)
                self.assertEqual(result.horiz_step, expected)
        # 145 digits x 3 lines stays out of range: no cap, no predicted step.
        result = evaluate_dialogue_resize(1450, 3, widths, PROFILE_CALIBRATED_S23_NORMAL)
        self.assertEqual(result.range_status, "out-of-range")
        self.assertIsNone(result.selected_step)
        self.assertIsNone(result.effective_limit_digits)
        self.assertIsNone(result.q)

    def test_vertical_boundaries_and_selected_step(self):
        from core.ruler_tiers import PROFILE_CALIBRATED_S23_NORMAL, evaluate_dialogue_resize

        widths = self._widths()
        for lines, expected_v in ((1, 1), (3, 1), (4, 3), (5, 5), (6, 7), (7, None)):
            with self.subTest(lines=lines):
                result = evaluate_dialogue_resize(100, lines, widths, PROFILE_CALIBRATED_S23_NORMAL)
                self.assertEqual(result.vert_step, expected_v)
        # Width step 1 + 5 lines -> selected is the 96x5 fitted row.
        result = evaluate_dialogue_resize(100, 5, widths, PROFILE_CALIBRATED_S23_NORMAL)
        self.assertEqual((result.horiz_step, result.vert_step, result.selected_step), (1, 5, 5))
        self.assertEqual((result.effective_limit_digits, result.effective_cap_w, result.q), (96, 960, 13))
        self.assertTrue(result.vertical_pressure)
        self.assertFalse(result.width_pressure)
        self.assertEqual(result.tier, 5)
        # 7 lines can never fit -> out-of-range even at minimal width.
        result = evaluate_dialogue_resize(10, 7, widths, PROFILE_CALIBRATED_S23_NORMAL)
        self.assertEqual(result.range_status, "out-of-range")
        self.assertIsNone(result.selected_step)

    def test_confidence_gates(self):
        from core.adv_commands import resolve_document_adv_state
        from core.ruler_tiers import PROFILE_CALIBRATED_S23_NORMAL, evaluate_dialogue_resize
        from core.story_ast import Record, StoryDocument

        widths = self._widths()
        # No ADV state at all still yields an estimate marked estimated.
        plain = evaluate_dialogue_resize(100, 2, widths, PROFILE_CALIBRATED_S23_NORMAL)
        self.assertEqual(plain.confidence, "estimated")
        self.assertEqual(plain.selected_step, 1)

        doc = StoryDocument([Record(cmd_id=6, cmd_name="print", args=["A", "hi"])])
        state = resolve_document_adv_state(doc)[0]
        assumed = evaluate_dialogue_resize(100, 2, widths, PROFILE_CALIBRATED_S23_NORMAL, state)
        self.assertEqual(assumed.confidence, "assumed")
        self.assertEqual(assumed.assumptions, ("Size ~23", "Window ~Normal"))
        self.assertEqual(assumed.selected_step, 1)

        doc2 = StoryDocument([
            Record(cmd_id=36, cmd_name="situation", args=["38"]),
            Record(cmd_id=6, cmd_name="print", args=["A", "hi"]),
        ])
        state2 = resolve_document_adv_state(doc2)[0]
        inherited = evaluate_dialogue_resize(100, 2, widths, PROFILE_CALIBRATED_S23_NORMAL, state2)
        self.assertEqual(inherited.confidence, "uncalibrated")
        self.assertIsNone(inherited.selected_step)
        self.assertIsNone(inherited.effective_limit_digits)
        self.assertTrue(any("38" in r for r in inherited.reasons))

        inline = evaluate_dialogue_resize(
            100, 2, widths, PROFILE_CALIBRATED_S23_NORMAL, state, inline_size=True)
        self.assertIsNone(inline.selected_step)
        self.assertIn("Inline size tag", inline.reasons)

    def test_unavailable_inputs_and_legacy_adapter(self):
        from core.ruler_tiers import (
            PROFILE_CALIBRATED_S23_NORMAL, PROFILE_LEGACY_54,
            compute_dialogue_tier, evaluate_dialogue_resize,
        )

        widths = self._widths()
        for bad_px, bad_lines, bad_widths in (
            (-1, 1, widths), ("x", 1, widths), (100, 0, widths),
            (100, 1, {}), (100, 1, {57: 570}),
        ):
            with self.subTest(px=bad_px, lines=bad_lines):
                result = evaluate_dialogue_resize(bad_px, bad_lines, bad_widths, PROFILE_CALIBRATED_S23_NORMAL)
                self.assertEqual(result.range_status, "unavailable")
                self.assertIsNone(result.selected_step)

        legacy_widths = {54: 540, 59: 590, 66: 660, 74: 740}
        got = evaluate_dialogue_resize(700, 4, legacy_widths, PROFILE_LEGACY_54)
        want = compute_dialogue_tier(700, 4, legacy_widths)
        self.assertEqual(got.range_status, "legacy")
        self.assertEqual(got.confidence, "legacy")
        self.assertEqual((got.tier, got.horiz_tier, got.vert_tier),
                         (want.tier, want.horiz_tier, want.vert_tier))
        self.assertEqual(got.effective_limit_digits, want.effective_limit_digits)

    def test_adv_inspector_describe_and_help_text(self):
        from core.adv_commands import TEXT_SIZE, resolve_document_adv_state
        from core.ruler_tiers import PROFILE_CALIBRATED_S23_NORMAL, evaluate_dialogue_resize
        from core.story_ast import Record, StoryDocument
        from ui.adv_inspector import describe_sources, ruler_help

        doc = StoryDocument([
            Record(cmd_id=36, cmd_name="situation", args=["38"]),
            Record(cmd_id=6, cmd_name="print", args=["A", "hi"]),
            Record(cmd_id=10, cmd_name="touch", args=[]),
            Record(cmd_id=6, cmd_name="print", args=["B", "yo"]),
        ])
        states = resolve_document_adv_state(doc)
        text = describe_sources(states[1], TEXT_SIZE)
        self.assertIn("36 TEXT_SIZE", text)
        self.assertIn("38", text)
        self.assertIn("projected boxes #1–#2", text)

        widths = self._widths()
        result = evaluate_dialogue_resize(100, 2, widths, PROFILE_CALIBRATED_S23_NORMAL, states[1])
        metrics = {
            "resize_result": result,
            "adv_state": states[1],
            "lines": [{"pixel_width": 100}],
            "line_count": 2,
        }
        help_text = ruler_help(metrics)
        self.assertIn("Normal reference", help_text)
        self.assertIn("57×3", help_text)
        self.assertIn("Size 38 · Inherited", help_text)
        self.assertIn("Visibility unknown", help_text)


if __name__ == "__main__":
    unittest.main()
