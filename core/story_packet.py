"""Build narrative packets and keep all Unity bindings on the host."""
from collections import defaultdict
from contextlib import contextmanager
from functools import lru_cache
import re

from .bundle_io import dispose_unity_env
from .glossary_plugin.context import resolve_story_speaker_evidence
from .glossary_plugin.loader import load_glossary_file
from .story_ast import game_to_xuat
from .story_batch.extract import open_bundle_story
from .story_worker import decode, digest

_STORY_ID_RE = re.compile(r"[0-9]{7}")
_BATCH_STORY_ID_RE = re.compile(r"(?:^|-)([0-9]{7})$")
_ASSET_STORY_ID_RE = re.compile(r"(?:^|_)([0-9]{7})$")


def _extract_story_id(batch, asset_name="", story_id=None):
    if story_id is not None:
        return story_id if isinstance(story_id, str) and _STORY_ID_RE.fullmatch(story_id) else None
    found = set()
    if isinstance(batch, str):
        m = _BATCH_STORY_ID_RE.search(batch)
        if m:
            found.add(m.group(1))
    if isinstance(asset_name, str):
        m = _ASSET_STORY_ID_RE.search(asset_name)
        if m:
            found.add(m.group(1))
    return next(iter(found)) if len(found) == 1 else None


def _story_unit_id(story_id):
    if not isinstance(story_id, str) or not _STORY_ID_RE.fullmatch(story_id):
        return None
    if story_id[0] != "1":
        return None
    return int(story_id[:4] + "01")


@contextmanager
def opened(path):
    loaded = open_bundle_story(path)
    try:
        yield loaded
    finally:
        dispose_unity_env(loaded.env)


def segments(box):
    return [game_to_xuat(s.text) for s in box.segs]


