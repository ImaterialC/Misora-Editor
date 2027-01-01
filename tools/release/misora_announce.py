"""Render a preview or deliver one Misora announcement after publication."""
import argparse
import hashlib
import json
import os
import re
import time
from datetime import date, datetime, timedelta, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import DIST
from .release_notes import published_release

WIB = timezone(timedelta(hours=7))
AVATAR = "https://raw.githubusercontent.com/ImaterialC/Misora-Editor/main/assets/fav_push_notif_118201.png"


def greeting(meta: dict, today: date) -> str:
    data = json.loads(Path(__file__).with_name("misora_greetings.json").read_text(encoding="utf-8"))
    # Rotate consecutive patch releases without storing history on the runner.
    version = re.fullmatch(r"v?(\d+\.\d+)\.(\d+)", meta["tag"])
    series = version[1] if version else meta["tag"]
    seed = int.from_bytes(hashlib.sha256(series.encode()).digest(), "big")
    if version:
        seed += int(version[2])
    lines = data["contexts"][meta["context"]]
    intro = os.getenv("MISORA_MESSAGE", "").strip()
    if not intro or intro == "auto":
        intro = lines[seed % len(lines)].format(**{k: v["en"] for k, v in data["serifu"].items()})
    events = []
    for mmdd, before, early, actual, late in data["birthdays"]:
        delta = (today - date.fromisoformat(f"{today.year}-{mmdd}")).days
        if -before <= delta < 0:
            events.append(early)
        elif delta == 0:
            events.append(actual)
        elif delta == 1 and late:
            events.append(late)
    event = data["calendar"].get(today.strftime("%m-%d"))
    if event:
        events.append(event.format(sky=data["serifu"]["sky"]["en"]))
    elif not events and meta["context"] != "Critical" and seed % 3 == 0:
        events.append(data["seasons"][today.month % 12 // 3])
    return "\n".join([intro, *events])


def units(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def clip(text: str, budget: int) -> str:
    text = text.encode("utf-16-le", "replace").decode("utf-16-le")
    if units(text) <= budget:
        return text
    return text.encode("utf-16-le")[:2 * (budget - 1)].decode("utf-16-le", "ignore").rstrip() + "…"


def payload(meta: dict, today: date) -> dict:
    role = os.getenv("MISORA_DISCORD_ROLE_ID", "").strip()
    if role and not re.fullmatch(r"[0-9]{15,20}", role):
        raise ValueError("Invalid MISORA_DISCORD_ROLE_ID")
    lead = (f"📌 <@&{role}>\n" if role else "") + clip(greeting(meta, today), 480)
    heading = f"## Misora: Story Editor — {meta['tag']}"
    if meta["context"] == "Critical":
        heading += "\n⚠️ **Important update**"
    if meta["note"]:
        heading += "\n" + clip(meta["note"], 500)
    footer = [f"📣 [Release](<{meta['release']}>)"]
    if meta["download"]:
        footer.append(f"📥 [Download EXE](<{meta['download']}>)")
    if meta["compare"]:
        footer.append(f"↔️ [Compare](<{meta['compare']}>)")
    prefix = f"{lead}\n\n{heading}\n"
    suffix = "\n\n### " + " | ".join(footer)
    budget = 2000 - units(prefix + suffix)
    if budget < 80:
        raise ValueError("Shorten the optional note or release URLs.")
    items = meta["highlights"] or ["See the release notes for details."]
    summary = "\n".join("- " + clip(" ".join(item.split()), 260) for item in items[:4])
    content = prefix + clip(summary, budget) + suffix
    return {
        "username": "Misora", "content": content,
        "avatar_url": os.getenv("MISORA_DISCORD_AVATAR_URL", "").strip() or AVATAR,
        "allowed_mentions": {"parse": [], "roles": [role] if role else []},
    }


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _retry_delay(error: HTTPError) -> float:
    value = (error.headers or {}).get("Retry-After")
    try:
        if value is None:
            body = json.load(error)
            value = body.get("retry_after") if isinstance(body, dict) else None
        return min(10.0, max(0.5, float(value)))
    except (ValueError, TypeError, OverflowError):
        return 1.0


def send(message: dict) -> None:
    secret = os.getenv("MISORA_DISCORD_WEBHOOK", "").strip() or os.getenv("DISCORD_WEBHOOK", "").strip()
    if not secret:
        print("::warning::No Misora webhook configured. Discord notification skipped.")
        return
    try:
        url = urlsplit(secret)
        if (url.scheme != "https" or url.netloc not in {"discord.com", "discordapp.com"}
                or not re.fullmatch(r"/api/(?:v\d+/)?webhooks/\d+/[\w.-]+", url.path)):
            raise ValueError
        query = dict(parse_qsl(url.query))
        query["wait"] = "true"
        request = Request(url._replace(query=urlencode(query)).geturl(),
                          data=json.dumps(message).encode(),
                          headers={"Content-Type": "application/json",
                                   "User-Agent": "Misora-Editor-Release/1.0"})
        opener = build_opener(NoRedirect)
        for attempt in range(3):
            try:
                with opener.open(request, timeout=20) as response:
                    if not json.load(response).get("id"):
                        raise ValueError
                break
            except HTTPError as error:
                with error:
                    if error.code != 429 or attempt == 2:
                        raise SystemExit(
                            f"Discord returned HTTP {error.code}. Check the published release before retrying."
                        ) from None
                    delay = _retry_delay(error)
                time.sleep(delay)
    except (OSError, ValueError, HTTPException):
        raise SystemExit("Discord delivery unconfirmed. Check the channel before retrying.") from None
    print("Discord confirmed delivery.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--event", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--send", action="store_true")
    args = parser.parse_args()
    meta = (published_release(args.event) if args.event else
            json.loads((DIST / "RELEASE_META.json").read_text(encoding="utf-8")))
    message = payload(meta, datetime.now(WIB).date())
    if args.dry_run:
        (DIST / "DISCORD_PREVIEW.txt").write_text(message["content"], encoding="utf-8")
    else:
        send(message)


if __name__ == "__main__":
    main()
