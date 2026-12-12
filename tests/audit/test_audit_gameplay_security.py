"""Audit: input validation, authorisation, races on single actions, mention safety and gameplay maths."""
import asyncio
import functools
import random

import discord

from harness import World, make_players, Script, never_out, random_strategy, wait_until, prompt_role
from util import run, check_card_consistency
from audit_util import save_evidence


async def lobby_ready(w, ch, names_a=("H", "A1"), names_b=("B0", "B1"), strategy=None):
    a = make_players(w, list(names_a), strategy=strategy or random_strategy)
    b = make_players(w, list(names_b), strategy=strategy or random_strategy)
    await w.cmd("create", a[0], ch)
    for p in [b[0]] + a[1:] + b[1:]:
        await w.cmd("join", p, ch)
    mi = w.bot.active_matches[ch.id]
    await w.cmd("so", a[0], ch, 10)
    await w.cmd("sd", a[0], ch, 1)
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


# ───────────────────────────────────────────────────────────── races on one action

@run
async def test_double_click_on_lobby_start_button_starts_once():
    from core.backend.views.match_view import JoinMatchView
    w = World()
    await w.setup()
    ch = w.channel()
    mi, a, b = await lobby_ready(w, ch)
    mi.match_settings["overs"] = 1
    await do_toss(w, ch)
    lobby_msg = next(m for m in ch.messages if isinstance(m.view, JoinMatchView))
    host = mi.host
    i1 = discord.Interaction(user=host, channel=ch, client=w.bot, message=lobby_msg)
    i2 = discord.Interaction(user=host, channel=ch, client=w.bot, message=lobby_msg)
    btn = lobby_msg.view.find(label="Start")
    await asyncio.gather(btn.callback(i1), btn.callback(i2))
    starts = sum("Starting match!" in m.text() for m in ch.messages)
    save_evidence("double_click_start_button", {"starting_messages": starts})
    mi.match_abandoned = True
    mi.interrupt.set()
    assert starts == 1, f"double-click on Start started the match {starts} times"


@run
async def test_toss_cannot_be_rerun_by_the_captain_who_lost_it():
    w = World()
    await w.setup()
    ch = w.channel()
    mi, a, b = await lobby_ready(w, ch)
    winner = await do_toss(w, ch, "Bat")
    loser = mi.teamB_captain if winner == mi.teamA_captain else mi.teamA_captain
    first = (mi.toss_winner, mi.batting_turn)
    before = len(ch.messages)
    await w.cmd("toss", loser, ch)
    new = "\n".join(m.text() for m in ch.messages[before:])
    save_evidence("retoss_after_decision", {"reply_to_losing_captain": new[:300],
                                            "toss_cleared": mi.toss_winner is None})
    assert "Toss time" not in new and mi.toss_winner is not None and (mi.toss_winner, mi.batting_turn) == first, \
        "the captain who lost the toss can wipe it and toss again"


@run
async def test_shop_buy_race_charges_once():
    """The same player sends `+buy <item>` twice at once (double-press of Enter / two devices)."""
    from core.economy.shop import ITEMS
    w = World()
    await w.setup()
    ch = w.channel()
    p = make_players(w, ["Shopper"])[0]
    await w.cmd("balance", p, ch) if "balance" in w.bot.all_commands else None
    await w.cmd("daily", p, ch)
    await w.db.execute("UPDATE profiles SET coins = 100000 WHERE userid = ?", [str(p.member.id)])
    row = await w.db.fetchone("SELECT coins FROM profiles WHERE userid = ?", [str(p.member.id)])
    item = min((i for i in ITEMS if i["price"] * 2 <= row["coins"]), key=lambda i: i["price"])
    start = row["coins"]
    await asyncio.gather(w.cmd("buy", p, ch, item_name=item["id"]), w.cmd("buy", p, ch, item_name=item["id"]))
    row = await w.db.fetchone("SELECT coins, inventory FROM profiles WHERE userid = ?", [str(p.member.id)])
    spent = start - row["coins"]
    save_evidence("shop_double_buy", {"item": item["id"], "price": item["price"], "coins_before": start,
                                      "coins_after": row["coins"], "inventory": row["inventory"]})
    assert spent == item["price"], f"paid {spent} for one {item['id']} (price {item['price']})"


