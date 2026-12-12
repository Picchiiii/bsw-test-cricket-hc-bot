# Fix implementation plan

Written on 12 December 2026, before any application code was changed. Every finding in
`BUG_FIX_PRIORITY.md` and `SECURITY_AUDIT_REPORT.md` was checked again against the current code. This plan
records what will be fixed, how, and what will **not** be changed, with the reason.

Rules for every fix:

* **Smallest change that removes the root cause.** No change to the game rules, the commands or the look of
  the website.
* **Every fix gets a regression test** in the normal suite (`tests/test_audit_regressions.py`), so it runs
  on every change.
* The audit tests in `tests/audit/` stay as they are. Each should now pass.
* Version 2.5.0 becomes **2.5.1**: bug fixes only, per MAINTAINING §7.

## Re-verification of the findings

| Finding | Still in the code? | Verdict |
|---|---|---|
| BUG-01 double start | Yes. `run_start` awaits `channel.send` before `game_started` is set. | Fix |
| BUG-02, BUG-03 `²` in DMs | Yes. `_PickWaiter` uses `isdigit()` and then `int()`. The same pattern is in 9 more places in `core/`, in commands. | Fix in all places |
| BUG-04 toss redo | Yes. But re-tossing after a timeout or an unmade choice **is intended**: the bot tells people to run `+toss` again. | Fix only the two wrong cases |
| BUG-05 shop race | Yes | Fix |
| BUG-06 `@everyone` | Yes. Two tournament messages ping roles **on purpose** (announcements, reminders). | Fix, keeping those pings |
| BUG-07 ghost live match | Yes. Also, `/api/match` spreads the JSON snapshot over the status column, so both must change. Also, any error from `fetch_channel` (even a network error) deletes the saved match. | Fix both |
| BUG-08 flush busy-wait | Yes | Fix |
| BUG-09 bot removed from server | Yes. Only telemetry listens to `on_guild_remove`. | Fix |
| BUG-10 host substituted out keeps powers | **Not a bug.** `PLAYER_GUIDE.md:220` says "The host stays the host." A host who no longer plays gets no DM picks, so hosting a second lobby breaks nothing. | No code change. The audit test EC-05 expected the opposite of the documented rule: it is corrected to test the documented rule (see BUG_FIX_LOG) |
| BUG-11 backslashes in team names | Yes | Fix |
| BUG-12 store bookkeeping grows | Yes | Fix |
| BUG-13 `recent_matches` grows | Yes | Fix |
| BUG-14 player guide `+sub` line | Yes | Fix the doc |
| BUG-15 "saved after every ball" | Yes (docs) | Fix the docs |
| BUG-16 `load_dotenv` in `db.py` | Yes. `main.py` already loads `.env` before any import, and is the only entry point. | Fix |
| BUG-17 janitor task reference | Yes | Fix |
| BUG-18 transfer not atomic | Suspected, not reproduced | **Not changed** (rule: no changes for unconfirmed findings). Stays in the remaining issues. |
| BUG-19 "1 wickets" | Yes | Fix |
| SEC-06 dependencies | Yes (floors allow vulnerable versions) | Raise floors after a compatibility check |
| SEC-07 `/api/health` | Yes. But it is the documented **setup check** (WEBSITE_SETUP §4) and must work before Discord login is configured, so it can't become owner-only. | Remove the database-host prefix and the Node version. Cache the write probe instead of writing on every request. |
| SEC-08 headers | Yes | Add `X-Frame-Options` and a CSP limited to `frame-ancestors`, `object-src` and `base-uri`. These cannot break rendering. A full `script-src` policy can't be verified without a Vercel preview, so it is not added. |
| SEC-09 dev server serves `.git` | Yes | Serve only `index.html` and `assets/`; bind to 127.0.0.1 |
| SEC-10 cooldowns | Yes, but adding cooldowns is a new feature that changes how players use the bot | **Not changed**. Documented. |
| SEC-13 command text logged | By design, and switchable | Docs only, no change |
| SEC-S1 to S4 | Suspected | Not changed |
| OPT-01, OPT-02, OPT-03 | Measured or by design | Not changed (no correctness problem; OPT-02 needs real-Turso measurement first) |

## Plan, by priority

### 1. Security and data integrity