class Glossary:
    def __init__(self, path):
        self.catalogue = load_glossary_file(path)
        data = path.read_bytes()
        self.sha = digest(data)
        g = decode(data)
        if self.sha != self.catalogue.sha256 or g["schema_version"] != 3:
            raise ValueError("glossary changed or unsupported")
        self.entries = {e["id"]: e for e in g["entries"]
                        if e.get("status", "active") == "active" and set(e.get("contexts", ["all"])) & {"all", "dialogue"}}
        self.voices = {v["voice_id"]: v for v in g["character_voices"]}
        all_entries = {e["id"]: e for e in g["entries"]}
        overrides = g.get("unit_overrides", {})
        self.exclude_tags = {}
        for vid, v in self.voices.items():
            tags = []
            for uid in v.get("exclude_unit_ids", []):
                ov = overrides.get(str(uid))
                var = all_entries.get(ov.get("variant_entry_id")) if isinstance(ov, dict) else None
                if var:
                    tags.extend(s for s in (var.get("jp"), *var.get("aliases_jp", [])) if s)
            if tags:
                self.exclude_tags[vid] = tuple(dict.fromkeys(tags))
        self.rules = [*g["meta"]["policy"].values(), g["honorifics"]["policy"],
                      " ".join("/".join(s["jp"]) + "=" + s["en"] for s in g["honorifics"]["suffixes"]),
                      *(rule for rule in g["guardrails"]["protected_contexts"] if "unit_names.txt" not in rule)]
        self.names = defaultdict(list)
        for e in self.entries.values():
            for label in [e["jp"], *e.get("aliases_jp", [])]:
                if label:
                    self.names[label].append(e)
        self.match = re.compile("|".join(map(re.escape, sorted(self.names, key=len, reverse=True))))
        self.resolve = lru_cache(maxsize=512)(self._resolve)

    def _voice_allowed(self, entry, story_id=None, meta_blocked=frozenset()):
        voice_id = entry.get("voice_id")
        if not voice_id or voice_id not in self.voices:
            return False
        excluded = self.voices[voice_id].get("exclude_unit_ids") or []
        if not excluded:
            return True
        if voice_id in meta_blocked:
            return False
        unit_id = _story_unit_id(story_id)
        if unit_id is None:
            return False
        prefix = story_id[:4]
        for uid in excluded:
            s = str(uid)
            if len(s) < 4 or not s.isdigit():
                return False
            if uid == unit_id or s[:4] == prefix:
                return False
        return True

    def _resolve(self, label, story_id=None, meta_blocked=frozenset()):
        unit_id = _story_unit_id(story_id)
        evidence, _ = resolve_story_speaker_evidence(self.catalogue, speaker_label=label, unit_id=unit_id)
        entry = self.entries.get(evidence.speaker_entity_id)
        if entry:
            allowed = evidence.voice_allowed and self._voice_allowed(entry, story_id, meta_blocked)
            return entry, allowed, entry["en"]
        matches = self.names.get(label, [])
        candidates = [e for e in matches if e["category"] == "character"]
        if len(candidates) == 1 and candidates[0].get("mode") == "context_gated":
            entry = candidates[0]
            return entry, self._voice_allowed(entry, story_id, meta_blocked), entry["en"]
        if len(matches) == 1:
            nick = matches[0]
            eid = nick.get("entity_id")
            if (nick.get("category") == "nickname"
                    and nick.get("surface_role") == "nickname"
                    and not nick.get("speaker_hint")
                    and not nick.get("target_hint")
                    and nick.get("en")
                    and isinstance(eid, int) and not isinstance(eid, bool)):
                target = self.entries.get(eid)
                if (target is not None
                        and target.get("category") == "character"
                        and target.get("voice_id") in self.voices):
                    return target, self._voice_allowed(target, story_id, meta_blocked), nick["en"]
        return None, False, None

    def slice(self, meta, boxes, story_id=None):
        active, voices, speakers, terms, errors = {}, {}, {}, {}, defaultdict(set)
        canonical = defaultdict(list)
        meta_text = "\n".join(v for v in meta.values() if isinstance(v, str) and v)
        meta_blocked = frozenset(
            vid for vid, tags in self.exclude_tags.items()
            if any(tag in meta_text for tag in tags)
        )
        slots = [("meta." + k, "", v) for k, v in meta.items()]
        slots.extend((str(i), label, text if isinstance(text, str) else "\n".join(text))
                     for i, label, text in boxes)
        for key, label, text in slots:
            base = label.rstrip("？?")
            parts = [base] if base in self.names else re.split("([・＆&])", base)
            names = set()
            complete = bool(base)
            for i in range(0, len(parts), 2):
                e, allowed, display = self.resolve(parts[i].strip(), story_id, meta_blocked)
                if not e:
                    complete = False
                    continue
                active[e["id"]] = e
                names.add(e["en"])
                parts[i] = display
                if allowed and e.get("voice_id"):
                    v = self.voices[e["voice_id"]]
                    if v["entity_id"] != e["id"]:
                        raise ValueError("voice identity mismatch")
                    voices[e["en"]] = {k: v[k] for k in ("tone", "calls_yuuki", "speech_markers_jp",
                                                           "tl_guidance") if k in v}
                    voices[e["en"]]["1p"] = v.get("first_person_jp", [])
                    if "self_ref_style" in e:
                        voices[e["en"]]["self_ref_style"] = e["self_ref_style"]
            if complete:
                speakers[key] = "".join(parts) + label[len(base):]
            for m in self.match.finditer(text):
                # A shorter katakana name embedded in an unrelated longer name is not evidence.
                if (m.start() and re.fullmatch("[ァ-ヺー]", text[m.start()-1]) and
                        re.match("[ァ-ヺー]", m.group())):
                    continue
                if (re.search("[ァ-ヺー]$", m.group()) and re.match("[ァ-ヺー]", text[m.end():])):
                    continue
                for e in self.names[m.group()]:
                    if any(token in text and any(n.start() <= m.start() < n.end()
                           for n in re.finditer(re.escape(token), text)) for token in e.get("jp_exclude", [])):
                        continue
                    if e.get("speaker_hint") and names and not any(
                            name in e["speaker_hint"] for name in names):
                        continue
                    if e["category"] == "character":
                        active[e["id"]] = e
                    else:
                        note = " ".join([*(f"{k}={e[k]}" for k in ("speaker_hint", "target_hint",
                                        "plural_en", "allow_honorific_slot") if k in e), e.get("notes", "")]).strip()
                        terms[e["id"]] = [e["jp"], e["en"], e.get("avoid", []), note]
                    if e.get("enforce") != "error" or len(self.names[m.group()]) != 1:
                        continue
                    if e.get("speaker_hint") and not names:
                        continue
                    if e.get("mode") == "context_gated" and e["en"] not in names:
                        continue
                    if e.get("avoid"):
                        errors[key].update(e["avoid"])
                    category = e["category"]
                    if (category not in ("character", "term", "guild")
                            or (category == "character" and e.get("mode") != "auto")
                            or e["en"] in names or e.get("target_hint") or e.get("plural_en")
                            or len(m.group()) < 2 or not e["en"]):
                        continue
                    if category == "character" and label and not complete and not key.startswith("meta."):
                        continue
                    required = [e["en"], category]
                    if required not in canonical[key]:
                        canonical[key].append(required)
        cast = [{k: e[k] for k in ("jp", "en", "pronoun", "self_ref_style", "avoid",
                                  "aliases_jp", "notes") if k in e} for e in active.values()]
        return {"cast": cast, "character_voices": voices, "glossary": list(terms.values()),
                "canonical": dict(canonical), "errors": {k: sorted(v) for k, v in errors.items()}}, speakers


def build(loaded, glossary, batch, story_id=None):
    doc = loaded.doc
    meta = doc.get_metadata()
    boxes = []
    for i, box in enumerate(doc.boxes, 1):
        lines = [s for s in segments(box) if s.strip()]
        if lines:
            boxes.append([i, box.speaker, lines[0] if len(lines) == 1 else lines])
    if not boxes and not any(meta.values()):
        raise ValueError("no translatable content")
    story_id = _extract_story_id(batch, getattr(loaded, "asset_name", ""), story_id)
    context, speakers = glossary.slice(meta, boxes, story_id=story_id)
    packet = {"batch": batch, "meta": meta, **context, "boxes": boxes}
    binding = {"sha": loaded.fingerprint.sha256, "asset": loaded.asset_name,
               "path_id": loaded.asset_path_id, "speakers": speakers}
    return packet, binding

