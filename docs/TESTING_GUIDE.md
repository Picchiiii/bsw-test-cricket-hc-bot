# Testing guide

How to run the bot's tests, including the audit tests added in the December 2026 QA audit, and how to read
their results. Nothing here needs Discord, the internet or the real database.

## 1. Set up

Python 3.12 and a fresh virtual environment are recommended. Do not use the system Python: the audit found
old, vulnerable packages installed there (see `SECURITY_AUDIT_REPORT.md`, SEC-06).

```bash
python -m venv .venv
.venv/Scripts/activate            # Windows (Git Bash: source .venv/Scripts/activate)
pip install -r requirements.txt
pip install pytest python-dotenv Pillow httpx      # the normal suite
pip install psutil                                  # the audit tests (memory and CPU readings)
pip install pip-audit                               # optional: dependency audit
```

Also needed:

* **Node.js** for the website tests (`test_website.py`, `audit/test_audit_website.py`).
* **Google Chrome or Microsoft Edge** for the browser part of the website audit. The test looks in the
  usual Windows install folders, then for `google-chrome` / `chromium` on the PATH. Without a browser the
  test is skipped.

The tests set `DB_BACKEND=sqlite` and empty the webhook URLs in `tests/conftest.py`. **Keep it that way.**
`core/backend/turso/db.py` calls `load_dotenv()` when it is imported, which puts the real Turso URL and
token from `.env` back into the environment. Only `DB_BACKEND=sqlite` stops a test from reaching the
production database (see `SECURITY_AUDIT_REPORT.md`, SEC-11).

## 2. The existing suite

```bash
cd tests
python -m pytest -q                       # 167 tests, under a minute (2.5.1)
python -m pytest -q test_engine.py -x     # one file, stop at the first failure
```

Lines that say `ERROR` in the log are expected: several tests make the bot fail on purpose. One
`ProactorBasePipeTransport` message at the end on Windows is harmless teardown noise.

Since 2.5.1 the suite includes the regression tests for every audit fix (see `BUG_FIX_LOG.md`):

| File | Tests | What it covers |
|---|---|---|
| `test_audit_regressions.py` | 22 | Double start, `²` picks, toss redo and toss races, shop races, `@everyone`/role pings, clean team names, deleted channel at start-up, network error at start-up, `flush` without polling, bounded bookkeeping and `recent_matches`, bot removed from a server, `.env` not loaded on import, "1 wicket" |
| `test_website_hardening.py` | 1 | `/api/health` hides values and the Node version and caches its write test; the dev server serves no repository files; frame-blocking headers in `vercel.json` (needs `node`) |

```bash
python -m pytest -q test_audit_regressions.py test_website_hardening.py
```

## 3. The audit tests

They live in `tests/audit/` and **do not run** with the normal suite: `tests/audit/conftest.py` ignores
them unless `BSW_AUDIT=1` is set. On 2.5.0, 15 of them failed: each reproduced a bug listed in
`BUG_FIX_PRIORITY.md`. Since the 2.5.1 fixes **all 39 pass**. A failure now is a regression.

Three audit tests were corrected after the audit because they checked the wrong thing. Each docstring says
why, and `BUG_FIX_LOG.md` has the details:

* EC-05 (`test_host_can_be_substituted_out_of_their_own_lobby`) now checks the documented rule: the host
  stays the host.
* GS-07 (`test_unicode_superscript_digit_is_rejected_not_counted_as_afk`) now answers again after the
  refusal, as a real player would.
* `test_sustained_load_memory_and_bookkeeping_growth` lowers the finished-match cap to 30 and asserts it
  holds, instead of a fixed "< 100".

