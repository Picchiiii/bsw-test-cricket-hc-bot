# Recommended fixes: roadmap

The order in which to fix what the December 2026 audit found, with what to change and how to know each
fix works. IDs refer to `BUG_FIX_PRIORITY.md` (BUG-, OPT-) and `SECURITY_AUDIT_REPORT.md` (SEC-).
Nothing here has been applied: the audit did not change any application code.

Each step follows MAINTAINING.md:

* make the audit test pass;
* move it into the normal suite;
* run all tests;
* update `CHANGELOG.md` and the version (patch for these fixes).

## Step 1: fix first (small changes, biggest risk)

| # | Fix | Change | Verified when |
|---|---|---|---|
| 1.1 | BUG-01 / SEC-05: double start | In `run_start` (`core/commands/match.py`), set a `starting` flag on `mi` **before the first `await`**. Return early if it is already set, and clear it if the start fails. | CC-06, CC-07 and GS-01 pass: one "Starting match!", one `Game`, the website batting rows add up to the score, and saved batter runs match the score. |
| 1.2 | BUG-02, BUG-03 / SEC-01: Unicode digits | Add `parse_pick(text)` in `core/backend/game.py` that accepts only ASCII digits. Use it at lines 2411, 2421 and 2433. | GS-07 and GS-08 pass: `²` is refused like `7`, there is no AFK strike and no crash. GS-09 still passes. |
| 1.3 | BUG-06 / SEC-02: mass mentions | `create_bot` (`core/init.py`): `allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True, replied_user=False)`. Strip `@ < >` from team names in `+ctn`. | GS-10 passes. On a **test server**, `+ctn A @everyone` with a bot that has Mention Everyone pings nobody. |
| 1.4 | SEC-06: dependencies | Upgrade the environment the bot runs in (`pip install -U -r requirements.txt`). Raise the floors to `aiohttp>=3.14.4`, `Pillow>=13.0.0`, `python-dotenv>=1.2.2`, `h11>=0.16.0`, or add a lock file. | `pip-audit` on the bot's real environment reports 0 known vulnerabilities, and all tests pass on the upgraded versions. |

## Step 2: game and economy integrity

| # | Fix | Change | Verified when |
|---|---|---|---|
| 2.1 | BUG-04 / SEC-04: toss redo | `run_toss`: refuse when `mi.toss_winner` is set or a toss prompt is open. Set `mi.toss_open` before the first `await`. Optionally allow `toss reset` for the host or owner. | GS-02 and CC-09 pass. The existing toss tests still pass. |
| 2.2 | BUG-05 / SEC-03: shop race | Add a per-user `asyncio.Lock` around `buy`, or make it one conditional SQL update that charges and appends only if the item is absent. | GS-03: 500 coins charged once. GS-04: both items in the inventory. |
| 2.3 | BUG-07: ghost live match | `restore_matches`: when the channel is truly gone (`NotFound`/`Forbidden`), mark the `matches` row `abandoned` in the same batch that deletes `ongoing_matches`. On other errors, keep the saved state and try again later. | EC-01 passes. A network error during start-up no longer deletes a saved match (new test: make `fetch_channel` raise `ConnectionError`). |
| 2.4 | BUG-08: flush busy-wait | Replace the polling in `Store.flush` with an `asyncio.Event` per match that `_writer` sets. Let an urgent flush wake the writer's 1-second sleep. | PF-05 shows no polling loop, and `flush` returns in about one database round trip. All persistence tests pass. Re-run CC-01: CPU per ball should drop (today about 44% of profiled CPU was in this loop). |

## Step 3: robustness and tidy-up

