"""ICC-style player rankings, the stats picture card and the points table picture."""
import time

import tutil
from harness import Player
from util import run

PNG = b"\x89PNG"
DAY = 86400


def line(uid, match, ts, runs=0, balls=0, wickets=0, bowled=0, conceded=0, stage="group", result="WIN", **kw):
    return {"userid": uid, "name": uid.title(), "match_id": match, "ts": ts, "stage": stage, "result": result,
            "runs": runs, "balls": balls, "innings_batted": 1 if balls else 0, "wickets": wickets,
            "balls_bowled": bowled, "runs_conceded": conceded, **kw}


def test_rankings_order_qualification_and_allrounders():
    from core.tournament import rankings
    now = int(time.time())
    rows = []
    for i in range(4):
        rows.append(line("ace", f"m{i}", now - i * DAY, runs=120, balls=40, wickets=1, bowled=12, conceded=20))
        rows.append(line("bat", f"m{i}", now - i * DAY, runs=60, balls=40))
        rows.append(line("bowl", f"m{i}", now - i * DAY, wickets=4, bowled=24, conceded=20, balls=2, runs=0))
    rows.append(line("once", "m9", now, runs=300, balls=50))          # one match: not ranked (min_matches 2)
    rows.append(line("ace", "m0", now, runs=999, balls=1))            # duplicate line is ignored
    out = rankings.compute(rows, now)
    bat = [r["userid"] for r in out["batting"]]
    assert bat[:2] == ["ace", "bat"] and "once" not in bat
    assert out["bowling"][0]["userid"] == "bowl"
    assert all(0 < r["rating"] < 1000 for k in out for r in out[k])
    ar = {r["userid"]: r for r in out["allrounder"]}
    ace_bat = next(r for r in out["batting"] if r["userid"] == "ace")["rating"]
    ace_bowl = next(r for r in out["bowling"] if r["userid"] == "ace")["rating"]
    assert ar["ace"]["rating"] == round(ace_bat * ace_bowl / 1000)
    assert [r["rank"] for r in out["batting"]] == sorted(r["rank"] for r in out["batting"])


def test_recent_form_finals_and_inactivity():
    from core.tournament import rankings
    now = int(time.time())
    # same runs in total; "late" scored them recently, "early" a long time ago
    rows = [line("late", "a1", now - 300 * DAY, runs=10, balls=10), line("late", "a2", now - DAY, runs=90, balls=30),
            line("early", "a1", now - 300 * DAY, runs=90, balls=30), line("early", "a2", now - DAY, runs=10, balls=10)]
    out = rankings.compute(rows, now)
    assert [r["userid"] for r in out["batting"]] == ["late", "early"]
    # a final counts more than a group game
    rows = [line("fin", "f1", now, runs=50, balls=20, stage="final"), line("fin", "f2", now, runs=50, balls=20),
            line("grp", "g1", now, runs=50, balls=20), line("grp", "g2", now, runs=50, balls=20)]
    out = rankings.compute(rows, now)
    assert out["batting"][0]["userid"] == "fin"
    # nothing for over a year: dropped
    rows = [line("old", "o1", now - 400 * DAY, runs=50, balls=20), line("old", "o2", now - 390 * DAY, runs=50, balls=20)]
    assert rankings.compute(rows, now)["batting"] == []


def test_pictures_render():
    from core.ui.stats_image import render_rankings, render_stats_card
    row = {"matches": 5, "won": 3, "lost": 1, "drawn": 1, "tied": 0, "innings": 6, "not_outs": 1, "runs": 345, "balls": 120,
           "highest": 99, "average": 69.0, "strike_rate": 287.5, "fifties": 3, "hundreds": 0, "fours": 20, "sixes": 31,
           "ducks": 0, "wickets": 7, "balls_bowled": 60, "runs_conceded": 80, "maidens": 1, "five_wickets": 0,
           "hattricks": 0, "best_w": 3, "best_r": 12, "potm": 2, "economy": 8.0, "bowling_average": 11.43, "outs": 5}
    ranks = {"batting": {"rank": 1, "prev_rank": 3, "rating": 812, "best_rating": 812, "best_rank": 1}}
    assert render_stats_card({"name": "Ravi", "scope": "Tournament", "row": row, "rankings": ranks}).startswith(PNG)
    assert render_stats_card({"name": "Nobody", "scope": "Friendly", "row": None}).startswith(PNG)
    table = [{"rank": i, "prev_rank": i + 1, "name": f"Player {i}", "matches": 4, "rating": 900 - i * 40,
              "best_rating": 900, "best_rank": 1} for i in range(1, 13)]
    assert render_rankings("batting", table, 12).startswith(PNG)
    assert render_rankings("bowling", [], 0).startswith(PNG)
    assert render_rankings("allrounder", table, 12, "overall").startswith(PNG)


def test_overall_rankings_use_every_match_and_tournament_rankings_only_tournaments():
    from core.tournament import rankings
    now = int(time.time())
    rows = []
    for i in range(3):        # Fran plays friendlies only; Tess plays tournaments only
        rows.append({**line("fran", f"f{i}", now - i * DAY, runs=60, balls=20), "tournament_id": None, "stage": None})
        rows.append({**line("tess", f"t{i}", now - i * DAY, runs=30, balls=20), "tournament_id": "T1"})
    out = rankings.compute_all(rows, now)
    assert {r["userid"] for r in out["overall:batting"]} == {"fran", "tess"}
    assert {r["userid"] for r in out["batting"]} == {"tess"}, "friendlies never count in the tournament table"
    assert out["overall:batting"][0]["userid"] == "fran"
    assert rankings.split_kind("overall:bowling") == ("overall", "bowling")
    assert rankings.split_kind("bowling") == ("tournament", "bowling")


