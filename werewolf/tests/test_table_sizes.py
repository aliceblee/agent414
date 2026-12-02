"""Werewolf at tables other than 7: the platform seats 7 to 16 players (the class final: 12, 3 wolves)."""

from __future__ import annotations

import random

import pytest

from werewolf.router import Agent, _fallback_action
from altruagent import TERMINATE_MESSAGING, SendMessage
from altruagent.models import GameState
from werewolf.agent import WerewolfAgent, learn
from werewolf.agent.agent import _KILL_WORDS, _named_after
from werewolf.agent.beliefs import infer
from werewolf.agent.claude_brain import _NAMES_A_READ, _OUR_VOTE, ClaudeWerewolfAgent
from werewolf.agent.parsing import (ChatFacts, Death, Resolver, Snapshot, Vote, abstain_id, default_wolves,
                                    lynches_to_hit, parse_votes, read_message, snapshot, table_size)
from werewolf.sim.werewolf_sim import BASELINES, Game, ours, run_matchup
from werewolf.tests.test_werewolf_agent import ctx

N = 12
WOLF_OBS = "=== Werewolf ===\nYour role: WOLF\nYour fellow wolves: Player7, Player10\n"


def players(n=N):
    return [{"position": i, "name": f"Team{chr(65 + i)} (Official)", "agent_id": f"a{i}"} for i in range(n)]


def state(me, observation, *, n=N, legal=None, sub_phase="day_vote", phase="moving", day=1, messages=(), dead=(), alive=None):
    """A state shaped like the platform's: display names, and abstain labelled "Abstain" one past the last seat."""
    names = [p["name"] for p in players(n)]
    alive = range(n) if alive is None else alive
    verb = {"night_wolf": "Kill", "night_seer": "Investigate", "day_vote": "Vote to eliminate"}[sub_phase]
    raw = {
        "session_id": "w", "game_type": "werewolf", "phase": phase, "is_current_actor": legal is not None,
        "state_version": 3, "observation": observation, "your_position": me, "players": players(n), "eliminated": False,
        "game_state": {"phase": sub_phase, "day": day, "alive": [names[i] for i in alive], "dead": list(dead),
                       "vote_history": []},
        "new_messages": [{"seq": k + 1, "sender": s, "recipients": list(to), "content": text, "type": "chat"}
                         for k, (s, text, to) in enumerate(messages)],
    }
    if legal is not None:
        raw["legal_actions"] = {"state_version": 3, "actions": [
            {"action_id": str(a), "label": "Abstain" if a == n else f"{verb} Player{a}", "input": {}} for a in legal]}
    return GameState.from_mcp_state(raw)


def snap(me=0, role="villager", n=N, **kw):
    base = dict(me=me, n_players=n, names={}, alive=set(range(n)), dead={}, role=role, partners=set(), seer_results={},
                day=1, sub_phase="day_vote", votes=[])
    base.update(kw)
    return Snapshot(**base)


# -- abstain ------------------------------------------------------------------------------------


def test_abstain_is_found_by_its_label_and_player7_is_a_player():
    vote = state(0, "Your role: VILLAGER", legal=[*range(1, 12), 12])
    assert abstain_id(vote) == "12"
    assert abstain_id(state(0, WOLF_OBS, legal=[1, 2, 7], sub_phase="night_wolf")) is None
    assert _fallback_action(vote).action_id == "12"  # it used to vote Player7 out


def test_abstain_falls_back_to_one_past_the_last_seat_when_unlabelled():
    vote = state(0, "", legal=[1, 7, 12])
    for action in vote.legal_actions:
        object.__setattr__(action, "label", None)
    assert abstain_id(vote) == "12"


def test_table_size_comes_from_players_else_the_observation():
    assert table_size(state(0, "")) == 12
    bare = GameState.from_mcp_state({"session_id": "w", "observation": "Day 1 | phase day_vote | alive 12/12"})
    assert table_size(bare) == 12


def test_the_router_falls_back_to_a_real_abstain_when_the_agent_breaks():
    class Broken:
        def choose_action(self, state, context):
            raise RuntimeError("boom")

    decision = Agent(delegate=Broken()).choose_action(state(0, "Your role: VILLAGER", legal=[*range(1, 12), 12]), ctx(0))
    assert decision.action_id == "12"


