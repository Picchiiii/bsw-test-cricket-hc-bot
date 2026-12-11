# QA testing report

**Project:** BSW Test Cricket (Discord hand-cricket Test-match bot, version 2.5.0, and its website).
**Audit date:** 11 December 2026. **Type:** audit only. No application code, configuration, website
file or existing test was changed. New files are limited to `tests/audit/`, this report and the other
reports in `docs/`, and `docs/audit_evidence/`.

Related reports: `SECURITY_AUDIT_REPORT.md`, `BUG_FIX_PRIORITY.md`,
`CONCURRENCY_AND_STRESS_TEST_REPORT.md`, `RECOMMENDED_FIXES.md`, `TESTING_GUIDE.md`.

## 1. Summary

| | Count |
|---|---|
| Existing test files / tests inspected | 23 files / 144 tests, plus the fake Discord, harness, fake Turso and conftest |
| Existing tests run | 144, **144 passed** before the audit and again at the end (`runs/existing_suite_before.txt`, `runs/existing_suite_after.txt`) |
| New audit test functions | 34 in 5 files (39 test cases, counting the 6 sizes of the simultaneous-match test) |
| New audit test cases run | 39: **24 passed, 15 failed, 0 skipped** (`runs/audit_full_run.txt`). Two tests were then strengthened and re-run:<br>• the 6 simultaneous-match cases now start every match at the same instant and check the peak in play: 6 passed (`runs/audit_simultaneous_matches_run.txt`);<br>• the website test now takes real 390 px phone screenshots: 1 passed (`runs/audit_website_rerun.txt`). |
| Each of the 15 failures | reproduces a confirmed bug (§8). No failure is a test error. |
| Scenarios in the results table (§9) | 63: 38 PASS, 22 FAIL, 1 BLOCKED, 2 NOT TESTED |
| Other measurements | 2 probe scripts (flush polling, cProfile), 2 `pip-audit` runs, a secrets scan of both git histories |
| Confirmed bugs / suspected | 18 / 1 (`BUG_FIX_PRIORITY.md`), plus 3 optimisations |
| Confirmed vulnerabilities / suspected | 13 (0 Critical, 0 High, 6 Medium, 6 Low, 1 Info) / 4 (`SECURITY_AUDIT_REPORT.md`) |

The table is in §9. Most important results:

* **Correctness under load:** 50 matches were all in play at once (300 users, 3 servers) and every one
  finished with correct, isolated scores and database rows. 10 matches were restored after a simulated
  hard crash and all finished.
* **Most serious bugs:**
  * a double start creates two game engines and corrupts the saved player figures (BUG-01);
  * a `²` sent in DMs crashes a match (BUG-02).
* **Website:** no XSS on 18 pages with hostile names, no stuck pages, no console errors, and no 500 errors
  from 30 hostile API requests. The missing CSP header and the public health endpoint are low-severity
  hardening items.

## 2. Architecture (as tested)

* **Bot:** discord.py 2.x, prefix commands (`+`), one process with one asyncio event loop.
  * Each match is a `MatchInstance` (`core/backend/instance.py`) with its own engine task
    (`core/backend/game.py`), keyed by channel in `bot.active_matches`.
  * DM picks are read by `_PickWaiter`.
  * Lobby, toss and start logic: `core/commands/match.py`, `host.py`, `players.py`, `squad.py`, and the
    views in `core/backend/views/`.
* **Persistence:** `core/backend/persistence.py`. `Store` coalesces writes (at most one per second per
  match) to `ongoing_matches` (resume state) and `matches` (public snapshot for the website).
  `restore_matches` rebuilds matches on start-up.
* **Database:** Turso/libSQL over HTTP in production, and SQLite in tests (`core/backend/turso/db.py`).
* **Economy, tournaments, telemetry:** `core/economy/`, `core/tournament/`, `core/backend/telemetry.py`.
* **Website:** a separate git repository. Plain JS single-page app (`assets/*.js`), 11 Vercel functions
  (`api/*.js`) reading the same database, Discord OAuth for owners and admins, and the `web_tasks` queue
  that the bot re-checks and runs.

