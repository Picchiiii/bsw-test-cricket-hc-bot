"""Multiplayer mode (+create multi): two batters, strike rotation, partner DMs, last batter, stats and leaderboards."""
import asyncio

from harness import Player, Script, World, make_players, never_out, wait_until
from util import check_card_consistency, run

from core.backend.instance import MatchInstance


def last(ch):
    return ch.messages[-1].text()


def batters_by_ball(mi, innings):
    """[(over, ball, batter id)] of the legal balls and wickets in one innings, in order."""
    return [(o, b, mi.ball_ids[bi]) for inn, o, b, bi, wi, bp, wp, code in mi.ball_log
            if inn == innings and code not in ("A", "NB")]


async def world():
    w = World()
    await w.setup()
    return w, w.channel()


def always(bat):
    """Batter always picks `bat`, bowler always 6 (never the same, so nobody is out)."""
    return lambda role, player, mi: 6 if role == "bowler" else bat


@run
async def test_create_multi_lobby_mode_switch_and_start_rules():
    w, ch = await world()
    host, other, third = make_players(w, ["Host", "Other", "Third"])
    await w.cmd("create", host, ch, "multi")
    mi = w.bot.active_matches[ch.id]
    assert mi.mode == "multi" and mi.is_multi
    assert "multiplayer" in ch.messages[-1].text().lower()
    assert "Multiplayer" in ch.messages[-1].embed.title
    # multiplayer starts from multi_last_man_bats (false)
    assert mi.match_settings["last_man_bats"] is False
    await w.cmd("join", other, ch)
    # only the host may switch; the mode list works for anyone
    await w.cmd("mode", other, ch, "classic")
    assert "Only the host" in last(ch) and mi.mode == "multi"
    await w.cmd("mode", other, ch)
    assert "Match modes" in ch.messages[-1].embed.title
    await w.cmd("mode", host, ch, "classic")
    assert mi.mode == "classic" and "classic" in last(ch).lower()
    await w.cmd("mode", host, ch, "multi")
    assert mi.mode == "multi"
    await w.cmd("mode", host, ch, "nonsense")
    assert "Pick `classic` or `multi`" in last(ch)
    # one player per team can't start a multiplayer match
    await w.cmd("so", host, ch, 10)
    await w.cmd("sd", host, ch, 1)
    mi.toss_winner, mi.batting_turn, mi.bowling_turn = mi.teamA_captain, "A", "B"
    mi.match_settings["team_batting_first"] = "bat"
    await w.cmd("start", host, ch)
    assert "needs at least 2 players" in last(ch) and not mi.game_started
    # a bad mode word is refused before any lobby is made
    ch2 = w.channel()
    await w.cmd("create", third, ch2, "triples")
    assert "Unknown mode" in last(ch2) and ch2.id not in w.bot.active_matches


@run
async def test_odd_runs_and_the_end_of_an_over_swap_the_strike():
    w, ch = await world()
    a = make_players(w, ["A1", "A2", "A3"], strategy=always(1))
    b = make_players(w, ["B1", "B2", "B3"], strategy=always(1))
    mi = await w.setup_match(ch, a, b, overs=2, days=1, mode="multi")
    await w.finish(mi)
    balls = batters_by_ball(mi, 1)
    assert len(balls) == 12
    ids = [pid for _, _, pid in balls]
    first, second = ids[0], ids[1]
    assert first != second
    # one run a ball: the batters swap every ball; after ball 6 the run AND the over change cancel out,
    # so the batter who faced ball 6 also faces the first ball of the next over
    assert ids[:6] == [first, second] * 3
    assert ids[6] == ids[5] == second
    assert ids[6:12] == [second, first] * 3
    card = mi.innings_scorecards[1]
    check_card_consistency(card)
    assert card["mode"] == "multi"
    assert {r["id"] for r in card["batting"]} == {first, second}
    assert all(r["status"] == "not out" for r in card["batting"])
    # one unbroken partnership of all 12 runs
    assert card["partnerships"] == [{"a": card["partnerships"][0]["a"], "b": card["partnerships"][0]["b"],
                                     "runs": 12, "balls": 12, "wicket": 1, "unbroken": True}]


