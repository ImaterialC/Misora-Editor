"""Build and publish Misora without importing the desktop application."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "dist"


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf-8").strip()


def read_repo_version() -> str:
    source = (ROOT / "__init__.py").read_text(encoding="utf-8-sig")
    versions = re.findall(r'^__version__\s*=\s*"(\d+\.\d+\.\d+)"\s*$', source, re.MULTILINE)
    if len(versions) != 1:
        raise ValueError("Expected one three-part version in root __init__.py")
    return versions[0]
