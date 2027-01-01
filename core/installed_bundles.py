"""Read-only inventory and validated, addressable views shared by the installed tools."""
from __future__ import annotations

import hashlib
import os
import re
import time
import unicodedata
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from . import bundle_io, continuation_box, lipsync_others, story_config as config
from . import story_packet, story_parallel as _parallel, story_resilience as _resilience, story_worker as worker, subtitle_io
from .monobehaviour_io import validate_finite_typetree
from .story_bundle import _read_bundle_bytes_with_fingerprint
from .story_family import ADV, LIPSYNC, MOVIE, FAMILIES, Family, installed_identity, matches_asset
from .story_files import ensure_safe_directory


def stamp(path):
    try:
        st = config.checked(path).stat()
    except FileNotFoundError:
        return None
    return (st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_dev, st.st_ino)


def read(path, expected=None):
    data, fp = _read_bundle_bytes_with_fingerprint(path)
    if expected is not None and fp.sha256 != expected:
        raise ValueError(f"Changed since scan: {path}")
    return data, fp.sha256


@dataclass(frozen=True)
class Source:
    path: Path
    version: str | None
    md5: str | None
    stat: tuple | None
    listed: bool

    @property
    def signature(self):
        return worker.digest(worker.encode([str(self.path), self.version, self.md5, self.stat,
                                            self.listed]))


@dataclass(frozen=True)
class Candidate:
    path: Path
    relative: Path
    family: Family
    sid: str
    duplicate: bool
    source: Source | None

    @property
    def canonical(self):
        return self.path.with_name(self.family.filename(self.sid))

    @property
    def misnamed(self):
        return self.path.name.casefold() != self.canonical.name


@dataclass(frozen=True)
class Slot:
    key: str
    role: str
    text: str
    index: int
    arg: int = 0
    box: int | None = None
    segment: int = 0
    continuation: bool = False

    @property
    def blank(self):
        return not self.text.strip()


@dataclass(frozen=True)
class View:
    sha: str
    asset: str
    path_id: int
    layout: str
    others: str
    slots: tuple[Slot, ...]
    hazards: tuple[str, ...]

    def differences(self, other):
        return tuple(k for k in ("asset", "path_id", "layout", "others")
                     if getattr(self, k) != getattr(other, k))


def _number(value):
    return re.fullmatch(r"[+-]?\d+", unicodedata.normalize("NFKC", value.strip()))


def _adv(doc):
    locations = {seg.record.uid: (box_id, seg_id)
                 for box_id, box in enumerate(doc.boxes, 1)
                 for seg_id, seg in enumerate(box.segs)}
    layout, slots = [], []
    for i, rec in enumerate(doc.records):
        if getattr(rec, "_pa04_owner_uid", None) is not None:
            continue
        artificial = continuation_box.is_continuation_record(rec)
        ordinal = f"extra{i}" if artificial else str(len(layout))
        args = list(rec.args)
        box, segment = locations.get(rec.uid, (None, 0))
        fields = {}
        if rec.cmd_name == "print":
            if len(args) < 2:
                raise ValueError(f"Malformed PRINT at record {i}")
            fields = {0: "label", 1: "dialogue"}
        elif rec.cmd_name == "tag":
            if not args:
                raise ValueError(f"Malformed TAG at record {i}")
            fields = {0: "narration"}
        elif args and rec.cmd_id in story_packet.META and not _number(args[0]):
            box = 0
            fields = {0: story_packet.META[rec.cmd_id]}
        elif rec.cmd_id == 11 and len(args) == 2 and _number(args[1]) and not _number(args[0]):
            fields = {0: "choice"}
        elif rec.cmd_id == 100 and len(args) == 1 and not _number(args[0]):
            fields = {0: "location"}
        for arg, role in fields.items():
            slots.append(Slot(f"{ordinal}:{arg}:{role}", role, args[arg], i, arg, box,
                              segment, artificial))
            args[arg] = None
        if not artificial:
            layout.append((rec.cmd_id, args))
    return layout, slots


def _mono(doc, family):
    tree = doc.to_typetree()
    validate_finite_typetree(tree)
    if family is MOVIE:
        subtitle_io.verify_subtitle_typetree(doc._raw_typetree, tree)
    elif tree != doc._raw_typetree:
        raise ValueError("LipSync TypeTree round-trip mismatch")
    slots = []
    for i, row in enumerate(tree["recordList"]):
        if family is LIPSYNC and lipsync_others._is_disabled(row.get("is_enable")):
            continue
        field = "text" if family is MOVIE else "lines"
        text = row[field]
        if family is LIPSYNC and lipsync_others.is_placeholder_lines(text):
            text = ""
        slots.append(Slot(f"{i}:{field}", family.name, text, i, box=i + 1))
        row[field] = None
    return tree, slots


