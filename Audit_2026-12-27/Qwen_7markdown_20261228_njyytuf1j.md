# Segment 7 — Blind Adversarial Code Audit
**Target:** `ImaterialC/Misora-Editor` @ `v1.5.9` (`main@24380f09`, `ai-slices@3af4fae6afbffd86d6be7cc1605fe9594890e502`)
**Auditor:** independent senior code auditor (blind segment; no prior-segment findings consulted)
**Date:** 2026-12-28

---

## 0. Provenance, Method, and Integrity Disclosure

### 0.1 Acquisition (PROVEN-IN-SANDBOX)
`raw.githubusercontent.com` egress was connection-reset from the sandbox. All 18 pinned
files were instead fetched **byte-exact** via the GitHub contents API at the exact pinned
commit SHA (`?ref=3af4fae6…`), which returns the identical git blobs. Git blob SHA-1
prefixes recorded at fetch time:

| File (pinned path) | Bytes | Git blob SHA (prefix) |
|---|---|---|
| ai-code-slices/core__story_ast/01_L1-334.py.txt | 12190 | `4b7009c065` |
| ai-code-slices/core__story_ast/02_L335-750.py.txt | 17665 | `b2699b37b4` |
| ai-code-slices/core__story_ast/03_L751-1193.py.txt | 20767 | `74b837fae9` |
| core/bundle_io.py | 21799 | `1784af0e63` |
| core/monobehaviour_io.py | 19532 | `e1968c2783` |
| ai-code-slices/core__lipsync_others/01_L1-312.py.txt | 10145 | `a22b30bbfe` |
| ai-code-slices/core__lipsync_others/02_L313-710.py.txt | 15858 | `d960fddaa5` |
| ai-code-slices/core__subtitle_doc/01_L1-355.py.txt | 12477 | `1d315dd1fd` |
| ai-code-slices/core__subtitle_doc/02_L356-702.py.txt | 14182 | `2d1da8abd4` |
| core/subtitle_io.py | 10619 | `0f9737c80f` |
| core/subtitle_codec.py | 14313 | `3356600850` |
| core/continuation_box.py | 25554 | `defbeb45be` |
| core/word_wrap.py | 18010 | `e300e8cb29` |
| core/ngui_tags.py | 6057 | `4001d8502f` |
| core/script_codec.py | 23329 | `d797e0f785` |
| core/undo_journal.py | 21017 | `32c3dd186a` |
| core/inject_workflow.py | 14939 | `0db8a73107` |
| core/text_encoding.py | 7599 | `c8bc2b30dc` |

Sliced modules were reassembled in the sandbox with exact line-boundary alignment
(334+416+443 = **1193** lines `story_ast.py`; 312+398 = **710** lines `lipsync_others.py`;
355+347 = **702** lines `subtitle_doc.py`). SHA-256 of reassembled modules was identical
across two independent fetch rounds (`story_ast 2c568282fd5e9aba…`,
`lipsync_others 1a8792aac1e3feee…`, `subtitle_doc e0968c07adf08ec6…`), confirming
slice integrity. All `story_ast.py:N` citations below are exact original-file line
numbers (slice offsets verified).

### 0.2 Integrity disclosure — read this before trusting labels
The sandbox session's tool quota was exhausted **after acquisition/reassembly and full
numbered source review of 10 of 15 modules, but before the dynamic fuzz/round-trip probe
phase could execute**. Therefore:

- **No finding below is labeled `PROVEN-IN-SANDBOX`.** Every defect finding is
  `SOURCE-OBSERVED`, derived from byte-exact pinned source, and ships with a concrete,
  runnable repro/trigger that the maintainer can execute verbatim.
- The only `PROVEN-IN-SANDBOX` claims in this report are the provenance facts in §0.1
  and the import-graph fact in §0.3 (both were actually executed).
- Line citations are exact for: `story_ast.py`, `script_codec.py`, `ngui_tags.py`,
  `word_wrap.py`, `subtitle_doc.py`, `subtitle_codec.py`, `subtitle_io.py`,
  `bundle_io.py`, `monobehaviour_io.py`, and `lipsync_others.py` L1–200.
  Citations marked `≈` (only `text_encoding.py`, `continuation_box.py`) are
  function-anchored best-effort line estimates from the pinned blob and are explicitly
  flagged as such. No line number was invented for an unread region.

### 0.3 Audit boundary (PROVEN-IN-SANDBOX)
Import-graph extraction executed in-sandbox shows `core/inject_workflow.py` imports
`core.story_files`, which is **outside the pinned read set**. `inject_workflow.py`
therefore cannot be executed headlessly from the pinned slices alone; its findings are
source-observed only, and full behavioral verification requires pinning `story_files.py`.

---

## 1. Lens 1 — BUG / DATA CORRUPTION / CRASH (P0/P1/P2)

### S7-01 · P1 · SOURCE-OBSERVED — Sparse CSIF apply silently falls back to positional addressing and overwrites the wrong box after a speaker-merge
`core/script_codec.py:544-545` (fallback), `:536-543` (UID resolve), `:561` (inject),
contradicting the contract at `:481` (“Never falls back to positional addressing
silently when sparse”). Contributing: `core/story_ast.py:676-687` — a speaker-only
change in `inject_box` never inserts a separator, so adjacent same-speaker boxes merge
on rebuild and stale 0-based indices shift.