@run
async def test_even_runs_keep_the_strike_and_the_partner_gets_dms():
    w, ch = await world()
    a = make_players(w, ["A1", "A2"], strategy=always(2))
    b = make_players(w, ["B1", "B2"], strategy=always(2))
    mi = await w.setup_match(ch, a, b, overs=2, days=1, mode="multi")
    await w.finish(mi)
    ids = [pid for _, _, pid in batters_by_ball(mi, 1)]
    # two runs a ball: one batter faces the whole first over, the other the whole second over
    assert len(set(ids[:6])) == 1 and len(set(ids[6:12])) == 1 and ids[0] != ids[6]
    # the batter at the other end was told about every ball of the over they didn't face
    non_striker = next(p for p in a if str(p.member.id) == ids[6])
    partner_dms = [m for m in non_striker.member.dm_channel.messages
                   if m.embed and m.embed.title == "🤝 At the other end"]
    assert len(partner_dms) >= 6
    assert "on strike next" in partner_dms[5].embed.description   # end of the first over: they face next
    assert "stay at the non-striker" in partner_dms[0].embed.description


@run
async def test_new_batter_comes_in_on_strike_and_innings_ends_with_one_left():
    w, ch = await world()
    # ball 1: both pick 3 = out. Then nobody is out again.
    script = Script(batsman=[3], bowler=[3], fallback=lambda role, p, mi: 6 if role == "bowler" else 2)
    a = make_players(w, ["A1", "A2", "A3"], strategy=script)
    b = make_players(w, ["B1", "B2", "B3"], strategy=script)
    mi = await w.setup_match(ch, a, b, overs=2, days=1, mode="multi")
    await w.finish(mi)
    card = mi.innings_scorecards[1]
    check_card_consistency(card)
    balls = batters_by_ball(mi, 1)
    out_id, new_id = balls[0][2], balls[1][2]
    assert out_id != new_id
    # the opener at the other end (never out) is the third batter: the newcomer took strike
    order = [r["id"] for r in card["batting"]]
    assert len(order) == 3 and order[2] == new_id and order[0] == out_id
    assert card["partnerships"][0]["runs"] == 0 and card["partnerships"][0]["balls"] == 1
    assert card["partnerships"][-1].get("unbroken")


@run
async def test_last_man_rule_in_multiplayer():
    async def play(last_man):
        w, ch = await world()
        script = Script(batsman=[3], bowler=[3], fallback=lambda role, p, mi: 6 if role == "bowler" else 2)
        a = make_players(w, ["A1", "A2"], strategy=script)
        b = make_players(w, ["B1", "B2"], strategy=script)
        mi = await w.setup_match(ch, a, b, overs=2, days=1, mode="multi", last_man_bats=last_man)
        await w.finish(mi)
        return mi

    # off (multiplayer default): two batters, one out = nobody to bat with = all out
    mi = await play(False)
    card = mi.innings_scorecards[1]
    assert card["wickets"] == 1 and card["balls"] == 1 and card["all_out"]
    # on: the partner bats on alone and faces every remaining ball
    mi = await play(True)
    card = mi.innings_scorecards[1]
    check_card_consistency(card)
    balls = batters_by_ball(mi, 1)
    assert card["wickets"] == 1 and not card["all_out"] and len(balls) == 12
    assert len({pid for _, _, pid in balls[1:]}) == 1 and balls[1][2] != balls[0][2]
    assert card["partnerships"][-1]["b"] is None      # "batting alone"


