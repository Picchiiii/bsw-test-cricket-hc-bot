"""Regression tests for the bugs found in the December 2026 QA audit (docs/BUG_FIX_PRIORITY.md) and fixed in 2.5.1.

Each test fails on 2.5.0 and passes after the fix (docs/BUG_FIX_LOG.md). The audit's own reproductions stay in
tests/audit/ (run with BSW_AUDIT=1); these are the fast versions that run with every change.
"""
import asyncio
import json
import os
import random
import tempfile
import time

import discord

from harness import World, make_players, never_out, random_strategy, wait_until
from util import run, check_card_consistency
from core.backend.persistence import restore_matches
from core.backend.turso.db import SQLiteDB
from core.config import config


async def lobby_ready(w, ch, strategy=None, names_a=("H", "A1"), names_b=("B0", "B1")):
    a = make_players(w, list(names_a), strategy=strategy or random_strategy)
    b = make_players(w, list(names_b), strategy=strategy or random_strategy)
    await w.cmd("create", a[0], ch)
    for p in [b[0]] + a[1:] + b[1:]:
        await w.cmd("join", p, ch)
    mi = w.bot.active_matches[ch.id]
    await w.cmd("so", a[0], ch, 10)
    await w.cmd("sd", a[0], ch, 1)
    mi.match_settings["overs"] = 1
    return mi, a, b


async def do_toss(w, ch, choice="Bat"):
    await w.cmd("toss", w.bot.active_matches[ch.id].host, ch)
    toss = ch.messages[-1]
    await w.click(toss, toss.view.allowed_user, "Heads")
    await asyncio.sleep(0.01)
    bb = ch.messages[-1]
    winner = bb.view.allowed_user
    await w.click(bb, winner, choice)
    return winner


def stop(mi):
    mi.match_abandoned = True
    mi.interrupt.set()
    mi.resume_event.set()


# ───────────────────────────────────────────── BUG-01: the same match started twice at once

@run
async def test_two_starts_at_once_create_one_game():
    from core.commands.match import run_start
    from core.backend import game as game_mod
    w = World()
    await w.setup()
    ch = w.channel()
    mi, a, b = await lobby_ready(w, ch, strategy=never_out)
    await do_toss(w, ch)
    games = []
    orig_init = game_mod.Game.__init__

    def spy(self, *args, **kw):
        orig_init(self, *args, **kw)
        games.append(self)
    game_mod.Game.__init__ = spy
    try:
        r1, r2 = await asyncio.gather(run_start(w.bot, mi, ch, mi.host), run_start(w.bot, mi, ch, mi.host))
    finally:
        game_mod.Game.__init__ = orig_init
    assert sum("Starting match!" in m.text() for m in ch.messages) == 1
    assert len(games) == 1 and mi.game is games[0]
    assert sorted([r1 or "", r2 or ""]) == ["", "The match is already starting."]
    # the engine that plays is the one the live card and the saved state read
    await wait_until(lambda: mi.score > 0, timeout=10)
    card = mi.game.build_innings_card()
    check_card_consistency(card)
    assert card["runs"] == mi.score
    await w.finish(mi, timeout=60)
    for c in mi.innings_scorecards.values():
        check_card_consistency(c)


@run
async def test_double_click_on_start_button_starts_once():
    from core.backend.views.match_view import JoinMatchView
    w = World()
    await w.setup()
    ch = w.channel()
    mi, a, b = await lobby_ready(w, ch)
    await do_toss(w, ch)
    lobby_msg = next(m for m in ch.messages if isinstance(m.view, JoinMatchView))
    btn = lobby_msg.view.find(label="Start")
    clicks = [discord.Interaction(user=mi.host, channel=ch, client=w.bot, message=lobby_msg) for _ in range(2)]
    await asyncio.gather(*(btn.callback(i) for i in clicks))
    assert sum("Starting match!" in m.text() for m in ch.messages) == 1
    stop(mi)


@run
async def test_a_failed_start_can_be_retried():
    """The start flag is released when the start is refused after the checks (here: maintenance mode)."""
    from core.commands.match import run_start
    w = World()
    await w.setup()
    ch = w.channel()
    mi, a, b = await lobby_ready(w, ch, strategy=never_out)
    await do_toss(w, ch)
    w.bot.maintenance.maint = {"on": True}
    try:
        problem = await run_start(w.bot, mi, ch, mi.host)
    finally:
        w.bot.maintenance.maint = {}
    assert problem and not mi.starting and not mi.game_started
    assert await run_start(w.bot, mi, ch, mi.host) is None and mi.game_started
    stop(mi)


