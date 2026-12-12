"""2.6.0: captains rename their own team, +pl shows the lobby buttons, swap by number, old scoreboard buttons
removed, no-ball runs off the bat, DMs when a player's part of play ends, and +talk / /talk."""
import asyncio

import discord

from harness import Script, World, make_players, never_out, wait_until
from util import check_card_consistency, run

from core.backend.views.match_view import JoinMatchView
from core.commands import live as live_mod
from core.config import config


def last(ch):
    return ch.messages[-1].text()


def dm_titles(player):
    return [m.embed.title or "" for m in player.member.dm_channel.messages if m.embed is not None]


async def lobby(n=4):
    w = World()
    await w.setup()
    ch = w.channel()
    p = make_players(w, [f"P{i}" for i in range(n)])
    await w.cmd("create", p[0], ch)
    for x in p[1:]:
        await w.cmd("join", x, ch)
    return w, ch, p, w.bot.active_matches[ch.id]


async def stop(w, mi):
    mi.match_abandoned = True
    mi.interrupt.set()
    await w.finish(mi)


# ------------------------------------------------------------------ team names
@run
async def test_captain_renames_only_their_own_team():
    w, ch, p, mi = await lobby(6)
    cap_a, cap_b = mi.teamA_captain, mi.teamB_captain
    other = next(x for x in p if x.member not in (cap_a, cap_b, mi.host))
    assert cap_b != mi.host
    # a captain names their own team, with or without the team letter
    await w.cmd("ctn", cap_b, ch, "B", new_name="Tigers")
    assert mi.team_settings["Team B name"] == "Tigers"
    await w.cmd("ctn", cap_b, ch, "Royal", new_name="Bengal Tigers")
    assert mi.team_settings["Team B name"] == "Royal Bengal Tigers"
    # ...but not the other team
    await w.cmd("ctn", cap_b, ch, "A", new_name="Losers")
    assert "only rename their own team" in last(ch) and mi.team_settings["Team A name"] != "Losers"
    # a player who is neither host nor captain can't
    await w.cmd("ctn", other.member, ch, "A", new_name="Nope")
    assert "Only the host or a team's captain" in last(ch) and mi.team_settings["Team A name"] != "Nope"
    # the host still renames either team
    await w.cmd("ctn", mi.host, ch, "B", new_name="Hosts Pick")
    assert mi.team_settings["Team B name"] == "Hosts Pick"


# ------------------------------------------------------------------ +pl in the lobby
@run
async def test_players_command_in_the_lobby_shows_the_lobby_buttons():
    w, ch, p, mi = await lobby(3)
    first = next(m for m in ch.messages if isinstance(m.view, JoinMatchView))
    first_view = first.view
    await w.cmd("pl", p[1], ch)
    card = ch.messages[-1]
    assert isinstance(card.view, JoinMatchView) and card.embed is not None
    labels = {c.label for c in card.view.children}
    assert {"Join Match", "Leave"} <= labels
    # only the newest card keeps the buttons
    assert first.view is None and first_view.is_finished()
    # the buttons on the new card work
    late = make_players(w, ["Late"])[0]
    await w.click(card, late, "Join Match")
    assert late.member in mi.players
    # every +pl posts the card again with its buttons
    await w.cmd("pl", p[2], ch)
    assert isinstance(ch.messages[-1].view, JoinMatchView) and card.view is None


# ------------------------------------------------------------------ swap by number
@run
async def test_swap_by_lobby_numbers():
    w, ch, p, mi = await lobby(6)
    a1, b3 = mi.teamA[0], mi.teamB[2]
    await w.cmd("swap", mi.host, ch, "1", "3")           # 1st of Team A <-> 3rd of Team B
    assert mi.teamA[0] == b3 and mi.teamB[2] == a1
    # a number next to a player is a place in the other team's list
    a2, b1 = mi.teamA[1], mi.teamB[0]
    await w.cmd("swap", mi.host, ch, a2, "1")
    assert mi.teamA[1] == b1 and mi.teamB[0] == a2
    # numbers out of range and wrong use are explained
    await w.cmd("swap", mi.host, ch, "1", "9")
    assert "has no player number **9**" in last(ch)
    await w.cmd("swap", mi.host, ch, "1")
    assert "swap 1 5" in last(ch)
    # still host only
    not_host = next(x for x in mi.players if x != mi.host)
    await w.cmd("swap", not_host, ch, "1", "2")
    assert "Only the host" in last(ch)


