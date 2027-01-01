"""One invocation per translation. The selected program runs with the user's rights."""
from __future__ import annotations

from functools import partial
import json
import math
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import threading
import time

from core import win32_process
from core.mtl_plugins.atlas_supervisor import RequestCancelledError

ENGINE_ID = "Custom Offline CLI"
PROTOCOLS = ("json_stdin", "plain_stdin")
MAX_INPUT = 65536
MAX_OUTPUT = 131072


def parse_arguments(value):
    if not isinstance(value, str) or len(value) > 16384:
        raise ValueError("Expected a JSON argument array up to 16 KiB.")
    try:
        args = json.loads(value)
    except (ValueError, RecursionError):
        raise ValueError("Enter arguments as a JSON array of strings.") from None
    if not isinstance(args, list) or len(args) > 128 or any(
        not isinstance(a, str) or "\0" in a for a in args
    ):
        raise ValueError("Expected up to 128 command arguments without NUL.")
    return args


def canonical_cli_identity(exe, args, protocol):
    if not isinstance(exe, str) or not exe or "\0" in exe or protocol not in PROTOCOLS:
        return ""
    path = Path(exe)
    if not path.is_absolute() or ".." in path.parts:
        return ""
    try:
        argv = parse_arguments(args)
    except ValueError:
        return ""
    # Never resolve a link, collapse traversal or case-fold a case-sensitive target.
    return json.dumps([str(path), argv, protocol], ensure_ascii=True, separators=(",", ":"))


def config_identity(cfg):
    return canonical_cli_identity(getattr(cfg, "custom_cli_exe", ""),
                                  getattr(cfg, "custom_cli_args", ""),
                                  getattr(cfg, "custom_cli_protocol", ""))


def validate_executable(exe):
    path = Path(exe)
    if not path.is_absolute() or ".." in path.parts or "\0" in exe:
        raise ValueError("Choose an absolute local executable path without traversal.")
    if os.name == "nt" and (
        not re.fullmatch(r"[a-zA-Z]:", path.drive) or path.suffix.lower() != ".exe"
        or any(":" in p or p.endswith((" ", ".")) for p in path.parts[1:])
    ):
        raise ValueError("Choose a local console .exe on a drive.")
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("The executable path contains a link or reparse point.")
    if not stat.S_ISREG(info.st_mode) or not os.access(path, os.X_OK):
        raise ValueError("Select an executable file.")
    if os.name == "nt":
        win32_process.inspect_pe_image(path, expect_dll=False, require_cui=True, x86_only=False,
                                       gui_error="Custom CLI requires a console executable.")
    return path


def _spawn(path, args):
    argv = [str(path), *args]
    if os.name == "nt":
        return win32_process.spawn_contained_process(
            path, argv, path.parent, k32=win32_process._load_kernel32(), pipe_buffer_size=65536,
            attach=lambda stdin, stdout, stderr, control: (stdin, stdout, stderr, control),
        )
    child = subprocess.Popen(argv, cwd=path.parent, shell=False, start_new_session=True,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             bufsize=0)

    def kill():
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait(timeout=2)

    def poll():
        code = child.poll()
        return code is not None, code

    return child.stdin, child.stdout, child.stderr, win32_process.ProcessControl(
        kill, poll, threading.Event()
    )


def _exchange(path, args, payload, timeout, check):
    output = bytearray()
    errors = []
    deadline = time.monotonic() + timeout

    def pump(stream, limit):
        try:
            with stream:
                if not limit:
                    pending = memoryview(payload)
                    while pending:
                        sent = stream.write(pending)
                        if not sent:
                            raise ValueError("CLI refused input.")
                        pending = pending[sent:]
                    stream.flush()
                    return
                while chunk := stream.read(min(8192, limit + 1)):
                    limit -= len(chunk)
                    if limit < 0:
                        raise ValueError("CLI output exceeded its byte limit.")
                    if stream is stdout:
                        output.extend(chunk)
        except Exception as exc:
            errors.append(exc)

    check()
    stdin, stdout, stderr, control = _spawn(path, args)
    threads = []
    failed = False
    try:
        for stream, limit in ((stdout, MAX_OUTPUT), (stderr, 16384), (stdin, 0)):
            thread = threading.Thread(target=pump, args=(stream, limit), daemon=True)
            thread.start()
            threads.append(thread)
        while True:
            check()
            if errors:
                raise ValueError("CLI pipe failure or output limit exceeded.") from errors[0]
            if time.monotonic() >= deadline:
                raise TimeoutError("Custom CLI timed out.")
            done, code = control.poll_exit()
            if done and not any(t.is_alive() for t in threads):
                if code != 0 or errors:
                    raise ValueError(f"Custom CLI failed (exit {code}).")
                return output.decode("utf-8", "strict")
            time.sleep(0.02)
    except BaseException:
        failed = True
        raise
    finally:
        cleanup_error = None
        actions = [control.kill]
        actions.extend(partial(thread.join, timeout=1) for thread in threads)
        actions.extend(stream.close for stream in (stdin, stdout, stderr) if not stream.closed)
        for action in actions:
            try:
                action()
            except Exception as exc:
                cleanup_error = cleanup_error or exc
        if cleanup_error is not None and not failed:
            raise cleanup_error


def _response(pairs):
    if len(pairs) != 1 or pairs[0][0] != "translation" or not isinstance(pairs[0][1], str):
        raise ValueError('Expected one JSON field named "translation" containing a string.')
    return dict(pairs)


def translate(text, cfg, *, plugin_runtime=None, cancel_event=None, expected_markers=None, **_):
    identity = config_identity(cfg)

    def check():
        if cancel_event is not None and cancel_event.is_set():
            raise RequestCancelledError("Custom CLI cancelled.")
        if not identity or plugin_runtime is None or config_identity(cfg) != identity:
            raise ValueError("Custom CLI requires saved consent for this exact configuration.")
        plugin_runtime.require_consent(ENGINE_ID, cfg)

    check()
    exe, args, protocol = json.loads(identity)
    if len(text) > MAX_INPUT or "\0" in text:
        raise ValueError("Invalid or oversized CLI input.")
    request = text
    if protocol == "json_stdin":
        request = json.dumps(dict(text=text, src_lang=cfg.src_lang, tgt_lang=cfg.tgt_lang),
                             ensure_ascii=False) + "\n"
    payload = request.encode("utf-8")
    if len(payload) > MAX_INPUT or not math.isfinite(cfg.timeout_sec):
        raise ValueError("Invalid CLI request size or timeout.")
    path = validate_executable(exe)
    result = _exchange(path, args, payload, min(120, max(0.1, cfg.timeout_sec)), check)
    check()
    if protocol == "json_stdin":
        obj = json.loads(result, object_pairs_hook=_response)
        if not isinstance(obj, dict):
            raise ValueError("Expected a JSON translation object.")
        result = obj["translation"]
    if not result.strip() or "\0" in result:
        raise ValueError("Invalid CLI translation.")
    result.encode("utf-8", "strict")
    if expected_markers is not None:
        markers = re.findall(r"__M_\d+__", result)
        if markers != list(expected_markers) or re.findall(r"__\s*[Mm]_\s*\d+\s*__", result) != markers:
            raise ValueError("Custom CLI changed protected markers.")
    return result
