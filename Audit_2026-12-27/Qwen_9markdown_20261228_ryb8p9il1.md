# SEGMENT 9 — BLIND ADVERSARIAL AUDIT REPORT
## `ImaterialC/Misora-Editor` @ `v1.5.9` (`main@24380f09`, `ai-slices@3af4fae6afbffd86d6be7cc1605fe9594890e502`)
### Auditor: independent senior code auditor · Segment 9 · Target: `misora.py` (18,630 lines, 37 Riri slices)

---

## 0. PROVENANCE & METHOD — `PROVEN-IN-SANDBOX`

- Pinned `index.md` fetched first and used as the slice map (confirmed slices 23, 27, 28, 29, 32, 33, 34 as additional high-risk spans for external-conflict, replace-all continuation, undo restore, `_apply_delta`, MTL translate/poll, glossary atomic apply).
- `raw.githubusercontent.com` egress timed out from the sandbox; all 37 slices were instead fetched byte-exact via the GitHub Contents API at the **same pinned ref** `3af4fae6afbffd86d6be7cc1605fe9594890e502` (no Google Drive, no unpinned source).
- **Integrity proof (executed in sandbox):** concatenating slices 01→37 yields exactly **18,630 lines**; `sha256(LF-normalized)` = `96af4803ffc8…`, **matching the pinned index header `sha256-lf:96af4803ffc8`**; `ast.parse()` of the reassembled file **succeeds** (90 top-level nodes). All line citations below are original `misora.py` lines (`orig_line = slice_start + local_line − 1`, per index rule), verified against slice boundary arithmetic.
- AST analyses executed: duplicate/shadowed def scan (module + class scopes), `self.X =` attribute-shadows-method scan, local-function redefinition scan, broad-silent-exception census. Behavioral findings were read line-by-line from the pinned slices and are labeled `SOURCE-OBSERVED` (Tk runtime not executed).
- Deep-read spans: 03–04 (teardown/prefs/exit/MeCab poll), 20 (edit flush), 21–29 (save/reload/conflict/replace/undo), 33–34 (MTL poll/glossary), plus targeted cross-references in 01–02.

---

## 1. LENS 1 — BUG / DATA CORRUPTION / CRASH (`P0`/`P1`/`P2`)

### SEG9-01 · `P1` · `SOURCE-OBSERVED` — MTL poll re-fetches injected box **by index**, not UID; no per-message isolation → undo-journal corruption / callback crash
**Cites:** `misora.py:15963`, `misora.py:15973`, `misora.py:15976-15989`, `misora.py:15990`
**Evidence (pinned slice 33):**
    15963|  self.current_doc.inject_box(found_idx, old_speaker, result)
    15973|  new_box = self.current_doc.boxes[found_idx]
    15974|  new_segs = [s.text for s in new_box.segs]
The same file documents that `inject_box` rebuilds the box list and can change its length:
    9678|  # inject_box rebuilds even for typing. ...
    9683|  and len(previous_boxes) == len(updated)
and both replace paths deliberately re-resolve **by UID after injection** (`misora.py:12757-12760`, `misora.py:12617-12620`). The MTL path does not. If `result` contains newline/segment-splitting content (common MTL output), `boxes[found_idx]` is a **different box** (wrong `new_seg_texts` recorded into `BoxEditDelta` at 15987 → undo/redo restores wrong segment boundaries) or raises `IndexError`. There is **no per-message `try/except`** inside the `while True` drain (15894–16028): an exception at 15973 escapes to the Tk callback layer **after the doc was already mutated at 15963 but before `undo_journal.record` at 15976** — a direct violation of the file's own "mutate-before-undo" rule (S07/BUG-13, cited at 15957). `_modified_boxes.add(found_idx)` (15990) then tracks a stale index.
**Minimal fix:** after 15963, re-resolve `new_box = next((b for b in self.current_doc.boxes if _get_box_uid(b) == b_uid), None)`; if `None`, log + skip delta recording; wrap each message iteration in `try/except Exception: self.logger.exception(...)` so one poison result cannot abort the drain or leave an unjournaled mutation.

