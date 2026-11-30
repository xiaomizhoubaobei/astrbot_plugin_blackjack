# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

**Full project conventions (commits, GPG signing, memory, CNB CI) live in [`AGENTS.md`](AGENTS.md) — read it before changing anything.** AGENTS.md is the single source of truth for commit format, pre-commit, signing, and CNB/GitHub mirror workflow. This file only adds what Claude Code needs to be productive quickly.

## Commands

The plugin depends on the AstrBot host (`astrbot.api`), which is **not** installable via pip. Tests run against a stub in `tests/conftest.py`.

```bash
# Install dev deps
pip install -r requirements-dev.txt pre-commit

# Full test suite
python -m pytest tests -q

# Single test file / single test
python -m pytest tests/test_game_session.py -q
python -m pytest tests/test_game_session.py::test_name -q

# Coverage (repo covers ~98%)
python -m tests.run_coverage      # also used by CNB .cnb.yml
python -m coverage run --source=astrbot_plugin_blackjack -m pytest tests
python -m coverage report -m

# Lint / format gate
pre-commit run --all-files
```

**Critical gotcha — upstream copies at repo root.** The CNB dev container and some local setups copy upstream AstrBot's `astrbot/` and `AstrBot/` packages into the repo root. They are gitignored, but their presence makes pytest bypass the stubs in `tests/conftest.py` and pollutes lint results. Move them aside before testing, restore afterwards (see the `preflight` skill in `.claude/skills/` for the exact recipe).

## Architecture (cross-file view)

Four layers, each with one job:

| File | Role |
| --- | --- |
| `main.py` | `BlackjackStar(Star)`: `@command` registration (`blackjack` / `.create` / `.end` / `.stats` / `.rank`) and natural-language dispatch in `handle_message`, keyed by `game.phase` |
| `game_session.py` | `GameSession` state machine: deal / hit / stand / double / split / surrender / insurance / settle; holds `players / deck / phase` |
| `game_logic.py` | Pure logic & types: `GamePhase`, `HandState`, scoring (`calc_score` — A counts 11, degrades to 1 past 21), `is_blackjack`, virtual currency `charge` / `payout`, stats read/write via `sp` |
| `models.py` | `BlackjackConfig` (all tunable thresholds: `min_bet`, `deck_count`, timeouts — never hardcode elsewhere) and `BlackjackStats` |

Data flow:

```
AstrBot message event
  └─ main.py BlackjackStar
       ├─ @command → create / end / stats / rank   (creates GameSession in self.games[session_id])
       └─ handle_message → dispatches by game.phase (JOINING / INSURANCE / SURRENDER / PLAYER_TURN / …)
            └─ game_session.py GameSession.action_*  (state machine)
                 └─ game_logic.py pure logic
                      └─ astrbot.api.sp global_get / global_put
```

Rules of thumb when changing behavior:

- One session per channel (`session_id`); create refuses duplicates. `_processing` flag is the action mutex — new actions must respect it or you get double-charges / double-deals.
- Phase timeouts ride on `_timer_task` (`_set_timer` / `_clear_timer`); add new timeouts through that pattern, not ad-hoc timers.
- Persistence keys: `blackjack_balance_{user_id}`, `blackjack_stats_{user_id}`. New stats fields must tolerate missing keys via `BlackjackStats.from_dict` defaults (old data won't have them).
- BJ pays 3:2; dealer must hit under 17; split A gets one card per hand. Settlement splits into `_settle_pve` / `_settle_pvp`, both funneling through `record_stat`.
- `plugin_features/` documents are **plans**, not current code — verify against `game_session.py` before implementing anything from them.

## CI / delivery

- CNB (`.cnb.yml`) is the main repo: `pull_request` runs tests + coverage + pre-commit; `push` to `main` mirrors to GitHub via `git-sync` (`xiaomizhoubaobei/astrbot_plugin_blackjack`).
- Before commit: `bash install_gpg_keys.sh` (signing env), then commit with `source .git/gpg-commit-env.sh` in the same shell. Commit messages are **Chinese**, Angular format, and must pass pre-commit.
- After push, **verify the PR exists and its head SHA matches** — push success alone is not closure (AGENTS.md §3.3). Mirror PRs on GitHub are required unless the user explicitly says otherwise.
- Scan workflows (`DevSkim` / `coverage` / `security-scan` / `tfsec`) now carry `paths` / `paths-ignore` so doc-only PRs don't trigger 12+ wasted jobs.
