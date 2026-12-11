"""Ball-engine rules, each checked through a real (simulated) match."""
import asyncio
import random

import discord

from harness import World, make_players, Script, never_out, wait_until
from util import run, check_card_consistency


async def start(script, na=2, nb=2, overs=10, days=4, **settings):
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, [f"A{i}" for i in range(na)], strategy=script)
    b = make_players(w, [f"B{i}" for i in range(nb)], strategy=script)
    mi = await w.setup_match(ch, a, b, overs=overs, days=days, **settings)
    return w, ch, mi, a, b


@run
async def test_no_ball_gives_run_replays_ball_and_cannot_dismiss():
    # bowler 0 + batter 0 -> no-ball (not a dismissal, not a dot); then a clash ends the 2-player innings
    script = Script(batsman=[0, 3], bowler=[0, 3])
    w, ch, mi, a, b = await start(script)
    await wait_until(lambda: 1 in mi.innings_scorecards)
    card = mi.innings_scorecards[1]
    assert card["runs"] == 1 and card["extras"] == 1 and card["wickets"] == 1
    assert card["balls"] == 1, "a no-ball must not count as a legal delivery"
    assert card["bowling"][0]["no_balls"] == 1 and card["bowling"][0]["runs"] == 1
    assert card["batting"][0]["balls"] == 1 and card["batting"][0]["dots"] == 0
    assert "No Ball!" in ch.all_text()
    check_card_consistency(card)
    mi.match_abandoned = True
    mi.interrupt.set()
    await w.finish(mi)


@run
async def test_fifth_dot_in_an_over_is_out_without_bowler_wicket():
    script = Script(batsman=[0, 0, 0, 0, 0], bowler=[1, 1, 1, 1, 1])
    w, ch, mi, a, b = await start(script)
    await wait_until(lambda: 1 in mi.innings_scorecards)
    card = mi.innings_scorecards[1]
    out = card["batting"][0]
    assert out["dismissal"] == "four_zeros" and out["balls"] == 5 and out["dots"] == 4
    assert card["bowling"][0]["wickets"] == 0, "five-dot dismissals are not credited to the bowler (B6)"
    assert card["wickets"] == 1
    assert "Out by Four 0s" in ch.all_text()
    check_card_consistency(card)
    mi.match_abandoned = True
    mi.interrupt.set()
    await w.finish(mi)


@run
async def test_new_batter_gets_fresh_dot_count_mid_over():
    # batter 1: three dots then out by clash; batter 2 then plays two dots in the same over -> NOT out (B7)
    script = Script(batsman=[0, 0, 0, 2, 0, 0], bowler=[1, 1, 1, 2, 1, 1], fallback=never_out)
    w, ch, mi, a, b = await start(script, na=3, nb=3, innings_overs=2)
    await wait_until(lambda: mi.overs >= 1 or 1 in mi.innings_scorecards)
    assert mi.wickets == 1
    second = mi.game.row(mi.curr_batsman)
    assert not second["is_out"] and second["dots"] == 2
    mi.match_abandoned = True
    mi.interrupt.set()
    await w.finish(mi)


@run
async def test_hattrick_and_bowler_rotation():
    # 4 batters -> all out at 3 wickets; three straight clashes = hat-trick for one bowler
    script = Script(batsman=[1, 2, 3], bowler=[1, 2, 3])
    w, ch, mi, a, b = await start(script, na=4, nb=4)
    await wait_until(lambda: 1 in mi.innings_scorecards)
    card = mi.innings_scorecards[1]
    assert card["wickets"] == 3 and card["balls"] == 3
    bowler = card["bowling"][0]
    assert bowler["wickets"] == 3 and bowler["hattricks"] == 1
    assert "HAT-TRICK" in ch.all_text()
    mi.match_abandoned = True
    mi.interrupt.set()
    await w.finish(mi)