### SEG9-02 · `P2` · `SOURCE-OBSERVED` — `on_replace_all`: fixed `range(len(...))` snapshot + UID-collision fallback in post-inject re-resolution
**Cites:** `misora.py:12731`, `misora.py:12757-12760`, `misora.py:12793`, `misora.py:564-573`
**Evidence:**
    12731|  for idx in range(len(self.current_doc.boxes)):
    12757|  updated_box = next(
    12758|      (b for b in self.current_doc.boxes if _get_box_uid(b) == box_uid),
    12759|      self.current_doc.boxes[idx],
    12760|  )
Two conditional hazards: (a) the loop bound is frozen while `_replace_box_preserving_segments` injects (`misora.py:12467`, `12502`) and inject can rebuild/resize the list (in-file evidence 9678–9685); a regex replacement template containing `\n` can change box count mid-loop → subsequent `idx` values address shifted boxes, and `_modified_boxes.add(idx)` (12793) records wrong indices. (b) `_get_box_uid` legitimately returns `None` (no uid/segs) or `0` (uid==0, no segs) per 564–573; when `box_uid` is `None`/`0`, `next(...)` matches the **first** box with an equal `None`/`0` UID — potentially a *different* artificial box — so `new_tx` (12761) and the `BoxEditDelta` (12767–12779) describe the wrong box. Same pattern at `misora.py:12617-12620` and `misora.py:9690`.
**Minimal fix:** iterate a pre-collected list of target UIDs (or re-check `idx < len(boxes)` each pass); in the `next()` predicate require `box_uid is not None and box_uid != 0` before UID matching, else fall back to `boxes[idx]` directly.

### SEG9-03 · `P2` · `SOURCE-OBSERVED` — MTL sequence watermark committed **before** injection succeeds → failed applies poison supersession guard
**Cites:** `misora.py:15955`, `misora.py:15963-15972`, `misora.py:15950-15954`
**Evidence:**
    15955|  self._latest_applied_mtl_seq[b_uid] = req_seq
    15963|  self.current_doc.inject_box(found_idx, old_speaker, result)
    15964|  except Exception as exc: ... continue
If `inject_box` raises, the handler `continue`s (15972) but the watermark already claims `req_seq` was applied. Any redelivery/retry at the same sequence is then discarded at 15952 (`req_seq < latest_seq` is false only for strictly newer seqs; equal-seq redelivery passes, but any older legitimate retry for that UID is permanently blocked) even though **nothing was applied**.
**Minimal fix:** move line 15955 to after successful `inject_box` + `undo_journal.record` (after 15989).

### SEG9-04 · `P2` · `SOURCE-OBSERVED` — Pre-save widget flush injects speaker/text edits **without undo records** in 3 of 4 branches
**Cites:** `misora.py:11368-11369`, `misora.py:11379-11380`, `misora.py:11390-11391`
**Evidence (`_sync_active_doc_from_widgets`, called from `on_save` at 11883):**
    11368|  if new_sp != box.speaker:
    11369|      self.current_doc.inject_box(self.current_box_idx, new_sp, box.clean_text)
No `undo_journal.record` in the compiled-preview (11360–11369) or continuous (11370–11380) branches; the single-box branch (11381–11399) records modified-tracking but also no undo delta. Contrast the keystroke path which does record (`misora.py:9696-9708`). A speaker edit committed only via the pre-save flush is **persisted to disk but not undoable** (Ctrl+Z after save reverts to a state that skips the speaker change). Additionally 11393 calls `_track_modified_box_uid(idx)` and 11394–11399 then manually re-adds the same UID — redundant double-tracking.
**Minimal fix:** record a `BoxEditDelta(source="flush")` for each inject in this method (or route all branches through `_commit_speaker_edit`); delete the redundant 11394–11399 block.