```bash
cd tests
export BSW_AUDIT=1                                  # PowerShell: $env:BSW_AUDIT = "1"
export BSW_AUDIT_OUT=../docs/audit_evidence         # where evidence JSON goes (default: tests/audit/results)

python -m pytest -q -p no:cacheprovider audit/                                   # everything (about 75 s on 2.5.1)
python -m pytest -q -p no:cacheprovider audit/test_audit_gameplay_security.py    # rules, races, input
python -m pytest -q -p no:cacheprovider audit/test_audit_edge_cases.py           # restarts, removed users
python -m pytest -q -p no:cacheprovider audit/test_audit_performance.py          # timings
python -m pytest -q -p no:cacheprovider audit/test_audit_website.py              # browser + API
python -m pytest -q -p no:cacheprovider audit/test_audit_concurrency.py          # 1 to 50 matches
python -m pytest -q -p no:cacheprovider "audit/test_audit_concurrency.py::test_n_simultaneous_matches_complete_and_stay_isolated[50]"
```

Use `-rA` to see a one-line result for every test, and `--durations=0` for timings.

| File | Tests | What it covers |
|---|---|---|
| `test_audit_gameplay_security.py` | 15 | Scripted scoring, fifth-dot rule, follow-on boundary, ties and margins, 30 random full matches, double clicks, toss re-runs, shop and coin races, odd DM replies, `@everyone` in team names, cross-match control, substitution permission |
| `test_audit_edge_cases.py` | 6 | Channel deleted while the bot is off, a player leaving the server, the bot removed from a server, markdown in team names, host substituted out, closed DMs with every player AFK |
| `test_audit_concurrency.py` | 8 (13 with the 1/2/5/10/25/50 variants) | Simultaneous matches, isolation, one match cancelled or crashing, restart with 10 live matches, start and toss races, sustained load |
| `test_audit_performance.py` | 4 | Save cost per ball, database requests per ball (fake Turso), command latency on a long match, picture-command spam |
| `test_audit_website.py` | 1 | Real browser on 18 pages with hostile names, screenshots, 30 hostile API requests, parallel bursts, security headers |

Two measurement scripts are kept in `tests/audit/tools/` (run them from `tests/`). Neither is a pytest
test.

* `BSW_AUDIT=1 python audit/tools/flush_probe.py <folder>` measures how `Store.flush` waits and writes
  `perf_flush_polling.json`. Use its wait times only: its `poll_iterations` count every `asyncio.sleep`
  in the process, not only those in `flush`.
* `python audit/tools/profile_matches.py > profile.txt` runs a cProfile of 10 simultaneous matches.

Shared helpers are in `tests/audit/audit_util.py`:

* `save_evidence(name, data)` writes `<name>.json` to `BSW_AUDIT_OUT`.
* `LoopLag` samples the event loop every 50 ms. It records `queue_ms` (how long a ready callback waits)
  and `timer_late_ms` (how late a timer fires).
* `Meter` records wall time, CPU time, memory (RSS) and the number of asyncio tasks.
  `Meter(trace_heap=True)` adds Python heap tracing, but that slows everything down: don't use it for
  timings.

## 4. The fake Discord (`tests/fakediscord`)

The tests replace discord.py with a small fake. It is good for game logic, but **a passing test does not
prove the bot works on real Discord**. What it does not do:

| Real Discord | Fake Discord |
|---|---|
| Messages are parsed for the `+` prefix, and arguments are converted (`Member`, `int` …) | Commands are called directly with `bot.invoke_command(name, ctx, *args)`. There is no prefix parsing and no converters. |
| `View.interaction_check` runs before a button callback | Button callbacks are called directly; `interaction_check` never runs |
| Events arrive from the gateway, later, in their own task | `send()` calls DM and channel listeners **synchronously**, before the sender yields. Races that depend on order can be hidden. One audit test uses `loop.call_soon` to get the real order back. |
| `allowed_mentions`, rate limits (HTTP 429), interaction expiry after 3 s / 15 min, channel permissions | Not modelled. The audit checks `allowed_mentions` by inspecting the arguments of `send`. |
| Reconnects, resumes, shards, guild outages | Not modelled |

What it does enforce: embed and component size limits, duplicate command aliases, and the `wait_for` checks.

## 5. Concurrency and stress tests

* `test_n_simultaneous_matches…[n]` starts `n` three-a-side matches at once, spread over up to 3 fake
  servers, with every player answering each ball after a random 2 to 12 ms. It then checks that every
  match finished, that no player, channel or score leaked between matches, and records throughput,
  event-loop lag, CPU and memory in `concurrency_<n>_matches.json`.
