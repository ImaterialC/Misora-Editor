#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
misora.core.mtl_plugins.atlas_worker - Isolated 32-bit Python worker for ATLAS V14 (DEC-25).

MIT stdlib-only worker launched under:
  python32.exe -I -B -u atlas_worker.py

Implements Addendum #2 (#7718916477) native stdout isolation (FD 1 -> FD 2 AND
Win32 STD_OUTPUT_HANDLE -> STD_ERROR_HANDLE) before loading AtleCont.dll, and
executes the verified cdecl lifecycle over bounded single-line NDJSON stdio.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import os
import sys
from pathlib import Path
from typing import Any, BinaryIO, Dict, Optional

PROTOCOL_VERSION = 1
MAX_REQUEST_BYTES = 65536
MAX_RESPONSE_BYTES = 131072

_STD_OUTPUT_HANDLE = wintypes.DWORD(-11 & 0xFFFFFFFF)
_STD_ERROR_HANDLE = wintypes.DWORD(-12 & 0xFFFFFFFF)
_SEM_FAILCRITICALERRORS = 0x0001
_SEM_NOGPFAULTERRORBOX = 0x0002
_LOAD_WITH_ALTERED_SEARCH_PATH = 0x00000008


def _configure_kernel32() -> ctypes.WinDLL:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.SetErrorMode.argtypes = [wintypes.UINT]
    kernel32.SetErrorMode.restype = wintypes.UINT
    kernel32.GetStdHandle.argtypes = [wintypes.DWORD]
    kernel32.GetStdHandle.restype = wintypes.HANDLE
    kernel32.SetStdHandle.argtypes = [wintypes.DWORD, wintypes.HANDLE]
    kernel32.SetStdHandle.restype = wintypes.BOOL
    kernel32.FreeLibrary.argtypes = [wintypes.HMODULE]
    kernel32.FreeLibrary.restype = wintypes.BOOL
    return kernel32


def _isolate_protocol_pipes(kernel32: ctypes.WinDLL) -> tuple[BinaryIO, BinaryIO]:
    """Isolate NDJSON stdio from native CRT / Win32 stdout noise before loading AtleCont.dll."""
    proto_fd = os.dup(1)
    os.set_inheritable(proto_fd, False)
    os.dup2(2, 1)
    err_handle = kernel32.GetStdHandle(_STD_ERROR_HANDLE)
    if err_handle and err_handle != wintypes.HANDLE(-1).value:
        kernel32.SetStdHandle(_STD_OUTPUT_HANDLE, err_handle)
    sys.stdout = sys.stderr
    proto_in = os.fdopen(0, "rb", buffering=0)
    proto_out = os.fdopen(proto_fd, "wb", buffering=0)
    return proto_in, proto_out


def _write_frame(proto_out: BinaryIO, payload: Dict[str, Any]) -> None:
    encoded = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("utf-8") + b"\n"
    if len(encoded) > MAX_RESPONSE_BYTES:
        fallback = json.dumps(
            {
                "v": PROTOCOL_VERSION,
                "id": payload.get("id"),
                "ok": False,
                "error": "ATLAS worker response exceeded 128 KiB protocol limit.",
            },
            ensure_ascii=True,
            separators=(",", ":"),
        ).encode("utf-8") + b"\n"
        proto_out.write(fallback)
        proto_out.flush()
        return
    proto_out.write(encoded)
    proto_out.flush()