@run
async def test_rankings_after_tournament_matches_and_commands():
    from core.tournament import rankings
    tutil.STRONG.clear()
    tutil.STRONG.update({"L1", "L2"})
    w, ch, admin = await tutil.world()
    teams = await tutil.make_teams(w, ch, admin, {"Lions": ["L1", "L2"], "Tigers": ["T1", "T2"], "Bears": ["B1", "B2"]})
    fx = await tutil.fixtures(w, ch)
    names = {r["team_id"]: r["name"] for r in await w.db.fetch("SELECT team_id, name FROM tournament_teams")}
    lions = [f["number"] for f in fx if "Lions" in (names[f["team_a_id"]], names[f["team_b_id"]])]
    for number in lions:
        await tutil.play_fixture(w, number, teams)
    # rebuilt automatically after each tournament match; Lions players have 2 matches → ranked
    ranked = {r["name"] for k in rankings.KINDS for r in await rankings.table(w.db, k)}
    assert {"L1", "L2"} <= ranked, ranked
    assert await rankings.table(w.db, "batting")
    l1 = teams["Lions"][0]
    # the table picture is posted in the match channel after group games
    assert any(any(getattr(f, "filename", "") == "table.png" for f in m.files) for c in w.channels for m in c.messages)

    await w.cmd("rankings", admin, ch)
    msg = ch.messages[-1]
    assert "Overall batting rankings" in msg.text() and msg.files[0].filename == "rankings-overall-batting.png"
    await w.cmd("rankings", admin, ch, "tournament")
    msg = ch.messages[-1]
    assert "Tournament batting rankings" in msg.text() and msg.files[0].filename == "rankings-tournament-batting.png"
    await w.cmd("rankings", admin, ch, "bowl", "t", "text")
    assert "Tournament bowling rankings" in last(ch) and not ch.messages[-1].files
    # the tournament rankings have their own command, +trank
    await w.cmd("trank", admin, ch)
    msg = ch.messages[-1]
    assert "Tournament batting rankings" in msg.text() and msg.files[0].filename == "rankings-tournament-batting.png"
    assert "trank batting" in msg.text() and "overall: +rankings" in msg.text(), msg.text()
    await w.cmd("tournamentrankings", admin, ch, "ar", "text")
    assert "Tournament all-rounder rankings" in last(ch) or "Nobody is ranked" in last(ch), last(ch)
    # both scopes are stored: tournament under the plain kind, overall under "overall:<kind>"
    assert await rankings.table(w.db, "batting", scope="overall")
    assert {r["userid"] for r in await rankings.table(w.db, "batting", scope="tournament")}
    # tournament leaderboard: every tournament match combined; overall: career profiles
    await w.cmd("lb", admin, ch, "runs", "tournament")
    assert "Tournament most runs" in last(ch) and "L1" in last(ch), last(ch)
    await w.cmd("lb", admin, ch, "coins", "tournament")
    assert "aren't earned per tournament" in last(ch)
    # ... and its own command, +tlb
    await w.cmd("tlb", admin, ch, "runs")
    assert "Tournament most runs" in last(ch) and "L1" in last(ch) and "tlb runs" in last(ch), last(ch)
    await w.cmd("tlb", admin, ch, "coins")
    assert "aren't earned per tournament" in last(ch)
    await w.cmd("leaderboard", admin, ch, "wickets")
    assert "Most wickets" in last(ch) and "every recorded match" in last(ch)
    await w.cmd("rankings", admin, ch, "how")
    assert "How the rankings work" in last(ch)
    await w.cmd("myrank", admin, ch, l1.member.mention)
    assert "Overall · Batting" in last(ch) and "Tournament · Batting" in last(ch) and "#" in last(ch)
    await w.cmd("myrank", admin, ch)
    assert "needed for a ranking" in last(ch) or "Not ranked" in last(ch)

    # stats picture card
    await w.cmd("stats", admin, ch, l1.member.mention, "tournament", "image")
    msg = ch.messages[-1]
    assert msg.files and msg.files[0].filename == "stats-tournament.png"
    assert msg.files[0].fp.getvalue().startswith(PNG)
    # the 🖼️ button on the normal stats view
    await w.cmd("stats", admin, ch, l1.member.mention)
    view = ch.messages[-1].view
    file = await view.image_fn("matches")
    assert file.filename == "stats-overall.png"

    # tour table image: just the picture
    await w.cmd("tour", admin, ch, "table", "image")
    msg = ch.messages[-1]
    assert msg.files and msg.files[0].filename == "table.png" and not msg.embeds

    # owner rebuild
    w.bot.owner_ids.add(admin.member.id)
    await w.cmd("rerank", admin, ch)
    assert "Rankings rebuilt" in last(ch)
    # nothing changed → refresh is skipped; movement is kept
    assert await rankings.refresh(w.db) is False


def last(ch):
    return ch.messages[-1].text()
