# CDN LipSyncOthers & Movie Subtitle Research Ledger

- **Audit Date:** 2026-12-22
- **Evidence Status:** `CONFIRMED` (empirical read-only census of manifest revision `10071810` via Python 3.12 `-B` + `UnityPy 1.25.0` with `FALLBACK_UNITY_VERSION = "6000.0.58f2"`)
- **Lifecycle:** `ACTIVE` (research provenance only — **not** implementation authorization; requires an approved scoped plan before changing production code)
- **Scope:** Non-`TextAsset` dialogue and subtitle Unity AssetBundles outside standard 7-digit ADV `storydata_<7-digit>.unity3d` scripts:
  1. `lipsyncothers_lipsync_<category>_<id>.unity3d` (`Elements.LipSyncOthersData` `MonoBehaviour`)
  2. `storydata_movie_<9-digit>.unity3d` (`Elements.SubtitleData` `MonoBehaviour`)

---

## 1. Executive Summary

| Asset Family | Manifest Source (`10071810`) | Bundles Parsed | Total Rows | Japanese Rows | Non-JP / Dummy Rows | Actionable Scope for Misora |
|---|---|---:|---:|---:|---:|---|
| **`lipsyncothers_*`** | `lipsyncothers2_assetmanifest` | **2,519 / 2,519** (0 errors) | **16,634** | **4,995** | **11,639** | **3 of 45 categories only:** `love` (`MANDATORY`), `shiori` (`MANDATORY`), `gacha` (`MIXED`, JP rows only) = **713 bundles / 4,995 JP rows**. All remaining **42 categories** (`1,806` bundles / `11,325` rows) are lip-sync dummy data (`DUMMY / SKIP`). |
| **`storydata_movie_*`** | `storydata2_assetmanifest` | **477 / 477** (0 errors) | **9,445** | **8,808** | **637** | **All 477 bundles** (`125` already present in `Legacy_Global/`, `0` in `Manual/**`). Non-JP rows are mostly punctuation/singing vocalizations + short English phrases — **do not auto-discard as dummy**. |

---

## 2. Critical UnityPy Loader Finding (UnityFS v8 / `0.0.0`)

Both `lipsyncothers_*` and `storydata_movie_*` bundles use plain, **unencrypted** UnityFS archives (format version `8`, engine version string `"0.0.0"`, `archiveFlags = 0x243` at byte offset `40`):

- **No encryption key is required.**
- Loading with **no** `FALLBACK_UNITY_VERSION` in `UnityPy 1.25.0` fails with `UnityVersionFallbackError` because the bundle header engine string is `"0.0.0"`.
- Loading with an **older** fallback (observed with `"2019.4.40f1"`) misinterprets the `0x200` flag bit and raises a **misleading** `LookupError: The BundleFile is encrypted, but no key was provided!`.
- Setting `UnityPy.config.FALLBACK_UNITY_VERSION = "6000.0.58f2"` before `UnityPy.load(...)` cleanly opens **2,519 / 2,519** `lipsyncothers_*` bundles and **477 / 477** `storydata_movie_*` bundles with **0 parse failures**.

