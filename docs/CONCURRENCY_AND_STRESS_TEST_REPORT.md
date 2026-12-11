# Concurrency and stress test report

Audit of 11 December 2026. Every number below was measured in this audit. The raw files are in
`docs/audit_evidence/`, and the pytest output is in `docs/audit_evidence/runs/`.

## 1. What was tested, and on what

| Item | Value |
|---|---|
| Machine | Windows 11 Home laptop (the developer's machine), Python 3.12.5. Other programs were running. |
| Bot | This repository, version 2.5.0, unchanged. One process and one asyncio event loop, as in production. |
| Discord | `tests/fakediscord` (no network, no rate limits, instant message delivery) |
| Database | SQLite file through `SQLiteDB` (the production backend is Turso over HTTPS; see §7) |
| Players | Simulated. Each answers every DM prompt after a random 2 to 12 ms. 3-a-side, 2-over innings, 4-day matches. |
| Test config | `tests/test_config.toml`: ball timeout 0.25 s, no CPU delay, no squad-check pause |
| Tests | `tests/audit/test_audit_concurrency.py` (CC-xx in `QA_TESTING_REPORT.md`) |

**These numbers are not a production capacity figure.** Real Discord adds network time to every message (not measured here) and rate limits per channel and per bot. Turso adds a network round trip per write. Real players
take seconds, not milliseconds, to answer. The test is much harsher on the CPU than real play (hundreds
of balls per minute instead of a few) and much kinder on the network (zero latency).

## 2. Simultaneous matches (CC-01)

Every lobby was created, filled, tossed and set to bat or bowl first. Then all `start` commands were fired
at the same moment. A sampler checked every 20 ms how many matches were in play. Matches were spread over
1 to 3 fake servers.

| Matches | Users | Servers | Peak in play at once | Time with all in play | Balls | Play time | Balls / s (all matches) | CPU time | CPU % of one core | RSS start → end | Errors / isolation problems |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 6 | 1 | 1 | 5.5 s | 36 | 5.1 s | 7.0 | 0.5 s | 10% | 49 → 55 MB | 0 / 0 |
| 2 | 12 | 2 | 2 | 2.6 s | 75 | 5.2 s | 14.5 | 1.7 s | 33% | 54 → 56 MB | 0 / 0 |
| 5 | 30 | 2 | 5 | 2.4 s | 169 | 3.1 s | 53.8 | 4.5 s | 143% | 55 → 60 MB | 0 / 0 |
| 10 | 60 | 3 | 10 | 12.3 s | 380 | 13.6 s | 28.0 | 17.8 s | 131% | 57 → 68 MB | 0 / 0 |
| 25 | 150 | 3 | 25 | 18.1 s | 844 | 44.2 s | 19.1 | 53.1 s | 120% | 61 → 83 MB | 0 / 0 |
| **50** | **300** | 3 | **50** | **65.3 s** | 1782 | 110.4 s | 16.1 | 129.6 s | 117% | 69 → 111 MB | 0 / 0 |

Source: `concurrency_<n>_matches.json` and `runs/audit_simultaneous_matches_run.txt`, all 6 passed.
"CPU % of one core" above 100% means more than one core was used: scorecard pictures are drawn in threads.

Event-loop responsiveness during the same runs (sampled every 50 ms):

| Matches | Ready-work wait (`queue_ms`) p95 / max | Timer lateness (`timer_late_ms`) p95 / max |
|---|---|---|
| 1 | 0.07 / 0.60 ms | 12.6 / 29.0 ms |
| 2 | 0.08 / 0.60 ms | 7.3 / 12.4 ms |
| 5 | 0.15 / 0.67 ms | 8.4 / 19.4 ms |
| 10 | 0.50 / 4.1 ms | 4.6 / 10.0 ms |
| 25 | 0.33 / 4.2 ms | 3.9 / 19.5 ms |
| 50 | 0.54 / 6.9 ms | 4.2 / 37.1 ms |

Timer lateness up to about 16 ms is the Windows clock resolution (15.625 ms), not load.

**What each run checked:**

* every match finished with a result;
* every innings card adds up (`check_card_consistency`);
* no ball log, scorecard or XI contains a player from another match;
* no "Something went wrong";
* every match has a `completed` row in `matches` with exactly its own 6 players;
* `profiles` has exactly `6 × n` rows, each with `matches_played = 1`;
* nothing is left in `active_matches`.

All checks passed for all six sizes.

**Reading the throughput:**

* At 50 matches the bot did about 73 ms of CPU work per ball, against about 14 ms at 1 match. Each match
  played about 0.3 balls per second, against 7 at 1 match.
* The CPU was saturated (about 117% of one core). This is why total throughput fell from 53.8 balls/s at 5
  matches to 16.1 balls/s at 50.
* The cProfile of 10 matches (PF-06, `perf_cprofile_10_matches.txt`) shows where the time goes. The ball
  logic itself is small: `resolve_ball` 0.07 s and `request_ball` 0.18 s cumulative for 353 balls. By
  contrast, `Store.flush` was entered 1.84 million times and accounted for 18.9 s of 43.4 s (BUG-08).
* `flush` busy-polls with 10 ms sleeps that spin on Windows. More matches mean more flushes spinning at
  once, which explains why CPU per ball grows with the number of matches. This explanation fits the
  profile but was not proven by re-running with the polling removed, since that would mean changing
  application code.
* The simulated players also use 2 to 12 ms sleeps, which spin on Windows too. Part of the CPU time is
  therefore the test harness, not the bot.
* Even at the saturated 50-match point, ready work waited at most 6.9 ms (`queue_ms` max). Commands and
  button clicks would still be handled promptly.

## 3. Other concurrency scenarios

| ID | Scenario | Result |
|---|---|---|
| CC-02/03 | 6 matches; one abandoned mid-over with `+yeet`, one made to raise inside ball resolution | **PASS.** The other 4 finished normally with no "Something went wrong". The crashed match paused with `pause_reason = "error"`, was resumed by its host, and finished. The abandoned match's row is `abandoned`. Repeated 3 times, stable. |
| CC-04 | The same user joins two lobbies at the same moment | **PASS.** The user is in exactly one. |
| CC-05 | Cross-server isolation | **PASS**, as part of CC-01: matches in 3 servers, with the isolation checks above. |
| CC-06 | `+start` twice at the same moment | **FAIL (BUG-01).** 2 "Starting match!" messages and 2 `Game` objects; `mi.game` is not the running engine. |
| CC-07 | Consequence of CC-06 | **FAIL (BUG-01).** Real score 12, website batting rows sum 0, saved batter runs sum 0. |
| CC-08 | Hard stop with 10 matches mid-play, restart, restore, resume all at once | **PASS.** 10 restored with the same match ids and innings, all 10 resumed together and finished, cards consistent, 10 `completed` rows, `ongoing_matches` empty. |
| CC-09 | `+toss` twice at the same moment | **FAIL (BUG-04).** 2 toss prompts open at once. |
| CC-10 | Sustained load: 4 waves of 25 matches (100 matches) on one bot | **FAIL (BUG-12, BUG-13).** See §4. |
| GS-01 | Double click on the lobby **Start** button | **FAIL (BUG-01).** 2 "Starting match!". |
| GS-03/04 | Two `+buy` at once | **FAIL (BUG-05).** Charged twice, or an item lost. |
| GS-05/06 | Two `+daily` at once; `+give` racing an overdraft | **PASS.** Paid once; no overdraft. |

## 4. Sustained load and memory (CC-10)

100 matches in 4 waves of 25 on one bot (193 s wall time, 217 s CPU). In this test each match starts as
soon as its lobby is ready, so the matches of a wave overlap but don't all start at the same instant.

| After wave | Matches finished | RSS | asyncio tasks | `Store._version` / `_written` / `_finished` | `bot.recent_matches` |
|---|---|---|---|---|---|
| 1 | 25 | 104.0 MB | 104 | 25 / 25 / 25 | 25 |
| 2 | 50 | 112.9 MB | 121 | 50 / 50 / 50 | 50 |
| 3 | 75 | 119.3 MB | 152 | 75 / 75 / 75 | 75 |
| 4 | 100 | 128.1 MB | 185 | 100 / 100 / 100 | 100 |

* **Confirmed:** the store's bookkeeping grows by exactly one entry per match and is never pruned
  (BUG-12). `bot.recent_matches` keeps every finished match object, one per channel (BUG-13).
* **Observed, not attributed:** RSS grew about 0.3 MB per match (97.7 → 128.1 MB). The number of asyncio
  tasks grew from 104 to 185. Heap tracing was off, because it distorts timings. The growth was not split
  between the two dictionaries above, discord views that have not timed out, and Python's allocator. A
  longer run with `Meter(trace_heap=True)` is needed to say how much is a true leak.

## 5. Race conditions found

| Race | Status | Where |
|---|---|---|
| Double start (two `Game` engines) | Confirmed (CC-06, CC-07, GS-01) | `run_start` awaits before setting `game_started` |
| Double toss / redo toss | Confirmed (CC-09, GS-02) | `run_toss` has no "toss done/open" check |
| Shop double purchase / lost item | Confirmed (GS-03, GS-04) | `buy` read-modify-write across an `await` |
| Early DM reply with a Unicode digit crashes the loop | Confirmed (GS-08) | `_PickWaiter` (the race exposes the parsing bug) |
| Coin transfer debit/credit split | Suspected (BUG-18) | `profiles.transfer` |
| Daily claim, give overdraft, join two lobbies | Tested, no race | compare-and-set SQL / synchronous checks |

## 6. Database integrity

* After every CC-01 run, each match's `matches` row had status `completed` and exactly its own players.
  Every profile counted exactly one match. `ongoing_matches` was empty.
* After the restart test (CC-08), there were 10 `completed` rows and no leftover resume state.
* The website snapshot (`matches.data`) is wrong after a double start (CC-07). A deleted channel leaves a
  `live` row forever (EC-01, BUG-07).
* Writes are coalesced to at most one per second per match. A hard crash can therefore lose up to about
  1 s of play (BUG-15). Restores were exact in every test.

## 7. What was not tested, and remaining concerns

* **Real Discord:** no rate limits, gateway reconnects, slow sends or interaction expiry. With 50 matches,
  each ball sends several channel messages and DMs. On real Discord, rate limits, not CPU, are the
  likely limit. That was not measured.
* **Real Turso:** the database tests used SQLite (CC-xx) and a local fake Turso (PF-02: 0.56 HTTP requests
  per ball, 27 requests for a 48-ball match). The network latency of the real Turso database was not measured. Since `flush` waits for writes, it would lengthen innings breaks.
* **Linux:** the production host may be Linux, where the event loop's clock is finer. The busy-spin part
  of BUG-08 is likely much smaller there, but the up-to-1-second flush wait is not. This was not measured.
* **Beyond 50 matches** was not tested. Nothing failed at 50, but the CPU was already saturated on this
  machine with this harness.
* **Multiple processes:** the bot has no protection against two instances running on the same database,
  for example during a careless restart. This was not tested.

## 8. Maximum workload tested

* **50 matches truly simultaneous** (all 50 in play together for 65 s), **300 users**, 3 servers,
  1782 balls. 0 errors, 0 isolation problems, all data correct.
* **100 matches** in one sustained run of 4 waves of 25, on one bot.
* **10 matches** restored together after a simulated hard crash.

This shows the engine keeps matches isolated and correct under that load on this machine with the fake
Discord. It does not show that production can serve 50 matches: see §7.