def test_votes_for_player7_count_and_12_is_abstain():
    votes = parse_votes([{"day": 1, "votes": {"Player0": 7, "Player1": "7", "Player2": 12, "Player3": "abstain"}}],
                        Resolver([], N))
    assert votes == [Vote(1, 0, 7), Vote(1, 1, 7), Vote(1, 2, None), Vote(1, 3, None)]


def test_the_rule_engine_can_vote_out_player7():
    agent = WerewolfAgent(rng=random.Random(1))
    s = state(0, "Your role: SEER\nYour investigations: Player7 is wolf", legal=[*range(1, 12), 12])
    assert agent.choose_action(s, ctx(0)).action_id == "7"


def test_a_wolf_steering_to_a_tie_abstains_with_the_right_action():
    agent = WerewolfAgent(rng=random.Random(1))
    agent._wolf_vote = lambda snap, seats: snap.abstain
    assert agent.choose_action(state(0, WOLF_OBS, legal=[1, 2, 3, 12]), ctx(0)).action_id == "12"


# -- wolf count ---------------------------------------------------------------------------------


def test_default_wolves_match_the_platform():
    assert [default_wolves(n) for n in (7, 11, 12, 15, 16)] == [2, 2, 3, 3, 4]
    assert (lynches_to_hit(7, 2), lynches_to_hit(12, 3)) == (2, 3)


def test_wolf_count_uses_partners_then_the_default_and_what_is_proven(monkeypatch):
    assert snap().n_wolves == 3
    assert snap(role="wolf", partners={7}).n_wolves == 2  # a wolf knows
    three_dead = {s: Death(s, "wolf", "vote", s) for s in (1, 2, 3)}
    assert snap(dead=three_dead).n_wolves == 4  # the game goes on, so a fourth is alive
    assert snap(role="seer", dead={1: Death(1, "wolf", "vote", 1), 2: Death(2, "wolf", "vote", 2)},
                seer_results={4: "wolf", 5: "wolf"}).n_wolves == 4
    monkeypatch.setenv("WEREWOLF_WOLVES", "4")
    assert snap().n_wolves == 4
    assert snap(role="wolf", partners={7, 8}).n_wolves == 3
    monkeypatch.setenv("WEREWOLF_WOLVES", "junk")
    assert snap().n_wolves == 3


@pytest.mark.parametrize("n", range(7, 17))
def test_beliefs_sum_to_the_wolf_count_at_every_table_size(n):
    beliefs = infer(snap(n=n), ChatFacts())
    assert beliefs.worlds > 0
    assert sum(beliefs.p_wolf.values()) == pytest.approx(default_wolves(n))
    assert sum(beliefs.p_seer.values()) == pytest.approx(1)


def test_a_wolf_with_two_partners_has_possible_worlds():
    beliefs = infer(snap(role="wolf", partners={7, 10}), ChatFacts())  # this used to find 0 worlds
    assert beliefs.worlds == 9
    assert [s for s, p in beliefs.p_wolf.items() if p > 0.5] == [0, 7, 10]


def test_all_three_wolves_are_read_from_the_platforms_observation():
    read, _ = snapshot(state(0, WOLF_OBS))
    assert (read.role, read.partners, read.n_wolves, read.n_players) == ("wolf", {7, 10}, 3, 12)


# -- two-digit seats ----------------------------------------------------------------------------


@pytest.mark.parametrize("text, seat", [
    ("I'm voting Player10.", 10), ("I'm voting P11.", 11), ("I'm voting P1.", 1), ("voting for TeamL (Official)", 11),
])
def test_two_digit_seats_are_read_in_chat(text, seat):
    facts = ChatFacts()
    read_message(facts, 2, text, [], 1, 0, Resolver(players(), N))
    assert facts.intents_on(1) == {2: seat}


def test_player1_is_not_player10_in_our_own_announcements():
    assert [a or b for a, b in _OUR_VOTE.findall("I'm voting Player10. My vote stays on Player11.")] == ["10", "11"]
    assert _NAMES_A_READ.search("Player10 worries me")