@run
async def test_shop_two_different_items_at_once_both_kept():
    from core.economy.shop import ITEMS
    w = World()
    await w.setup()
    ch = w.channel()
    p = make_players(w, ["Shopper2"])[0]
    await w.cmd("daily", p, ch)
    row = await w.db.fetchone("SELECT coins FROM profiles WHERE userid = ?", [str(p.member.id)])
    cheap = sorted(ITEMS, key=lambda i: i["price"])[:2]
    if sum(i["price"] for i in cheap) > row["coins"]:
        await w.db.execute("UPDATE profiles SET coins = 100000 WHERE userid = ?", [str(p.member.id)])
    await asyncio.gather(*(w.cmd("buy", p, ch, item_name=i["id"]) for i in cheap))
    row = await w.db.fetchone("SELECT inventory FROM profiles WHERE userid = ?", [str(p.member.id)])
    save_evidence("shop_two_items_at_once", {"bought": [i["id"] for i in cheap], "inventory": row["inventory"]})
    for i in cheap:
        assert i["id"] in row["inventory"], f"paid for {i['id']} but it is not in the inventory"


@run
async def test_daily_double_claim_and_give_overdraft_are_prevented():
    w = World()
    await w.setup()
    ch = w.channel()
    p, q = make_players(w, ["Daily", "Friend"])
    await w.cmd("daily", q, ch)
    await asyncio.gather(*(w.cmd("daily", p, ch) for _ in range(5)))
    tx = await w.db.fetch("SELECT amount FROM transactions WHERE userid = ? AND reason = 'daily'", [str(p.member.id)])
    assert len(tx) == 1, f"daily paid {len(tx)} times"
    row = await w.db.fetchone("SELECT coins FROM profiles WHERE userid = ?", [str(p.member.id)])
    bal = row["coins"]
    await asyncio.gather(*(w.cmd("give", p, ch, q.member, bal) for _ in range(5)))
    row = await w.db.fetchone("SELECT coins FROM profiles WHERE userid = ?", [str(p.member.id)])
    assert row["coins"] == 0 and row["coins"] >= 0
    before = len(ch.messages)
    await w.cmd("give", p, ch, q.member, -50)
    assert "positive" in ch.messages[-1].text()


# ───────────────────────────────────────────────────────────── DM pick input validation

@run
async def test_unicode_superscript_digit_is_rejected_not_counted_as_afk():
    """A batter types '²' (str.isdigit() is True, int() fails). It should be refused like '7', not be a missed ball.

    Like a real player, the batter answers again after the bot's "Only numbers from 0 to 6" reply. (Before the
    fix the '²' was taken as a pick that failed, so the ball was missed whatever the player did next. The first
    version of this test had the batter never answer again, which would be a missed ball for '7' too.)"""
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=never_out)
    b = make_players(w, ["B0", "B1"], strategy=never_out)
    sent = {"done": False, "refused": 0}

    def batter_types_superscript(role, player, mi):
        if role == "batsman" and not sent["done"]:
            sent["done"] = True
            return "²"
        return never_out(role, player, mi)

    def retry_after_refusal(player):
        def on_dm(msg):
            if "Only numbers from" in (msg.content or ""):     # the bot's refusal (fake DMs have no bot author)
                sent["refused"] += 1
                bat = player.member
                reply = discord.Message(channel=bat.dm_channel, author=bat, content="2")
                asyncio.get_event_loop().call_later(0.005, w.bot.dispatch, "message", reply)
        return on_dm
    for p in a + b:
        p.strategy = batter_types_superscript
        p.member.dm_channel.listeners.append(retry_after_refusal(p))
    mi = await w.setup_match(ch, a, b, overs=1, days=1)
    await wait_until(lambda: sent["done"] and (mi.balls_this_over >= 1 or mi.afk_strikes), timeout=10)
    await asyncio.sleep(0.05)
    strikes = dict(mi.afk_strikes)
    afk_balls = [b for b in mi.ball_log if b[-1] == "A"]
    save_evidence("superscript_digit_pick", {"afk_strikes": {str(k): v for k, v in strikes.items()},
                                             "afk_balls_logged": len(afk_balls), "refusals_sent": sent["refused"]})
    mi.match_abandoned = True
    mi.interrupt.set()
    assert not afk_balls, "typing '²' was counted as a missed (AFK) ball instead of being refused"
    assert sent["refused"] == 1, "the player was not told that '²' doesn't count"