**Trigger/repro:**
    from core.story_ast import Record, StoryDocument
    from core.script_codec import parse, apply_to_document
    doc = StoryDocument([Record(6,"print",["A","one"]),
                         Record(6,"print",["B","two"]),
                         Record(6,"print",["C","three"])])   # 3 boxes, no breakers
    res = parse("@@#1|B\nONE\n@@#2|B\nTWO\n")
    apply_to_document(doc, res)   # returns 2, raises nothing

Trace: block #1 changes box 1’s speaker A→B; rebuild merges boxes 1+2 (same speaker,
no breaker). Block #2’s captured primary UID (`B` record) is no longer any box’s first
segment → `curr_idx is None` → silent fallback `curr_idx = orig_idx = 1`, which now
points at box **C**. C’s text “three” is overwritten with “TWO”. Final document: one
box, segments `["ONE","two","TWO"]`; original dialogue destroyed with a success return.

**Minimal fix:** at `script_codec.py:544`, fail closed (`raise ValueError("sparse target
UID vanished (box merged); aborting")`) instead of `curr_idx = orig_idx`; the existing
deepcopy rollback (`:624-631`) then restores the document. Optionally also resolve by
segment-UID membership before failing.

---

### S7-02 · P1 · SOURCE-OBSERVED — Mid-box voice cue becomes an orphan record; delete/move re-attributes it to the wrong character
`core/story_ast.py:361-369` (voice state updated mid-box), `:387-398` (continuing box
never re-attaches `cur_voice_rec`), `:399-402` (breaker discards it), `:478-496`
(ownership = first voice only), `:958-959` (delete removes only owned records).

**Trigger/repro:**
    doc = StoryDocument([Record(9,"voice",["vo_a"]),
                         Record(6,"print",["A","one"]),
                         Record(9,"voice",["vo_b"]),      # mid-box cue, same speaker
                         Record(6,"print",["A","two"]),
                         Record(10,"touch",[]),
                         Record(6,"print",["B","x"])])
    # boxes[0] = A, 2 segs, voice_record = vo_a; vo_b is owned by NO box
    doc.delete_boxes([0])
    # vo_b survives; rebuild attaches it to box B -> B.voice_cue == "vo_b"

Deleting (or `move_box`-ing) speaker A’s box leaves A’s second voice clip in the record
stream, where `_rebuild_boxes` hands it to the **next** box — speaker B plays A’s voice
in game. `move_box` (`:1001-1005`) likewise strands `vo_b` at the source position.

**Minimal fix:** in `_rebuild_boxes`, when a voice cue arrives while `cur` is an active
same-speaker box, either (a) force a box split, or (b) append the cue to a per-box
`extra_voice_records` list included in `_get_box_owned_record_indices` /
`_get_box_record_span`.

---

### S7-03 · P1 · SOURCE-OBSERVED — `break_char` election counts physical breaks in ALL arguments; metadata can outvote dialogue and flip the script’s break style
`core/story_ast.py:370-372` (BREAK_RE counted over every arg of every record),
`:373-376` (literal `\n` counted only for text cmds + cmd 1), `:405` (majority wins),
`:690`/`:696` (inject writes using elected style).

**Trigger/repro:**
    doc = StoryDocument([Record(1,"log",["l1\nl2\nl3"]),        # 2 physical LF
                         Record(6,"print",["S","こんにちは\\n世界"])])  # 1 literal \n
    assert doc.break_char == "\n"        # physical wins 2:1
    doc.inject_box(0, None, "hello\nworld")
    # print arg now contains a physical LF instead of literal "\n"

A synopsis (`log#1`) or choice text with physical newlines outvotes a literal-`\n`
dialogue script; every subsequent edit injects physical LF into `print` args, which the
ADV engine does not render as line breaks — in-game text loses all wrapping. Voice
filenames / bg paths are also scanned (`:370`), widening the contamination surface.

**Minimal fix:** restrict the physical-break counter at `:370-372` to records whose
`cmd_name in DEFAULT_TEXT_CMDS` (keep cmd 1 counted separately for summary handling),
or prefer `"\\n"` whenever any text command uses literal breaks.

---

### S7-04 · P2 · SOURCE-OBSERVED — `export_srt` → `parse_srt` round-trip crashes on cues containing blank lines
`core/subtitle_codec.py:137` (cue text written verbatim), `:151`
(`re.split(r"\n{2,}", …)`), `:164` (raises on the orphan fragment). Multiline cues are
an acknowledged CDN reality (`core/subtitle_doc.py:565-566`, `FLAG_MULTILINE`).

**Trigger/repro:**
    from core.subtitle_doc import SubtitleDocument, SubtitleRow, SubtitleBundleMeta
    from core.subtitle_codec import export_srt, parse_srt
    meta = SubtitleBundleMeta("movie_000000001","f.unity3d",1,"","000000001",1)
    doc = SubtitleDocument(asset_name="movie_000000001",
        rows=[SubtitleRow(1,0.0,1.0,"a\n\nb")], raw_header={}, raw_typetree={}, meta=meta)
    srt,_ = export_srt(doc)
    parse_srt(srt)   # ValueError: SRT block #2 has malformed timecode line: 'b'

