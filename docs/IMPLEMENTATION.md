# Implementation report — what was built, fixed and changed

This document covers everything done to take the bot from "basic setup" to a deliverable product.
The game logic was **kept as designed** (DM blind picks, bowler-0 = no-ball, clash = out, 5th dot in an
over = out, captain-picked opener + on-deck batter/bowler, test format over days). Where the code was
incomplete, it was completed following the two spec documents in `core/assets/docs/`
(*Game-Logic Completion Specification v2* is the main reference; bug IDs below are from it).

---

## 1. Summary

| Area | Before | Now |
|---|---|---|
| Innings | Only innings 1 & 2; match could never finish | All 4 innings, follow-on, targets, innings victories, ties, draws |
| Days | Counters existed, never used | Overs-per-day quota, stumps, "Start next day", draw when days run out |
| Declarations | UI only, checked wrong flags | Batting captain only, not in 4th innings, after N overs; takes effect instantly |
| Follow-on | View existed, never sent, set wrong flag | Offered automatically, enforce/decline/timeout |
| AFK | 2 strikes, bowler AFK dismissed the batter | Configurable strikes, batter out (not a bowler wicket), bowler replaced mid-over |
| Multiple matches | Shared DM listener, cross-talk possible | Fully isolated per channel, one match per player, tested with 60 concurrent matches |
| Continuation | Nothing persisted | Every ball saved; restart restores lobbies, running matches, stumps |
| Stats / economy | None | HandCricket-style profiles, detailed stats, leaderboards, coins, shop |
| Website | None | Vercel site: live scoreboard, results, scorecards, ball-by-ball, leaderboard, player pages |
| Tests | None | 47 automated tests + randomised soak test |

---

## 2. Bugs fixed

### From the spec's audit (B1–B15, v2 numbering)

| ID | Problem | Fix |
|---|---|---|
| B1 | No code path past innings 2; duplicated end conditions | One shared `Game.play_innings()` loop + `run()` state machine; `One/Two/Three/Four` kept as thin wrappers |
| B2 | `teamA_scores`, `teamB_scores`, `innings_history` never written | `snapshot_innings()` writes them at the end of every innings |
| B3 | FollowOnView set `innings_declared`; never shown | Sets `follow_on_enforced`; offered by `offer_follow_on()` |
| B4 | Captain/player checks compared ids to Member objects (always false) | Object-to-object comparisons everywhere |
| B5 | kick/swap removed ids from lists of Members | Fixed; captaincy follows the team on swap/kick |
| B6 | Five-dot dismissal credited the bowler | No bowler wicket; dismissal recorded as `four_zeros` |
| B7 | Dot counter not reset for a new batter mid-over | Reset whenever the batter changes |
| B8 | Invalid numbers still reached `resolve_ball` | Out-of-range DMs are rejected with ❌ and a hint; never resolved |
| B9 | `PlayerView.on_timeout` nested inside `__init__` (dead) | Real method; auto-picks so the match never stalls |
| B10 | Two dropdowns at innings start | Kept by design (opener pick + **on-deck** pick), now labelled clearly; the blind 20 s sleep replaced by waiting for the picks |
| B11 | All-out = half of *all* players | Per batting team: `team size − 1` (configurable `last_man_bats`) |
| B12 | `instance` command crashed (missing attributes) | Shows real per-team scores |
| B13 | AFK bowler dismissed the batter | Bowler replaced, nobody dismissed |
| B14 | `mi.lock` never used | Ball resolution runs under the lock |
| B15 | Two bowler-eligibility implementations | One `get_eligible_bowlers()` |

### From the v1 audit and our own review