@run
async def test_multiplayer_stats_leaderboards_and_commands():
    w, ch = await world()
    a = make_players(w, ["A1", "A2"], strategy=always(1))
    b = make_players(w, ["B1", "B2"], strategy=always(1))
    mi = await w.setup_match(ch, a, b, overs=2, days=1, mode="multi")
    await w.finish(mi)
    row = await w.db.fetchone("SELECT mode FROM matches WHERE match_id = ?", [mi.match_id])
    assert row["mode"] == "multi"
    # one mode on the leaderboard
    await w.cmd("leaderboard", a[0], ch, "runs", "multi")
    e = ch.messages[-1].embed
    assert "Multiplayer" in e.title and "A1" in e.description and "multiplayer matches only" in e.description
    assert e.url.endswith("/#/leaderboard/runs/multi")
    await w.cmd("leaderboard", a[0], ch, "runs", "classic")
    assert "No one is on this leaderboard" in last(ch)
    await w.cmd("tlb", a[0], ch, "runs", "multi")
    assert "No one is on this leaderboard" in last(ch)        # not a tournament match
    await w.cmd("lb", a[0], ch, "coins", "multi")
    assert "Coins aren't counted per mode" in last(ch)
    # +userstats: classic / multiplayer pages
    await w.cmd("userstats", a[0], ch, "multi")
    view = ch.messages[-1].view
    assert view.scope == "multi" and "multiplayer matches" in view.current().title
    assert view.pages["multi"][0].fields and not view.pages["classic"][0].fields
    await w.cmd("compare", a[0], ch, b[0].member.mention, "multi")
    assert "Scope: **multi**" in ch.messages[-1].embed.description
    # after the match: the partnership list of innings 1, and the match sheet carries the mode
    await w.cmd("partnership", a[0], ch, "1")
    assert "Partnerships" in ch.messages[-1].embed.title and "unbroken" in ch.messages[-1].embed.description
    assert mi.match_sheet["mode"] == "multi"


@run
async def test_strike_and_partnership_commands_during_play():
    w, ch = await world()
    a = make_players(w, ["A1", "A2"], strategy=lambda r, p, mi: None)    # AFK: play stays on the first ball
    b = make_players(w, ["B1", "B2"], strategy=lambda r, p, mi: None)
    mi = await w.setup_match(ch, a, b, overs=2, days=1, mode="multi")
    await wait_until(lambda: mi.non_striker is not None and mi.curr_bowler is not None)
    await w.cmd("strike", a[0], ch)
    e = ch.messages[-1].embed
    assert "on strike" in e.description and "non-striker" in e.description
    await w.cmd("partnership", a[0], ch)
    assert "Partnerships" in ch.messages[-1].embed.title
    # +np refuses a batter who is already in (either end)
    await w.cmd("np", mi.captain("A"), ch, mi.non_striker.mention)
    assert "already batting" in last(ch)
    # the live scoreboard shows both batters
    await mi.game.refresh_scorecard(resend=True)
    sb = mi.scorecard_message.embed
    assert "MULTIPLAYER" in sb.title and "Batters" in sb.description and "Partnership" in sb.description
    mi.match_abandoned = True
    mi.interrupt.set()
    await w.finish(mi)


@run
async def test_classic_match_is_unchanged_and_partnership_command_says_so():
    w, ch = await world()
    a = make_players(w, ["A1", "A2"], strategy=always(1))
    b = make_players(w, ["B1", "B2"], strategy=always(1))
    mi = await w.setup_match(ch, a, b, overs=2, days=1)
    assert mi.mode == "classic"
    await w.finish(mi)
    ids = {pid for _, _, pid in batters_by_ball(mi, 1)}
    assert len(ids) == 1                              # one batter faces every ball
    assert mi.innings_scorecards[1]["partnerships"] == []
    await w.cmd("partnership", a[0], ch)
    assert "multiplayer matches" in last(ch)
    row = await w.db.fetchone("SELECT mode FROM matches WHERE match_id = ?", [mi.match_id])
    assert row["mode"] == "classic"


@run
async def test_multiplayer_state_survives_a_restart():
    w, ch = await world()
    a = make_players(w, ["A1", "A2", "A3"], strategy=lambda r, p, mi: None)
    b = make_players(w, ["B1", "B2"], strategy=lambda r, p, mi: None)
    mi = await w.setup_match(ch, a, b, overs=2, days=1, mode="multi")
    await wait_until(lambda: mi.non_striker is not None and mi.curr_bowler is not None)
    mi.partnership = {"runs": 7, "balls": 4}
    mi.non_striker_zeros = 2
    state = mi.to_state(mi.game.teams)
    back = await MatchInstance.from_state(w.bot, ch, state)
    assert back.mode == "multi" and back.non_striker == mi.non_striker and back.curr_batsman == mi.curr_batsman
    assert back.partnership == {"runs": 7, "balls": 4} and back.non_striker_zeros == 2
    # a state saved before modes existed loads as classic
    old = dict(state)
    for k in ("mode", "non_striker", "non_striker_stats", "non_striker_zeros", "partnership", "partnerships"):
        old.pop(k)
    back = await MatchInstance.from_state(w.bot, ch, old)
    assert back.mode == "classic" and back.non_striker is None
    mi.match_abandoned = True
    mi.interrupt.set()
    await w.finish(mi)


