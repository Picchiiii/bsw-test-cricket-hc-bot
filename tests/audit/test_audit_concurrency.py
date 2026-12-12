"""Audit: many simultaneous matches, users and servers (Phase 4 / Phase 7).

Every match runs as its own asyncio task on ONE event loop, exactly like the real bot. Players answer their DM
prompts after a random 2-12 ms delay, so balls of different matches interleave on the loop.
"""
import asyncio
import functools
import json
import os
import random
import tempfile

import pytest

from harness import World, make_players, never_out, random_strategy, wait_until
from util import check_card_consistency
from audit_util import (LoopLag, Meter, ball_count, channel_in, new_guild, players_in, save_evidence)
from core.backend.turso.db import SQLiteDB


def run_long(timeout):
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*a, **kw):
            return asyncio.run(asyncio.wait_for(fn(*a, **kw), timeout))
        return wrapper
    return deco


async def prepare_match(w, channel, players_a, players_b, overs, days, bat_first):
    """World.setup_match() without the final `start`: lobby, teams, settings, toss, bat/bowl choice."""
    host = players_a[0]
    await w.cmd("create", host, channel)
    mi = w.bot.active_matches[channel.id]
    order = []
    for i in range(max(len(players_a), len(players_b))):
        if i < len(players_b):
            order.append(players_b[i])
        if i + 1 < len(players_a):
            order.append(players_a[i + 1])
    for p in order:
        await w.cmd("join", p, channel)
    mi.teamA = [p.member for p in players_a]
    mi.teamB = [p.member for p in players_b]
    mi.teamA_captain = mi.teamA[0]
    mi.teamB_captain = mi.teamB[0]
    await w.cmd("so", host, channel, overs if overs >= 10 else 10)
    await w.cmd("sd", host, channel, days)
    if overs < 10:
        mi.match_settings["overs"] = overs
    await w.cmd("toss", host, channel)
    toss_msg = channel.messages[-1]
    await w.click(toss_msg, toss_msg.view.allowed_user, "Heads")
    await asyncio.sleep(0.01)
    bb_msg = channel.messages[-1]
    winner = bb_msg.view.allowed_user
    winner_side = "A" if winner == mi.teamA_captain else "B"
    await w.click(bb_msg, winner, "Bat" if winner_side == bat_first else "Bowl")
    return mi


async def start_matches(w, n, size=3, overs=2, days=4, seed=0, strategy=random_strategy, together=False):
    """n lobbies → toss → start, spread over up to three servers. Returns [(mi, channel, team_a, team_b)].

    together=False: each match is started as soon as its lobby is ready (early matches are already playing,
    and may finish, while later lobbies are still being set up).
    together=True: every lobby is prepared first, then all `start` commands are fired at the same moment,
    so all n matches really are in play at once."""
    rng = random.Random(seed)
    guilds = [w.guild]
    if n >= 2:
        guilds.append(new_guild(w, "Second Server"))
    if n >= 10:
        guilds.append(new_guild(w, "Third Server"))
    out = []
    for i in range(n):
        g = guilds[i % len(guilds)]
        ch = channel_in(w, g, f"cc{i}")
        a = players_in(w, g, [f"G{guilds.index(g)}M{i}A{j}" for j in range(size)], strategy=strategy)
        b = players_in(w, g, [f"G{guilds.index(g)}M{i}B{j}" for j in range(size)], strategy=strategy)
        if together:
            mi = await prepare_match(w, ch, a, b, overs, days, rng.choice("AB"))
        else:
            mi = await w.setup_match(ch, a, b, overs=overs, days=days, bat_first=rng.choice("AB"))
        out.append((mi, ch, a, b))
    if together:
        await asyncio.gather(*(w.cmd("start", a[0], ch) for mi, ch, a, b in out))
    return out


class InPlay:
    """Samples, every 20 ms, how many of the given matches are in play at the same moment."""

    def __init__(self):
        self.matches, self.peak, self.samples, self._task = [], 0, [], None

    def start(self, matches):
        self.matches = matches
        self._task = asyncio.create_task(self._run())

    async def _run(self):
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        while True:
            k = sum(1 for mi, *_ in self.matches if mi.game_started and mi.phase != "finished")
            self.peak = max(self.peak, k)
            self.samples.append((loop.time() - t0, k))
            await asyncio.sleep(0.02)

    async def stop(self):
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        n = len(self.matches)
        all_in = [t for t, k in self.samples if k == n]
        return {"peak_matches_in_play_at_once": self.peak,
                "seconds_with_all_matches_in_play": round(len(all_in) * 0.02, 2)}