# ------------------------------------------------------------------ old scoreboard buttons
@run
async def test_old_scoreboard_loses_its_buttons_when_a_new_one_is_sent():
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=never_out)
    b = make_players(w, ["B0", "B1"], strategy=never_out)
    mi = await w.setup_match(ch, a, b, overs=10, days=1, innings_overs=1)
    await wait_until(lambda: mi.scorecard_message is not None and mi.innings == 1)
    first, first_view = mi.scorecard_message, mi.scorecard_view
    # a new scoreboard in the same innings: the old one is cleared of its buttons and deleted
    await mi.game.refresh_scorecard(resend=True)
    assert mi.scorecard_message is not first
    assert first.view is None and first_view.is_finished() and first.deleted
    assert mi.scorecard_message.view is not None
    # a new innings: the last board of innings 1 stays as a record, but without buttons
    board = mi.scorecard_message
    await wait_until(lambda: mi.innings == 2 and mi.scorecard_message is not board, timeout=20)
    assert not board.deleted and board.view is None
    await stop(w, mi)


# ------------------------------------------------------------------ no-balls
def ball_total(mi, innings):
    """Runs of an innings from the ball log: runs, plus 1 and the batter's number for each no-ball."""
    total = 0
    for inn, o, b, bi, wi, bp, wp, code in mi.ball_log:
        if inn != innings:
            continue
        if code == "NB":
            total += 1 + int(bp or 0)
        elif code.isdecimal():
            total += int(code)
    return total


@run
async def test_no_ball_adds_the_batters_number_and_the_ball_is_replayed():
    w = World()
    await w.setup()
    ch = w.channel()
    script = Script(batsman=[4], bowler=[0], fallback=never_out)
    a = make_players(w, ["A0", "A1"], strategy=script)
    b = make_players(w, ["B0", "B1"], strategy=script)
    mi = await w.setup_match(ch, a, b, overs=10, days=1, innings_overs=1)
    await wait_until(lambda: 1 in mi.innings_scorecards, timeout=20)
    first = [e for e in mi.ball_log if e[0] == 1][0]
    assert first[5] == 4 and first[6] == 0 and first[7] == "NB"
    card = mi.innings_scorecards[1]
    check_card_consistency(card)
    assert card["extras"] == 1                      # only the +1 is an extra; the 4 is the batter's
    assert card["runs"] == ball_total(mi, 1)
    opener = next(r for r in card["batting"] if r["id"] == mi.ball_ids[first[3]])
    assert opener["fours"] >= 1
    # the replayed ball is a legal ball: 6 legal balls in the over, plus the no-ball
    assert card["balls"] == 6
    await stop(w, mi)


@run
async def test_no_ball_with_the_batter_afk_is_only_an_afk():
    w = World()
    await w.setup()
    ch = w.channel()
    script = Script(batsman=[None], bowler=[0], fallback=never_out)
    a = make_players(w, ["A0", "A1"], strategy=script)
    b = make_players(w, ["B0", "B1"], strategy=script)
    mi = await w.setup_match(ch, a, b, overs=10, days=1, innings_overs=1)
    await wait_until(lambda: any(e[0] == 1 for e in mi.ball_log), timeout=20)
    first = [e for e in mi.ball_log if e[0] == 1][0]
    assert first[7] == "A" and first[5] is None and first[6] == 0
    await wait_until(lambda: 1 in mi.innings_scorecards, timeout=20)
    card = mi.innings_scorecards[1]
    assert card["extras"] == 0                      # no no-ball run for that ball
    assert not any(e[7] == "NB" for e in mi.ball_log if e[0] == 1)
    check_card_consistency(card)
    await stop(w, mi)


