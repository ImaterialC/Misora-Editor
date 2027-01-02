"""One repair assignment per selection, with private occurrence bindings."""
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
from pathlib import Path
import re
import secrets
from dataclasses import replace

from . import repair_state as state, story_config as config, story_dashboard as dashboard
from . import story_dispatch as dispatch, story_packet, story_qc, story_web, story_worker as worker
from .glossary_v4 import Assignment, load, units
from .story_family import ADV, FAMILIES
from .story_files import write_bytes_atomic
from .story_workflow import Library
from .translation_inspector import japanese

MIXED = replace(ADV, name="mixed")


class RepairLibrary(Library):
    """Keep Web exchange metadata separate from full-episode run records."""
    def __init__(self, audit, run):
        if not dispatch.RUN.fullmatch(run):
            raise ValueError("Invalid repair run")
        super().__init__(audit.paths, False, MIXED)
        self.private = config.checked(state.folder(audit.state, audit.resources) / "runs" / run)
        self.exchange_dir = config.checked(self.root / "RepairJobs" / run)

    def persist(self, record):
        write_bytes_atomic(self.private / "web.json", worker.encode(record))

    def current(self, run):
        rec = worker.read(config.checked(self.private / "web.json"))
        if rec["run"] != run:
            raise ValueError("Unexpected Web run")
        return rec


def pending(r):
    return {a: p for a, p in r["parts"].items() if a not in r["accepted"]}


def _packet_fid(r) -> str:
    """Human-readable, worker-safe packet basename (e.g. adv_1001001)."""
    candidate = f"{r['family']}_{r['sid']}"
    if worker.SAFE_NAME.fullmatch(candidate):
        return candidate
    return worker.digest(worker.encode([r["key"], r["binding"]]))[:24]


def _packet(audit, r, glossary, resolution):
    item, _ = state.verify(audit, r)
    selection = pending(r)
    addresses = {(p["record"], p["arg"], p["offset"]): a for a, p in selection.items()}
    if not addresses or len(addresses) != len(selection):
        raise ValueError("Empty or conflicting dispatch")
    with story_packet.opened(item.source.path, item.family, item.sid) as loaded:
        binding, fields, snapshot, packet = story_packet.build(
            loaded, glossary, resolution, selected=addresses, copy_snapshot=False)
    packet["repair_family"] = item.family.name
    ids = {key: addresses[f["rows"][0], f["arg"] or 0, int(offset)]
           for f in fields for offset, key in f["ids"].items()}
    sources = story_packet.sources(fields)
    if (binding["sha"] != r["J"] or packet["lines"].keys() != ids.keys()
            or set(ids.values()) != selection.keys() or len(ids) != len(selection)
            or any(sources[k] != selection[a]["text"] for k, a in ids.items())):
        raise ValueError("Packet differs from approved JP addresses")
    return packet, dict(ids=ids, fields=fields, snapshot=snapshot, digest=binding["state"],
                        packet=packet, binding=r["binding"])


def _repair_prompts(run, via, *, folder=None, zip_path=None, web_slug=None, web_prefix=None):
    return dispatch._batch_prompts(
        run,
        MIXED,
        folder=str(folder) if folder and via in {"agent", "hybrid"} else None,
        zip_path=str(zip_path) if zip_path and via in {"zip", "hybrid"} else None,
        web_slug=web_slug if via == "web" else None,
        web_prefix=web_prefix if via == "web" else None,
        web_branch=f"misora/{run}/b01" if via == "web" else None,
        rules_path=f"{web_prefix}/WORKER_RULES.md" if via == "web" and web_prefix else None,
    )