* `batball_view` used `config.BOT_PREFIX` (crash on every Bat/Bowl choice) → `config.prefix`.
* `change_host` compared id to Members → never worked. Fixed.
* `show` exposed any attribute (bot, lock…) → whitelist of safe fields.
* Join **button** ignored the lobby lock / started match → same rules as `join` (shared `try_join`).
* `TossView.on_timeout` edited once per button → once.
* `rep` join added the player twice (id + Member) → joins once, tagged **(R)**.
* `players` command showed a wrong "created ago" time (mixed clocks).
* Error handler had a stray `self` parameter and was disabled → fixed, enabled, posts to `ERROR_WEBHOOK_URL`.
* `turso/db.py`: `init_match` was a stub with broken SQL; arguments were sent untyped (Turso rejects them);
  results returned raw. Rewritten with typed args, decoded rows, atomic batches. `httpx` was missing from
  `requirements.txt` (and there's now a standard-library fallback).
* `send_next_batsman` could pick the aggregate keys (`'name'`, `'runs'`) as a "player".
* `complete_over` overwrote the chosen next bowler with a random one, and crashed if none was chosen.
* Wicket messages crashed when no next batter was picked yet (`nxt_batsman.mention` on None).
* Dot balls were added to the timeline twice; dot balls sent no DM feedback.
* DM timelines iterated characters ("NB" showed as "N", "B").
* FOW and "Last wicket" read characters of strings → always empty/wrong; overs at 6th ball shown as `x.6`.
* Timeline field grew without limit → would break Discord's 1024-character embed limit after ~33 balls.
* Scorecard always printed Team A's name for the batting side; `batting_team` was never set.
* Per-player rows (dropdown performance lines) were never updated — now updated every ball, per innings.
* `current_batter_stats` reset wrote to the Game instead of the MatchInstance.
* Any digit typed **anywhere** (even in the server channel) counted as a pick → DMs only, only after the prompt.
* A player could be in two matches at once (DM picks would be shared) → blocked.
* Bat/Bowl view never timed out; double clicks could fire twice → timeouts + single-use guards.
* `start` didn't check overs/days/toss were set → clear message listing what's missing.
* Kick/swap/settings allowed after the match started → lobby only.
* Real secrets were committed in `.env` → removed from the delivery (**rotate them**, see §7).

---

## 3. New features

### Match engine
* **Four innings** with correct routing, follow-on (enforce/decline/timeout = decline),
  **target** = opponent aggregate − own aggregate + 1, **innings victory** detected after innings 3.
* **Results:** won by N wickets / by N runs / by an innings and N runs / tie / draw / abandoned.
* **Days & stumps:** `overs` = overs per day. When the day's overs are done → Stumps embed with a
  "Start next day" button (or `+resume`). Running out of days → **draw**.
* **Innings over cap** (`settings innings_overs`, default = overs per day as in the spec; 0 = unlimited).
* **Declaration** — instant (interrupts the pending ball), guarded by the spec's rules.
* **Pause / resume** for the host, and crash-safe: any unexpected error pauses and saves the match
  instead of killing it; `+resume` continues.
* **Hat-tricks, fifties, hundreds, ducks, maidens** detected and announced.
* **Player of the Match** chosen from runs and wickets across the match.
* **AFK:** `afk_max_strikes` consecutive misses (resets when the player answers). Closed DMs are detected,
  the player is told in the channel, and it counts as a miss.
* Optional house rule: bowler changed after N no-balls in an over (`max_no_balls_per_over`).
* `last_man_bats` option (last batter bats alone).

### Multiple matches & continuation
* Each channel has its own `MatchInstance` and its own background task (`bot.active_matches` keeps its
  `{channel_id: MatchInstance}` shape, as the spec required).
* DM picks are matched by player **and** DM channel **and** time, so matches can't steal each other's picks.
* **Persistence:** after every ball a save is scheduled; a coalescing writer (at most one write per second
  per match, the newest state wins) saves (a) the full match state to the existing
  `ongoing_matches` table and (b) a public snapshot to `matches` for the website. One write in flight per
  match, never blocks play; a failed write is logged and retried with the next ball.
* **Restart:** on start-up every saved lobby and match is restored. Lobbies reappear with a fresh Join
  button; running matches come back paused (`+resume`); stumps come back with the "Start next day" button.
* Idle lobbies auto-close after `lobby_ttl_minutes`.

### Stats & economy (HandCricket-compatible)
* Profile columns use the HandCricket bot's names and formulas: `matches_played, matches_won,
  matches_lost, runs, balls, wickets, wickets_lost, highest_score, hattricks, ducks, batting_average
  (runs / wickets_lost), match_log, description, status`.
* Commands mirror HandCricket: `profile`/`me`, `userstats`, `leaderboard`/`lb`, `matchlog`.
* Extended test stats: innings, not outs, 4s/6s, 50s/100s, overs, maidens, best bowling, 5-wicket
  hauls, no-balls, draws/ties, Player of the Match awards.
* `exportprofile` downloads your profile in HandCricket JSON; owner `importprofile` merges a HandCricket
  JSON file into a profile.
* **Coins:** start balance, `daily` (with streak bonus), `weekly`, `give`, match rewards (participation,
  win/draw/tie, per run, per wicket, 50/100, 5-for, hat-trick, POTM). Matches shorter than
  `min_balls_for_rewards` legal balls pay nothing (anti-farming). Abandoned matches pay nothing.
* **Shop:** cosmetic titles, profile colours and badges; `buy`, `inventory`, `equip`, `unequip`.
* Every coin change is recorded in a `transactions` ledger. Match recording is atomic and idempotent
  (a restart can never pay twice).
* Owner tools: `addcoins`, `removecoins`, `matches` (list active), `sync`.

### Look & feel
* Consistent theme from the logo (cream, ball gold, pitch green) in `core/ui/theme.py`.
* Lobby is a live card with Join/Leave buttons that updates as players join.
* DM prompts are embeds (players type their number, no buttons) showing the score, opponent and the
  batter's dot count; countdown edits cut from 12 per ball to 2.
* **Image scorecard** (PNG, same style as the website) posted at every stumps and with the result:
  scoreboard header plus the batting and bowling card of every innings. Rendered with Pillow off the main
  thread; if Pillow is missing the embeds are posted without the image.
* Wicket, over, milestone, hat-trick, stumps, innings-summary and result cards.
* `scorecard` shows full batting & bowling tables with an innings switcher.
* `help` is a menu with pages: quick start, lobby, playing, rules, stats, coins.

### Website (`website/`)
* Static single-page app + Vercel serverless functions reading Turso (read-only token).
* Pages: live scoreboard (updates every 3–5 s), results, match scorecards with innings tabs,
  ball-by-ball commentary and squads, leaderboard (9 categories), player pages with batting/bowling/
  results figures, form chart and recent matches, player search.
* The live match is drawn as a manual Test scoreboard; numerals flip when the score changes
  (disabled when the visitor prefers reduced motion). Responsive to mobile.

---

## 4. Files

| File | Status |
|---|---|
| `core/backend/game.py` | Rewritten around the original methods (all original method names kept) |
| `core/backend/instance.py` | All original fields kept; spec fields added; save/restore |
| `core/backend/innings.py` | `One`/`Two` kept, `Three`/`Four` added, `MatchDecisions` fixed |
| `core/backend/checks.py` | Fixed checks; single `game_continue_check`; all-out rule |
| `core/backend/persistence.py` | **New** — saving, website snapshot, restart restore |
| `core/backend/lobby.py`, `permissions.py` | **New** — shared lobby rules |
| `core/backend/views/*` | Fixed; new `pick_view.py` (DM buttons), `stumps_view.py` |
| `core/backend/dropdown/player_select.py` | Fixed timeout + auto-pick |
| `core/backend/turso/db.py`, `schemas.sql` | Rewritten client; new tables (existing table untouched) |
| `core/commands/*` | Fixed; new `economy.py`, `help.py` |
| `core/economy/*`, `core/ui/*` | **New** |
| `website/*`, `tests/*`, `docs/*`, `README.md` | **New** |
| `core/commands/user_i.py`, `core/backend/conditions.py`, `core/backend/turso/tests.py` | Removed (dead/empty) |

Database: the existing `ongoing_matches` table is reused unchanged (resume state). New tables:
`matches`, `profiles`, `player_match_stats`, `transactions`. All are created automatically.

---

## 5. Where I made a judgement call (please confirm with the client)

1. **Overs = overs per day** (10–90; 90 is a real Test day). Each innings is capped at the same number
   by default, exactly as spec §5.4 reads; the host can lift the cap with `+settings innings_overs 0`.
2. **Follow-on threshold** defaults to **50 %** of the first-innings score (from the original
   `follow_on_check` code) rather than the spec's 40 %. Configurable (`follow_on_pct`).
3. **All out** = one batter left (spec §5.5), so the last player in a team never bats. `last_man_bats`
   in `config.toml` switches to "every batter bats".
4. **Invalid DM numbers** are rejected inline and the ball keeps waiting, instead of re-prompting both
   players (same outcome as spec §4.1, fewer messages).
5. **On-deck picks** at the start of each innings were kept (the second dropdown is intentional in the
   original flow — it chooses who comes in next), rather than removed as the spec suggested.
6. **Saving every ball** instead of only at over ends, so the website is truly live and a crash loses at
   most one ball. Writes are coalesced so this is cheap (about 1 request per ball).
7. **"Compatible with the HandCricket bot":** that bot has no public API, so compatibility means the same
   profile fields/formulas, the same command names, and import/export in its JSON shape. Its exact live
   economy isn't publicly documented, so the coin system follows common Discord bot conventions.
8. **Representatives (`join rep`)** — the original code had a placeholder. **Now defined** (see the last
   update below): reps bat with a run cap (default 30), can't bowl, and are tagged (R) everywhere.

---

## 6. Testing

Because discord.py can't be installed in this build environment, the suite runs against
`tests/fakediscord`, a stand-in that implements the discord.py API used here **and enforces Discord's real
limits** (embed sizes, 25 options, button rows, empty messages, interaction acknowledgement). Simulated
players answer DM prompts by typing their number; captains use dropdowns or ignore them.

Covered (47 tests, ~100 s):
* every ball rule (no-ball, clash, 5 dots, fresh dot count, hat-trick, no consecutive overs, fifty)
* AFK batter/bowler, strike resets, closed DMs, invalid numbers, picks typed in the server, stale
  messages, other people pressing your buttons
* declaration rules, follow-on enforced and declined, stumps → next day → draw, manual resume
  permissions, pause/resume, abandon (in play and at stumps)
* result maths: chase by wickets, defend by runs, tie, draw, innings victory, chase completed by a no-ball
* 1v1, uneven teams, all-out limits
* restart after pause, restart after a hard crash, lobby + stumps restored, 4 simultaneous matches,
  one-match-per-player
* every lobby/host command and permission, toss/bat-bowl guards and timeouts, DM-only refusal
* scorecard/help/score rendering within Discord limits
* profiles vs scorecards, coin ledger, idempotent recording, daily streaks, give, shop, leaderboards,
  HandCricket export/import
* the Turso client against a protocol-faithful fake Turso server (typed values, 64-bit IDs, atomic rollback, auth)
* a full match on the Turso backend, then every website API function against it (Node)
* randomised soak: up to 60 concurrent chaotic matches (AFKs, no-balls, ignored dropdowns, odd team
  sizes) — all completed with consistent scorecards.

Every innings card in every test is checked like a real scorecard: batting runs + extras = total,
bowling runs = total, balls add up, wickets = dismissals, FOW count = wickets.

---

## 7. Left to do / known limits

* **Rotate the secrets.** The uploaded archive contained a real bot token, Turso token and webhook URL
  in `.env`. They were removed from this delivery, but anyone who saw the archive has them — regenerate
  all three.
* **Live Discord smoke test.** All logic was tested against the simulated Discord layer, not the live
  Discord API. Run one real match with 4 people before handing over (create → toss → start → a wicket →
  declare → stumps → resume) to confirm permissions, emojis and DMs behave on a real server.
* **Custom emojis** only render for the bot application that owns them (see README).
* **Slash commands:** the bot uses prefix commands (as the original did); only the existing `/say` is a
  slash command.
* ~~Bot players~~ — **done**: CPU players (`+cpu add`), see the last update below.
* ~~Representative rules~~ — **done**: run cap, no bowling, (R) tags, see the last update below.
* Website fonts load from Google Fonts; if blocked, system fonts are used.


---

# Update — tournament mode, server whitelist, owner economy, website login

## What was added

| Area | Summary |
|---|---|
| Tournament mode | One tournament per server (enforced by a unique index). League, pools + knockout, and knockout formats; registration, teams, invites, rosters, pools, seeding, fixtures, scheduling with reminders, points table with net run rate, knockout bracket with byes, manual results / walkovers / resets, withdrawals, awards, optional prizes |
| Tournament matches | `+create` asks "tournament match?" while a tournament is being played; `+tm [number]` marks a lobby at any time. Marked lobbies use the tournament's teams and rules and admit roster players only. Results are recorded automatically |
| Roles | Organiser roles, player role, captain role, per-team roles (existing or created by the bot), registration role, role sync and clean-up |
| Server whitelist | Global command check; `+server` owner commands; optional expiry; DM notice to the owner when the bot joins a server |
| Owner economy | `+eco` add / remove / set / reset / view / role / stats; every amount and five switches editable at runtime and stored in the database |
| Website | Discord OAuth login, tournament directory and pages, "My tournaments", organiser Manage tab, owner panel |

## How it fits together

```
Discord command ─┐
                 ├─► TournamentManager.run() ─► actions.perform() ─► database
website request ─┘        (permission)            (all the rules)       │
   (web_tasks queue,                                                    ▼
    polled by the bot)     Discord effects ◄── Result.effects      cache (table + stats)
                           (announce, roles, DMs, prizes)           read by the website
```

* `core/tournament/actions.py` is the only place tournament rules live. Commands and the website both
  call it, so they cannot drift apart.
* `core/tournament/logic.py` is pure maths (round-robin, bracket seeding, standings, player tables,
  time parsing) with direct unit tests.
* The website **reads** the database directly and **writes** only login sessions and `web_tasks` rows.
  The bot runs each task after re-checking the member's permission in Discord.
* The bot publishes what the website needs: the settings schema (`bot_settings`), each server's roles
  and channels (`guild_meta`), its server list and a heartbeat.

## New tables

`guild_access`, `bot_settings`, `guild_meta`, `tournaments`, `tournament_staff`, `tournament_teams`,
`tournament_players`, `tournament_invites`, `tournament_fixtures`, `tournament_audit`, `web_tasks`,
`web_sessions`. New columns (added automatically by the migration list in `turso/db.py`):
`matches.tournament_id`, `matches.fixture_id`, and seven per-match figures on `player_match_stats`.

## Changes to existing code

* `MatchInstance.tournament` (saved and restored with the match); `lobby.try_join` seats roster players.
* `host.py`: prompt after `create`; overs/days/team names/swap/settings locked in tournament lobbies.
* `match.py`: tournament pre-start checks. `game.py`: result and abandon hooks.
* `persistence.py`: tournament info in the public match snapshot and on the `matches` row.
* `economy.py` / `profiles.py`: switches honoured; owner balance helpers; richer per-match stats.
* `owner.py`: rewritten (`+owner`, `+server`, `+eco`); `error.py`: whitelist notice.
* `init.py`: owner IDs from config, whitelist, tournament manager and its background loops.
* Tests: the fake Discord layer gained roles, permissions, global checks and gateway listeners.

## Design decisions worth knowing

* **`+tour`, not `+t`** — `+t` was already the toss.
* **A match host does not have to play** in a tournament match, so organisers can host.
* **Drawn knockout matches** use the first-innings lead by default; otherwise an organiser decides.
* **Prizes are owner-only settings** because they create coins; everything else is the organiser's.
* **The player role is given to players on a team**, and roles are only ever removed from people the
  tournament knows about — pointing a setting at a big existing role cannot strip it from the server.
* **Website edits are queued, not applied directly**: slightly slower (a few seconds), but one rule set
  and real Discord permission checks.

## Tests

76 automated tests (51 before): tournament maths, full league and pools-to-knockout tournaments played
ball by ball, registration/roster rules, roles, the whitelist, owner economy, the website queue, and a
Node test of Discord login and the tournament API against a fake Turso server with the bot running.

## Not included

* Double elimination, Swiss, and third-place play-offs.
* Picking any server member by name on the website (the site has no member list — it offers registered
  players, and Discord user IDs for everyone else).
* Payments: the whitelist has expiry dates and notes ready for a billing system, but nothing charges money.


---

# Update — representatives, substitutes, CPU players, JSON match sheet

## What was added

| Area | Summary |
|---|---|
| **Representatives (R)** | `join rep` (or host `setrep`). A rep's runs are capped per innings (`rep_run_cap`, default **30**; runs past the cap don't count). At the cap the rep is **retired out** (a wicket, not the bowler's) or, with `rep_retire_counts_wicket` off, **retired not out**. Reps **can't bowl** unless `rep_can_bowl` is on. Optional `max_reps_per_team`. Host settings per match; tournament settings per tournament. (R) on the lobby, scoreboard, DM prompt, scorecard embeds, PNG card, website and match sheet |
| **Substitutes** | `sub <out> <in> [rep]` by the host or that team's captain, in the lobby or mid-match. **Squad rule:** the incoming player must be in the team's squad — the bench (`join sub A\|B`) in a friendly, the registered roster in a tournament. Mid-match the substitute takes over at the crease (outgoing batter *retired — substituted*, not out), in the over (a rep can't bowl, so another bowler finishes it) and as captain. Figures of both players are kept and recorded. Limits: `max_subs_per_team`, `subs_during_match` |
| **CPU players** | `cpu add [A\|B] [n]` / `cpu remove <name\|all>` in friendly lobbies. They pick numbers (no no-balls, avoid the 5th dot), captain instantly (toss call, bat/bowl, batter/bowler picks, follow-on), survive restarts, are never "busy elsewhere" and never take a human's captaincy. By default a match with a CPU records no stats and pays no coins (`cpu_matches_count`) |
| **JSON match sheet** | `match_<id>.json` posted right after the result card; `matchsheet [id]` downloads it again (live snapshot during a match, from the database for old matches). Public data only. Format: `docs/MATCH_SHEET.md` |
| Bug fix | A closed innings card showed the not-out batter as "batting"; it now says "not out" |

## Design decisions (please confirm)

1. **Rep cap = runs per innings**, counted on the rep's own score (no-ball extras never count towards it).
   The ball that reaches the cap is truncated (28 + a six = 30) so the team total and bowler figures
   match the batter's.
2. **Reaching the cap = retired out (a wicket)** by default, because otherwise a side of reps could bat
   for ever. `rep_retire_counts_wicket = false` gives *retired not out*: no wicket, but the batting place is
   used up, so "all out" still happens when nobody is left (`retired_not_out` is counted in the all-out check).
3. **Squad** (changed after review, see "Follow-up" below): in friendlies anyone not already in the match;
   in tournaments the registered roster, or anyone but the opponent's players when `subs_outside_squad` is on.
   A substitute replaces exactly one player; that player can't return.
4. **Mid-match substitutions happen between deliveries**: the command is accepted while the bot is
   waiting for a ball (or the match is paused / at stumps); the pending ball is replayed with the new player.
   During an innings break or a dropdown pick the bot asks to try again a moment later.
5. **A substitute who was a rep's replacement is not automatically a rep** — add `rep` to the command.
6. **The host stays the host** after being substituted out (so someone can still pause/resume).
7. **CPU matches don't count** by default (anti-farming); the owner can switch it.
8. **The match sheet is a separate message** after the result card, so the result card (and its image)
   is exactly as before.

## Files

| File | Status |
|---|---|
| `core/backend/cpu.py` | **New** — `CpuPlayer`, CPU picks and captain choices |
| `core/backend/match_sheet.py` | **New** — builds the JSON match sheet |
| `core/commands/squad.py` | **New** — `sub`, `setrep`, `cpu` |
| `core/backend/game.py` | Rep cap/retirement, bowler eligibility, `apply_substitution`, CPU picks, sheet posting, row flags |
| `core/backend/instance.py` | `bench`, `substitutions`, `subbed_out`, `cpu_names`, `retired_not_out`, rep/sub settings; saved and restored |
| `core/backend/checks.py` | All-out counts reps retired not out |
| `core/backend/lobby.py` | Rep limit, bench join/leave, CPU captaincy hand-over, (CPU)/(sub) tags, bench + rep rules on the lobby card |
| `core/backend/persistence.py` | Public snapshot: rep/CPU/sub flags, substitutions, rep rules |
| `core/backend/views/toss_view.py`, `batball_view.py` | CPU auto toss call / bat-bowl choice (button handlers unchanged) |
| `core/commands/players.py` | `join rep` / `join sub A\|B` parsing |
| `core/commands/host.py` | New `settings` keys |
| `core/commands/match.py` | Start checks (a side of only reps can't bowl), CPU toss, `matchsheet` |
| `core/commands/help.py` | New "Reps, subs & CPUs" page |
| `core/economy/profiles.py` | Records substituted-out players, skips CPUs / CPU matches |
| `core/tournament/schema.py`, `manager.py` | "Reps & substitutes" settings applied to tournament lobbies; roster = squad |
| `core/ui/cards.py`, `scorecard_image.py`, `website/assets/app.js` | (R) / (sub) / CPU tags, substitutions list |
| `config.py`, `config.toml` | New `[game]` keys (see `docs/OWNER_GUIDE.md` §4) |
| `tests/test_reps_subs_cpu.py` | **New** — 12 tests |

No database migration is needed: the new state lives in the saved match JSON and the public snapshot.

## Tests

88 automated tests (76 before), all passing (89 after the follow-up below). The new ones cover: the rep cap with retirement as a
wicket and as not out (and the all-out rule), reps never bowling, rep settings/limits/start checks,
lobby substitutes and the bench, a mid-match substitute at the crease (both players' stats recorded),
a rep substitute for the bowler (another bowler finishes the over), substitution limits/switches,
the tournament squad rule and tournament rep settings, a full match against CPU players (no stats
recorded), CPU players surviving a restart, the match sheet (attached, complete, adds up, no private
IDs, downloadable again from memory and from the database), and a soak of 6 concurrent random matches
mixing reps, CPUs and a mid-match CPU substitute. Every innings card still passes the scorecard
consistency check.


## Follow-up — squads on resume, who can be a substitute

| Change | Detail |
|---|---|
| **Squads shown when play resumes** | Whenever play restarts — the next day after stumps (button or `resume`) or after a pause — the bot posts **📋 Squads — Day N** before the next ball: both XIs with captain/rep/sub tags, who is batting and bowling, and who was subbed out. Captains replace anyone who isn't there today with `sub`. Play starts when the host or a captain presses **Start play** (or types `resume` again), or after `squad_check_seconds` (default 60; 0 = off). Nothing is bowled meanwhile |
| **Friendly substitutes** | Anyone who isn't already in the match (the bench is now optional — it only shows who's available) |
| **Tournament substitutes** | The team's registered squad only. New setting `subs_outside_squad` (Reps & substitutes group, default off) and the shortcut `tour subs on\|off` for organisers (the tournament host included) allow players from outside the squad. It is read live. Players registered with the opponent are always refused. Outside substitutes are kept in the lobby when rosters are re-checked (`tournament.guests`), play only that match and are not added to the roster |

Files: new `core/backend/views/squad_view.py` (Start play button); `game.py` (`squads_embed`, `squad_check`,
triggered by a flag that `resume_play` sets, so it also works when resume is pressed the instant stumps
are called); `instance.py` (`squad_check_pending`, `squad_check_view`, `squad_check_seconds`);
`match.py` (`resume` during the squad check starts play); `squad.py` (new eligibility rules);
`tournament/manager.py` (`outside_subs_allowed`, guests kept by `refresh_rosters`); `tournament/schema.py`;
`commands/tournament.py` (`tour subs`); config keys. Tests: the friendly-sub test was rewritten for the
new rule; new test for the resume squad check (squads shown, no balls bowled, absent player subbed,
Start play permissions, `resume` twice); the tournament test now covers `tour subs on/off`
(organisers only, outsider accepted, opponent still refused, outsider kept on roster refresh).


---

# Update 2.0.0 — live match control, AFK rule, stats split, owner tools, tournament pictures

The user-facing list is in `docs/CHANGELOG.md`, and every command is in `docs/COMMANDS.md`. This section explains how the changes work.

## Match engine (`core/backend/game.py`, `instance.py`)

| Change | How it works |
|---|---|
| Ball log | `MatchInstance.log_ball()` is called before each ball changes the state. It records innings, over, ball, batter, bowler, both picks and a code (`0`–`6`, `W`, `NB`, `A` for AFK). `ball_log` is saved with the match, so timelines survive restarts. `balls_for(player, role)` feeds `+timeline`, `+prevovers`, `+h2h` and `+mstats` |
| Scoreboard re-send | `scoreboard_signature()` captures score, wickets, overs, innings and batter/bowler. `refresh_scorecard(resend=True)` deletes the old message and sends a new one only when the signature changed and `scoreboard_resend_seconds` have passed. Otherwise it edits in place. The message carries `LiveScoreView` (kept as `mi.scorecard_view`, runtime only). The old message goes through `retire_scoreboard()`: its view is stopped, its buttons removed, then it is deleted; at a new innings (`keep_old=True`) the previous innings' last board stays, without buttons |
| Next player | `promote_next_batsman()` order: a `+np` choice (`mi.nxt_batsman`), else the captain's menu for `next_player_timeout`, else the first eligible batter in team order. `get_eligible_batsmen()` lists fresh batters first, then AFK-retired ones. `send_next_bowler()` falls back to `bowler_rotation()`. Only the next over's bowler is queued "on deck" now |
| AFK | `afk_strikes` counts misses in total and is reset only by `begin_innings_state()`. `afk_hits` records how often a player hit the limit this innings. On the first batter hit, `retire_afk_batter()` marks the card row `retired="afk"` (shown as "retired not out (AFK)") and the batter can come back. On the second hit they are out AFK and the wicket goes to the side. For bowlers, `replace_afk_bowler(ban=False)` on the first hit and `ban=True` on the second |
| DM situation | `situation_text()` is shared by the prompt embed and the ball-result DM. The prompt adds both players' figures, this over and an AFK warning |
| Pick race | `_PickWaiter` registers the `wait_for` before the prompt DMs go out, so an instant answer is never missed |
| No-ball (2.6.0) | `handle_noball(bat_pick)` adds 1 (an extra) plus `capped_runs(bat_pick)` to the batter's runs (and 4s/6s, not balls faced); the bowler concedes both. It returns the runs off the bat, so `resolve_ball` can run `check_rep_cap()` and, in multiplayer, swap the strike on an odd number. The ball log keeps code `NB` with the batter's pick, and `summarise()` / `analysis.analyse()` add that pick back. AFK is checked before the no-ball, so bowler 0 + no answer is only an AFK |
| DMs when play stops (2.6.0) | `dm_in_play(title, text)` DMs the batters in (not out) and the bowler. Called from `_close_innings()`, `call_stumps()` and `abandon()`. `complete_over()` DMs the bowler who just finished (after the channel post), and `replace_afk_bowler()` DMs the bowler taken off |

## Permissions (`core/backend/permissions.py`)

`can_pause` (host, captain, owner, tournament organiser), `can_resume` (host, captain, owner) and `can_set_next(bot, mi, user, side)` (that side's captain, owner). Commands and buttons use these instead of their own checks. `captain_side(mi, user)` gives the team a user captains (used by `+ctn` and `+talk`).

**`+talk` / `/talk` (`core/commands/live.py`).** `run_talk()` holds the rules for both forms: `talk_targets()` (the captain's own batters at the crease, or their bowler; never the captain themself or a bot player), `talk_max_chars`, and one cooldown per captain (`talk_cooldown_seconds`, `_talk_last`, in memory). `/talk` is an `app_commands.command` added to `bot.tree` (synced in `setup_hook`); it checks `packs.why_off("talk")` itself, because the pack check only runs for text commands.

## Resume confirmation (`core/backend/views/resume_view.py`)

`request_resume()` posts a `ResumeConfirmView`. It confirms the requester and CPU captains straight away. It resumes once both sides have confirmed, closes on **Decline**, and expires after `resume_confirm_seconds`. `mi.resume_view` (runtime only) stops two requests from running at once. `+resume force` (owner) resumes at once. The squad check from 1.2 still runs after resuming.

## Lobby (`core/backend/lobby.py`, `views/match_view.py`, `commands/match.py`)

`settings_lines(mi)` and `tournament_stage_text(info)` build the new card fields. `send_lobby_card(mi, send)` posts the card with `JoinMatchView` (used by `+create`, `+pl` before the start and the restore after a restart). `mi.lobby_view` (runtime only) is the newest card's view; the previous one is stopped and its buttons removed. `run_toss()` and `run_start()` were moved out of the command bodies so the **Toss** and **Start** buttons share the same code (including the maintenance check).

## Substitutions (`core/commands/squad.py`)

Permission is the team captain, the bot owner or the tournament team's captains. Anyone from the opposing side (in the match, on its bench or in its squad) is refused. `SubConfirmView` asks Yes/No, and the whole request is checked again after **Yes** in case something changed meanwhile.

## Stats (`core/ui/player_stats.py`, `commands/economy.py`)

- **Friendly and tournament figures** come from `player_match_stats` joined to `matches.tournament_id`, added up with the same `logic.aggregate_players()` the tournament tables use.
- **Overall** is the career profile. It can include imported matches that have no per-match line, and a footnote says so.
- `StatsView` switches scope and page with buttons.
- `compare_embed()` marks the better figure in each row (lower is better for ducks, bowling average and economy).

## Owner tools (`core/backend/moderation.py`, `core/commands/admin.py`)

`Moderation` holds the blacklist (new table `user_blacklist`) and maintenance mode (`bot_settings` key `bot.maintenance`).

- **Global check.** It is installed as a global command check: blacklisted users raise `UserBlacklisted`, which the error handler answers at most once a minute.
- **Maintenance.** `create`, `start` and the lobby buttons refuse non-owners while maintenance is on.
- **`reset_user_stats()`** does three things:
  - zeroes the profile's stat columns (`STAT_INT_FIELDS`, `batting_average`, `match_log`);
  - deletes the user's `player_match_stats` rows;
  - refreshes the cache of every tournament they played in.
- **`+forceend`** stops the match task, takes a snapshot of the current innings, sets `mi.result` and runs the normal `finalise_result()`. Stats, coins, the match sheet and tournament results are recorded as usual.

## Tournaments (`core/tournament/images.py`, `manager.py`, `commands/tournament.py`)

- `TournamentManager.can_create` uses the new `is_admin()` (Administrator or server owner) and the bot owner.
- `c_takeover` keeps the old host on the staff list and then runs `host.transfer`, so the action goes through the audit log.
- `TournamentPanel` runs the same handlers as the text commands through a `PanelContext`. Organiser buttons check `is_organizer` before running.
- `images.py` draws with Pillow in a worker thread (`asyncio.to_thread`), using the scorecard's colours and fonts. If drawing fails, the text embed is still sent.

## Website

- No new serverless function was added (the plan limit is 12). `overview.js`, `player.js` and `leaderboard.js` were extended.
- The leaderboard sorts are still a whitelist mapped to fixed SQL expressions.
- `_lib/auth.js` stores `admin` for each server in the session.
- The bracket is positioned HTML (so its links work) over one SVG for the lines.
- The user's own uncommitted changes (About/Privacy/Terms pages, Support button) were kept. The new Rules template was added next to them.

## Tests

105 tests (`pytest`; the website tests need `node`).

- New `tests/test_admin.py`:
  - owner-only checks, maintenance, blacklist, botstats;
  - forceend (win and abandon), resetstats;
  - stats scopes and compare;
  - Administrator-only create and takeover;
  - tournament PNGs and the panel.
- New `tests/test_live.py`:
  - `+np` choosing the batter after a wicket, and its refusals;
  - the next batter sent automatically when nobody chooses;
  - every info command replying;
  - "no match" replies;
  - lobby Lock/Toss buttons.
- Rewritten for the new rules: AFK tests in `test_rules.py`, resume/pause tests in `test_lifecycle.py`, and sub tests in `test_reps_subs_cpu.py`.
- `harness.py` presses Confirm/Yes on the new prompts, and `confirm_resume()` helps tests that press them by hand.


---

# Update 2.1.0 — webhooks, quiet logs, status page, owner console, rankings, pictures

The user-facing list is in `docs/CHANGELOG.md`. This section explains how it works.

## Telemetry (`core/backend/telemetry.py`)

| Part | How it works |
|---|---|
| `setup_logging()` | Called by `main.py` before anything else. Adds one console handler (level `[logging] console_level`, hides records logged with `extra={"console": False}`) and the module-level `BUFFER` handler. Sets every logger in `quiet_loggers` (httpx, httpcore…) to WARNING. Safe to call twice (handlers are tagged `_bsw`) |
| `BUFFER` (`LogBuffer`) | Keeps the newest log records in memory (for `+logs`) and queues them for the `bot_logs` table. An ERROR record is handed to `Telemetry.from_log()` |
| `Telemetry.report()` | The one error path. It builds the context (command, message, user, server, channel, jump URL, the match snapshot from `ctx.channel` or `mi`, bot facts and any `**extra`), saves a `bot_errors` row and posts the webhook embed plus a `.txt` file. A repeat of the same `error_signature()` (exception type + last project frame) within `error_repeat_seconds` only bumps `count`. It never raises |
| Logged-only errors | `from_log()` schedules `_report_later()`, which waits 1.5 s and reports unless the same exception object was reported meanwhile (`_reported` holds `id(exc)`). So code that does `logger.exception(...)` and then `bot.report_error(...)` gives one report, with the richer context |
| Hooks | `install()` sets `bot.on_error` (event handlers), `bot.tree.on_error` (slash commands) and listeners for `on_guild_join`, `on_guild_remove` and `on_command` (activity lines, console-hidden). `attach_loop()` (from `setup_hook`) sets the asyncio exception handler for unhandled task errors |
| Status | `write_status()` (every `status_seconds`) writes `bot_settings['bot.status']` (JSON: version, uptime start, latency, DB latency, counts, process facts and a `systems` list with ok/degraded/down/off/maintenance), the old `bot.heartbeat` key, and one heartbeat into `bot_uptime(hour)`. `expected` = heartbeats a full hour has, so the website can compute uptime % |
| Logs | `flush_logs()` (every 10 s) inserts queued lines in multi-row INSERTs; every 5 minutes `prune()` trims `bot_logs`, `bot_errors`, `bot_events` and `bot_uptime` (90 days) |
| Webhooks | `post(kind, …)` uses `discord.Webhook.from_url` with one aiohttp session. URLs come from `.env`, switches from `[webhooks]`. `sent` keeps the last 50 payloads (tests, `+webhooks`) |

`bot.report_error` is the same function as `bot.telemetry.report`. The old `WebhookErrorHandler` in `commands/error.py` was removed. The command error handler now passes `ctx` and shows the error number to the user.

## Rankings (`core/tournament/rankings.py`)

- `compute(rows)` is pure: player_match_stats lines of tournament matches with `stage` (from `tournament_fixtures`) and `ts`. It returns ranked lists per kind. The formula is in the module docstring and in `docs/PLAYER_GUIDE.md`.
- `refresh(db)` compares a signature (row count, newest line, run and wicket totals, the `[rankings]` settings) with `bot_settings['rankings.signature']` and rebuilds `player_rankings` only when it changed. It keeps `prev_rank` (movement), `best_rating` and `best_rank` from the previous table. It is called after each tournament match (`game.py`, after `on_match_finished`), on start-up, and by `+rerank`.
- The website reads `player_rankings` directly. It never recomputes ratings, so there is one formula in one place.

## Pictures (`core/ui/stats_image.py`)

`render_stats_card(data)` and `render_rankings(kind, rows, total)` reuse the colours and fonts of the scorecard and tournament pictures. `player_stats.card_file()` gathers the data (scope line, avatar bytes, rankings) and renders in a worker thread. `StatsView` has an **Image** button that calls the `image_fn` given by `+stats`. `TournamentManager.table_picture()` draws the points table for the after-match post. `+tour table image|text` picks the picture only or the text only.

## Website

- Still 11 serverless functions.
- `api/_lib/status.js` reads `bot.status`, the heartbeat, `bot_uptime` and `bot_events`:
  - `publicStatus()` removes everything private;
  - `ownerStatus()` adds the raw JSON;
  - `soft()` turns "no such table" (an older bot) into empty results.
- `api/health.js?view=status` serves the public page. `api/manage.js?console=status|logs|errors|error|events` serves the owner console (owner only). `POST {kind: "owner.errors"}` resolves or reopens error reports directly (bookkeeping only, so there is no bot round trip).
- `api/leaderboard.js?rankings=<kind>` serves the rankings page, and `api/player.js` adds `rankings`.
- `assets/status.js` (new) holds the status page, console, errors and events. `app.js` has the rankings page and the ranking cards. `tournaments.js` draws the points table onto a canvas for **Download as image**.

## Tests

116 tests.

- `tests/test_telemetry.py`:
  - a command error with full context, repeat counting and the owner commands;
  - the match snapshot;
  - logged errors reported once;
  - guild join and leave webhooks;
  - `+webhooks`;
  - the status heartbeat, uptime and log flush;
  - quiet loggers.
- `tests/test_rankings.py`:
  - the formula (order, qualification, all-rounders, recency, final weight, inactivity);
  - the pictures;
  - rankings after real tournament matches, `+rankings`, `+myrank`, `+stats image`, the Image button, `+tour table image`, `+rerank`.
- The website tests check the console endpoints, owner-only access and the public status page (which must not contain private data).
- `tests/conftest.py` blanks the webhook variables, so tests never post to real webhooks from `.env`.

---

# Update 2.2.0 — website Guide, Word/PDF guides

- **Website Guide** (`assets/guide.js`, `assets/guide.json`). `#/guide` (how to play), `#/guide/features`, `#/guide/commands[/<name>]` and `#/guide/rules`. `#/rules` still works: it was taken out of `PAGES` in `app.js`, and `NAV` maps it to the Guide tab. The Rules tab renders the existing `<template id="page-rules">`. Features and public commands live in `guide.json`, and `tests/test_guide.py` compares that file with the bot's registered commands: every public command must be listed, no hidden (owner) command may be, and every example must start with a real command.
- **Owner commands hidden.** `+link` and `+rerank` were missing `hidden=True`, and the new test found them.
- **Guides** in `docs/reads/` (Word + PDF), built by `docs/reads/build/` (docx-js; PDFs exported through Word). `facts.py` reads module docstrings, line counts, tests, `config.toml` and the registered commands, so the Developer Guide's tables come from the code.


---

# Update 2.3.0 — bot players, prefixes, substitutes, inputs, analysis

- **Bot players.** `core/backend/cpu.py` names them `Bot <id>` (the id is the lowest free number 1-99 in the match). `+addbot` / `+ab` and `+removebot` / `+rb` (`core/commands/squad.py`) call the same `cpu_add` / `cpu_remove` as `+cpu`. Old saved matches keep their old bot names (`cpu_names` in the saved state).
- **Toss.** `run_toss` (`core/commands/match.py`) and the lobby's Toss button use `permissions.can_control` (host or either captain).
- **Prefixes** (`core/backend/prefixes.py`). `install(bot)` sets `bot.command_prefix` to a function that returns the mention forms, the global `config.prefix` and the server's own prefix (longest first, so `++` is tried before `+`). Custom prefixes live in the `guild_prefixes` table, cached in `bot.prefixes.by_guild` and loaded in `setup_hook`. `+prefix` is in `core/commands/server.py`. Messages still show the global prefix, which always works.
- **Substitutes.** `SubAcceptView` replaces the captain's Yes/No (`SubConfirmView` is gone). Only the incoming player can Accept / Decline, and only the captain who asked can Cancel. A bot coming in is accepted at once. Everything is checked again after the answer, as before.
- **Bat / Bowl buttons.** `Game.live_view()` puts a `LiveScoreView` (`core/backend/views/utilites_view.py`) under the live scoreboard: the match page link plus Bat and Bowl, which answer with an ephemeral `match_info.recent_inputs_embed(mi, role)`. That reads `mi.ball_log` through `own_entries`. A `W` is the bowler's wicket only when both picks are equal (`is_bowler_wicket`); otherwise it was the batter's 5th dot. The view isn't persistent: after a restart the scoreboard is sent again with new buttons.
- **Analysis** (`core/backend/analysis.py`, `core/commands/analysis.py`). `record_match` calls `record_inputs`, which saves `[innings, pick, opp_pick, code]` per delivery for every human player, per match and role, in `player_inputs` (`INSERT OR IGNORE`, so recording twice is safe). Matches with bot players are saved too, because the stats rule (`cpu_matches_count`) is about stats and coins. `analyse()` works on plain lists: the pick counts, runs and outs per number, repeats and follow-ups (only within one innings), variety (normalised entropy) and style. `tips()` turns these into advice. `+analysis` combines the last `analysis_matches` saved matches with the match in play in the channel (skipping it if it is already saved).
- **Turso reconnects.** `TursoDB._post` retries `RemoteProtocolError`, `ConnectError`, `ConnectTimeout` and `PoolTimeout` (`[database] retries`). In each of these Turso never got the request, so sending it again is safe. The httpx client closes idle connections after `keepalive_seconds`, before Turso does.
- **Tests:**
  - `tests/test_analysis.py`: `analyse()` and `tips()`, the Bat / Bowl buttons, and `+analysis` before and after a match;
  - `test_commands.py`: `+prefix`;
  - `test_reps_subs_cpu.py`: `+ab`/`+rb`, the captain toss, the Accept / Decline / Cancel buttons, and inputs saved in a bot match;
  - `test_turso.py`: the retry.

---

# Update 2.4.0 — overall and tournament rankings/leaderboards, rep stats, +np menu, +settings

- **Two ranking scopes** (`core/tournament/rankings.py`):
  - `compute()` is unchanged. `compute_all(rows)` runs it twice: on every `player_match_stats` line (**overall**) and on the tournament lines only (**tournament**, all tournaments combined).
  - Tournament rows keep the plain `kind` in `player_rankings` (`batting`, `bowling`, `allrounder`), so older readers still work. Overall rows are stored as `overall:<kind>` (`stored_kind`, `split_kind`), so the table and its primary key are unchanged.
  - `table(db, kind, scope=)`, `for_player(db, uid, scope)` and `counts(db, scope)` default to `tournament` (the old behaviour).
  - The signature covers every match, and `finalise_result` now refreshes the rankings after every finished match, not only after tournament matches.
- **Rankings commands** (`commands/rankings.py`). `+rankings` is the overall table and `+trank` (`tournamentrankings`) the tournament one; both call `show_rankings(ctx, args, scope)`, and `+rankings tournament` still works. `rankings_url()` links to `#/rankings/<kind>` or `#/tournament-rankings/<kind>`. The picture is `render_rankings(kind, rows, total, scope)` and the file is `rankings-<scope>-<kind>.png`. `+myrank` has six fields, one per scope and kind. The stats card shows tournament rankings on the tournament card and overall rankings on the others (`rank_scope`).
- **Leaderboards.** `+lb` is the overall board and `+tlb` (`tournamentleaderboard`) the tournament one; both call `show_leaderboard(ctx, args, scope)` with a category and `server` (`+lb runs tournament` still works). `leaderboard_url()` links to `#/leaderboard/<sort>` or `#/tournament-leaderboard/<sort>`. The tournament board reads `TOURNAMENT_TOTALS_SQL` (`commands/economy.py`), which groups `player_match_stats` of tournament matches per player with the same column names as `profiles`, so the same `ORDER BY` and qualification work. The website's `api/leaderboard.js` does the same with `scope=tournament`, for both `sort=` and `rankings=` (`storedKind`). `app.js` has four separate pages, `#/leaderboard/<sort>`, `#/tournament-leaderboard/<sort>`, `#/rankings/<kind>` and `#/tournament-rankings/<kind>`, in a **Leaderboards** menu (`<details class="nav-drop">` in `index.html`, closed on every route change and on a click outside). Old links ending in `/tournament` are redirected. The player page shows both rows of ranking chips.
- **Rep stats.** `economy/profiles.aggregate_player` skips batting rows flagged `rep`, so a rep's runs, balls, outs, fifties and ducks never reach the profile, `player_match_stats`, coins, leaderboards or rankings. The scorecard, team total and match sheet are unchanged. Matches recorded before 2.4.0 are not changed.
- **`+np` without a player** (`commands/live.py`, `send_np_menu`) sends the captain the `PlayerView` for their side through `Game._send_selection` / `Game.next_bowler`. If a menu for that side is already open, it links to it instead. `+nextbat` / `+nextbowl` pick the side.
- **`+settings`** (`core/backend/match_settings.py`: the list, `change_problem`, `apply_setting`, used by the command and the buttons). Under the list, `SettingsView` has **⚙️ Change a setting**; for the host it sends an ephemeral `SettingPickView` (a button per setting), whose buttons open `SettingModal` (one text box, filled in with the current value). On submit the result goes to the host only; a change is announced with `reply()` to the settings message, which is edited with the new list (`core/backend/views/settings_view.py`). The test Discord has `ui.Modal`, `ui.TextInput`, `TextStyle`, `response.send_modal` and `Message.reference`.
- **Tests:**
  - `test_rankings.py`: the scopes, `compute_all`, `+trank`, `+tlb`, `+lb … tournament` and `+myrank`;
  - `test_live.py`: the `+np` menu;
  - `test_commands.py`: the settings list;
  - `test_economy.py`: rep batting left out;
  - `test/api_check.js`: `scope=` on the website API.

---

# Update 2.5.0 — multiplayer mode, command packs

- **Modes** (`core/backend/modes.py`): the mode names (`classic`, `multi`), the words players type (`parse`),
  labels and badges, `MIN_PER_TEAM` (2 for multiplayer), `default_last_man_bats(mode)` (classic:
  `last_man_bats`, multiplayer: `multi_last_man_bats`), `multi_enabled(bot)` (config and the owner switch) and
  `set_mode(mi, mode)`. `+create [multi]` and `+mode` (host, lobby only, not tournament matches) call
  `set_mode`; `run_start` / `start_problems` (`commands/match.py`) check the team size and the switch.
- **State** (`instance.py`): `mode`, `non_striker`, `non_striker_stats`, `non_striker_zeros`, `partnership`
  (`{runs, balls}`) and `partnerships` (ended this innings). All are saved; a state without them loads as
  classic. `curr_batsman` is always the batter **on strike**, so everything that asks "who faces the ball"
  is unchanged. `mi.is_multi` and `mi.at_crease()` are the helpers.
- **Engine** (`game.py`), all guarded by `mi.is_multi`:
  - `ensure_openers` → `fill_non_striker()` asks the batting captain for the second opener.
  - `get_eligible_batsmen` leaves out both batters at the crease.
  - `swap_strike()` swaps the batter and their per-over stats (DM timeline). The dot count (`zeros_by_batsman`)
    belongs to the over in multiplayer: it is not swapped, and a new batter or substitute keeps it. `resolve_ball`
    calls it after odd credited runs (after `check_rep_cap`, so a replacement after a rep retirement takes the
    far end), and `complete_over` calls it at the end of every over.
  - `bring_in_next_batter()` = `promote_next_batsman()`, else `bat_on_alone()` (the non-striker takes strike
    alone when nobody can come in but the innings isn't over: `last_man_bats` on).
  - `close_partnership()` before the striker leaves (wicket, rep cap, AFK retirement); `add_partnership()` in
    `add_score`, the dismissals and `handle_noball`. `partnership_rows()` is in every innings card.
  - `dm_partner(text)` tells the non-striker about each ball, no-ball and wicket. `_send_ball_dms` adds a
    strike note (odd runs XOR end of the over) to the striker's DM.
  - The scoreboard (`_batter_line`), prompts, over summary, squads, substitutions (`apply_substitution` for
    the non-striker) and the result embed show both batters.
- **Stats**: `matches.mode` (migration in `db.py`, written by `Store._match_row`), `"mode"` in the public JSON
  and the match sheet, `"mode"` and `"partnerships"` in innings cards. `economy.totals_sql(tournament, mode)`
  adds up `player_match_stats` for one mode (old matches = classic) for `+lb … multi` / `+tlb … multi`.
  `player_stats.lines_for(lines, scope)` gives the `classic` / `multi` scopes of `+stats`, `+compare` and
  the stats card. The career profile still counts every match. Tournaments have the `match_mode` setting,
  applied in `TournamentManager.mark_lobby`.
- **Website**: `api/leaderboard.js` takes `mode=classic|multi` (no coins; an older database without the
  column gives an empty list); `api/matches.js` and `overview.js` read the mode from the match JSON
  (`json_extract`), so they work before the column exists. `app.js`: the mode badge, both batters and the
  partnership on the scoreboard, partnerships under each innings, and **All matches / Classic /
  Multiplayer** tabs on the leaderboards (`#/leaderboard/<sort>/<mode>`).
- **New commands** (`commands/live.py`): `+strike` (`crease`, `onstrike`) and `+partnership` (`pship`,
  `partners`, `partnerships`).
- **Command packs** (`core/backend/packs.py`): `core/load.py` registers each command module as a pack
  (`PACKS`) and records which commands it added. A global check (`Packs.check`) raises `CommandDisabled` for
  a switched-off pack or command unless the author is an owner; `commands/error.py` shows the notice once a
  minute per person and command. Features (`multiplayer`) are checked where they are used
  (`modes.multi_enabled`). The switches are stored in `bot_settings` (`bot.disabled`) with an optional
  `until`; an entry past its time counts as on. Owner packs (`owner`, `admin`, `diagnostics`, `help`) can't
  be switched off. Commands: `+packs`, `+disable`, `+enable` (`commands/admin.py`).
- **Tests**: `test_multiplayer.py` (lobby and mode switch, strike rotation by runs and overs, partner DMs,
  the new batter on strike, the last-batter rule both ways, stats, leaderboards, `+strike`, `+partnership`,
  save and restore, the tournament setting), `test_packs.py`, and a multiplayer match in
  `test_website.py` / `test/api_check.js`. The fake Turso server now has a listen queue of 128: with the
  default of 5, Windows refused some of the website's parallel requests and the website tests failed now and
  then.