@run
async def test_multiplayer_odd_runs_off_a_no_ball_swap_the_strike():
    w = World()
    await w.setup()
    ch = w.channel()
    script = Script(batsman=[1], bowler=[0], fallback=never_out)
    a = make_players(w, ["A0", "A1", "A2"], strategy=script)
    b = make_players(w, ["B0", "B1", "B2"], strategy=script)
    mi = await w.setup_match(ch, a, b, overs=10, days=1, innings_overs=1, mode="multi")
    await wait_until(lambda: len([e for e in mi.ball_log if e[0] == 1]) >= 2, timeout=20)
    nb, replay = [e for e in mi.ball_log if e[0] == 1][:2]
    assert nb[7] == "NB" and nb[3] != replay[3]      # the batters crossed: the other one faces the replay
    await stop(w, mi)


# ------------------------------------------------------------------ DMs when play stops for a player
@run
async def test_bowler_gets_a_dm_when_their_over_is_done():
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=never_out)
    b = make_players(w, ["B0", "B1"], strategy=never_out)
    mi = await w.setup_match(ch, a, b, overs=10, days=1, innings_overs=2)
    await wait_until(lambda: mi.overs >= 1, timeout=20)
    bowler = mi.last_over_bowler
    who = next(x for x in a + b if x.member == bowler)
    await wait_until(lambda: any("Over 1 done" in t for t in dm_titles(who)), timeout=5)
    await stop(w, mi)


@run
async def test_players_in_action_get_a_dm_when_the_innings_is_declared():
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=never_out)
    b = make_players(w, ["B0", "B1"], strategy=never_out)
    mi = await w.setup_match(ch, a, b, overs=10, days=1, min_declare_overs=1, innings_overs=0)
    await wait_until(lambda: mi.overs >= 1, timeout=20)
    await w.cmd("declare", mi.captain(mi.batting_turn), ch)
    batter, bowler = mi.curr_batsman, mi.curr_bowler
    await w.click(ch.messages[-1], mi.captain(mi.batting_turn), "Yes")
    await wait_until(lambda: 1 in mi.innings_scorecards, timeout=20)
    for member in (batter, bowler):
        who = next(x for x in a + b if x.member == member)
        await wait_until(lambda who=who: any("Innings 1 is over — declared" in t for t in dm_titles(who)), timeout=5)
    await stop(w, mi)


@run
async def test_players_in_action_get_a_dm_at_stumps():
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=never_out)
    b = make_players(w, ["B0", "B1"], strategy=never_out)
    w.auto_next_day = False
    mi = await w.setup_match(ch, a, b, overs=2, days=2, innings_overs=0)   # stumps fall in the middle of the innings
    await wait_until(lambda: mi.stumps_called, timeout=20)
    assert mi.innings == 1 and mi.curr_batsman is not None and mi.curr_bowler is not None
    for member in (mi.curr_batsman, mi.curr_bowler):
        who = next(x for x in a + b if x.member == member)
        await wait_until(lambda who=who: any("Stumps" in t for t in dm_titles(who)), timeout=5)
    await stop(w, mi)


# ------------------------------------------------------------------ +talk and /talk
async def multi_match_in_play():
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1", "A2", "A3"], strategy=never_out)
    b = make_players(w, ["B0", "B1", "B2", "B3"], strategy=never_out)
    mi = await w.setup_match(ch, a, b, overs=10, days=1, mode="multi")
    await wait_until(lambda: mi.phase == "innings" and mi.curr_bowler is not None and len(mi.at_crease()) == 2,
                     timeout=20)
    return w, ch, a, b, mi


def talk_dms(players):
    return {x.member.id: [m.embed.description for m in x.member.dm_channel.messages
                          if m.embed is not None and "Message from your captain" in (m.embed.title or "")]
            for x in players}