def _partition_batches(prepared: list[tuple[dict, str, bytes, dict, int, int]], via: str, paths) -> list[list[tuple[dict, str, bytes, dict, int, int]]]:
    """Partition prepared repair items into transport-safe batches (Option 1 parity)."""
    if via == "agent" or not prepared:
        return [prepared] if prepared else []
    max_tokens = getattr(paths, via + "_batch_tokens")
    max_slots = config.DEFAULT_WEB_MAX_SLOTS if via in {"web", "hybrid"} else None
    max_eps = 500
    batches: list[list[tuple[dict, str, bytes, dict, int, int]]] = []
    cur: list[tuple[dict, str, bytes, dict, int, int]] = []
    cur_tokens = config.BATCH_OVERHEAD_TOKENS
    cur_slots = 0
    for entry in prepared:
        r, _fid, _pkt_bytes, _priv, ep_tok, ep_slots = entry
        if (config.BATCH_OVERHEAD_TOKENS + ep_tok > max_tokens
                or (max_slots is not None and ep_slots > max_slots)):
            raise ValueError(
                f"{r['key']} ({ep_tok} tokens / {ep_slots} slots) exceeds single-{via} batch limit. Choose Agent."
            )
        would_exceed = (
            bool(cur)
            and (
                cur_tokens + ep_tok > max_tokens
                or (max_slots is not None and cur_slots + ep_slots > max_slots)
                or len(cur) >= max_eps
            )
        )
        if would_exceed:
            batches.append(cur)
            cur = []
            cur_tokens = config.BATCH_OVERHEAD_TOKENS
            cur_slots = 0
        cur.append(entry)
        cur_tokens += ep_tok
        cur_slots += ep_slots
    if cur:
        batches.append(cur)
    return batches