## 3. Environment

| Item | Value |
|---|---|
| OS | Windows 11 Home (developer laptop) |
| Python | 3.12.5. Tests ran in a fresh virtual environment with pytest 9.2.0, Pillow 13.0.0, httpx 0.29, psutil 7.2.2, pip-audit. |
| Node | system Node (for `dev-server.js` and the website tests) |
| Browser | Google Chrome, headless (`--headless=new`) |
| Discord | `tests/fakediscord` only. No real Discord server, token or user was used. |
| Database | SQLite files in temporary folders, and the repository's fake Turso (Hrana) server on 127.0.0.1. The production Turso database was never contacted. |
| Secrets | `.env` was not read into any output. Tests run with `DB_BACKEND=sqlite` and empty webhook URLs. |

## 4. Existing tests inspected

* **Suite:** 23 files, 144 tests. They cover the engine, rules, lifecycle, persistence and restart,
  multiplayer mode, substitutes and CPU players, economy, tournaments and rankings, telemetry, the website
  API (through Node scripts against the fake Turso), help-guide consistency, Discord UI safety and one
  stress test.
* **Quality:** good. They wait for conditions instead of sleeping, check scorecard consistency, and test
  restore after restart.
* **Gaps found:**
  * there are no concurrency tests of the same action twice (start, toss, buy);
  * there are no tests of unusual DM input;
  * no test checks `allowed_mentions`;
  * no browser rendering test of the website;
  * no test that restarts with many matches;
  * the only load test is a small one (`test_stress.py`).
* **Fake Discord limits** (details in `TESTING_GUIDE.md` §4): no prefix parsing or converters;
  `View.interaction_check` is never called; listeners run synchronously inside `send()` (which hides
  ordering races); and no rate limits, `allowed_mentions` handling, interaction expiry, channel
  permissions or gateway events. **A passing fake-Discord test is not proof that something works on real
  Discord.** One audit test (GS-08) had to deliver a DM with `loop.call_soon` to reproduce the real event
  order.

## 5. New tests and methodology

All new tests are in `tests/audit/` and run only with `BSW_AUDIT=1` (they include deliberately failing bug
reproductions). Each saves its measurements to a JSON evidence file.

| File | Cases | Approach |
|---|---|---|
| `test_audit_gameplay_security.py` | 15 | Scripted balls with exact expected totals; boundary cases of the fifth-dot, follow-on, tie and margin rules; 30 full random matches checked for consistency; double actions fired together with `asyncio.gather`; hostile DM replies; spying on `send` arguments |
| `test_audit_edge_cases.py` | 6 | Simulated restarts with changed Discord state (deleted channel, departed member), guild removal, all players AFK with closed DMs |
| `test_audit_concurrency.py` | 13 | 1, 2, 5, 10, 25 and 50 matches started at the same moment with a sampler of matches in play; crash and cancel containment; restart with 10 live matches; races; 100-match sustained run |
| `test_audit_performance.py` | 4 | Save cost versus match length, HTTP requests per ball on the fake Turso, command latency on a 2700-ball match, picture-command spam with event-loop lag sampling |
| `test_audit_website.py` | 1 | Real bot writes hostile data to the fake Turso; `dev-server.js`; headless Chrome on 18 routes; screenshots; hostile and parallel HTTP requests; header check |
| `tools/flush_probe.py`, `tools/profile_matches.py` | n/a | Instrumented measurement of `Store.flush`, and a cProfile of 10 matches |

Rules followed:

* bugs are shown by a failing assertion plus evidence, never by reading code alone (code-only findings are
  marked "code reading" or "suspected");
* timings come from the runs, and the environment is stated with them.

## 6. Results by area

### 6.1 Functional and gameplay

