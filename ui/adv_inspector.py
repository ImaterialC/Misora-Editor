"""Native command fields for the clean story editor."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from core.adv_commands import CHANGE_WINDOW, TEXT_SIZE, WINDOW_NAMES, WINDOW_VISIBLE, BoxAdvState
from core.adv_edits import SIZES, SIZE_RANGE, LocalAdvTarget, effective_value
from ui.widgets import create_tooltip


def describe_sources(state: BoxAdvState, command: int, changed=()) -> str:
    lines = []
    for i, segment in enumerate(state.segments, 1):
        setting = segment.get(command)
        prefix = f"Segment {i} · UID {segment.uid}"
        if segment.unresolved:
            prefix += " · unresolved"
        if segment.branch:
            prefix += " · branch uncertain"
        if setting is None:
            lines.append(f"{prefix} · no preceding setter")
            continue
        reach = f"#{setting.first_box + 1}"
        if setting.first_box != setting.last_box:
            reach += f"–#{setting.last_box + 1}"
        lines.append(f"{prefix} · {setting.label} · {setting.display}\n"
                     f"  [{setting.row:03d}] UID {setting.source_uid} · args {setting.args!r}"
                     f" · projected boxes {reach}" + (" · * Unsaved" if setting.source_uid in changed else ""))
    return "\n".join(lines)


def ruler_help(metrics: dict) -> str:
    fit = metrics["resize_result"]
    state = metrics["adv_state"]
    maximum = max(line["pixel_width"] for line in metrics["lines"])
    rows = [
        f"Normal reference · {maximum}px · {metrics['line_count']} lines · {fit.range_status}",
        f"Width step {fit.horiz_step or '?'} · height step {fit.vert_step or '?'}",
    ]
    if fit.selected_step:
        rows.append(f"Estimated step {fit.selected_step} · q{fit.q} · "
                    f"{fit.effective_limit_digits}d ({fit.effective_cap_w}px)")
    else:
        rows.append("Normal reference only · no capacity prediction")
    if fit.assumptions:
        rows.append("Assumed defaults · " + ", ".join(fit.assumptions))
    if fit.range_status == "out-of-range":
        rows.append("Outside model · no fit inferred beyond 144d or six lines")
    rows.extend(fit.reasons)
    rows.extend([
        "57×3 · 60×3 · 67×4 · 72×4 · 96×5 · 115×5 · 144×6 (digits × lines)",
        "Estimates interpolate 73–94, 97–113 and 116–139d. Game fit may vary.",
        "Amber past 57d · red past 60d · underline from line 4",
        "Wrap stays at 54d with optional 59d tolerance up to 3 lines.",
    ])
    if state:
        rows.append(f"Size {state.field(TEXT_SIZE)} · Window {state.field(CHANGE_WINDOW)}")
        seen = set()
        for segment in state.segments:
            for item in segment.settings:
                if item.row not in seen:
                    seen.add(item.row)
                    suffix = "" if item.cmd_id in (TEXT_SIZE, CHANGE_WINDOW, WINDOW_VISIBLE) else " · unmodelled"
                    rows.append(f"[{item.row:03d}] UID {item.source_uid} · {item.label} {item.args!r}{suffix}")
        vis_settings = [s.get(WINDOW_VISIBLE) for s in state.segments]
        if any(v is not None and v.value is False for v in vis_settings):
            rows.append("Window hidden")
        elif not any(v is not None and v.value is True for v in vis_settings):
            rows.append("Visibility unknown")
    return "\n".join(rows)


class AdvInspector(tk.Frame):
    """Inline projections. Only deliberate activation opens an editable control."""

    def __init__(self, app):
        super().__init__(getattr(app, "speaker_view_row", None) or app.dual_target_frame)
        self.app = app
        from ui.pa01_layout import arrange_inline_fields
        self.master.bind("<Configure>", lambda event: arrange_inline_fields(app), add="+")
        self.bind("<Configure>", lambda event: arrange_inline_fields(app), add="+")
        self.bind("<Map>", lambda event: arrange_inline_fields(app), add="+")
        self.state = self.editing = self.picker = None
        self.fields = {}
        self.captions = {}
        for column, (command, label, width) in enumerate(((TEXT_SIZE, "Size:", 5),
                                                         (CHANGE_WINDOW, "Type:", 11))):
            caption = self.captions[command] = tk.Label(self, text=label)
            caption.grid(row=0, column=column * 2, padx=(6, 2))
            field = self.fields[command] = tk.Label(
                self, width=width, anchor="center", takefocus=True, highlightthickness=1)
            field.grid(row=0, column=column * 2 + 1, sticky="nsew")
            create_tooltip(field, "", 350)
            for sequence in ("<Double-Button-1>", "<Return>", "<space>"):
                field.bind(sequence, lambda e, c=command: self.open(c))

    def hide(self):
        if self.state is not None:
            self.cancel_edit()
            self.state = None
            self.pack_forget()

    @staticmethod
    def _display(command, value):
        return str(value) if command == TEXT_SIZE else WINDOW_NAMES.get(value, "?")

    def refresh(self, state: BoxAdvState, help_text: str, inline_size: bool):
        if state is not self.state or (self.editing and self._context() != self.edit_context):
            self.cancel_edit()
        self.state = state
        if not self.winfo_manager():
            voice = getattr(self.app, "lbl_voice_cue", None)
            if voice and voice.winfo_manager() == "pack":
                self.pack(side="left", before=voice, padx=(2, 6))
            else:
                self.pack(side="left", padx=4)
        theme = self.app.theme
        self.configure(bg=theme["bg_panel"])
        unlocked = vars(self.app).get("adv_command_editing") is True
        saved = vars(self.app).get("_adv_saved_sources", {})
        path = getattr(self.app, "current_file_path", None)
        key = str(Path(path).resolve()) if path else None
        self.originals = dict(saved.get(key, ()))
        rows = vars(self.app).get("_adv_saved_effective", {}).get(key, ())
        matches = [row for row in rows if state.segments and row[0] == state.segments[0].uid]
        prior = dict(zip((TEXT_SIZE, CHANGE_WINDOW), matches[0][1:])) if len(matches) == 1 else {}
        self.changed = set()
        self.unknown = set()
        for segment in state.segments:
            for item in segment.settings:
                original = self.originals.get(item.source_uid)
                if not original or original[1] != item.cmd_id or segment.unresolved:
                    self.unknown.add(item.source_uid)
                elif original[2] != item.args:
                    self.changed.add(item.source_uid)
        self.changed.difference_update(self.unknown)
        for command, field in self.fields.items():
            value = effective_value(state, command)
            display = self._display(command, value) if value is not None else state.field(command).split(" · ")[0]
            old = prior.get(command)
            dirty = ((old is not None and value is not None and old != value)
                     or any(s.get(command) and s.get(command).source_uid in self.changed for s in state.segments))
            saved_label = self._display(command, old) if old is not None else "unknown"
            explanation = ("Dialogue text size · presets or integer 4–100"
                           if command == TEXT_SIZE else
                           "Dialogue message-box frame type\nNormal · rounded   Feeling · cloud   Emphasis · burst")
            if command == TEXT_SIZE and inline_size:
                explanation += "\nInline size tags can change individual runs."
            hint = ("Double-click or press Enter to change." if unlocked
                    else "Enable native ADV editing in Options → Appearance.")
            field._tooltip.set_text(
                f"{explanation}\nEffective {display} · Saved {saved_label}"
                + (" · * Unsaved" if dirty else "") + f"\n{hint}\n\n"
                + describe_sources(state, command, self.changed))
            self.captions[command].configure(bg=theme["bg_panel"], fg=theme["fg_muted"])
            field.configure(text=f"{display}{'*' if dirty else ''} ▾", bg=theme["bg_editor"],
                            fg=theme["fg_text"], highlightbackground=theme["border"],
                            highlightcolor=theme["misora_pink"], cursor="hand2" if unlocked else "arrow")

    def populate_menu(self, menu, size_only=False):
        for command, name in ((TEXT_SIZE, "Size"), (CHANGE_WINDOW, "Type")):
            if size_only and command != TEXT_SIZE:
                continue
            menu.add_command(label=f"Dialogue {name}…", command=lambda c=command: self.open(c),
                             state="normal" if self.app._adv_availability(command).choices else "disabled")

    def _invalidate(self):
        self.app._adv_epoch = vars(self.app).get("_adv_epoch", 0) + 1
        self.app._adv_pending = self.app._adv_consent = None

    @staticmethod
    def _dispose_picker(picker):
        try:
            if not picker.winfo_exists():
                return
            try:
                picker.tk.call("ttk::combobox::Unpost", str(picker))
            except tk.TclError:
                pass
            for target in (str(picker), f"{picker}.popdown"):
                try:
                    if str(picker.tk.call("grab", "current", target)) == target:
                        picker.tk.call("grab", "release", target)
                except tk.TclError:
                    pass
            try:
                picker.grab_release()
            except tk.TclError:
                pass
            picker.destroy()
        except tk.TclError:
            pass

    def cancel_edit(self):
        self._invalidate()
        self.editing = None
        if self.picker is not None:
            picker, self.picker = self.picker, None
            self._dispose_picker(picker)

    def _cancel(self, event=None):
        command = self.editing
        self.cancel_edit()
        if command:
            self.fields[command].focus_set()
        return "break"

    def _message(self, text):
        self.app.show_toast(text)
        return "break"

    def _context(self):
        doc = self.app.current_doc
        raw_path = getattr(self.app, "current_file_path", None)
        path = Path(raw_path).resolve() if raw_path else None
        return (id(doc), id(getattr(doc, "boxes", None)), path, self.app.current_box_idx,
                id(self.app.open_documents.get(path)), id(getattr(doc, "_adv_lifetime", None)),
                self.app._adv_facts() if path else None)

    def open(self, command, invoker=None):
        if self.state is None or self.app._current_adv_state() is not self.state:
            return "break"
        self.cancel_edit()
        info = self.app._adv_availability(command)
        if not info.choices:
            return self._message(info.reason)
        if not self.app._adv_flush():
            return self._message("Finish the pending text or speaker edit first.")
        info = self.app._adv_availability(command)
        if not info.choices:
            return self._message(info.reason)
        self.availability = info
        self.edit_context = self._context()
        self.editing = command
        field = self.fields[command]
        field._tooltip.on_leave()
        size = command == TEXT_SIZE
        picker = self.picker = ttk.Combobox(
            self, width=4 if size else 10, state="normal" if size else "readonly",
            values=SIZES if size else tuple(WINDOW_NAMES.values()))
        picker.set(self._display(command, info.target.value))
        picker.grid(row=0, column=field.grid_info()["column"], sticky="nsew")
        picker.lift()
        picker.focus_set()
        picker.selection_range(0, "end")
        picker.bind("<Escape>", self._cancel)
        picker.bind("<Return>", self._choose)
        picker.bind("<<ComboboxSelected>>", self._choose)
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            picker.bind(sequence, lambda e: "break")

        def post():
            if (
                self.picker is not picker
                or self.state is None
                or self.app._current_adv_state() is not self.state
            ):
                return
            try:
                if not picker.winfo_exists():
                    return
                picker.tk.call("ttk::combobox::Post", str(picker))
                if size:
                    # Let the first typed digit replace the preset even while
                    # the popup list owns keyboard focus.
                    listing = f"{picker}.popdown.f.l"
                    if picker.tk.call("winfo", "exists", listing):
                        first_digit = picker.register(start_typing)
                        for digit in "0123456789":
                            picker.tk.call("bind", listing, f"<KeyPress-{digit}>",
                                           f"{first_digit} {digit}; break")
            except tk.TclError:
                self.cancel_edit()

        def start_typing(digit):
            if self.picker is not picker:
                return
            try:
                if not picker.winfo_exists():
                    return
                picker.tk.call("ttk::combobox::Unpost", str(picker))
                picker.focus_set()
                picker.set(digit)
                picker.icursor("end")
            except tk.TclError:
                self.cancel_edit()

        def leave():
            if self.picker is not picker:
                return
            try:
                if not picker.winfo_exists():
                    self.cancel_edit()
                    return
                focus = str(self.tk.call("focus"))
                if not focus.startswith(str(picker)):
                    self.cancel_edit()
            except tk.TclError:
                self.cancel_edit()

        picker.bind("<FocusOut>", lambda e: self.after_idle(leave))
        self.after_idle(post)
        return "break"

    def _ask_scope(self, info, value):
        first, last = info.reach
        dialog = tk.Toplevel(self.app)
        dialog.withdraw()
        dialog.title("Shared ADV command")
        dialog.transient(self.app)
        dialog.resizable(False, False)
        body = ttk.Frame(dialog, padding=14, style="Panel.TFrame")
        body.pack(fill="both", expand=True)
        label = self._display(self.editing, value)
        message = f"Boxes #{first + 1}–#{last + 1} share this command.\nWhere should {label} apply?"
        for option, name in ((info.local, "This box only"), (info.shared, "Shared")):
            if value not in option.choices:
                message += f"\n{name} unavailable · {option.reason}"
        ttk.Label(body, text=message, style="Panel.TLabel", wraplength=450).pack(anchor="w", pady=(0, 12))
        result = None

        def finish(scope):
            nonlocal result
            result = scope
            dialog.destroy()

        default = getattr(self.app, "adv_default_edit_scope", "local")
        buttons = {}
        for key, name, enabled in (("shared", "Apply to All", value in info.shared.choices),
                                   ("local", "This Box Only", value in info.local.choices),
                                   (None, "Cancel", True)):
            button = ttk.Button(body, text=name, command=lambda k=key: finish(k),
                                state="normal" if enabled else "disabled")
            button.pack(side="left", padx=3)
            if enabled:
                buttons[key] = button
        dialog.bind("<Escape>", lambda e: finish(None))
        dialog.bind("<Return>", lambda e: e.widget.invoke() if e.widget in buttons.values() else None)
        dialog.update_idletasks()
        x = self.app.winfo_rootx() + (self.app.winfo_width() - dialog.winfo_reqwidth()) // 2
        y = self.app.winfo_rooty() + (self.app.winfo_height() - dialog.winfo_reqheight()) // 2
        dialog.geometry(f"+{max(0, x)}+{max(0, y)}")
        previous = self.grab_current()
        dialog.deiconify()
        dialog.grab_set()
        buttons.get(default, buttons[None]).focus_set()
        self.wait_window(dialog)
        if previous and previous.winfo_exists():
            previous.grab_set()
        return result

    def _choose(self, event):
        if event.widget is not self.picker:
            return "break"
        command, info, context = self.editing, self.availability, self.edit_context
        raw = self.picker.get()
        if command == TEXT_SIZE:
            if raw not in {str(i) for i in SIZE_RANGE}:
                return self._message("Enter a whole number from 4 to 100.")
            value = int(raw)
        else:
            value = next((i for i, name in WINDOW_NAMES.items() if name == raw), None)
        if value is None or value == info.target.value:
            return self._cancel()
        picker, self.picker = self.picker, None
        self._dispose_picker(picker)
        if info.reach:
            scope = self._ask_scope(info, value)
            if scope is None:
                return self._cancel()
            option = info.shared if scope == "shared" else info.local
        else:
            option = info
            scope = "local" if isinstance(info.target, LocalAdvTarget) else "replace"
        if (command != self.editing or self._context() != context
                or self.app._current_adv_state() is not self.state):
            self.cancel_edit()
            return self._message("Box or source changed. Reopen the field.")
        proposal = self.app._adv_propose(command, value, scope)
        if getattr(proposal, "argument", None) is None or proposal.target != option.target:
            self.cancel_edit()
            return self._message("Source or eligibility changed. Reopen the field.")
        self.app._adv_pending = proposal
        self.app._adv_consent = proposal if scope == "shared" else None
        if not self.app._apply_native_adv(proposal):
            self.cancel_edit()
            return self._message("Could not apply. Check pending edits, locks and source.")
        self.fields[command].focus_set()
        return "break"
