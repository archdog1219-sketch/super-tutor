import pytest


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    """No test may touch the real data folder, the real keychain, or the network."""
    monkeypatch.setenv("SUPERTUTOR_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("SUPERTUTOR_FAKE_LLM", raising=False)
    monkeypatch.setenv("SUPERTUTOR_SEED", "off")  # tests that want preloaded questions switch it back on
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