def send(audit, selected, via, *, publish=False):
    if via not in {"agent", "zip", "hybrid", "web"} or publish != (via == "web"):
        raise ValueError("Select agent, zip, hybrid, or web (Web requires explicit publish approval)")
    run = datetime.now().strftime("%Y%m%d-") + secrets.token_hex(5)
    lib = RepairLibrary(audit, run)
    glossary = load(lib.glossary_path)
    wf = config.load_misora_config(audit.config_path).get("story_workflow", {})
    no_db = wf.get("no_db") is True
    # LipSync and Movie never use the unit DB; for ADV, fall back cleanly to --no-db
    # when master_db is unset and the default derived DB is absent (explicit broken paths still fail).
    if all(r["family"] != "adv" for r in selected):
        no_db = True
    elif not no_db and lib.paths.master_db is None:
        default_db = lib.paths.cdn_root / "master_cdb_derived.db"
        if not config._regular_db(default_db):
            no_db = True
            print("Note: master DB not configured; dispatching repair in glossary-only (--no-db) mode.")
    resolution = units.resolve(lib.dispatch_db(no_db), glossary, no_db=no_db)

    prepared: list[tuple[dict, str, bytes, dict, int, int]] = []
    seen_keys: set[str] = set()
    seen_fids: set[str] = set()
    for r in sorted(selected, key=lambda x: x["key"]):
        if r["phase"] != "Pending" or r["key"] in seen_keys:
            raise ValueError("Already dispatched or not approved")
        seen_keys.add(r["key"])
        if r["accepted"] and r.get("glossary") != glossary.digest:
            raise ValueError("Glossary changed during repair")
        state.stage(audit, r)
        packet, private = _packet(audit, r, glossary, resolution)
        fid = _packet_fid(r)
        if fid in seen_fids:
            fid = worker.digest(worker.encode([run, r["key"], private["ids"], r["binding"]]))[:24]
        seen_fids.add(fid)
        pkt_bytes = worker.encode(packet)
        raw = worker.encode(private)
        if max(len(raw), len(pkt_bytes)) > worker.LIMIT:
            raise ValueError("Packet exceeds worker limit")
        ep_tok = dispatch.estimate_episode_tokens(packet)
        ep_slots = len(packet["lines"])
        prepared.append((r, fid, pkt_bytes, private, ep_tok, ep_slots))
    if not prepared or len(prepared) != len(selected):
        raise ValueError("Empty or duplicate assignment")

    chunks = _partition_batches(prepared, via, audit.paths)
    # Multi-batch Web publish dispatches each chunk as its own clean Web run so _reconcile_web stays exact.
    if publish and len(chunks) > 1:
        hints = [send(audit, [e[0] for e in chunk], via, publish=True) for chunk in chunks]
        return f"{len(chunks)} Web repair runs published | " + " ; ".join(hints[:3])

    multi_batch = len(chunks) > 1
    batch_summaries: list[str] = []
    first_prompt = ""
    for idx, chunk in enumerate(chunks, 1):
        bid = f"b{idx:02d}" if multi_batch else None
        packets = {}
        attempts = {}
        b_tokens = config.BATCH_OVERHEAD_TOKENS
        b_slots = 0
        for r, fid, pkt_bytes, private, ep_tok, ep_slots in chunk:
            raw = worker.encode(private)
            write_bytes_atomic(lib.private / (fid + ".json"), raw, overwrite=False)
            packets[fid] = pkt_bytes
            b_tokens += ep_tok
            b_slots += ep_slots
            att = dict(run=run, fid=fid, via=via, private=worker.digest(raw))
            if bid:
                att["batch"] = bid
            attempts[r["key"]] = att

        files, job = dispatch._job_files(run, MIXED, via, bid, packets, {}, [])
        if {n: v for n, v in files.items() if n.startswith("packets/")} != {
                f"packets/{k}.json": v for k, v in packets.items()}:
            raise ValueError("Packet export mismatch")
        for r, *_ in chunk:
            state.verify(audit, r)

        folder = config.checked(lib.exchange_dir / bid) if bid else lib.exchange_dir
        zip_path = config.checked(lib.exchange_dir / f"{bid}.zip") if bid else lib.exchange_dir.with_suffix(".zip")
        prompts = {}
        if publish:
            slug = story_web.repair_board(lib)
            board_head, existing = story_web.repair_publication(lib, run, slug)
            if existing is not None:
                raise ValueError("Web run already exists")
            exchange = f"{story_web._WEB_PREFIX}/{run}/{secrets.token_hex(5)}"
            prompts = _repair_prompts(run, via, web_slug=slug, web_prefix=exchange)
            record = dict(run=run, version=4, via=via, bindings={fid: {"file": fid} for fid in packets},
                          exchange=exchange, web_slug=slug, web_publish_state="prepared", job=job,
                          est_tokens=b_tokens, slots=b_slots)
            lib.persist(record)
            for attempt in attempts.values():
                attempt.update(web_slug=slug, exchange=exchange, web_base_sha=board_head)
        else:
            prompts = _repair_prompts(run, via, folder=folder, zip_path=zip_path)
            agent_prompt = prompts.get("agent") or files["AGENTS.md"].decode()
            zip_prompt = prompts.get("zip") or (files["AGENTS.md"].decode() + "\n" + dispatch.DIRECT)
            if via in {"zip", "hybrid"}:
                dispatch._write_zip(zip_path, files, zip_prompt)
            if via in {"agent", "hybrid"}:
                dispatch._write_job(folder, files, agent_prompt)
                worker.check_job_hygiene(folder, expected=job)

        primary_prompt = prompts.get("web" if publish else ("zip" if via == "zip" else "agent"), "")
        if not first_prompt:
            first_prompt = primary_prompt
        destination = f"https://github.com/{slug}/tree/main/{exchange}" if publish else str(
            zip_path if via == "zip" else folder
        )
        for r, *_ in chunk:
            r.update(phase="Running", glossary=glossary.digest,
                     attempt=dict(attempts[r["key"]], job=job, names=list(packets),
                                  destination=destination, est_tokens=b_tokens, slots=b_slots,
                                  prompt=primary_prompt))
            state.save(audit, r)
        if publish:
            record["web_publish_state"] = "publishing"
            lib.persist(record)
            published = lib._publish_packets(record, packets)
            lib.persist(published)
            destination = published["destination"]
            for r, *_ in chunk:
                r["attempt"]["destination"] = destination
                state.save(audit, r)
        batch_summaries.append(f"{bid}: {len(chunk)} ep ({b_tokens:,} tok / {b_slots} slots)" if bid else destination)

    copied = dashboard.copy_to_clipboard(first_prompt) if first_prompt else False
    if multi_batch:
        hint = f"{lib.exchange_dir} ({len(chunks)} {via} batches: {', '.join(batch_summaries)})"
        if via in {"zip", "hybrid"}:
            hint += f" | Return ZIPs to: {lib.root / 'inbox'}"
        if copied:
            hint += " (b01 prompt copied to clipboard)"
        return hint
    folder = lib.exchange_dir
    hint = batch_summaries[0]
    if via in {"agent", "hybrid"}:
        hint += f" | PROMPT.txt: {folder / 'PROMPT.txt'}"
    if via in {"zip", "hybrid"}:
        hint += f" | Return ZIP to: {folder.with_suffix('.results.zip')} or {lib.root / 'inbox'}"
    if copied:
        hint += " (prompt copied to clipboard)"
    return hint


