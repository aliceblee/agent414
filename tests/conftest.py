import os

# Tests never write match traces into the repo, and never call out to a live model:
# tactician tests inject their own fake clients.
os.environ["RA_TRACE"] = "0"
os.environ["TRACE"] = "0"
os.environ["POKEMON_JEV"] = "0"
os.environ["POKEMON_BRAIN"] = "off"  # nor GPT or Claude (common/openrouter.py, common/claude.py)


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _werewolf_writes_nothing_and_calls_no_model(tmp_path, monkeypatch):
    """Tests that reach our Werewolf agent through the dispatcher keep its decision logs and
    game memory out of the repo, and never use a developer's real model keys."""
    monkeypatch.setenv("ALTRUAGENT_DECISION_LOG_DIR", str(tmp_path / "decisions"))
    monkeypatch.setenv("ALTRUAGENT_GAME_MEMORY_DIR", str(tmp_path / "memory"))
    monkeypatch.setenv("WEREWOLF_AUTO_LEARN", "0")
    for name in ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "WEREWOLF_LLM_CHAT", "WEREWOLF_BRAIN"):
        monkeypatch.delenv(name, raising=False)