* **Exact scoring** (GS-13): bat `[4,6,3,3,0,5,2]` against bowl `[1,2,0,2,1,5,1]` gives exactly 16 runs,
  1 wicket, 1 extra and 6 legal balls, matching the rules in `PLAYER_GUIDE.md`.
* **Rules:** the fifth-dot rule and the follow-on boundary (GS-14), and ties and win margins (GS-15), are
  exact.
* **Random matches** (GS-16): 30 complete matches with random seeds and strategies. Every innings card
  adds up, and there are no exceptions.
* **Input handling:** junk DM replies (`7`, `-1`, `3.5`, `four`, a 20-digit number) are refused (GS-09).
  Unicode digits such as `²` are not refused: they are counted as an AFK miss (GS-07) or crash the match
  (GS-08): BUG-02, BUG-03.
* **Lobby, toss and start:**
  * double start: BUG-01;
  * redoing the toss: BUG-04;
  * a host substituted out keeps hosting: BUG-10;
  * names are stored with backslashes: BUG-11;
  * `@everyone` in team names: BUG-06.
* **Permissions:** players of one match cannot control another through 10 commands and 3 buttons
  (GS-11). A host who is not captain is refused `+sub`, as the code intends, but the player guide says
  otherwise (BUG-14).

### 6.2 Multi-user and multi-match

See `CONCURRENCY_AND_STRESS_TEST_REPORT.md`:

* up to 50 truly simultaneous matches (300 users, 3 servers) with zero isolation problems;
* containment: one match abandoned and one crashed, while the others are unaffected;
* restart with 10 live matches;
* races: start, toss and shop fail; daily, give and join pass.

### 6.3 Website and API

* **XSS:** player, team, channel and server names containing `<img src=x id=xss…>` were stored by the real
  bot and rendered on 18 routes in Chrome. No injected element was found on any page, and payloads show as
  text (WS-01).
* **Page health:** no route stayed on "Loading", and no console error appeared. Only the deliberately
  missing match and missing player routes show their error box (WS-03).
* **Screenshots** (WS-02), in `docs/audit_evidence/screenshots/`: home, match (live), match (finished),
  player, leaderboard and tournament, each at 1280 px (desktop) and 390 px (phone). I looked at all 12.
  Every page fits the phone width; the wide leaderboard table scrolls inside its own box.
  * Headless Chrome never makes its viewport narrower than 500 px (measured), so the phone shots load the
    page in a 390 px iframe, which gives a real 390 px viewport.
  * One text bug is visible on the live scoreboard: "1 wickets remaining" (BUG-19).
* **API** (WS-04): 30 hostile requests:
  * SQL fragments, 10 000-character ids, huge page numbers and bad sort keys gave 404 or whitelisted
    results; none returned 500;
  * `manage` without login gives 401, a cross-origin POST gives 401, and GET logout gives 405;
  * path traversal (`/..%2F..%2Fconfig.toml`) returns the page shell, not the file;
  * `/api/health` is public and shows configuration details (SEC-07);
  * the dev server serves `/.git/config` and `/.env.example` (SEC-09).
* **Headers** (WS-05): `vercel.json` sets only Cache-Control, X-Content-Type-Options and Referrer-Policy.
  There is no CSP and no frame protection (SEC-08).
* **Parallel load** (WS-06): 50 parallel requests per endpoint on the local dev server with the fake
  database, 0 errors. p95: overview 309 ms, tournament 260 ms, match 55 ms, leaderboard 51 ms (OPT-02).
  These are not Vercel or Turso numbers.

### 6.4 Database

* After every multi-match run, each match has exactly one `completed` row with its own players, and every
  profile counted exactly one match (CC-01).
* Restore after a crash is exact (CC-08, EC-02). Two exceptions:
  * a channel deleted during downtime leaves a ghost `live` row (EC-01, BUG-07);
  * a double start corrupts the snapshot (CC-07).
* Writes are coalesced to once per second, not once per ball as the docs say (BUG-15).
* SQL injection: all website queries are parameterised, and every bot f-string SQL builds only from
  constants or whitelists (`SECURITY_AUDIT_REPORT.md` §4).

