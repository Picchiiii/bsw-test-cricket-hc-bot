# Bug fix priority

Bugs found in the QA audit of 11 December 2026, most urgent first. Each **confirmed** bug has an audit test
that fails today and should pass once it is fixed (run with `BSW_AUDIT=1`, see `TESTING_GUIDE.md`).
Evidence files are in `docs/audit_evidence/`. Security details are in `SECURITY_AUDIT_REPORT.md`.

No Critical bug was found: no data loss of finished matches, no crash of the whole bot, no way to take
coins or control of another person's match.

| ID | Severity | Status | Short title |
|---|---|---|---|
| BUG-01 | High | Confirmed | Double start creates two game engines; player figures lost |
| BUG-02 | High | Confirmed | A Unicode digit in a DM crashes the match loop |
| BUG-03 | Medium | Confirmed | A Unicode digit counts as an AFK miss |
| BUG-04 | Medium | Confirmed | The toss can be redone, and two tosses can run at once |
| BUG-05 | Medium | Confirmed | Shop purchases race: double charge or lost item |
| BUG-06 | Medium | Confirmed | `@everyone` can be put in a team name and is sent unfiltered |
| BUG-07 | Medium | Confirmed | Deleted channel leaves a "live" match on the website forever |
| BUG-08 | Medium | Confirmed | `Store.flush` busy-waits on the event loop |
| BUG-09 | Low | Confirmed (fake Discord) | Removing the bot from a server doesn't stop its matches |
| BUG-10 | Low | Confirmed | A host substituted out keeps host powers and can host two lobbies |
| BUG-11 | Low | Confirmed | Team names are stored with markdown backslashes |
| BUG-12 | Low | Confirmed | Persistence bookkeeping grows by one entry per match, forever |
| BUG-13 | Low | Confirmed | `bot.recent_matches` is never pruned |
| BUG-14 | Low | Confirmed | Player guide says the host can use `+sub`; the code refuses |
| BUG-15 | Low | Confirmed | Docs say "saved after every ball"; writes are coalesced to once per second |
| BUG-16 | Low | Confirmed | Importing `db.py` reloads the production Turso credentials in tests |
| BUG-17 | Low | Confirmed (code reading) | Lobby janitor task is started without a reference |
| BUG-18 | Low | Suspected | Coin transfer is two separate statements |
| BUG-19 | Low | Confirmed | "1 wickets remaining" (wrong plural) on the scoreboard and website |
| OPT-01 | Optimisation | Measured | Each save re-serialises the whole match |
| OPT-02 | Optimisation | Measured | Overview and tournament API are about 5 times slower than other endpoints |
| OPT-03 | Optimisation | Confirmed (code reading) | No per-user command cooldowns |

---

## High

### BUG-01: double start creates two game engines

* **Severity:** High. A normal user action (double click, or `+start` together with the button) silently
  corrupts the saved match and the career statistics.
* **Description:** two `run_start` calls at the same time both pass the "already started" check and each
  creates a `Game`. Both send "Starting match!". `mi.game` ends up pointing at an engine that is not the
  one playing.
* **Root cause:** `core/commands/match.py:95-97`. `run_start` awaits `channel.send("Starting match!")`
  before `game.start_game()` sets `mi.game_started`, so the check-then-act is not atomic.
  `Game.__init__` also overwrites `mi.game`.
* **Files:** `core/commands/match.py` (`run_start`), `core/backend/views/match_view.py` (`start_button`),
  `core/backend/game.py` (`Game.__init__`).
* **Evidence:** CC-06 `double_start_race.json` (`game_objects_created: 2`, `starting_messages: 2`,
  `mi_game_is_the_running_game: false`); GS-01 `double_click_start_button.json`; CC-07
  `double_start_consequence.json`: real score 12, website live batting rows sum to 0, saved per-batter runs
  sum to 0.
* **Recommended solution:** at the top of `run_start`, after the permission checks and **before any
  `await`**, set a flag (`mi.starting = True`, or `mi.game_started = True`) and return "The match is already
  starting." if it was already set. Reset it if the start fails. Disable the Start button in the same step.