def _web_inputs(lib, attempt):
    """Recreate the single mixed assignment, including the pre-journal Web format."""
    packets = {}
    for fid in attempt["names"]:
        if not worker.SAFE_NAME.fullmatch(fid) or fid in packets:
            raise ValueError("Invalid Web packet identity")
        private = worker.read(config.checked(lib.private / (fid + ".json")))
        packets[fid] = worker.encode(private["packet"])
    run = attempt["run"]
    local, job = dispatch._job_files(run, MIXED, "web", None, packets, {}, [])
    if job != attempt["job"]:
        raise ValueError("Web assignment differs from the reserved job")
    files, _ = dispatch._job_files(run, MIXED, "web", None, packets, {}, [], include_agents_md=False)
    files["WORKER_RULES.md"] = local["AGENTS.md"]
    return files


def _git_blob_id(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False).hexdigest()


def _reconcile_web(lib, attempt):
    """Recover only the reserved run. No publication occurs during collection."""
    run = attempt["run"]
    bindings = {fid: {"file": fid} for fid in attempt["names"]}
    path = config.checked(lib.private / "web.json")
    has_receipt = path.exists()
    record = lib.current(run) if has_receipt else dict(run=run, version=4, via="web", bindings=bindings)
    if (record["bindings"] != bindings or record["via"] != "web" or record["version"] != 4
            or record.get("job", attempt["job"]) != attempt["job"]):
        raise ValueError("Web receipt does not match this repair job")
    if "exchange" in attempt and has_receipt and (
            record.get("exchange") != attempt["exchange"]
            or record.get("web_slug", "").casefold() != attempt["web_slug"].casefold()
            or record.get("job") != attempt["job"]):
        raise ValueError("Web publication identity changed")
    status = record.get("web_publish_state")
    if status == "published":
        return True
    if status == "prepared" and "exchange" in attempt:
        return False
    if has_receipt and status not in ("publishing", "partial"):
        raise ValueError("Unknown Web publication state")

    slug = attempt.get("web_slug") or record.get("web_slug") or story_web.repair_board(lib)
    head, blobs = story_web.repair_publication(lib, run, slug)
    if blobs is None:
        if head != attempt.get("web_base_sha") or record.get("web_pub_sha") or record.get("web_shards"):
            raise ValueError("Cannot confirm Web publication. Check the original board.")
        return False
    prefixes = {name.split("/", 1)[0] for name in blobs}
    if len(prefixes) != 1:
        raise ValueError("Missing or ambiguous Web assignment")
    token = prefixes.pop()
    base = f"{story_web._WEB_PREFIX}/{run}/{token}"
    if (not re.fullmatch(r"[a-f0-9]{10}", token)
            or base != attempt.get("exchange", record.get("exchange", base))):
        raise ValueError("Unexpected Web assignment location")
    expected = {f"{token}/{name}": _git_blob_id(data) for name, data in _web_inputs(lib, attempt).items()}
    if {k: v for k, v in blobs.items() if not k.startswith(f"{token}/results/")} != expected:
        raise ValueError("Incomplete or conflicting Web assignment")
    url = f"https://github.com/{slug}/tree/main/{base}"
    record.update(exchange=base, web_slug=slug, web_prefix=base, web_branch=f"misora/{run}/b01",
                  web_url=url, destination=url, web_publish_state="published", web_verified_sha=head,
                  job=attempt["job"])
    lib.persist(record)
    return True


def _merge_answer(answers, name, raw, ckpt):
    if ckpt and name in answers:
        return
    if name in answers:
        existing = answers[name]
        if isinstance(existing, Exception):
            return
        if existing[1] or not dispatch._same_reply(existing[0], raw):
            answers[name] = ValueError(f"Conflicting results for {name}")
            return
    answers[name] = (raw, ckpt)