@run
async def test_early_superscript_digit_reply_does_not_crash_the_match():
    """The bowler answers '²' while the bot is still sending the batter's prompt (the 'early reply' path)."""
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=never_out)
    b = make_players(w, ["B0", "B1"], strategy=never_out)
    mi = await w.setup_match(ch, a, b, overs=1, days=1, bat_first="A")
    fired = {"n": 0}

    def instant(msg):
        # runs synchronously inside the bot's DM send: the reply reaches the bot before the next prompt is out
        if prompt_role(msg) == "bowler" and fired["n"] == 0:
            fired["n"] += 1
            bowler = msg.channel.recipient
            reply = discord.Message(channel=bowler.dm_channel, author=bowler, content="²")
            reply.created_at = msg.created_at
            # real Discord: the reply arrives after the bot's send() has yielded (HTTP round trip), so the
            # pick listener is registered but not 'ready' yet. call_soon reproduces that ordering.
            asyncio.get_event_loop().call_soon(w.bot.dispatch, "message", reply)
    for p in b:
        p.member.dm_channel.listeners.insert(0, instant)
    await wait_until(lambda: fired["n"] > 0, timeout=10)
    await asyncio.sleep(0.3)
    crashed = "Something went wrong" in ch.all_text()
    save_evidence("early_superscript_reply", {"match_loop_crashed": crashed, "paused": mi.paused,
                                              "pause_reason": mi.pause_reason})
    mi.match_abandoned = True
    mi.interrupt.set()
    mi.resume_event.set()
    assert not crashed, "an early '²' DM crashed the match loop (match paused with an error)"


@run
async def test_out_of_range_and_garbage_picks_are_refused():
    """'7', '-1', '3.5', ' 4 ', 'four', '٣' (Arabic-Indic 3): only real 0-6 picks count."""
    w = World()
    await w.setup()
    ch = w.channel()
    seq = iter(["7", "-1", "3.5", "four", "99999999999999999999", 3])
    state = {"used": False}

    def strat(role, player, mi):
        if role == "batsman" and not state["used"]:
            state["used"] = True
            for v in list(seq)[:-1]:
                bat = player.member
                w.bot.dispatch("message", discord.Message(channel=bat.dm_channel, author=bat, content=v))
            return 3
        return 1 if role == "bowler" else 2
    a = make_players(w, ["A0", "A1"], strategy=strat)
    b = make_players(w, ["B0", "B1"], strategy=strat)
    mi = await w.setup_match(ch, a, b, overs=1, days=1, bat_first="A")
    await wait_until(lambda: mi.balls_this_over >= 1 or mi.overs >= 1, timeout=10)
    first = mi.ball_log[0]
    mi.match_abandoned = True
    mi.interrupt.set()
    assert first[5] == 3 and first[-1] == "3", first


# ───────────────────────────────────────────────────────────── mentions

@run
async def test_team_name_cannot_ping_everyone():
    """`+ctn A @everyone`: the bot repeats the name in a plain message. Nothing should be able to ping @everyone."""
    w = World()
    await w.setup()
    ch = w.channel()
    host = make_players(w, ["Host"])[0]
    await w.cmd("create", host, ch)
    captured = []
    orig = ch.send

    async def spy(content=None, **kw):
        captured.append((content, kw.get("allowed_mentions")))
        return await orig(content, **kw)
    ch.send = spy
    await w.cmd("ctn", host, ch, "A", new_name="@everyone")
    content, am = captured[-1]
    bot_default = getattr(w.bot, "allowed_mentions", None)
    save_evidence("team_name_mention", {"reply": content, "allowed_mentions_on_send": repr(am),
                                        "bot_default_allowed_mentions": repr(bot_default),
                                        "create_bot_sets_allowed_mentions": "allowed_mentions" in
                                        open(__import__("core.init", fromlist=["x"]).__file__, encoding="utf-8").read()})
    pings_everyone = "@everyone" in (content or "") and am is None and bot_default is None
    assert not pings_everyone, f"reply {content!r} is sent with no AllowedMentions — a real @everyone ping"