The tool’s own export is un-reimportable for any cue whose text contains an empty line.

**Minimal fix:** parse by timecode-anchored blocks (a new block starts only at
`^\d+\n…-->…` or a bare `…-->…` line), or escape blank cue lines on export and document
the convention.

---

### S7-05 · P2 · SOURCE-OBSERVED — DEF-01 / DEF-02 confirmed: binary save mutates untouched content (`""`→`" "`; blank-speaker `print`→`tag#35`)
`core/story_ast.py:1127-1131` (empty-arg sentinel), `:1122-1124` (silent cid 6→35 +
arity drop), `:147-148`/`:190-191` (v2 `\e` sentinel is lossless by contrast).

**Trigger/repro:**
    doc = StoryDocument([Record(35,"tag",[""]), Record(6,"print",["","hello"])])
    rt = StoryDocument.from_binary(doc.to_binary())
    assert rt.records[0].args == [" "]          # "" became " " (DEF-01)
    assert rt.records[1].cmd_id == 35           # print re-tagged on a NO-EDIT save (DEF-02)
    assert rt.records[1].args == ["hello"]      # arity changed 2 -> 1

A pure load→save of an official bundle rewrites command IDs and argument bytes of
records the user never touched; `""` and `" "` become indistinguishable after one
round-trip. v2 text is lossless (`\e`), so v2→binary→v2 drifts. This confirms the
known-defect register entry with exact mechanics; the new observation is that it fires
on **unedited** records, not only edited ones.

**Minimal fix (within format constraints):** keep a per-record “originally empty” bit
set at `from_binary`/`from_v2_text` and re-emit the true empty payload where the game
tolerates it; at minimum, surface a save-time warning listing coerced records.

---

### S7-06 · P2 · SOURCE-OBSERVED — `BoxSnapshot.raw_breaks` silently overrides edited `seg_texts` in `replace_box`/`insert_box`
`core/story_ast.py:767-772` (if `raw_breaks[k]` is not a pure break token, the **old raw
text** is re-injected and `seg_texts[k]` ignored), `:280` (`from_box` fills
`raw_breaks` with full segment raw text, not break tokens).

**Trigger/repro:**
    doc = StoryDocument([Record(6,"print",["A","old"])])
    snap = doc.boxes[0].snapshot()
    snap.seg_texts[0] = "NEW"
    doc.replace_box(0, snap)
    assert doc.boxes[0].text == "old"   # edit silently discarded

Any caller (undo/redo, workflow) that edits `seg_texts` on a `from_box` snapshot
without clearing `raw_breaks` gets a silent reversion. The field’s name implies
break-style metadata but carries full text — a dual-semantics landmine.

**Minimal fix:** in `_records_from_snapshot`, use `rb` only to derive the break style
(e.g., its trailing break) and always take content from `seg_texts[k]`; or validate
that `raw_breaks[k]` is a pure break token and raise otherwise.

---

### S7-07 · P2 · SOURCE-OBSERVED — `insert_box` into a box-less document appends AFTER terminal `end#125` (unreachable box)
`core/story_ast.py:817-819` (`records.extend` with no terminal-command guard).

**Trigger/repro:**
    doc = StoryDocument([Record(0,"fade",["Title"]), Record(125,"end",[])])
    doc.insert_box(0, {"speaker":"A","seg_texts":["hi"]})
    # new print lands after end#125 -> never shown in game

`continuation_box.insert_continuation_box` explicitly guards `end#125`; the general
API does not. **Minimal fix:** in the `not self.boxes` branch, anchor before the first
active `cmd_id == 125` record (append only if none).

---

### S7-08 · P2 · SOURCE-OBSERVED — `move_box` silently returns after destroying the source if the destination lookup fails (half-move data loss)
`core/story_ast.py:1021-1028` (source records already removed + rebuilt), `:1031-1033`
(`if not dest_box_in_doc: return` — no reinsertion, no error, no rollback).

**Trigger:** any projection change between the two rebuilds that re-keys the
destination’s primary UID (e.g., a merge induced by gap-breaker collapse) leaves the
moved records deleted and never reinserted; the caller receives `None` and believes the
move succeeded. **Minimal fix:** replace the bare `return` with
`raise RuntimeError(...)` and restore the pre-move record list (snapshot it at entry).

---

### S7-09 · P2 · SOURCE-OBSERVED — v2 parser maps unknown/typo’d command headers to `cmd_id 0` (fade): a breaker AND a title-metadata candidate
`core/story_ast.py:1169` (`_INV_CMD_MAP.get(cmd_name, 0)`), `:1163` (non-digit `#`
suffix silently falls back), consumed by `get_metadata` at `:430-431`.

**Trigger/repro:**
    d = StoryDocument.from_v2_text("#!priconne-story v2\n\npritn\nA\nhello\nOther\n\n")
    assert d.records[0].cmd_id == 0            # typo became fade#0
    assert d.get_metadata()["title"] == "A"    # speaker leaked into chapter title

