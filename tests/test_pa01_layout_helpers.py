"""Pure-Python/headless tests for PA-01 adaptive presentation helpers."""
from __future__ import annotations

import unittest
from types import SimpleNamespace

from ui.pa01_layout import (
    PA01_NARROW_WIDTH,
    apply_pa01_adaptive_controls,
    apply_pa01_responsive_panels,
    select_active_editor_text,
    sync_select_box_placement,
    update_voice_cue_badge,
    sync_pa01_view_segments,
)


class FakeWidget:
    def __init__(self, *, manager: str = "", text: str = "", image: str = "", klass: str = "Button"):
        self.manager = manager
        self.options = {"text": text, "image": image}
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


class TestPA01LayoutHelpers(unittest.TestCase):
    def test_select_box_gutter_and_fallback_placements_are_deterministic(self):
        canvas = FakeCanvas()
        fallback = FakeWidget()
        clean_editor = FakeWidget()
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
        self.assertTrue(apply_pa01_adaptive_controls(app, 800))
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
        dialogue = FakeWidget(text="Dialogue")
        all_script = FakeWidget(text="All Script")
        app = SimpleNamespace(
            theme={"bg_editor": "#f4f4f4", "fg_text": "#202020"},
            var_continuous_view=SimpleNamespace(get=lambda: False),
            cb_dialogue_mode=dialogue,
            cb_cont=all_script,
        )
        sync_pa01_view_segments(app)
        self.assertEqual(dialogue.options["bg"], "#4b2e68")
        self.assertEqual(dialogue.options["fg"], "#ffffff")
        self.assertEqual(dialogue.options["relief"], "sunken")
        self.assertEqual(all_script.options["bg"], "#f4f4f4")
        self.assertEqual(all_script.options["fg"], "#202020")
        self.assertEqual(all_script.options["relief"], "flat")

        app.var_continuous_view = SimpleNamespace(get=lambda: True)
        sync_pa01_view_segments(app)
        self.assertEqual(dialogue.options["bg"], "#f4f4f4")
        self.assertEqual(all_script.options["bg"], "#4b2e68")
        self.assertEqual(all_script.options["fg"], "#ffffff")
        self.assertEqual(all_script.options["relief"], "sunken")


if __name__ == "__main__":
    unittest.main()