def _answers(lib, attempt):
    names = {fid + ".json": fid for fid in attempt["names"]}
    run, via = attempt["run"], attempt["via"]
    if via == "web":
        if not _reconcile_web(lib, attempt):
            return None
        issues = {}
        answers = {name: (raw, False) for name, raw, _ in lib._web_results(run, names, blocked=issues)}
        for fid, message in issues.items():
            answers[fid + ".json"] = ValueError(message)
        return answers
    batch = attempt.get("batch")
    root = config.checked(lib.exchange_dir / batch) if batch else lib.exchange_dir
    answers = {}
    if via in {"zip", "hybrid"}:
        zip_candidates = []
        direct = config.checked(root.with_suffix(".results.zip"))
        if direct.exists():
            zip_candidates.append(direct)
        inbox = config.checked(lib.root / "inbox")
        if inbox.is_dir():
            for cand in sorted(inbox.glob(f"{run}*.zip")):
                zip_candidates.append(config.checked(cand))
        for archive in zip_candidates:
            for name, (raw, ckpt) in dispatch._read_zip(archive, names).items():
                _merge_answer(answers, name, raw, ckpt)
    if via in {"agent", "hybrid"}:
        worker.check_job_hygiene(root, expected=attempt["job"])
        for name in names:
            for filename in (name, name[:-5] + ".txt", ".ckpt_" + name):
                path = config.checked(root / "results" / filename)
                if path.exists():
                    ckpt = filename.startswith(".ckpt_")
                    raw = worker._read_bytes(path)
                    _merge_answer(answers, name, raw, ckpt)
                    if isinstance(answers.get(name), Exception):
                        break
    return answers


def _full_box_qc_inputs(r, base_view):
    """Build complete ADV box context (including untouched English sibling segments) for QC."""
    fields, lines, values = [], {}, {}
    key_to_address: dict[str, str] = {}
    touched_boxes = {p["box"] for p in r["parts"].values() if p.get("box") is not None}

    if r["family"] == "adv" and base_view is not None and touched_boxes:
        part_by_key_offset = {
            (p["key"], p["offset"]): (address, p)
            for address, p in r["parts"].items()
        }
        serial = 0
        for slot in base_view.slots:
            if slot.box not in touched_boxes or slot.role not in ("dialogue", "narration"):
                continue
            expected_text = r["expected"].get(slot.key, slot.text)
            src_parts = story_packet.BREAK.split(slot.text)
            exp_parts = story_packet.BREAK.split(expected_text)
            if len(exp_parts) != len(src_parts):
                exp_parts = src_parts
            ids_map = {}
            for offset in range(0, len(exp_parts), 2):
                serial += 1
                key = str(serial)
                ids_map[str(offset)] = key
                lines[key] = dict(text=src_parts[offset], box=slot.box, role=slot.role)
                pair = part_by_key_offset.get((slot.key, offset))
                if pair is not None:
                    address, _part = pair
                    key_to_address[key] = address
                    values[key] = r["accepted"][address]
                else:
                    values[key] = exp_parts[offset]
            fields.append(dict(
                rows=[slot.index], arg=slot.arg, box=slot.box, role=slot.role,
                segment=slot.segment, ids=ids_map, parts=src_parts,
            ))
        if key_to_address:
            return fields, lines, values, key_to_address

    for i, (address, part) in enumerate(r["parts"].items(), 1):
        key = str(i)
        role = r["family"] if r["family"] != "adv" else part["key"].split(":")[-1]
        lines[key] = dict(text=part["text"], box=part["box"], role=role)
        fields.append(dict(rows=[part["record"]], arg=part["arg"], box=part["box"], role=role,
                           segment=part["segment"], ids={"0": key}, parts=[part["text"]]))
        values[key] = r["accepted"][address]
        key_to_address[key] = address
    return fields, lines, values, key_to_address