A one-character typo in a hand/LLM-edited v2 header silently changes control flow
(cmd 0 is in `DEFAULT_BREAKER_IDS`) and pollutes metadata. **Minimal fix:** reject
unknown headers (`raise ValueError`) or assign a non-breaker sentinel id (e.g., keep
`cmd_<name>` with id −1) instead of 0.

---

### S7-10 · P2 · SOURCE-OBSERVED — `\b64:` v2 args: uncaught `binascii.Error` crash and silent garbage-discard
`core/story_ast.py:188-189` (`base64.b64decode(s[5:])` — no `validate=True`, no error
wrap), reached from `from_v2_text` `:1181`.

**Trigger/repro:**
    StoryDocument.from_v2_text("print\n\\b64:A\nOther\n")    # binascii.Error: Incorrect padding (raw crash)
    StoryDocument.from_v2_text("print\n\\b64:!!!\nOther\n")  # non-alphabet discarded -> arg silently becomes ""

Malformed v2 input either crashes with an unhandled low-level exception or silently
drops payload bytes. **Minimal fix:** `b64decode(..., validate=True)` inside
`try/except (binascii.Error, ValueError)` re-raised as `ValueError("Invalid \\b64 arg")`.

---

### S7-11 · P2 · SOURCE-OBSERVED — `delete_boxes` trailing-tap heuristic scans past breakers and only inspects the immediately adjacent record
`core/story_ast.py:966-967` (neighbor scans skip tombstones/deletions but never stop at
breakers), `:962-964` (only `records[end_idx+1]` considered).

**Trigger:** delete a box whose last segment is followed by a staging command then a
tap → the tap is never considered and survives as an orphan “tap with no new text”
(extra blank tap in game). Conversely, distant same-speaker neighbors across an
existing breaker force `neighbors_would_merge=True` and keep a now-redundant tap.
**Minimal fix:** stop both neighbor scans at the first active breaker; consider the
first active record after `end_idx` (skipping staging) for tap cleanup.

---

### S7-12 · P2 · SOURCE-OBSERVED — `strip_tags`/`NGUI_TAG_RE` miss the `[c]RRGGBB[/c]` composite that `TagMasker` shields → rendered length overcounted
`core/ngui_tags.py:128` (TagMasker composite alternative) vs `:30-42` (NGUI_TAG_RE has
no composite) and `:74-86` (`strip_tags`), `:89-96` (`get_rendered_length`).

**Trigger/repro:**
    from core.ngui_tags import get_rendered_length, TagMasker
    get_rendered_length("[c]FF0000[/c]")   # -> 6  (hex digits counted as visible text; expected 0)
    TagMasker.mask("[c]FF0000[/c]")        # -> one __M_0__ token (inconsistent shielding)

Width measurement overcounts color-code syntax → premature wrapping / false overflow
flags in `word_wrap`. **Minimal fix:** add the `\[c\][0-9a-fA-F]{6,8}\[/c\]` alternative
to `NGUI_TAG_RE` (single source of truth per Rule 19), or strip via `TOKEN_REGEX`.

---

### S7-13 · P2 · SOURCE-OBSERVED — Multi-line ruby spans are unprotected: line-by-line tokenization can split inside `[rub:…]` markup
`core/ngui_tags.py:46` (`NGUI_TOKEN_RE` ruby requires a closed `[/rub]` in the same
line), `core/word_wrap.py:116-139` (`_tokenize_line` per line), `:456` (split on `\n`
first). `RUBY_RE` is `DOTALL` (`ngui_tags.py:19`) but the wrapper never sees the span.

**Trigger/repro:**
    from core.word_wrap import wrap_text
    r = wrap_text("[rub:あ]base\nmore[/rub]", lambda s: len(s), 6)
    # line 1 tokenizes '[','r','u','b',':','あ',']',… as plain graphemes;
    # fallback grapheme breaks split inside the tag -> corrupted ruby markup

`_advance_tag_stack` (`word_wrap.py:378-397`) also ignores ruby opens, so box-splitting
carry-over never protects them. **Minimal fix:** pre-mask ruby spans with `TagMasker`
(cross-newline) before wrapping, or emit unmatched `[rub:…]`/`[/rub]` as atomic
zero-width tokens.

---

### S7-14 · P2 (low) · SOURCE-OBSERVED — `TagMasker` adjacent-marker ID collision
`core/ngui_tags.py:135`/`:140` (`_EXISTING_MARKER_ID_RE.finditer` consumes the shared
`__` between adjacent markers), `:166` (unmask pattern can match across a marker
boundary).

**Trigger:** text containing `__M_0__M_1__`: finditer registers ID 0 but not ID 1
(the leading `__` of the second marker was consumed); a newly masked tag can be
assigned ID 1, and unmask’s `__\s*[Mm]_\s*(1)\s*__` matches the tail of the original
adjacent pair → wrong token restored. **Minimal fix:** collect existing IDs with an
overlapping scan (`re.finditer` with lookahead) or reserve all IDs appearing anywhere
in `__M_<digits>__`-like substrings.

---