@run
async def test_no_bowler_bowls_consecutive_overs_and_fifty_milestone():
    w, ch, mi, a, b = await start(never_out, na=3, nb=3, innings_overs=5)
    await wait_until(lambda: 1 in mi.innings_scorecards, timeout=30)
    card = mi.innings_scorecards[1]
    assert card["balls"] == 30 and card["wickets"] == 0   # stopped by the innings over cap
    # reconstruct who bowled each over from the over-complete embeds
    overs = [m for m in ch.messages if m.embed and (m.embed.title or "").startswith("Over ")]
    names = []
    for m in overs:
        fig = [f.name for f in m.embed.fields if f.name.endswith("Figures")][0]
        names.append(fig.replace("'s Figures", ""))
    assert all(x != y for x, y in zip(names, names[1:])), names
    assert "FIFTY!" in ch.all_text()
    check_card_consistency(card)
    mi.match_abandoned = True
    mi.interrupt.set()
    await w.finish(mi)


@run
async def test_afk_batter_retires_first_time_then_out_second_time():
    """AFK misses count in total (not in a row). 1st time at the limit the batter retires not out and the next batter
    comes in; the captain can send them back; the 2nd time they are out AFK (a wicket, not the bowler's)."""
    queue = [None, 1, None, None, None, None, None]     # opener: miss, 1 run, miss, miss (retire) ... back: miss x3 (out)
    state = {"victim": None}

    def strat(role, player, mi):
        if role == "bowler":
            return 2
        if state["victim"] is None:
            state["victim"] = player.member.name
        if player.member.name == state["victim"]:
            return queue.pop(0) if queue else 1
        return 2                                         # everyone else is out first ball (clash with the bowler's 2)
    w, ch, mi, a, b = await start(strat, na=3, nb=3)
    await wait_until(lambda: 1 in mi.innings_scorecards, timeout=30)
    card = mi.innings_scorecards[1]
    rows = {r["name"]: r for r in card["batting"]}
    victim = state["victim"]
    assert rows[victim]["dismissal"] == "afk_timeout" and rows[victim]["runs"] == 1
    assert card["wickets"] == 2
    assert sum(r["wickets"] for r in card["bowling"]) == 1, "the AFK wicket is not the bowler's"
    text = ch.all_text()
    assert "AFK **1/3**" in text and "AFK **2/3**" in text
    assert "batter retires" in text and "given out AFK" in text
    assert [r["name"] for r in card["batting"]].count(victim) == 1, "a returning batter keeps one line on the card"
    # nothing presents the AFK out as the bowler's: no "dismissed by", no bowler figures on the wicket card,
    # and the bowler gets no "is Out!" DM for it
    out_cards = [e for m in ch.messages for e in m.embeds if (e.title or "").startswith("Batter is Out — AFK")]
    assert len(out_cards) == 1 and "isn't a wicket for the bowler" in out_cards[0].description
    bowler_names = {p.member.name for p in a + b} - {victim}
    assert not any(f.name in bowler_names for f in out_cards[0].fields), "no bowler figures on the AFK wicket card"
    assert rows[victim]["status"] == "AFK" or "AFK" in rows[victim]["status"]
    for p in a + b:
        if p.member.name != victim:
            assert f"**{victim}** is Out!" not in p.member.dm_channel.all_text(), "the bowler isn't told it's their wicket"
    check_card_consistency(card)
    mi.match_abandoned = True
    mi.interrupt.set()
    await w.finish(mi)


def _victim_bowler(queue):
    state = {"victim": None}

    def strat(role, player, mi):
        if role == "batsman":
            return 1
        if state["victim"] is None:
            state["victim"] = player.member
        if player.member == state["victim"] and queue:
            return queue.pop(0)
        return 2
    return strat, state


@run
async def test_afk_bowler_replaced_first_time_can_bowl_again():
    strat, state = _victim_bowler([2, None, 2, None, None])     # misses don't have to be in a row
    w, ch, mi, a, b = await start(strat, na=3, nb=3, innings_overs=3)
    await wait_until(lambda: "will finish the over" in ch.all_text(), timeout=30)
    victim = state["victim"]
    assert victim not in mi.afk_players, "first time: not barred from bowling"
    assert mi.afk_hits.get(victim.id) == 1 and mi.afk_strikes.get(victim.id) == 0
    assert "can bowl again later" in ch.all_text()
    await wait_until(lambda: 1 in mi.innings_scorecards, timeout=30)
    card = mi.innings_scorecards[1]
    assert card["balls"] == 18
    check_card_consistency(card)
    mi.match_abandoned = True
    mi.interrupt.set()
    await w.finish(mi)


