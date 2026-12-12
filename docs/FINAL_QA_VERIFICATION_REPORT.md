# Final QA verification report (version 2.5.1)

Date: 12 December 2026. Machine: Windows 11, Python 3.12.5, Node on PATH, headless Chrome.
This report covers the fixes made after the audit of 11 December 2026. The audit reports
(`QA_TESTING_REPORT.md`, `SECURITY_AUDIT_REPORT.md`, `BUG_FIX_PRIORITY.md`,
`CONCURRENCY_AND_STRESS_TEST_REPORT.md`, `RECOMMENDED_FIXES.md`) are kept as they were. Details of each fix
are in `BUG_FIX_LOG.md`.

**Final status: every confirmed finding is fixed and covered by a test, and both test suites pass.** Not
tested: real Discord, a Vercel deployment and the real Turso database (see "Not tested" below).

## 1. Original findings and what happened to them

| Finding | Severity | Result |
|---|---|---|
| BUG-01 / SEC-05 double start | High | Fixed |
| BUG-02, BUG-03 / SEC-01 `²` in DM picks | High | Fixed |
| BUG-04 / SEC-04 toss redo, toss race | Medium | Fixed (re-toss after a timeout or a captain change still works, as documented) |
| BUG-05 / SEC-03 shop race | Medium | Fixed |
| BUG-06 / SEC-02 `@everyone` and role pings | Medium | Fixed (intended tournament role pings kept) |
| BUG-07 ghost "live" match; network error deleted a saved match | Medium | Fixed |
| BUG-08 `flush` busy-wait | Medium | Fixed, measured |
| SEC-06 dependency floors | Medium | Fixed |
| BUG-09 bot removed from a server | Low | Fixed |
| BUG-10 host substituted out | — | Not a bug (documented rule). Audit test corrected |
| BUG-11 backslashes in team names | Low | Fixed |
| BUG-12 store bookkeeping growth | Low | Fixed |
| BUG-13 `recent_matches` growth | Low | Fixed (new setting `recent_matches_kept`) |
| BUG-14, BUG-15 docs | Low | Fixed |
| BUG-16 / SEC-11 `load_dotenv` on import | Low | Fixed |
| BUG-17 janitor task reference | Low | Fixed |
| BUG-19 "1 wickets" | Low | Fixed |
| SEC-07 `/api/health` | Low | Fixed |
| SEC-08 framing headers | Low | Fixed in `vercel.json` (not checked on Vercel) |
| SEC-09 dev server serves every file | Low | Fixed |
| BUG-18, SEC-10, SEC-13, SEC-S1–S4, OPT-01–03 | — | Not changed (see §8) |

## 2. Tests

| Suite | Before the fixes (2.5.0) | After the fixes (2.5.1) |
|---|---|---|
| Normal suite (`cd tests && python -m pytest -q`) | 144 passed, 140.9 s | **167 passed**, 58–59 s (two full runs on the final code, after the test fix below) |
| of which new: `test_audit_regressions.py` | — | 22 passed |
| of which new: `test_website_hardening.py` | — | 1 passed |
| Audit suite (`BSW_AUDIT=1 python -m pytest audit/`) | 24 passed, 15 failed (the reproduced bugs), 532.6 s | **39 passed**, 87.8 s |
| `pip-audit -r requirements.txt` | 0 known vulnerabilities for a fresh resolve; floors allowed vulnerable versions | No known vulnerabilities; floors raised |
| Real discord.py 2.7.1: clean install of `requirements.txt`, then build the bot (no login) | not run | Built; `allowed_mentions` everyone=False, roles=False, users=True |
| `python -m compileall -q core` | — | OK |
| `node --check` on `api/health.js`, `dev-server.js`; `vercel.json` parses | — | OK |
| Linter / type checker | none set up in the project | `pyflakes` run from a scratch environment on every changed file: 8 warnings, all already in the code before the fixes, none in changed lines. Not fixed (unrelated code) |

Logs: `docs/audit_evidence/after_fixes/runs/` (`normal_suite.txt`, `audit_suite.txt`, `pip_audit.txt`,
`real_discord_py_build.txt`).

**Tests changed, not only added** (each change is explained in `BUG_FIX_LOG.md`; none was removed or
loosened):

* `tests/test_commands.py`: expected the escaped team name that was BUG-11. Now expects the clean name,
  still an exact match.
* Audit EC-05: checked the opposite of the documented host rule. Now checks the documented rule.
* Audit GS-07: never answered after the refusal, so it couldn't tell a refusal from AFK. Now answers
  again, and asserts exactly one refusal.
* Audit sustained-load test: `_finished < 100` replaced by a lowered cap (30) that must hold in every wave.
  This is stricter.
* The fake Discord `Bot` accepts `allowed_mentions`, as discord.py does.

One new test was flaky in an early final run: `test_matches_of_a_removed_server_are_abandoned_others_go_on`
checked that the match had left `active_matches` as soon as it was marked finished, but `abandon()` awaits its
messages before the match is removed. The code was right. The test now waits for both conditions, with the
same assertions. It then passed 5 runs of its file in a row and 2 more full-suite runs.

Each new regression test was checked to fail on the old behaviour where that could be shown. For
example, the `flush` test fails on the 2.5.0 `flush` with 133,320 polling sleeps.

## 3. Performance, before and after

Same machine, same tests and tools. Evidence: `docs/audit_evidence/` (before) and
`docs/audit_evidence/after_fixes/` (after).

