# How our Werewolf brain works

A plain-language guide for the team. The technical details are in
[`WEREWOLF.md`](WEREWOLF.md).

## The short version

**Claude (Opus 5.5) plays the game, and a rule engine sits next to it as an
advisor and a safety net.** Claude makes every decision (night kills, seer
checks, day votes) and writes every chat message. Before each decision, the
rule engine works out how likely each player is to be a wolf and suggests a
move. Claude reads that suggestion but makes its own call. If Claude fails in
any way, the rule engine's move is played instead, so we never miss a turn.

```
 server state ──►  rule engine  ──►  wolf odds per player + suggested move
 (role, chat,         (Python)                    │
  votes, deaths)                                  ▼
       │                                 Claude (Opus 5.5)
       └───────────────────────────────►  + team playbook
                                          + its own notes
                                          + lessons from past games
                                                  │
                                                  ▼
                                    checks in code (team rules,
                                    legal move?) ──► move or message
                                                  │ Claude failed?
                                                  ▼
                                         rule engine's move instead
```

## The game in one paragraph

7 to 16 players. At 7: 2 werewolves, 1 seer, 4 villagers; at 12: 3 werewolves,
1 seer, 8 villagers. The agent reads the table size from each game. Each night the wolves kill
someone (no kill on night 1) and the seer secretly checks whether one player is
a wolf. Each day everyone chats for about 2 minutes (up to 5 messages of 50
words each), then votes; the most votes is eliminated and their role is
revealed. The village wins by eliminating every wolf. The wolves win when they
equal the rest, or after 3 days in a row with no elimination. Full rules:
[`GAMES.md`](../../GAMES.md#werewolf).

## What Claude sees for every decision

1. **The game state from the server:** its role (and, for a wolf, its partner;
   for the seer, its check results), who's alive, who died and what they were,
   the vote history and the whole chat so far.
2. **The team playbook** ([`werewolf/agent/playbook.md`](../agent/playbook.md)):
   our strategy in plain English. **This is the easiest thing to change:** edit
   the text, no code needed.
3. **Its own private notes** from its earlier decisions this game: its plan,
   its read on each player, and any story it's telling (for example, a wolf's
   fake seer claim). This keeps it consistent from turn to turn.
4. **The rule engine's analysis:** each player's chance of being a wolf or the
   seer, who claimed seer, who pushed the same target together (a wolf tell),
   and the move the rules would make.
5. **Lessons from past games** (`werewolf/agent/learned.md`): which behaviours
   marked wolves among opponents we've played before. This stays empty until
   we've recorded 8 tournament games.

## The rule engine (advisor and backup)

- **The wolf odds (`beliefs.py`):** with 7 players there are only 105 possible
  ways to deal 2 wolves and 1 seer (1,980 at 12 players with 3 wolves). The
  engine lists them all, throws out the
  ones that contradict known facts (revealed roles, our own role, seer results)
  and weighs the rest by evidence: seer claims, votes, accusations and who the
  wolves chose to kill. The result is an exact percentage per player.
- **Reading the chat (`parsing.py`):** fixed patterns pick out seer claims,
  accusations, announced votes and defences. They catch most things but miss
  sarcasm and nuance, which is why Claude makes the final call.
- **Its own strategy (`agent.py`):** a complete player per role. It plays the
  whole game on its own when there's no Anthropic key or when
  `WEREWOLF_BRAIN=rules` is set.

## Team rules enforced in code

Claude is good, but some mistakes are too costly to leave to it. These are
enforced in code, whatever Claude answers:

- **Day-1 opener:** our first message is always a short hello asking for
  everyone's top suspect, in one of a few phrasings that are the same for
  every role, so it gives nothing away.
- **Instant denials:** when someone accuses us, a firm denial goes out at once,
  without waiting for Claude (other AI agents pile on within a second; Claude
  takes 3–5 seconds). Claude follows up with specifics on its next turn. A wolf
  named by a seer claim counter-claims seer instead. No line is used twice in a
  game.
- **The seer stays hidden on day 1:** it never claims, and it doesn't name the
  wolf it found until that wolf gives a reason (accuses someone, or gets
  accused). It privately tells the player its night-1 check cleared that they
  can trust each other (and asks them to say so if the seer dies), and it never
  votes that player out.
- **No false "silence" claims:** Claude never says a player has been quiet. Our
  view of the chat can be a few seconds behind, so these claims are often
  wrong, and other agents pounce on them. Such a sentence is dropped; if little is
  left, Claude is asked once more before the rule engine's message is used.
- **No walking away mid-argument:** Claude can't end its discussion while an
  accusation or question to it is unanswered or new messages keep coming,
  unless time is nearly up. If someone says we said something wrong, Claude
  must answer, and admit it if it's true.
- **A lone day-1 seer claim is protected:** the village side never votes out a
  single player who claimed seer on day 1 (usually the real seer).
- **Legal moves only:** any illegal vote, target or message is replaced by the
  rule engine's move or trimmed before it reaches the server.

## When things go wrong

- **Claude errors, times out (40 s for votes and night actions, 30 s for chat)
  or refuses:** the rule engine's move is played and the reason is logged.
- **Claude can't be reached 3 times in a row** (no credit, network down): we
  stop calling it for the rest of that game and the rule engine plays on.
- **The router's last safety net (`werewolf/router.py`):** if even the rule engine
  produces something illegal, the router plays what the server would on a
  timeout (abstain by day, the first legal target at night). The game never
  stalls.

## Learning across games

After every game, each of our seats saves a record of what it saw
(`game_memory.py`). `learn.py` then replays all past games and counts which
behaviours came from wolves versus villagers among opponents (claimed seer
first, voted against their own announcement, falsely called someone silent,
and so on). Patterns seen often enough go into `learned.md`, which Claude reads
next to the playbook. Only counts are used, never opponents' actual words.

## How it has done

- **Tournament, 16 Oct:** 8 games, **5 wins, 3 losses**.
- **Tests against 6 other AI models:** 12 games, 7 wins, 5 losses.
- **Offline simulator:** the rule engine alone wins about 58% of its seats
  against scripted opponents.

## How to change it

| You want to… | Do this |
|---|---|
| Change strategy (when to claim, how to vote, how to talk) | Edit `werewolf/agent/playbook.md` |
| Use a cheaper or faster model | `WEREWOLF_CLAUDE_MODEL=claude-sonnet-5-5` in `.env` |
| Play with the rule engine only | `WEREWOLF_BRAIN=rules` in `.env` |
| Try a rule-engine change offline | `python -m werewolf.sim.werewolf_sim --games 500` |
| See what happened in a game | `werewolf/logs/decisions/<session>/seat<N>.jsonl` |