def collect(audit, r, cache):
    if r["phase"] == "Ready":
        if r["accepted"] and load(RepairLibrary(audit, r["attempt"]["run"]).glossary_path).digest != r["glossary"]:
            raise ValueError("Glossary changed before installation")
        state.install(audit, r)
        return
    attempt = r["attempt"]
    run, fid = attempt["run"], attempt["fid"]
    if not worker.SAFE_NAME.fullmatch(fid):
        raise ValueError("Invalid assignment filename")
    lib = RepairLibrary(audit, run)
    _item, base_view = state.verify(audit, r)
    cache_key = (run, attempt.get("batch"), attempt["job"])
    if cache_key not in cache:
        cache[cache_key] = _answers(lib, attempt)
    answers = cache[cache_key]
    if answers is None:
        r["phase"] = "Pending"
        r.pop("attempt", None)
        state.save(audit, r)
        return
    reply = answers.get(fid + ".json")
    if reply is None:
        return
    if isinstance(reply, Exception):
        raise reply
    raw = worker._read_bytes(config.checked(lib.private / (fid + ".json")))
    if worker.digest(raw) != attempt["private"]:
        raise ValueError("Private attempt changed")
    private = worker.decode(raw)
    packet, ids = private["packet"], private["ids"]
    if private["binding"] != r["binding"] or not set(ids.values()) <= r["parts"].keys():
        raise ValueError("Stale reply binding")
    data, checkpoint = reply
    finished = True
    if checkpoint:
        progress = worker.decode(data)
        if progress.get("job") != attempt["job"]:
            raise ValueError("Stale checkpoint")
        saved, _, _, done = worker._checkpoint_parts(progress, packet["lines"])
        finished = len(done) == len(ids)
        answer = {"version": 4, "lines": saved}
    else:
        answer = worker.decode_episode_reply(data)
    if (set(answer) - {"version", "lines", "hold"} or not isinstance(answer.get("lines"), dict)
            or answer["lines"].keys() - ids.keys() or set(answer.get("hold", {})) - ids.keys()
            or answer["lines"].keys() & set(answer.get("hold", {}))):
        raise ValueError("Unknown or duplicate output IDs")
    glossary = load(lib.glossary_path)
    if glossary.digest != r["glossary"]:
        raise ValueError("Glossary changed during repair")
    assignment = Assignment.from_state(glossary, private["snapshot"],
                                       expected_digest=private["digest"])
    sources = story_packet.sources(private["fields"])
    valid, issues = worker.audit_partial(packet, answer, assignment, sources)
    restored = {}
    for k, value in valid.items():
        text, _ = worker._audit_line(k, packet["lines"][k], value, assignment, sources)
        address = ids[k]
        entry = r["parts"][address]
        multi_seg = len(story_packet.BREAK.split(r["expected"][entry["key"]])) > 1
        if japanese(text) or (multi_seg and story_packet.BREAK.search(text)):
            issues[k] = "Japanese or unexpected line break remains"
        else:
            restored[k] = text
    for k, text in restored.items():
        if r["accepted"].get(ids[k], text) != text:
            raise ValueError("Conflicting checkpoint replay")
        r["accepted"][ids[k]] = text
    r["defects"] = {ids[k]: reason for k, reason in issues.items()}
    if finished:
        r["phase"] = "Pending"
    if not pending(r):
        fields, lines, values, key_to_address = _full_box_qc_inputs(r, base_view)
        errors, warnings = story_qc.check_translation_qc(
            {"lines": lines, "tokens": {}}, values, fields, family=FAMILIES[r["family"]], sid=r["sid"])
        r["warnings"] = [w.to_dict() for w in warnings]
        if errors:
            episode_errors: list[str] = []
            popped_any = False
            for issue in errors:
                address = key_to_address.get(issue.slot)
                if address is None:
                    episode_errors.append(issue.message)
                    continue
                r["accepted"].pop(address, None)
                r["defects"][address] = issue.message
                popped_any = True
            if episode_errors:
                r["defects"]["episode"] = episode_errors
            r["phase"] = "QC Blocked" if (episode_errors or not popped_any) else "Pending"
        else:
            r["phase"] = "Ready"
    state.save(audit, r)
    if r["phase"] == "Ready":
        state.install(audit, r)


_DASHBOARD_STATUS = {
    "Installed": "Installed",
    "Ready": "Ready",
    "Running": "Translating",
    "Pending": "Pending",
    "Pending CDN Translation": "Pending",
    "Installing": "Ready",
    "QC Blocked": "Isolated",
    "Review": "Isolated",
}


