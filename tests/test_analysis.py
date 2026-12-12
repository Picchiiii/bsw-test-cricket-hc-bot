"""+analysis (input analysis) and the Bat / Bowl buttons on the live scoreboard."""
import asyncio
import json

import discord

from harness import World, make_players, wait_until
from util import run
from core.backend import analysis as an
from core.backend.views.utilites_view import LiveScoreView


class Pattern:
    """Batters: 6, 6, 6, 2 … (predictable); bowlers: 1, then 6 every 5th ball (takes a wicket now and then)."""

    def __init__(self):
        self.n = {}

    def __call__(self, role, player, mi):
        k = (role, player.member.id)
        self.n[k] = self.n.get(k, 0) + 1
        i = self.n[k]
        if role == "bowler":
            return 6 if i % 5 == 0 else 1
        return 2 if i % 4 == 0 else 6


def last(ch):
    return ch.messages[-1].text()


async def stop(w, mi):
    mi.match_abandoned = True
    mi.interrupt.set()
    mi.resume_event.set()
    try:
        await asyncio.wait_for(mi.task, 10)
    except Exception:
        pass


def test_analyse_finds_a_favourite_number_repeats_and_follow_ups():
    # a batter who picks 6 again and again and is out on it twice
    seq = []
    for i in range(30):
        pick = 6 if i % 3 else 2
        code = "W" if i in (10, 20) else str(pick)
        seq.append([1, pick, 6 if code == "W" else 1, code])
    seq.append([1, None, 3, "A"])
    a = an.analyse([seq], "bat")
    assert a["inputs"] == 30 and a["afk"] == 1 and a["matches"] == 1
    assert a["favourite"] == 6 and round(a["favourite_share"], 2) == 0.67
    assert a["outs"] == 2 and a["outs_on"][6] == 2
    assert a["repeat_rate"] > 0.3 and a["variety"] < 60
    text = " ".join(an.tips(a))
    assert "You pick **6**" in text and "repeat your last number" in text and "out most on **6**" in text
    assert "You missed **1** ball" in text
    assert an.style_of(a).startswith("Attacking")
    # too few balls: numbers but no tips
    assert an.tips(an.analyse([seq[:5]], "bat"), 12) == []
    # a bowler: no-balls and wicket numbers; a 5th-dot out isn't the bowler's wicket
    bowl = [[1, 3, 3, "W"], [1, 0, 2, "NB"], [1, 4, 0, "W"], [1, 5, 1, "1"]] * 4
    b = an.analyse([bowl], "bowl")
    assert b["outs"] == 4 and b["outs_on"] == {1: 0, 2: 0, 3: 4, 4: 0, 5: 0, 6: 0, 0: 0}
    # each no-ball costs 1 plus the batter's number (2 here) since 2.6.0; the four "1"s add 4
    assert b["no_balls"] == 4 and b["runs"] == 4 * (1 + 2) + 4
    btips = " ".join(an.tips(b, 12))
    assert "no-balls" in btips and "best wicket-taking number is **3**" in btips


@run
async def test_scoreboard_bat_and_bowl_buttons_show_the_last_six_inputs():
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1", "A2"], strategy=Pattern())
    b = make_players(w, ["B0", "B1", "B2"], strategy=Pattern())
    mi = await w.setup_match(ch, a, b, overs=10, days=3)
    await wait_until(lambda: len(mi.ball_log) >= 11, timeout=20)
    await stop(w, mi)                      # freeze the match so the lists don't move while we look
    board = next(m for m in reversed(ch.messages) if isinstance(m.view, LiveScoreView))
    labels = [getattr(c, "label", None) for c in board.view.children]
    assert "Bat" in labels and "Bowl" in labels
    spectator = make_players(w, ["Watcher"])[0]
    inter = await w.click(board, spectator, "Bat")
    sent = inter.response.sent[-1]
    assert sent["ephemeral"], "only the person who pressed sees it"
    e = sent["embed"]
    assert "last 6 batting inputs" in e.title
    lines = e.description.splitlines()
    assert 1 <= len(lines) <= 6 and all("picked" in ln or "AFK" in ln for ln in lines)
    inter = await w.click(board, spectator, "Bowl")
    e = inter.response.sent[-1]["embed"]
    assert "bowling inputs" in e.title and len(e.description.splitlines()) <= 6
    # the wicket ball is marked in the bowler's list
    from core.ui.match_info import recent_inputs_embed
    wickets = [x for x in mi.ball_log if x[7] == "W"]
    assert wickets, "the pattern takes a wicket within 11 balls"
    bowler_ix = wickets[-1][4]
    bowler = next(p for p in mi.featured_players() if str(p.id) == mi.ball_ids[bowler_ix])
    mi.curr_bowler, keep = bowler, mi.curr_bowler
    text = recent_inputs_embed(mi, "bowl", count=50).description
    mi.curr_bowler = keep
    assert "🎯 **WICKET**" in text


@run
async def test_analysis_command_uses_saved_matches_and_the_match_in_play():
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=Pattern())
    b = make_players(w, ["B0", "B1"], strategy=Pattern())
    mi = await w.setup_match(ch, a, b, overs=2, days=1)
    # during the match: `match` analyses this match only
    await wait_until(lambda: len(mi.ball_log) >= 6, timeout=20)
    batter = mi.curr_batsman
    await w.cmd("analysis", batter, ch, "match", "bat")
    e = ch.messages[-1].embeds[0]
    assert "batting analysis" in e.title and "this match" in e.description
    assert any(f.name == "Your numbers" for f in e.fields)
    await w.finish(mi, timeout=90)
    assert mi.result and mi.result["type"] in ("win", "draw", "tie")
    rows = await w.db.fetch("SELECT * FROM player_inputs WHERE match_id = ?", [mi.match_id])
    assert {r["role"] for r in rows} == {"bat", "bowl"}
    seq = json.loads(next(r["seq"] for r in rows if r["userid"] == str(batter.id) and r["role"] == "bat"))
    assert all(len(x) == 4 for x in seq) and {x[1] for x in seq} <= {2, 6}
    # recording twice doesn't duplicate
    await an.record_inputs(w.db, mi)
    assert len(await w.db.fetch("SELECT * FROM player_inputs WHERE match_id = ?", [mi.match_id])) == len(rows)
    # after the match, from another channel: the saved match, both roles as pages
    other = w.channel("other")
    from core.config import config
    keep = config.game["analysis_min_balls"]
    config.game["analysis_min_balls"] = 3          # a 2-over match is short
    try:
        await w.cmd("an", a[1], other, batter)
    finally:
        config.game["analysis_min_balls"] = keep
    msg = other.messages[-1]
    page = msg.embeds[0]
    assert batter.name in page.title and "saved matches" in page.description
    tips = next(f for f in page.fields if f.name == "Tips").value
    assert "You pick **6**" in tips, tips
    assert msg.view is not None, "batting and bowling are two pages"
    # someone with no data
    nobody = make_players(w, ["Fresh"])[0]
    await w.cmd("analysis", nobody, other)
    assert "No batting inputs" in other.messages[-1].embeds[0].description or \
        "No bowling inputs" in other.messages[-1].embeds[0].description
    await w.cmd("analysis", nobody, other, "match")
    assert "isn't playing in a match" in last(other)
