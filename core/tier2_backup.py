"""Tier-2 v1 data boundary. No editor, Unity or signature-provider dependencies.

A custodian pin is supplied independently by the caller. A sidecar is never
an enrollment source. File names used for writes are derived from live paths.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import tempfile
import threading
import unicodedata

MAX_BYTES = 64 << 20
_LOCK = threading.RLock()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return sha256(raw).hexdigest()


def canonical_json_bytes(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                      allow_nan=False).encode("ascii")


def compute_group_sha256(group):
    return digest(b"misora.tier2.v1/group\x00" + canonical_json_bytes(group))


def compute_original_payload_sha256(original):
    return digest(b"misora.tier2.v1/original\x00" + canonical_json_bytes(original))


def checked_path(path, *, missing=False):
    """Reject aliases before descent, including hard-linked regular files."""
    path = Path(path)
    require(path.is_absolute() and ".." not in path.parts, "Expected absolute local path")
    if os.name == "nt":
        require(re.fullmatch(r"[A-Za-z]:", path.drive) and not any(
            ":" in part or part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved()
            for part in path.parts[1:]), "Network/device path or alias")
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            if missing:
                return path
            raise
        require(not stat.S_ISLNK(info.st_mode) and
                not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                "Link or reparse point")
        require(stat.S_ISDIR(info.st_mode) or
                (part == path and stat.S_ISREG(info.st_mode) and info.st_nlink == 1),
                "Special file or hard link")
    require(str(path.resolve(strict=True)) == str(path), "Path alias")
    return path


def _logical_path(value):
    require(isinstance(value, str) and value and not PureWindowsPath(value).drive
            and not any(c in value for c in "\\\x00:"), "Invalid logical path")
    parts = value.split("/")
    for part in parts:
        require(part not in ("", ".", "..") and not part.endswith((" ", "."))
                and not PureWindowsPath(part).is_reserved(), "Invalid logical path component")
    return unicodedata.normalize("NFC", value)


def compute_bundle_key(rel_posix_path, *, root=None):
    logical = _logical_path(rel_posix_path)
    parent = checked_path(Path.cwd() if root is None else root)
    for name in rel_posix_path.split("/"):
        folded = unicodedata.normalize("NFC", name).casefold()
        matches = [p.name for p in parent.iterdir()
                   if unicodedata.normalize("NFC", p.name).casefold() == folded]
        if not matches:
            require(root is None, "Missing workspace path")
            break
        require(matches == [name], "Case collision or path alias")
        parent = checked_path(parent / name)
    return digest(logical.encode("utf-8"))


def _pairs(items):
    obj = dict(items)
    require(len(obj) == len(items), "Duplicate JSON key")
    return obj


def _reject_number(token):
    raise ValueError("Expected integer JSON token")


def parse_json(raw):
    require(isinstance(raw, bytes) and len(raw) <= MAX_BYTES, "Invalid input or over 64 MiB")
    text = raw.decode("utf-8", "strict")
    require(not text.startswith("\ufeff"), "BOM is forbidden")
    # Bound container depth before handing the stream to the recursive decoder.
    depth = 0
    quoted = escaped = False
    for char in text:
        if escaped:
            escaped = False
        elif quoted and char == "\\":
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif not quoted:
            if char in "[{":
                depth += 1
                require(depth <= 16, "JSON exceeds 16 levels")
            elif char in "]}":
                depth -= 1
    return json.loads(text, object_pairs_hook=_pairs, parse_constant=_reject_number,
                      parse_float=_reject_number)


def _hash(value):
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value), "Invalid SHA-256")
    return value


def fields(obj, names):
    require(type(obj) is dict and obj.keys() == set(names.split()), "Unexpected or missing fields")
    for name, value in obj.items():
        if name.endswith("_sha256") or name == "bundle_key":
            _hash(value)
        elif name == "path_id":
            require(type(value) is int and -(1 << 63) <= value < 1 << 63, "Invalid path ID")
        elif name in ("asset_id", "key_id", "release_id"):
            require(isinstance(value, str) and value.strip() and "\0" not in value, "Invalid " + name)
        elif name in ("version", "revision"):
            require(type(value) is int and value > 0, "Invalid " + name)
        elif name in ("assets", "boxes", "bindings", "segments"):
            require(type(value) is list and value, "Empty or missing " + name)


def parse_sidecar(raw):
    obj = parse_json(raw)
    fields(obj, "format version bundle_key manifest_sha256 primary_sha256 assets")
    require(obj["format"] == "misora.tier2" and obj["version"] == 1, "Unsupported sidecar")
    names, ids = set(), set()
    for asset in obj["assets"]:
        fields(asset, "asset_id path_id pristine_asset_sha256 committed_asset_sha256 boxes")
        require(asset["asset_id"] not in names and asset["path_id"] not in ids, "Repeated asset")
        names.add(asset["asset_id"])
        ids.add(asset["path_id"])
        seen = set()
        for box in asset["boxes"]:
            fields(box, "source_group_sha256 committed_group_sha256 original_payload_sha256 original")
            source = box["source_group_sha256"]
            require(source not in seen, "Repeated source identity")
            seen.add(source)
            original = box["original"]
            fields(original, "speaker segments")
            require(isinstance(original["speaker"], str), "Invalid speaker")
            for pair in original["segments"]:
                fields(pair, "text raw_break")
                require(all(isinstance(s, str) for s in pair.values()), "Invalid segment")
            require(compute_original_payload_sha256(original) == box["original_payload_sha256"],
                    "Original payload digest mismatch")
    return obj


@dataclass(frozen=True)
class ManifestPin:
    release_id: str
    revision: int
    key_id: str
    manifest_sha256: str
    public_key: bytes
    revoked: bool


def verify_pristine_manifest(raw, signature, pin, verify_signature):
    """verify_signature(public_key, signature, signed_bytes) must explicitly return True."""
    obj = parse_json(raw)
    fields(obj, "format version release_id revision key_id bindings")
    require(obj["format"] == "misora.pristine" and obj["version"] == 1, "Unsupported manifest")
    require(pin.revoked is False and pin.public_key and signature and type(pin.revision) is int
            and (obj["release_id"], obj["key_id"], obj["revision"]) ==
            (pin.release_id, pin.key_id, pin.revision), "Revoked, unknown or stale pin")
    require(raw == canonical_json_bytes(obj) and digest(raw) == pin.manifest_sha256,
            "Manifest does not match the external pin")
    require(verify_signature(pin.public_key, signature, raw) is True, "Invalid signature")
    paths, names, ids = {}, set(), set()
    for binding in obj["bindings"]:
        fields(binding, "logical_path bundle_key pristine_container_sha256 asset_id path_id pristine_asset_sha256")
        logical = _logical_path(binding["logical_path"])
        key = binding["bundle_key"]
        require(logical == binding["logical_path"] and digest(logical.encode()) == key, "Path binding mismatch")
        location = (logical, binding["pristine_container_sha256"])
        require(paths.setdefault(logical.casefold(), location) == location, "Conflicting bundle")
        name, uid = (key, binding["asset_id"]), (key, binding["path_id"])
        require(name not in names and uid not in ids, "Conflicting TextAsset")
        names.add(name)
        ids.add(uid)
    return obj


@dataclass(frozen=True)
class Group:
    index: int
    members: tuple
    kind: str
    fingerprint: str
    speaker: str
    segments: tuple

    def payload(self):
        return dict(speaker=self.speaker,
                    segments=[dict(text=t, raw_break=r) for t, r in self.segments])


def extract_groups(doc):
    """Keep synthetic fingerprints for collision detection only, never for association."""
    records = [r for r in doc.records if r.uid not in doc.removed_records]
    positions = {id(r): i for i, r in enumerate(records)}
    require(len(positions) == len({r.uid for r in records}) == len(records), "Repeated record")
    result = []
    continuations = set()
    last = -1
    for index, box in enumerate(doc.boxes):
        require(box.segs and box.kind in ("print", "tag"), "Missing dialogue")
        members, segments, lineage = [], [], []
        start = positions.get(id(box.segs[0].record), -1)
        synthetic = bool(getattr(box, "_pa04_continuation", False))
        for seg in box.segs:
            rec = seg.record
            pos = positions.get(id(rec), -1)
            require(pos > last, "Missing, repeated or unordered dialogue member")
            last = pos
            synthetic |= bool(getattr(rec, "_pa04_continuation", False))
            args = [box.speaker, seg.text] if box.kind == "print" else [seg.text]
            require(rec.cmd_name == box.kind and rec.args[:len(args)] == args
                    and isinstance(seg.text, str) and isinstance(seg.raw, str), "Inconsistent projection")
            members.append([pos - start, seg.text, seg.raw])
            segments.append((seg.text, seg.raw))
            lineage.append(rec.uid)
        span = [[r.cmd_id, r.cmd_name, r.category, r.args] for r in records[start:last + 1]]
        fingerprint = compute_group_sha256([box.kind, box.speaker, box.voice_cue, span, members])
        if synthetic:
            continuations.add(fingerprint)
        else:
            result.append(Group(index, tuple(lineage), box.kind, fingerprint, box.speaker,
                                tuple(segments)))
    # A continuation can lose its flag on reload. Never bind its indistinguishable twin.
    return tuple(g for g in result if g.fingerprint not in continuations)


def _unique(groups):
    counts = Counter(g.fingerprint for g in groups)
    return {g.fingerprint: g for g in groups if counts[g.fingerprint] == 1}


@dataclass(frozen=True)
class Association:
    source: Group
    current: Group

    def row(self):
        original = self.source.payload()
        return dict(source_group_sha256=self.source.fingerprint,
                    committed_group_sha256=self.current.fingerprint,
                    original_payload_sha256=compute_original_payload_sha256(original), original=original)


def reconcile(pristine, committed, rows=None):
    """rows=None is reserved for explicit enrollment against exact pristine bytes."""
    sources, targets = _unique(pristine), _unique(committed)
    if rows is None:
        rows = [Association(g, g).row() for g in sources.values()]
    origins = Counter(row["source_group_sha256"] for row in rows)
    claims = Counter(row["committed_group_sha256"] for row in rows)
    result = []
    for row in rows:
        source = sources.get(row["source_group_sha256"])
        target = targets.get(row["committed_group_sha256"])
        if not source or not target or origins[source.fingerprint] != 1 or claims[target.fingerprint] != 1:
            continue
        if (target.kind != source.kind or len(target.members) != len(source.members)
                or row["original"] != source.payload()
                or compute_original_payload_sha256(source.payload()) != row["original_payload_sha256"]):
            continue
        result.append(Association(source, target))
    return tuple(result)


def follow_lineage(associations, groups):
    unique = _unique(groups)
    live = {g.members: g for g in unique.values()}
    return tuple(Association(a.source, g) for a in associations
                 if (g := live.get(a.current.members)) is not None and g.kind == a.current.kind)


def read_checked(path, limit=MAX_BYTES):
    path = checked_path(path)
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        require(os.path.samestat(before, checked_path(path).stat()) and before.st_size <= limit,
                "File changed or too large")
        raw = stream.read(limit + 1)
        after = checked_path(path).stat()
        require(len(raw) == before.st_size == after.st_size and os.path.samestat(before, after)
                and before.st_mtime_ns == after.st_mtime_ns, "File changed while reading")
        return raw


def prior_digest(path):
    try:
        return digest(read_checked(path))
    except FileNotFoundError:
        return None


def managed_root(root, active_roots):
    root = checked_path(root, missing=True)
    require(root.name == "BackUp Translation", "Expected managed backup folder")
    from core.xuat_index import _is_inside_canonical_en_text
    require(not _is_inside_canonical_en_text(root)
            and not any(root.is_relative_to(Path(active).resolve()) for active in active_roots),
            "Backup folder inside active translations")
    return root


def _atomic(path, data, guard, validate, lock_root):
    """One advisory lock shared across Misora instances. Never replay stale temps."""
    checked_path(path, missing=True)
    checked_path(lock_root, missing=True).mkdir(parents=True, exist_ok=True)
    lock = checked_path(lock_root / ".misora-write.lock", missing=True)
    with _LOCK, lock.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(os.path.samestat(os.fstat(handle.fileno()), checked_path(lock).stat()),
                "Writer lock changed")
        guard()
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".misora-", delete=False) as stream:
            temp = Path(stream.name)
            owner = os.fstat(stream.fileno())
            try:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
                stream.close()
                actual = read_checked(temp)
                require(actual == data, "Temporary file mismatch")
                validate(actual)
                guard()
                require(os.path.samestat(os.fstat(handle.fileno()), checked_path(lock).stat()),
                        "Writer lock replaced")
                require(os.path.samestat(owner, checked_path(temp).stat()), "Temporary file replaced")
                os.replace(temp, path)
                require(read_checked(path) == data, "Published bytes mismatch")
            finally:
                stream.close()
                if temp.exists() and os.path.samestat(owner, temp.lstat()):
                    temp.unlink()


def write_tier2_sidecar_atomic(root, envelope, *, prior_sha256, primary, generation_valid,
                               validate_proof, active_roots=()):
    root = managed_root(root, active_roots)
    data = canonical_json_bytes(envelope)
    parsed = parse_sidecar(data)
    path = root / (parsed["bundle_key"] + ".misora.json")

    def guard():
        managed_root(root, active_roots)
        require(generation_valid(), "Stale transaction")
        with checked_path(primary).open("rb") as stream:
            from hashlib import file_digest
            require(file_digest(stream, "sha256").hexdigest() == parsed["primary_sha256"],
                    "Primary changed")
        require(prior_digest(path) == prior_sha256, "Sidecar changed")

    def validate(raw):
        require(validate_proof(parse_sidecar(raw)) is True, "Invalid backup associations")

    _atomic(path, data, guard, validate, root)
    return digest(data)


@dataclass(frozen=True)
class XuatFile:
    path: Path
    relative: str
    root_sha256: str
    fingerprint: str
    encoding: str
    bom: bool
    rows: tuple

    def unique(self):
        counts = Counter(key for key, _ in self.rows)
        return {key: value for key, value in self.rows if counts[key] == 1}

    def export(self):
        header = dict(format="misora.xuat", version=1, source=self.relative, root_sha256=self.root_sha256,
                      sha256=self.fingerprint, encoding=self.encoding, bom=self.bom)
        return b"# " + canonical_json_bytes(header) + b"\n" + "".join(
            key + "=" + value + "\n" for key, value in self.rows
        ).encode("utf-8")


def xuat_snapshot(path, active_root):
    from core import xuat_index
    from core.text_encoding import detect_encoding_and_decode
    path = checked_path(path)
    root = checked_path(active_root)
    require(xuat_index._is_canonical_en_text_dir(root) and path.is_relative_to(root)
            and path.suffix.lower() == ".txt" and not xuat_index._is_excluded_xuat_file(path),
            "Choose an active XUAT text dictionary")
    relative = path.relative_to(root).as_posix()
    require(path.stat().st_size <= MAX_BYTES, "Dictionary over 64 MiB")
    _, raw = xuat_index._read_source(path, xuat_index.ACTIVE, (root,))
    decoded = detect_encoding_and_decode(raw)
    rows = tuple((r.raw_key, r.raw_value) for r in xuat_index._parse_rows(
        path, relative, decoded.text, xuat_index.ACTIVE))
    require(rows, "No literal XUAT entries")
    return XuatFile(path, relative, digest(str(root).encode("utf-8")), digest(raw),
                    decoded.encoding, decoded.has_bom, rows)


def backup_xuat(snapshot, root, active_root):
    root = managed_root(root, (active_root,))
    data = snapshot.export()
    require(len(data) <= MAX_BYTES, "Backup over 64 MiB")
    path = root / ("xuat-" + digest(data) + ".txt")

    def guard():
        managed_root(root, (active_root,))
        require(prior_digest(snapshot.path) == snapshot.fingerprint and prior_digest(path) is None,
                "Dictionary or backup changed")

    require(xuat_snapshot(snapshot.path, active_root) == snapshot, "Dictionary changed")
    if prior_digest(path) != digest(data):
        _atomic(path, data, guard, lambda raw: raw.decode("utf-8"), root)
    return path


def read_xuat_backup(path, root, current):
    from core.xunity_sync import split_xuat_line
    require(path.parent == root, "Select a managed export")
    raw = read_checked(path)
    require(path.name == "xuat-" + digest(raw) + ".txt" and raw.startswith(b"# "), "Changed export")
    header, _, body = raw.partition(b"\n")
    meta = parse_json(header[2:])
    fields(meta, "format version source root_sha256 sha256 encoding bom")
    require(meta["format"] == "misora.xuat" and meta["version"] == 1
            and meta["source"] == current.relative and meta["root_sha256"] == current.root_sha256
            and type(meta["bom"]) is bool and b"\r" not in body and b"\0" not in body
            and isinstance(meta["encoding"], str), "Different XUAT source")
    rows = tuple(split_xuat_line(line) for line in body.decode("utf-8").split("\n") if line)
    require(rows and all(rows), "Invalid dictionary export")
    result = XuatFile(path, current.relative, current.root_sha256, _hash(meta["sha256"]),
                      meta["encoding"], meta["bom"], rows)
    require(result.export() == raw, "Noncanonical or incomplete dictionary export")
    return result


def revert_xuat(current, backup, keys, root, active_root):
    """Selective re-import. Retain current encoding, BOM, comments, unknown rows and mixed EOLs."""
    from core.text_encoding import detect_encoding_and_decode, encode_with_metadata, split_lines_preserve_eol
    from core.xunity_sync import split_xuat_line
    root = managed_root(root, (active_root,))
    present, old = current.unique(), backup.unique()
    require(keys and set(keys) <= (present.keys() & old.keys()), "Unknown or ambiguous key")

    def guard():
        managed_root(root, (active_root,))
        require(xuat_snapshot(current.path, active_root) == current and
                read_xuat_backup(backup.path, root, current) == backup, "Preview is stale")

    guard()
    raw = read_checked(current.path)
    require(digest(raw) == current.fingerprint, "Dictionary changed")
    decoded = detect_encoding_and_decode(raw)
    require(encode_with_metadata(decoded.text, current.encoding, current.bom) == raw,
            "Dictionary cannot round-trip losslessly")
    output = []
    for line, end in split_lines_preserve_eol(decoded.text):
        pair = split_xuat_line(line)
        if pair and pair[0] in keys:
            line = pair[0] + "=" + old[pair[0]]
        output.append(line + end)
    text = "".join(output)
    data = encode_with_metadata(text, current.encoding, current.bom)

    def validate(actual):
        require(detect_encoding_and_decode(actual).text == text, "Dictionary encoding changed")

    backup_xuat(current, root, active_root)
    _atomic(current.path, data, guard, validate, root)


def apply_snapshot(doc, index, uid, before, after):
    """Replay only the editable fields, keeping record identity and all intervening commands."""
    box = doc.boxes[index]
    if (box.uid != uid or box.snapshot() != before or box.kind not in ("print", "tag")
            or (before.kind, before.voice_cue, before.extra_args) !=
               (after.kind, after.voice_cue, after.extra_args)
            or len(after.seg_texts) != len(box.segs) or len(after.raw_breaks or ()) != len(box.segs)
            or (box.kind == "tag" and after.speaker)):
        return False
    if before.speaker != after.speaker:
        # Project the proposed actor change without mutating live records. A merge
        # with an adjacent box would invalidate both the selection and Undo.
        from copy import copy
        replacements = {}
        for seg in box.segs:
            record = copy(seg.record)
            record.args = [after.speaker, *record.args[1:]]
            replacements[seg.record.uid] = record
        projected = type(doc)([replacements.get(r.uid, r) for r in doc.records
                               if r.uid not in doc.removed_records])
        def partition(boxes):
            return [[s.record.uid for s in b.segs] for b in boxes]
        if partition(projected.boxes) != partition(doc.boxes):
            return False
    box.speaker = after.speaker
    for seg, text, raw in zip(box.segs, after.seg_texts, after.raw_breaks):
        seg.text, seg.raw = text, raw
        if box.kind == "print":
            seg.record.args[:2] = [after.speaker, text]
        else:
            seg.record.args[0] = text
    return True