def isolation_problems(mi, a, b):
    """Anything in match `mi` that belongs to another match."""
    mine = {p.member.id for p in a + b}
    names = {p.member.name for p in a + b}
    probs = []
    foreign_ids = {int(x) for x in mi.ball_ids} - mine
    if foreign_ids:
        probs.append(f"{mi.match_id}: ball log has players from other matches {foreign_ids}")
    for n, card in mi.innings_scorecards.items():
        for r in card["batting"] + card["bowling"]:
            if r["name"] not in names:
                probs.append(f"{mi.match_id} inns {n}: foreign player {r['name']}")
    if {p.id for p in mi.players} - mine:
        probs.append(f"{mi.match_id}: foreign player in the XI")
    return probs


@pytest.mark.parametrize("n", [1, 2, 5, 10, 25, 50])
@run_long(900)
async def test_n_simultaneous_matches_complete_and_stay_isolated(n):
    random.seed(1000 + n)
    w = World()
    await w.setup()
    lag = LoopLag()
    meter = Meter()
    meter.start()
    lag.start()
    loop = asyncio.get_running_loop()
    t_setup = loop.time()
    matches = await start_matches(w, n, seed=n, together=True)
    started = loop.time()
    inplay = InPlay()
    inplay.start(matches)
    results = await asyncio.gather(*(w.finish(mi, timeout=600) for mi, *_ in matches), return_exceptions=True)
    play_s = asyncio.get_running_loop().time() - started
    overlap = await inplay.stop()
    await lag.stop()
    m = meter.stop()

    errors = [repr(r) for r in results if isinstance(r, BaseException)]
    problems = []
    for mi, ch, a, b in matches:
        if mi.phase != "finished":
            problems.append(f"{mi.match_id} not finished: {mi.phase}")
        for c in mi.innings_scorecards.values():
            try:
                check_card_consistency(c)
            except AssertionError as e:
                problems.append(f"{mi.match_id} card: {e}")
        problems += isolation_problems(mi, a, b)
        if "Something went wrong" in ch.all_text():
            problems.append(f"{mi.match_id}: match loop crashed")
    rows = await w.db.fetch("SELECT match_id, status, data FROM matches")
    by_id = {r["match_id"]: r for r in rows}
    for mi, ch, a, b in matches:
        r = by_id.get(mi.match_id)
        if r is None or r["status"] != "completed":
            problems.append(f"{mi.match_id}: DB row {r and r['status']}")
            continue
        data = json.loads(r["data"])
        db_ids = {int(p["id"]) for side in ("A", "B") for p in data["teams"][side]["players"]}
        if db_ids != {p.member.id for p in a + b}:
            problems.append(f"{mi.match_id}: DB row has the wrong players")
    profs = await w.db.fetch("SELECT userid, matches_played FROM profiles")
    wrong = [p for p in profs if p["matches_played"] != 1]
    if len(profs) != n * 6 or wrong:
        problems.append(f"profiles: {len(profs)} rows (want {n * 6}), {len(wrong)} with matches_played != 1")
    if w.bot.active_matches:
        problems.append(f"{len(w.bot.active_matches)} matches still active")

    balls = sum(ball_count(mi) for mi, *_ in matches)
    evidence = {"matches": n, "users": n * 6, "servers": len(w.bot.guilds), "balls_played": balls,
                "setup_seconds_all_lobbies": round(started - t_setup, 2),
                "setup_ms_per_lobby": round((started - t_setup) / n * 1000, 1),
                "play_seconds": round(play_s, 2), "balls_per_second": round(balls / play_s, 1) if play_s else None,
                **overlap,
                "loop_lag": lag.summary(), "resources": m, "errors": errors, "problems": problems[:50],
                "store_bookkeeping_entries": {k: len(getattr(w.bot.store, k)) for k in ("_version", "_written", "_finished", "_tasks")}}
    save_evidence(f"concurrency_{n}_matches", evidence)
    assert not errors, errors
    assert not problems, problems[:20]
    assert overlap["peak_matches_in_play_at_once"] == n, overlap   # really simultaneous, not one after another


