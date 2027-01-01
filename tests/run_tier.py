"""Risk-tiered unittest runner for Misora Editor.

Tiers:
- Tier 0 (smoke-only): config defaults, icons/visual assets, docs and launchers.
  Compile + hygiene + JSON/asset smoke
  run in CI; unit tests are skipped.
- Tier 1 (core safety): architecture boundary guards, core data/binary/AST/XUAT
  integrity, Undo/Replace/Save kernels, security hardening, CSIF codec, Unicode
  search, and release automation contracts.
- Tier 2 (subsystems, parsers, CLI & UI mixins): Tier 1 + Story CLI/workflow,
  Glossary v4, Subtitles, LipSyncOthers, Bundle Integrity/Inspection, offline
  MTL/ATLAS/MeCab contracts, Ruler/Snapshot/Presets, and UI mixin regressions.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import unittest
from pathlib import Path

TIER1_MODULES: tuple[str, ...] = (
    "tests.test_architecture_guard",
    "tests.test_bugfix_w1a_core_data_safety",
    "tests.test_bugfix_w1b_replace_undo_save_kernel",
    "tests.test_bugfix_w3b_audit_hardening",
    "tests.test_stab_w1_04_v2_empty_and_inject_contract",
    "tests.test_stab_w1_05_ast_voice_span",
    "tests.test_stab_w1_06_xuat_mixed_eol_safety",
    "tests.test_stab_w1_07_xuat_norm_escape_index",
    "tests.test_stab_w1_09_jpkey_provenance_xuat_clear",
    "tests.test_stab_w1_10_batch_rawbytes_mock_deepcopy",
    "tests.test_stab_w1_11_bundle_external_fingerprint",
    "tests.test_script_codec",
    "tests.test_s9a_search_unicode",
    "tests.test_release",
)

TIER2_MODULES: tuple[str, ...] = (
    "tests.test_story_family",
    "tests.test_story_workflow_headless_contract",
    "tests.test_story_cli_resilience_and_ui",
    "tests.test_glossary_v4_core",
    "tests.test_glossary_desktop",
    "tests.test_glossary_desktop_preferences",
    "tests.test_sub01_subtitle_model_and_codecs",
    "tests.test_sub01_subtitle_io_and_search",
    "tests.test_sub02_subtitle_workspace_ui",
    "tests.test_lipsync_others_io",
    "tests.test_lipsync_editor_integration",
    "tests.test_v162_integrity_and_translation_inspection",
    "tests.test_v161_headless_contract",
    "tests.test_pa01_layout_helpers",
    "tests.test_pa02a_headless_contract",
    "tests.test_pa03_headless_contract",
    "tests.test_pa04_headless_contract",
    "tests.test_pa05a_headless_contract",
    "tests.test_pa05b_headless_contract",
    "tests.test_mecab_ruby_headless_contract",
    "tests.test_bugfix_w2a_search_engine_mixin",
    "tests.test_bugfix_w2b_mtl_concurrency_drawer",
    "tests.test_bugfix_w3a_ui_shell_codec",
)

_TIER0_PREFIXES: tuple[str, ...] = (
    "docs/",
    "assets/",
    ".agents/",
    "Reports/",
)

_TIER0_SUFFIXES: tuple[str, ...] = (
    ".md",
    ".txt",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".svg",
    ".ttf",
    ".otf",
    ".bat",
)

_TIER0_EXACT: frozenset[str] = frozenset(
    {
        "misora_config.default.json",
        "LICENSE",
        ".gitignore",
        ".gitattributes",
        ".gdrive-sync-filter",
        ".github/FUNDING.yml",
        ".github/copilot-instructions.md",
    }
)

_TIER2_PREFIXES: tuple[str, ...] = (
    "ui/",
    "core/story_",
    "core/glossary_",
    "core/subtitle_",
    "core/lipsync_",
    "core/bundle_integrity.py",
    "core/translation_inspector.py",
    "core/installed_bundles.py",
    "core/mtl_",
    "core/mecab/",
    "core/ruler_tiers.py",
    "core/adv_",
    "core/original_snapshot.py",
    "core/raw_text_snapshot.py",
    "core/boot_guard.py",
    "core/tier2_backup.py",
    "core/ai_prompt_presets.py",
    "tests/test_story_",
    "tests/test_glossary_",
    "tests/test_sub",
    "tests/test_lipsync_",
    "tests/test_v16",
    "tests/test_pa0",
    "tests/test_mecab_",
    "tests/test_bugfix_w2",
    "tests/test_bugfix_w3a_",
)

_TIER2_EXACT: frozenset[str] = frozenset(
    {
        "__init__.py",
        "misora.py",
        "core/search_engine.py",
        "core/inject_workflow.py",
        "tools/generate_symbol_index.py",
        ".github/workflows/release.yml",
        ".github/workflows/ci-headless.yml",
        "tests/run_tier.py",
    }
)

_ZERO_SHA = "0" * 40


def classify_path(raw_path: str) -> int:
    path = raw_path.strip().replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    if not path:
        return 0
    if Path(path).name.lower().startswith("requirements") and path.lower().endswith(".txt"):
        return 1
    if (
        path in _TIER0_EXACT
        or path.startswith(_TIER0_PREFIXES)
        or path.lower().endswith(_TIER0_SUFFIXES)
    ):
        return 0
    if path in _TIER2_EXACT or path.startswith(_TIER2_PREFIXES):
        return 2
    return 1


def detect_changed_files(base: str | None) -> list[str] | None:
    candidates: list[list[str]] = []
    cleaned_base = (base or "").strip()
    if cleaned_base and cleaned_base != _ZERO_SHA:
        candidates.append(["git", "diff", "--name-only", f"{cleaned_base}...HEAD"])
        candidates.append(["git", "diff", "--name-only", cleaned_base, "HEAD"])
    else:
        return None

    for cmd in candidates:
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        except OSError:
            return None
        if proc.returncode == 0:
            files = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
            if files:
                return files
    return None


def resolve_tier(requested: str, base: str | None) -> tuple[str, list[str] | None]:
    if requested != "auto":
        return requested, None
    # A docs/index push can be the first successful run for an untagged release.
    if os.environ.get("RELEASE_PUSH") == "true":
        from tools.release import git, read_repo_version
        tag = "v" + read_repo_version()
        if git("tag", "--list", tag) != tag:
            return "2", None
    changed = detect_changed_files(base)
    if not changed:
        return "2", None
    level = max(classify_path(p) for p in changed)
    return str(level), changed


def build_suite(tier: str) -> unittest.TestSuite:
    loader = unittest.defaultTestLoader
    if tier == "1":
        return loader.loadTestsFromNames(list(TIER1_MODULES))
    if tier == "2":
        return loader.loadTestsFromNames(list(TIER1_MODULES) + list(TIER2_MODULES))
    if tier == "all":
        tests_dir = Path(__file__).resolve().parent
        return loader.discover(str(tests_dir), pattern="test_*.py")
    return unittest.TestSuite()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Misora Editor tests by risk tier.")
    parser.add_argument(
        "--tier",
        choices=("auto", "0", "1", "2", "all"),
        default=os.environ.get("TEST_TIER") or "auto",
        help="Tier to execute (default: $TEST_TIER or auto from git diff).",
    )
    parser.add_argument(
        "--base",
        default=os.environ.get("BASE_SHA", ""),
        help="Base git ref/SHA for --tier auto (default: $BASE_SHA).",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Verbose unittest output.",
    )
    args = parser.parse_args(argv)

    tier, changed = resolve_tier(args.tier, args.base)
    if changed is not None:
        print(f"[run_tier] Auto-detected tier {tier} from {len(changed)} changed file(s).")
    else:
        print(f"[run_tier] Selected tier {tier}.")

    if tier == "0":
        print(
            "[run_tier] Tier 0 (smoke-only): skipping unit tests for "
            "config/asset/docs-only change."
        )
        return 0

    suite = build_suite(tier)
    runner = unittest.TextTestRunner(verbosity=2 if args.verbose else 1)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