| # | Fix | Change | Verified when |
|---|---|---|---|
| 3.1 | BUG-09 | Listen to `on_guild_remove` and abandon or close every match and lobby in that guild, marking the website rows. | EC-03 passes. |
| 3.2 | BUG-10 / SEC-12 | Decide the host rule. Then count hosts and bench players in `player_busy_elsewhere`, or hand hosting to the incoming player. | EC-05 passes. |
| 3.3 | BUG-11 | Store the cleaned team name, and escape it only when sending to Discord. | EC-04 passes. The website and images show `Mumbai_Indians`. |
| 3.4 | BUG-12, BUG-13 | Drop `Store` keys after the final write. Prune `recent_matches` by age in the lobby janitor. | CC-10 passes: bookkeeping stays below 100 after 100 matches, and `recent_matches` stays bounded. |
| 3.5 | BUG-16 / SEC-11 | Move `load_dotenv()` to `main.py`. | A new test confirms that importing `core.backend.turso.db` leaves `TURSO_DATABASE_URL` empty under the test config. |
| 3.6 | BUG-17 | Keep a reference to the janitor task, with a done-callback that reports errors. | Code review, and the test suite passes. |
| 3.7 | BUG-18 / SEC-S1 | Run `transfer` as `db.batch([debit, credit])`. | A new test: make the credit fail and check that the debit is rolled back. |
| 3.8 | BUG-14, BUG-15, BUG-19 | Fix `PLAYER_GUIDE.md:306` (and rebuild the Word/PDF guides) and the "saved after every ball" wording. Use "1 wicket" / "1 run" in `game.py:299` and `:313`. | Docs review, and a unit test of the situation text. |

## Step 4: website hardening

All of these are in the website repository. Check its `git status` first: it has the owner's own
uncommitted work.

| # | Fix | Change | Verified when |
|---|---|---|---|
| 4.1 | SEC-07 | `/api/health`: show configuration detail only to owners. Move the `web_sessions` clean-up out of the request path. | Without login, the response has no environment-variable names, database host or Node version. `test/api_check.js` is updated. |
| 4.2 | SEC-08 | Add `Content-Security-Policy` (with `frame-ancestors 'none'`) and `X-Frame-Options: DENY` to `vercel.json`. | Every page still loads in the browser with no CSP errors in the console. The WS-01 checks still pass. |
| 4.3 | SEC-09 | `dev-server.js`: refuse paths that start with `.`, serve only site files, and bind to `127.0.0.1`. | `GET /.git/config` gives 404. |
| 4.4 | SEC-S2 | Require an `Origin` header (or `Sec-Fetch-Site: same-origin`) on POSTs. | A POST without `Origin` gives 403. Normal manage actions still work. |
| 4.5 | OPT-02 | Count the queries in `/api/overview` and `/api/tournament`, then merge or cache them. | WS-06 p95 is close to the other endpoints. |

## Step 5: abuse limits and testing gaps

| # | Fix | Change | Verified when |
|---|---|---|---|
| 5.1 | SEC-10 / OPT-03 | Add per-user cooldowns (config values) to picture, leaderboard and profile commands. | A new test: a second call within the cooldown is refused with a friendly message. |
| 5.2 | Fake Discord gaps | Make the fake `send()` record `allowed_mentions`. Call `View.interaction_check` before button callbacks. Optionally deliver listener events with `call_soon`, as real Discord does. | Existing tests still pass. Races like BUG-02's early reply are caught without special tricks. |
| 5.3 | Real-Discord smoke test | Before each release, play one short match on a private test server with a test bot token: create, join, toss, start, a few balls, pause and resume, restart the bot, and finish. | A checklist in `MAINTAINING.md` §8. |
| 5.4 | CI | Run the normal suite and `pip-audit -r requirements.txt` on every push. Run `BSW_AUDIT=1` weekly. | The CI badge is green, and audit results are kept as artifacts. |

## Not recommended now

* **Multiple processes or shards.** One event loop handled 50 simultaneous matches (300 players) with
  event-loop queue delays under 5 ms in the audit (see `CONCURRENCY_AND_STRESS_TEST_REPORT.md`). The
  limits that matter in production are Discord's rate limits and Turso latency, which were not measured.
* **Rewriting persistence.** OPT-01's cost (2.59 ms median per save for a 5400-ball match) is small with the
  1-second coalescing.