### SEG9-05 · `P2` (conditional, LOW confidence) · `SOURCE-OBSERVED` — Compiled-preview guard starves the plain-text cache used by Save and Replace-Next
**Cites:** `misora.py:9646-9647`, `misora.py:11855-11859`, `misora.py:12660-12675`
**Evidence:** `_on_dialogue_edited` returns `False` unconditionally when `var_preview_compiled.get()` (9646–9647) — *before* the plain-text cache-update branch (9723–9747). `on_save` in compiled mode writes the cache, not the widget:
    11858|  else:
    11859|      content = self._plain_text_content
and `on_replace_next`'s plain-text branch reads `_plain_text_content` (12661) without any flush, then overwrites it (12675). **If** the plain-text widget remains editable while compiled preview is active, keystrokes never reach the cache → Save persists stale content and Replace-Next computes/records deltas against stale text (silent edit loss). Precondition (editability in compiled mode for plain-text docs) was not verifiable within this segment's slices.
**Minimal fix:** in `on_save`/`on_replace_next` plain-text paths, read the live widget (`txt_dialogue`/`txt_continuous`) as the source of truth, or make the 9646 guard not short-circuit the plain-text (`current_doc is None`) case.

### SEG9-06 · `P2` · `SOURCE-OBSERVED` — Silent broad excepts on view-sync / render-callback data paths
**Cites:** `misora.py:9712-9715`, `misora.py:2097-2100`
**Evidence:**
    9712|  try:
    9713|      self._update_raw_view()
    9714|  except Exception:
    9715|      pass
Raw/v2 view desyncs from the doc with zero logging; a later raw-view edit can overwrite newer state.
    2097|  try:
    2098|      callback(result)
    2099|  except Exception:
    2100|      pass
Every MeCab render callback failure (furigana application) vanishes without log or toast — while the *error-result* path right above (2081–2094) is carefully surfaced. Asymmetric observability on the same pipeline.
**Minimal fix:** replace both `pass` bodies with `self.logger.warning(...)` (guarded by `getattr(self, "logger", None)`), keeping the non-fatal semantics.

### SEG9-07 · `P2` · `SOURCE-OBSERVED` — MTL **error** results silently dropped when superseded
**Cites:** `misora.py:16012-16016`, `misora.py:16017-16020`
**Evidence:**
    16012|  if (req_seq != self._mtl_request_seq
    16013|          or req_seq < min_seq ...):
    16016|      continue
If request A fails after request B was issued, A's failure is discarded with no log/toast (the logging at 16018 is inside the guarded branch). The user can wait indefinitely for a translation that already failed. Success-path discards *are* logged (15913, 15927, 15941) — error-path discards are not.
**Minimal fix:** `self.logger.info("MTL", f"Superseded error for seq {req_seq}: {err_str}")` before `continue`.

### SEG9-08 · `P2` · `SOURCE-OBSERVED` — `on_save` "withholding speculative XUAT sync" warning contradicts actual behavior
**Cites:** `misora.py:11887-11889`, `misora.py:12001-12004`
**Evidence:** `uncertain` (no ADV baseline + `_adv_outstanding`) logs `"Saved comparison unavailable. Withholding speculative XUAT sync."` (11889), but the withhold at 12001 only triggers when there are **also** no modified boxes/pending UIDs; with modified boxes present, sync proceeds at 12004+ despite the warning. Log integrity issue for an audit-sensitive safety claim (and the "uncertain" safety intent is not actually enforced for modified boxes).
**Minimal fix:** move the warning inside the 12001 branch, or reword to "comparison unavailable; syncing only explicitly modified boxes".

### SEG9-09 · `P2` (conditional, LOW confidence) · `SOURCE-OBSERVED` — DEC-18/DEC-21 guards fully bypassed when active doc is unregistered
**Cites:** `misora.py:11833-11849`, `misora.py:11260-11262`, `misora.py:11321-11322`
**Evidence:** `doc_key = matched_k if matched_k is not None else cur_p` (11834); if the path is absent from `open_documents`, `active_entry is None`, and both guards short-circuit to "proceed":
    11261|  if not isinstance(stored, FileFingerprint):
    11262|      return True, None
    11321|  if not isinstance(entry, dict) or not entry.get("stale_disk_diverged", False):
    11322|      return True, False