> **Engineering constraint for future Misora readers/writers:** Any Misora `MonoBehaviour` bundle loader must explicitly configure `FALLBACK_UNITY_VERSION = "6000.0.58f2"` (rather than relying on UnityPy's default or a Unity 2019 fallback) and verify repacked bundle round-trip under the live game client before enabling production apply.

---

## 3. Complete `lipsyncothers_*` Category Census (45 Categories)

### 3.1 Classification Rules
- **`MANDATORY`:** 100% of scanned `lines` records contain Japanese dialogue (`love`, `shiori`).
- **`MIXED / EDGE-CASE`:** Contains both genuine Japanese dialogue and ASCII placeholder rows (`gacha`: `645` JP rows + `314` `lines`/`Lines` placeholders). Extractors must filter per-row, never blindly translating placeholder literals.
- **`DUMMY / SKIP`:** `0` Japanese rows across the entire category (all 42 remaining categories). Dummy literals observed: `"lines"` in all dummy-only categories, plus `"lipsync"` (`4,610` rows) and `"lines"` (`17` rows) in `home`.

### 3.2 Translatable Categories (3 of 45)

| Category | Bundles | Records | Japanese | Non-JP / Dummy | Disabled (`is_enable == 0`) | Non-Empty `face` | Classification | Notes |
|---|---:|---:|---:|---:|---:|---:|---|---|
| **`love`** | 356 | 4,348 | **4,348** | 0 | 0 | 4,309 | **MANDATORY** | Character Bond Up dialogue. `4,343` rows use literal `\n` (two chars: backslash + `n`), `4` rows use raw LF (`\x0a`), `0` empty. |
| **`shiori`** | 1 | 2 | **2** | 0 | 0 | 0 | **MANDATORY** | Side-story guide dialogue. Both rows use literal `\n`. |
| **`gacha`** | 356 | 959 | **645** | 314 | 0 | 438 | **MIXED / EDGE-CASE** | Gacha pull dialogue. Mix of Japanese lines (literal `\n`) and dummy placeholders (`"lines"`, `"Lines"`). Skip non-JP dummy rows per record. |
| **Subtotal (Actionable)** | **713** | **5,309** | **4,995** | **314** | **0** | **4,747** | — | **100% of all Japanese `lipsyncothers` dialogue.** |

### 3.3 Full 45-Category Table (`lipsyncothers_lipsync_<category>_<id>.unity3d`)

| Category | Bundles | Records | Japanese | Non-Japanese | Disabled | Non-Empty `face` | Classification |
|---|---:|---:|---:|---:|---:|---:|---|
| `album` | 4 | 4 | 0 | 4 | 0 | 0 | `DUMMY / SKIP` |
| `arenatop` | 3 | 3 | 0 | 3 | 0 | 0 | `DUMMY / SKIP` |
| `campaign` | 1 | 6 | 0 | 6 | 0 | 0 | `DUMMY / SKIP` |
| `caravancoinshop` | 28 | 57 | 0 | 57 | 0 | 0 | `DUMMY / SKIP` |
| `clan` | 4 | 4 | 0 | 4 | 0 | 0 | `DUMMY / SKIP` |
| `clanbattle` | 4 | 4 | 0 | 4 | 0 | 0 | `DUMMY / SKIP` |
| `coop` | 3 | 3 | 0 | 3 | 0 | 0 | `DUMMY / SKIP` |
| `friend` | 1 | 8 | 0 | 8 | 0 | 0 | `DUMMY / SKIP` |
| `gacha` | 356 | 959 | 645 | 314 | 0 | 438 | `MIXED / EDGE-CASE` |
| `highrarityequipquest` | 4 | 4 | 0 | 4 | 0 | 0 | `DUMMY / SKIP` |
| `home` | 357 | 4,627 | 0 | 4,627 | 0 | 0 | `DUMMY / SKIP` |
| `jewelstore` | 4 | 4 | 0 | 4 | 0 | 0 | `DUMMY / SKIP` |
| `jukebox` | 1 | 6 | 0 | 6 | 0 | 0 | `DUMMY / SKIP` |
| `knightenhancemission` | 1 | 3 | 0 | 3 | 0 | 0 | `DUMMY / SKIP` |
| `labyrinth` | 2 | 2 | 0 | 2 | 0 | 0 | `DUMMY / SKIP` |
| `labyrinthcoinshop` | 2 | 2 | 0 | 2 | 0 | 0 | `DUMMY / SKIP` |
| `login` | 1 | 4 | 0 | 4 | 0 | 0 | `DUMMY / SKIP` |
| `lose` | 357 | 1,206 | 0 | 1,206 | 2 | 0 | `DUMMY / SKIP` |
| `love` | 356 | 4,348 | 4,348 | 0 | 0 | 4,309 | `MANDATORY` |
| `minigamebsm` | 1 | 10 | 0 | 10 | 0 | 0 | `DUMMY / SKIP` |
| `minigamemenu` | 2 | 6 | 0 | 6 | 0 | 0 | `DUMMY / SKIP` |
| `minigamemission` | 1 | 3 | 0 | 3 | 0 | 0 | `DUMMY / SKIP` |
| `minigameresult` | 3 | 52 | 0 | 52 | 0 | 0 | `DUMMY / SKIP` |
| `mission` | 3 | 3 | 0 | 3 | 0 | 0 | `DUMMY / SKIP` |
| `mregacha` | 1 | 1 | 0 | 1 | 0 | 0 | `DUMMY / SKIP` |
| `pctresult` | 2 | 20 | 0 | 20 | 0 | 0 | `DUMMY / SKIP` |
| `quizresult` | 1 | 2 | 0 | 2 | 0 | 0 | `DUMMY / SKIP` |
| `rarity` | 327 | 1,122 | 0 | 1,122 | 0 | 15 | `DUMMY / SKIP` |
| `sfc` | 2 | 6 | 0 | 6 | 0 | 0 | `DUMMY / SKIP` |
| `shiori` | 1 | 2 | 2 | 0 | 0 | 0 | `MANDATORY` |
| `shop` | 1 | 2 | 0 | 2 | 0 | 0 | `DUMMY / SKIP` |
| `speciallogin` | 13 | 494 | 0 | 494 | 0 | 488 | `DUMMY / SKIP` |
| `speciallose` | 479 | 957 | 0 | 957 | 0 | 0 | `DUMMY / SKIP` |
| `storyeventgacha` | 1 | 32 | 0 | 32 | 0 | 0 | `DUMMY / SKIP` |
| `storyeventmission` | 1 | 25 | 0 | 25 | 0 | 0 | `DUMMY / SKIP` |
| `storyeventsub` | 4 | 11 | 0 | 11 | 0 | 0 | `DUMMY / SKIP` |
| `storyeventtop` | 156 | 2,598 | 0 | 2,598 | 7 | 0 | `DUMMY / SKIP` |
| `training` | 4 | 4 | 0 | 4 | 0 | 0 | `DUMMY / SKIP` |
| `trialbattlemission` | 4 | 4 | 0 | 4 | 0 | 0 | `DUMMY / SKIP` |
| `trialbattleselect` | 4 | 4 | 0 | 4 | 0 | 0 | `DUMMY / SKIP` |
| `uniqueepuipmentquest` | 4 | 4 | 0 | 4 | 0 | 0 | `DUMMY / SKIP` |
| `unitexpandquest` | 4 | 4 | 0 | 4 | 0 | 0 | `DUMMY / SKIP` |
| `unitrolegacha` | 1 | 1 | 0 | 1 | 0 | 0 | `DUMMY / SKIP` |
| `votenavi` | 1 | 4 | 0 | 4 | 0 | 0 | `DUMMY / SKIP` |
| `voteresult` | 9 | 9 | 0 | 9 | 0 | 9 | `DUMMY / SKIP` |
| **Total** | **2,519** | **16,634** | **4,995** | **11,639** | **9** | **5,259** | **2 MANDATORY · 1 MIXED · 42 DUMMY** |

*Notes:*
- Upstream typo `uniqueepuipmentquest` is preserved verbatim as found in manifest filenames.
- Terminal ID lengths in filenames: `1,867` four-digit, `492` five-digit, `160` six-digit. Unit-ID mapping semantics remain `UNVERIFIED` at ledger scope (must be verified against MasterDB/glossary before auto-binding speaker voices).
- Manifest platform field is `tutorial2` across all `2,519` entries.
- `Elements.LipSyncOthersData` TypeTree record shape (observed in Kyouka-decoded samples): `recordList[]` with `{voice_id, lines, time, is_enable, face: [{Time, Skin}]}`.

### 3.4 Representative `lipsyncothers` Japanese Rows (Literal `\n` Shown Escaped)
- `love`: `この間は助けてくれてありがとう！\\nやっぱり困った時はお互いさまさま、だよね！\\nこれからも、一緒に助け合っていけたらいいな！`
- `shiori`: `過去のストーリーイベントを\\n楽しめちゃいますよ！\\n遊んだことのないものがあれば\\n一緒にやってみましょう♪`
- `gacha`: `みんなが笑顔でいられるように！\\nヒヨリ、頑張りまーっす！ いぇい！`

---

## 4. Movie Subtitle Census (`storydata_movie_<9-digit>.unity3d`)

| Measure | Observed Value (`10071810`) |
|---|---|
| Manifest / on-disk bundles | **477 / 477** (`0` missing, `0` extra) |
| Bundles loaded cleanly | **477 / 477** (`0` parse errors with `FALLBACK_UNITY_VERSION = "6000.0.58f2"`) |
| Filename pattern | `storydata_movie_<9-digit>.unity3d` (all `477` IDs are 9 digits) |
| Manifest platform field | `475` `common`, `2` `tutorial0` |
| Total `recordList` subtitle rows | **9,445** |
| Japanese rows | **8,808** |
| Non-Japanese rows | **637** (primarily punctuation/singing vocalizations, plus `Let's Go!` and one short English phrase fragment — **not** dummy markers) |
| Empty rows | **0** |
| Maximum observed row text length | **31 code points** |
| Literal `\n` or raw LF observed | **0** literal `\n`, **0** raw LF |
| Existing redirected-resource coverage | **125** under `Legacy_Global/`, **0** under `Manual/**` (`0` `lipsyncothers_*` anywhere) |

*Observed `Elements.SubtitleData` record shape (from decoded sample `storydata_movie_900672401.unity3d`):* `recordList[]` with `{startTime, endTime, text}` (no speaker field, no Box 0 metadata, no ADV command stream). Repeated source lines (e.g., consecutive `『チェンジ・プリンセスフォーム』！`) occur naturally in source and must be preserved.

---

## 5. Explicit `UNVERIFIED` Gaps & Pre-Implementation Prerequisites

Do **not** treat the following as verified until separately tested:

1. **Movie `m_Script` class completeness:** The compact census iterated subtitle-like `recordList` `MonoBehaviour` objects without resolving every `m_Script` pointer to its class name; confirming whether all `477` movie bundles contain strictly `Elements.SubtitleData` (and whether any other text-bearing `MonoBehaviour` classes exist inside `storydata_movie_*`) remains `UNVERIFIED`.
2. **Movie subtitle extended stats:** Per-bundle max row count, inline ruby/NGUI/placeholder presence across all `9,445` rows, and serialized `TargetPlatform` distribution remain `UNVERIFIED`.
3. **Unit-ID mapping for `lipsyncothers`:** Mapping 4/5/6-digit filename suffixes to canonical glossary `character_voices` entity IDs must be verified fail-closed (avoiding homonym/variant mismatches).
4. **Live-client swap & TypeTree write parity:** Rewriting `Elements.LipSyncOthersData` / `Elements.SubtitleData` via UnityPy `save_typetree()` and confirming clean in-game rendering under `PrincessRedirector 2.0.0` (including literal `\n` vs raw LF handling in `love`/`gacha`/`shiori` and subtitle timing/overflow in movies) remains `UNVERIFIED` pending live-client QA.

---

## 6. Design Implications for Future Misora Scopes (Non-Authorizing)

1. **Shared `MonoBehaviour` TypeTree I/O layer (separate from `core/story_ast.py`):** Both asset families are Unity `MonoBehaviour` TypeTrees rather than ADV binary `TextAsset` command streams. Keep `core/story_ast.py` untouched and introduce dedicated `MonoBehaviour` adapters with `FALLBACK_UNITY_VERSION = "6000.0.58f2"`.
2. **CLI Automation Scope:**
   - For `lipsyncothers_*`: scan/queue only `love`, `shiori`, and Japanese-bearing rows in `gacha` (skipping all 42 dummy categories and non-JP `gacha` placeholders automatically); preserve per-record newline style (literal `\n` vs raw LF) and untouched `voice_id`/`time`/`is_enable`/`face` fields.
   - For `storydata_movie_*`: scan/queue `storydata_movie_<9-digit>.unity3d` alongside existing `Legacy_Global/` conflict protection (`125` already present); preserve `startTime`/`endTime` and repeated rows.
   - Both families can reuse Misora Story CLI v2's unmasked JSONL `worker.py batch`/`step` + Glossary v3 auto-audit + atomic `overwrite=False` `apply`/`undo` architecture targeting `RedirectedResources/Auto/Misora/`.
3. **Desktop Editor UI Scope:**
   - `storydata_movie_*` requires a dedicated **subtitle-editor view** (tabular `# | Start | End | Duration | Source / Translation`, similar to standard subtitle editors) rather than the 54d ADV dialogue card layout.
   - `lipsync_love` / `lipsync_gacha` / `lipsync_shiori` can display dialogue cards with `voice_id`, `face` expression cues, and `is_enable` status without ADV command fields.