| Measure | Before | After |
|---|---|---|
| 50 simultaneous matches: play time | 110.4 s (16.1 balls/s) | 4.7 s (378.5 balls/s) |
| 50 simultaneous matches: CPU time | 129.6 s, about 73 ms per ball | 23.2 s, about 13 ms per ball |
| 50 simultaneous matches: event-loop queue delay, max | 6.87 ms | 4.46 ms |
| 50 simultaneous matches: memory (RSS) start → end | 68.5 → 110.7 MB | 68.2 → 112.8 MB |
| 1 match: play time | 5.1 s | 0.44 s |
| `flush` wait, median / max | 174.7 / 1010 ms | 5.7 / 29.6 ms |
| cProfile, 10 matches | 132.8 M calls in 43.4 s; `flush` 18.9 s | 1.55 M calls in 1.61 s; `flush` not in the top 22 |
| Fake-Turso requests per ball | 0.56 | 0.58 (unchanged within noise: saves are still coalesced) |
| Normal test suite | 140.9 s | about 46 s |
| Website API p95 under 50 parallel requests | overview 337, match 64, leaderboard 88 ms | overview 396, match 69, leaderboard 65 ms |

Notes:

* The website API code was not changed (only `health.js`), so the website numbers differ by run-to-run
  noise. Earlier audit runs gave 309 ms for the overview.
* CPU% of one core went over 100% after the fix (476%) because the matches now run faster, and picture
  drawing runs in threads in parallel. Total CPU time fell by 82%.
* The 50-match test ends with more live asyncio tasks after the fix (284 vs 123). These are the
  `ChannelLinkView` (60 s) and `JoinMatchView` (900 s) button time-outs. Before, the test ran long enough
  for the 60-second ones to expire. Checked by listing every remaining task. They end on their own; this is
  not a leak.
* All figures come from the fake Discord and a local fake or SQLite database. Real Discord rate limits and
  real Turso latency were not part of any measurement.

## 4. Security remediation

| Item | Change | Verified by |
|---|---|---|
| Mass pings | Bot default: no `@everyone`, `@here` or roles. Two tournament messages allow role pings explicitly | Regression test; built with real discord.py |
| Input | DM picks and numeric arguments accept exactly what `int()` reads | Regression tests, audit GS-07/GS-08 |
| Races | Start, toss and shop are claimed before the first `await` (one process, one event loop) | Regression and audit race tests |
| Data integrity | A deleted channel closes the website row; a network error no longer deletes a saved match | Regression tests |
| Secrets | `db.py` no longer reads `.env` on import. No secret is in code, docs, tests or evidence (evidence folder scanned for database URLs, webhook URLs and tokens: none) | Regression test, scan |
| Dependencies | Floors raised for aiohttp, Pillow, h11, httpx, python-dotenv | pip-audit, clean install |
| Website | Setup check shows `set`/`MISSING` only, no Node version, write test cached; frame-blocking headers; dev server serves only the site on 127.0.0.1 | `test_website_hardening.py`, website audit |

## 5. Multi-match verification

Audit concurrency tests, all passing after the fixes: 1, 2, 5, 10, 25 and 50 simultaneous matches,
complete and isolated (scorecards add up, no cross-match picks); one match cancelled or crashing while
others go on; restart with 10 live matches; start and toss races; 4 waves of 25 matches (sustained load).

* Store bookkeeping after 100 finished matches: `_version` 100 → 0, `_written` 100 → 0, `_finished`
  capped.
* `bot.recent_matches` is now capped by `recent_matches_kept` (200 by default).

What these tests do not show: Discord runs the bot's events in one process here too, but real gateway
timing, rate limits and network failures were not tested. Concurrency here means many asyncio tasks on
one event loop, which is how the bot runs. Multi-process or sharded set-ups were not tested.

## 6. Website verification

* The website audit (real headless Chrome, 18 pages with hostile names, 30 hostile API requests, parallel
  bursts) passes after the fixes. No console errors, no injected elements, no stuck loading.
* Design unchanged: no HTML, CSS or front-end JavaScript was edited, apart from `?v=2.5.0` → `?v=2.5.1` on
  the five asset links. Screenshots of 6 pages on desktop and phone were taken before and after. Side by
  side, colours, fonts, layout, spacing and components are the same. The pixel differences come from the
  match data (random scores, new match ids, team names now stored clean). Two side-by-side images are in
  `after_fixes/screenshots/cmp_*.png`. The leaderboard and tournament desktop pages are pixel-identical.
* `api_check.js` and `tournament_check.js` (run by `test_website.py`) pass with the new `health.js`.

## 7. Not tested

* Real Discord: the fixes were tested with the fake Discord. The real discord.py was used only to build
  the bot object. Nothing logged in.
* Vercel: the new `vercel.json` headers and the cached `health.js` write test were not deployed.
* The real Turso database: all database tests use SQLite or the fake Turso server.
* The Word/PDF guides were not rebuilt. Their source (`assets/guide.json`) already had the correct `+sub`
  rule.

## 8. Remaining issues (not changed)

| Item | Why |
|---|---|
| BUG-18 coin transfer not atomic | Suspected, not reproduced |
| SEC-10 no command cooldowns | Would be a new feature |
| SEC-13 command text in logs | By design, switchable |
| SEC-S1 to SEC-S4 | Suspected only |
| OPT-01, OPT-02, OPT-03 | No correctness problem; OPT-02 needs real-Turso measurement |
| Full `script-src` Content-Security-Policy | Can't be verified without a Vercel preview |
| 8 pyflakes warnings | Already there before; unrelated code |

## 9. What to do when deploying

1. `pip install -r requirements.txt` (raised minimum versions).
2. Restart the bot. Running matches are saved and continue.
3. Redeploy the website (new `health.js`, `vercel.json`, `index.html` `?v=`).
4. Optional: set `recent_matches_kept` in `config.toml` (default 200).
5. Check `/api/health` and `/#/status`.
