import pytest


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    """No test may touch the real data folder, the real keychain, or the network."""
    monkeypatch.setenv("SUPERSAT_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("SUPERSAT_FAKE_LLM", raising=False)
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