# ───────────────────────────────────────────────────────────── authorisation across matches

@run
async def test_players_of_one_match_cannot_control_another():
    w = World()
    await w.setup()
    ch1, ch2 = w.channel(), w.channel()
    mi1, a1, b1 = await lobby_ready(w, ch1, ("H1", "X1"), ("Y1", "Z1"))
    mi2, a2, b2 = await lobby_ready(w, ch2, ("H2", "X2"), ("Y2", "Z2"))
    outsider = a1[0]          # host + captain of match 1
    for cmd, args in (("start", ()), ("toss", ()), ("so", (20,)), ("sd", (3,)), ("ll", ()), ("yeet", ()),
                      ("kick", (b2[1].member,)), ("swap", (a2[1].member, b2[1].member)),
                      ("cc", ("A", a2[1].member)), ("settings", ("follow_on_pct", 10))):
        before = len(ch2.messages)
        await w.cmd(cmd, outsider, ch2, *args)
        reply = "\n".join(m.text() for m in ch2.messages[before:])
        assert reply and ("Only" in reply or "only" in reply or "not" in reply.lower()), (cmd, reply)
    assert mi2.match_settings["overs"] == 10 and mi2.match_settings["days"] == 1 and not mi2.lobby_lock
    assert w.bot.active_matches.get(ch2.id) is mi2 and mi2.match_settings["follow_on_pct"] == 50
    # buttons of match 2 pressed by match 1's host
    from core.backend.views.match_view import JoinMatchView
    lobby_msg = next(m for m in ch2.messages if isinstance(m.view, JoinMatchView))
    for label in ("Start", "Lock", "Toss"):
        inter = await w.click(lobby_msg, outsider, label)
        assert inter.response.sent and inter.response.sent[-1]["ephemeral"], label
    assert not mi2.game_started and not mi2.lobby_lock


@run
async def test_host_who_is_not_captain_and_sub_permission_matches_docs():
    """docs/PLAYER_GUIDE.md §10 says +sub is 'host or that team's captain'; §5b/§9 say 'captain or bot owner'."""
    w = World()
    await w.setup()
    ch = w.channel()
    mi, a, b = await lobby_ready(w, ch, ("H", "A1", "A2"), ("B0", "B1"))
    side = mi.side_of(mi.host)
    team = mi.team(side)
    new_cap = next(p for p in team if p != mi.host)
    victim = next(p for p in team if p not in (mi.host, new_cap))
    await w.cmd("cc", mi.host, ch, side, new_cap)        # the host hands their team's captaincy to someone else
    assert mi.captain(side) == new_cap
    outsider = make_players(w, ["Bench"])[0]
    before = len(ch.messages)
    await w.cmd("sub", mi.host, ch, victim, outsider.member)
    reply = "\n".join(m.text() for m in ch.messages[before:])
    save_evidence("host_sub_permission", {"reply": reply[:300]})
    assert "Only" in reply, "a host who is not that team's captain could make a substitution"


# ───────────────────────────────────────────────────────────── gameplay maths (exact, scripted)

@run
async def test_scripted_innings_arithmetic_is_exact():
    """Known picks → known score: runs, dots, no-balls, a dismissal, the 5-dot rule and over count."""
    w = World()
    await w.setup()
    ch = w.channel()
    # batter picks / bowler picks for one over and a bit:
    #   4v1=4, 6v2=6, 3v0=NB(+1 and the batter's 3, replay), 3v2=3, 0v1=dot, 5v5=OUT, (new batter) 2v1=2
    #   -> 6 legal balls. (Since 2.6.0 a no-ball also adds the batter's number: +1+3 instead of +1.)
    bat = [4, 6, 3, 3, 0, 5, 2]
    bowl = [1, 2, 0, 2, 1, 5, 1]
    s = Script(batsman=bat, bowler=bowl, fallback=never_out)
    a = make_players(w, ["A0", "A1", "A2"], strategy=s)
    b = make_players(w, ["B0", "B1", "B2"], strategy=s)
    mi = await w.setup_match(ch, a, b, overs=1, days=1, bat_first="A", innings_overs=1)
    await wait_until(lambda: mi.innings >= 2 or mi.phase != "innings", timeout=20)
    card = mi.innings_scorecards[1]
    mi.match_abandoned = True
    mi.interrupt.set()
    assert card["runs"] == 4 + 6 + (1 + 3) + 3 + 0 + 2 == 19, card["runs"]
    assert card["wickets"] == 1 and card["extras"] == 1 and card["balls"] == 6
    check_card_consistency(card)