def dashboard_views(paths) -> list[dict]:
    """Read-only adapter exposing active RepairJobs in story_dashboard.render_unified()."""
    if not paths or not paths.work_dir or not paths.translation_root:
        return []
    resources = paths.translation_root / config._RESOURCES
    if not resources.is_dir():
        return []
    state_dir = paths.work_dir / ".local"
    recs = [
        r for r in state.records(state_dir, resources, strict=False)
        if r.get("phase") not in ("Undone", "Verified No Text")
    ]
    if not recs:
        return []

    grouped: dict[str, list[dict]] = defaultdict(list)
    for r in recs:
        attempt = r.get("attempt") or {}
        run = attempt.get("run") or "repair-pending"
        grouped[run].append(r)

    dash_path = str(config.checked(paths.work_dir / "dashboards" / "latest_dashboard.html"))
    views: list[dict] = []
    for run, items in sorted(grouped.items(), reverse=True):
        if all(r.get("phase") == "Installed" for r in items):
            continue
        items.sort(key=lambda x: x["key"])
        attempt = next((r.get("attempt") for r in items if r.get("attempt")), {}) or {}
        via = attempt.get("via", "agent")
        dest = attempt.get("destination") or str(paths.work_dir / "RepairJobs")
        prompt = attempt.get("prompt", "")
        episodes = []
        counts = Counter()
        by_batch: dict[str, list[dict]] = defaultdict(list)
        for r in items:
            st = _DASHBOARD_STATUS.get(r.get("phase", ""), "Pending")
            counts[st] += 1
            att = r.get("attempt") or {}
            bid = att.get("batch") or "b01"
            by_batch[bid].append(r)
            episodes.append({
                "id": r["key"],
                "status": st,
                "batch": bid,
                "file": att.get("fid") or _packet_fid(r),
                "reason": r.get("phase", ""),
            })
        batch_cards = []
        web_slug_any = None
        for bid, b_items in sorted(by_batch.items()):
            b_att = next((r.get("attempt") for r in b_items if r.get("attempt")), {}) or {}
            has_sub = bool(b_att.get("batch"))
            folder = (
                str(paths.work_dir / "RepairJobs" / run / bid if has_sub else paths.work_dir / "RepairJobs" / run)
                if run != "repair-pending" and via in {"agent", "hybrid"} else None
            )
            zip_path = (
                str(paths.work_dir / "RepairJobs" / run / f"{bid}.zip" if has_sub else paths.work_dir / "RepairJobs" / f"{run}.zip")
                if run != "repair-pending" and via in {"zip", "hybrid"} else None
            )
            web_slug = b_att.get("web_slug") if via == "web" else None
            web_slug_any = web_slug_any or web_slug
            web_prefix = b_att.get("exchange") if via == "web" else None
            prompts = (
                _repair_prompts(run, via, folder=folder, zip_path=zip_path, web_slug=web_slug, web_prefix=web_prefix)
                if run != "repair-pending" else {}
            )
            b_counts = Counter(_DASHBOARD_STATUS.get(r.get("phase", ""), "Pending") for r in b_items)
            batch_cards.append({
                "id": bid,
                "count": len(b_items),
                "first_id": b_items[0]["key"],
                "last_id": b_items[-1]["key"],
                "est_tokens": b_att.get("est_tokens"),
                "slots": b_att.get("slots", sum(len(r.get("parts") or {}) for r in b_items)),
                "oversized": False,
                "folder": folder,
                "zip": zip_path,
                "web_url": (b_att.get("destination") or dest) if via == "web" else None,
                **{f"{lane}_prompt": text for lane, text in prompts.items()},
                "counts": {s: b_counts[s] for s in ("Installed", "Ready", "Translating", "Pending", "Isolated", "Held")},
            })
        views.append({
            "run": run,
            "family": "Global Repair (Mixed)",
            "mode": "ZIP" if via == "zip" else via.title(),
            "db": "repair",
            "path": str(paths.work_dir / "RepairJobs" / run) if len(batch_cards) > 1 else dest,
            "prompt": "" if batch_cards else prompt,
            "episodes": episodes,
            "batches": batch_cards,
            "open_isolations": counts["Isolated"],
            "complete": all(r.get("phase") == "Installed" for r in items),
            "web_configured": bool(paths.web_repo or paths.web_repo_dir or web_slug_any),
            "web_publish_state": "published" if via == "web" else "",
            "dashboard_path": dash_path,
        })
    return views


def open_repair_dashboard(paths, *, active_run: str | None = None, enabled: bool = True) -> Path | None:
    """Render and open latest_dashboard.html for active Repair Jobs (Option 1 parity)."""
    views = dashboard_views(paths)
    if not views:
        return None
    dash_path = config.checked(paths.work_dir / "dashboards" / "latest_dashboard.html")
    write_bytes_atomic(dash_path, dashboard.render_unified(views).encode("utf-8"))
    dashboard.open_dashboard(
        dash_path,
        enabled=enabled,
        active_run=active_run or views[0].get("run"),
    )
    print("Dashboard:", dash_path)
    return dash_path