@run_long(300)
async def test_cancel_one_match_others_continue_and_one_crash_is_contained():
    """Yeet (abandon) one match and make another one's engine raise mid-ball: the rest must finish untouched."""
    random.seed(77)
    w = World()
    await w.setup()
    # never_out + 6 overs: every innings lasts its full length, so both targets are reliably mid-over
    matches = await start_matches(w, 6, overs=6, seed=3, strategy=never_out)
    (victim, vch, *_), (crasher, cch, *_) = matches[0], matches[1]
    await wait_until(lambda: victim.overs >= 1 and crasher.overs >= 1, timeout=30)

    # 1. crash match #2 inside the ball resolution
    original = crasher.game.resolve_ball
    async def boom(*a, **kw):
        raise RuntimeError("injected failure for the audit")
    crasher.game.resolve_ball = boom
    # 2. abandon match #1 while it is mid-over
    await w.cmd("yeet", victim.host, vch)
    # the yeet prompt, not whatever the running match posted after it (corrected in 2.6.0: messages[-1] was
    # only the prompt by timing luck)
    from core.backend.views.yeet_view import YeetMatchView
    prompt = next(m for m in reversed(vch.messages) if isinstance(m.view, YeetMatchView))
    await w.click(prompt, victim.host, "Yes")

    others = matches[2:]
    await asyncio.gather(*(w.finish(mi, timeout=120) for mi, *_ in others))
    await wait_until(lambda: crasher.paused and crasher.pause_reason == "error", timeout=10)
    await wait_until(lambda: victim.phase == "finished", timeout=10)
    assert victim.result["type"] == "abandoned"
    for mi, ch, a, b in others:
        assert mi.phase == "finished" and mi.result["type"] in ("win", "draw", "tie")
        assert not isolation_problems(mi, a, b)
        assert "Something went wrong" not in ch.all_text()
    assert "Something went wrong" in cch.all_text()       # only the crashed match says so
    # the crashed match can be repaired and resumed without touching the others
    crasher.game.resolve_ball = original
    crashed_task = crasher.task
    await w.cmd("resume", crasher.host, cch)
    # the crashed task is already done: wait for the resume to start a new one (after any confirmation)
    await wait_until(lambda: crasher.task is not None and crasher.task is not crashed_task, timeout=20)
    await w.finish(crasher, timeout=120)
    assert crasher.phase == "finished"
    row = await w.db.fetchone("SELECT status FROM matches WHERE match_id = ?", [victim.match_id])
    assert row is None or row["status"] == "abandoned"


@run_long(300)
async def test_restart_with_ten_active_matches_restores_and_finishes_all():
    """Hard crash (kill -9) with 10 matches mid-play; a new process restores all 10 and every one finishes."""
    from test_persistence import _second_world
    from core.backend.persistence import restore_matches
    random.seed(99)
    path = os.path.join(tempfile.mkdtemp(), "bsw.sqlite3")
    w = World(db=SQLiteDB(path))
    await w.setup()
    # never_out + 6 overs: every match is still mid-play when the "crash" happens (3-over random matches
    # can all finish before the snapshot, which tests nothing)
    matches = await start_matches(w, 10, overs=6, seed=9, strategy=never_out)
    await wait_until(lambda: all(mi.overs >= 1 or mi.innings > 1 for mi, *_ in matches), timeout=60)
    # the "kill": snapshot and stop every match task at the same instant (matches here play ~40 balls/s, and
    # flushing one by one first would let them finish), then write the state each match had at that moment
    snap = {mi.channel.id: (mi.match_id, mi.innings) for mi, *_ in matches if mi.phase != "finished"}
    for mi, *_ in matches:
        if mi.task and not mi.task.done():
            mi.task.cancel()
    assert len(snap) == 10, f"only {len(snap)} matches were mid-play at the crash"
    await asyncio.sleep(0.05)
    for mi, *_ in matches:
        await w.bot.store.flush(mi)
    for mi, *_ in matches:
        for p in list(mi.pending_views.values()):
            p.stop()

    w2 = _second_world(w, path)
    for g in w.bot.guilds[1:]:
        w2.bot.guilds.append(g)
    await w2.setup()
    for mi, ch, a, b in matches:
        for p in a + b:
            p.world = w2
    restored = await restore_matches(w2.bot)
    assert restored == len(snap), (restored, len(snap))
    for cid, (mid, inns) in snap.items():
        mi2 = w2.bot.active_matches[cid]
        assert mi2.match_id == mid and mi2.innings >= inns
    # resume all of them at the same time
    resumed = [w2.bot.active_matches[cid] for cid in snap]
    for mi2 in resumed:
        if mi2.paused:
            await w2.cmd("resume", mi2.host, mi2.channel)
    await asyncio.gather(*(w2.finish(mi2, timeout=200) for mi2 in resumed))
    for mi2 in resumed:
        assert mi2.phase == "finished"
        for c in mi2.innings_scorecards.values():
            check_card_consistency(c)
    rows = await w2.db.fetch("SELECT status FROM matches")
    assert sum(r["status"] == "completed" for r in rows) == 10
    left = await w2.db.fetch("SELECT channel_id FROM ongoing_matches")
    assert left == []


