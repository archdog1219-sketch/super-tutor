"""API keys: where they live, that they never leave, and that they are masked everywhere."""

import json
import os
import stat

import pytest

from supertutor.llm.secrets import InvalidKey, SecretStore, redact


class FakeKeyring:
    def __init__(self):
        self.items = {}

    def get_password(self, service, name):
        return self.items.get((service, name))

    def set_password(self, service, name, value):
        self.items[(service, name)] = value

    def delete_password(self, service, name):
        self.items.pop((service, name), None)


KEY = "sk-test-1234567890abcdefghijklmnop"


def store(tmp_path, **kw):
    kw.setdefault("env", {})
    kw.setdefault("keyring_backend", None)
    return SecretStore(tmp_path, **kw)


def test_a_key_goes_to_the_os_keychain_when_there_is_one_and_not_to_disk(tmp_path):
    ring = FakeKeyring()
    s = store(tmp_path, keyring_backend=ring)
    s.set("openai", KEY)
    assert s.get("openai") == KEY and ring.items
    assert not (tmp_path / "secrets.json").exists()
    assert s.status("openai") == {"set": True, "source": "keychain", "hint": "…mnop"}


def test_without_a_keychain_the_key_is_kept_in_a_file_only_the_user_can_read(tmp_path):
    s = store(tmp_path)
    s.set("gemini", KEY)
    path = tmp_path / "secrets.json"
    assert json.loads(path.read_text())["gemini"] == KEY
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert s.status("gemini")["source"] == "file"
    assert store(tmp_path).get("gemini") == KEY


def test_environment_variables_win_and_are_reported_as_such(tmp_path):
    s = store(tmp_path, env={"OPENAI_API_KEY": "sk-env-1234567890abcdefghijkl"})
    s.set("openai", KEY)
    assert s.get("openai") == "sk-env-1234567890abcdefghijkl"
    assert s.status("openai")["source"] == "env"


def test_gemini_accepts_either_standard_variable(tmp_path):
    assert store(tmp_path, env={"GOOGLE_API_KEY": "AIza" + "x" * 35}).get("gemini").startswith("AIza")


def test_delete_removes_the_key_everywhere(tmp_path):
    ring = FakeKeyring()
    s = store(tmp_path, keyring_backend=ring)
    s.set("openai", KEY)
    s.delete("openai")
    assert s.get("openai") is None and s.status("openai") == {"set": False, "source": None, "hint": None}
    f = store(tmp_path)
    f.set("openai", KEY)
    f.delete("openai")
    assert f.get("openai") is None


def test_status_never_contains_the_key(tmp_path):
    s = store(tmp_path)
    s.set("openai", KEY)
    assert KEY not in json.dumps(s.status("openai"))


@pytest.mark.parametrize("bad", ["", "   ", "short", "has space inside the key value 123456", "line\nbreak" + "x" * 30, "x" * 500])
def test_obviously_wrong_keys_are_refused_without_echoing_them(tmp_path, bad):
    with pytest.raises(InvalidKey) as err:
        store(tmp_path).set("openai", bad)
    assert bad.strip() not in str(err.value) or not bad.strip()


def test_quotes_and_whitespace_around_a_pasted_key_are_removed(tmp_path):
    s = store(tmp_path)
    s.set("openai", f'  "{KEY}"\n')
    assert s.get("openai") == KEY


def test_claude_code_has_no_key_to_store(tmp_path):
    with pytest.raises(ValueError):
        store(tmp_path).set("claude_code", KEY)


def test_redact_removes_the_exact_key_and_anything_that_looks_like_one():
    text = f"error calling with key {KEY} and also AIza{'a' * 35} plus sk-ant-api03-abcdefghijklmnopqrstuv"
    out = redact(text, KEY)
    assert KEY not in out and "AIza" not in out and "sk-ant" not in out and "[redacted]" in out
