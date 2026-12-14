# Tier-2 backup contract

**PA-05a · Specification only** · Reviewed 2026-12-14 against `04e46c8b`, internal version `1.4.15.38`. [Issue #40](https://github.com/ImaterialC/Misora-Editor/issues/40#issuecomment-7582739626) reserves persistence and Restore for PA-05c, subject to separate approval and live PA-04 client verification.

An editor may reopen a translated bundle after a repack or after inserting a continuation. Restore must recover the original speaker and dialogue only when it can prove which current box owns them. Missing or conflicting evidence disables recovery. Ordinary editing and primary saves remain available under the existing save guards.

## Storage and authority

Use one versioned UTF-8 JSON file per logical bundle, `<managed BackUp Translation>/<bundle_key>.misora.json`, outside the bundle and every active game translation tree. Allocate a unique lowercase SHA-256 key from the UTF-8 normalized, slash-separated workspace-relative logical bundle path. Reject absolute paths, dot components, root escapes, links, aliases and case collisions. A move requires explicit re-association and fresh proof. Never resolve a destination from sidecar data.

Only an independently verified pristine story can establish an original. Require an external trusted source manifest binding the logical bundle, unique TextAsset name and pristine script digest. Recompute the digest over the original TextAsset bytes and parse those bytes to establish the source groups. On later loads verify the retained evidence against that trust record and the original payloads against the pristine groups. If proof is unavailable, report unverified. Never promote translated load text, script language detection, a registered session key, Tier-1 snapshots, XUAT dictionaries, cleanup archives or a sidecar's self-asserted hashes to proof.

PA-05a reads existing `JP=EN` text exports only for backup cache matches. It neither consumes nor creates the JSON below.

## JSON v1

All fields are required. Reject duplicate JSON keys during parsing, invalid UTF-8, a BOM, trailing data, non-finite numbers, unsupported versions, unknown fields, type coercion and out-of-bounds lengths before use. Limit v1 inputs to 64 MiB and 16 levels of nesting. Reject duplicate asset IDs, repeated source identities and conflicting bindings. Never partially parse a malformed sidecar.

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "additionalProperties": false,
  "required": ["format", "version", "bundle_key", "primary_sha256", "assets"],
  "properties": {
    "format": {"const": "misora.tier2"},
    "version": {"const": 1},
    "bundle_key": {"$ref": "#/$defs/hash"},
    "primary_sha256": {"$ref": "#/$defs/hash"},
    "assets": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/asset"}}
  },
  "$defs": {
    "hash": {"type": "string", "pattern": "^[0-9a-f]{64}$", "maxLength": 64},
    "asset": {
      "type": "object", "additionalProperties": false,
      "required": ["asset_id", "pristine_asset_sha256", "committed_asset_sha256", "boxes"],
      "properties": {
        "asset_id": {"type": "string", "minLength": 1},
        "pristine_asset_sha256": {"$ref": "#/$defs/hash"},
        "committed_asset_sha256": {"$ref": "#/$defs/hash"},
        "boxes": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/box"}}
      }
    },
    "box": {
      "type": "object", "additionalProperties": false,
      "required": ["source_group_sha256", "committed_group_sha256", "original_payload_sha256", "original"],
      "properties": {
        "source_group_sha256": {"$ref": "#/$defs/hash"},
        "committed_group_sha256": {"$ref": "#/$defs/hash"},
        "original_payload_sha256": {"$ref": "#/$defs/hash"},
        "original": {
          "type": "object", "additionalProperties": false,
          "required": ["speaker", "segments"],
          "properties": {
            "speaker": {"type": "string"},
            "segments": {
              "type": "array", "minItems": 1,
              "items": {
                "type": "object", "additionalProperties": false,
                "required": ["text", "raw_break"],
                "properties": {"text": {"type": "string"}, "raw_break": {"type": "string"}}
              }
            }
          }
        }
      }
    }
  }
}
```

Require integer token `1` for version. Preserve exact strings, including whitespace, empty strings, raw break sequences, sentinels and escaped surrogate bytes. Each segment represents one ordered dialogue member. Validate count, kind, speaker, breaks and text against the pristine projection. Refuse lossy or incompatible layouts. Keep voice, control commands and non-dialogue arguments untouched.

## Hashes and identity

| Field | Input and use |
|---|---|
| `primary_sha256` | Exact committed container bytes. Detect disk divergence and investigate repacks. |
| `pristine_asset_sha256`, `committed_asset_sha256` | Exact script bytes from each respective TextAsset before decoding. Resolve `asset_id` by unique logical name within the bound bundle. Empty or ambiguous names fail. |
| `source_group_sha256` | Immutable fingerprint of the original record group from the verified pristine asset. |
| `committed_group_sha256` | Fingerprint of the corresponding group parsed back from the last verified save. |
| `original_payload_sha256` | Integrity digest of the entire `original` object. |

Use SHA-256 lowercase hex. For the last three fields hash the ASCII prefix `misora.tier2.v1/group` (both groups) or `misora.tier2.v1/original` (payload), one zero byte, then canonical JSON bytes. Serialize with Python `json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")`. Never trim, fold, translate, render or normalize strings for identity.