@run
async def test_talk_goes_to_the_captains_own_players_in_action_only():
    w, ch, a, b, mi = await multi_match_in_play()
    bat_cap, bowl_cap = mi.captain(mi.batting_turn), mi.captain(mi.bowling_turn)
    batters = [m for m in mi.at_crease() if m != bat_cap]
    bowler = mi.curr_bowler
    before = len(ch.messages)
    await w.cmd("talk", bat_cap, ch, "rotate", "the", "strike")
    got = talk_dms(a + b)
    for m in batters:
        assert got[m.id] == ["rotate the strike"]       # both batters in multiplayer
    assert all(not got[x.member.id] for x in a + b if x.member not in batters)
    new = [m.text() for m in ch.messages[before:]]        # (the match also updates its scoreboard meanwhile)
    public = [t for t in new if "📣" in t]
    assert len(public) == 1 and "sent a message to their batters" in public[0]
    assert not any("rotate the strike" in t for t in new)  # the text itself stays private
    # the bowling captain reaches their bowler, not the batters
    await w.cmd("talk", bowl_cap, ch, "bowl", "6s")
    if bowler != bowl_cap:
        assert talk_dms(a + b)[bowler.id] == ["bowl 6s"]
    # someone who isn't a captain can't
    plain = next(x.member for x in a + b if x.member not in (bat_cap, bowl_cap))
    await w.cmd("talk", plain, ch, "hi")
    assert "Only a team's captain" in last(ch)
    await stop(w, mi)


@run
async def test_talk_has_a_cooldown_shared_with_the_slash_command():
    w, ch, a, b, mi = await multi_match_in_play()
    cap = mi.captain(mi.batting_turn)
    assert config.game["talk_cooldown_seconds"] == 10
    await w.cmd("talk", cap, ch, "first")
    await w.cmd("talk", cap, ch, "second")
    assert "Wait" in last(ch) and "before sending another" in last(ch)
    # /talk is refused too, privately
    inter = discord.Interaction(user=cap, channel=ch, client=w.bot)
    await w.bot.talk_slash(inter, "third")
    assert inter.response.sent[0]["ephemeral"] and "Wait" in inter.response.sent[0]["content"]
    # after 10 seconds it works again
    live_mod._talk_last[cap.id] -= 11
    await w.cmd("talk", cap, ch, "fourth")
    assert "sent a message" in last(ch)
    await stop(w, mi)


@run
async def test_slash_talk_answers_the_captain_privately_and_posts_one_notice():
    w, ch, a, b, mi = await multi_match_in_play()
    cap = mi.captain(mi.bowling_turn)
    bowler = mi.curr_bowler
    before = len(ch.messages)
    inter = discord.Interaction(user=cap, channel=ch, client=w.bot)
    await w.bot.talk_slash(inter, "yorkers please")
    reply = inter.response.sent[0]
    if bowler == cap:
        assert reply["ephemeral"] and "None of your players" in reply["content"]
    else:
        assert reply["ephemeral"] and "yorkers please" in reply["content"]
        assert talk_dms(a + b)[bowler.id] == ["yorkers please"]
        new = [m.text() for m in ch.messages[before:]]
        notices = [t for t in new if "📣" in t]
        assert len(notices) == 1 and "sent a message to their bowler" in notices[0]
        assert not any("yorkers" in t for t in new)
    assert any(c.__name__ == "talk_slash" for c in w.bot.tree.commands)
    await stop(w, mi)


@run
async def test_talk_needs_a_match_in_play():
    w, ch, p, mi = await lobby(4)
    await w.cmd("talk", mi.teamA_captain, ch, "hello")
    assert "no match in play" in last(ch)
    inter = discord.Interaction(user=mi.teamA_captain, channel=ch, client=w.bot)
    await w.bot.talk_slash(inter, "hello")
    assert inter.response.sent[0]["ephemeral"]
    await asyncio.sleep(0)
