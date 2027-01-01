"""Read-only script-order estimates. No runtime control flow or AST rewriting.

Official names transcribed from the 2026-12-26 ADV command study, Assembly-CSharp.dll
SHA-256 53a366fdba5f3d71f21438a40138b311925cafaaaff38ce1b8ee61eee68d1ff1.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .story_ast import StoryDocument


OFFICIAL_COMMAND_NAMES = MappingProxyType({
    -1: "NONE",
    0: "TITLE",
    1: "OUTLINE",
    2: "VISIBLE",
    3: "FACE",
    4: "FOCUS",
    5: "BACKGROUND",
    6: "PRINT",
    7: "TAG",
    8: "GOTO",
    9: "BGM",
    10: "TOUCH",
    11: "CHOICE",
    12: "VO",
    13: "WAIT",
    14: "IN_L",
    15: "IN_R",
    16: "OUT_L",
    17: "OUT_R",
    18: "FADEIN",
    19: "FADEOUT",
    20: "IN_FLOAT",
    21: "OUT_FLOAT",
    22: "JUMP",
    23: "SHAKE",
    24: "POP",
    25: "NOD",
    26: "SE",
    27: "BLACK_OUT",
    28: "BLACK_IN",
    29: "WHITE_OUT",
    30: "WHITE_IN",
    31: "TRANSITION",
    32: "SITUATION",
    33: "COLOR_FADEIN",
    34: "FLASH",
    35: "SHAKE_TEXT",
    36: "TEXT_SIZE",
    37: "SHAKE_SCREEN",
    38: "DOUBLE",
    39: "SCALE",
    40: "TITLE_TELOP",
    41: "WINDOW_VISIBLE",
    42: "LOG",
    43: "NOVOICE",
    44: "CHANGE",
    45: "FADEOUT_ALL",
    46: "MOVIE",
    47: "MOVIE_STAY",
    48: "BATTLE",
    49: "STILL",
    50: "BUSTUP",
    51: "ENV",
    52: "TUTORIAL_REWARD",
    53: "NAME_EDIT",
    54: "EFFECT",
    55: "EFFECT_DELETE",
    56: "EYE_OPEN",
    57: "MOUTH_OPEN",
    58: "AUTO_END",
    59: "EMOTION",
    60: "EMOTION_END",
    61: "ENV_STOP",
    62: "BGM_PAUSE",
    63: "BGM_RESUME",
    64: "BGM_VOLUME_CHANGE",
    65: "ENV_RESUME",
    66: "ENV_VOLUME",
    67: "SE_PAUSE",
    68: "CHARA_FULL",
    69: "SWAY",
    70: "BACKGROUND_COLOR",
    71: "PAN",
    72: "STILL_UNIT",
    73: "SLIDE_CHARA",
    74: "SHAKE_SCREEN_ONCE",
    75: "TRANSITION_RESUME",
    76: "SHAKE_LOOP",
    77: "SHAKE_DELETE",
    78: "UNFACE",
    79: "WAIT_TOKEN",
    80: "EFFECT_ENV",
    81: "BRIGHT_CHANGE",
    82: "CHARA_SHADOW",
    83: "UI_VISIBLE",
    84: "FADEIN_ALL",
    85: "CHANGE_WINDOW",
    86: "BG_PAN",
    87: "STILL_MOVE",
    88: "STILL_NORMALIZE",
    89: "VOICE_EFFECT",
    90: "TRIAL_END",
    91: "SE_EFFECT",
    92: "CHARACTER_UP_DOWN",
    93: "BG_CAMERA_ZOOM",
    94: "BACKGROUND_SPLIT",
    95: "CAMERA_ZOOM",
    96: "SPLIT_SLIDE",
    97: "BGM_TRANSITION",
    98: "SHAKE_ANIME",
    99: "INSERT_STORY",
    100: "PLACE",
    101: "IGNORE_BGM",
    102: "MULTI_LIPSYNC",
    103: "JINGLE",
    104: "TOUCH_TO_START",
    105: "EVENT_ADV_MOVE_HORIZONTAL",
    106: "BG_PAN_X",
    107: "BACKGROUND_BLUR",
    108: "SEASONAL_REWARD",
    109: "MINI_GAME",
    110: "DIALOG_ANIMATION",
    111: "NEXT_AUTO_CHOICE_DISABLE",
    112: "CHARA_POS_X",
    113: "TEXT_COLOR",
    114: "CHOICE_TEXT_COLOR",
    115: "NAME_COLOR",
    116: "CHARA_ADDITIONAL_PARTS",
    117: "CHARA_ADDITIONAL_PARTS_POSITION",
    118: "CHARA_ADDITIONAL_PARTS_FADEIN",
    119: "CHARA_ADDITIONAL_PARTS_FADEOUT",
    120: "UNLOCK_UNIT",
    121: "TEXT_OFFSET",
    122: "TEXT_START",
    123: "TEXT_SPACING_Y",
    124: "SFC_SILHOUETTE",
    125: "REPLACE_ATLAS",
    126: "CUSTOM_ANIMATION",
    127: "MAX",
})
TEXT_SIZE = 36
WINDOW_VISIBLE = 41
CHANGE_WINDOW = 85
TEXT_COLOR = 113
CHOICE_TEXT_COLOR = 114
NAME_COLOR = 115
TEXT_OFFSET = 121
TEXT_START = 122
TEXT_SPACING_Y = 123
BRANCH_COMMANDS = frozenset({7, 8, 11})
TRACKED = (TEXT_SIZE, CHANGE_WINDOW, WINDOW_VISIBLE, TEXT_SPACING_Y,
           TEXT_COLOR, CHOICE_TEXT_COLOR, NAME_COLOR, TEXT_OFFSET, TEXT_START)
WINDOW_NAMES = MappingProxyType({1: "Normal", 2: "Feeling", 3: "Emphasis"})


def format_official_command_label(cmd_id: int) -> str:
    return f"{cmd_id} {OFFICIAL_COMMAND_NAMES.get(cmd_id, f'UNKNOWN_{cmd_id}')}"


@dataclass(frozen=True)
class AdvSetting:
    cmd_id: int
    source_uid: int
    row: int
    args: tuple[str, ...]
    value: int | bool | str | None
    first_box: int
    last_box: int

    @property
    def label(self) -> str:
        return format_official_command_label(self.cmd_id)

    @property
    def display(self) -> str:
        if self.value is None:
            return "Invalid"
        if self.cmd_id == CHANGE_WINDOW:
            return WINDOW_NAMES[self.value]
        return str(self.value)


@dataclass(frozen=True)
class SegmentAdvState:
    uid: int
    settings: tuple[AdvSetting, ...]
    branch: bool
    unresolved: bool

    def get(self, command: int) -> AdvSetting | None:
        return next((s for s in self.settings if s.cmd_id == command), None)


@dataclass(frozen=True)
class BoxAdvState:
    index: int
    segments: tuple[SegmentAdvState, ...]
    reasons: tuple[str, ...]
    assumptions: tuple[str, ...]

    def field(self, command: int) -> str:
        if not self.segments or any(s.unresolved or s.branch for s in self.segments):
            return "Unknown"
        first = self.segments[0].get(command)
        if any(s.get(command) != first for s in self.segments):
            return "Mixed"
        if first is None:
            if command == TEXT_SIZE:
                return "Default (~23)"
            return "Default (~Normal)" if command == CHANGE_WINDOW else "Unknown"
        if first.value is None:
            return "Invalid"
        origin = "Script" if first.first_box == self.index else "Inherited"
        return f"{first.display} · {origin}"


def _parse(command: int, args: tuple[str, ...]) -> int | bool | str | None:
    if command not in (TEXT_SIZE, CHANGE_WINDOW, WINDOW_VISIBLE):
        return repr(args)
    if len(args) != 1 or not isinstance(args[0], str):
        return None
    token = args[0]
    if command == WINDOW_VISIBLE:
        return {"true": True, "false": False}.get(token.lower())
    if not token.isascii() or not token.isdecimal():
        return None
    digits = token.lstrip("0")
    if not digits or len(digits) > 10:
        return None
    value = int(digits)
    if value > 2147483647 or (command == CHANGE_WINDOW and value not in WINDOW_NAMES):
        return None
    return value


def _box(index: int, segments: tuple[SegmentAdvState, ...]) -> BoxAdvState:
    reasons = []
    assumptions = []
    if not segments or any(s.unresolved for s in segments):
        reasons.append("Unresolved PRINT record")
    if any(s.branch for s in segments):
        reasons.append("Branch path unknown")
    if len({(s.unresolved, s.branch) for s in segments}) > 1:
        reasons.append("Mixed segment certainty")
    for command in TRACKED:
        values = {s.get(command) for s in segments}
        if len(values) > 1:
            reasons.append(f"Mixed {OFFICIAL_COMMAND_NAMES[command]} sources")
        if values == {None} and not any(s.branch or s.unresolved for s in segments):
            if command == TEXT_SIZE:
                assumptions.append("Size ~23")
            elif command == CHANGE_WINDOW:
                assumptions.append("Window ~Normal")
    for segment in segments:
        for setting in segment.settings:
            if setting.value is None:
                reasons.append(f"Invalid {setting.label}")
            elif setting.cmd_id == TEXT_SPACING_Y:
                reasons.append("Active 123 TEXT_SPACING_Y")
            elif ((setting.cmd_id == TEXT_SIZE and setting.value != 23)
                  or (setting.cmd_id == CHANGE_WINDOW and setting.value != 1)):
                reasons.append(f"{setting.label} = {setting.display}")
    return BoxAdvState(index, segments, tuple(dict.fromkeys(reasons)), tuple(assumptions))


def resolve_document_adv_state(doc: StoryDocument) -> dict[int, BoxAdvState]:
    """Project active setters onto PRINTs, then freeze their consumer ranges.

    Rows and box indices are zero-based. The UI numbers boxes starting at one.
    A new setter replaces even a malformed predecessor. Visibility never resets size.
    """
    if (not hasattr(doc, "records") or not hasattr(doc, "removed_records")
            or not getattr(doc, "boxes", None) or not hasattr(doc.boxes[0], "segs")):
        return {}
    owners = {}
    duplicates = set()
    for index, box in enumerate(doc.boxes):
        for seg in box.segs:
            uid = seg.record.uid
            if uid in owners:
                duplicates.add(uid)
            owners[uid] = index

    counts = Counter()
    current = {}
    snapshots = {}
    ranges = {}
    branch = False
    for row, record in enumerate(doc.records):
        uid = record.uid
        if uid in doc.removed_records:
            continue
        counts[uid] += 1
        if record.ambiguous_v2:
            branch = True
            continue
        branch |= record.cmd_id in BRANCH_COMMANDS
        if uid in owners:
            snapshots[uid] = (tuple(sorted(current.values())), branch)
            for source in current.values():
                bounds = ranges.setdefault(source, [owners[uid], owners[uid]])
                bounds[1] = owners[uid]
        if record.cmd_id in TRACKED:
            current[record.cmd_id] = row

    settings = {}
    for row, (first, last) in ranges.items():
        record = doc.records[row]
        args = tuple(record.args)
        settings[row] = AdvSetting(record.cmd_id, record.uid, row, args,
                                   _parse(record.cmd_id, args), first, last)

    def snapshot(uid: int) -> SegmentAdvState:
        rows, uncertain = snapshots.get(uid, ((), False))
        sources = tuple(settings[row] for row in rows)
        unresolved = (uid in duplicates or counts[uid] != 1
                      or any(counts[s.source_uid] != 1 for s in sources))
        return SegmentAdvState(uid, sources, uncertain, unresolved)

    return {
        i: _box(i, tuple(snapshot(seg.record.uid) for seg in box.segs))
        for i, box in enumerate(doc.boxes)
    }