### S7-15 · P2 · SOURCE-OBSERVED — Subtitle prompt-script round-trip loses trailing newlines and lets `#N` lines inside cue text steal addressing
`core/subtitle_codec.py:324-325` (pops **all** trailing blank lines), `:336`
(`_PROMPT_HEADER_RE` matches any `#N` line, timestamp bracket optional per `:33`).

**Trigger/repro:**
    # cue text "tail\n" -> serialize_subtitle_prompt_script -> parse_subtitle_prompt_script
    # returns "tail" (trailing newline lost)
    parse_subtitle_prompt_script("#1\nline\n#2\nx\n", 5)
    # a literal '#2' line inside cue #1's text is treated as a new cue header

**Minimal fix:** strip exactly the inter-cue separator blanks (track separator count),
and require the `[… -> …]` bracket for header recognition when parsing AI returns.

---

### S7-16 · P2 (low) · SOURCE-OBSERVED — `parse_subtitle_json` accepts `schema_version: true` (Python `True == 1`)
`core/subtitle_codec.py:230-231` (`schema_ver != SUBTITLE_SCHEMA_VERSION` with no bool
guard, unlike `canonical_f32` at `subtitle_doc.py:70-71`).

**Trigger:** `parse_subtitle_json({"schema_version": True, "records": []})` → accepted.
**Minimal fix:** `if isinstance(schema_ver, bool) or schema_ver != 1: raise`.

---

### S7-17 · P2 · SOURCE-OBSERVED — Post-write rollback swallows its own failures; a failed save can leave the live UnityPy env dirty
`core/bundle_io.py:534-540` (rollback `setattr(d, attr, orig_val); d.save()` inside
bare `except: pass`), `core/monobehaviour_io.py:245-257` (`_rollback_target` tries
`set_raw_data`, falls back to `save_typetree`, both swallowed).

**Trigger:** any failure after `env.file.save(packer="original")` (e.g., tmp write
`OSError`, verification mismatch) where the rollback `d.save()` itself raises (UnityPy
state already mutated by the packer): the exception is discarded, the in-memory object
stays patched, and the **next** save attempt on the same env proceeds from corrupted
state. The on-disk file is safe (replace never ran), but the session’s env is not.
**Minimal fix:** on rollback failure, mark the env poisoned (force reload before any
further save) and append “rollback failed — reload required” to the raised error.

---

### S7-18 · P2 · SOURCE-OBSERVED — Windows/long-path hazard: temp filename appends up to 37 chars to the full bundle name
`core/bundle_io.py:433` (`f"{out_path.name}.{os.getpid()}_{id(doc)}.tmp"`),
`core/monobehaviour_io.py:357` (`f"{out_path.name}.{uuid.uuid4().hex}.tmp"`).

**Trigger:** saving a bundle whose filename component is ~230–255 chars (or a deep
path near `MAX_PATH`): `tmp_path.write_bytes` fails with `OSError` **after** the
in-memory TypeTree/TextAsset write, invoking the S7-17 rollback path; the user sees a
confusing OS error, not a path-length diagnostic. **Minimal fix:** cap the temp stem
(e.g., `name[:180]`) or place a short random-named tmp in the same directory.

---

### S7-19 · P2 (low) · SOURCE-OBSERVED — Backup filenames collide at 1-second resolution; `copy2` silently overwrites the previous backup
`core/bundle_io.py:528-530`, `core/monobehaviour_io.py:427-428`
(`bak_{%Y%m%d_%H%M%S}` + `shutil.copy2`).

**Trigger:** two verified saves of the same bundle within one second → identical
`.bak` path → the earlier rollback point is destroyed without warning. **Minimal fix:**
append a uuid/counter suffix or refuse to overwrite an existing backup.

---

### S7-20 · P2 (low) · SOURCE-OBSERVED — `verify_tree_fn` contract: only literal `False` rejects; falsy `0`/`None`/`""` pass verification
`core/monobehaviour_io.py:394-395` (`if verdict is False`).

**Trigger:** `save_monobehaviour_typetree(..., verify_tree_fn=lambda p, r: 0)` — a
buggy/miswritten verifier returning falsy-but-not-`False` silently passes the parity
gate. **Minimal fix:** require `verdict is True` (or `bool(verdict)` with an explicit
`None`-means-raise policy).

---

### S7-21 · P2 · SOURCE-OBSERVED (≈ lines) — Mixed-EOL files are silently normalized on save; `split_lines_preserve_eol` is dead weight in the save path
`core/text_encoding.py:detect_encoding_and_decode` (≈L131-138: `"\r\n" in text` wins
globally) and `encode_with_metadata` (≈L150-156: `re.split(r"\r\n|\r|\n", text)` +
`newline.join`), while `split_lines_preserve_eol` (≈L39-53) exists but is unused by
encoding.

**Trigger/repro:**
    from core.text_encoding import detect_encoding_and_decode, encode_with_metadata
    d = detect_encoding_and_decode(b"a\r\nb\n")     # d.newline == "\r\n"
    encode_with_metadata(d.text, d.encoding, d.has_bom, d.newline)
    # -> b"a\r\nb\r\n": the untouched LF-only line was rewritten

