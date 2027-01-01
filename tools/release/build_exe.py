"""Build one Windows desktop executable from tracked runtime resources."""
import subprocess
import sys
from pathlib import Path

from . import DIST, ROOT, git, read_repo_version


def build() -> None:
    if sys.platform != "win32" or sys.maxsize <= 2**32:
        raise SystemExit("Use a 64-bit Windows Python interpreter.")
    name = f"Misora-Editor_v{read_repo_version()}"
    args = [
        sys.executable, "-B", "-m", "PyInstaller", "--onefile", "--windowed",
        "--noupx", "--clean", "--noconfirm", "--name", name,
        "--icon", "assets/misora.ico", "--distpath", str(DIST),
        "--paths", str(ROOT), "--exclude-module", "misora",
        # No Unity audio export or proprietary FMOD binaries in the editor.
        "--exclude-module", "UnityPy.export", "--exclude-module", "pyfmodex",
        "--exclude-module", "fmod_toolkit", "--collect-data", "UnityPy",
        "--collect-data", "archspec", "--recursive-copy-metadata", "UnityPy",
        "--add-data", f"{sys.base_prefix}/LICENSE.txt:licenses/python",
    ]
    # The boot guard, version readers and isolated workers open actual files.
    files = [
        "__init__.py", "LICENSE", "core/glossary_v4/LICENSE", "core/boot_guard.py",
        "core/mtl_plugins/atlas_worker.py", "core/story_worker.py",
        "assets/misora.ico", "assets/Service.gif", "assets/banner.jpg", "assets/global_reference.json",
    ]
    for rel in git("ls-files", "-z", "--", "assets/icons", "assets/Splash_*.jpg").split("\0"):
        if rel and Path(rel).suffix.lower() in {".png", ".jpg"}:
            files.append(rel)
    for rel in files:
        args.extend(["--add-data", f"{rel}:{Path(rel).parent.as_posix()}"])
    subprocess.run([*args, "misora.py"], cwd=ROOT, check=True)


if __name__ == "__main__":
    build()