### 6.5 Edge cases

* **Passed:**
  * a player who left the server during downtime: the match restores and finishes, with that team one
    player short (EC-02);
  * every player AFK with closed DMs: the match still finishes (EC-06).
* **Failed:**
  * deleted channel (EC-01);
  * bot removed from the server (EC-03);
  * markdown in names (EC-04);
  * host substituted out (EC-05).

### 6.6 Performance

* **Save cost** (PF-01): 0.2 ms and 25.7 KB per save at 0 balls, 1.32 ms and 103.7 KB at 2700 balls (the
  longest match the config allows), and 2.59 ms and 182 KB at 5400 balls.
* **Database traffic** (PF-02): 0.56 HTTP requests per ball on the fake Turso (27 for a 48-ball match).
* **Commands on a 2700-ball match** (PF-03): median latency is under 4 ms for all 10 commands tried. The
  slowest is `po` at 3.82 ms; `timeline` takes 0.95 ms.
* **Picture spam** (PF-04): 30 picture commands at once finished in 0.48 s. Ready work waited at most
  3.6 ms during the spam.
* **`Store.flush` busy-wait** (PF-05, PF-06): 12 000 to 17 500 polls per second while waiting, waits up
  to about 1 s, and about 44% of profiled time in a 10-match run (BUG-08). This is the main reason CPU per
  ball grows with the number of matches (`CONCURRENCY_AND_STRESS_TEST_REPORT.md` §2).
* **Memory:** RSS grows about 0.3 MB per finished match. Part of this is the unpruned dictionaries
  (BUG-12, BUG-13); the rest is not attributed.

## 7. Final summary

The game engine is correct and robust. Scoring, rules, isolation between matches and restore after a crash
all held up, including 50 simultaneous matches.

The defects are all at the edges:

* actions that are not guarded against being done twice at once (start, toss, buy);
* one input-parsing bug that lets any player crash a match;
* missing mention filtering;
* clean-up on unusual events (deleted channel, removed bot);
* one performance problem in `Store.flush`.

The website is safe against the injection attacks tried. It needs only header and health-endpoint
hardening. Fixes are ordered in `RECOMMENDED_FIXES.md`.

## 8. Failed audit tests (each one is a confirmed bug)

| Test | Bug |
|---|---|
| `test_double_start_race_creates_one_game` | BUG-01 |
| `test_double_start_consequence_live_scorecard_and_saved_state` | BUG-01 |
| `test_double_click_on_lobby_start_button_starts_once` | BUG-01 |
| `test_early_superscript_digit_reply_does_not_crash_the_match` | BUG-02 |
| `test_unicode_superscript_digit_is_rejected_not_counted_as_afk` | BUG-03 |
| `test_toss_cannot_be_rerun_by_the_captain_who_lost_it` | BUG-04 |
| `test_simultaneous_toss_requests_give_one_toss` | BUG-04 |
| `test_shop_buy_race_charges_once` | BUG-05 |
| `test_shop_two_different_items_at_once_both_kept` | BUG-05 |
| `test_team_name_cannot_ping_everyone` | BUG-06 |
| `test_match_channel_deleted_during_downtime_leaves_no_ghost_live_match` | BUG-07 |
| `test_bot_removed_from_server_mid_match` | BUG-09 |
| `test_host_can_be_substituted_out_of_their_own_lobby` | BUG-10 |
| `test_team_names_are_stored_with_markdown_backslashes` | BUG-11 |
| `test_sustained_load_memory_and_bookkeeping_growth` | BUG-12 |

## 9. Results table

Evidence paths are relative to `docs/audit_evidence/`. "Run log" means `runs/audit_full_run.txt`.

### Existing suite

| Test ID | Scenario | Expected Result | Actual Result | Status | Evidence |
|---|---|---|---|---|---|
| EX-01 | Existing suite before the audit | All pass | 144 passed in 140.9 s | PASS | `runs/existing_suite_before.txt` |
| EX-02 | Existing suite after the audit (nothing in the app changed) | All pass | 144 passed in 140.9 s | PASS | `runs/existing_suite_after.txt` |

