"""Consolidated headless architecture boundary guards for Misora Editor.

Replaces the 13 historical DEF-10 extraction test files (test_mod_01..13) with
fast in-process AST/structural checks requiring zero subprocesses and zero Tk roots.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

EXPECTED_MIXIN_MRO: tuple[str, ...] = (
    "ChromeMixin",
    "PanelsMixin",
    "BottomDockMixin",
    "SideDrawerMixin",
    "SpeakerAutocompleteMixin",
    "AllScriptViewMixin",
    "ShellIntegrationMixin",
    "MtlDrawerMixin",
    "SearchReplaceMixin",
)


class TestArchitectureGuard(unittest.TestCase):
    def test_ui_package_zero_module_scope_import_misora(self) -> None:
        ui_files = sorted((REPO_ROOT / "ui").rglob("*.py"))
        self.assertGreater(len(ui_files), 0)
        for path in ui_files:
            rel = path.relative_to(REPO_ROOT).as_posix()
            tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=rel)
            for node in tree.body:
                if isinstance(node, ast.Import):
                    self.assertFalse(
                        any(alias.name.split(".")[0] == "misora" for alias in node.names),
                        f"Module-scope `import misora` forbidden in {rel}",
                    )
                elif isinstance(node, ast.ImportFrom):
                    self.assertNotEqual(
                        (node.module or "").split(".")[0],
                        "misora",
                        f"Module-scope `from misora` forbidden in {rel}",
                    )

    def test_pure_modules_boundary_guards(self) -> None:
        ruby_src = (REPO_ROOT / "ui" / "ruby_layout.py").read_text(encoding="utf-8-sig")
        ruby_tree = ast.parse(ruby_src, filename="ui/ruby_layout.py")
        for node in ast.walk(ruby_tree):
            if isinstance(node, ast.Import):
                self.assertFalse(
                    any(a.name.split(".")[0] == "tkinter" for a in node.names),
                    "ui/ruby_layout.py must remain tkinter-free",
                )
            elif isinstance(node, ast.ImportFrom):
                self.assertNotEqual(
                    (node.module or "").split(".")[0],
                    "tkinter",
                    "ui/ruby_layout.py must remain tkinter-free",
                )

        worker_src = (REPO_ROOT / "core" / "story_worker.py").read_text(encoding="utf-8-sig")
        worker_tree = ast.parse(worker_src, filename="core/story_worker.py")
        for node in ast.walk(worker_tree):
            if isinstance(node, ast.Import):
                self.assertFalse(
                    any(a.name.split(".")[0] == "core" for a in node.names),
                    "core/story_worker.py must remain standalone (zero core.* imports)",
                )
            elif isinstance(node, ast.ImportFrom):
                self.assertNotEqual(
                    (node.module or "").split(".")[0],
                    "core",
                    "core/story_worker.py must remain standalone (zero core.* imports)",
                )

    def test_misora_app_mixin_mro_lock(self) -> None:
        tree = ast.parse(
            (REPO_ROOT / "misora.py").read_text(encoding="utf-8-sig"),
            filename="misora.py",
        )
        cls_node = next(
            (n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MisoraApp"),
            None,
        )
        self.assertIsNotNone(cls_node, "MisoraApp class definition not found in misora.py")
        bases = []
        for base in cls_node.bases:
            if isinstance(base, ast.Name):
                bases.append(base.id)
            elif isinstance(base, ast.Attribute):
                bases.append(base.attr)
        self.assertEqual(tuple(bases), (*EXPECTED_MIXIN_MRO, "Tk"))

    def test_symbol_indexer_includes_ui_and_core(self) -> None:
        from tools.generate_symbol_index import INDEXED_PATHSPECS, indexed_paths

        specs = set(INDEXED_PATHSPECS)
        for required in ("__init__.py", "misora.py", ":(glob)core/**/*.py", ":(glob)ui/**/*.py"):
            self.assertIn(required, specs)
        paths = set(indexed_paths(REPO_ROOT))
        for module in ("word_wrap.py", "mecab/formatter.py", "glossary_v4/masking.py", "mtl_plugins/sugoi_plugin.py"):
            self.assertIn(REPO_ROOT / "core" / module, paths)

    def test_index_guard_rejects_nested_scratch_sources(self):
        import subprocess
        import tempfile
        from tools.generate_symbol_index import check_clean_indexed_sources

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            scratch = root / "core" / "scratch"
            scratch.mkdir(parents=True)
            (scratch / "local.py").write_text("", encoding="utf-8")
            for ignore in ("", "core/scratch/"):
                (root / ".gitignore").write_text(ignore, encoding="utf-8")
                with self.assertRaisesRegex(RuntimeError, "local.py"):
                    check_clean_indexed_sources(root)


if __name__ == "__main__":
    unittest.main()
