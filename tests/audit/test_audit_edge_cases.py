"""Audit: unusual Discord situations — deleted channels, players who left, the bot leaving, odd names."""
import asyncio
import json
import os
import random
import tempfile

from harness import World, make_players, random_strategy, never_out, wait_until
from util import run, check_card_consistency
from audit_util import save_evidence
from core.backend.turso.db import SQLiteDB
from core.backend.persistence import restore_matches, build_public


async def crash(mi):
    if mi.task and not mi.task.done():
        mi.task.cancel()
        try:
            await mi.task
        except asyncio.CancelledError:
            pass


@run
async def test_match_channel_deleted_during_downtime_leaves_no_ghost_live_match():
    from test_persistence import _second_world
    path = os.path.join(tempfile.mkdtemp(), "bsw.sqlite3")
    w = World(db=SQLiteDB(path))
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=never_out)
    b = make_players(w, ["B0", "B1"], strategy=never_out)
    mi = await w.setup_match(ch, a, b, overs=10, days=2)
    await wait_until(lambda: mi.overs >= 1, timeout=20)
    await w.bot.store.flush(mi)
    await crash(mi)
    w2 = _second_world(w, path)
    del w2.bot.channels[ch.id]                 # the channel was deleted while the bot was offline
    await w2.setup()
    n = await restore_matches(w2.bot)
    row = await w2.db.fetchone("SELECT status FROM matches WHERE match_id = ?", [mi.match_id])
    ongoing = await w2.db.fetch("SELECT channel_id FROM ongoing_matches")
    save_evidence("ghost_live_match", {"restored": n, "matches_row_status": row and row["status"],
                                       "ongoing_rows_left": len(ongoing)})
    assert n == 0 and not ongoing
    assert row["status"] != "live", "the website keeps showing a live match that can never continue"


@run
async def test_restore_when_a_player_left_the_server():
    """A player in the XI left the server (and the bot can't fetch them) while the bot was down."""
    from test_persistence import _second_world
    path = os.path.join(tempfile.mkdtemp(), "bsw.sqlite3")
    w = World(db=SQLiteDB(path))
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1", "A2"], strategy=never_out)
    b = make_players(w, ["B0", "B1", "B2"], strategy=never_out)
    mi = await w.setup_match(ch, a, b, overs=10, days=2, innings_overs=2)
    await wait_until(lambda: mi.overs >= 1 and mi.phase == "innings" and mi.batting_order, timeout=20)
    await w.bot.store.flush(mi)
    # a player who has already batted in this innings (on strike or out) leaves the server
    gone = next(p for p in mi.players if p.id in mi.batting_order)
    await crash(mi)
    w2 = _second_world(w, path)
    w.guild.members.remove(gone)
    w2.bot.users.pop(gone.id, None)
    await w2.setup()
    for p in a + b:
        p.world = w2
    assert await restore_matches(w2.bot) == 1
    mi2 = w2.bot.active_matches[ch.id]
    await w2.cmd("resume", mi2.host if mi2.host is not None else a[0], ch)
    try:
        await w2.finish(mi2, timeout=60)
        finished = mi2.phase == "finished"
    except Exception as e:
        finished = f"{type(e).__name__}: {e}"
    crashed = "Something went wrong" in ch.all_text()
    save_evidence("restore_missing_member", {"finished": finished, "crashed": crashed,
                                             "team_sizes_after_restore": [len(mi2.teamA), len(mi2.teamB)]})
    assert finished is True and not crashed
    for c in mi2.innings_scorecards.values():
        check_card_consistency(c)


@run
async def test_bot_removed_from_server_mid_match():
    """on_guild_remove during play: what happens to the running match and its website row?"""
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=never_out)
    b = make_players(w, ["B0", "B1"], strategy=never_out)
    mi = await w.setup_match(ch, a, b, overs=10, days=2)
    await wait_until(lambda: mi.overs >= 1, timeout=20)
    w.bot.guilds.remove(w.guild)
    await w.bot.fire("on_guild_remove", w.guild)
    await asyncio.sleep(0.5)
    still_active = ch.id in w.bot.active_matches and not mi.match_abandoned
    save_evidence("bot_removed_mid_match", {"match_still_running": still_active, "phase": mi.phase})
    mi.match_abandoned = True
    mi.interrupt.set()
    assert not still_active, "the match keeps running (DMing players) after the bot was removed from the server"


@run
async def test_team_names_are_stored_with_markdown_backslashes():
    """+ctn stores discord.utils.escape_markdown(name): the website, image and match sheet show the backslashes."""
    w = World()
    await w.setup()
    ch = w.channel()
    host = make_players(w, ["Host"])[0]
    await w.cmd("create", host, ch)
    await w.cmd("ctn", host, ch, "A", new_name="Mumbai_Indians")
    mi = w.bot.active_matches[ch.id]
    stored = mi.team_settings["Team A name"]
    save_evidence("team_name_backslash", {"typed": "Mumbai_Indians", "stored": stored})
    assert stored == "Mumbai_Indians", f"stored as {stored!r}: shown with a backslash on the website and in images"


@run
async def test_host_can_be_substituted_out_of_their_own_lobby():
    """EC-05, corrected after the audit. The audit version asserted that a host who subs themself out must
    stop being host. That is not the rule: docs/PLAYER_GUIDE.md ("The host stays the host") says the host
    keeps hosting after a substitution. This checks the documented rule instead: the substitute plays,
    the old player is out of the team, and the host is unchanged."""
    w = World()
    await w.setup()
    ch = w.channel()
    p = make_players(w, ["Host", "B0", "A1", "B1"])
    await w.cmd("create", p[0], ch)
    for x in p[1:]:
        await w.cmd("join", x, ch)
    mi = w.bot.active_matches[ch.id]
    newbie = make_players(w, ["Newbie"])[0]
    await w.cmd("sub", p[0], ch, p[0].member, newbie.member)
    await asyncio.sleep(0.05)
    save_evidence("host_subbed_out", {"host_in_players": p[0].member in mi.players,
                                      "newbie_in_players": newbie.member in mi.players,
                                      "host_unchanged": mi.host == p[0].member})
    assert newbie.member in mi.players, "the substitute did not take the place"
    assert p[0].member not in mi.players, "the outgoing player is still in the team"
    assert mi.host == p[0].member, "the host must stay the host (PLAYER_GUIDE: 'The host stays the host')"


@run
async def test_dm_closed_mid_match_and_all_players_afk_finishes():
    """Everyone stops answering: AFK rules must still bring the match to an end (no hang)."""
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=lambda r, p, m: None)
    b = make_players(w, ["B0", "B1"], strategy=lambda r, p, m: None)
    for p in a:
        p.member.forbidden_dm = True
    mi = await w.setup_match(ch, a, b, overs=10, days=1, innings_overs=1)
    await w.finish(mi, timeout=60)
    assert mi.phase == "finished"
    for c in mi.innings_scorecards.values():
        check_card_consistency(c)