For a module whose docstring promises “loss-free” handling, any mixed-EOL file loses
its per-line EOL bytes on a text-only save. **Minimal fix:** when `newline is None`,
re-emit using `split_lines_preserve_eol` pairs; normalize only on explicit request.
(Note: `split_lines_preserve_eol` itself was inspected and is correct — ASCII-only,
no spurious trailing `("", "")`.)

---

### S7-22 · P2 (low) · SOURCE-OBSERVED (≈ lines) — Double BOM with `encoding="utf-8-sig", has_bom=True`
`core/text_encoding.py:encode_with_metadata` (≈L158-166): `text.encode("utf-8-sig")`
already prepends a BOM; the `norm_enc in ("utf-8","utf-8-sig")` branch prepends another.

**Trigger/repro:**
    encode_with_metadata("x", encoding="utf-8-sig", has_bom=True)
    # -> b"\xef\xbb\xbf\xef\xbb\xbfx"  (two BOMs)

**Minimal fix:** exclude `"utf-8-sig"` from the manual-prepend branch.

---

### S7-23 · P2 · SOURCE-OBSERVED — Ownership-blind breaker collapse breaks PA-04 continuation invariants across modules
`core/story_ast.py:522-538` (`_collapse_duplicate_breakers` drops consecutive empty
taps with no knowledge of `_pa04_owner_uid`), invoked by every structural mutation
(`:858`, `:937`, `:980`, `:1027`, `:1045`); `core/continuation_box.py:delete_artificial_box`
(≈L320-360, leading-breaker branch `lead_owner is None`) then deletes an **original**
tap when the synthetic one was collapsed away.

**Trigger:** insert a continuation box, then perform any unrelated structural edit that
makes the synthetic leading tap consecutive with another empty tap → collapse keeps
the first and drops the second regardless of ownership. If the synthetic tap is the
one dropped, `delete_artificial_box` later sees `prev_active` = original tap with
`lead_owner is None` and removes it (when `_surviving_would_merge` is False) — an
original story record is destroyed, violating the module’s byte-exact restore claim.
Additionally, general `StoryDocument.delete_boxes` can delete artificial boxes outright,
bypassing `delete_artificial_box`’s protections and its owned-breaker accounting.
**Minimal fix:** make `_collapse_duplicate_breakers` skip records carrying
`_pa04_owner_uid` (never drop synthetic taps; never drop an original tap adjacent to a
synthetic one), and have `delete_boxes` refuse artificial boxes.

---

### S7-24 · P2 (accepted-risk, documented) · SOURCE-OBSERVED — LipSync mixed-style rows convert physical breaks to literal `\n` on any edit; lone CR classified as `lf`
`core/lipsync_others.py:137-149` (`display_to_lipsync_raw` fallthrough at `:149`),
`:116-128` (`detect_newline_style`; `:122` folds lone `\r` into `lf`).

**Trigger/repro:**
    from core.lipsync_others import detect_newline_style, display_to_lipsync_raw
    raw = "a\r\nb\\nc"                                  # mixed CRLF + literal
    detect_newline_style(raw)                           # "mixed"
    display_to_lipsync_raw("a\nb\ncX", original_raw=raw, newline_style="mixed")
    # -> "a\\nb\\ncX": the row's physical CRLF became literal \n on edit

The module docstring (`:16-20`) documents the mixed→literal fallback, and the
unchanged-text guard (`:142-144`) correctly returns `original_raw` verbatim — but an
edited mixed row silently changes break convention for its untouched lines, and a
CR-only row is re-serialized as LF. **Minimal fix:** for `mixed`, preserve each
original break token positionally (map edited display lines onto the original break
sequence) instead of global replacement.

---

### S7-25 · P3/P2 (low) · SOURCE-OBSERVED — Timestamp type-coercion and display/parse asymmetry
`core/subtitle_doc.py:72-73` (`canonical_f32` accepts numeric **strings** via
`float(value)` — `"1.5"` timestamps pass strict validation);
`core/subtitle_codec.py:52-53` (`format_timecode(..., "seconds")` emits `-1.500s`)
vs `:32` (`_SEC_RE` has no sign → `parse_timecode` rejects its own output).
**Minimal fix:** reject `str` in `canonical_f32` (or gate it to explicit parse paths);
either clamp negatives in `seconds` mode or accept a leading `-` in `_SEC_RE`.

---

## 2. Lens 2 — OPERATIONAL / UX BLOCKER (BLOCK)

### S7-B1 · BLOCK · SOURCE-OBSERVED — Non-story bundles containing any TextAsset defeat the LipSync/Subtitle fallback contract
`core/bundle_io.py:284-290` (tier3 accepts *any* sole TextAsset), `:308-312`
(`from_binary` failure → generic `BundleIOError("Corrupted or invalid binary story
data")`), vs `:56-61` (`NoTextAssetBundleError` docstring: callers use the narrow
subclass to fall back to a MonoBehaviour adapter “without swallowing corrupted-story
errors”).