* **Regression test:** `audit/test_audit_concurrency.py::test_double_start_race_creates_one_game`,
  `::test_double_start_consequence_live_scorecard_and_saved_state`, and
  `audit/test_audit_gameplay_security.py::test_double_click_on_lobby_start_button_starts_once`.

### BUG-02: a Unicode digit in a DM crashes the match loop

* **Severity:** High. Any player in a match can stop it at will and repeatedly. Each time the host must
  resume, and an error report is created.
* **Description:** if the batter or bowler sends `²` (or `³`, `①` …) just before the bot starts waiting
  for their pick, the match task raises `ValueError` and the match pauses with "Something went wrong".
* **Root cause:** `core/backend/game.py:2411` accepts a reply when `str.isdigit()` is true. That is true
  for superscript and circled digits, but `int()` at lines 2421 and 2433 cannot convert them.
* **Files:** `core/backend/game.py` (`_PickWaiter._is_pick`, `check`, `prompt_sent`).
* **Evidence:** GS-08 `early_superscript_reply.json` (`match_loop_crashed: true`,
  `pause_reason: "error"`).
* **Recommended solution:** one helper, `parse_pick(text) -> int | None`, that accepts only
  `re.fullmatch(r"[0-9]+", text.strip())` (ASCII), used in all three places. Out-of-range values keep their
  current handling.
* **Regression test:** `audit/test_audit_gameplay_security.py::test_early_superscript_digit_reply_does_not_crash_the_match`.

## Medium

### BUG-03: a Unicode digit counts as an AFK miss

* **Description:** in the normal path, `²` is taken as a pick, fails conversion, and the ball is treated
  as missed: the player gets an AFK strike (`afk_strikes: 1`) instead of "Pick 0 to 6".
* **Root cause and files:** same as BUG-02.
* **Evidence:** GS-07 `superscript_digit_pick.json`.
* **Recommended solution:** fixed by the BUG-02 helper. The reply should be refused like `7`.
* **Regression test:** `audit/test_audit_gameplay_security.py::test_unicode_superscript_digit_is_rejected_not_counted_as_afk`.

### BUG-04: the toss can be redone

* **Description:** after the toss is decided, the losing captain (or the host) can run `+toss` again
  before the start, and the result is wiped and redone. Two `+toss` at the same moment open two toss
  prompts.
* **Root cause:** `core/commands/match.py:43-56`. `run_toss` never checks `mi.toss_winner` or an open toss
  prompt, and clears `toss_winner` before tossing.
* **Files:** `core/commands/match.py` (`run_toss`), `core/backend/views/toss_view.py`.
* **Evidence:** GS-02 `retoss_after_decision.json` (`toss_cleared: true`); CC-09
  `simultaneous_toss.json` (`toss_prompts: 2`).
* **Recommended solution:** refuse with "The toss is already done." when `mi.toss_winner` is set. Allow a
  re-toss only by the host or owner with an explicit word (for example `+toss reset`). Set a
  `mi.toss_open` flag before the first `await` and clear it when the prompt ends.
* **Regression test:** `audit/test_audit_gameplay_security.py::test_toss_cannot_be_rerun_by_the_captain_who_lost_it`,
  `audit/test_audit_concurrency.py::test_simultaneous_toss_requests_give_one_toss`.

### BUG-05: shop purchase race

* **Description:** the same item bought twice at once is paid twice (1000 coins for a 500-coin item). Two
  different items bought at once are both paid for, but only the last one is kept.
* **Root cause:** `core/commands/economy.py:416-435`. The handler reads the inventory, awaits
  `spend_coins`, then writes back the inventory **list it read before**. The ownership check and the write
  are not atomic.
* **Files:** `core/commands/economy.py` (`buy`; it also rewrites `badges` the same way),
  `core/economy/profiles.py`. `equip`/`unequip` write a single column and are not affected.
