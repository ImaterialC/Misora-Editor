## AI Code Audit — Start Here (ai-code-slices/00_MAP.md)
**STOP before reading large source files or scanning the full tree.** Pre-built symbol jump-maps and byte-exact slices for this repository are indexed in [`ai-code-slices/00_MAP.md`](ai-code-slices/00_MAP.md).

- **Step 1:** Open [`ai-code-slices/00_MAP.md`](ai-code-slices/00_MAP.md) first for the file inventory, split monolith folders, and unsplit symbol index.
- **Chat / MCP / Bounded-fetch AI:** Follow `00_MAP.md` → `<folder>/index.md` → read ONLY the targeted `.txt` slices (2 hops max; do not fetch monoliths whole).
- **Shell / Local-clone AI:** Use `<folder>/index.md` and the unsplit symbol index as your symbol-to-`Orig Lines` jump table, then read exact line ranges from canonical files (skip `.txt` mirrors and exclude `ai-code-slices/` from grep).
- **Audit rules:** Always cite **original repository line numbers** (`Orig Lines`), never slice-local line `1`. Canonical source files are authoritative; inspect `docs/` and `tests/` directly when relevant.

# Misora: Story Editor

<p align="center">
  <img src="assets/banner.jpg" alt="Misora Banner" width="100%">
</p>

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.11+-blue.svg" alt="Python 3.11+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-pink.svg" alt="License: MIT"></a>
  <a href="https://github.com/K0lb3/UnityPy"><img src="https://img.shields.io/badge/UnityPy-1.20+-green.svg" alt="UnityPy"></a>
  <img src="https://img.shields.io/badge/public%20version-1.5.0-brightgreen.svg" alt="Public version 1.5.0">
</p>

> A dedicated revision editor, multi-scope search engine, and interchange suite for Princess Connect! Re:Dive Unity3D story assets and XUAT translation dictionaries.

## Overview

Misora opens compiled Unity3D story bundles (`.unity3d`) directly and presents story content through a Dialogue View, All Script View, and Raw Commands view. It also works with story text files and XUnity.AutoTranslator (XUAT) dictionaries.

Use **Ctrl+S** to save the `.misora` workspace session. Use **Ctrl+Shift+S** to open Inject / Export for the active document, or choose Inject All Dirty Files to review all dirty open documents. Bundle inject can write to a confirmed `RedirectedResources` folder while leaving the raw source bundle untouched. Use **Ctrl+Alt+S** to save the source file in-place.

## Key features

### Bundle editing and data integrity
- Open and edit supported `.unity3d` story bundles (`ADV`, `LipSyncOthersData`, and movie `SubtitleData`) without a separate extract/repack workflow.
- Save through verified temporary-file staging and atomic replacement safeguards, with external-modification fingerprinting and stale-disk guards.
- Review single-document or all-dirty inject scope before writing; bundle destinations are validated and existing destination files receive a backup.
- First-run setup wizard and configurable `RedirectedResources` / CDN paths, plus reviewed cross-bundle `.unity3d` import with preview, lock-skipping, and 1-step Undo.
- Synchronize bundle corrections with matching XUAT text dictionaries when applicable.
- Preserve text encoding and line-ending metadata; use strict decoding rather than silently replacing invalid bytes.

### Story editing
- Dialogue View presents player-facing dialogue with empirical five-tier rulers, Smart Auto Word Wrap, and graduated continuation-box insertion/deletion.
- All Script View (`Ctrl+Alt+C`) presents a chapter in a virtualized scrollable card flow with Excel-like range selection (`Shift+Up/Down`, `Shift+Click`) and four distinct card states.
- Raw Commands View exposes the underlying engine command records and decoded arguments.
- Dedicated movie subtitle workspace supports SRT, ASS/SSA, WebVTT, and subtitle JSON interchange with exact float32 timing preservation.
- Box 0 supports chapter metadata and synopsis editing; cross-box Undo/Redo and eager Win32 Unicode clipboard support multi-instance workflows.
- Translation Lock (`Ctrl+L`) protects selected boxes from supported bulk operations.

### Interchange and search
- Import/export Clean Story Interchange Format (CSIF) and optional native Glossary v4 masked sessions (default off, read-only manifest directory).
- Preview multi-line script paste before applying changes.
- Search across supported file, folder, and project scopes.
- Regex, Japanese Unicode normalization, result highlighting, and structured Replace All support translation workflows.

### Translation, formatting, and safety
- DeepL, local LLM, read-only 3-category XUAT Cache provenance, and static offline translator plugins (Local / Sugoi, Custom Offline HTTP, supervised 32-bit ATLAS V14 bridge).
- Optional render-only dual-backend MeCab furigana (above-kanji ruby and inline parentheses) and AI Prompt presets / Quick Launch panel.
- DPAPI credential protection on Windows, secret redaction in logs/diagnostic exports, and Win32 Job Object worker lifecycle containment (not a security sandbox).
- Windows DWM dark title bars, themed flat `ttk.Scrollbar` controls, shared NGUI tag handling, ruby/gradient formatting, and window-geometry protections.

## Keyboard shortcuts

