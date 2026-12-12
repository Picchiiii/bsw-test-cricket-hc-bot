# Bug fix log (version 2.5.1)

One entry per finding fixed after the QA and security audit of 11 December 2026 (`QA_TESTING_REPORT.md`,
`SECURITY_AUDIT_REPORT.md`, `BUG_FIX_PRIORITY.md`). The plan made before the fixes is in
`FIX_IMPLEMENTATION_PLAN.md`. The original reports are unchanged.

"Before" evidence is in `docs/audit_evidence/`. "After" evidence is in `docs/audit_evidence/after_fixes/`,
from the same tests and tools run on the fixed code. Every regression test listed here is in the normal
suite (`tests/test_audit_regressions.py` or `tests/test_website_hardening.py`) unless marked *audit*, and
it runs on every `python -m pytest`.

Gameplay rules were not changed. The website's look was not changed: no HTML, CSS or front-end
JavaScript was edited, apart from the `?v=` version on the asset links that each release updates.

---

## BUG-01 / SEC-05: a match could start twice (High)

* **Problem:** two `+start` (or `+start` and the **Start** button, or a double click) at the same moment
  both passed the checks and created two `Game` engines for one match. The score and the saved scorecard
  could then disagree.
* **Root cause:** check-then-act across an `await`. `run_start` checked `mi.game_started`, then awaited
  `channel.send("Starting match!")` before `Game.start_game()` set the flag.
* **Files:** `core/commands/match.py`, `core/backend/instance.py`.
* **Fix:** `mi.starting` is set synchronously right after the checks, before the first `await`. A second
  start gets "The match is already starting." If the start fails before the game runs (maintenance,
  tournament checks, an exception), the flag is cleared in `finally`, so `+start` works again. The flag is
  in memory only; it is not part of the saved state.
* **Regression tests:** `test_two_starts_at_once_create_one_game` (one "Starting match!", one `Game`
  created, the card adds up to the score), `test_double_click_on_start_button_starts_once`,
  `test_a_failed_start_can_be_retried`. *Audit:* `double_start_race`, `double_click_start_button`,
  `double_start_consequence`.
* **Before → after:** `double_start_race.json`: 2 games → 1 game, second start refused.
* **Verification:** all listed tests pass.

## BUG-02, BUG-03 / SEC-01: `²` in a DM could crash a match or count as AFK (High)

* **Problem:** a pick like `²` passed the digit check, then `int("²")` raised. Sent while the bot waited,
  it counted as no answer (AFK). Sent before the prompt, it crashed the match task.
* **Root cause:** `str.isdigit()` accepts characters (superscripts and the like) that `int()` can't read.
  The same pattern was in 11 files in `core/`.
* **Files:** `core/backend/game.py`, plus `isdigit` → `isdecimal` in `core/commands/diagnostics.py`,
  `live.py`, `match.py`, `owner.py`, `squad.py`, `tournament.py`, `core/config.py`,
  `core/tournament/actions.py`, `images.py`, `logic.py`, `manager.py`.
* **Fix:** a new `_PickWaiter.pick_value()` returns a number only when `str.isdecimal()` is true. That
  accepts exactly what `int()` accepts, and the value must also be 0 to 6. Anything else that looks like a
  pick gets the existing "Only numbers from 0 to 6 count — try again!" answer, and the wait continues.
  Every pick that worked before still works. Real digits from other scripts (`٣`) are read as their value.
* **Regression tests:** `test_superscript_digit_is_refused_and_the_player_can_answer_again`,
  `test_early_superscript_digit_does_not_crash_the_match`, `test_pick_value_accepts_exactly_what_int_can_read`.
  *Audit:* GS-07, GS-08.
* **Before → after:** `superscript_digit_pick.json`: AFK strike → refused, then the real pick counts.
  `early_superscript_reply.json`: crash → no crash.
* **Verification:** pass.

## BUG-04 / SEC-04: a decided toss could be redone (Medium)

* **Problem:** after the toss was decided, either captain (including the one who lost) could run `+toss`
  again and get a new toss. Two `+toss` at once opened two toss prompts.
* **Root cause:** `run_toss` didn't know whether a toss was open or already decided.
* **Files:** `core/commands/match.py`, `core/backend/instance.py`, `core/backend/views/toss_view.py`,
  `core/backend/views/batball_view.py`.
