# Source Audit — 2026-12-05

**Repository:** [ImaterialC/Misora-Editor](https://github.com/ImaterialC/Misora-Editor)  
**Audited baseline:** `main@638cf0f749b466eccd547e25359cd5a36308642b`  
**Audit type:** static source review; focused review candidates, not a full security assessment  
**Status:** findings are source-observed. Runtime reproductions have not been executed in this audit session.

## Executive summary

This audit currently records six source-level review candidates across persistence, credential transport, and XUAT cleanup:

1. **Bundle save conflict detection:** the expected SHA-256 is checked before repacking, but the final pre-replace gate compares only file size and modification time. A same-size external rewrite that restores the original timestamp during the repack window can evade that final gate.
2. **LLM API-key transport:** the configurable OpenAI-compatible endpoint accepts plain HTTP. When an API key is configured, the client attaches it as a Bearer Authorization header without rejecting or warning about a non-loopback HTTP destination. That transmits the credential without TLS.
3. **XUAT cleanup stale-preview race:** fingerprint verification is followed by a second read whose bytes are not bound to the preview digest before stale line numbers are applied.
4. **XUAT cleanup rollback ownership:** the exception handler may restore stale pre-operation bytes over an independent concurrent edit.
5. **Concurrent XUAT archive updates:** independent read-modify-replace writers can lose each other's appended archive sections.
6. **Atomic text-write permissions:** replacing an existing file with a newly created temporary file can reset POSIX permission bits to the current umask-derived mode.

These are recorded as source-level findings, not as runtime-confirmed incidents. The second finding is configuration-dependent. The first is a narrow race requiring control of filesystem timestamps, but it affects a data-integrity boundary and deserves an explicit design decision.

No production code, tests, version values, or active issue ledgers are changed by this PR. It is intentionally documentation-only so independent reviewers can validate or reject the findings before implementation is proposed.

---

## AUDIT-001 — Bundle save can miss a same-size, timestamp-restored external rewrite

| Field | Assessment |
|---|---|
| Area | Bundle persistence / data integrity |
| Priority proposal | P2 candidate — confirm practical reachability and backup behavior |
| Evidence | `SOURCE-OBSERVED` |
| Runtime reproduction | `NEEDS-REPRO` |
| Review state | `DESIGN-REVIEW` |

### Source path

- [Pre-save SHA-256 check](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/core/bundle_io.py#L313-L338): `save_bundle_story()` computes a fresh `FileFingerprint` and validates `expected_source_sha256` before UnityPy repacking.
- [Final pre-replace check](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/core/bundle_io.py#L437-L448): immediately before `os.replace()`, the implementation compares only `(st_mtime_ns, st_size)` with the values captured during preflight.
- [Existing regression coverage](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/tests/test_stab_w1_11_bundle_external_fingerprint.py#L281-L337): `test_02_layer2_save_bundle_story_expected_sha256` verifies a hash mismatch that exists **before** save starts, plus the matching-hash success path. It does not exercise an external rewrite after preflight and during repacking.
- [Binding decision](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/docs/project/DECISIONS.md#L25): DEC-18 explicitly retains the `(mtime_ns, size)` intra-save check. This audit therefore requests review of that accepted residual, not an unapproved change to the decision.

### Why this may be a defect

When `expected_source_sha256` is supplied, the source content is authenticated at the beginning of the save. However, the computed SHA-256 is discarded for the final commit gate; only mtime and size are retained.

A concurrent process can, in principle:

1. Let the initial hash check observe the expected original bundle.
2. Replace the source with different bytes of exactly the same length while UnityPy repacking is in progress.
3. Restore the original `mtime_ns` (for example, with a metadata-preserving sync tool or an explicit `utime` operation).
4. Allow the save to reach the final guard.

The current final guard sees the original `(mtime_ns, size)` pair and can proceed to `os.replace()`, replacing the concurrent writer's bytes without raising the external-modification conflict. A backup may preserve a prior version depending on the caller and the exact timing, but it is not a substitute for detecting the conflict and asking the user.

This is a deliberately narrow race: an ordinary external rewrite that changes size or timestamp is detected. The concern is that a content-integrity decision is ultimately gated by metadata that can remain unchanged while bytes differ.

### Reproduction proposal (not executed here)

Add a deterministic synthetic test using the existing fake UnityPy factory in `test_stab_w1_11_bundle_external_fingerprint.py`:

- Create an original bundle and capture its expected SHA-256 and `stat().st_mtime_ns`.
- Configure the fake `env.file.save()` callback to rewrite the original bundle with different bytes of the same length after the pre-save hash check, then restore the original mtime using `os.utime(..., ns=(atime_ns, original_mtime_ns))`.
- Return valid packed bytes so the normal temp-file verification succeeds.
- Assert that the save refuses to replace the externally modified source, preserves the external bytes, cleans its temporary file, and resets `bundle_io._is_saving`.

The expected failure against current code is that the final metadata-only check does not notice the content change and `os.replace()` can proceed. That expectation must be verified by executing the test before calling this a reproduced bug.

### Reviewer questions

1. Does the synthetic same-size + restored-mtime race reproduce against this exact baseline?
2. Is this threat model relevant for supported Windows workflows (cloud sync, external tools, backup/restore agents), or is DEC-18's documented limitation an accepted trade-off?
3. Should the final gate re-hash the source immediately before replacement, or should the implementation use an OS-level coordination/locking strategy? A final hash narrows the race but does not, by itself, eliminate the final hash-to-replace window.
4. Does the backup path and its timing meaningfully mitigate the risk for all production call sites?

**Do not change DEC-18 or bundle-save behavior solely on this audit note.** Resolve the design question first and preserve DEC-21 precedence.

---

## AUDIT-002 — Configured LLM API keys can be sent to non-loopback HTTP endpoints

| Field | Assessment |
|---|---|
| Area | Credential confidentiality / outbound transport |
| Priority proposal | P2 candidate — configuration-dependent credential exposure |
| Evidence | `SOURCE-OBSERVED` |
| Runtime reproduction | `NOT REQUIRED TO ESTABLISH HEADER CONSTRUCTION; transport test still recommended` |
| Review state | `REVIEW REQUIRED` |

### Source path

- [LLM defaults and settings serialization](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/core/mtl_engine.py#L68-L107): `MTLConfig.llm_base_url` defaults to loopback HTTP, and the endpoint/API key are retained as independent settings.
- [Endpoint configuration UI](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/ui/dialogs/mtl.py#L225-L246): the user can enter a Base URL and an optional API key; the UI does not communicate a TLS requirement or HTTP credential warning in this section.
- [Draft configuration](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/ui/dialogs/mtl.py#L308-L327): the entered URL and key are copied directly into `MTLConfig`.
- [Request construction](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/core/mtl_engine.py#L306-L332): `_translate_llm()` builds the configured URL, adds `Authorization: Bearer <key>` when the key is non-empty, and calls `urllib.request.urlopen()`.
- [Security invariant](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/docs/specs/TECHNICAL_SPEC.md#L48-L51): the project states that TLS certificate and hostname verification remain enabled and API keys must be protected.

### Why this is a security gap

The client creates a verified SSL context, but a supplied `http://` URL uses HTTP, not TLS. Passing an SSL context to `urlopen()` does not encrypt an HTTP request. Because the authorization header is added independently of the URL scheme, a configuration such as:

- Base URL: `http://<non-loopback-host>:<port>/v1`
- API key: non-empty

sends the Bearer credential over plaintext HTTP. Anyone able to observe that network path can read the credential. The user must configure such a URL, so this is a configuration-dependent exposure rather than an unauthenticated remote trigger.

Plain HTTP is useful for local Ollama / LM Studio services, and the default URL is loopback. The concern is not the loopback default; it is the absence of a guard or explicit warning when the same field points to a non-loopback host while a secret is configured.

### Suggested mitigation for reviewer consideration

- Parse and validate the endpoint scheme and host before dispatch.
- Keep local loopback HTTP endpoints available for local inference.
- When a non-loopback HTTP endpoint is paired with a non-empty API key, fail closed or require an explicit, clearly explained insecure-transport override. Prefer HTTPS with normal certificate and hostname verification.
- Do not silently strip the API key and continue, since that can create confusing authentication failures.
- Apply the same validation to both translation and Test Connection paths.

### Suggested regression tests

1. HTTPS + configured key: request is allowed and carries the Bearer header.
2. Loopback HTTP + configured key: preserve the supported local inference workflow.
3. Non-loopback HTTP + configured key: reject or require an explicit opt-in before any request is sent.
4. Non-loopback HTTP without a key: behavior follows the documented policy.
5. Invalid/malformed URLs: present a clear configuration error without leaking the key into logs or the UI.

Existing `tests/test_phase5_mtl_security_preview.py::test_03_tls_verification_enforced` checks the SSL context's verification settings, but does not assert that a credential-bearing request cannot use non-TLS transport.

---

## Independent AI cross-check instructions

Please review this audit independently against the pinned commit, not against this summary alone.

For each item:

1. Re-read the cited live source and inspect all relevant call sites.
2. Try to falsify the finding. Identify assumptions that do not hold or existing protections that were missed.
3. For AUDIT-001, write and run the deterministic same-size/timestamp-restoration regression probe before accepting the race claim. Check backup timing and caller behavior.
4. For AUDIT-002, trace all configuration and Test Connection paths; determine whether non-loopback HTTP with a key is reachable and whether any existing confirmation or policy exists elsewhere.
5. Assign a severity only after considering practical preconditions and impact.
6. Return one of: `CONFIRMED`, `REJECTED`, or `NEEDS-MORE-EVIDENCE`, with exact source/test evidence and the environment used.

Do not implement broad cleanup, dead-code removal, UI redesign, or unrelated features as part of this review. If a fix is recommended, propose the smallest focused regression test and patch separately.

## Verification and limitations

- This PR changes documentation only: one dated audit note.
- No production source or test code was modified.
- No Python/Windows/Tk/UnityPy runtime test was executed in this audit session. The bundle race is a testable hypothesis awaiting reproduction; the LLM finding follows directly from request construction and HTTP scheme behavior but still merits an isolated transport test.
- No proprietary production `.unity3d` fixture was used.
- No code-version bump is made because this is documentation-only.
- The PR is intentionally a draft and must remain unmerged until independent AI review resolves the findings.


---

## AUDIT-003 — XUAT cleanup fingerprint check is not bound to the bytes used to build the edit

| Field | Assessment |
|---|---|
| Area | XUAT cleanup / stale-preview data integrity |
| Priority proposal | P2 candidate — a concurrent edit can redirect line-number-based cleanup |
| Evidence | `SOURCE-OBSERVED` |
| Runtime reproduction | `NEEDS-REPRO` |
| Review state | `REVIEW REQUIRED` |

### Source path

- [Fingerprint verification](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/core/xuat_cleanup.py#L945-L946): all targeted files are checked against the preview's SHA-256.
- [Post-verification source read and line-number application](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/core/xuat_cleanup.py#L948-L985): each source is then read again, split into physical lines, and candidate line numbers from the earlier analysis are used to choose the archive lines and remove/blank those positions.
- [Commit of modified source](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/core/xuat_cleanup.py#L1014-L1049): after archive creation, prepared bytes are written through the atomic replace helper. There is no second source fingerprint comparison binding the prepared bytes to the preview fingerprint immediately before replacement.
- [Existing stale-source test](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/tests/test_v15_s07_xuat_cleanup_archive.py#L186-L218): the regression changes the source before `execute_cleanup()` begins, so the preflight SHA-256 correctly aborts. It does not exercise a change after preflight but before the second read.

### Why this may be a defect

The SHA-256 preflight proves that a target file matched the preview at the instant `verify_source_fingerprints()` read it. It does not prove that the later `raw_bytes = ...read_bytes()` at lines 951–953 are those same bytes.

If another process changes the file after the fingerprint check but before the read, the current implementation can:

1. Accept the old preview fingerprint.
2. Read a newer file version.
3. Apply stale candidate line numbers from the old XUAT index to the new physical-line layout.
4. Archive the selected lines from the newer version at those old positions.
5. Atomically replace the source with the modified newer version.

For example, if the preview selected line 2 for removal and an external writer inserts a new header line at line 1 after preflight, the cleanup may remove the new line 2 rather than the translation entry originally selected. This can silently remove an unrelated entry while the intended translation remains.

This race does not require preserving timestamps or file sizes: the modification occurs after the one SHA-256 check, and the later read does not compare its bytes with the expected digest. A further change after the read can also be overwritten by the eventual replace; that is a separate commit-window race.

### Reproduction proposal (not executed here)

Add a deterministic regression test to `tests/test_v15_s07_xuat_cleanup_archive.py`:

- Build an XUAT file with a header and two translations; capture the XUAT index fingerprints and select the second physical line as an `AppliedXuatRecord`.
- Patch `core.xuat_cleanup.verify_source_fingerprints` with a wrapper that calls the real verifier first, then inserts a new header/comment line at the start of the source file before returning.
- Call `execute_cleanup()` with the original analysis and fingerprint map.
- Assert the implementation raises `StaleSourceError` (or another explicit stale-preview conflict) before writing the archive or modifying the source.
- Against the current source, verify whether it instead archives/removes the now-shifted line number. Keep the test deterministic; do not rely on sleeps or filesystem watcher timing.

### Reviewer questions

1. Does the deterministic interposed-write test reproduce the stale-line deletion?
2. Should the preparation read compare `hashlib.sha256(raw_bytes)` against the expected digest, or should the verified byte snapshot be passed forward and used for all preparation?
3. What additional freshness check is required immediately before `os.replace()` to avoid overwriting edits made after preparation?
4. Does the rollback path preserve a concurrent writer's data, or can it restore stale `orig_bytes` over a newer version after an error?

A minimal fix should bind the preview fingerprint to the exact byte snapshot used for candidate line selection, then add a pre-commit freshness guard. Consider rollback semantics separately: never restore stale bytes over an independently changed source without first detecting that conflict.

---

## Updated cross-check instructions

Please include AUDIT-003 in the independent review. In particular, distinguish the preflight-to-read stale-line-index race from the later read-to-replace overwrite race, and test both independently. Return `CONFIRMED`, `REJECTED`, or `NEEDS-MORE-EVIDENCE` for each audit item with exact evidence.


---

## AUDIT-004 — XUAT cleanup rollback can overwrite an independent concurrent edit

| Field | Assessment |
|---|---|
| Area | XUAT cleanup / failure recovery / data integrity |
| Priority proposal | P2-P3 candidate — conditional failure-path data loss |
| Evidence | `SOURCE-OBSERVED` |
| Runtime reproduction | `NEEDS-REPRO` |
| Review state | `REVIEW REQUIRED` |

### Source path

- [Original source snapshot is captured during preparation](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/core/xuat_cleanup.py#L951-L953): `execute_cleanup()` reads `orig_bytes` and derives the prepared output from that snapshot.
- [Failure handler restores the old snapshot whenever current bytes differ](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/core/xuat_cleanup.py#L1014-L1049): after any exception in the per-file write block, the handler reads the current source and calls `_atomic_write_verified_bytes(src_path, orig_bytes)` if it is absent or differs from `orig_bytes`.
- [Atomic helper](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/core/xuat_cleanup.py#L696-L727): the helper writes and verifies a temporary file, then replaces the target. It does not perform a compare-and-swap against the target's pre-operation fingerprint.

### Why this may be a defect

The rollback code treats every byte difference from `orig_bytes` as evidence that cleanup partially modified the source and that restoring the old snapshot is safe. That inference is not valid when another process can write the same source during cleanup.

A possible failure sequence is:

1. Cleanup captures `orig_bytes` and prepares the archive/output.
2. Another process independently edits the source, producing `external_bytes`.
3. Cleanup's source write fails before replacing the target (for example, because the target becomes temporarily inaccessible or the replace operation raises).
4. The exception handler sees that current bytes differ from `orig_bytes`.
5. It unconditionally writes `orig_bytes`, destroying the independent edit.

This is distinct from AUDIT-003: AUDIT-003 concerns applying stale preview line numbers to a newer file version. AUDIT-004 concerns the exception/rollback branch overwriting a newer version while attempting recovery. It is also distinct from a partial cleanup write: the external writer's content is not necessarily a partial result of this operation.

The failure precondition makes this less common than the primary stale-preview race, but the rollback branch is explicitly intended to protect user data. A rollback that cannot distinguish its own write from an external writer can itself cause data loss.

### Reproduction proposal (not executed here)

Add a deterministic unit test in `tests/test_v15_s07_xuat_cleanup_archive.py` using a temporary XUAT source:

- Capture a valid cleanup analysis and its original fingerprint.
- Patch `core.xuat_cleanup._atomic_write_verified_bytes` with a controlled side effect for the source-target call: write a distinct `external_bytes` payload to the source and then raise an `OSError` to simulate a failed cleanup replacement.
- Allow the rollback call to execute the real helper.
- Assert whether the final source equals `orig_bytes` (current implementation is expected to overwrite `external_bytes`).
- A corrected contract should preserve the independent writer's bytes and report rollback conflict/incomplete recovery rather than restoring stale bytes blindly.

The test must distinguish the first source-write invocation from the rollback invocation and must not rely on sleeps or actual concurrent threads.

### Reviewer questions

1. Does the deterministic injected failure prove that an external edit is replaced by the stale pre-operation snapshot?
2. Can the code identify whether the target currently contains this operation's own prepared output, rather than merely comparing it with `orig_bytes`?
3. Should rollback restore only when the current bytes match the exact bytes this operation attempted to commit, and otherwise report a rollback conflict?
4. What should happen when the source is missing or inaccessible during rollback? Avoid converting uncertainty into an unconditional stale overwrite.

A safe fix should make rollback ownership-aware: restore only when the current target state is attributable to this cleanup operation. Otherwise preserve the current file and surface an explicit recovery conflict.

---

## Additional review note — command-ID range candidate rejected

A possible v2 parser issue was investigated: `StoryDocument.from_v2_text()` itself can construct a `Record` with an integer command ID outside uint16, while `to_binary()` serializes using `struct.pack(">H", cid)`. However, the user-facing Raw Commands path calls `MisoraApp._parse_and_validate_raw_v2()`, which explicitly rejects IDs outside `0..65535` before binary serialization and round-trip validation. The current review therefore does **not** list this as an actionable application bug. A lower-level caller contract question remains only if external code is expected to call `from_v2_text()` directly and then serialize without validation.



---

## AUDIT-005 — Concurrent XUAT cleanup runs can lose archive entries

| Field | Assessment |
|---|---|
| Area | XUAT cleanup / archive durability / concurrent operations |
| Priority proposal | P2-P3 candidate — archive loss when cleanup runs overlap |
| Evidence | `SOURCE-OBSERVED` |
| Runtime reproduction | `NEEDS-REPRO` |
| Review state | `REVIEW REQUIRED` |

### Source path

- [Combined archive read-modify-write](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/core/xuat_cleanup.py#L752-L785): `_write_combined_archive()` reads the existing archive into memory, appends the current cleanup sections, then writes the complete result through `_atomic_write_verified_bytes()`.
- [Per-source archive read-modify-write](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/core/xuat_cleanup.py#L814-L870): the per-file strategy similarly reads existing archive bytes, appends a new block, and replaces the archive.
- [Cleanup orchestration](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/core/xuat_cleanup.py#L870-L1049): archive writes occur before source modifications, but no archive-target lock, exclusive append protocol, or compare-and-swap check is visible in `execute_cleanup()`.

### Why this may be a defect

Atomic replacement prevents a reader from observing a partially written archive, but it does not serialize concurrent read-modify-write transactions.

If two Misora processes (or two callers) perform cleanup operations that target the same combined archive:

1. Run A reads the existing archive bytes.
2. Run B reads the same existing archive bytes before A replaces it.
3. A appends archive section A and atomically replaces the archive.
4. B appends section B to its stale in-memory copy and atomically replaces the archive.
5. The final archive contains B's section but not A's section (or vice versa, depending on replace order).

Each cleanup operation may then proceed to remove its corresponding source entries. The archive-first ordering does not protect against this lost-update race: each archive write is individually atomic, but the combined append operation is not atomic as a transaction.

The combined archive target is shared by name (`xuat_removed_archive<ext>`) within the selected archive directory, so independent cleanup batches can contend even when they operate on different source files. The per-source strategy can have the same issue when two runs archive the same source file.

### Reproduction proposal (not executed here)

Add a deterministic test for `_write_combined_archive()`:

- Create an existing archive with a known baseline block.
- Prepare two independent cleanup section payloads with distinct marker lines.
- Instrument or patch `_atomic_write_verified_bytes()` so both callers have already computed their complete output bytes from the same baseline before either replacement is allowed to finish (a two-party barrier in the test is sufficient).
- Run two writer calls against the same archive path.
- Assert that the final archive contains the baseline and **both** new marker sections. The current read-modify-replace implementation is expected to lose one marker.

A separate integration-level test should run two cleanup operations on distinct source files but the same combined archive directory, then verify that both source removals are represented in the archive.

### Reviewer questions

1. Can two independent callers/processes reach the same archive path concurrently? Check UI lifecycle and whether any process-wide or OS-level lock exists outside this module.
2. Does the deterministic two-writer test lose one append against the pinned baseline?
3. Should archive updates use a per-target inter-process lock, an append format with a safe serialization protocol, or an optimistic fingerprint/retry loop?
4. If archive commit cannot be serialized, should source cleanup abort before deletion rather than proceed with an archive that may have lost another run's entries?

A minimal safe design must serialize the archive read-modify-write transaction across processes or detect a changed archive and retry/reject before any source file is modified. Atomic replacement alone is insufficient.



---

## AUDIT-006 — Atomic text replacement does not preserve existing POSIX permission bits

| Field | Assessment |
|---|---|
| Area | Shared text persistence helper / filesystem metadata |
| Priority proposal | P2-P3 candidate — confidentiality/integrity depends on deployment permissions |
| Evidence | `SOURCE-OBSERVED` |
| Runtime reproduction | `NEEDS-REPRO` |
| Platform scope | POSIX mode-bit behavior is deterministic; Windows ACL behavior requires separate validation |
| Review state | `REVIEW REQUIRED` |

### Source path

- [Temporary file creation and replacement](https://github.com/ImaterialC/Misora-Editor/blob/638cf0f749b466eccd547e25359cd5a36308642b/core/text_encoding.py#L178-L211): `write_atomic_encoded()` creates a fresh sibling `.tmp` file using `Path.write_bytes()`, then replaces the destination with `os.replace()`.
- The helper does not inspect the existing target's `stat.S_IMODE`, copy its mode to the temporary file, or otherwise preserve filesystem metadata before replacement.

### Why this may be a defect

On POSIX systems, creating a new file with `Path.write_bytes()` uses the process creation mode filtered by the current umask. Replacing an existing file with that new inode therefore replaces the existing mode bits as well.

Example under a common `022` umask:

1. Existing story or dictionary file has mode `0600` (owner-only).
2. `write_atomic_encoded()` creates a new temporary file with mode `0644`.
3. `os.replace(tmp_file, path)` replaces the original file.
4. The saved file is now readable by group/other users, despite the original being owner-only.

The reverse can also occur: a restrictive umask may make a formerly shared file owner-only. This can silently alter access policy whenever the helper is used to save an existing file. The helper is shared by workspace and text persistence paths, so impact depends on the file and operating-system permissions in use.

This is not a claim that every user is exposed: default file modes and umask vary, and Windows ACL inheritance/replacement semantics need platform-specific review. The POSIX mode-bit behavior is the narrow, directly testable claim.

### Reproduction proposal (not executed here)

Add a POSIX-only test (skip on Windows):

- Create a target file and set its mode to `0o600` with `os.chmod()`.
- Set a controlled umask such as `0o022` for the duration of the test, restoring it in `finally`.
- Call `write_atomic_encoded(target, "updated\\n")`.
- Assert that `stat.S_IMODE(target.stat().st_mode)` remains `0o600`.
- Current implementation is expected to produce `0o644` under that controlled umask.

The test must restore the process umask even if an assertion fails. Avoid parallel execution while changing process-global umask.

### Reviewer questions

1. Is preserving mode bits part of the persistence helper's contract, or should this helper explicitly document that it resets permissions?
2. Does the proposed POSIX test reproduce the mode change on the pinned baseline?
3. Should the helper preserve existing mode bits for existing targets and apply a documented secure default for new targets?
4. On Windows, does replacement preserve or replace custom ACLs, and should a separate Windows test cover that behavior?

A safe implementation should define metadata semantics explicitly. For existing files, preserving at least POSIX permission bits before `os.replace()` is the expected behavior unless the product intentionally wants to reset them. Windows ACL behavior should be handled and tested separately rather than inferred from POSIX results.