_COLOR = re.compile(r"\[(?:[0-9a-f]{6,8}(?:[,-][0-9a-f]{6,8})?|-)\]", re.I)
_PAIRED = re.compile(r"\[(/?)(b|i|u|s|sub|sup|c|size|color|url)(?:=[^\]\r\n]*)?\]", re.I)
_MARKUP = re.compile(f"{_PAIRED.pattern}|{_COLOR.pattern}", re.I)


def hazards(text):
    if worker.LEAK.search(text):
        yield "XU003"
    try:
        worker.check_ruby(text)
    except ValueError as exc:
        yield str(exc)
    if re.search(r"\[/?rub(?::[^\]\r\n]*)?(?:$|[\r\n])|\[rub:\s*\]", text, re.I):
        yield "unfinished ruby"
    stack = []
    colors = []
    for match in _MARKUP.finditer(text.casefold()):
        close, tag = match.groups()
        if tag is None:
            if match[0] != "[-]":
                colors.append("hex")
                continue
            if not colors:
                yield "unbalanced NGUI color"
                return
            if colors[-1] == "hex":
                colors.pop()
                continue
            close, tag = "/", "color"
        if not close:
            stack.append(tag)
            if tag == "color":
                colors.append(tag)
        elif not stack or stack.pop() != tag or (tag == "color" and colors.pop() != tag):
            yield "mismatched NGUI tags"
            return
    if stack:
        yield "unclosed NGUI tags"
    if "hex" in colors:
        yield "unbalanced NGUI color"


@contextmanager
def opened(path, family, sid):
    if family is not LIPSYNC:
        with story_packet.opened(path, family, sid) as loaded:
            yield loaded
        return
    doc, env, obj, name, fp = lipsync_others.load_bundle_lipsync_with_fingerprint(
        path, require_japanese=False, allow_empty=True)
    try:
        if f"{doc.meta.category}_{doc.meta.asset_id}" != sid:
            raise ValueError("LipSync identity mismatch")
        yield SimpleNamespace(doc=doc, env=env, mb_obj=obj, asset_name=name, fingerprint=fp)
    finally:
        bundle_io.dispose_unity_env(env)


def describe(loaded, family, sid, registry=None):
    sha = loaded.fingerprint.sha256
    if not matches_asset(family, sid, loaded.asset_name):
        raise ValueError(f"Expected {sid}, found m_Name={loaded.asset_name!r}")
    target = loaded.text_asset_obj if family is ADV else loaded.mb_obj
    pid = target.path_id
    if type(pid) is not int or not -(2**63) <= pid < 2**63:
        raise ValueError("Invalid signed 64-bit path_id")
    target_key = bundle_io._obj_key(target)
    others, seen = {}, set()
    for obj in loaded.env.objects:
        key = bundle_io._obj_key(obj)
        if key in seen:
            raise ValueError(f"Ambiguous Unity object {key}")
        seen.add(key)
        if key != target_key:
            others[repr(key)] = worker.digest(bundle_io._get_raw_bytes(obj))
    if target_key not in seen:
        raise ValueError("Missing Unity target")
    doc = loaded.doc
    if family is ADV:
        if registry:
            continuation_box.restore_artificial_box_tags(
                config.checked(registry), sha, doc, is_bundle=True)
        layout, slots = _adv(doc)
        texts = (arg for r in doc.records for arg in r.args)
    else:
        layout, slots = _mono(doc, family)
        field = "text" if family is MOVIE else "lines"
        texts = (row[field] for row in doc._raw_typetree["recordList"])
    issues = tuple(sorted({issue for text in texts for issue in hazards(text)}))
    return View(sha, loaded.asset_name, pid, worker.digest(worker.encode(layout)),
                worker.digest(worker.encode(sorted(others.items()))), tuple(slots), issues)