@run_long(120)
async def test_double_start_race_creates_one_game():
    """Host presses the lobby Start button and types +start at the same moment (two concurrent run_start calls)."""
    from core.commands.match import run_start
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["H", "A1"], strategy=random_strategy)
    b = make_players(w, ["B0", "B1"], strategy=random_strategy)
    host = a[0].member
    await w.cmd("create", host, ch)
    mi = w.bot.active_matches[ch.id]
    for p in (b[0], a[1], b[1]):
        await w.cmd("join", p, ch)
    await w.cmd("so", host, ch, 10)
    await w.cmd("sd", host, ch, 1)
    mi.match_settings["overs"] = 1
    await w.cmd("toss", host, ch)
    toss = ch.messages[-1]
    await w.click(toss, toss.view.allowed_user, "Heads")
    await asyncio.sleep(0.01)
    bb = ch.messages[-1]
    await w.click(bb, bb.view.allowed_user, "Bat")

    games = []
    from core.backend import game as game_mod
    orig_init = game_mod.Game.__init__
    def spy(self, *a, **kw):
        orig_init(self, *a, **kw)
        games.append(self)
    game_mod.Game.__init__ = spy
    try:
        r1, r2 = await asyncio.gather(run_start(w.bot, mi, ch, host), run_start(w.bot, mi, ch, host))
    finally:
        game_mod.Game.__init__ = orig_init
    starts = sum("Starting match!" in m.text() for m in ch.messages)
    running = mi.task.get_coro().cr_frame.f_locals.get("self") if mi.task and mi.task.get_coro().cr_frame else None
    save_evidence("double_start_race", {"run_start_results": [r1, r2], "starting_messages": starts,
                                        "game_objects_created": len(games),
                                        "mi_game_is_the_running_game": running is mi.game})
    assert starts == 1 and len(games) == 1, (r1, r2, starts, len(games))
    await w.finish(mi, timeout=60)


@run_long(120)
async def test_double_start_consequence_live_scorecard_and_saved_state():
    """After a double start: does the live website card / saved resume state still add up to the real score?"""
    from core.commands.match import run_start
    from core.backend.persistence import build_public
    from harness import never_out
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["H", "A1"], strategy=never_out)
    b = make_players(w, ["B0", "B1"], strategy=never_out)
    host = a[0].member
    await w.cmd("create", host, ch)
    mi = w.bot.active_matches[ch.id]
    for p in (b[0], a[1], b[1]):
        await w.cmd("join", p, ch)
    await w.cmd("so", host, ch, 10)
    await w.cmd("sd", host, ch, 1)
    await w.cmd("toss", host, ch)
    toss = ch.messages[-1]
    await w.click(toss, toss.view.allowed_user, "Heads")
    await asyncio.sleep(0.01)
    bb = ch.messages[-1]
    await w.click(bb, bb.view.allowed_user, "Bat")
    await asyncio.gather(run_start(w.bot, mi, ch, host), run_start(w.bot, mi, ch, host))
    await wait_until(lambda: mi.overs >= 1, timeout=30)
    live = build_public(mi)["innings"][-1]
    bat_sum = sum(r["runs"] for r in live["batting"])
    state = mi.to_state(mi.game.teams)
    saved_runs = sum(r["runs"] for r in state["teams"][mi.batting_turn].values())
    save_evidence("double_start_consequence", {"real_score": mi.score, "website_live_card_runs": live["runs"],
                                               "website_batting_rows_sum": bat_sum,
                                               "saved_state_batter_runs_sum": saved_runs})
    mi.match_abandoned = True
    mi.interrupt.set()
    assert bat_sum + live["extras"] == mi.score, "live website card does not add up after a double start"
    assert saved_runs + mi.extras == mi.score, "saved per-player figures are wrong after a double start"


