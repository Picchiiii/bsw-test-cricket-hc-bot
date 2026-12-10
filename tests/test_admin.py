"""Owner tools: +resetstats, +forceend, +maintenance, +blacklist, +botstats."""
import time

from harness import Player, World, make_players, never_out, wait_until
from util import run


def last(ch):
    return ch.messages[-1].text()


async def owner_world():
    w = World()
    await w.setup()
    ch = w.channel()
    owner = Player(w, "Owner")
    w.bot.owner_ids.add(owner.member.id)
    return w, ch, owner


@run
async def test_owner_commands_are_owner_only():
    w, ch, owner = await owner_world()
    user = Player(w, "User")
    for name, args in [("resetstats", [user.member.mention, "confirm"]), ("forceend", ["draw"]),
                       ("maintenance", ["on"]), ("blacklist", [owner.member.mention]), ("botstats", [])]:
        n = len(ch.messages)
        await w.cmd(name, user, ch, *args)
        assert "Recorded" not in "".join(m.text() for m in ch.messages[n:])
    assert not w.bot.maintenance.active and not w.bot.moderation.blocked


@run
async def test_maintenance_blocks_new_lobbies_but_not_the_owner():
    w, ch, owner = await owner_world()
    user = Player(w, "User")
    await w.cmd("maintenance", owner, ch, "on", "db", "upgrade")
    assert "Maintenance is **ON**" in last(ch) and w.bot.maintenance.active
    await w.cmd("create", user, ch)
    assert ch.id not in w.bot.active_matches
    await w.cmd("create", owner, ch)
    assert ch.id in w.bot.active_matches
    await w.cmd("maintenance", owner, ch)
    assert "ON" in last(ch) and "db upgrade" in last(ch)
    await w.cmd("maintenance", owner, ch, "off")
    assert "off" in last(ch) and not w.bot.maintenance.active
    ch2 = w.channel()
    await w.cmd("create", user, ch2)
    assert ch2.id in w.bot.active_matches


@run
async def test_blacklist_blocks_every_command():
    w, ch, owner = await owner_world()
    user = Player(w, "Spammer")
    await w.cmd("blacklist", owner, ch, user.member.mention, "spam")
    assert "blacklisted" in last(ch) and w.bot.moderation.is_blocked(user.member.id)
    await w.cmd("create", user, ch)
    assert ch.id not in w.bot.active_matches
    await w.cmd("blacklist", owner, ch, owner.member.mention)
    assert "can't blacklist a bot owner" in last(ch)
    await w.cmd("blacklist", owner, ch, "list")
    assert "Blacklist (1)" in ch.messages[-1].embeds[0].title
    await w.cmd("unblacklist", owner, ch, user.member.mention)
    assert "can use the bot again" in last(ch)
    await w.cmd("create", user, ch)
    assert ch.id in w.bot.active_matches


@run
async def test_botstats_reports_live_state():
    w, ch, owner = await owner_world()
    await w.cmd("create", owner, ch)
    await w.cmd("botstats", owner, ch)
    e = ch.messages[-1].embeds[0]
    text = " ".join(f.value for f in e.fields)
    assert "Lobbies **1**" in text and "Maintenance **off**" in text


@run
async def test_forceend_win_records_result():
    w, ch, owner = await owner_world()
    a = make_players(w, ["A0", "A1"], strategy=never_out)
    b = make_players(w, ["B0", "B1"], strategy=never_out)
    mi = await w.setup_match(ch, a, b, overs=10, days=3)
    await wait_until(lambda: mi.overs * 6 + mi.balls_this_over >= 3)
    await w.cmd("forceend", owner, ch, "B")
    await wait_until(lambda: ch.id not in w.bot.active_matches)
    assert mi.result["type"] == "win" and mi.result["winner"] == "B"
    assert any("ended by the bot owner" in m.text() for m in ch.messages)
    await wait_until(lambda: mi.task.done())
    row = await w.db.fetchone("SELECT status FROM matches WHERE match_id = ?", [mi.match_id])
    assert row is None or row["status"] == "completed"
    pms = await w.db.fetch("SELECT * FROM player_match_stats WHERE match_id = ?", [mi.match_id])
    assert len(pms) == 4 and {r["result"] for r in pms if r["team"] == "B"} == {"WIN"}


@run
async def test_forceend_abandon_and_usage():
    w, ch, owner = await owner_world()
    await w.cmd("forceend", owner, ch, "maybe")
    assert "Usage" in last(ch)
    await w.cmd("forceend", owner, ch, "draw")
    assert "couldn't find" in last(ch)
    await w.cmd("create", owner, ch)
    await w.cmd("forceend", owner, ch, "abandon")
    assert "abandoned" in last(ch) and ch.id not in w.bot.active_matches


@run
async def test_resetstats_wipes_stats_but_keeps_coins():
    w, ch, owner = await owner_world()
    p, q = Player(w, "P"), Player(w, "Q")
    now = int(time.time())
    for u in (p, q):
        await w.db.execute("INSERT INTO profiles (userid, name, matches_played, runs, wickets, coins, potm, created_at) "
                           "VALUES (?, ?, 5, 120, 7, 300, 2, ?)", [str(u.member.id), u.member.name, now])
        await w.db.execute("INSERT INTO player_match_stats (match_id, userid, name, runs) VALUES ('m1', ?, ?, 40)",
                           [str(u.member.id), u.member.name])
    await w.cmd("resetstats", owner, ch, p.member.mention, q.member.mention, "confirm")
    assert "Stats reset" in ch.messages[-1].embeds[0].title
    for u in (p, q):
        row = await w.db.fetchone("SELECT * FROM profiles WHERE userid = ?", [str(u.member.id)])
        assert row["matches_played"] == 0 and row["runs"] == 0 and row["wickets"] == 0 and row["potm"] == 0
        assert row["coins"] == 300
        assert await w.db.fetch("SELECT * FROM player_match_stats WHERE userid = ?", [str(u.member.id)]) == []
    await w.cmd("resetstats", owner, ch)
    assert "Usage" in last(ch)


