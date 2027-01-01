"""Game dialogue ruby. Parse without Tk and draw only explicit lines on the frame."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Sequence

from core.ngui_tags import NGUI_TOKEN_RE

if TYPE_CHECKING:
    from core.mecab.config import MecabToken


@dataclass(frozen=True)
class Style:
    bold: bool = False
    italic: bool = False
    underline: bool = False
    strike: bool = False
    script: int = 0
    color: str | None = None
    scale: float = 1.0


@dataclass(frozen=True)
class Run:
    text: str
    style: Style
    player: bool = False


@dataclass(frozen=True)
class _GradientRun(Run):
    """Intermediate run. Resolve colors after all styled cells in the span are known."""

    span: int = 0


@dataclass(frozen=True)
class Cell:
    """Runs positioned together under one reading, even across inner style tags."""

    runs: tuple[Run, ...]
    reading: str = ""


_FLAGS = {"b": "bold", "i": "italic", "u": "underline", "s": "strike"}


def _gradient(first: str, last: str, length: int):
    start, end = bytes.fromhex(first), bytes.fromhex(last)
    for i in range(length):
        ratio = i / max(1, length - 1)
        yield "#" + bytes(round(a + (b - a) * ratio) for a, b in zip(start, end)).hex()


def _segments(text: str, tokens: Sequence[MecabToken]):
    """Interleave untouched markup and MeCab cells without synthesizing NGUI tags."""
    start = offset = 0
    for token in tokens:
        end = offset + len(token.surface)
        if token.has_ruby and token.reading:
            if start < offset:
                yield text[start:offset], ""
            yield token.surface, token.reading
            start = end
        if token.word_break_after:
            if start < end:
                yield text[start:end], ""
            yield " ", ""
            start = end
        offset = end
    if start < len(text):
        yield text[start:], ""


def parse_preview_ruby(text: str, tokens: Sequence[MecabToken] = (), *, base_size: int = 23) -> tuple[tuple[Cell, ...], ...]:
    """Parse source-aligned annotations and NGUI into lines of styled cells."""
    lines: list[list[Cell]] = [[]]
    style = Style()
    colors: list[tuple[str, int | None]] = []
    gradients: list[tuple[str, str]] = []
    lengths: list[int] = []

    def emit(chunk: str, reading: str = "", *, player: bool = False) -> None:
        chunk = chunk.replace("\\n", "\n").replace("\r\n", "\n").replace("\r", "\n")
        face = replace(style, bold=True) if player else style
        for i, part in enumerate(chunk.split("\n")):
            if i:
                lines.append([])
            if not part:
                continue
            if colors and colors[-1][0]:
                first, span = colors[-1]
                if span is not None:
                    lengths[span] += len(part)
                    run = _GradientRun(part, face, player, span)
                else:
                    run = Run(part, replace(face, color="#" + first), player)
            else:
                run = Run(part, face, player)
            lines[-1].append(Cell((run,), reading))
            reading = ""

    def parse_markup(source: str) -> None:
        nonlocal style
        pos = 0
        for match in NGUI_TOKEN_RE.finditer(source):
            if pos < match.start():
                emit(source[pos:match.start()])
            pos = match.end()
            raw = match[0]
            tag = raw.lower()
            key = tag[1:-1].lstrip("/")
            if match[2] is not None:
                # Parse styled bases with the enclosing style. Cross-line bases
                # get one annotation over their first nonempty line.
                row, col = len(lines) - 1, len(lines[-1])
                # Nested annotations cannot occupy a second ruby lane.
                # Keep their base text under the outer reading.
                parse_markup(re.sub(r"\[rub:[^\]]*\]", "", match[3], flags=re.I))
                reading = match[2].replace("\\n", " ").strip()
                for line in lines[row:]:
                    if len(line) > col:
                        runs = tuple(run for cell in line[col:] for run in cell.runs)
                        line[col:] = [Cell(runs, reading)]
                        break
                    col = 0
            elif tag.startswith(("[color=", "[c]")):
                value = tag[7:-1] if tag.startswith("[color=") else tag[3:-4]
                value = value.strip().removeprefix("#")
                # Keep unsupported colors balanced without swallowing the outer style.
                if re.fullmatch("[0-9a-f]{6,8}", value):
                    colors.append((value[:6], None))
                else:
                    colors.append(colors[-1] if colors else ("", None))
            elif tag == "[/rub]" or tag.startswith("[rub:"):
                continue
            elif match[4]:
                span = None
                if match[5]:
                    span = len(gradients)
                    gradients.append((match[4], match[5]))
                    lengths.append(0)
                colors.append((match[4].lower(), span))
            elif tag in ("[-]", "[/color]"):
                if colors:
                    colors.pop()
            elif key in _FLAGS:
                style = replace(style, **{_FLAGS[key]: not tag.startswith("[/")})
            elif key in ("sup", "sub"):
                script = 0 if tag.startswith("[/") else (1 if key == "sup" else -1)
                style = replace(style, script=script)
            elif tag == "[/]":
                style = Style()
                colors.clear()
            elif tag.startswith(("[size=", "<size=")):
                value = tag[6:-1].strip()
                try:
                    scale = float(value[:-1]) / 100 if value.endswith("%") else float(value) / max(1, base_size)
                except ValueError:
                    scale = 1.0
                style = replace(style, scale=max(0.5, min(3.0, scale)))
            elif tag in ("[/size]", "</size>"):
                style = replace(style, scale=1.0)
            elif tag in ("{playername}", "{0}"):
                emit("{playername}", player=True)
            elif tag not in ("[c]", "[/c]", "[/url]") and not tag.startswith("[url="):
                emit(raw)
        if pos < len(source):
            emit(source[pos:])

    for segment, reading in _segments(text, tokens):
        if reading:
            emit(segment, reading)
        else:
            parse_markup(segment)
    if gradients:
        # Carry each color ramp across Ruby boundaries and nested style changes.
        ramps = [_gradient(first, last, length)
                 for (first, last), length in zip(gradients, lengths)]
        for line in lines:
            for i, cell in enumerate(line):
                runs = []
                for run in cell.runs:
                    if isinstance(run, _GradientRun):
                        ramp = ramps[run.span]
                        runs.extend(Run(ch, replace(run.style, color=next(ramp)), run.player)
                                    for ch in run.text)
                    else:
                        runs.append(run)
                line[i] = Cell(tuple(runs), cell.reading)
    return tuple(tuple(line) for line in lines)


def render_preview_ruby(app, lines: tuple[tuple[Cell, ...], ...], *, family: str,
                        preview_px: int, foreground: str, x: int, y: int,
                        frame_y: int, frame_h: int) -> None:
    """Measure once per run. Mirror the same runs in the hidden read-only Text."""
    from tkinter import font as tkfont

    canvas = app.dialogue_preview_canvas
    widget = app.txt_dialogue_preview
    fonts = {}

    def font_for(face: Style, *, ruby: bool = False):
        size = max(7, preview_px - 2) if face.script else preview_px
        size = max(7, round(size * face.scale))
        if ruby:
            size = max(6, round(size * 0.50))
        key = (size, face.bold, face.italic, face.underline and not ruby, face.strike and not ruby)
        if key not in fonts:
            font = tkfont.Font(root=canvas, family=family, size=-size,
                               weight="bold" if face.bold else "normal",
                               slant="italic" if face.italic else "roman",
                               underline=key[3], overstrike=key[4])
            fonts[key] = font, font.metrics("ascent"), font.metrics("descent")
        return fonts[key]

    _, normal_ascent, normal_descent = font_for(Style())
    draws = []
    top = 0
    for index, line in enumerate(lines):
        if index:
            widget.insert("end", "\n", ())
        left = x
        ascent, descent, band = normal_ascent, normal_descent, 0
        row = []
        for cell in line:
            pieces = []
            width = 0
            for run in cell.runs:
                face = run.style
                tag = "compiled_player" if run.player else app._get_or_create_compiled_style_tag(
                    widget, face.bold, face.italic, face.underline, face.strike,
                    face.script, face.color, face.scale,
                )
                widget.insert("end", run.text, (tag,))
                font, up, down = font_for(face)
                shift = {-1: 3, 0: 0, 1: -4}[face.script]
                ascent = max(ascent, up - shift)
                descent = max(descent, down + shift)
                pieces.append((width, shift - up, run.text, font, face.color or foreground))
                width += font.measure(run.text)

            # A wide reading reserves its own cell. Adjacent annotations never
            # overlap, and the frame edge is deliberately not a wrap boundary.
            cell_width = width
            if cell.reading:
                widget.insert("end", f"({cell.reading})", ("compiled_ruby",))
                face = cell.runs[0].style
                ruby, up, down = font_for(face, ruby=True)
                ruby_width = ruby.measure(cell.reading)
                cell_width = max(width, ruby_width)
                band = max(band, up + down + 1)
                row.append((left + (cell_width - ruby_width) / 2, -up - down - 1,
                            cell.reading, ruby, face.color or foreground, "preview_ruby"))
            base_x = left + (cell_width - width) / 2
            for dx, dy, text, font, color in pieces:
                row.append((base_x + dx, dy, text, font, color, "preview_base"))
            left += cell_width

        for px, dy, text, font, color, tag in row:
            py = top + band + dy + (ascent if tag == "preview_base" else 0)
            draws.append((px, py, text, font, color, tag))
        top += band + ascent + descent

    # Borrow vertical padding for ruby before allowing tall messages to bleed.
    origin = max(frame_y + 12, min(y, frame_y + (frame_h - top) // 2))
    # Retain named Tk fonts until the frame's Canvas items are deleted.
    canvas._preview_fonts = fonts
    for px, py, text, font, color, tag in draws:
        canvas.create_text(px, origin + py, anchor="nw", text=text, font=font, fill=color,
                           tags=("preview_frame", tag))
