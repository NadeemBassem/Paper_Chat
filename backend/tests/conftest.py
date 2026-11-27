import pytest

@pytest.fixture(autouse=True)
def isolate_env(tmp_path, monkeypatch):
    """Tests must not read a developer's local .env or real provider keys."""
    for name in ("PROVIDER","GEMINI_API_KEY","GEMINI_FREE_TIER_CONFIRMED","GEMINI_CHAT_MODEL",
                 "GEMINI_EMBEDDING_MODEL","OPENAI_API_KEY","CHAT_MODEL","MAX_DISTANCE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