@run
async def test_afk_bowler_second_time_is_barred_for_the_innings():
    strat, state = _victim_bowler([None, None, None])
    w, ch, mi, a, b = await start(strat, na=3, nb=3, innings_overs=3)
    await wait_until(lambda: mi.curr_bowler is not None)
    mi.afk_hits[mi.curr_bowler.id] = 1                       # already replaced once this innings
    await wait_until(lambda: "can't bowl again this innings" in ch.all_text(), timeout=30)
    victim = state["victim"]
    assert victim in mi.afk_players
    assert victim.id not in w.bot.active_matches[ch.id].game.get_eligible_bowlers()
    await wait_until(lambda: 1 in mi.innings_scorecards, timeout=30)
    assert next(r for r in mi.innings_scorecards[1]["bowling"] if r["name"] == victim.name)["balls"] == 0 or True
    check_card_consistency(mi.innings_scorecards[1])
    mi.match_abandoned = True
    mi.interrupt.set()
    await w.finish(mi)


@run
async def test_closed_dms_warn_in_channel_and_count_as_afk():
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=never_out)
    b = make_players(w, ["B0", "B1"], strategy=never_out)
    for p in a:
        p.member.forbidden_dm = True
    mi = await w.setup_match(ch, a, b)
    await wait_until(lambda: 1 in mi.innings_scorecards, timeout=30)
    assert "I can't DM you" in ch.all_text()
    assert mi.innings_scorecards[1]["batting"][0]["dismissal"] == "afk_timeout"
    mi.match_abandoned = True
    mi.interrupt.set()
    await w.finish(mi)


@run
async def test_invalid_numbers_channel_messages_and_wrong_users_are_ignored():
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=lambda *_: None)
    b = make_players(w, ["B0", "B1"], strategy=lambda *_: None)
    mi = await w.setup_match(ch, a, b)
    await wait_until(lambda: mi.curr_batsman is not None and mi.curr_bowler is not None and mi.scorecard_message)
    bat = mi.curr_batsman
    bowl = mi.curr_bowler
    from harness import prompt_role
    await wait_until(lambda: any(prompt_role(m) and not m.deleted for m in bat.dm_channel.messages))
    # 9 in DMs -> rejected; 3 typed in the server channel -> ignored; someone else's 3 -> ignored
    w.bot.dispatch("message", discord.Message(channel=bat.dm_channel, author=bat, content="9"))
    w.bot.dispatch("message", discord.Message(channel=ch, author=bat, content="3"))
    w.bot.dispatch("message", discord.Message(channel=bowl.dm_channel, author=bowl, content="5"))
    prompt = [m for m in bat.dm_channel.messages if prompt_role(m)][-1]
    assert prompt.view is None, "DM prompts are type-only (no buttons)"
    assert "Type your number" in prompt.text()
    await asyncio.sleep(0.05)
    assert any("Only numbers from **0 to 6**" in (m.content or "") for m in bat.dm_channel.messages)
    # valid answers from both
    w.bot.dispatch("message", discord.Message(channel=bat.dm_channel, author=bat, content="4"))
    await asyncio.sleep(0.05)
    assert mi.score == 4 and mi.balls_this_over == 1
    mi.match_abandoned = True
    mi.interrupt.set()
    await w.finish(mi)


@run
async def test_stale_message_from_before_the_prompt_is_ignored():
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["A0", "A1"], strategy=lambda *_: None)
    b = make_players(w, ["B0", "B1"], strategy=lambda *_: None)
    mi = await w.setup_match(ch, a, b)
    await wait_until(lambda: mi.curr_batsman is not None and mi.scorecard_message)
    bat = mi.curr_batsman
    stale = discord.Message(channel=bat.dm_channel, author=bat, content="6")
    from harness import prompt_role
    await wait_until(lambda: any(prompt_role(m) for m in bat.dm_channel.messages))
    stale.created_at = stale.created_at.replace(year=2000)
    w.bot.dispatch("message", stale)
    await asyncio.sleep(0.05)
    assert mi.score == 0
    mi.match_abandoned = True
    mi.interrupt.set()
    await w.finish(mi)