→ bundle written with `expected_source_sha256=None` (11907), i.e., no external-conflict preflight. Normal `open_file` registration makes this rare; any path that sets `current_file_path` without registering (workspace/drop flows) reaches it. `_refresh_entry_source_fingerprint(active_entry=None, …)` at 11928 also relies on unverified None-tolerance.
**Minimal fix:** if `active_entry is None` for a bundle, compute a live fingerprint preflight instead of returning `(True, None)`.

**No `P0` claimed:** no unconditional, sandbox-executed data-destruction path was established in this segment.

---

## 2. LENS 2 — OPERATIONAL / UX BLOCKER (`BLOCK`)

### SEG9-B1 · `BLOCK` · `SOURCE-OBSERVED` — Stale-disk "Yes: Reload" branch: silent abort, and a potential prompt loop when reload keeps failing
**Cites:** `misora.py:11335-11346`, `misora.py:11342-11343`, `misora.py:11839-11840`
**Evidence:**
    11338|  self.open_file(file_path, reload_from_disk=True)
    11342|  if reloaded_entry is not entry or reloaded_entry.get("doc") is not old_doc:
    11343|      reloaded_entry["stale_disk_diverged"] = False
    11346|  return False, False
The user answers "Yes: Reload from Disk"; the save command then returns `False` with **no status line, toast, or dialog** (on_save exits at 11839–11840). Worse, the flag is cleared **only if** reload demonstrably replaced the entry/doc; the flag exists precisely because a prior reload failed ("reloading its in-memory cache failed", 11326). If reload fails again the same way, every Save re-opens the identical 3-way dialog — the only escapes are "No: Overwrite Disk with Stale Memory" (destroys external changes) or Cancel.
**Minimal fix:** after the reload branch, set an explicit status ("Reloaded from disk — press Save again to persist") and, when the 11342 identity check fails, surface an error dialog stating reload failed and the flag remains armed.

### SEG9-B2 · `BLOCK` · `SOURCE-OBSERVED` — Window close silently aborts on widget-flush failure (log-only)
**Cites:** `misora.py:1361-1364`
**Evidence:**
    1361|  if not self._flush_active_widget():
    1362|      if getattr(self, "logger", None):
    1363|          self.logger.warning(... "Exit aborted: failed to flush active editor widget.")
    1364|      return
Clicking ✕ / Ctrl+Q (`misora.py:5051`) appears to do nothing; the explanation exists only in the log file. Every other abort path in this handler is either a user dialog (1376–1385) or a status warning (1405–1416).
**Minimal fix:** add `self.set_status("Exit aborted: could not commit active editor widget.", is_error=True)` (or a `messagebox.showwarning`) before `return`.

---

## 3. LENS 3 — OVERENGINEERING / BLOAT (`OVERENG`)

### SEG9-O1 · `OVERENG` · `PROVEN-IN-SANDBOX` — Systemic scale & silent-failure census
- Reassembled module: **18,630 lines / 865.7 KB**; `MisoraApp` spans **L653–18579** with **321 methods** (AST-counted) in one class.
- AST census: **146** broad `except Exception` handlers whose entire body is `pass` / `continue` / bare `return` (full line list obtained; highest-risk instances: 9714, 2099, 13914, 14370, 15293/15299/15313, 16130/16136, 12781-chain). This is a *policy*, not isolated lapses; it converts every unexpected defect into invisible behavior (see SEG9-06).
- **Fix:** introduce one `_swallow(exc, ctx)` helper that logs at DEBUG/WARNING; mechanically replace the 146 sites; keep semantics identical.