# ───────────────────────────────────────────── BUG-02 / BUG-03: '²' in a DM

@run
async def test_superscript_digit_is_refused_and_the_player_can_answer_again():
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=never_out)
    b = make_players(w, ["B0", "B1"], strategy=never_out)
    state = {"sent": False, "refused": 0}

    def strat(role, player, mi):
        if role == "batsman" and not state["sent"]:
            state["sent"] = True
            return "²"
        return never_out(role, player, mi)

    def retry(player):
        def on_dm(msg):
            if "Only numbers from" in (msg.content or ""):
                state["refused"] += 1
                m = player.member
                reply = discord.Message(channel=m.dm_channel, author=m, content="2")
                asyncio.get_event_loop().call_later(0.005, w.bot.dispatch, "message", reply)
        return on_dm
    for p in a + b:
        p.strategy = strat
        p.member.dm_channel.listeners.append(retry(p))
    mi = await w.setup_match(ch, a, b, overs=1, days=1)
    await wait_until(lambda: state["sent"] and mi.ball_log, timeout=10)
    first = mi.ball_log[0]
    stop(mi)
    assert state["refused"] == 1
    assert first[-1] != "A" and not mi.afk_strikes, first        # not a missed (AFK) ball


@run
async def test_early_superscript_digit_does_not_crash_the_match():
    from harness import prompt_role
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=never_out)
    b = make_players(w, ["B0", "B1"], strategy=never_out)
    mi = await w.setup_match(ch, a, b, overs=1, days=1, bat_first="A")
    fired = {"n": 0}

    def instant(msg):
        if prompt_role(msg) == "bowler" and fired["n"] == 0:
            fired["n"] += 1
            bowler = msg.channel.recipient
            reply = discord.Message(channel=bowler.dm_channel, author=bowler, content="²")
            reply.created_at = msg.created_at
            # as on real Discord: the reply arrives after the bot's send has yielded
            asyncio.get_event_loop().call_soon(w.bot.dispatch, "message", reply)
    for p in b:
        p.member.dm_channel.listeners.insert(0, instant)
    await wait_until(lambda: fired["n"] > 0, timeout=10)
    await asyncio.sleep(0.3)
    crashed = "Something went wrong" in ch.all_text()
    stop(mi)
    assert not crashed and mi.pause_reason != "error"


def test_pick_value_accepts_exactly_what_int_can_read():
    from core.backend.game import _PickWaiter

    class M:
        def __init__(self, content):
            self.content = content
    for text, value in [("0", 0), ("6", 6), (" 4 ", 4), ("٣", 3), ("7", None), ("²", None), ("①", None),
                        ("-1", None), ("3.5", None), ("", None), ("99999999999999999999", None)]:
        assert _PickWaiter.pick_value(M(text)) == value, text


# ───────────────────────────────────────────── BUG-04: the toss

@run
async def test_decided_toss_cannot_be_redone_by_a_captain():
    w = World()
    await w.setup()
    ch = w.channel()
    mi, a, b = await lobby_ready(w, ch)
    winner = await do_toss(w, ch, "Bat")
    loser = mi.teamB_captain if winner == mi.teamA_captain else mi.teamA_captain
    decided = (mi.toss_winner, mi.batting_turn)
    for who in (loser, mi.host):
        await w.cmd("toss", who, ch)
        assert "already done" in ch.messages[-1].text()
        assert (mi.toss_winner, mi.batting_turn) == decided
    # a captain change makes a new toss possible (the toss winner no longer leads a team)
    side = mi.side_of(winner)
    other = next(p for p in mi.team(side) if p != winner)
    await w.cmd("cc", mi.host, ch, side, other)
    await w.cmd("toss", mi.host, ch)
    assert "Toss time" in ch.messages[-1].text()


@run
async def test_two_tosses_at_once_open_one_prompt():
    w = World()
    await w.setup()
    ch = w.channel()
    mi, a, b = await lobby_ready(w, ch)
    before = len(ch.messages)
    await asyncio.gather(w.cmd("toss", mi.teamA_captain, ch), w.cmd("toss", mi.teamB_captain, ch))
    new = [m for m in ch.messages[before:]]
    assert sum("Toss time" in m.text() for m in new) == 1
    assert sum("already in progress" in m.text() for m in new) == 1