* **Evidence:** GS-03 `shop_double_buy.json` (100000 → 99000 coins, inventory `["rookie"]`); GS-04
  `shop_two_items_at_once.json` (inventory `["badge_bat"]`, `rookie` lost).
* **Recommended solution:** a per-user `asyncio.Lock` around `buy` (the bot is a single process), or one
  conditional SQL statement that charges and appends only if the item is absent and the coins suffice
  (`json_insert` / `json_each`), then check the changed row count. Refund if the second step fails.
* **Regression test:** `audit/test_audit_gameplay_security.py::test_shop_buy_race_charges_once`,
  `::test_shop_two_different_items_at_once_both_kept`.

### BUG-06: `@everyone` in team names

* **Description:** `+ctn A @everyone` is accepted and echoed as "Team A's name has been changed to
  **@everyone**." with no mention filter. It pings the server if the bot's role has *Mention Everyone*.
* **Root cause:** `core/commands/host.py:281` (only `escape_markdown`). `core/init.py:64` creates the
  bot without `allowed_mentions`.
* **Files:** `core/init.py`, `core/commands/host.py`.
* **Evidence:** GS-10 `team_name_mention.json`. The ping itself was not tested on real Discord.
* **Recommended solution:** `allowed_mentions=discord.AllowedMentions(everyone=False, roles=False,
  users=True, replied_user=False)` in `create_bot`, which fixes every message at once. Also strip `@`, `<`
  and `>` from team names, as `core/tournament/actions.py::_clean_name` does.
* **Regression test:** `audit/test_audit_gameplay_security.py::test_team_name_cannot_ping_everyone`.

### BUG-07: ghost live match after a deleted channel

* **Description:** if a match channel is deleted while the bot is offline, the restart drops the saved
  state but leaves the website's `matches` row as `status = 'live'`. The website shows a live match that
  can never continue.
* **Root cause:** `core/backend/persistence.py:325-328`. `restore_matches` calls
  `store.delete_channel(channel_id)`, which deletes only `ongoing_matches`.
* **Files:** `core/backend/persistence.py`.
* **Evidence:** EC-01 `ghost_live_match.json` (`restored: 0`, `matches_row_status: "live"`,
  `ongoing_rows_left: 0`).
* **Recommended solution:** in the same batch, `UPDATE matches SET status = 'abandoned', ended_at = ? WHERE
  match_id = ? AND status = 'live'` using the match id from the saved state. Do the same when the guild is
  gone. Do not delete on a transient error: only on `NotFound`/`Forbidden`, not on network errors (today
  any exception from `fetch_channel` drops the match).
* **Regression test:** `audit/test_audit_edge_cases.py::test_match_channel_deleted_during_downtime_leaves_no_ghost_live_match`.

### BUG-08: `Store.flush` busy-waits

* **Description:** `flush` waits for the background writer by looping `await asyncio.sleep(0.01)`. On
  Windows (Python 3.12.5, `time.monotonic` resolution 15.625 ms) asyncio treats a 10 ms timer as already
  due, so the loop spins. Two runs of 5 matches (28 flush calls each) measured 12 267 and 17 472
  iterations per second while waiting. Median waits were 101 and 175 ms, with maximums of 999 and 1010 ms,
  because the writer may be sleeping out its 1-second coalescing interval. In a cProfile of 10 matches
  (353 balls), `flush` was entered 1.84 million times. It accounted for 18.9 s of 43.4 s of profiled time
  (about 44%). On Linux, where the clock is finer, the spin is smaller but the up-to-1-second wait remains.
  This was not measured on Linux.
* **Root cause:** `core/backend/persistence.py:245-251` polls instead of awaiting the writer. It also
  does not cut short the writer's `min_interval` sleep, so `flush` often waits up to 1 s.
* **Files:** `core/backend/persistence.py` (`flush`, `_writer`).
* **Evidence:** PF-05 `perf_flush_polling.json` (latest run: 28 calls; median 455 polls, max 79 248) and
  PF-06 `perf_cprofile_10_matches.txt`. Both can be reproduced with `tests/audit/tools/flush_probe.py` and
  `profile_matches.py`.
