"""Where API keys are kept, and how they are kept out of sight.

Order of preference when reading: an environment variable, the operating system's keychain, then a file in the data
folder. Writing prefers the keychain; the file is only used when there is no keychain, and it is created readable by the
current user alone. Keys are never returned to the web page (only whether one is set and its last four characters), never
written to logs, and scrubbed from every error message.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
from typing import Any

SERVICE = "super-tutor"
#: Keys kept only in the app's private settings file, never in the operating system keychain. The Desmos key is a page key that is public in the page's
#: own code, and the keychain asks for permission whenever the app is rebuilt or updated, which would freeze the server until someone clicked Allow.
FILE_ONLY = frozenset({"desmos"})
ENV_NAMES = {
    "anthropic": ("ANTHROPIC_API_KEY",),
    "openai": ("OPENAI_API_KEY",),
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    # Each helper preset keeps its own key, named by the preset id, so several can be saved side by side as a fallback chain.
    "helper-gemini": (), "groq": (), "nvidia": (), "openrouter": (), "ollama": (), "custom": (),
    "desmos": ("DESMOS_API_KEY",),  # for the Desmos calculator; it is a page key, but still kept out of the code and the repo
}
_LOOKS_LIKE_A_KEY = re.compile(r"sk-[A-Za-z0-9_\-]{16,}|AIza[0-9A-Za-z_\-]{20,}|Bearer\s+[A-Za-z0-9._\-]{16,}")


class InvalidKey(ValueError):
    """The text pasted does not look like an API key. The message never repeats it."""


def redact(text: str, *secrets_: str | None) -> str:
    for secret in secrets_:
        if secret:
            text = text.replace(secret, "[redacted]")
    return _LOOKS_LIKE_A_KEY.sub("[redacted]", text)


def clean_key(value: str) -> str:
    key = (value or "").strip().strip("\"'").strip()
    if not 16 <= len(key) <= 400 or re.search(r"\s", key):
        raise InvalidKey("That doesn't look like an API key. Paste the whole key, with no spaces or line breaks.")
    return key


def _default_keyring() -> Any | None:
    try:
        import keyring
        from keyring.backends import fail

        return None if isinstance(keyring.get_keyring(), fail.Keyring) else keyring
    except Exception:  # noqa: BLE001 - no usable keychain on this machine
        return None


class SecretStore:
    def __init__(self, directory: Path, *, env: Any = None, keyring_backend: Any = "auto"):
        self._file = Path(directory) / "secrets.json"
        self._env = os.environ if env is None else env
        self._ring = _default_keyring() if keyring_backend == "auto" else keyring_backend

    # ---- reading
    def _from_env(self, provider: str) -> str | None:
        for name in ENV_NAMES.get(provider, ()):
            if (value := self._env.get(name, "").strip()):
                return value
        return None

    def _from_ring(self, provider: str) -> str | None:
        if self._ring is None or provider in FILE_ONLY:
            return None
        try:
            return self._ring.get_password(SERVICE, provider) or None
        except Exception:  # noqa: BLE001
            return None

    def _read_file(self) -> dict[str, str]:
        try:
            data = json.loads(self._file.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _resolve(self, provider: str) -> tuple[str | None, str | None]:
        if value := self._from_env(provider):
            return value, "env"
        if value := self._from_ring(provider):
            return value, "keychain"
        if value := self._read_file().get(provider):
            return value, "file"
        return None, None

    def get(self, provider: str) -> str | None:
        return self._resolve(provider)[0]

    def status(self, provider: str) -> dict[str, Any]:
        value, source = self._resolve(provider)
        return {"set": bool(value), "source": source, "hint": f"…{value[-4:]}" if value else None}

    # ---- writing
    def set(self, provider: str, value: str) -> None:
        if provider not in ENV_NAMES:
            raise ValueError(f"{provider} does not use an API key")
        key = clean_key(value)
        if self._ring is not None and provider not in FILE_ONLY:
            try:
                self._ring.set_password(SERVICE, provider, key)
                self._drop_from_file(provider)
                return
            except Exception:  # noqa: BLE001 - fall through to the file
                pass
        data = self._read_file()
        data[provider] = key
        self._write_file(data)

    def delete(self, provider: str) -> None:
        if self._ring is not None and provider not in FILE_ONLY:
            try:
                self._ring.delete_password(SERVICE, provider)
            except Exception:  # noqa: BLE001 - nothing stored there
                pass
        self._drop_from_file(provider)

    def _drop_from_file(self, provider: str) -> None:
        data = self._read_file()
        if provider in data:
            del data[provider]
            self._write_file(data)

    def _write_file(self, data: dict[str, str]) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._file.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out)
        os.replace(tmp, self._file)
        try:
            os.chmod(self._file, 0o600)
        except OSError:
            pass