@run
async def test_tournament_match_mode_setting():
    from core.tournament import schema
    assert schema.coerce("match_mode", "multi") == "multi"
    assert schema.SETTINGS["match_mode"]["default"] == "classic"


def first_over_script(picks):
    """Batters play `picks` (one per ball) in the first over of innings 1, then 1 a ball; bowlers always 6."""
    def strategy(role, player, mi):
        if role == "bowler":
            return 6
        if mi.innings == 1 and mi.overs == 0 and mi.balls_this_over < len(picks):
            return picks[mi.balls_this_over]
        return 1
    return strategy


def first_over_balls(mi):
    """[(batter id, code)] of the first over of innings 1."""
    first = min(o for inn, o, *_ in mi.ball_log if inn == 1)
    return [(mi.ball_ids[bi], code) for inn, o, b, bi, wi, bp, wp, code in mi.ball_log
            if inn == 1 and o == first and code not in ("A", "NB")]


@run
async def test_multiplayer_dots_are_shared_by_both_batters_in_an_over():
    """4 dots per over between both batters: rotating the strike doesn't give anyone a fresh four."""
    w, ch = await world()
    a = make_players(w, ["A1", "A2", "A3", "A4"], strategy=first_over_script([0, 0, 1, 0, 0, 0]))
    b = make_players(w, ["B1", "B2", "B3", "B4"], strategy=always(1))
    mi = await w.setup_match(ch, a, b, overs=2, days=1, mode="multi")
    await w.finish(mi)
    balls = first_over_balls(mi)
    # balls 1-2: first batter, 2 dots; ball 3: a single swaps the strike; balls 4-5: the partner's dots make
    # 4 for the over; ball 6: the over's 5th dot is out, though the partner has played only 3 dots
    assert [code for _, code in balls] == ["0", "0", "1", "0", "0", "W"], balls
    assert balls[5][0] == balls[3][0] != balls[0][0]
    card = mi.innings_scorecards[1]
    check_card_consistency(card)
    out = [r for r in card["batting"] if r.get("dismissal") == "four_zeros"]
    assert [r["id"] for r in out] == [balls[5][0]]


@run
async def test_multiplayer_new_batter_carries_on_with_the_overs_dots():
    """The count belongs to the over: a batter who comes in after the 5th dot has no dots left in that over."""
    w, ch = await world()
    a = make_players(w, ["A1", "A2", "A3", "A4"], strategy=first_over_script([0, 0, 0, 0, 0, 0]))
    b = make_players(w, ["B1", "B2", "B3", "B4"], strategy=always(1))
    mi = await w.setup_match(ch, a, b, overs=2, days=1, mode="multi")
    await w.finish(mi)
    balls = first_over_balls(mi)
    assert [code for _, code in balls] == ["0", "0", "0", "0", "W", "W"], balls
    assert balls[5][0] != balls[4][0]                       # the new batter, out on their first dot
    # the next over starts a fresh count: the batters score again
    nxt = [code for inn, o, b, bi, wi, bp, wp, code in mi.ball_log if inn == 1][6:8]
    assert nxt and "W" not in nxt


@run
async def test_classic_new_batter_still_gets_a_fresh_dot_count():
    """Classic is unchanged: the count is per batter, and a new batter starts at 0."""
    w, ch = await world()
    a = make_players(w, ["A1", "A2", "A3"], strategy=first_over_script([0, 0, 0, 0, 0, 0]))
    b = make_players(w, ["B1", "B2", "B3"], strategy=always(1))
    mi = await w.setup_match(ch, a, b, overs=2, days=1)
    await w.finish(mi)
    assert [code for _, code in first_over_balls(mi)] == ["0", "0", "0", "0", "W", "0"]