### Gameplay and security (`test_audit_gameplay_security.py`)

| Test ID | Scenario | Expected Result | Actual Result | Status | Evidence |
|---|---|---|---|---|---|
| GS-01 | Host double-clicks the lobby **Start** button | One "Starting match!", one game | 2 "Starting match!" | FAIL | `double_click_start_button.json` |
| GS-02 | Losing captain runs `+toss` after the toss was decided | Refused | New toss started, result cleared | FAIL | `retoss_after_decision.json` |
| GS-03 | Same shop item bought twice at the same moment | Charged once | Charged twice (1000 for a 500 item) | FAIL | `shop_double_buy.json` |
| GS-04 | Two different items bought at the same moment | Both paid, both kept | Both paid, `rookie` lost | FAIL | `shop_two_items_at_once.json` |
| GS-05 | Two `+daily` claims at the same moment | Paid once | Paid once | PASS | Run log |
| GS-06 | `+give` more than the balance, twice at once; negative amount | Refused, no overdraft | Refused, no overdraft | PASS | Run log |
| GS-07 | Batter answers `²` while the bot waits | Refused like `7`, no AFK strike | Counted as a missed ball (1 AFK strike) | FAIL | `superscript_digit_pick.json` |
| GS-08 | Batter answers `²` just before the wait starts | Refused, match continues | Match loop crashed, match paused with "error" | FAIL | `early_superscript_reply.json` |
| GS-09 | DM answers `7`, `-1`, `3.5`, `four`, a 20-digit number | All refused, then a real pick counts | As expected | PASS | Run log |
| GS-10 | `+ctn A @everyone` | No mass mention possible | Echoed "**@everyone**" with no `allowed_mentions`; bot has no default | FAIL | `team_name_mention.json` |
| GS-11 | Players of match X use 10 commands and 3 buttons on match Y | All refused | All refused | PASS | Run log |
| GS-12 | Host who is not captain uses `+sub` | Matches docs and code | Refused (code is consistent with guide line 263; line 306 is wrong) | PASS | `host_sub_permission.json` |
| GS-13 | Scripted over: bat 4,6,3,3,0,5,2 against bowl 1,2,0,2,1,5,1 | 16 runs, 1 wkt, 1 extra, 6 legal balls | Exactly that | PASS | Run log |
| GS-14 | Fifth-dot rule and follow-on at the boundary | Per `PLAYER_GUIDE.md` | As specified | PASS | Run log |
| GS-15 | Tie, win by runs, win by wickets, innings win margins | Exact margins | Exact | PASS | Run log |
| GS-16 | 30 full random matches | All finish, cards consistent | All 30 consistent | PASS | Run log |

### Edge cases (`test_audit_edge_cases.py`)

| Test ID | Scenario | Expected Result | Actual Result | Status | Evidence |
|---|---|---|---|---|---|
| EC-01 | Match channel deleted while the bot is offline, then restart | Match dropped and website row closed | Dropped, but row stays `live` forever | FAIL | `ghost_live_match.json` |
| EC-02 | Player who had batted left the server during downtime | Restores and finishes, no crash | Finished, no crash, teams 2 and 3 | PASS | `restore_missing_member.json` |
| EC-03 | Bot removed from the server mid-match | Matches in that server stopped | Match keeps running | FAIL | `bot_removed_mid_match.json` |
| EC-04 | `+ctn A Mumbai_Indians` | Stored as typed | Stored as `Mumbai\_Indians` | FAIL | `team_name_backslash.json` |
| EC-05 | Host substitutes themself out of their lobby | Loses host role, or is still "busy" | Keeps host powers; hosts 2 lobbies | FAIL | `host_subbed_out.json` |
| EC-06 | All players AFK, one team with DMs closed | Match ends by AFK rules, no hang | Finished, cards consistent | PASS | Run log |

