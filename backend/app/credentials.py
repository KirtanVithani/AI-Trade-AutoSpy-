"""Local secret storage.

Preferred: the operating system's keychain. Fallback: an encrypted file whose key sits
beside it with owner-only permissions. The fallback stops secrets leaking through a
copied database or backup; it cannot stop someone who can already read your files as you.
Secrets are never written to SQLite, logs or API responses.
"""
from __future__ import annotations

import json
import os
import threading

from . import config

SERVICE = "ai-trade-autopsy"
NAMES = {"upstox", "openai", "anthropic", "gemini"}
_lock = threading.Lock()


class _Keychain:
    label = "system keychain"

    def __init__(self):
        import keyring
        from keyring.backends import fail

        self.k = keyring
        backend = keyring.get_keyring()
        if isinstance(backend, fail.Keyring) or backend.priority < 1:
            raise RuntimeError("no usable keychain")
        self.k.get_password(SERVICE, "probe")  # raises if the keychain is locked or absent

    def get(self, name): return self.k.get_password(SERVICE, name)
    def set(self, name, value): self.k.set_password(SERVICE, name, value)

    def delete(self, name):
        if self.get(name) is not None:
            self.k.delete_password(SERVICE, name)


class _EncryptedFile:
    label = "encrypted local file"

    def __init__(self):
        from cryptography.fernet import Fernet

        self.path = config.DATA_DIR / "secrets.enc"
        key_path = config.DATA_DIR / "secrets.key"
        if not key_path.exists():
            self._write(key_path, Fernet.generate_key())
        self.f = Fernet(key_path.read_bytes())

    @staticmethod
    def _write(path, data: bytes):
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)

    def _load(self) -> dict:
        return json.loads(self.f.decrypt(self.path.read_bytes())) if self.path.exists() else {}

    def _save(self, d): self._write(self.path, self.f.encrypt(json.dumps(d).encode()))
    def get(self, name): return self._load().get(name)
    def set(self, name, value): self._save({**self._load(), name: value})
    def delete(self, name): self._save({k: v for k, v in self._load().items() if k != name})


_store = None


def store():
    global _store
    with _lock:
        if _store is None:
            if os.environ.get("ATA_CREDENTIALS") == "file":
                _store = _EncryptedFile()
            else:
                try:
                    _store = _Keychain()
                except Exception:
                    _store = _EncryptedFile()
        return _store


def get(name: str) -> str | None:
    assert name in NAMES
    return store().get(name)


def put(name: str, value: str) -> None:
    assert name in NAMES
    store().set(name, value.strip())


def delete(name: str) -> None:
    assert name in NAMES
    store().delete(name)


def describe(name: str) -> dict:
    v = get(name)
    return {"configured": bool(v), "hint": f"…{v[-4:]}" if v and len(v) >= 12 else None, "storage": store().label}