@run
async def test_toss_can_be_run_again_after_it_timed_out():
    """Unchanged behaviour: nobody called (or nobody chose) in time → the toss can be run again."""
    w = World()
    await w.setup()
    ch = w.channel()
    mi, a, b = await lobby_ready(w, ch)
    await w.cmd("toss", mi.host, ch)
    assert mi.toss_in_progress
    await wait_until(lambda: not mi.toss_in_progress, timeout=5)      # decision_timeout is 0.3 s in tests
    await w.cmd("toss", mi.host, ch)
    assert "Toss time" in ch.messages[-1].text()
    # and after the call, when the bat/bowl choice times out
    toss = ch.messages[-1]
    await w.click(toss, toss.view.allowed_user, "Heads")
    await wait_until(lambda: not mi.toss_in_progress and mi.toss_winner is None, timeout=5)
    await w.cmd("toss", mi.host, ch)
    assert "Toss time" in ch.messages[-1].text()


# ───────────────────────────────────────────── BUG-05: shop purchases at the same moment

async def shopper(w, ch, name):
    p = make_players(w, [name])[0]
    await w.cmd("daily", p, ch)
    await w.db.execute("UPDATE profiles SET coins = 100000 WHERE userid = ?", [str(p.member.id)])
    return p


@run
async def test_same_item_bought_twice_at_once_is_charged_once():
    from core.economy.shop import ITEMS
    w = World()
    await w.setup()
    ch = w.channel()
    p = await shopper(w, ch, "Shopper")
    item = min(ITEMS, key=lambda i: i["price"])
    await asyncio.gather(w.cmd("buy", p, ch, item_name=item["id"]), w.cmd("buy", p, ch, item_name=item["id"]))
    row = await w.db.fetchone("SELECT coins, inventory FROM profiles WHERE userid = ?", [str(p.member.id)])
    assert 100000 - row["coins"] == item["price"]
    assert json.loads(row["inventory"]) == [item["id"]]
    assert "already own" in ch.all_text()


@run
async def test_two_items_bought_at_once_are_both_kept():
    from core.economy.shop import ITEMS
    w = World()
    await w.setup()
    ch = w.channel()
    p = await shopper(w, ch, "Shopper2")
    two = sorted(ITEMS, key=lambda i: i["price"])[:2]
    await asyncio.gather(*(w.cmd("buy", p, ch, item_name=i["id"]) for i in two))
    row = await w.db.fetchone("SELECT coins, inventory FROM profiles WHERE userid = ?", [str(p.member.id)])
    assert sorted(json.loads(row["inventory"])) == sorted(i["id"] for i in two)
    assert 100000 - row["coins"] == sum(i["price"] for i in two)


# ───────────────────────────────────────────── BUG-06 / BUG-11: team names and mentions

@run
async def test_no_message_can_ping_everyone_or_roles_by_default():
    w = World()
    await w.setup()
    assert w.bot.allowed_mentions is not None
    assert w.bot.allowed_mentions.kwargs["everyone"] is False and w.bot.allowed_mentions.kwargs["roles"] is False
    assert w.bot.allowed_mentions.kwargs["users"] is True
    from core.tournament import manager
    assert manager.ROLE_PINGS.kwargs == {"everyone": False, "roles": True, "users": True}


@run
async def test_team_names_are_stored_clean():
    w = World()
    await w.setup()
    ch = w.channel()
    host = make_players(w, ["Host"])[0]
    await w.cmd("create", host, ch)
    mi = w.bot.active_matches[ch.id]
    await w.cmd("ctn", host, ch, "A", new_name="Mumbai_Indians")
    assert mi.team_settings["Team A name"] == "Mumbai_Indians"          # no backslash
    await w.cmd("ctn", host, ch, "B", new_name="@everyone")
    assert mi.team_settings["Team B name"] == "everyone"
    assert "@everyone" not in ch.messages[-1].text()
    await w.cmd("ctn", host, ch, "B", new_name="<@123> `x`")
    assert mi.team_settings["Team B name"] == "123 x"
    await w.cmd("ctn", host, ch, "B", new_name="@@@")
    assert "Please give a team name" in ch.messages[-1].text()


# ───────────────────────────────────────────── BUG-07: a match whose channel is gone after a restart