**Trigger:** open a `lipsyncothers_*` bundle that contains one dummy TextAsset: the
loader raises plain `BundleIOError`, not `NoTextAssetBundleError`, so a caller that
follows the documented fallback pattern never reaches the MonoBehaviour path — the
bundle is unopenable and misreported as a corrupted story. **Minimal fix:** when the
selected candidate came from tier3 and `from_binary` fails, raise a distinct
`NotAStoryBundleError(BundleIOError)` (or `NoTextAssetBundleError`) so adapters can
fall back cleanly.

### S7-B2 · BLOCK · SOURCE-OBSERVED — Pasting metadata into a script that has no metadata records is a silent no-op
`core/script_codec.py:513` (`if apply_metadata and not result.metadata.is_empty() and
doc.has_metadata()`), despite `set_metadata` being fully capable of creating the
records (`core/story_ast.py:450-473`).

**Trigger:** apply a CSIF payload with `@@!title …` to a story lacking cmd 0/1/32:
returns success, metadata silently dropped. **Minimal fix:** drop the
`doc.has_metadata()` gate (or emit a `ParseResult.warnings` entry when skipping).

### S7-B3 · BLOCK · SOURCE-OBSERVED — Typo’d `@@!` metadata headers become dialogue speakers instead of erroring
`core/script_codec.py:55` (`META_HEADER_RE` recognizes only title/subtitle/summary),
`:237-290` (unmatched `@@!…` falls into the dialogue-header branch; `sanitize_speaker`
at `:64-80` keeps `!`).

**Trigger:** `@@!titel Chapter 1` (one-letter LLM typo) parses as a dialogue block with
speaker `!titel Chapter 1`, which `apply_to_document` then injects as a real speaker
name. In an LLM-driven pipeline this silently corrupts a box instead of failing closed.
**Minimal fix:** in `_parse_csif`, reject any header starting `@@!` that does not match
`META_HEADER_RE` (`raise ValueError("unknown metadata directive")`).

### S7-B4 · BLOCK (audit/ops) · PROVEN-IN-SANDBOX (import graph) — `inject_workflow.py` is not executable from the pinned set
`core/inject_workflow.py` imports `core.story_files` (verified by executed import-graph
extraction), which is outside the 18 pinned files. Headless reproduction of any
inject-workflow behavior (including its rollback semantics) is impossible without
pinning that module. **Minimal fix (process):** add `core/story_files.py` to the
ai-slices pin set for Segment 7 follow-up.

### S7-B5 · BLOCK (contract) · SOURCE-OBSERVED — Non-reentrant global save slot blocks nested/batched save workflows
`core/bundle_io.py:64-80` (`acquire_save_slot` raises if `_is_saving`),
`:395-398` (`save_bundle_story` takes the same guard), `core/monobehaviour_io.py:299`
(`save_monobehaviour_typetree` acquires it too).

**Trigger:** any workflow that holds `acquire_save_slot()` around a batch and then
calls `save_monobehaviour_typetree` (e.g., a future “save all open documents”
orchestrator) gets `BundleIOError("A bundle save operation is already in progress")`
on its first inner save. The guard is correct for concurrency but undocumented as
non-reentrant at the call sites. **Minimal fix:** document “do not nest”, or make the
guard reentrant per-thread with a depth counter.

---

## 3. Lens 3 — OVERENGINEERING / BLOAT (OVERENG)

### S7-O1 · OVERENG · SOURCE-OBSERVED — Two near-duplicate verified-save pipelines diverging in details
`core/bundle_io.py:377-552` vs `core/monobehaviour_io.py:270-444`: ~150 lines of the
same preflight→tmp→reopen→verify→backup→replace logic duplicated with subtly different
tmp naming (`id(doc)` vs uuid4), target keying (path_id/name vs `_obj_key`), and
rollback (attr-restore vs raw-bytes restore). The divergences are exactly where S7-17/
S7-18/S7-19 live. **Fix:** extract one parametrized `_verified_atomic_repack` core.

### S7-O2 · OVERENG · SOURCE-OBSERVED — Per-record O(N) ambiguity check + dead locals
`core/story_ast.py:239` (`list(_CMD_MAP.values()).count(self.cmd_name) == 1` rebuilt for
every record on every v2 export — precompute a `frozenset` of unique names once);
`:556` (`target_uid` assigned, never used in `set_box_kind`).

### S7-O3 · OVERENG · SOURCE-OBSERVED — Quadratic re-measurement inside the wrap loop
`core/word_wrap.py:258` (rejoins the entire remaining measured string each iteration)
and `:263-273` (binary search whose probes each re-join prefix strings). A single
prefix-width array computed once per line gives O(n) with simpler code. Harmless at
dialogue lengths, but it is complexity without payoff.

### S7-O4 · OVERENG · SOURCE-OBSERVED — 614-line SHA-keyed registry machinery for an EXPERIMENTAL feature
`core/continuation_box.py` (whole module; registry save/restore ≈L380-614): exact
descriptor hashing, breaker-ownership transfer, 500-entry LRU registry, and fail-closed
restore for a feature tagged EXPERIMENTAL (PA-04). The fail-closed design is sound, but
the cross-module ownership protocol is already leaky (S7-23) — the invariant surface
exceeds what the experimental feature warrants. **Fix:** until PA-04 graduates, store
synthetic ownership in one authoritative structure inside `StoryDocument` rather than
duck-typed attributes + an external JSON registry.

