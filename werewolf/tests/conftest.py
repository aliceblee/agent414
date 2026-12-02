import pytest


@pytest.fixture(autouse=True)
def _werewolf_tests_stay_offline(tmp_path, monkeypatch):
    """Werewolf tests never write logs, game records or learned patterns into the repo,
    and never reach a paid model: a developer's real keys must not change what a test gets."""
    monkeypatch.setenv("ALTRUAGENT_DECISION_LOG_DIR", str(tmp_path / "decisions"))
    monkeypatch.setenv("ALTRUAGENT_GAME_MEMORY_DIR", str(tmp_path / "memory"))
    monkeypatch.setenv("WEREWOLF_AUTO_LEARN", "0")
    for name in ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "WEREWOLF_LLM_CHAT", "WEREWOLF_BRAIN", "WEREWOLF_WOLVES",
                 "LLM_PROVIDER", "CLAUDE_MODEL", "CLAUDE_EFFORT"):
        monkeypatch.delenv(name, raising=False)