class _AtlasEngineSession:
    """Manage AtleCont.dll cdecl initialization, translation, and deterministic teardown."""

    def __init__(self, dll_dir: Path, kernel32: ctypes.WinDLL) -> None:
        self._kernel32 = kernel32
        self._dll_path = dll_dir / "AtleCont.dll"
        if not self._dll_path.is_file():
            raise FileNotFoundError(f"AtleCont.dll not found in {dll_dir}")

        # Keep both 30,000-byte engine buffers alive until after DestroyEngine + FreeLibrary.
        self._buf1 = ctypes.create_string_buffer(30000)
        self._buf2 = ctypes.create_string_buffer(30000)
        self._dll = ctypes.CDLL(str(self._dll_path), winmode=_LOAD_WITH_ALTERED_SEARCH_PATH)
        self._initialized = False
        self._engine_created = False

        self._dll.AtlInitEngineData.argtypes = [
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_void_p,
        ]
        self._dll.AtlInitEngineData.restype = ctypes.c_int

        self._dll.CreateEngine.argtypes = [
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_char_p,
        ]
        self._dll.CreateEngine.restype = ctypes.c_int

        self._dll.TranslatePair.argtypes = [
            ctypes.c_char_p,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_size_t),
        ]
        self._dll.TranslatePair.restype = ctypes.c_int

        self._dll.FreeAtlasData.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        self._dll.FreeAtlasData.restype = None

        self._dll.DestroyEngine.argtypes = []
        self._dll.DestroyEngine.restype = ctypes.c_int

        rc_init = self._dll.AtlInitEngineData(0, 2, self._buf1, 0, self._buf2)
        if rc_init != 0:
            raise RuntimeError(f"AtlInitEngineData failed with code {rc_init}")
        self._initialized = True

        rc_eng = self._dll.CreateEngine(1, 1, 0, b"General")
        if rc_eng != 1:
            raise RuntimeError(f"CreateEngine failed with code {rc_eng}")
        self._engine_created = True

    def translate(self, text: str) -> str:
        if "\x00" in text:
            raise ValueError("Input contains NUL byte.")
        src_bytes = text.encode("cp932", errors="strict")
        outp = ctypes.c_void_p()
        tmp = ctypes.c_void_p()
        size = ctypes.c_size_t()
        try:
            rc = self._dll.TranslatePair(
                src_bytes,
                ctypes.byref(outp),
                ctypes.byref(tmp),
                ctypes.byref(size),
            )
            if rc != 0:
                raise RuntimeError(f"TranslatePair failed with code {rc}")
            if not outp.value:
                return ""
            raw_out = ctypes.string_at(outp.value)
            return raw_out.decode("cp932", errors="strict")
        finally:
            if outp.value:
                try:
                    self._dll.FreeAtlasData(outp, None, None, None)
                except Exception:
                    pass
            if tmp.value:
                try:
                    self._dll.FreeAtlasData(tmp, None, None, None)
                except Exception:
                    pass

    def close(self) -> None:
        if self._engine_created and self._dll is not None:
            try:
                self._dll.DestroyEngine()
            except Exception:
                pass
            self._engine_created = False
        handle = getattr(self._dll, "_handle", None) if self._dll is not None else None
        self._dll = None
        if handle:
            try:
                self._kernel32.FreeLibrary(wintypes.HMODULE(handle))
            except Exception:
                pass
        self._buf1 = None  # type: ignore[assignment]
        self._buf2 = None  # type: ignore[assignment]


def main() -> int:
    if sys.platform != "win32":
        sys.stderr.write("atlas_worker requires Windows.\n")
        return 2

    kernel32 = _configure_kernel32()
    kernel32.SetErrorMode(_SEM_FAILCRITICALERRORS | _SEM_NOGPFAULTERRORBOX)
    proto_in, proto_out = _isolate_protocol_pipes(kernel32)

    session: Optional[_AtlasEngineSession] = None
    try:
        session = _AtlasEngineSession(Path(os.getcwd()), kernel32)
        while True:
            raw_line = proto_in.readline(MAX_REQUEST_BYTES + 1)
            if not raw_line:
                break
            if len(raw_line) > MAX_REQUEST_BYTES or not raw_line.endswith(b"\n"):
                _write_frame(
                    proto_out,
                    {
                        "v": PROTOCOL_VERSION,
                        "id": None,
                        "ok": False,
                        "error": "ATLAS worker request exceeded 64 KiB protocol limit.",
                    },
                )
                return 3

            req_id = None
            try:
                req = json.loads(raw_line.decode("utf-8"))
                if not isinstance(req, dict):
                    raise ValueError("Request frame must be a JSON object.")
                req_id = req.get("id")
                if req.get("v") != PROTOCOL_VERSION:
                    raise ValueError(f"Unsupported protocol version: {req.get('v')!r}")
                op = req.get("op")
                if op == "hello":
                    _write_frame(
                        proto_out,
                        {
                            "v": PROTOCOL_VERSION,
                            "id": req_id,
                            "ok": True,
                            "engine": "ATLAS V14",
                            "pid": os.getpid(),
                        },
                    )
                elif op == "translate":
                    text = req.get("text")
                    if not isinstance(text, str):
                        raise ValueError("'text' must be a string.")
                    translated = session.translate(text)
                    _write_frame(
                        proto_out,
                        {
                            "v": PROTOCOL_VERSION,
                            "id": req_id,
                            "ok": True,
                            "text": translated,
                        },
                    )
                elif op == "shutdown":
                    _write_frame(
                        proto_out,
                        {
                            "v": PROTOCOL_VERSION,
                            "id": req_id,
                            "ok": True,
                        },
                    )
                    return 0
                else:
                    raise ValueError(f"Unknown worker operation: {op!r}")
            except Exception as exc:
                _write_frame(
                    proto_out,
                    {
                        "v": PROTOCOL_VERSION,
                        "id": req_id,
                        "ok": False,
                        "error": str(exc),
                    },
                )
        return 0
    except Exception as exc:
        try:
            _write_frame(
                proto_out,
                {
                    "v": PROTOCOL_VERSION,
                    "id": None,
                    "ok": False,
                    "error": f"ATLAS worker initialization failed: {exc}",
                },
            )
        except Exception:
            pass
        sys.stderr.write(f"atlas_worker fatal error: {exc}\n")
        return 1
    finally:
        if session is not None:
            session.close()


if __name__ == "__main__":
    raise SystemExit(main())