### S7-O5 · OVERENG · SOURCE-OBSERVED — Duck-typed polymorphism probes in the apply path
`core/script_codec.py:495-509` (`callable(getattr(doc, …))` probes for
`snapshot_state`/`restore_state`/`supports_*`): stringly-typed capability discovery
across document kinds instead of a small shared protocol/base class; the fallback
rollback path also assumes `_rebuild_boxes` exists on any non-snapshot doc (`:630`),
which is an undocumented coupling. **Fix:** define a `SupportsAtomicApply` protocol.

---

## 4. Coverage Matrix & Limitations (honest accounting)

| Module | Byte-exact fetch | Numbered full read | Dynamic probe |
|---|---|---|---|
| story_ast.py (3 slices) | ✅ | ✅ L1-1193 | ❌ quota |
| script_codec.py | ✅ | ✅ L1-631 | ❌ |
| ngui_tags.py | ✅ | ✅ L1-167 | ❌ |
| word_wrap.py | ✅ | ✅ L1-516 | ❌ |
| subtitle_doc.py (2 slices) | ✅ | ✅ L1-702 | ❌ |
| subtitle_codec.py | ✅ | ✅ L1-370 | ❌ |
| subtitle_io.py | ✅ | ✅ L1-300 | ❌ |
| bundle_io.py | ✅ | ✅ L1-552 | ❌ |
| monobehaviour_io.py | ✅ | ✅ L1-457 | ❌ |
| lipsync_others.py (2 slices) | ✅ | ⚠️ L1-200 only | ❌ |
| text_encoding.py | ✅ | ⚠️ full content, ≈ lines | ❌ |
| continuation_box.py | ✅ | ⚠️ full content, ≈ lines | ❌ |
| undo_journal.py | ✅ | ❌ not read before quota | ❌ |
| inject_workflow.py | ✅ | ❌ not read before quota (+ S7-B4 boundary) | ❌ |

**Consequences:** (1) all repros above are derived from exact source semantics and are
runnable, but were not executed here — treat them as high-confidence hypotheses pending
one CI run; (2) `undo_journal.py`, `inject_workflow.py`, and `lipsync_others.py`
L201-710 are **unaudited**; no absence-of-bugs claim is made for them; (3) the requested
fuzz campaigns (binary/v2 round-trip fuzzing, tombstone/voice-span mutation fuzzing,
float32 edge fuzzing, CSIF escape fuzzing) should be run exactly as scripted in the
repros before Feature Freeze sign-off.

---

## 5. Adversarial Checks That Passed (SOURCE-OBSERVED, no finding)

- `story_ast.set_box_kind` invalid-kind path: breaker insertion conditions
  (`:579`, `:600`) can never match an invalid `new_kind`, so the `ValueError` at `:635`
  fires **before** any mutation — checked specifically for partial-failure rollback.
- `inject_box` validates `seg_texts` length before any mutation (`:664-668`, DEC-17/CQ-01
  honored); ownership check precedes writes (`:670-674`).
- `from_binary` truncation/overrun errors carry exact offsets (`:1077-1099`); `_invert3`
  + strict base64 (`validate=True`) cannot corrupt legitimately encoded args (inverted
  bytes can never collide with the whitespace-cleanup class).
- v2 escaping round-trips for `\e`, `\s`/`\S`, category collisions (`\Sound`), literal
  `\e`/`\u2028` text, and `\b64:` prefix were traced character-by-character and are
  symmetric (`:144-220`, `:1140-1185`) — the only gaps are S7-09/S7-10.
- `subtitle_doc.shift_timings` stages all rows before applying (`:453-471`) — atomic;
  `apply_translation_slots` validates fully before mutating (`:639-665`);
  `set_row_timing` rejects negatives while `restore_row_timing` preserves CDN negatives
  (`:381-395`) — contract-consistent.
- `subtitle_io.verify_subtitle_typetree` compares exact float32 **bit patterns**
  (`:119-137`) and all extra fields; `mark_saved_baseline` runs only after a verified
  save (`:283`).
- Both save pipelines never `os.replace` before full reopen verification (object count,
  non-target raw-byte hashes, target identity); `replace_file_with_retry` re-raises
  concurrent-modification immediately and bounds Windows retries (`bundle_io.py:106-130`).
- `text_encoding.split_lines_preserve_eol` is correct: ASCII-only EOLs, no spurious
  trailing `("", "")`, `[]` for empty input (≈L39-53).
- `continuation_box.restore_artificial_box_tags` is genuinely fail-closed (exact SHA +
  100% descriptor + breaker-index match before tagging).

**Bottom line:** 3×P1 silent-corruption paths (S7-01/02/03), 1×P2 round-trip crash
(S7-04), confirmed DEF-01/02 mechanics firing on unedited saves (S7-05), and 2 workflow
blockers (S7-B1/B3) warrant fixes before Feature Freeze; `undo_journal.py` /
`inject_workflow.py` / lipsync L201-710 remain **unaudited** and must be covered in a
follow-up segment with the dynamic probes actually executed.