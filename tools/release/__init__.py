"""Build and publish Misora without importing the desktop application."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "dist"
VERSION_RE = r"\d+\.\d+\.\d+(?:\.\d+)?(?:-[0-9A-Za-z.-]+)?"


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf-8").strip()


def read_repo_version() -> str:
    source = (ROOT / "__init__.py").read_text(encoding="utf-8-sig")
    assignments = re.findall(r"^[ \t]*__version__\b.*$", source, re.MULTILINE)
    match = re.fullmatch(r'__version__[ \t]*=[ \t]*"([0-9]+\.[0-9]+\.[0-9]+)"[ \t]*',
                         assignments[0]) if len(assignments) == 1 else None
    if not match:
        raise ValueError("Expected exactly one public X.Y.Z version in root __init__.py")
    return match[1]
