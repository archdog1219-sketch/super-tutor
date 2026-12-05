import pytest


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    """No test may touch the real data folder, the real keychain, or the network."""
    monkeypatch.setenv("SUPERTUTOR_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("SUPERTUTOR_FAKE_LLM", raising=False)
    monkeypatch.setenv("PYTHON_KEYRING_BACKEND", "keyring.backends.fail.Keyring")  # never the real keychain (it can prompt and hang)
    # keyring picks its backend once per process, so the variable alone is not enough: no test may ever reach the real keychain.
    monkeypatch.setattr("supertutor.llm.secrets._default_keyring", lambda: None)
    from supertutor.llm import client as llm_client

    llm_client._helper_resting_until.clear()
    monkeypatch.setenv("SUPERTUTOR_SEED", "off")  # tests that want preloaded questions switch it back on
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