* **Fix:** a `mi.toss_in_progress` flag is set before the first `await` and cleared when the bat/bowl choice
  is made, when a prompt times out, or when sending the prompt fails. A decided toss is refused ("The toss
  is already done: **X** bat first.") while the toss winner is still a captain. What stays as before: a toss
  that timed out can be run again (the bot tells people to do so), and a captain change after the toss
  allows a new toss.
* **Change from the plan:** the plan also allowed the bot owner to redo a decided toss. That would be a new
  ability, so it was not added.
* **Regression tests:** `test_decided_toss_cannot_be_redone_by_a_captain` (including the captain-change
  case), `test_two_tosses_at_once_open_one_prompt`, `test_toss_can_be_run_again_after_it_timed_out`.
  *Audit:* `retoss_after_decision`, `simultaneous_toss`.
* **Verification:** pass.

## BUG-05 / SEC-03: buying twice at once could charge twice (Medium)

* **Problem:** two `+buy` for the same item at the same moment charged the player twice. Two different
  items at once could lose one of them.
* **Root cause:** read-modify-write of coins and inventory across `await`s.
* **Files:** `core/commands/economy.py`.
* **Fix:** one `asyncio.Lock` per user around `+buy`. The locks are kept in a `WeakValueDictionary`, so
  they don't build up. The bot is one process with one event loop, so this is enough.
* **Regression tests:** `test_same_item_bought_twice_at_once_is_charged_once`,
  `test_two_items_bought_at_once_are_both_kept`. *Audit:* `shop_double_buy`, `shop_two_items_at_once`.
* **Verification:** pass.

## BUG-06 / SEC-02: messages could ping @everyone or roles (Medium)

* **Problem:** a team name or text with `@everyone`, `@here` or a role mention was posted as a real ping.
* **Root cause:** no `allowed_mentions` default on the bot, and team names kept `@`.
* **Files:** `core/init.py`, `core/tournament/manager.py`, `core/commands/host.py`,
  `tests/fakediscord/discord/ext/commands/__init__.py`.
* **Fix:** the bot is created with `AllowedMentions(everyone=False, roles=False, users=True,
  replied_user=True)`, so player mentions still work. The two messages that ping a role on purpose
  (tournament announcement and match reminder) pass `ROLE_PINGS` (roles allowed, everyone not).
* **Test change:** the fake `Bot` now accepts and stores `allowed_mentions`, as real discord.py does.
* **Regression tests:** `test_no_message_can_ping_everyone_or_roles_by_default`, `test_team_names_are_stored_clean`.
  *Audit:* `team_name_mention`.
* **Verification:** pass. Also built with the real discord.py 2.7.1 (`after_fixes/runs/real_discord_py_build.txt`):
  the bot's `allowed_mentions` is everyone=False, roles=False, users=True.

## BUG-07: a deleted channel left the match "live" on the website for ever (Medium)

* **Problem:** if a match's channel was deleted while the bot was off, start-up dropped the resume state
  but left the website row `live`. Also, any error from `fetch_channel`, even a network error, was taken
  as "channel gone" and deleted the saved match.
* **Root cause:** `restore_matches` treated every exception the same way and only cleaned
  `ongoing_matches`.
* **Files:** `core/backend/persistence.py`.
* **Fix:** only `NotFound` and `Forbidden` mean the channel is gone. Then one batch deletes the resume
  state and marks the `matches` row `abandoned`, both the column and the JSON snapshot the website reads,
  with a result text. Only rows still `live` are changed. Any other error logs a warning and keeps the saved
  match for the next start.
* **Regression tests:** `test_deleted_channel_closes_the_website_row`,
  `test_network_error_at_start_up_keeps_the_saved_match`. *Audit:* `ghost_live_match`.
* **Verification:** pass.

## BUG-08: saving used a lot of CPU when many matches ran (Medium, performance)

* **Problem:** `Store.flush` waited by sleeping 10 ms in a loop. The writer's 1-second pause could not be
  cut short, so an urgent flush waited up to a second while polling.
* **Root cause:** polling instead of waiting on an event.
* **Files:** `core/backend/persistence.py`.
* **Fix:** the writer sets a per-match "progress" event after each write, and waits on a "wake" event
  (with the same 1-second limit) instead of sleeping. `flush` wakes the writer and waits on the progress
  event, re-checking at most once a second as a safety net. Saves are still coalesced to at most one per
  second per match, and the newest state still wins.
* **Regression test:** `test_flush_waits_without_polling`. It counts only `asyncio.sleep` calls made from
  `Store.flush` itself. Checked against the old code: it fails there ("flush polled with asyncio.sleep
  133320 times") and passes on the new code.
* **Before → after** (same machine and tools):

  | Measure | Before | After |
  |---|---|---|
  | `flush` wait, median / max (`perf_flush_polling.json`) | 174.7 ms / 1010 ms | 5.7 ms / 29.6 ms |
  | cProfile, 10 matches (`perf_cprofile_10_matches.txt`) | 132.8 M calls, 43.4 s, `flush` 18.9 s | 1.55 M calls, 1.61 s, `flush` not in the top 22 |
  | 50 matches at once: play time | 110.4 s | 4.7 s |
  | 50 matches at once: CPU | 129.6 s (about 73 ms per ball) | 23.2 s (about 13 ms per ball) |
  | 1 match: play time | 5.1 s | 0.44 s |
  | Normal test suite | 140.9 s | about 46 s |

  The "poll_iterations" figures in `perf_flush_polling.json` count every `asyncio.sleep` in the process,
  not only those in `flush`, so they are not a measure of polling. The audit report's PF-05 poll counts
  have the same flaw. The cProfile numbers and the regression test above are the reliable evidence.
* **Verification:** pass, measured.

## BUG-09: removing the bot from a server left its matches running (Low)

* **Problem:** when the bot was removed from a server, that server's matches kept their tasks and saved
  state.
* **Files:** `core/init.py`.
* **Fix:** an `on_guild_remove` listener runs the existing `yeet()` (abandon) for every match and lobby
  in that server. Matches in other servers are not touched.
* **Regression test:** `test_matches_of_a_removed_server_are_abandoned_others_go_on`. *Audit:* `bot_removed_mid_match`.
  The test waits until the match is both finished and removed: `abandon()` awaits its messages before
  `yeet()` removes it, and checking right after "finished" failed once.
* **Verification:** pass.

## BUG-10: host substituted out of their own lobby (not a bug, no code change)

* `docs/PLAYER_GUIDE.md` says "The host stays the host" after a substitution. The bot does that.
* **Test change (audit EC-05, `tests/audit/test_audit_edge_cases.py`):** the audit test asserted the
  opposite of the documented rule, so it would fail on correct behaviour. It now checks the documented
  rule: the substitute is in the team, the outgoing player is not, and the host is unchanged. The docstring
  says why it was changed.

## BUG-11: backslashes in stored team names (Low)

* **Problem:** `+ctn A Mumbai_Indians` stored `Mumbai\_Indians`, which then showed on the website and in
  pictures.
* **Root cause:** Markdown escaping was done when storing, not when sending.
* **Files:** `core/commands/host.py`.
* **Fix:** `clean_team_name()` collapses whitespace, removes `` ` * ~ | \ < > @ `` and cuts the name to 32
  characters. Names are stored as typed otherwise.
* **Test change:** `tests/test_commands.py` expected `"Mumbai \\*Mavericks\\*"`, the escaped value that
  was this bug. It now expects `"Mumbai Mavericks"`. The assertion is still an exact match.
* **Regression test:** `test_team_names_are_stored_clean`. *Audit:* `team_name_backslash`.
* **Verification:** pass.

## BUG-12: save-queue bookkeeping grew with every match (Low)

* **Files:** `core/backend/persistence.py`.
* **Fix:** after a match's final write, its per-match entries (`_version`, `_written`, events) are
  dropped. The ids of the last 1000 finished matches (`FINISHED_REMEMBERED`) are kept in an `OrderedDict`,
  so a late save of a finished match is still refused.
* **Regression tests:** `test_store_forgets_finished_matches`, `test_finished_ids_are_bounded`.
* **Test change (audit, `test_sustained_load_memory_and_bookkeeping_growth`):** this test asserted
  `_finished < 100` after 100 matches. That stands in for "doesn't grow for ever", but the fix keeps up to
  1000 ids on purpose. The test now lowers the cap to 30 and asserts it is never exceeded in any wave, which
  is stricter than before. `_version` is still asserted below 100 (it is now 0).
* **Before → after (`sustained_load.json`, 100 matches):** `_version` 100 → 0, `_written` 100 → 0,
  `_finished` 100 → capped.

## BUG-13: finished matches kept in memory for ever (Low)

* **Files:** `core/backend/game.py`, `core/config.py`, `config.toml`.
* **Fix:** new setting `recent_matches_kept` (`[game]`, default 200). The oldest finished match is dropped
  first. Older matches are still found by match id from the database.
* **Regression test:** `test_recent_matches_are_bounded`.

## BUG-14, BUG-15: docs out of step with the code (Low)

* `docs/PLAYER_GUIDE.md`: `+sub` is for "that team's captain or the bot owner", as in the command table
  and the code. The Word and PDF guides are built from `assets/guide.json`, which already said "That team's
  captain", so they did not need rebuilding.
* "Saved after every ball": now says a save is scheduled after every ball and written at most once a
  second per match (`MAINTAINING.md`, `docs/IMPLEMENTATION.md`, `docs/PLAYER_GUIDE.md`, `README.md`).

## BUG-16 / SEC-11: `db.py` loaded `.env` when imported (Low)

* **Files:** `core/backend/turso/db.py`.
* **Fix:** removed `load_dotenv()` there. `main.py`, the only entry point, loads `.env` before any import.
* **Regression test:** `test_importing_the_database_module_does_not_load_dotenv`.

## BUG-17: the lobby janitor task had no reference (Low)

* **Files:** `core/init.py`.
* **Fix:** the task is kept as `bot.janitor_task` and named. A done-callback logs a crash with
  `logger.exception`, which is reported like any other error.
* **Verification:** code review, plus the whole suite (the janitor runs in every test).

## BUG-19: "1 wickets", "1 runs" (Low)

* **Files:** `core/backend/game.py`.
* **Fix:** `_plural()` in the match-situation text (target, lead/trail, wickets left).
* **Regression test:** `test_situation_text_uses_singular_for_one`. The "before" website screenshot shows
  "1 wickets remaining".

## SEC-06: dependency versions (Medium)

* **Files:** `requirements.txt`.
* **Fix:** minimum versions with known security fixes: `aiohttp>=3.14.4`, `python-dotenv>=1.2.2`,
  `httpx>=0.27.0`, `h11>=0.16.0`, `Pillow>=13.0.0`. Nothing was upgraded beyond what the fixes need, and no
  package was added. `aiohttp` and `h11` were already installed as dependencies of `discord.py` and `httpx`.
* **Verification:** a clean virtual environment installed `requirements.txt` (discord.py 2.7.1, aiohttp
  3.14.5, Pillow 13.0.0, h11 0.16.0, httpx 0.29.0, python-dotenv 1.2.4). The real bot object was built
  with it (`runs/real_discord_py_build.txt`). `pip-audit -r requirements.txt`: "No known vulnerabilities
  found" (`runs/pip_audit.txt`).

## SEC-07: the website setup check said too much (Low)

* **Files:** `website/.../api/health.js`.
* **Fix:** each setting shows only `set` or `MISSING`, never part of the database address. The Node
  version is gone. The database write test runs at most once a minute per server instance (cached result).
  It stays public, because it is the documented setup check that must work before login is set up.
* **Regression test:** `tests/test_website_hardening.py`: no part of the database URL, no `node` key,
  `database_writes: ok`, and four calls run the write probe once. The existing `api_check.js` and
  `tournament_check.js` still pass.

## SEC-08: the website could be framed (Low)

* **Files:** `website/.../vercel.json`.
* **Fix:** `X-Frame-Options: DENY` and `Content-Security-Policy: frame-ancestors 'none'; object-src 'none';
  base-uri 'self'`. These can't affect how the page renders. A full `script-src` policy was not added: it
  can't be checked without a Vercel preview.
* **Regression test:** `tests/test_website_hardening.py` reads `vercel.json`.
* **Not verified:** that Vercel sends these headers (no deployment was made).

## SEC-09: the local dev server served every file (Low)

* **Files:** `website/.../dev-server.js` (local testing only, not deployed).
* **Fix:** serves only `index.html` and `assets/`. Any other path gets the page shell. It listens on
  `127.0.0.1` only. `/api/*` still runs the functions as before, so `/api/health.js` is "not found", never
  the source.
* **Regression test:** `tests/test_website_hardening.py`: `/.git/config`, `/.env.example`,
  `/package.json`, `/dev-server.js`, `/test/api_check.js` and a `..%2F` path return the page shell.

## Other test changes

* **GS-07 (audit, `test_unicode_superscript_digit_is_rejected_not_counted_as_afk`):** the test never
  answered again after sending `²`, so it would record AFK even for a correctly refused pick. The player
  now sends a real pick after the refusal, and the test asserts the refusal was sent exactly once. The DM
  listener matches on text only, because the fake Discord gives bot DMs no author.

## Not changed

| Finding | Why |
|---|---|
| BUG-18 coin transfer not atomic | Suspected, not reproduced. No change for unconfirmed findings |
| SEC-10 no command cooldowns | Adding cooldowns is a new feature that changes how players use the bot |
| SEC-13 command text in logs | By design, and can be switched off; documented |
| SEC-S1 to SEC-S4 | Suspected only |
| OPT-01, OPT-02, OPT-03 | No correctness problem. OPT-02 needs measuring against the real Turso first |
| pyflakes warnings (8, e.g. unused imports in `game.py`, `init.py`) | All existed before these fixes, in code not related to them |