### SEG9-O2 · `OVERENG` · `SOURCE-OBSERVED` — Two near-duplicate save pipelines with helper drift
**Cites:** `misora.py:11819-12080` (`on_save`, 262 lines) vs `misora.py:12139-12335` (`_save_document_entry`, 197 lines)
The backup→guard→atomic-write→registry→checkpoint→`mark_saved`→XUAT sequence is implemented twice with subtle divergence: v2 text uses `write_atomic_utf8` at **11971** but `write_atomic_encoded` at **12261** for the identical payload type; the artificial-box registry block is copy-pasted **4×** (11934–11947, 11975–11988, 12224–12237, 12265–12278); the `restore_stale_on_fail → entry["stale_disk_diverged"]=True` boilerplate appears **8×** (11861, 11894, 11913, 11917, 11961, 12076, 12180…12330). Drift between twins is exactly how SEG9-04-class asymmetries breed.
**Fix:** extract `_persist_doc(entry, path, *, expected_sha, restore_flag)` used by both; keep `on_save` as UI wrapper.

### SEG9-O3 · `OVERENG` · `SOURCE-OBSERVED` — Tautological guards + three competing attribute-access idioms
**Cites:** `misora.py:1503`, `1510`, `1511`, `1519`, `1526`, `1533`, `15905`, `15907`, `15950`, `16005`, `16007`, `16011`, `16025`
`vars(self).get(x) if hasattr(self, "__dict__") else None` — `hasattr(self, "__dict__")` is always true for this object; the guard is dead weight repeated ≥13×. Meanwhile the file maintains three idioms for the same job: raw `getattr(self, …)`, `vars(self).get(…)`, and the purpose-built `_safe_host_attr` (`misora.py:576-588`, used e.g. at 16066). On Python 3.12 the `tk.Misc.__getattr__` `'tk'` guard makes raw `getattr` with default safe in the windows I examined, so this is consistency/bloat, not a provable crash.
**Fix:** standardize on `_safe_host_attr` (or plain `getattr` with default) and delete the `__dict__` guards.