* **Recommended solution:** keep an `asyncio.Event` (or `Future`) per key that `_writer` sets after each
  write. `flush` awaits it with a timeout. Make the urgent flag wake the writer's sleep (wait on an event
  with `timeout=min_interval` instead of `asyncio.sleep`).
* **Regression test:** a new test that counts `asyncio.sleep` calls during `flush` (as PF-05 does) and
  asserts flush returns within about one database round trip.

## Low

### BUG-09: removing the bot from a server doesn't stop its matches

* **Description:** after `on_guild_remove`, the server's matches stay in `active_matches` and keep
  playing (DMing players). Only telemetry listens to that event.
* **Root cause:** `core/backend/telemetry.py:752` is the only `on_guild_remove` listener. Nothing
  abandons the matches.
* **Evidence:** EC-03 `bot_removed_mid_match.json` (`match_still_running: true`). On real Discord the
  channel sends would fail (403/404), which this fake Discord does not model, so the real outcome may be an
  error pause rather than silent play. Either way the match is never closed.
* **Recommended solution:** an `on_guild_remove` listener that abandons (or saves and closes) every match
  and lobby in that guild, and marks the website rows abandoned.
* **Regression test:** `audit/test_audit_edge_cases.py::test_bot_removed_from_server_mid_match`.

### BUG-10: a substituted-out host keeps host powers

* **Description:** the host can substitute themself out of their own lobby. They stay the host with full
  powers while not playing, and can create and host a second lobby.
* **Root cause:** `core/backend/instance.py:511` (`player_busy_elsewhere`) looks only at `mi.players`;
  hosts and the bench are ignored. `core/backend/lobby.py:84` (`try_join_bench`) has no busy check.
* **Evidence:** EC-05 `host_subbed_out.json` (`host_in_players: false`, `lobbies_hosted: 2`).
* **Recommended solution:** decide the rule (can a non-playing host run a match?). Then count hosts and
  bench players as busy, or move the host role to the incoming player.
* **Regression test:** `audit/test_audit_edge_cases.py::test_host_can_be_substituted_out_of_their_own_lobby`.

### BUG-11: team names stored with markdown backslashes

* **Description:** `+ctn A Mumbai_Indians` stores `Mumbai\_Indians`. The backslash appears on the
  website (`xssta\&gt;` in the results list), in images and in the match sheet.
* **Root cause:** `core/commands/host.py:281` escapes at **storage** time instead of at display time.
* **Evidence:** EC-04 `team_name_backslash.json`; WS-01 page text samples.
* **Recommended solution:** store the clean name (strip mention and markup characters as `_clean_name`
  does), and escape only when putting it into a Discord message.
* **Regression test:** `audit/test_audit_edge_cases.py::test_team_names_are_stored_with_markdown_backslashes`.

### BUG-12: persistence bookkeeping grows forever

* **Description:** `Store._version`, `_written` and `_finished` keep one entry per match ever played. After
  100 matches each held 100 entries.
* **Root cause:** `core/backend/persistence.py` never removes keys after `finish`/`delete_state`.
* **Evidence:** CC-10 `sustained_load.json`. Small per entry (a string and an int), so this matters only
  for a bot that runs for months, but it never stops growing.
* **Recommended solution:** after the final write in `finish`/`delete_state`, drop the key from
  `_version`, `_written`, `_pending`, `_urgent` and `_tasks`. Keep `_finished` as a bounded set (for
  example the last 1000 ids) to stop late writes.
* **Regression test:** `audit/test_audit_concurrency.py::test_sustained_load_memory_and_bookkeeping_growth`.

### BUG-13: `bot.recent_matches` is never pruned

* **Description:** every finished match stays in memory (the whole `MatchInstance`, including the ball log)
  under its channel id. It is replaced only when the same channel finishes another match.
* **Root cause:** `core/backend/game.py:2385`.
* **Evidence:** CC-10 `sustained_load.json` (`bot.recent_matches: 100` after 100 matches in 100 channels;
  RSS 97.7 → 128.1 MB over the test, about 0.3 MB per match).