| Shortcut | Action | Description |
| :--- | :--- | :--- |
| **Ctrl + O** | Open File | Open a `.unity3d` bundle or supported story text file |
| **Ctrl + Shift + O** | Open Folder | Select a folder scope for multi-file search |
| **Ctrl + S** | Save Project | Save `.misora` workspace state; does not overwrite bundle/XUAT |
| **Ctrl + Shift + S** | Inject / Export | Review the active document's inject destination and scope |
| **Ctrl + Alt + S** | Save Source File In-Place | Save the source script or bundle in-place |
| **Ctrl + W** | Close File | Close active document with Save/Discard/Cancel prompts |
| **Ctrl + Z** | Undo | Undo the last operation |
| **Ctrl + Y** / **Ctrl + Shift + Z** | Redo | Redo the last reverted operation |
| **Ctrl + F** | Find | Open Find panel |
| **Ctrl + H** | Replace | Open Find & Replace panel |
| **Ctrl + Shift + F** | Project Search | Switch search scope to the project |
| **Ctrl + P** | Insert Placeholder | Insert `{playername}` at the current cursor |
| **Ctrl + L** | Translation Lock | Toggle translation lock on the active dialogue box |
| **Ctrl + Shift + I** | Import Script | Import CSIF |
| **Ctrl + Shift + E** | Export Script | Export CSIF |
| **Ctrl + Alt + C** | All Script View | Switch to scrollable All Script flow |
| **Ctrl + Alt + V** | Page View | Switch to single-box Dialogue view |
| **Alt + Left** | Previous Box | Navigate to previous dialogue box |
| **Alt + Right** | Next Box | Navigate to next dialogue box |
| **Ctrl + G** | Go to Box | Jump to a dialogue box index |
| **F5** | Reload File | Revert changes and reload active document from disk |
| **Return (in Find)** | Search | Execute search across the selected scope |
| **Escape** | Dismiss / Close | Close search panel, dialogs, or dropdowns |

## Quickstart

### Requirements
- Python 3.11 or newer; Python 3.12 is the documented launcher baseline.
- Install dependencies:

  ```bash
  pip install -r requirements.txt
  ```

### Launch
On Windows, double-click `misora.bat`, or run:

```powershell
py -3.12 misora.py
```

You can pass a file or folder path to the launcher/application, or drop a supported file/folder onto `misora.bat`.

## Project structure

```text
Misora-Editor/
├── assets/                 # Icons, splash screens, preview frames and artwork
├── core/                   # Story model, serialization, bundle IO, search, undo, XUAT, MTL, security
├── ui/
│   ├── geometry.py         # Display geometry and DPI helpers
│   ├── theme_utils.py      # Theme palettes and contrast helpers
│   ├── widgets.py          # Shared Tk widgets and progress manager
│   ├── dialogs/             # Common, MTL, and XUAT dialogs
│   ├── mixins/              # Nine MisoraApp UI mixins
│   └── legacy_seam.py      # Late-bound compatibility lookups
├── docs/
│   ├── ai/                  # Agent context router and migration provenance
│   ├── architecture/        # Ownership map and generated symbol index
│   ├── specs/               # Technical contracts
│   ├── project/             # Bugs, features, QA, decisions and milestones
│   ├── research/            # Dated audits and research provenance
│   └── archive/             # Historical closures and immutable snapshots
├── tests/                   # Core, UI, lifecycle, serialization and extraction regressions
├── tools/                   # Read-only development tools
├── AGENTS.md                # AI agent operating contract
├── PROJECT_STATE.md         # Compact current-state dashboard
├── CHANGELOG.md             # Historical chronology; do not bulk-load for tasks
└── misora.py                # Tk entry point and MisoraApp host/composition
```

## AI and engineering documentation

Misora is developed with substantial AI-agent assistance. Web agents, desktop/PC agents, IDE copilots, and local agents should all follow the same repository contract.

Start with:
1. [AGENTS.md](AGENTS.md) — operating rules and safe engineering boundaries.
2. [PROJECT_STATE.md](PROJECT_STATE.md) — compact current baseline.
3. [AI Context Router](docs/ai/CONTEXT_ROUTER.md) — chooses the one topic document relevant to the task.

Then load only the relevant document:
- [Architecture and module ownership](docs/architecture/ARCHITECTURE.md)
- [Technical specification and invariants](docs/specs/TECHNICAL_SPEC.md)
- [Active bugs](docs/project/BUGS.md)
- [Feature and UX backlog](docs/project/FEATURES.md)
- [Manual QA queue](docs/project/MANUAL_QA.md)
- [Completed milestones](docs/project/MILESTONES.md)

The generated [symbol index](docs/architecture/MISORA_SYMBOL_INDEX.md) is navigation only. Do not treat it as proof of runtime behavior or load it wholesale.

## Running tests

Run the full test discovery command on the documented Windows/Python environment:

```powershell
py -3.12 -m unittest discover -s tests -v
```

Test discovery totals can change as tests are added. A discovered-test count is not a passing-test count. Record the exact command, environment, and pass/skip/fail/error totals for each verification gate.

## License

This project is licensed under the MIT License. Princess Connect! Re:Dive and its character assets are trademarks and copyright of Cygames, Inc.
