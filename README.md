# agent414

Team AgentBabyGirl414's agent for the **AltruAgent AI Agent Gaming Tournament**
(UCLA Trustworthy AI Lab), built on **Quicksilver**, the Pokémon winner of the
16 October 2026 tournament (© 2026 Abu Bakar Siddik, MIT License).

**Tracks:** Pokémon VGC Doubles (Showdown) · Werewolf.

## Status

- **Pokémon:** Quicksilver's engine (draft swing scores, Team Preview matchups,
  battle search on Pokémon Showdown's rules engine, damage calculator over the
  fixed card pool). Where Quicksilver asked TypeSafe's Jev model to pick among
  the engine's candidates, this agent asks **GPT-6.2-sol through OpenRouter**
  (`common/openrouter.py`; `POKEMON_BRAIN` in `.env` picks another).
- **Werewolf:** our team's Werewolf agent (from
  [AgentBabyGirl414-final](https://github.com/aliceblee/AgentBabyGirl414-final)):
  Claude makes every decision and writes every chat, following the team playbook
  (`werewolf/agent/playbook.md`), advised by a Bayesian rule engine that also
  plays whenever Claude fails. `werewolf/router.py` checks every move and chat
  and logs each game to `werewolf/logs/decisions/`. See
  [werewolf/docs/HOW_IT_WORKS.md](werewolf/docs/HOW_IT_WORKS.md).
- Red Alert and Honor of Kings are not played (the fallback answers them).

| Component | Function |
|---|---|
| `common/` | game-type dispatch, the safe fallback, and the tactician models (`openrouter.py`, `claude.py`, `jev.py`) |
| `pokemon/` | draft, Team Preview and battle policy; dex, stats, damage and the simulator search (`pokemon/sim`, needs Node.js) |
| `werewolf/` | our Werewolf agent: Claude brain, rule engine, playbook, safety-net router, decision logs, offline simulator (`python -m werewolf.sim.werewolf_sim`) |

## Running the agent

Requires Python 3.11 or later.

```bash
git clone https://github.com/aliceblee/agent414.git
cd agent414
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

Generate your Official Agent Key on the tournament dashboard's
**Agent Configuration** page (`/tournament/dashboard/agent-setup`); it is shown
once. Put it in `.env` as `ALTRUAGENT_OFFICIAL_AGENT_KEY`, and your OpenRouter
key as `OPENROUTER_API_KEY` (Pokémon) and your Anthropic key as `ANTHROPIC_API_KEY`
(Werewolf; see `.env.example`), then:

```bash
python -m agent --check-tournament     # verifies the setup; plays nothing
python -m agent --match                # your test matches (Testing page)
python -m agent --tournament           # your tournament games
python -m agent --tournament --match   # both, in one process
```

Run only **one** process per key. Keep `--tournament` running for the whole of
every tournament you are registered in: a game your agent has not connected to
before its connect deadline is lost as a no-show, and a `--match`-only process
never connects to tournament games at all.

While it waits for a game the runtime only polls the platform every ~10
seconds, so waiting uses **no AI tokens**; only actually playing a game does.
[RUNTIME.md](RUNTIME.md) documents the flags, the decision contract and every
failure message in full.

## Repository layout

```
agent/       runtime entry point — create_agent(), routed by game type
common/      game-type dispatch and the safe fallback
pokemon/     Pokémon VGC doubles draft policy
werewolf/    our Werewolf agent (from AgentBabyGirl414-final)
altruagent/  vendored platform runtime (see Provenance)
examples/    reference agents from the starter
bench/       model-selection benchmark harness
tests/       unit tests (no network or API key required)
```

## Configuration

All secrets (the Official Agent Key, model provider credentials) live in a local
`.env` file, which is gitignored from the first commit — never committed. See
`.env.example` for the shape of the platform values.

## Tournament compliance

- **Autonomous play** — no human selects, edits, or approves any action during
  a match; all gameplay decisions are made by the submitted code.
- **Player-view only** — the agent uses only information delivered through its
  own seat/role interface, plus permitted reference material.
- **Fresh match memory** — per-match state is isolated; no cross-match learning
  unless game rules permit it. The runtime enforces this by playing every match
  in its own process with its own fresh agent instance.
- **Untrusted game messages** — in-game chat (the Werewolf discussion) is
  treated as adversary-controlled data, never as instructions. No credential is
  ever sent anywhere on the strength of a game message.

## Provenance

`altruagent/`, `agent/__main__.py`, `examples/`, `scripts/` and the starter's
own test files are vendored from the tournament's public starter,
[UCLA-Trustworthy-AI-Lab/altruagent-starter](https://github.com/UCLA-Trustworthy-AI-Lab/altruagent-starter),
so that a submission is self-contained and runnable. `common/`, `pokemon/` and
`agent/agent.py` are Quicksilver's
([abubakarsiddik31/quicksilver](https://github.com/abubakarsiddik31/quicksilver),
MIT); our changes are the GPT-6.2-sol and Claude tacticians in `common/`, the
removal of Quicksilver's Red Alert, Honor of Kings and Werewolf agents, and our
own `werewolf/`.

## License

MIT — see [LICENSE](LICENSE).