async def crash_with_saved_match(path):
    w = World(db=SQLiteDB(path))
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=never_out)
    b = make_players(w, ["B0", "B1"], strategy=never_out)
    mi = await w.setup_match(ch, a, b, overs=10, days=2)
    await wait_until(lambda: mi.overs >= 1, timeout=20)
    await w.bot.store.flush(mi)
    mi.task.cancel()
    try:
        await mi.task
    except asyncio.CancelledError:
        pass
    return w, ch, mi


@run
async def test_deleted_channel_closes_the_website_row():
    from test_persistence import _second_world
    path = os.path.join(tempfile.mkdtemp(), "bsw.sqlite3")
    w, ch, mi = await crash_with_saved_match(path)
    w2 = _second_world(w, path)
    del w2.bot.channels[ch.id]                   # deleted while the bot was offline
    await w2.setup()
    assert await restore_matches(w2.bot) == 0
    row = await w2.db.fetchone("SELECT status, data, ended_at FROM matches WHERE match_id = ?", [mi.match_id])
    assert row["status"] == "abandoned" and row["ended_at"]
    assert json.loads(row["data"])["status"] == "abandoned"        # /api/match reads the snapshot
    assert await w2.db.fetch("SELECT channel_id FROM ongoing_matches") == []


@run
async def test_network_error_at_start_up_keeps_the_saved_match():
    from test_persistence import _second_world
    path = os.path.join(tempfile.mkdtemp(), "bsw.sqlite3")
    w, ch, mi = await crash_with_saved_match(path)
    w2 = _second_world(w, path)
    del w2.bot.channels[ch.id]

    async def offline(cid):
        raise ConnectionError("Discord is unreachable")
    w2.bot.fetch_channel = offline
    await w2.setup()
    assert await restore_matches(w2.bot) == 0
    assert len(await w2.db.fetch("SELECT channel_id FROM ongoing_matches")) == 1      # kept for the next start
    row = await w2.db.fetchone("SELECT status FROM matches WHERE match_id = ?", [mi.match_id])
    assert row["status"] == "live"


# ───────────────────────────────────────────── BUG-08 / BUG-12: persistence store

@run
async def test_flush_waits_without_polling():
    from core.backend import persistence
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=never_out)
    b = make_players(w, ["B0", "B1"], strategy=never_out)
    mi = await w.setup_match(ch, a, b, overs=10, days=2)
    await wait_until(lambda: mi.overs >= 1, timeout=20)
    calls = {"n": 0}
    orig = persistence.asyncio.sleep

    async def counting(delay, *args):
        # asyncio.sleep is shared by the whole program: count only the calls made by Store.flush itself
        import sys
        if sys._getframe(1).f_code is persistence.Store.flush.__code__:
            calls["n"] += 1
        return await orig(delay, *args)
    timings = []
    persistence.asyncio.sleep = counting
    try:
        for _ in range(5):
            mi.score += 0                     # a new snapshot each time (the writer may be mid-pause)
            t0 = time.perf_counter()
            await w.bot.store.flush(mi)
            timings.append(time.perf_counter() - t0)
    finally:
        persistence.asyncio.sleep = orig
    row = await w.db.fetchone("SELECT channel_id FROM ongoing_matches WHERE channel_id = ?", [ch.id])
    stop(mi)
    assert row is not None
    assert calls["n"] == 0, f"flush polled with asyncio.sleep {calls['n']} times"
    assert max(timings) < 0.5, timings          # an urgent flush cuts the writer's 1 s pause short


@run
async def test_store_forgets_finished_matches():
    random.seed(3)
    w = World()
    await w.setup()
    matches = []
    for i in range(4):
        ch = w.channel(f"m{i}")
        a = make_players(w, [f"A{i}0", f"A{i}1"], strategy=random_strategy)
        b = make_players(w, [f"B{i}0", f"B{i}1"], strategy=random_strategy)
        matches.append(await w.setup_match(ch, a, b, overs=2, days=1))
    await asyncio.gather(*(w.finish(mi, timeout=60) for mi in matches))
    st = w.bot.store
    for name in ("_version", "_written", "_pending", "_tasks", "_wake", "_progress"):
        assert len(getattr(st, name)) == 0, (name, getattr(st, name))
    assert not st._urgent
    assert all(mi.match_id in st._finished for mi in matches)
    # a late save of a finished match is refused and does not bring its resume state back
    assert st.schedule(matches[0]) is None
    await asyncio.sleep(0.05)
    assert await w.db.fetch("SELECT channel_id FROM ongoing_matches") == []