### Concurrency (`test_audit_concurrency.py`)

| Test ID | Scenario | Expected Result | Actual Result | Status | Evidence |
|---|---|---|---|---|---|
| CC-01a | 1 match | Finishes, correct, isolated | 36 balls, 0 problems | PASS | `concurrency_1_matches.json` |
| CC-01b | 2 simultaneous matches, 2 servers | Same | Peak 2 in play, 75 balls, 0 problems | PASS | `concurrency_2_matches.json` |
| CC-01c | 5 simultaneous matches | Same | Peak 5, 169 balls, 0 problems | PASS | `concurrency_5_matches.json` |
| CC-01d | 10 simultaneous matches, 3 servers | Same | Peak 10, 380 balls, 0 problems | PASS | `concurrency_10_matches.json` |
| CC-01e | 25 simultaneous matches, 150 users | Same | Peak 25, 844 balls, 0 problems | PASS | `concurrency_25_matches.json` |
| CC-01f | 50 simultaneous matches, 300 users | Same | Peak 50 (all 50 in play for 65 s), 1782 balls, 0 problems | PASS | `concurrency_50_matches.json` |
| CC-02 | One match abandoned mid-over among 6 | Others unaffected, row `abandoned` | As expected | PASS | Run log |
| CC-03 | One match's engine raises mid-ball | Only that match pauses; it can be resumed | As expected; resumed and finished | PASS | Run log |
| CC-04 | Same user joins two lobbies at the same moment | In exactly one | In exactly one | PASS | Run log |
| CC-05 | Matches in 3 servers at once | No cross-server leakage | None found | PASS | `concurrency_10/25/50_matches.json` |
| CC-06 | Two `+start` at the same moment | One game | 2 games, `mi.game` not the running one | FAIL | `double_start_race.json` |
| CC-07 | Consequence of a double start | Live card and saved state correct | Card rows sum 0 for score 12; saved runs 0 | FAIL | `double_start_consequence.json` |
| CC-08 | Hard stop with 10 live matches, restart, resume all | 10 restored and finished, no leftovers | As expected | PASS | Run log |
| CC-09 | Two `+toss` at the same moment | One toss prompt | 2 prompts | FAIL | `simultaneous_toss.json` |
| CC-10 | 100 matches in 4 waves on one bot | Bookkeeping returns to a baseline | Grows by 1 per match (100 after 100) | FAIL | `sustained_load.json` |

### Performance (`test_audit_performance.py` and `tools/`)

| Test ID | Scenario | Expected Result | Actual Result | Status | Evidence |
|---|---|---|---|---|---|
| PF-01 | Save cost at 0 to 5400 balls | Measured; under 5 ms | 0.2 to 2.59 ms median; 25.7 to 182 KB | PASS | `perf_serialisation.json` |
| PF-02 | Database HTTP requests per ball (fake Turso) | Measured; under 1 per ball | 0.56 per ball | PASS | `perf_turso_requests.json` |
| PF-03 | 10 info commands on a 2700-ball match | Measured; under 50 ms | All medians under 4 ms | PASS | `perf_command_latency_long_match.json` |
| PF-04 | 30 picture commands at once | All answered; loop stays responsive | 0.48 s; queue wait max 3.6 ms | PASS | `perf_image_spam.json` |
| PF-05 | How `Store.flush` waits | Event-driven wait | Busy-poll, 12k to 17k polls/s, waits up to about 1 s | FAIL (BUG-08) | `perf_flush_polling.json` |
| PF-06 | cProfile of 10 matches | No single hotspot above 20% | `flush` about 44% of profiled time | FAIL (BUG-08) | `perf_cprofile_10_matches.txt` |

PF-05 and PF-06 are probe scripts, not pytest cases. They are not counted in the 39 test cases.

### Website and API (`test_audit_website.py`)