@run_long(120)
async def test_same_user_joins_two_lobbies_at_the_same_moment():
    w = World()
    await w.setup()
    ch1, ch2 = w.channel(), w.channel()
    hosts = make_players(w, ["H1", "H2"])
    p = make_players(w, ["Racer"])[0]
    await w.cmd("create", hosts[0], ch1)
    await w.cmd("create", hosts[1], ch2)
    await asyncio.gather(w.cmd("join", p, ch1), w.cmd("join", p, ch2))
    inside = [cid for cid, mi in w.bot.active_matches.items() if p.member in mi.players]
    assert len(inside) == 1, inside


@run_long(120)
async def test_simultaneous_toss_requests_give_one_toss():
    """Both captains press Toss at once (button + command)."""
    from core.commands.match import run_toss
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["H", "A1"])
    b = make_players(w, ["B0", "B1"])
    await w.cmd("create", a[0], ch)
    for p in (b[0], a[1], b[1]):
        await w.cmd("join", p, ch)
    mi = w.bot.active_matches[ch.id]
    await asyncio.gather(run_toss(mi, ch, mi.teamA_captain), run_toss(mi, ch, mi.teamB_captain))
    prompts = [m for m in ch.messages if "Toss time" in m.text()]
    save_evidence("simultaneous_toss", {"toss_prompts": len(prompts)})
    assert len(prompts) == 1, f"{len(prompts)} toss prompts are open at once"


@run_long(600)
async def test_sustained_load_memory_and_bookkeeping_growth():
    """Four waves of 25 matches on one bot. Memory and per-match bookkeeping should return to a baseline."""
    random.seed(5)
    w = World()
    await w.setup()
    # Corrected after the audit: the fix keeps the ids of the last FINISHED_REMEMBERED finished matches on
    # purpose (so a late save of a finished match is refused). A cap of 1000 can't be seen with 100 matches,
    # so the cap is lowered here to prove it holds (asserted below), instead of a fixed "< 100".
    cap = 30
    w.bot.store.FINISHED_REMEMBERED = cap
    waves = []
    meter = Meter()
    meter.start()
    import gc
    for wave in range(4):
        matches = await start_matches(w, 25, size=2, overs=2, seed=wave)
        await asyncio.gather(*(w.finish(mi, timeout=300) for mi, *_ in matches))
        await asyncio.sleep(1.0)      # let views time out (decision_timeout etc. are < 1 s in the test config)
        gc.collect()
        st = w.bot.store
        waves.append({"wave": wave + 1, "matches_finished_total": (wave + 1) * 25,
                      "rss_mb": round(meter.proc.memory_info().rss / 2**20, 1) if meter.proc else None,
                      "asyncio_tasks": len(asyncio.all_tasks()),
                      "store._version": len(st._version), "store._written": len(st._written),
                      "store._finished": len(st._finished), "store._tasks": len(st._tasks),
                      "bot.recent_matches": len(w.bot.recent_matches)})
    m = meter.stop()
    save_evidence("sustained_load", {"waves": waves, "resources": m})
    # bookkeeping that grows by one entry per finished match, forever, is a slow leak in a long-running bot
    assert waves[-1]["store._version"] < 100, waves[-1]
    assert all(x["store._finished"] <= cap for x in waves), waves         # bounded, never one per match for ever