* `test_sustained_load…` plays 4 waves of 25 matches and checks that memory and the persistence store's
  internal dictionaries stop growing.
* These tests run on **one process and one event loop**, like the real bot. The numbers describe the
  machine they ran on and the fake Discord and fake database. They are **not** a capacity figure for
  production: real Discord adds network latency and rate limits, and Turso adds network round trips.
* On Windows, Python's timer resolution is 15.6 ms. Don't measure with sleeps shorter than that: they
  become busy loops and distort the CPU figures.

## 6. Website and browser tests

`audit/test_audit_website.py`:

1. Plays matches through the real bot into a **fake Turso server** on `127.0.0.1`, using player, team,
   channel and server names that contain HTML/JS payloads (`<img src=x id=xss…>`).
2. Starts `node dev-server.js` from the website folder on a free local port, pointed at that fake server.
3. Opens 18 pages in headless Chrome and checks that no payload became a real element, that no page stays
   on "Loading", and that the console has no errors.
4. Saves screenshots at 1280 px (desktop) and 390 px (phone) to `<BSW_AUDIT_OUT>/screenshots/`.
   Headless Chrome never makes its viewport narrower than 500 px. The phone shots therefore load the page
   in a 390 px iframe inside a 500 px window and crop to the iframe, which gives a true 390 px viewport.
   Look at the screenshots yourself: the test checks content and errors, not layout.
5. Sends hostile requests (SQL-like strings, huge numbers, path tricks, wrong methods, cross-site POSTs) and
   parallel bursts of 50 requests to 4 API endpoints.

Nothing leaves `127.0.0.1`. The real Vercel deployment and the real Turso database are never touched.

To look at the site by hand: `cd "website/BSW Test Cricket Bot Website" && node dev-server.js`, then
open the address it prints. Check a narrow (phone) window too.

## 7. Dependency audit

```bash
pip-audit -r requirements.txt --format json -o pip_audit_requirements.json   # what a fresh install gets
pip-audit --format json -o pip_audit_installed.json                          # what this Python has now
```

The website has no npm packages, so there is nothing to audit there.

## 8. Reading the results

* **pytest output:** `passed` / `failed` / `skipped`. An audit test that fails is a reproduced bug: read
  the assertion message, then the matching JSON file.
* **Evidence files** (`BSW_AUDIT_OUT`, kept from the audit in `docs/audit_evidence/`, and from the run after
  the 2.5.1 fixes in `docs/audit_evidence/after_fixes/`): one JSON file per
  finding or measurement. Times are in milliseconds (`_ms`) or seconds (`_s`), memory in MB.
  * `balls_per_second`: how many balls all matches together played per second.
  * `queue_ms`: how long ready work waits for the event loop. Under 5 ms is fine.
  * `timer_late_ms`: how late a timer fired. On Windows, up to about 16 ms is normal clock jitter.
  * `cpu_pct_of_one_core`: over 100% means more than one core was busy (picture drawing runs in threads).
  * `store_bookkeeping_entries`: sizes of the persistence store's internal dictionaries. Steady growth
    means a leak.
* **The reports** in `docs/`: `QA_TESTING_REPORT.md` (every test and its result),
  `SECURITY_AUDIT_REPORT.md`, `BUG_FIX_PRIORITY.md`, `CONCURRENCY_AND_STRESS_TEST_REPORT.md` and
  `RECOMMENDED_FIXES.md` (the audit, before the fixes); `FIX_IMPLEMENTATION_PLAN.md`, `BUG_FIX_LOG.md` and
  `FINAL_QA_VERIFICATION_REPORT.md` (the fixes and the results after them).

## 9. When you fix an audit bug

1. Run its audit test and see it fail.
2. Fix the code.
3. Run the test again and see it pass. Then move it out of `tests/audit/` into the normal suite (removing
   the evidence-saving lines is optional), so it runs on every change.
4. Run the whole normal suite: all tests must still pass.
