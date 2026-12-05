# Source Audit — 2026-12-05

**Repository:** [ImaterialC/Misora-Editor](https://github.com/ImaterialC/Misora-Editor)  
**Audited baseline:** `main@638cf0f749b466eccd547e25359cd5a36308642b`  
**Audit type:** static source review; focused review candidates, not a full security assessment  
**Status:** findings are source-observed. Runtime reproductions have not been executed in this audit session.

## Executive summary

This audit identified two review candidates in independent subsystems:

1. **Bundle save conflict detection:** the expected SHA-256 is checked before repacking, but the final pre-replace gate compares only file size and modification time. A same-size external rewrite that restores the original timestamp during the repack window can evade that final gate.
2. **LLM API-key transport:** the configurable OpenAI-compatible endpoint accepts plain HTTP. When an API key is configured, the client attaches it as a Bearer Authorization header without rejecting or warning about a non-loopback HTTP destination. That transmits the credential without TLS.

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