def inspect_file(item, path, registry=None, *, source=None, expected=None):
    data, sha = read(path, expected)
    if not data.startswith((b"UnityFS\0", b"UnityRaw\0", b"UnityWeb\0")):
        raise ValueError("Empty or invalid Unity container")
    if source:
        current = stamp(path)
        # Keep ctime in cache keys. Accept ctime-only churn during a scan
        # only when the manifest below independently confirms the bytes.
        if current != source.stat and not (
            source.md5 and current and source.stat
            and current[:2] == source.stat[:2] and current[3:] == source.stat[3:]
        ):
            raise ValueError("CDN file changed during scan")
        if source.md5 and hashlib.md5(data, usedforsecurity=False).hexdigest() != source.md5.lower():
            raise ValueError("CDN manifest hash mismatch")
    with opened(path, item.family, item.sid) as loaded:
        if loaded.fingerprint.sha256 != sha:
            raise ValueError("Bundle changed during load")
        return describe(loaded, item.family, item.sid, registry)


class Audit:
    """One scan session. Only the coordinator calls progress or publishes changes."""

    def __init__(self, paths, *, config_path=None, backup_dir=None, progress=print,
                 cancel_event=None, workers=None, resources=None,
                 item_timeout=_resilience.DEFAULT_AUDIT_ITEM_TIMEOUT):
        self.paths = paths
        if not paths.translation_root and not resources:
            raise ValueError("Configure the translation root first")
        self.resources = config.checked(resources or paths.translation_root / config._RESOURCES)
        self.read_only = self.resources.name.casefold() != "redirectedresources"
        app = config_path.parent if config_path else config._REPO_ROOT
        self.registry = app / "misora_artificial_boxes.json"
        self.backups = config.checked(Path(backup_dir or config._REPO_ROOT / "backups").absolute())
        self.state = config.checked(paths.work_dir / ".local" if paths.work_dir else app)
        self.progress = progress or (lambda message: None)
        self.cancel_event = cancel_event
        if workers is None:
            self.workers = _parallel.default_cpu_workers(getattr(paths, "workers", 0))
        else:
            self.workers = min(max(8, os.cpu_count() or 8), max(1, int(workers)))
        self.item_timeout = max(0.05, float(item_timeout))
        if self.read_only:
            return  # Arbitrary inspection folders never publish files or ledger entries.
        for root in (paths.translation_root, self.resources, paths.cdn_root):
            if root and any(config._paths_overlap_resolved(p, root)
                            for p in (self.backups, self.state)):
                raise ValueError("Backups and workflow state must be separate from TL and CDN")
        if paths.cdn_root and any(config._paths_overlap_resolved(paths.cdn_root, root)
                                  for root in (paths.translation_root, self.resources) if root):
            raise ValueError("CDN and translation roots overlap")

    @property
    def cancelled(self):
        return self.cancel_event is not None and self.cancel_event.is_set()

    def _inventory(self, family):
        cdn = self.paths.cdn_root
        if not cdn:
            return None, {}, {}
        version, hashes, paths = config._load_kyouka_inventory(self.state, cdn, family)
        manifest = self.paths.manifest
        pinned = manifest and (manifest.name == family.manifest or
                               manifest.name not in {f.manifest for f in FAMILIES.values()})
        if not pinned:
            try:
                manifest = config._latest_manifest(cdn, family)
            except ValueError:
                manifest = None
        if manifest and (pinned or not version or int(manifest.parent.name) > int(version)):
            version = manifest.parent.name
            latest = config.manifest_rows(config.checked(manifest), family)
            paths = {sid: rel for sid, rel in paths.items() if latest.get(sid) == hashes[sid]}
            hashes = latest
        return version, hashes, paths

    def source(self, family, sid, inventory=None):
        cdn = self.paths.cdn_root
        if not cdn:
            return None
        version, hashes, paths = inventory or self._inventory(family)
        path = config._source_path(cdn, family, sid, paths)
        return Source(path, version, hashes.get(sid), stamp(path), version is None or sid in hashes)

    def pristine(self, item):
        src = item.source
        if not src or not src.stat:
            raise ValueError("cdn_missing")
        if not src.listed:
            raise ValueError(f"{item.sid} absent from TruthVersion {src.version}")
        original = inspect_file(item, src.path, source=src)
        if original.hazards:
            raise ValueError("Unsafe CDN content: " + ", ".join(original.hazards))
        return original

    def candidates(self, *, families=None, ids=None, sync_cdn=False, scope=None):
        if sync_cdn and self.read_only:
            raise ValueError("Sync requires an installed resource folder")
        families = tuple(families or FAMILIES.values())
        rows = []
        self.progress("Scanning installed bundles...")
        seen_files = 0
        for path, rel, _ in config.iter_resource_bundles(self.resources, self.cancel_event):
            seen_files += 1
            if seen_files % 250 == 0:
                self.progress(f"Scanning installed bundles... ({seen_files:,} files)")
            identity = installed_identity(path)
            if identity and identity[0] in families and (ids is None or identity[1] in ids):
                rows.append((path, rel, *identity))
        counts = Counter(row[3] for row in rows)
        inventories = {}
        result = []
        sorted_rows = sorted(rows)
        if sorted_rows:
            self.progress(f"Resolving CDN metadata for {len(sorted_rows):,} installed bundles...")
        for idx, (path, rel, family, sid) in enumerate(sorted_rows, 1):
            if self.cancelled:
                break
            if idx % 250 == 0:
                self.progress(f"Resolving CDN metadata... ({idx:,}/{len(sorted_rows):,})")
            # Narrow only after counting aliases across the entire installation.
            if scope is not None and not path.is_relative_to(scope):
                continue
            try:
                if family not in inventories:
                    inventories[family] = self._inventory(family)
                src = self.source(family, sid, inventories[family]) if inventories[family] else None
            except (OSError, ValueError, KeyError, config.StoryError) as exc:
                self.progress(f"CDN unavailable for {family.name}: {exc}")
                inventories[family] = src = None
            result.append(Candidate(path, rel, family, sid, counts[sid] > 1, src))
        missing = [c for c in result if c.source and not c.source.stat]
        if sync_cdn and not self.cancelled:
            if not self.paths.cdn_root:
                self.progress("No CDN configured. Continuing offline.")
            elif missing:
                try:
                    with config.lock(ensure_safe_directory(self.state)):
                        failed = config.sync_cdn(
                            self, families=tuple({c.family for c in missing}),
                            ids={c.sid for c in missing}, missing_only=True,
                            cancel_event=self.cancel_event, progress=self.progress)
                        if failed:
                            self.progress("Kyouka sync incomplete. Checking available files.")
                except (OSError, ValueError, RuntimeError, config.StoryError, KeyError) as exc:
                    self.progress(f"Kyouka unavailable: {exc}")
                return self.candidates(families=families, ids=ids, scope=scope)
        return result

    def parallel(self, items, inspect, *, summary=lambda row: row, timeout_factory=None):
        """Run inspect over items with per-item watchdog timeout and non-deadlocking shutdown."""
        if not items:
            return
        total = len(items)
        pool = ThreadPoolExecutor(max_workers=self.workers)
        aborted = False
        completed_count = 0
        next_idx = 0
        ready: dict[int, object] = {}
        emit_idx = 0
        in_flight: dict[object, tuple[int, object, float]] = {}

        def _submit_more() -> None:
            nonlocal next_idx
            while next_idx < total and len(in_flight) < self.workers and not self.cancelled:
                item = items[next_idx]
                fut = pool.submit(inspect, item)
                in_flight[fut] = (next_idx, item, time.monotonic())
                next_idx += 1

        try:
            _submit_more()
            while in_flight:
                if self.cancelled:
                    aborted = True
                    return
                done, _ = wait(in_flight.keys(), timeout=0.05, return_when=FIRST_COMPLETED)
                now = time.monotonic()
                expired = [
                    (fut, meta) for fut, meta in list(in_flight.items())
                    if (now - meta[2]) >= self.item_timeout
                ]
                for fut, (idx, item, _started) in expired:
                    in_flight.pop(fut, None)
                    fut.cancel()
                    aborted = True
                    err = TimeoutError(
                        f"PARSE_TIMEOUT: exceeded {self.item_timeout:.0f}s "
                        "(possible corrupt bundle or disk I/O stall)"
                    )
                    if timeout_factory is None:
                        raise err
                    ready[idx] = timeout_factory(item, err)
                if self.cancelled:
                    aborted = True
                    return
                for fut in done:
                    if fut in in_flight:
                        idx, _, _ = in_flight.pop(fut)
                        ready[idx] = fut.result()
                if aborted and (in_flight or next_idx < total):
                    # Never return an apparently complete scan after losing a worker.
                    raise TimeoutError("PARSE_TIMEOUT: remaining bundle scan aborted")
                while emit_idx in ready:
                    if self.cancelled:
                        aborted = True
                        return
                    row = ready.pop(emit_idx)
                    emit_idx += 1
                    completed_count += 1
                    result = summary(row)
                    self.progress(f"{completed_count}/{total} {result.item.relative} {result.status}")
                    if self.cancelled:
                        aborted = True
                        return
                    yield row
                _submit_more()
        except BaseException:
            aborted = True
            raise
        finally:
            if aborted or self.cancelled:
                for fut in in_flight:
                    fut.cancel()
            pool.shutdown(wait=not (aborted or self.cancelled), cancel_futures=True)