Group input is the ordered array `[kind, speaker, voice_cue, records, members]`. In the canonical story projection use the inclusive span from the first to the last segment record. Keep all active interleaved commands, exclude tombstones, and encode each record as `[cmd_id, cmd_name, category, args]` with every argument in order. Encode each member as `[relative_record_index, segment_text, raw_break]` with zero-based indices within the filtered span. Resolve voice from the box projection. Reject missing, repeated or out-of-order members. Ignore container layout, runtime UIDs, ephemeral continuation flags, ordinal, timestamps and absolute record offsets.

## Reconciliation

1. Validate the envelope, path binding, independent pristine evidence and asset identities. At load, compare current committed script bytes with the stored committed asset digest. A changed container digest with identical target bytes and verified logical identity permits a repack. A different target digest blocks that asset pending independent revalidation, even if individual lines look familiar. This never bypasses DEC-18 for saving.
2. Index pristine, committed and current record groups by content. Require one pristine group per source hash and one current group per committed hash, with a one-to-one association. Verify the original payload hash and contents. Duplicate JP can resolve through different full group fingerprints. Identical groups, missing matches, many-to-one claims and incompatible structures invalidate every affected binding. Never break ties by nearby ordinal or first match.
3. Within a verified editing session track the existing association through known edits using the host's live record lineage. Recheck the bound pre-edit group and the expected post-edit group. If lineage breaks or a new collision appears, suspend the affected association. Recompute committed hashes from the verified saved asset without changing source hashes. An inserted PA-04 continuation receives no inherited original, even after its transient flag disappears.
4. For example, inserting a new box before box 7 shifts its display ordinal to 8. After a verified primary save, the same original still binds through its unique committed group. If an external edit caused the shift and changed the stored asset digest, block recovery instead. Missing, corrupt or stale sidecars never trigger automatic reconstruction.

Global schema, trust or bundle failures disable the entire sidecar. An asset mismatch disables that asset. Local collisions disable the affected groups only after all broader checks pass. Report the reason and require fresh evidence before retrying.

## Primary save and crash isolation

1. Honor DEC-21 `stale_disk_diverged` before DEC-18 fingerprint validation. Existing reload, explicit overwrite and cancel behavior remains authoritative. A stale overwrite cannot bootstrap proof. Capture immutable transaction inputs on the UI thread.
2. Run the existing primary save, verification and replacement unchanged. If cancelled or failed, leave the sidecar untouched. Only after successful primary verification may PA-05c prepare a secondary commit from the exact committed bytes. Recheck the expected primary digest, transaction generation, destination containment and prior sidecar digest before replacement. Serialize writers per destination and reject unexpected concurrent changes.
3. Write a private same-directory temporary file, flush and sync, read back, validate the entire schema and hashes, then atomically replace and verify. Remove only transaction-owned temporary files on failure. A crash between saves can leave a stale sidecar. Detect that on next load. Report backup failure separately, preserve the verified primary and never roll it back, retry a primary save or mark a failed backup current.
4. Preserve DEC-19 `_clearable_xuat_sets()`, ineligible reporting, both sync tiers and all failure retention rules. Backup results cannot clear sync failures. Workers handle immutable data only. Return results to the UI thread, reject stale generations and measure large-file costs under T-12.

## Restore and session Undo

A future Restore previews the proven original and current actor and segmented dialogue, requires explicit selection and confirmation, then rechecks the document, disk, asset, group and lock state. Skip changed or ambiguous targets. Apply through the normal host edit transaction, mark dirty and record a reversible session delta. Restore performs no implicit save or sync. Undo of Restore returns to the immediately preceding edit. Ordinary Undo and Redo use only the live journal. Never persist or replay journal commands from JSON. Tier 1 retains its load-time meaning.

PA-05c acceptance must cover lossless multi-segment round trips, untrusted input, duplicate groups, shifted ordinals, new continuations, repacks, stale and missing sidecars, external edits, interrupted replacement, concurrent writers, primary failure, secondary failure after success, locked targets, cancellation and Undo of Restore. See [decisions](../project/DECISIONS.md) and [technical invariants](TECHNICAL_SPEC.md).
