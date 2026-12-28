"""Host-side Tier-2 proof acquisition. Only explicit enrollment may start without a sidecar.

MISORA_PRISTINE_PIN is the absolute path of the custodian-controlled pin JSON
(outside the workspace and managed backups). Fields are release_id, revision,
key_id, manifest_sha256, public_key (hex raw Ed25519 key) and revoked (bool).
Its directory holds manifest.json,
manifest.sig (raw Ed25519 signature) and scripts/<pristine_asset_sha256>.
The independent pin authority owns revision advancement and revocation.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import os
from pathlib import Path

from core import bundle_io, tier2_backup as backup
from core.tier2_backup import require


class EnrollmentRequired(ValueError):
    """The current release bytes match but have no existing sidecar."""


@dataclass(frozen=True)
class Session:
    path: Path
    workspace: Path
    directory: Path
    key: str
    asset_id: str
    path_id: int
    manifest: str
    primary: str
    script: str
    pristine: str
    prior: str | None
    links: tuple
    stamps: tuple
    owner: tuple


def _verify(key, signature, raw):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    Ed25519PublicKey.from_public_bytes(key).verify(signature, raw)
    return True


def _stamp(path):
    try:
        s = backup.checked_path(path).stat()
    except FileNotFoundError:
        return None
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def _location(app, path):
    project = vars(app).get("_current_project_path")
    workspace = Path(project).parent if project else vars(app).get("project_folder")
    require(workspace, "Open a workspace containing this bundle first.")
    workspace = backup.checked_path(workspace)
    directory = backup.managed_root(app._cache_sources(include_disabled=True).backup,
                                    app._get_xuat_index_roots())
    logical = path.relative_to(workspace).as_posix()
    key = backup.compute_bundle_key(logical, root=workspace)
    return workspace, directory, logical, key


def _evidence(app, path, name, uid):
    workspace, directory, logical, key = _location(app, path)
    pin_path = os.environ.get("MISORA_PRISTINE_PIN")
    require(pin_path, "No external MISORA_PRISTINE_PIN configured.")
    pin_path = backup.checked_path(pin_path)
    base = pin_path.parent
    require(not base.is_relative_to(workspace) and not base.is_relative_to(directory),
            "The pin must be independent of the workspace and backups.")
    meta = backup.parse_json(backup.read_checked(pin_path))
    backup.fields(meta, "release_id revision key_id manifest_sha256 public_key revoked")
    pin = backup.ManifestPin(**{**meta, "public_key": bytes.fromhex(meta["public_key"])})
    manifest_path, signature = base / "manifest.json", base / "manifest.sig"
    manifest = backup.verify_pristine_manifest(
        backup.read_checked(manifest_path), backup.read_checked(signature, 64), pin, _verify)
    matches = [b for b in manifest["bindings"] if b["bundle_key"] == key
               and b["logical_path"] == logical and b["asset_id"] == name and b["path_id"] == uid]
    require(len(matches) == 1, "No unique signed TextAsset binding for this path.")
    binding = matches[0]
    script_path = base / "scripts" / binding["pristine_asset_sha256"]
    raw = backup.read_checked(script_path)
    require(backup.digest(raw) == binding["pristine_asset_sha256"], "Pristine script changed")
    source = backup.extract_groups(bundle_io.StoryDocument.from_binary(raw))
    sidecar = directory / (key + ".misora.json")
    watches = (pin_path, manifest_path, signature, script_path, sidecar, path)
    stamps = tuple((p, _stamp(p)) for p in watches)
    return workspace, directory, binding, pin.manifest_sha256, source, stamps


def _asset(env, obj):
    name, uid = obj.read().m_Name, obj.path_id
    require(type(uid) is int and isinstance(name, str) and name.strip(), "Invalid TextAsset")
    identities = [(o.read().m_Name, o.path_id) for o in env.objects if o.type.name == "TextAsset"]
    require(sum(n == name for n, _ in identities) == sum(i == uid for _, i in identities) == 1,
            "Ambiguous TextAsset name or path ID")
    return name, uid, bundle_io.extract_raw_story_bytes(obj)


def _disk(path):
    _, env, obj, _, fp = bundle_io.load_bundle_story_with_fingerprint(backup.checked_path(path))
    try:
        return fp.sha256, *_asset(env, obj)
    finally:
        bundle_io.dispose_unity_env(env)


def _rows(data, session):
    require(data["bundle_key"] == session.key and data["manifest_sha256"] == session.manifest,
            "Different manifest or bundle")
    assets = [a for a in data["assets"] if a["asset_id"] == session.asset_id]
    require(len(assets) == 1, "Missing TextAsset")
    asset = assets[0]
    require((asset["path_id"], asset["pristine_asset_sha256"], asset["committed_asset_sha256"]) ==
            (session.path_id, session.pristine, session.script), "Stale or mismatched TextAsset")
    return asset["boxes"]


def _load_prior(session):
    path = session.directory / (session.key + ".misora.json")
    if session.prior is None:
        require(backup.prior_digest(path) is None, "Sidecar appeared")
        return None
    raw = backup.read_checked(path)
    require(backup.digest(raw) == session.prior, "Sidecar changed")
    return backup.parse_sidecar(raw)


def start(app, path, entry, *, enroll=False):
    """Bind verified disk groups to the just-loaded projection, before any edits."""
    doc = entry["doc"]
    require(not entry.get("stale_disk_diverged") and not entry.get("dirty")
            and not entry.get("tier2_alias"), "Reopen a clean, non-aliased bundle.")
    name, uid, raw = _asset(entry["env"], entry["obj"])
    workspace, directory, binding, manifest, sources, stamps = _evidence(app, path, name, uid)
    primary = entry["source_fingerprint"].sha256
    require(_disk(path) == (primary, name, uid, raw) and doc.to_binary() == raw,
            "The loaded bundle or script has changed.")
    key = binding["bundle_key"]
    prior = backup.prior_digest(directory / (key + ".misora.json"))
    session = Session(path, workspace, directory, key, name, uid, manifest, primary,
                      backup.digest(raw), binding["pristine_asset_sha256"], prior, (), stamps,
                      (id(doc), id(entry["env"]), id(entry["obj"]), entry.get("glossary_lifetime_id")))
    data = _load_prior(session)
    if data is None:
        require(session.script == session.pristine and
                primary == binding["pristine_container_sha256"],
                "Missing sidecar. Only an explicitly enrolled pristine bundle may start a backup.")
        if not enroll:
            raise EnrollmentRequired("This pristine bundle has no sidecar. Choose Restore to enroll.")
    groups = backup.extract_groups(doc)
    links = backup.reconcile(sources, groups, _rows(data, session) if data else None)
    require(links, "No unique, compatible original groups.")
    entry["tier2"] = replace(session, links=links)
    entry.pop("tier2_error", None)
    doc._tier2_tracking = True


def attach(app, path, entry):
    if not entry.get("is_bundle"):
        return
    if entry.get("tier2") and entry["tier2"].owner[0] != id(entry.get("doc")):
        entry.pop("tier2")
        entry.pop("_tier2_lineage_cache", None)
    if not os.environ.get("MISORA_PRISTINE_PIN"):
        return
    try:
        from ui.legacy_seam import legacy_host
        if not isinstance(entry.get("doc"), legacy_host.StoryDocument):
            return
        start(app, path, entry)
    except Exception as exc:
        entry["tier2_error"] = str(exc) or type(exc).__name__


def _proof(app, session):
    workspace, directory, binding, manifest, sources, stamps = _evidence(
        app, session.path, session.asset_id, session.path_id)
    require((workspace, directory, manifest, binding["bundle_key"], binding["pristine_asset_sha256"])
            == (session.workspace, session.directory, session.manifest, session.key, session.pristine),
            "Evidence or workspace changed")
    return sources, stamps


def _doc_lineage_state(doc):
    """Pure structural projection key matching every field inspected by backup.extract_groups(doc)."""
    removed = doc.removed_records
    rec_state = tuple(
        (id(r), r.uid, r.cmd_id, r.cmd_name, r.category, tuple(r.args), bool(getattr(r, "_pa04_continuation", False)))
        for r in doc.records
        if r.uid not in removed
    )
    box_state = tuple(
        (
            box.kind,
            box.speaker,
            box.voice_cue,
            bool(getattr(box, "_pa04_continuation", False)),
            tuple((id(seg.record), seg.record.uid, seg.text, seg.raw) for seg in box.segs),
        )
        for box in doc.boxes
    )
    return rec_state, box_state


def _verify_session_fast(app, entry):
    session = entry.get("tier2")
    require(session and not entry.get("stale_disk_diverged"), entry.get("tier2_error", "Unverified"))
    doc = entry["doc"]
    require(entry["source_fingerprint"].sha256 == session.primary, "Disk baseline changed")
    require(session.owner == (id(doc), id(entry["env"]), id(entry["obj"]), entry.get("glossary_lifetime_id"))
            and app.open_documents.get(session.path) is entry, "Document was replaced")
    project = vars(app).get("_current_project_path")
    workspace = Path(project).parent if project else vars(app).get("project_folder")
    require(workspace == session.workspace and session.directory == app._cache_sources(include_disabled=True).backup,
            "Workspace or backup folder changed")
    require(Path(os.environ.get("MISORA_PRISTINE_PIN", "")) == session.stamps[0][0],
            "Trust pin changed")
    return session, doc


def current(app, entry, *, full=False):
    session, doc = _verify_session_fast(app, entry)
    if not full:
        require(all(_stamp(path) == stamp for path, stamp in session.stamps), "Evidence changed")
    if full:
        if app.current_file_path == session.path:
            require(app.current_doc is doc and app.current_unity_env is entry["env"]
                    and app.current_text_obj is entry["obj"], "Active document changed")
        sources, stamps = _proof(app, session)
        primary, name, uid, raw = _disk(session.path)
        require(_asset(entry["env"], entry["obj"]) == (name, uid, raw), "Loaded asset changed")
        require((primary, name, uid, backup.digest(raw)) ==
                (session.primary, session.asset_id, session.path_id, session.script), "Disk changed")
        data = _load_prior(session)
        baseline = backup.extract_groups(bundle_io.StoryDocument.from_binary(raw))
        proven = backup.reconcile(sources, baseline, _rows(data, session) if data else None)
        pairs = {(a.source.fingerprint, a.current.fingerprint) for a in proven}
        require(all((a.source.fingerprint, a.current.fingerprint) in pairs for a in session.links),
                "Original association changed")
        require(stamps == session.stamps, "Evidence was replaced. Reopen for a fresh binding.")
    return backup.follow_lineage(session.links, backup.extract_groups(doc))


@dataclass(frozen=True)
class Pending:
    session: Session
    links: tuple
    script: bytes
    lifetime: str


def capture(app, entry, path, doc, expected):
    session = entry["tier2"]
    require(session.path == path and entry["doc"] is doc and expected == session.primary,
            "Overwrite or changed document cannot carry Tier-2 proof")
    links = current(app, entry, full=True)
    require(links, "All associations lost or ambiguous")
    doc._tier2_verified_sha = None
    return Pending(session, links, doc.to_binary(), entry["glossary_lifetime_id"])


def finish(app, entry, doc, pending, saved_fp, writer):
    """Reparse verified bytes. Match by unique group digest only, never by ordinal."""
    prior = pending.session
    primary, name, uid, raw = _disk(prior.path)
    require((primary, name, uid, raw) ==
            (doc._tier2_verified_sha, prior.asset_id, prior.path_id, pending.script)
            and saved_fp.sha256 == primary, "Committed bundle differs from verified bytes")
    saved = backup.extract_groups(bundle_io.StoryDocument.from_binary(raw))
    sources, _ = _proof(app, prior)
    rows = [a.row() for a in pending.links]
    verified = backup.reconcile(sources, saved, rows)
    hashes = {a.current.fingerprint for a in verified}
    retained = tuple(a for a in pending.links if a.current.fingerprint in hashes)
    require(retained, "No unique saved associations")
    new = replace(prior, primary=primary, script=backup.digest(raw), links=retained)
    previous = _load_prior(prior)
    assets = [a for a in previous["assets"] if a["asset_id"] != name] if previous else []
    assets.append(dict(asset_id=name, path_id=uid, pristine_asset_sha256=new.pristine,
                       committed_asset_sha256=new.script, boxes=[a.row() for a in retained]))
    envelope = dict(format="misora.tier2", version=1, bundle_key=new.key, manifest_sha256=new.manifest,
                    primary_sha256=primary, assets=assets)

    def valid():
        return (app.open_documents.get(prior.path) is entry and entry.get("tier2") is prior
                and entry.get("glossary_lifetime_id") == pending.lifetime and entry["doc"] is doc
                and doc.to_binary() == pending.script and not entry.get("stale_disk_diverged")
                and backup.follow_lineage(prior.links, backup.extract_groups(doc)) == pending.links)

    def validate(data):
        fresh, _ = _proof(app, prior)
        checked = backup.reconcile(fresh, saved, _rows(data, new))
        # Newly parsed originals have fresh runtime UIDs. Compare only durable identities.
        return [a.row() for a in checked] == [a.row() for a in verified]

    sha = writer(new.directory, envelope, prior_sha256=prior.prior, primary=new.path,
                 generation_valid=valid, validate_proof=validate, active_roots=app._get_xuat_index_roots())
    _, stamps = _proof(app, new)
    entry["tier2"] = replace(new, prior=sha, stamps=stamps)
    entry.pop("_tier2_lineage_cache", None)
    return len(prior.links) - len(retained)


def original_snapshot(snapshot, source):
    return replace(snapshot, speaker=source.speaker, seg_texts=[s[0] for s in source.segments],
                   raw_breaks=[s[1] for s in source.segments])


def original_for_index(app, index):
    entry = app.open_documents.get(app.current_file_path)
    if not entry or not entry.get("tier2") or entry.get("doc") is not app.current_doc:
        return None
    try:
        session, doc = _verify_session_fast(app, entry)
        require(all(_stamp(path) == stamp for path, stamp in session.stamps), "Evidence changed")
        state_key = (session, _doc_lineage_state(doc))
        cached = entry.get("_tier2_lineage_cache")
        if cached is not None and cached[0] == state_key:
            source_by_index = cached[1]
        else:
            links = backup.follow_lineage(session.links, backup.extract_groups(doc))
            source_by_index = {link.current.index: link.source for link in links}
            entry["_tier2_lineage_cache"] = (state_key, source_by_index)
        source = source_by_index.get(index)
        if source is not None and 0 <= index < len(app.current_doc.boxes):
            return original_snapshot(app.current_doc.boxes[index].snapshot(), source)
    except Exception as exc:
        entry.pop("_tier2_lineage_cache", None)
        entry["tier2_error"] = str(exc) or type(exc).__name__
    return None
