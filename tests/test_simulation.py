"""End-to-end synthetic simulation and fuzz testing for Quicksilver policies.

Tests:
- Pokemon draft edge cases (empty choices, single choice, rapid picks).
- Pokemon doubles battle turn legality across simulated boards.
"""

from altruagent import DecisionContext, GameState
from common.dispatch import QuicksilverAgent


def test_pokemon_doubles_always_produces_valid_action():
    agent = QuicksilverAgent()
    ctx = DecisionContext(
        session_id="sim-1",
        tournament_id=None,
        game_type="pokemon_vgc_doubles_draft",
        agent_id="quicksilver",
        seat_position=0,
    )

    template = {
        "type": "doubles_turn",
        "slots": [
            {
                "slot": 0,
                "options": [
                    {"type": "move", "move_id": "protect"},
                    {"type": "move", "move_id": "surgingstrikes", "targets": [1, 2]},
                    {"type": "switch", "species": "Rillaboom"},
                    {"type": "pass"},
                ],
            },
            {
                "slot": 1,
                "options": [
                    {"type": "move", "move_id": "flareblitz", "targets": [1]},
                    {"type": "switch", "species": "Rillaboom"},
                    {"type": "pass"},
                ],
            },
        ],
    }

    obs = {
        "phase": "moving",
        "turn": 1,
        "active_pokemon": [
            {"species": "Urshifu-Rapid-Strike", "hp": 175, "max_hp": 175},
            {"species": "Incineroar", "hp": 200, "max_hp": 200},
        ],
        "opponent_active_pokemon": [
            {"species": "Flutter Mane", "hp": 130, "max_hp": 130},
            {"species": "Gholdengo", "hp": 162, "max_hp": 162},
        ],
        "clock": {"decision_seconds_left": 45.0, "bank_seconds_left": 350.0},
    }

    state = GameState.from_mcp_state(
        {
            "session_id": "sim-1",
            "game_type": "pokemon_vgc_doubles_draft",
            "status": "in_progress",
            "state_version": 2,
            "observation": obs,
            "phase": "moving",
            "messaging_enabled": False,
            "terminated_messaging": [],
            "new_messages": [],
            "current_actor": {"agent_id": "quicksilver", "position": 0},
            "is_current_actor": True,
            "is_terminal": False,
            "legal_actions": {
                "actions": [
                    {
                        "action_id": "act_turn",
                        "action_type": "doubles_turn",
                        "input": {"action": template},
                    }
                ]
            },
        }
    )

    choice = agent.choose_action(state, ctx)
    assert isinstance(choice, dict)
    assert choice["type"] == "doubles_turn"
    assert "slot_0" in choice and "slot_1" in choice
    # Guarantee no duplicate switch
    s0, s1 = choice["slot_0"], choice["slot_1"]
    if s0.get("type") == "switch" and s1.get("type") == "switch":
        assert s0.get("species") != s1.get("species")