| Issue ID | Severity | Root cause | Files affected | Proposed fix | Regression test |
|---|---|---|---|---|---|
| BUG-01 / SEC-05 | High | Check-then-act across an `await` in `run_start` | `core/commands/match.py` | Set `mi.starting` synchronously after the checks pass. Refuse a second start while it is set. Clear it if the start fails before the game exists. | Two `run_start` at once → one "Starting match!", one `Game`, `mi.game` is the running engine, card and save add up; double click on **Start** |
| BUG-02, BUG-03 / SEC-01 | High | `str.isdigit()` accepts `²`, which `int()` can't parse | `core/backend/game.py` and 9 command files | Use `str.isdecimal()`, which accepts exactly what `int()` accepts. Every pick that worked before still works. | `²` while waiting → "pick 0 to 6", no AFK strike; `²` before the wait → no crash |
| BUG-06 / SEC-02 | Medium | No `allowed_mentions` default; team names keep `@` | `core/init.py`, `core/commands/host.py`, `core/tournament/manager.py`, fake `Bot` | `allowed_mentions(everyone=False, roles=False, users=True)` on the bot. The two intentional role pings pass `roles=True` explicitly. Strip `` ` * ~ \| \ < > @ `` from team names. | Bot default set; `+ctn A @everyone` reply cannot ping; the tournament ping still allows roles |
| BUG-05 / SEC-03 | Medium | Read-modify-write of the inventory across `await` | `core/commands/economy.py` | Per-user `asyncio.Lock` around `buy` (single process), held in a `WeakValueDictionary` so it doesn't grow | Same item twice → charged once; two items → both kept |
| BUG-07 | Medium | Restore deletes only `ongoing_matches`; any fetch error counts as "channel gone" | `core/backend/persistence.py` | Only `NotFound`/`Forbidden` mean gone. Then, in one batch: delete the resume state and mark the `matches` row (column **and** JSON) `abandoned`. Other errors keep the saved match for the next start. | Deleted channel → row `abandoned` on the website; network error → saved match kept |

### 2. Match isolation and concurrency

| Issue ID | Severity | Root cause | Files affected | Proposed fix | Regression test |
|---|---|---|---|---|---|
| BUG-04 / SEC-04 | Medium | `run_toss` doesn't know whether a toss is open or done | `core/commands/match.py`, `views/toss_view.py`, `views/batball_view.py`, `core/tournament/manager.py` | A `mi.toss_in_progress` flag, set before the first `await` and cleared when the bat/bowl choice is made or a prompt times out. A finished toss can be redone only if a captain changed since, or by the bot owner. Re-tossing after a timeout works as before. | Losing captain refused; two tosses at once → one prompt; re-toss after a timeout still works |
| BUG-09 | Low | Nothing reacts to `on_guild_remove` | `core/init.py` | Listener that runs the existing `yeet()` for every match and lobby in that server | Bot removed → match abandoned and closed; other servers' matches untouched |

### 3. Gameplay correctness

| Issue ID | Severity | Root cause | Files affected | Proposed fix | Regression test |
|---|---|---|---|---|---|
| BUG-19 | Low | Plural always used | `core/backend/game.py` | "1 wicket", "1 run" | Situation text with 1 run and 1 wicket left |

The rules themselves (scoring, toss, innings, follow-on, results) are not touched.

### 4. Backend and database

| Issue ID | Severity | Root cause | Files affected | Proposed fix | Regression test |
|---|---|---|---|---|---|
| BUG-11 | Low | Escaping at storage time | `core/commands/host.py` | Store the cleaned name (see BUG-06), with no backslashes | `Mumbai_Indians` stored as typed |
| BUG-12 | Low | Store never forgets finished keys | `core/backend/persistence.py` | Drop per-match keys after the final write. Keep the last 1000 finished ids to block late writes. | 30 matches → bookkeeping empty, late `schedule` refused |
| BUG-13 | Low | `recent_matches` never pruned | `core/backend/game.py`, `core/config.py`, `config.toml` | Keep the newest `recent_matches_kept` (default 200) | Limit respected; `+scorecard` right after a match still works |
| BUG-16 / SEC-11 | Low | `load_dotenv()` at import | `core/backend/turso/db.py` | Remove it (`main.py` loads `.env` first) | Importing `db.py` does not read `.env` |
| BUG-17 | Low | Fire-and-forget task | `core/init.py` | Keep `bot.janitor_task`; report a crash through `logger.exception` | Code review |

### 5. API and website

| Issue ID | Severity | Root cause | Files affected | Proposed fix | Regression test |
|---|---|---|---|---|---|
| SEC-07 | Low | Setup check reveals too much and writes on every call | `website/.../api/health.js` | No database-host prefix and no Node version; write probe cached for 60 s per instance | Website audit asserts both; existing `tournament_check.js` still passes |
| SEC-08 | Low | No frame protection | `website/.../vercel.json` | `X-Frame-Options: DENY`; `Content-Security-Policy: frame-ancestors 'none'; object-src 'none'; base-uri 'self'` | The website audit reads `vercel.json` |
| SEC-09 | Low | Dev server serves every file | `website/.../dev-server.js` | Only `index.html` and `assets/`; everything else gets the page shell; listen on 127.0.0.1 | `/.git/config` and `/.env.example` return the page, not the file |

The look of the website is not touched. No HTML, CSS or front-end JS changes. Screenshots are taken before
and after to confirm.

### 6. Performance

| Issue ID | Severity | Root cause | Files affected | Proposed fix | Regression test |
|---|---|---|---|---|---|
| BUG-08 | Medium | `flush` polls with 10 ms sleeps; the writer's 1 s sleep can't be cut short | `core/backend/persistence.py` | One `asyncio.Event` per match that the writer sets after each write. `flush` waits on it (with a 1 s safety re-check). An urgent flush wakes the writer's sleep. | `flush` makes no `asyncio.sleep` calls and returns within a few ms; persistence tests pass. Before/after measured with the probe, the profiler and the 50-match test. |

### 7. Dependencies and maintainability

| Issue ID | Severity | Root cause | Files affected | Proposed fix | Regression test |
|---|---|---|---|---|---|
| SEC-06 | Medium | Floors allow vulnerable versions | `requirements.txt` | `Pillow>=13.0.0`, `python-dotenv>=1.2.2`, and floors for the transitive `aiohttp>=3.14.4` and `h11>=0.16.0`. Checked by a clean install of the real `discord.py` and building the real bot object. | `pip-audit -r requirements.txt` gives 0 |
| BUG-14, BUG-15 | Low | Docs out of step | `docs/PLAYER_GUIDE.md`, `MAINTAINING.md`, `docs/IMPLEMENTATION.md` | Correct the text | Docs review |

## Verification plan

1. Normal suite (`cd tests && python -m pytest -q`): must stay at 144 passed, plus the new regression
   tests.
2. Audit suite (`BSW_AUDIT=1 python -m pytest audit/`): every previously failing test should pass. EC-05 is
   corrected (BUG-10).
3. Before/after: the flush probe, the cProfile, the 50-match run and the website screenshots.
4. `pip-audit -r requirements.txt`, and a clean install of the real `discord.py` to check compatibility.
5. `python -m compileall core` and `node --check` on the changed JS files (no linter or type checker is set
   up in this project).
