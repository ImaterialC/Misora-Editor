"""One repair assignment per selection, with private occurrence bindings."""
from datetime import datetime
import hashlib
import re
import secrets
from dataclasses import replace

from . import repair_state as state, story_config as config, story_dispatch as dispatch
from . import story_packet, story_worker as worker, story_qc, story_web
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


def send(audit, selected, via, *, publish=False):
    if via not in {"agent", "zip", "hybrid", "web"} or publish != (via == "web"):
        raise ValueError("Explicit Web approval required")
    run = datetime.now().strftime("%Y%m%d-") + secrets.token_hex(5)
    lib = RepairLibrary(audit, run)
    glossary = load(lib.glossary_path)
    wf = config.load_misora_config(audit.config_path).get("story_workflow", {})
    no_db = wf.get("no_db") is True
    resolution = units.resolve(lib.dispatch_db(no_db), glossary, no_db=no_db)
    packets, attempts = {}, {}
    tokens, slots = config.BATCH_OVERHEAD_TOKENS, 0
    for r in sorted(selected, key=lambda x: x["key"]):
        if r["phase"] != "Pending" or r["key"] in attempts:
            raise ValueError("Already dispatched or not approved")
        if r["accepted"] and r.get("glossary") != glossary.digest:
            raise ValueError("Glossary changed during repair")
        state.stage(audit, r)
        packet, private = _packet(audit, r, glossary, resolution)
        fid = worker.digest(worker.encode([run, r["key"], private["ids"], r["binding"]]))[:24]
        packets[fid] = worker.encode(packet)
        tokens += dispatch.estimate_episode_tokens(packet)
        slots += len(packet["lines"])
        raw = worker.encode(private)
        if max(len(raw), len(packets[fid])) > worker.LIMIT:
            raise ValueError("Packet exceeds worker limit")
        write_bytes_atomic(lib.private / (fid + ".json"), raw, overwrite=False)
        attempts[r["key"]] = dict(run=run, fid=fid, via=via, private=worker.digest(raw))
    if not packets or len(packets) != len(selected):
        raise ValueError("Empty or duplicate assignment")
    if via != "agent" and (tokens > getattr(audit.paths, via + "_batch_tokens")
                           or (via in {"web", "hybrid"} and slots > config.DEFAULT_WEB_MAX_SLOTS)
                           or len(selected) > 500):
        raise ValueError(f"{tokens} tokens / {slots} slots exceed {via}. Choose Agent or fewer episodes.")
    files, job = dispatch._job_files(run, MIXED, via, None, packets, {}, [])
    if {n: v for n, v in files.items() if n.startswith("packets/")} != {
            f"packets/{k}.json": v for k, v in packets.items()}:
        raise ValueError("Packet export mismatch")
    for r in selected:
        state.verify(audit, r)
    # Build and validate local output before reserving attempts. A Web request
    # can succeed remotely even if the response is lost, so reserve before POST.
    if publish:
        slug = story_web.repair_board(lib)
        board_head, existing = story_web.repair_publication(lib, run, slug)
        if existing is not None:
            raise ValueError("Web run already exists")
        exchange = f"{story_web._WEB_PREFIX}/{run}/{secrets.token_hex(5)}"
        record = dict(run=run, version=4, via=via, bindings={fid: {"file": fid} for fid in packets},
                      exchange=exchange, web_slug=slug, web_publish_state="prepared", job=job)
        lib.persist(record)
        for attempt in attempts.values():
            attempt.update(web_slug=slug, exchange=exchange, web_base_sha=board_head)
    else:
        folder = lib.exchange_dir
        prompt = files["AGENTS.md"].decode()
        if via in {"zip", "hybrid"}:
            dispatch._write_zip(folder.with_suffix(".zip"), files, prompt + "\n" + dispatch.DIRECT)
        if via in {"agent", "hybrid"}:
            dispatch._write_job(folder, files, prompt)
            worker.check_job_hygiene(folder, expected=job)
    destination = f"https://github.com/{slug}/tree/main/{exchange}" if publish else str(lib.exchange_dir)
    for r in selected:
        r.update(phase="Running", glossary=glossary.digest,
                 attempt=dict(attempts[r["key"]], job=job, names=list(packets),
                              destination=destination))
        state.save(audit, r)
    if publish:
        record["web_publish_state"] = "publishing"
        lib.persist(record)
        published = lib._publish_packets(record, packets)
        lib.persist(published)
        return published["destination"]
    return str(folder.with_suffix(".zip") if via == "zip" else folder)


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

    # A legacy interrupted Git push can lack both the receipt and the prefix.
    # Only a unique, byte-identical assignment can establish its identity.
    slug = attempt.get("web_slug") or record.get("web_slug") or story_web.repair_board(lib)
    head, blobs = story_web.repair_publication(lib, run, slug)
    if blobs is None:
        # A changed board may have published and then pruned this run.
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
    root = lib.exchange_dir
    archive = config.checked(root.with_suffix(".results.zip"))
    answers = dispatch._read_zip(archive, names) if via in {"zip", "hybrid"} and archive.exists() else {}
    if via in {"agent", "hybrid"}:
        worker.check_job_hygiene(root, expected=attempt["job"])
        for name in names:
            for filename in (name, name[:-5] + ".txt", ".ckpt_" + name):
                path = config.checked(root / "results" / filename)
                if path.exists():
                    ckpt = filename.startswith(".ckpt_")
                    if ckpt and name in answers:
                        continue
                    raw = worker._read_bytes(path)
                    if name in answers and (answers[name][1] or not dispatch._same_reply(answers[name][0], raw)):
                        answers[name] = ValueError(f"Conflicting results for {name}")
                        break
                    answers[name] = raw, ckpt
    return answers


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
    state.verify(audit, r)
    cache_key = (run, attempt["job"])
    if cache_key not in cache:
        cache[cache_key] = _answers(lib, attempt)
    answers = cache[cache_key]
    if answers is None:
        r["phase"] = "Pending"
        r.pop("attempt")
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
        if japanese(text) or story_packet.BREAK.search(text):
            issues[k] = "Japanese or line break remains"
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
        # Cross-line QC runs on the full private selection, including prior attempts.
        fields, lines, values = [], {}, {}
        for i, (address, part) in enumerate(r["parts"].items(), 1):
            key = str(i)
            role = r["family"] if r["family"] != "adv" else part["key"].split(":")[-1]
            lines[key] = dict(text=part["text"], box=part["box"], role=role)
            fields.append(dict(rows=[part["record"]], arg=part["arg"], box=part["box"], role=role,
                               segment=part["segment"], ids={"0": key}, parts=[part["text"]]))
            values[key] = r["accepted"][address]
        errors, warnings = story_qc.check_translation_qc(
            {"lines": lines, "tokens": {}}, values, fields, family=FAMILIES[r["family"]], sid=r["sid"])
        r["warnings"] = [w.to_dict() for w in warnings]
        if errors:
            for issue in errors:
                if issue.slot not in lines:
                    r["phase"] = "Review"
                    r["defects"]["episode"] = issue.message
                    continue
                address = list(r["parts"])[int(issue.slot)-1]
                r["accepted"].pop(address, None)
                r["defects"][address] = issue.message
        else:
            r["phase"] = "Ready"
    state.save(audit, r)
    if r["phase"] == "Ready":
        state.install(audit, r)
