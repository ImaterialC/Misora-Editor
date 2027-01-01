"""Generate release notes and Discord metadata for the exact checked-out commit."""
import hashlib
import json
import os
import re
from pathlib import Path

from . import DIST, ROOT, VERSION_RE, git, read_repo_version


def previous_tag() -> str:
    for tag in git("tag", "--merged", "HEAD^", "--sort=-version:refname", "-l", "v*").splitlines():
        if re.fullmatch(rf"v{VERSION_RE}", tag):
            return tag
    return ""


def changes(version: str, previous: str) -> str:
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8-sig")
    section = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## |\Z)", log, re.MULTILINE | re.DOTALL)
    if section and section[1].strip():
        return section[1].strip()
    commits = git("log", "--no-merges", "-30", "--format=- %s",
                  f"{previous}..HEAD" if previous else "HEAD")
    return commits or f"- {git('log', '-1', '--format=%s')}"


def highlights(body: str) -> list[str]:
    rows = [s.strip() for s in body.splitlines() if s.strip()]
    bullets = [s[2:] for s in rows if s.startswith(("- ", "* "))]
    return bullets or [s for s in rows if not s.startswith(("#", "<", "|"))]


def context(body: str) -> str:
    for name, pattern in (
        ("Critical", r"\b(critical|security|breaking change|data loss)\b"),
        ("Discord", r"\b(discord|webhooks?)\b"),
        ("Major", r"\b(major|overhaul)\b"),
        ("AutoStory", r"\b(auto.?story|story cli|story workflow)\b"),
        ("MTL", r"\b(mtl|translator|atlas|sugoi)\b"),
        ("UI", r"\b(ui|ux|dialog|layout|preview)\b"),
        ("Bugfix", r"\b(fix(es|ed)?|bugfix|repair)\b"),
        ("Maintenance", r"\b(chore|maintenance|refactor|build|ci)\b"),
    ):
        if re.search(pattern, body, re.IGNORECASE):
            return name
    return "Default"


def generate() -> None:
    version = read_repo_version()
    tag = "v" + version
    prev = previous_tag()
    base = "https://github.com/" + os.environ["GITHUB_REPOSITORY"]
    exe = DIST / f"Misora-Editor_{tag}.exe"
    with exe.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    download = f"{base}/releases/download/{tag}/{exe.name}"
    compare = f"{base}/compare/{prev}...{tag}" if prev else f"{base}/commits/{tag}"
    body = changes(version, prev)
    note = os.getenv("SMALL_NOTE", "").strip()
    if len(note) > 500:
        raise ValueError("The optional release note must fit in 500 characters.")
    header = (
        f"## Misora: Story Editor {tag}\n\n"
        f"**[Download Windows x64 · {exe.name}]({download})** "
        f"({exe.stat().st_size / 2**20:.1f} MiB, unsigned)\n\n"
        f"SHA-256: {digest}\n\n[Compare changes]({compare})\n\n"
        + (f"{note}\n\n" if note else "") + "## What's changed\n\n"
    )
    items = highlights(body)
    kind = context(note + "\n" + body)
    if len((header + body).encode()) > 120_000 or body.count("<details") != body.count("</details>"):
        body = f"[Full changelog]({base}/blob/{tag}/CHANGELOG.md) · [All commits]({compare})"
    (DIST / "RELEASE_NOTE").write_text(header + body + "\n", encoding="utf-8")
    meta = {"tag": tag, "previous": prev, "release": f"{base}/releases/tag/{tag}",
                "download": download, "compare": compare, "note": note, "context": kind,
                "highlights": items[:5], "sha256": digest}
    (DIST / "RELEASE_META.json").write_text(json.dumps(meta), encoding="utf-8")


def published_release(event_path: Path) -> dict:
    """Handle releases created directly on GitHub, including nonstandard tags."""
    release = json.loads(event_path.read_text(encoding="utf-8"))["release"]
    body = release.get("body") or release.get("name") or release["tag_name"]
    download = next((a["browser_download_url"] for a in release["assets"]
                     if a["name"].lower().endswith(".exe") and a["state"] == "uploaded"), "")
    return {"tag": release["tag_name"], "previous": "", "release": release["html_url"],
                "download": download, "compare": "", "note": "", "context": context(body),
                "highlights": highlights(body)[:5]}


if __name__ == "__main__":
    generate()
