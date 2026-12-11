"""Audit: where the time goes (Phase 7). Real measurements on this machine; see docs/CONCURRENCY_AND_STRESS_TEST_REPORT.md."""
import asyncio
import json
import random
import statistics
import time

from fake_hrana import HranaServer
from harness import World, make_players, random_strategy, never_out, wait_until
from util import run
from audit_util import save_evidence
from core.backend.turso.db import TursoDB


def grow_match(mi, balls):
    """Give a started match a long history (as if `balls` deliveries had been bowled) without playing them."""
    ids = [str(p.id) for p in mi.players]
    mi.ball_ids = ids
    mi.ball_log = [[1 + (i // 540), (i // 6) % 90 + 1, i % 6 + 1, i % 2, 2 + i % 2, random.randint(0, 6),
                    random.randint(1, 6), str(random.randint(0, 6))] for i in range(balls)]
    for _ in range(60):
        mi.commentary.append({"o": "1.1", "i": 1, "t": "x" * 60, "b": 1})


@run
async def test_per_ball_serialisation_cost_grows_with_match_length():
    """Store.schedule() runs on the event loop after every ball. How long does it block, and how big is a save?"""
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1", "A2", "A3", "A4", "A5"], strategy=never_out)
    b = make_players(w, ["B0", "B1", "B2", "B3", "B4", "B5"], strategy=never_out)
    mi = await w.setup_match(ch, a, b, overs=10, days=5)
    await wait_until(lambda: mi.overs >= 1, timeout=20)
    mi.paused = True
    mi.interrupt.set()
    await asyncio.sleep(0.3)
    store = w.bot.store
    rows = []
    for balls in (0, 100, 500, 1000, 2700, 5400):
        grow_match(mi, balls)
        times = []
        for _ in range(15):
            t0 = time.perf_counter()
            stmts = store._statements(mi)
            times.append(time.perf_counter() - t0)
        size = sum(len(str(a)) for _, args in stmts for a in args)
        rows.append({"balls_in_match": balls, "schedule_ms_median": round(statistics.median(times) * 1000, 2),
                     "schedule_ms_max": round(max(times) * 1000, 2), "bytes_written_per_save": size})
    save_evidence("perf_serialisation", {"rows": rows,
                                         "note": "5 days x 90 overs = 2700 legal balls is the largest match the config allows"})
    mi.match_abandoned = True
    mi.resume_event.set()
    # a save of the biggest match the config allows should not stall the loop for a whole frame of other matches
    biggest = next(r for r in rows if r["balls_in_match"] == 2700)
    assert biggest["schedule_ms_median"] < 50, biggest


@run
async def test_database_requests_per_ball_on_turso():
    """How many HTTP round trips to Turso does one ball cost? (fake Hrana server counts them)."""
    random.seed(3)
    srv = HranaServer().start()
    try:
        w = World(db=TursoDB(url=srv.url, token="secret-token"))
        await w.setup()
        ch = w.channel()
        a = make_players(w, ["A0", "A1", "A2"], strategy=never_out)     # no wickets: every innings is full length
        b = make_players(w, ["B0", "B1", "B2"], strategy=never_out)
        before = srv.requests
        mi = await w.setup_match(ch, a, b, overs=2, days=4)
        t0 = time.perf_counter()
        await w.finish(mi, timeout=120)
        wall = time.perf_counter() - t0
        reqs = srv.requests - before
        balls = len(mi.ball_log)
        save_evidence("perf_turso_requests", {"balls": balls, "http_requests_whole_match": reqs,
                                              "requests_per_ball": round(reqs / balls, 2), "match_wall_s": round(wall, 2)})
        await w.db.close()
    finally:
        srv.stop()


@run
async def test_info_command_latency_on_a_long_match():
    """Commands people use during play, on a match with a long history."""
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1", "A2", "A3"], strategy=never_out)
    b = make_players(w, ["B0", "B1", "B2", "B3"], strategy=never_out)
    mi = await w.setup_match(ch, a, b, overs=10, days=5)
    await wait_until(lambda: mi.overs >= 1, timeout=20)
    mi.paused = True
    mi.interrupt.set()
    await asyncio.sleep(0.3)
    grow_match(mi, 2700)
    out = {}
    for cmd, args in (("pl", ()), ("mstats", ()), ("timeline", ()), ("po", ()), ("h2h", (a[0].member, b[0].member)),
                      ("comm", ()), ("squads", ()), ("scorecard", ()), ("strike", ()), ("required", ())):
        if cmd not in w.bot.all_commands:
            continue
        times = []
        for _ in range(5):
            t0 = time.perf_counter()
            await w.cmd(cmd, a[0], ch, *args)
            times.append(time.perf_counter() - t0)
        out[cmd] = round(statistics.median(times) * 1000, 2)
    save_evidence("perf_command_latency_long_match", {"balls_in_match": 2700, "median_ms": out})
    mi.match_abandoned = True
    mi.resume_event.set()
    assert max(out.values()) < 500, out


@run
async def test_image_command_spam_and_event_loop_lag():
    """No command has a cooldown. 30 '+stats @user image' at once: how laggy does the loop (every match) get?"""
    from audit_util import LoopLag
    random.seed(8)
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=random_strategy)
    b = make_players(w, ["B0", "B1"], strategy=random_strategy)
    mi = await w.setup_match(ch, a, b, overs=2, days=2)
    await w.finish(mi, timeout=60)
    idle = LoopLag()
    idle.start()
    await asyncio.sleep(1.0)
    await idle.stop()
    lag = LoopLag()
    lag.start()
    t0 = time.perf_counter()
    await asyncio.gather(*(w.cmd("stats", a[i % 2], ch, a[0].member, "image") for i in range(30)))
    wall = time.perf_counter() - t0
    await lag.stop()
    files = sum(1 for m in ch.messages if m.files)
    save_evidence("perf_image_spam", {"requests": 30, "wall_s": round(wall, 2), "images_sent": files,
                                      "loop_lag_idle": idle.summary(), "loop_lag_during_spam": lag.summary()})