async def seed_lines(w, user, tid=None, tname=None):
    """Two friendly matches and (optionally) one tournament match for `user`."""
    uid = str(user.member.id)
    now = int(time.time())
    if tid:
        await w.db.execute("INSERT INTO tournaments (tournament_id, guild_id, name, status) VALUES (?, '1', ?, 'ongoing')",
                           [tid, tname])
    for mid, runs, res, t in (("f1", 30, "WIN", None), ("f2", 10, "LOSS", None), ("t1", 75, "WIN", tid)):
        if t is None and mid.startswith("t"):
            continue
        await w.db.execute("INSERT OR IGNORE INTO matches (match_id, team_a, team_b, status, tournament_id) VALUES (?, 'X', 'Y', 'completed', ?)",
                           [mid, t])
        await w.db.execute("INSERT INTO player_match_stats (match_id, userid, name, team, result, runs, balls, outs, "
                           "innings_batted, highest, wickets, balls_bowled, runs_conceded, created_at) "
                           "VALUES (?, ?, ?, 'A', ?, ?, 20, 1, 1, ?, 2, 12, 9, ?)",
                           [mid, uid, user.member.name, res, runs, runs, now])


@run
async def test_userstats_scopes_and_compare():
    w, ch, owner = await owner_world()
    p, q = Player(w, "P"), Player(w, "Q")
    await seed_lines(w, p, "tid1", "Summer Cup")
    await seed_lines(w, q)
    await w.cmd("stats", p, ch, "friendly")
    msg = ch.messages[-1]
    view = msg.view
    assert view.scope == "friendly"
    text = " ".join(f.value for f in msg.embeds[0].fields)
    assert "Runs **40**" in text and "Played **2**" in text
    await w.click(msg, p, "Tournament")
    assert view.scope == "tournament"
    text = " ".join(f.value for f in view.current().fields)
    assert "Runs **75**" in text
    await w.click(msg, p, "Per tournament")
    assert view.current().fields[0].name == "Summer Cup"
    await w.click(msg, p, "Past matches")
    assert "Summer Cup" in view.current().fields[0].value or "Friendly" in view.current().fields[0].value
    # someone else can't flip the pages
    inter = await w.click(msg, q, "Overall")
    assert view.scope == "matches" and inter.response.sent
    await w.cmd("stats", q, ch, p.member, "tour")
    assert "P — tournament" in ch.messages[-1].embeds[0].title
    await w.cmd("compare", p, ch, q.member, "friendly")
    e = ch.messages[-1].embeds[0]
    assert "P vs Q" in e.title and "friendly" in e.description
    await w.cmd("compare", p, ch, p.member)
    assert "Usage" in last(ch)


@run
async def test_tournament_create_needs_administrator_and_owner_takeover():
    from tutil import world, tour, tournament
    w, ch, admin = await world()
    manager = Player(w, "Manager")
    manager.member.guild_permissions.manage_guild = True          # Manage Server alone is not enough
    assert "Administrator" in await tour(w, manager, ch, "create", "Nope")
    assert "created" in await tour(w, admin, ch, "create", "Big", "Cup")
    owner = Player(w, "Owner")
    w.bot.owner_ids.add(owner.member.id)
    assert "Only the bot owner" in await tour(w, manager, ch, "takeover", "confirm")
    out = await tour(w, owner, ch, "takeover", "confirm")
    assert "took over" in out, out
    t = await tournament(w, ch)
    assert t["host_id"] == str(owner.member.id)
    from core.tournament import store
    assert await store.is_staff(w.db, t["tournament_id"], admin.member.id)
    assert "already the host" in await tour(w, owner, ch, "takeover")


@run
async def test_tournament_pictures_and_panel():
    from tutil import world, tour, make_teams
    w, ch, admin = await world()
    await make_teams(w, ch, admin, {"Lions": ["L1"], "Tigers": ["T1"], "Eagles": ["E1"]})
    for sub, name in (("table", "table.png"), ("fixtures", "fixtures.png")):
        await tour(w, admin, ch, sub)
        msg = ch.messages[-1]
        assert msg.files and msg.files[0].filename == name, sub
        png = msg.files[0].fp.getvalue()
        assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > 5000
        assert getattr(msg.embeds[0].image, "url", msg.embeds[0].image) == f"attachment://{name}"
    await tour(w, admin, ch, "panel")
    panel = ch.messages[-1]
    assert panel.view is not None and len(panel.view.children) == 15
    player = Player(w, "Pleb")
    n = len(ch.messages)
    await w.click(panel, player, "Table")
    assert ch.messages[-1].files[0].filename == "table.png" and len(ch.messages) == n + 1
    inter = await w.click(panel, player, "Start")              # organiser-only
    assert inter.response.sent and "organisers" in inter.response.sent[0]["content"]
    await w.click(panel, admin, "Settings")
    assert len(ch.messages) > n + 1