* **Recommended solution:** keep it for a limited time (for example 1 hour) or a fixed number of entries,
  and prune it in the existing lobby janitor.
* **Regression test:** extend CC-10 to assert `len(bot.recent_matches)` stays bounded.

### BUG-14: player guide contradicts the code on `+sub`

* **Description:** `docs/PLAYER_GUIDE.md:306` says substitutions are for the "host or that team's
  captain". Line 263 and the code (`core/commands/squad.py`) allow the captain or the bot owner, and a
  host who is not captain is refused.
* **Evidence:** GS-12 `host_sub_permission.json`.
* **Recommended solution:** correct line 306 (and the Word/PDF guides built from it), unless the intended
  rule is the documented one.
* **Regression test:** GS-12 already pins the behaviour.

### BUG-15: "saved after every ball" is not exact

* **Description:** `MAINTAINING.md` and the docs say a match is saved after every ball. `Store` coalesces
  writes to at most one per `min_interval` (1 s), so a hard crash loses up to about 1 s of balls.
  Restores were exact in every test (CC-08: 10 matches restored and finished).
* **Recommended solution:** fix the docs ("saved at least once a second").
* **Regression test:** none needed.

### BUG-16: tests can pick up production credentials

* **Description:** `core/backend/turso/db.py:33` calls `load_dotenv()` at import, which restores the real
  `TURSO_*` values from `.env` after `tests/conftest.py` removed them. Only `DB_BACKEND=sqlite` protects the
  tests.
* **Recommended solution:** load `.env` only in `main.py`. In `conftest.py`, set the variables to empty
  strings rather than deleting them.
* **Regression test:** a test that imports `db.py` and asserts `TURSO_DATABASE_URL` is empty.

### BUG-17: lobby janitor task without a reference

* **Description:** `core/init.py:99` runs `asyncio.create_task(_lobby_janitor(bot))` without keeping the
  task. The event loop holds tasks only weakly, so it can in principle be garbage-collected, and its
  exception is never seen. This breaks the repository's own rule (MAINTAINING §4, "Async").
* **Recommended solution:** `bot.janitor_task = asyncio.create_task(...)` with a done-callback that
  reports errors.

### BUG-18 (suspected): coin transfer is not atomic

* **Description:** `core/economy/profiles.py:116` debits, then credits, in two statements. A crash or
  database error between them loses the coins. Not reproduced.
* **Recommended solution:** `db.batch([debit, credit])`, which is atomic.

### BUG-19: "1 wickets remaining"

* **Description:** the target and follow-on lines say "1 wickets remaining". The text appears in Discord and
  on the website's live card.
* **Root cause:** `core/backend/game.py:299` and `:313` always use "wickets".
* **Evidence:** WS-07, `screenshots/match_live_phone.png`.
* **Recommended solution:** `wicket` when `wkts_left == 1` (and the same for "runs" at line 299).
* **Regression test:** a unit test of the situation text with 1 wicket and 1 run left.

## Optimisation

### OPT-01: each save re-serialises the whole match

* Measured (PF-01 `perf_serialisation.json`): 0.2 ms and 25.7 KB at 0 balls; 1.32 ms and 103.7 KB at
  2700 balls; 2.59 ms and 182 KB at 5400 balls (medians). That is fine today: with coalescing, at most one save per
  second per match. It grows linearly, and every save sends the whole state to Turso.
* Idea: store the ball log in append-only rows, or compress the state. Only worth doing if very long
  matches become common.

### OPT-02: `/api/overview` and `/api/tournament` are slower

* Measured on the local dev server with the fake database (WS-06): p95 309 ms for overview and 260 ms for
  tournament, versus 51 to 55 ms for leaderboard and match (50 parallel requests each). Probably more queries per request. Check the
  number of queries, and cache the overview (it is public).

### OPT-03: per-user command cooldowns

* See `SECURITY_AUDIT_REPORT.md` SEC-10. Add cooldowns to picture and leaderboard commands.