| Test ID | Scenario | Expected Result | Actual Result | Status | Evidence |
|---|---|---|---|---|---|
| WS-01 | 18 routes rendered with hostile names | No injected element | 0 on all 18 | PASS | `website_audit.json` (pages) |
| WS-02 | Screenshots: desktop (1280 px) and phone (390 px), 6 pages | Readable, no horizontal overflow | 12 screenshots; all fit (the leaderboard table scrolls inside its own box) | PASS | `screenshots/*.png` |
| WS-07 | Live-match text on the scoreboard | Correct English | "1 wickets remaining" (wrong plural, from the bot) | FAIL (BUG-19) | `screenshots/match_live_phone.png` |
| WS-03 | Console errors and stuck loading | None | None; error box only on the 2 "missing" routes | PASS | `website_audit.json` |
| WS-04a | SQL-like and oversized inputs to match, player, search, matches, tournament | 4xx or safe results, never 500 | 404 or whitelisted 200; no 500 | PASS | `website_audit.json` (api) |
| WS-04b | Unknown API, path traversal | 404 or page shell | 404; page shell | PASS | `website_audit.json` |
| WS-04c | `manage` without login, cross-origin POST, GET logout | 401, 401, 405 | 401, 401, 405 | PASS | `website_audit.json` |
| WS-04d | Public `/api/health` | No configuration details | Env-var names, database host prefix, Node version, table counts; runs a DELETE | FAIL (SEC-07) | `website_audit.json` |
| WS-04e | Dev server: `/.git/config`, `/.env.example` | Not served | Both served (local dev only) | FAIL (SEC-09) | `website_audit.json` |
| WS-05 | Security headers in `vercel.json` | CSP and frame protection | Neither present | FAIL (SEC-08) | `website_audit.json` |
| WS-06 | 50 parallel requests × 4 endpoints | 0 errors | 0 errors; p95 51 to 309 ms (local) | PASS | `website_audit.json` (load) |

WS-04d, WS-04e, WS-05 and WS-07 are findings recorded by the single website test, which itself passed. Its
assertions cover XSS, errors and crashes, not hardening. They are counted as FAIL scenarios here, not as
failed test cases.

### Security checks outside pytest

| Test ID | Scenario | Expected Result | Actual Result | Status | Evidence |
|---|---|---|---|---|---|
| SC-01 | Secrets in either git history | None | Only the `.env.example` placeholder | PASS | `SECURITY_AUDIT_REPORT.md` §4 |
| SC-02 | `pip-audit` of `requirements.txt` (fresh install) | 0 known vulnerabilities | 0 | PASS | `pip_audit_requirements.json` |
| SC-03 | `pip-audit` of the installed global Python | 0 | aiohttp 85, Pillow 67, h11 2, python-dotenv 2 | FAIL (SEC-06) | `pip_audit_installed.json` |
| SC-04 | f-string SQL in the bot uses only whitelisted parts | Yes | Yes (all 9 places) | PASS | Code reading |

### Blocked and not tested

| Test ID | Scenario | Expected Result | Actual Result | Status | Evidence |
|---|---|---|---|---|---|
| BL-01 | `View.interaction_check` on real button presses | Checked before callbacks | Fake Discord never calls it; testing it needs a fake-Discord change or real Discord | BLOCKED | `TESTING_GUIDE.md` §4 |
| NT-01 | Real Discord: rate limits, real mention pings, interaction expiry, reconnects | n/a | No test bot token or test server was used (out of scope: no real Discord) | NOT TESTED | n/a |
| NT-02 | Production Vercel, Turso latency, Discord OAuth login, Linux host | n/a | Only local stand-ins were used | NOT TESTED | n/a |

Scenario totals: 63 rows, of which 38 PASS, 22 FAIL, 1 BLOCKED and 2 NOT TESTED. Some scenarios share
one pytest case, and some rows are probes or manual checks, so these counts differ from the 39 test
cases. The 22 FAIL rows are: the 15 failing test cases, plus 7
findings recorded by passing tests, probes or checks (PF-05, PF-06, WS-04d, WS-04e, WS-05, WS-07, SC-03).