def test_finished_ids_are_bounded():
    from core.backend.persistence import Store
    st = Store(db=None)
    st.FINISHED_REMEMBERED = 5
    for i in range(12):
        st._mark_finished(f"m{i}")
    assert list(st._finished) == [f"m{i}" for i in range(7, 12)]


# ───────────────────────────────────────────── BUG-13: recent_matches

@run
async def test_recent_matches_are_bounded():
    random.seed(4)
    old = config.game.get("recent_matches_kept")
    config.game["recent_matches_kept"] = 2
    try:
        w = World()
        await w.setup()
        chans = []
        for i in range(3):
            ch = w.channel(f"r{i}")
            a = make_players(w, [f"RA{i}0", f"RA{i}1"], strategy=random_strategy)
            b = make_players(w, [f"RB{i}0", f"RB{i}1"], strategy=random_strategy)
            mi = await w.setup_match(ch, a, b, overs=2, days=1)
            await w.finish(mi, timeout=60)
            chans.append(ch)
        assert list(w.bot.recent_matches) == [chans[1].id, chans[2].id]
        await w.cmd("scorecard", w.bot.recent_matches[chans[2].id].host, chans[2])
        assert "No innings" not in chans[2].messages[-1].text()
    finally:
        if old is None:
            config.game.pop("recent_matches_kept", None)
        else:
            config.game["recent_matches_kept"] = old


# ───────────────────────────────────────────── BUG-09: the bot is removed from a server

@run
async def test_matches_of_a_removed_server_are_abandoned_others_go_on():
    w = World()
    await w.setup()
    ch1 = w.channel("gone")
    a = make_players(w, ["G0", "G1"], strategy=never_out)
    b = make_players(w, ["G2", "G3"], strategy=never_out)
    gone = await w.setup_match(ch1, a, b, overs=10, days=2)
    other_guild = discord.Guild("Other Server")
    w.bot.guilds.append(other_guild)
    old_guild, w.guild = w.guild, other_guild
    try:
        ch2 = w.channel("stays")
        c = make_players(w, ["S0", "S1"], strategy=never_out)
        d = make_players(w, ["S2", "S3"], strategy=never_out)
        stays = await w.setup_match(ch2, c, d, overs=10, days=1, innings_overs=1)
    finally:
        w.guild = old_guild
    await wait_until(lambda: gone.overs >= 1, timeout=20)
    w.bot.guilds.remove(old_guild)
    await w.bot.fire("on_guild_remove", old_guild)
    # abandon() marks the match finished, then awaits its messages before yeet() removes it: wait for both
    await wait_until(lambda: gone.phase == "finished" and ch1.id not in w.bot.active_matches, timeout=10)
    assert gone.result["type"] == "abandoned" and ch1.id not in w.bot.active_matches
    row = await w.db.fetchone("SELECT status FROM matches WHERE match_id = ?", [gone.match_id])
    assert row is None or row["status"] == "abandoned"
    await w.finish(stays, timeout=60)
    assert stays.result["type"] in ("win", "draw", "tie")


# ───────────────────────────────────────────── BUG-16: tests never see the production credentials

def test_importing_the_database_module_does_not_load_dotenv():
    import core.backend.turso.db as db
    assert not hasattr(db, "load_dotenv")
    assert not os.getenv("TURSO_DATABASE_URL")


# ───────────────────────────────────────────── BUG-19: "1 wickets remaining"

@run
async def test_situation_text_uses_singular_for_one():
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["P0", "P1"], strategy=never_out)
    b = make_players(w, ["Q0", "Q1"], strategy=never_out)
    mi = await w.setup_match(ch, a, b, overs=10, days=1, innings_overs=1)
    await wait_until(lambda: mi.innings == 4 and mi.phase == "innings" and mi.target, timeout=30)
    from core.backend.checks import GameChecks
    saved = (mi.score, mi.wickets, mi.retired_not_out)
    limit = GameChecks.all_out_limit(mi)
    mi.score, mi.wickets, mi.retired_not_out = mi.target - 1, limit - 1, 0     # 1 run and 1 wicket left
    text = mi.game.lead_trail_or_target()
    mi.score, mi.wickets, mi.retired_not_out = saved
    stop(mi)
    assert "need 1 more run to win, with 1 wicket remaining." in text, text