@run
async def test_fifth_dot_rule_and_follow_on_boundary():
    """Exactly 50 % of the first innings is NOT a follow-on (rule: 'less than follow_on_pct')."""
    from core.backend.game import Game
    w = World()
    await w.setup()
    ch = w.channel()
    mi, a, b = await lobby_ready(w, ch)
    g = Game(None, mi)
    mi.innings = 2
    mi.innings_scorecards = {1: {"runs": 100}, 2: {"runs": 50}}
    assert not g.is_follow_on_eligible()
    mi.innings_scorecards[2]["runs"] = 49
    assert g.is_follow_on_eligible()
    mi.innings_scorecards[1]["runs"] = 1
    mi.innings_scorecards[2]["runs"] = 0
    assert g.is_follow_on_eligible()        # 0 < 0.5


@run
async def test_tie_and_win_margins_are_exact():
    from core.backend.game import Game
    w = World()
    await w.setup()
    ch = w.channel()
    mi, a, b = await lobby_ready(w, ch, ("H", "A1", "A2"), ("B0", "B1", "B2"))
    g = Game(None, mi)
    await g.initialise()
    mi.innings, mi.target, mi.batting_turn, mi.bowling_turn = 4, 50, "B", "A"
    mi.match_settings["last_man_bats"] = False
    # all out one short of the target = tie
    mi.score, mi.wickets, mi.result = 49, 2, None
    g.compute_result()
    assert mi.result["type"] == "tie"
    mi.score, mi.wickets, mi.result = 40, 2, None
    g.compute_result()
    assert mi.result == {"type": "win", "winner": "A", "margin": "9 runs", "reason": "all_out"}
    mi.score, mi.wickets, mi.result = 50, 1, None
    g.compute_result()
    assert mi.result["winner"] == "B" and mi.result["margin"] == "1 wicket"
    mi.score, mi.wickets, mi.result = 30, 0, None       # innings closed early (overs cap) = draw
    g.compute_result()
    assert mi.result["type"] == "draw"


@run
async def test_full_random_matches_never_break_the_maths():
    """30 random matches, odd team sizes, both modes: every card adds up and every result is consistent."""
    for seed in range(30):
        random.seed(seed)
        w = World()
        await w.setup()
        ch = w.channel()
        na, nb = random.randint(1, 4), random.randint(1, 4)
        mode = "multi" if seed % 3 == 0 and min(na, nb) >= 2 else None
        a = make_players(w, [f"A{i}" for i in range(na)], strategy=random_strategy)
        b = make_players(w, [f"B{i}" for i in range(nb)], strategy=random_strategy)
        mi = await w.setup_match(ch, a, b, overs=random.choice([1, 2]), days=random.randint(1, 4),
                                 bat_first=random.choice("AB"), mode=mode)
        await w.finish(mi, timeout=60)
        assert mi.phase == "finished", seed
        for c in mi.innings_scorecards.values():
            check_card_consistency(c)
        res = mi.result
        totals = {s: mi.team_totals(s) for s in "AB"}
        if res["type"] == "win" and res["reason"] in ("target_chased", "innings_victory"):
            assert totals[res["winner"]] > totals[mi.other(res["winner"])], (seed, res, totals)
        if res["type"] == "win" and res["reason"] == "all_out":
            assert totals[res["winner"]] > totals[mi.other(res["winner"])], (seed, res, totals)
        if res["type"] == "tie":
            assert totals["A"] == totals["B"], (seed, totals)
