"""Native command fields for the clean story editor."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont, ttk

from core.adv_commands import CHANGE_WINDOW, TEXT_SIZE, WINDOW_VISIBLE, BoxAdvState
from ui.theme_utils import _wcag_muted_fg, best_contrast_fg
from ui.widgets import create_tooltip
from ui.pa01_layout import set_tooltip_text
from core.adv_commands import WINDOW_NAMES
from core.adv_edits import SIZES, SIZE_RANGE, LocalAdvTarget, effective_value
from pathlib import Path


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
    """One keyboard and pointer activation path. Inspection never acquires an edit lock."""

    def __init__(self, app):
        super().__init__(app.dual_target_frame, bd=0, highlightthickness=0)
        self.app = app
        self.state = None
        self.active = None
        self.pressed = None
        self.fields = {}
        self.info = ""
        self.bar = tk.Frame(self)
        self.bar.pack(fill="x")
        self.font = tkfont.nametofont("TkDefaultFont", root=self)
        self.menu_button = tk.Menubutton(self.bar, text="ADV locked ▾", takefocus=True,
                                         highlightthickness=2, relief="flat", padx=4, pady=1,
                                         font=self.font, cursor="hand2")
        menu = tk.Menu(self.menu_button, tearoff=False)
        self.menu_button.configure(menu=menu)
        self.menu = menu
        menu.configure(postcommand=self._build_menu)
        self.edit = ttk.Frame(self, style="Panel.TFrame")
        self.editing = None
        self.changed = set()
        self.confirmed = tk.BooleanVar(master=self)
        self.summary = ttk.Label(self.edit, justify="left", style="Panel.TLabel")
        self.summary.pack(fill="x")
        self.scopes = ttk.Frame(self.edit, style="Panel.TFrame")
        self.scope = tk.StringVar(master=self)
        self._scope_trace = self.scope.trace_add("write", self._scope_changed)
        self.local_radio, self.shared_radio = (
            ttk.Radiobutton(self.scopes, variable=self.scope, value=key, style="Panel.TRadiobutton")
            for key in ("local", "shared"))
        self.scope_reason = ttk.Label(self.scopes, justify="left", style="Panel.TLabel")
        self.scopes.columnconfigure(0, weight=1)
        self._align_id = None
        self._selection = tk.StringVar(master=self)
        self.picker = ttk.Combobox(self.edit, state="readonly", exportselection=False,
                                   textvariable=self._selection)
        self.picker.pack(fill="x")
        self._selection_trace = self._selection.trace_add("write", self._choose)
        forecast_row = ttk.Frame(self.edit)
        self.forecast = tk.Text(forecast_row, height=3, width=1, wrap="word", state="disabled",
                                font=self.font, takefocus=False)
        forecast_row.pack(fill="x")
        forecast_scroll = ttk.Scrollbar(forecast_row, command=self.forecast.yview)
        self.forecast.configure(yscrollcommand=forecast_scroll.set)
        forecast_scroll.pack(side="right", fill="y")
        self.forecast.pack( fill="x", expand=True)
        self.confirm = tk.Checkbutton(self.edit, variable=self.confirmed, justify="left",
                                      anchor="w", command=self._confirm)
        self.actions = ttk.Frame(self.edit)
        self.actions.pack(fill="x")
        self.apply_button = ttk.Button(self.actions, command=self._apply)
        self.cancel_button = ttk.Button(self.actions, text="Cancel", command=self._cancel)
        self.cancel_button.pack(side="right")
        self.apply_button.pack(side="right", padx=(0, 4))
        for widget in (self.picker, self.confirm, self.apply_button, self.cancel_button, self.forecast,
                       self.local_radio, self.shared_radio):
            widget.bind("<Escape>", self._cancel)
        self.picker.bind("<MouseWheel>", self._wheel)
        if self.tk.call("tk", "windowingsystem") == "x11":
            for button in ("<Button-4>", "<Button-5>"):
                self.picker.bind(button, lambda e: "break")
        for button in (self.apply_button, self.cancel_button, self.local_radio, self.shared_radio):
            button.bind("<Return>", lambda e, w=button: (w.invoke(), "break")[1])
        self.forecast.bind("<Tab>", lambda e: self._focus_next_action())
        self.bind("<Destroy>", self._on_destroy)
        for command, title in ((TEXT_SIZE, "Size"), (CHANGE_WINDOW, "Window")):
            field = tk.Label(self.bar, takefocus=True, highlightthickness=2, anchor="w",
                             font=self.font, cursor="hand2", padx=4, pady=1)
            self.fields[command] = field
            tip = create_tooltip(field, f"Double-click or press Enter/Space for {title} details")
            field.bind("<FocusIn>", tip.on_enter)
            field.bind("<FocusOut>", tip.on_leave)
            field.bind("<Button-1>", lambda e, c=command: self._focus(c))
            field.bind("<Double-Button-1>", lambda e, c=command: self._double(c))
            for key in ("<Return>", "<space>", "<KP_Enter>"):
                field.bind(key, lambda e, c=command: self.open(c))
            field.bind("<Escape>", self.close)

        self.menu_button.lift()
        self.menu_button.bind("<Return>", self._post_menu)
        self.menu_button.bind("<space>", self._post_menu)
        self.notice = tk.Label(self, font=self.font, anchor="w", padx=6, justify="left")
        create_tooltip(self.menu_button, "Size and Window actions, details and editing settings")
        self.details = tk.Frame(self)
        self.dismiss = tk.Button(self.details, text="Close", command=self.close, takefocus=True)
        self.dismiss.pack(side="right", padx=2, anchor="n")
        self.body = tk.Text(self.details, width=1, height=4, wrap="word", font=self.font,
                            bd=0, padx=3, pady=1, state="disabled", takefocus=True)
        scroll = ttk.Scrollbar(self.details, command=self.body.yview)
        scroll.pack(side="right", fill="y")
        self.body.configure(yscrollcommand=scroll.set)
        self.body.pack(fill="both", expand=True)
        self.body.bind("<Tab>", lambda e: self._traverse(True))
        self.body.bind("<Shift-Tab>", lambda e: self._traverse(False))
        for widget in (self.dismiss, self.body, self.menu_button):
            widget.bind("<Escape>", self.close)
        for widget in (self, self.bar, self.menu_button, self.notice, self.local_radio,
                       self.shared_radio, self.scope_reason, *self.fields.values()):
            widget.bind("<MouseWheel>", self._wheel)
        self.bind("<Configure>", self._layout)
        self._shape = None
        self._rendered = None

    def _post_menu(self, event):
        btn = self.menu_button
        self._build_menu()
        self.menu.tk_popup(btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height(), 0)
        return "break"

    def _traverse(self, forward):
        target = self.body.tk_focusNext() if forward else self.body.tk_focusPrev()
        if target:
            target.focus_set()
        return "break"

    def _layout(self, event=None):
        width = max(1, self.winfo_width())
        fields = list(self.fields.values())
        sizes = [self.font.measure(w.cget("text")) + 16 for w in fields]
        menu_width = self.menu_button.winfo_reqwidth()
        radios = (self.local_radio.winfo_reqwidth(), self.shared_radio.winfo_reqwidth())
        shape = (width, self.winfo_height(), *sizes, menu_width, *radios)
        if shape == self._shape:
            return
        self._shape = shape
        for widget in (self.notice, self.summary, self.confirm, self.scope_reason):
            widget.configure(wraplength=max(32, width - 28))
        stacked = sum(radios) + 12 > width
        self.local_radio.grid(row=0, column=0, sticky="w")
        self.shared_radio.grid(row=int(stacked), column=int(not stacked), sticky="w")
        if self._align_id is None and self.state is not None:
            self._align_id = self.after_idle(self._align_idle)
        for widget in (*fields, self.menu_button):
            widget.grid_forget()
        for col in range(3):
            self.bar.columnconfigure(col, weight=0)
        one_row = sum(sizes) + menu_width <= width
        separate_menu = max(sizes) + menu_width > width
        field_width = width if separate_menu else width - menu_width
        for i, field in enumerate(fields):
            field.configure(wraplength=max(32, field_width - 16))
            field.grid(row=0 if one_row else i, column=i if one_row else 0, sticky="ew")
        self.bar.columnconfigure(int(one_row), weight=1)
        self.menu_button.grid(row=2 if separate_menu else 0,
                              column=0 if separate_menu else (2 if one_row else 1), sticky="e")

    def _align_idle(self):
        self._align_id = None
        self._align()

    def _cancel_align(self):
        if self._align_id is not None:
            self.after_cancel(self._align_id)
            self._align_id = None

    def _on_destroy(self, event):
        if event.widget is self:
            self._cancel_align()
            for variable, trace in ((self._selection, self._selection_trace), (self.scope, self._scope_trace)):
                try:
                    variable.trace_remove("write", trace)
                except tk.TclError:
                    pass
            self._invalidate()

    def _align(self):
        dual = getattr(self.app, "_dual_view_controller", None)
        if dual is not None:
            dual._sync_source_ruler_alignment()

    def hide(self):
        self._cancel_align()
        self.cancel_edit()
        if self.state is not None:
            self.state = self.active = self.pressed = None
            self.info = ""
            self._rendered = None
            self.body.configure(state="normal")
            self.body.delete("1.0", "end")
            self.body.configure(state="disabled")
            self.details.pack_forget()
            self.pack_forget()
            for field in self.fields.values():
                field._tooltip.on_leave()
            self._align()

    def _field_value(self, command):
        value = self.state.field(command)
        if command in self.effective_changed or any(
                s.get(command) and s.get(command).source_uid in self.changed for s in self.state.segments):
            return value.replace(" · ", "* · ", 1) + (" · Unsaved" if " · " in value else "* · Unsaved")
        return value

    def refresh(self, state: BoxAdvState, help_text: str, inline_size: bool):
        if state is not self.state:
            self.cancel_edit()
            self.active = self.pressed = None
            self.details.pack_forget()
        self.state = state
        self.info = help_text
        theme = self.app.theme
        bg = theme["bg_panel"]
        fg = best_contrast_fg(bg)
        muted = _wcag_muted_fg("#687587" if self.app._is_light_theme() else "#adb7c6", bg, fg)
        for widget in (self, self.bar, self.details):
            widget.configure(bg=bg)
        unlocked = vars(self.app).get("adv_command_editing") is True
        status = "Unlocked" if unlocked else "Locked"
        saved = vars(self.app).get("_adv_saved_sources", {})
        path = getattr(self.app, "current_file_path", None)
        key = str(Path(path).resolve()) if path else None
        self.originals = dict(saved.get(key, ()))
        self.effective_changed = set()
        self.comparable = set()
        rows = vars(self.app).get("_adv_saved_effective", {}).get(key, ())
        matches = [row for row in rows if state.segments and row[0] == state.segments[0].uid]
        if len(matches) == 1:
            for command, prior in zip((TEXT_SIZE, CHANGE_WINDOW), matches[0][1:]):
                current = effective_value(state, command)
                if current is not None and prior is not None:
                    self.comparable.add(command)
                    if current != prior:
                        self.effective_changed.add(command)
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
        if self.editing and (not unlocked or self._context() != self.edit_context):
            self.cancel_edit()
        self.confirm.configure(bg=bg, fg=fg, selectcolor=bg)
        self.forecast.configure(bg=theme["bg_editor"], fg=theme["fg_text"])
        for command, field in self.fields.items():
            value = self._field_value(command)
            name = "Size" if command == TEXT_SIZE else "Window"
            color = muted if value.startswith("Default") else theme["fg_text"]
            if value in ("Unknown", "Mixed", "Invalid"):
                color = theme["accent_yellow"]
            if value.endswith(" · Unsaved"):
                color = theme["accent_yellow"]
            action = "Edit if eligible, otherwise view details" if unlocked else "View details"
            set_tooltip_text(field, f"{name} · {status} · Double-click or Enter/Space · {action}")
            if command == TEXT_SIZE and vars(self.app).get("btn_size"):
                set_tooltip_text(self.app.btn_size, f"Native Size · {status} · {action} · Inline size (Legacy)")
            field.configure(text=f"{name} {value}", bg=bg, fg=_wcag_muted_fg(color, bg, fg),
                            highlightbackground=bg, highlightcolor=fg)
        self.menu_button.configure(text=f"ADV {status.lower()} ▾", bg="#1756a0" if unlocked else "#475569",
                                   fg="white", highlightbackground=bg, highlightcolor=fg,
                                   activebackground=bg, activeforeground=fg)
        self.body.configure(bg=theme["bg_editor"], fg=theme["fg_text"])
        if inline_size:
            self.notice.configure(text="Inline size · Normal reference only", bg=bg, fg=muted)
            if not self.notice.winfo_manager():
                self.notice.pack(fill="x", after=self.bar)
        else:
            self.notice.pack_forget()
        self.dismiss.configure(bg=bg, fg=fg)
        if not self.winfo_manager():
            anchor = next((w for w in self.master.pack_slaves()
                           if w is not self.app.lbl_dual_target), None)
            self.pack(fill="x", before=anchor)
            self._align()
        self._layout()
        if self.active:
            self._render()

    def _focus(self, command):
        self.pressed = (command, self.state)
        self.fields[command].focus_set()
        return "break"

    def _double(self, command):
        if self.pressed and self.pressed[0] == command and self.pressed[1] is self.state:
            return self.open(command)
        return "break"

    def _focus_next_action(self):
        self.forecast.tk_focusNext().focus_set()
        return "break"

    def _build_menu(self):
        self.menu.delete(0, "end")
        self.populate_menu(self.menu)

    def populate_menu(self, menu, size_only=False):
        state = self.state
        if state is None:
            return
        epoch = vars(self.app).get("_adv_epoch", 0)
        for c, title in ((TEXT_SIZE, "Size"), (CHANGE_WINDOW, "Window")):
            if size_only and c != TEXT_SIZE:
                continue
            info = self.app._adv_availability(c)
            status = "Locked" if info.code == "locked" else "View only" if info.reason else "Unlocked"
            def dispatch(command=c, details=False):
                if self.state is not state or epoch != vars(self.app).get("_adv_epoch", 0):
                    return
                if details:
                    self._details(command)
                else:
                    self.open(command, self.app.btn_size if size_only else self.menu_button)

            if info.choices:
                menu.add_command(label=f"Edit {title}…", command=dispatch)
            menu.add_command(label=f"{title} details…", accelerator=f"{state.field(c)} · {status}",
                             command=lambda fn=dispatch: fn(details=True))
        menu.add_command(label="ADV editing settings…", command=self.app._adv_settings)

    def _wheel(self, event):
        self.app._on_gd_mousewheel(event)
        return "break"

    def _invalidate(self):
        self.app._adv_epoch = vars(self.app).get("_adv_epoch", 0) + 1
        self.app._adv_pending = self.app._adv_consent = None

    def cancel_edit(self):
        self._invalidate()
        if self.editing is not None:
            self.editing = None
            self.edit.pack_forget()
            self.confirmed.set(False)
            self._align()

    def _cancel(self, event=None):
        field = self.editing
        self.cancel_edit()
        if field:
            self.invoker.focus_set()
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
        self.invoker = invoker or self.fields[command]
        info = self.app._adv_availability(command)
        if not info.choices:
            return self._details(command)
        if not self.app._adv_flush():
            return self._details(command, "Finish the pending text or speaker edit first")
        info = self.app._adv_availability(command)
        if not info.choices:
            return self._details(command)
        self.active = None
        self.details.pack_forget()
        self.availability = info
        self.edit_context = self._context()
        t = info.target
        self._selection.set(str(t.value) if command == TEXT_SIZE else WINDOW_NAMES[t.value])
        self.scopes.pack_forget()
        if info.reach:
            first, last = info.reach
            reasons = []
            for button, label, option in (
                    (self.local_radio, f"This box only (#{t.active+1})", info.local),
                    (self.shared_radio, f"Shared (#{first+1}–#{last+1})", info.shared)):
                button.configure(text=label, state="normal" if option.choices else "disabled")
                if not option.choices:
                    reasons.append(f"{label} · {option.reason}")
            self.scope_reason.grid_remove()
            if reasons:
                self.scope_reason.configure(text="\n".join(reasons))
                self.scope_reason.grid(row=2, column=0, columnspan=2, sticky="ew")
            self.scopes.pack(fill="x", before=self.picker)
            self.scope.set("local" if info.local.choices else "")
        else:
            self.scope.set("local" if isinstance(t, LocalAdvTarget) else "replace")
        self.editing = command
        self.edit.pack(fill="x")
        self._scope_changed()
        (self.picker if self.review else self.shared_radio).focus_set()
        if command == TEXT_SIZE:
            self.picker.selection_range(0, "end")
        return "break"

    def _scope_changed(self, *_):
        if self.editing is None:
            return
        option = self.availability
        if option.reach:
            option = {"local": option.local, "shared": option.shared}.get(self.scope.get())
        self.review = t = option.target if option and option.choices else None
        self.confirm.pack_forget()
        size = self.editing == TEXT_SIZE
        if t is None:
            self.summary.configure(text="Choose an available scope to edit.")
            self.picker.configure(state="disabled")
            self.apply_button.configure(text="Apply")
        else:
            choices = (tuple(str(v) for v in SIZES if v in option.choices) if size else
                       tuple(WINDOW_NAMES[v] for v in option.choices))
            self.picker.configure(state="normal" if size else "readonly", values=choices)
            current = str(t.value) if size else WINDOW_NAMES[t.value]
            name = "Size" if size else "Window"
            reach = f"#{t.active+1}"
            if isinstance(t, LocalAdvTarget):
                if t.omission == "eof":
                    effect = "last box — no restore needed"
                elif t.omission == "reset":
                    effect = "next box has its own setter"
                else:
                    prior = f"default {current}" if t.source_uid is None else current
                    effect = f"restore {prior} before #{t.active+2}"
                summary = f"This box only · Insert {name} before {reach} · {effect}"
            else:
                summary = f"{name} [{t.row:03d}] · {current}"
                if t.shared:
                    reach = f"#{t.first+1}–#{t.last+1}"
                    summary += f" · {reach} ({t.count} boxes, {t.active-t.first} earlier)"
                    self.confirm.configure(text=f"I confirm this change for all boxes {reach}")
                    self.confirm.pack(fill="x", before=self.actions)
            self.summary.configure(text=summary)
            self.apply_button.configure(text=f"Apply to {'boxes' if t.shared else 'box'} {reach}")
        self._choose()
        self._shape = None
        self._layout()

    def _message(self, text):
        self.forecast.configure(state="normal")
        self.forecast.delete("1.0", "end")
        self.forecast.insert("1.0", text)
        self.forecast.configure(state="disabled")
        self.forecast.yview_moveto(0)
        self._align()

    def _picked_value(self):
        raw = self._selection.get()
        if self.editing == TEXT_SIZE:
            if not (1 <= len(raw) <= 3 and raw.isascii() and raw.isdecimal()):
                return None
            value = int(raw)
            return value if value in SIZE_RANGE and str(value) == raw else None
        if self.editing == CHANGE_WINDOW:
            return next((v for v, name in WINDOW_NAMES.items() if name == raw), None)
        return None

    def _choose(self, *_):
        if self.editing is None:
            return
        self._invalidate()
        self.confirmed.set(False)
        self.confirm.configure(state="disabled")
        self.apply_button.configure(state="disabled")
        if self.review is None:
            return self._message("Select Shared to review the affected boxes.")
        value = self._picked_value()
        if value is None and self.editing == TEXT_SIZE:
            return self._message("Enter a whole number from 4 to 100 without spaces or leading zeros.")
        if value is None or value == self.review.value:
            return self._message("Choose a different value to preview this box.")
        proposal = self.app._adv_propose(self.editing, value, self.scope.get())
        if (getattr(proposal, "argument", None) is None or proposal.target != self.review
                or self._context() != self.edit_context):
            return self._message("Source or eligibility changed. Reopen to review.")
        self.app._adv_pending = proposal
        t = proposal.target
        prefix = "This box only"
        if t.shared:
            self.confirm.configure(state="normal")
            prefix = f"Shared #{t.first+1}–#{t.last+1} · Preview #{t.active+1}"
        self._message(prefix + " · " + self.app._adv_forecast(proposal))
        self._confirm()

    def _confirm(self):
        proposal = self.app._adv_pending
        self.app._adv_consent = proposal if proposal and proposal.target.shared and self.confirmed.get() else None
        ready = proposal and (not proposal.target.shared or self.confirmed.get())
        self.apply_button.configure(state="normal" if ready else "disabled")

    def _apply(self):
        proposal = self.app._adv_pending
        if (proposal and proposal.target == self.review and self._picked_value() == proposal.value
                and self._context() == self.edit_context and self.app._apply_native_adv(proposal)):
            self.fields[proposal.target.command].focus_set()
        else:
            self._invalidate()
            self.confirmed.set(False)
            self._confirm()
            self._message("Could not apply. Check pending edits, locks and source, then reopen.")

    def _details(self, command, message=""):
        self.cancel_edit()
        self.detail_message = message
        if self.state is None or self.app._current_adv_state() is not self.state:
            return "break"
        self.active = command
        self.fields[command]._tooltip.on_leave()
        self._render()
        self.details.pack(fill="x", pady=(0, 2))
        self.body.focus_set()
        self._align()
        return "break"

    def _render(self):
        command = self.active
        title = "Size" if command == TEXT_SIZE else "Window"
        value = self._field_value(command)
        info = self.app._adv_availability(command)
        status = self.detail_message or info.reason or "Unlocked"
        if info.reason and info.code != "locked":
            status = "View only · " + status
        text = f"{title} {value} · {status}\n" + describe_sources(self.state, command, self.changed)
        if command not in self.comparable and any(
                s.get(command) and s.get(command).source_uid in self.unknown for s in self.state.segments):
            text += "\nSaved comparison unavailable."
        for uid in sorted(self.changed):
            row, cmd, args = self.originals[uid]
            if cmd == command:
                text += f"\nSaved [{row:03d}] UID {uid} · args {args!r}"
        if value.startswith("Default"):
            text += "\nAssumed starting value. No command is stored for this default."
        text += "\nScript order only. Actual reach may differ.\n" + self.info
        if info.target and command == TEXT_SIZE and info.target.value not in SIZE_RANGE:
            text += f"\n{info.target.value} (current only)"
        if self._rendered == text:
            return
        self._rendered = text
        self.body.configure(state="normal")
        self.body.delete("1.0", "end")
        self.body.insert("1.0", text)
        self.body.configure(state="disabled")
        self.body.yview_moveto(0)

    def close(self, event=None):
        if self.active:
            field = self.fields[self.active]
            self.active = None
            self.details.pack_forget()
            field.focus_set()
            self._align()
        return "break"