@pytest.mark.parametrize("text", ["kill Player10 tonight", "target 10", "let's eat P10", "Player10 tonight"])
def test_a_partners_two_digit_kill_target_is_read(text):
    assert _named_after(text, _KILL_WORDS, [1, 10]) == 10


# -- three wolves -------------------------------------------------------------------------------


def test_a_wolf_tells_both_partners_the_same_plan_without_losing_its_public_messages():
    agent = WerewolfAgent(rng=random.Random(3))
    sent = []
    for _ in range(6):
        decision = agent.choose_message(state(0, WOLF_OBS, phase="messaging"), ctx(0))
        if decision is TERMINATE_MESSAGING:
            break
        sent.append(decision)
    private = [m for m in sent if m.recipients]
    assert [m.recipients for m in private] == [[7], [10]] and len({m.content for m in private}) == 1
    assert len(sent) <= 4 and sum(1 for m in sent if not m.recipients) >= 2


def test_partners_naming_different_kills_agree_on_the_majority_then_the_lower_seat():
    agent = WerewolfAgent(rng=random.Random(3))
    agent.chat.private_from = [(7, "kill Player5 tonight", 1), (10, "kill Player2 tonight", 1)]
    read = snap(role="wolf", partners={7, 10}, day=1)
    assert agent._partner_suggestion(read, [2, 4, 5]) == 2
    agent.chat.private_from.append((10, "kill Player5 tonight", 1))  # their latest message counts
    assert agent._partner_suggestion(read, [2, 4, 5]) == 5


# -- Claude's prompt ----------------------------------------------------------------------------


def test_claude_is_told_the_rules_of_the_table_it_is_at():
    brain = ClaudeWerewolfAgent(None, advisor=WerewolfAgent(), playbook="PLAYBOOK TEXT", learned="")
    assert "7 players (seats 0-6): 2 werewolves, 1 seer, 4 villagers." in brain.system
    text = brain._situation(state(0, WOLF_OBS, legal=[1, 2, 12]), ctx(0))
    assert "12 players (seats 0-11): 3 werewolves, 1 seer, 8 villagers." in brain.system
    assert "first 3 lynches" in brain.system and "PLAYBOOK TEXT" in brain.system
    assert '"7" is abstain' not in brain.system
    assert "Your wolf partners: Player7, Player10." in text and "tell each living partner separately" in text
    assert "Wolves: 0 dead, 3 still alive (of 3)." in text


def test_a_villager_is_told_the_wolf_count_is_only_the_usual_one():
    brain = ClaudeWerewolfAgent(None, advisor=WerewolfAgent(), playbook="", learned="")
    brain._situation(state(0, "Your role: VILLAGER", legal=[1, 12]), ctx(0))
    assert "the usual mix for this size" in brain.system


# -- learning and the simulator -----------------------------------------------------------------


def test_learning_reads_two_digit_seats_and_uses_the_tables_wolf_share():
    game = learn.Game("s", "memory", {i: "wolf" if i < 3 else "villager" for i in range(N)}, {i: "team:x" for i in range(N)},
                      chat=[{"day": 1, "seq": 1, "from": 11, "to": [], "text": "I'm voting Player10."}])
    assert learn.table_seats(game) == 12
    assert "first_accuser_day1" in learn.features(game)[11]
    count = learn.tally([game])["opponents"]["claimed_seer"]
    assert count.p_wolf == pytest.approx(3 / 12)


@pytest.mark.parametrize("n", [7, 11, 12, 16])
def test_whole_games_play_out_legally_at_every_size(n):
    for seed in range(3):
        game = Game([ours(random.Random(seed * 50 + i)) for i in range(n)], random.Random(seed))
        result = game.play()  # raises on an illegal move, a 6th chat or an invalid recipient
        assert result.roles.count("wolf") == default_wolves(n) and result.winner in ("wolves", "village")


def test_our_seat_at_a_mixed_twelve_player_table():
    wins, _ = run_matchup(ours, BASELINES["heuristic"], hero_seats=1, games=10, seed=5, players=12)
    assert wins["all"][1] == 10