### SEG9-O4 · `OVERENG` · `SOURCE-OBSERVED` — Teardown complexity & cosmetic padding
**Cites:** `misora.py:1438-1673` (236-line teardown), `misora.py:1617-1647` (`inspect.signature` duck-typing of arbitrary children's `_on_close`), `misora.py:1757-1771` (manual `tk=None`/`master=None` cycle-breaking on dead widgets), padding runs `misora.py:12352-12360`, `misora.py:12417-12429`.
Signature introspection to decide how to close child windows is fragile (a child adding an unrelated `interactive` param changes teardown behavior); the null-everything sweep converts post-destroy programming errors from `TclError` into `AttributeError: 'NoneType'`, complicating diagnosis. Idempotency guard (1440–1442) and bounded thread join (1589, `timeout=1.0`) are correct and should be kept.
**Fix:** define a `Closeable` protocol (`close(interactive=False)`) for owned dialogs; drop `inspect`; strip blank-line padding.

### SEG9-O5 · `OVERENG` · `SOURCE-OBSERVED` — Triplicated replace/edit commit boilerplate
**Cites:** `misora.py:12617-12646` vs `misora.py:12757-12798` vs `misora.py:9688-9721`
UID re-resolution → `BoxEditDelta` construction → `_modified_boxes.add` → `_track_modified_box_uid` → dirty/refresh is hand-rolled three times (and a fourth, divergent time in the MTL poll, 15973–15994 — the direct cause of SEG9-01).
**Fix:** one `_commit_box_edit(doc, idx, old, new, source)` helper used by all four sites.

---

## 4. CHECKED-AND-CLEAN (negative results, `PROVEN-IN-SANDBOX` unless noted)

- **Duplicate/shadowed helpers:** AST scan found only `dialogue_font_family` (2451/2456) and `dialogue_font_size` (2461/2466) — both legitimate `@property`/`@setter` pairs (verified decorators at 2450/2455/2460/2465). **Zero** true shadowed defs, **zero** `self.X =` assignments shadowing any of the 321 methods, **zero** local function redefinitions.
- **`on_save` ↔ `_save_document_entry` mutual recursion** (11829→12145 vs 12143–12145→`on_save`): conditions on `subtitle_session` are exact complements; no re-entrant flip between the two checks → no infinite recursion. `SOURCE-OBSERVED`.
- **Save fail-closed ordering:** backups (`shutil.copy2`, 11864–11866/11897–11899/11964–11966) precede writes inside the guarded try; failure aborts with dialog (12075–12080). XUAT secondary failure retaining `_modified_boxes` while returning `True` is **documented S2 contract** (11822–11823), not a bug.
- **Teardown `glossary_store.clear_all()`** (1533–1538): store is a `GlossarySessionStore` constructed in-memory at 746; judged session-scoped (non-destructive) — core semantics flagged in §5.
- **Prefs atomicity:** serialize-before-write (2247–2253), `os.replace`, DPAPI failure aborts without truncation (2258+); CLI-owned `story_workflow` section re-read/merged (2146–2161). Sound.

## 5. RESIDUAL RISKS / VERIFICATION GAPS (hand-off to adjacent segments)

1. `core` `inject_box` box-count/UID semantics (outside `misora.py`) — decides whether SEG9-01/02 trigger in practice; in-file evidence (9678–9685) strongly suggests rebuild/resize is possible.
2. `open_file(..., reload_from_disk=True)` dirty-prompt for **non-subtitle** docs: `on_reload` (12337–12346) delegates without its own prompt; verify in slice 12.
3. `_save_bundle_for_doc(expected_source_sha256=…)` write-time re-hash behavior (slice 12) — determines whether the mtime/size fast-path at 11281 can be spoofed past DEC-18.
4. `undo_journal` per-keystroke coalescing (core): `_on_dialogue_edited` records a delta on **every keystroke** (9640–9708); if the journal does not coalesce, Ctrl+Z granularity is a UX blocker.
5. `GlossarySessionStore.clear_all()` persistence semantics (core) — confirm session-only before dismissing 1536.

## 6. SUMMARY

| ID | Lens | Severity | Label | Anchor |
|---|---|---|---|---|
| SEG9-01 | BUG | P1 | SOURCE-OBSERVED | misora.py:15973 |
| SEG9-02 | BUG | P2 | SOURCE-OBSERVED | misora.py:12731, 12757 |
| SEG9-03 | BUG | P2 | SOURCE-OBSERVED | misora.py:15955 |
| SEG9-04 | BUG | P2 | SOURCE-OBSERVED | misora.py:11368-11391 |
| SEG9-05 | BUG | P2 (cond.) | SOURCE-OBSERVED | misora.py:9646, 11859 |
| SEG9-06 | BUG | P2 | SOURCE-OBSERVED | misora.py:9714, 2099 |
| SEG9-07 | BUG | P2 | SOURCE-OBSERVED | misora.py:16012 |
| SEG9-08 | BUG | P2 | SOURCE-OBSERVED | misora.py:11889 |
| SEG9-09 | BUG | P2 (cond.) | SOURCE-OBSERVED | misora.py:11834 |
| SEG9-B1 | UX | BLOCK | SOURCE-OBSERVED | misora.py:11335-11346 |
| SEG9-B2 | UX | BLOCK | SOURCE-OBSERVED | misora.py:1361-1364 |
| SEG9-O1 | BLOAT | OVERENG | PROVEN-IN-SANDBOX | 146 silent excepts / 321 methods |
| SEG9-O2 | BLOAT | OVERENG | SOURCE-OBSERVED | misora.py:11819 vs 12139 |
| SEG9-O3 | BLOAT | OVERENG | SOURCE-OBSERVED | misora.py:1503 et al. |
| SEG9-O4 | BLOAT | OVERENG | SOURCE-OBSERVED | misora.py:1438-1673 |
| SEG9-O5 | BLOAT | OVERENG | SOURCE-OBSERVED | misora.py:12617/12757/9688 |

**Integrity attestation:** all citations resolve against the byte-verified reassembly of pinned `ai-slices@3af4fae6` (sha256-lf `96af4803ffc8`, 18,630 lines, AST-valid) — `PROVEN-IN-SANDBOX`.