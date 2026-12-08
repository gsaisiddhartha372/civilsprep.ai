"""API keys, stored only on this computer.

On Windows keys are encrypted with DPAPI (tied to your Windows login), so
copying the file to another PC or user account does not reveal them.
Keys are never logged, never shown back in the UI, and never sent anywhere
except to the provider they belong to.
"""
from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path


def _dpapi(data: bytes, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = Blob()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(blob_in), None, None, None, None, 0x1, ctypes.byref(blob_out))  # UI_FORBIDDEN
    if not ok:
        raise OSError("Windows could not encrypt/decrypt the key")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


class KeyStore:
    def __init__(self, path: Path):
        self.path = path
        self.encrypted = sys.platform == "win32"

    def _load(self) -> dict:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data), encoding="utf-8")
        if os.name != "nt":
            os.chmod(self.path, 0o600)

    def get(self, provider: str) -> str:
        raw = self._load().get(provider)
        if not raw:
            return ""
        try:
            blob = base64.b64decode(raw)
            return (_dpapi(blob, False) if self.encrypted else blob).decode()
        except (OSError, ValueError):
            return ""

    def set(self, provider: str, key: str) -> None:
        key = key.strip()
        data = self._load()
        if not key:
            data.pop(provider, None)
        else:
            blob = key.encode()
            data[provider] = base64.b64encode(_dpapi(blob, True) if self.encrypted else blob).decode()
        self._save(data)

    def status(self) -> dict[str, bool]:
        """Which providers have a key, without revealing any key."""
        return {p: bool(v) for p, v in self._load().items()}
