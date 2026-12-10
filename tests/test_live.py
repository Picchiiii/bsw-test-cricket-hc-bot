"""In-match commands: +np, +mstats, +timeline, +prevovers, +h2h, +comm, +squads, +required, +pl, lobby buttons."""
import asyncio

from harness import World, make_players, wait_until
from util import run


class Switch:
    """Batter scores 2 (bowler 1) until `out` is set; then the batter copies the bowler and is out once."""

    def __init__(self):
        self.out = False

    def __call__(self, role, player, mi):
        if role == "bowler":
            return 1
        if self.out:
            self.out = False
            return 1
        return 2


def last(ch):
    return ch.messages[-1].text()


async def say(w, name, who, ch, *args) -> str:
    """Run a command and return every plain-text reply it produced (ignores scoreboard re-sends)."""
    n = len(ch.messages)
    await w.cmd(name, who, ch, *args)
    return "\n".join(m.text() for m in ch.messages[n:] if not m.embeds)


async def new_match(strategy, na=3, nb=3):
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, [f"A{i}" for i in range(na)], strategy=strategy)
    b = make_players(w, [f"B{i}" for i in range(nb)], strategy=strategy)
    mi = await w.setup_match(ch, a, b, overs=10, days=3)
    return w, ch, mi, a, b


async def stop(w, mi):
    mi.match_abandoned = True
    mi.interrupt.set()
    mi.resume_event.set()
    try:
        await asyncio.wait_for(mi.task, 10)
    except Exception:
        pass


@run
async def test_np_chooses_the_next_batter_after_a_wicket():
    sw = Switch()
    w, ch, mi, a, b = await new_match(sw)
    await wait_until(lambda: mi.curr_batsman is not None and mi.curr_bowler is not None)
    bat_cap = mi.captain(mi.batting_turn)
    bowl_cap = mi.captain(mi.bowling_turn)
    team = mi.teamA if mi.batting_turn == "A" else mi.teamB
    waiting = [p for p in team if p != mi.curr_batsman]
    choice = waiting[0]
    # usage, wrong captain, batter already in
    assert "Usage" in await say(w, "np", bat_cap, ch)
    assert "captain" in await say(w, "np", bowl_cap, ch, choice)
    assert "already batting" in await say(w, "np", bat_cap, ch, mi.curr_batsman)
    assert "will bat next" in await say(w, "np", bat_cap, ch, choice)
    first = mi.curr_batsman
    sw.out = True
    await wait_until(lambda: mi.curr_batsman not in (None, first), timeout=10)
    assert mi.curr_batsman == choice
    # bowling captain: the current bowler can't bowl the next over
    assert "can't bowl two overs in a row" in await say(w, "np", bowl_cap, ch, mi.curr_bowler)
    await stop(w, mi)


@run
async def test_unchosen_next_batter_is_sent_automatically():
    sw = Switch()
    w, ch, mi, a, b = await new_match(sw)
    w.captain_mode = "ignore"            # the captain doesn't answer the "who's next" prompt
    await wait_until(lambda: mi.curr_batsman is not None and mi.curr_bowler is not None)
    first = mi.curr_batsman
    sw.out = True
    await wait_until(lambda: mi.curr_batsman not in (None, first), timeout=10)
    team = mi.teamA if mi.batting_turn == "A" else mi.teamB
    assert mi.curr_batsman in team and mi.curr_batsman != first
    await stop(w, mi)


@run
async def test_match_info_commands_reply():
    sw = Switch()
    w, ch, mi, a, b = await new_match(sw)
    await wait_until(lambda: mi.overs >= 1 and mi.curr_batsman is not None)
    bat, bowl = mi.curr_batsman, mi.curr_bowler
    checks = [
        ("mstats", [bat], "A" if False else None),
        ("timeline", [bat], None),
        ("timeline", [bowl, "bowl"], None),
        ("prevovers", [bowl], None),
        ("h2h", [bat, bowl], None),
        ("comm", [], None),
        ("squads", [], None),
        ("required", [], None),
        ("pl", [], None),
    ]
    for name, args, _ in checks:
        n = len(ch.messages)
        await w.cmd(name, bat, ch, *args)
        new = ch.messages[n:]
        assert new and any(m.embeds for m in new), f"{name} sent no embed: {[m.text() for m in new]}"
    # timeline of the bowler shows bowling actions
    await w.cmd("timeline", bat, ch, bowl, "bowl")
    assert "bowl" in ch.messages[-1].embeds[0].title.lower() or any(
        "bowl" in (f.name or "").lower() for f in ch.messages[-1].embeds[0].fields) or "bowl" in (
        ch.messages[-1].embeds[0].description or "").lower()
    # h2h needs opposite teams
    assert "opposite teams" in await say(w, "h2h", bat, ch, bat, bat)
    # +pl in a match carries the match page link button
    await w.cmd("pl", bat, ch)
    assert ch.messages[-1].view is not None
    await stop(w, mi)


@run
async def test_no_match_replies():
    w = World()
    await w.setup()
    ch = w.channel()
    p = make_players(w, ["Solo"])[0]
    for name in ("mstats", "timeline", "prevovers", "comm", "squads", "required", "np"):
        await w.cmd(name, p, ch, "x") if name == "np" else await w.cmd(name, p, ch)
        assert "no match in play" in last(ch).lower(), name


@run
async def test_lobby_buttons_lock_toss_start():
    w = World()
    await w.setup()
    ch = w.channel()
    a = make_players(w, ["H", "A1"])
    b = make_players(w, ["B0", "B1"])
    host = a[0]
    await w.cmd("create", host, ch)
    mi = w.bot.active_matches[ch.id]
    for p in (b[0], a[1], b[1]):
        await w.cmd("join", p, ch)
    lobby = next(m for m in reversed(ch.messages) if m.view is not None and any(
        getattr(c, "label", "") == "Join Match" for c in m.view.children))
    labels = [getattr(c, "label", "") for c in lobby.view.children]
    assert any(l.startswith("Lock") for l in labels) and "Toss" in labels and "Start" in labels
    # only the host can lock
    inter = await w.click(lobby, b[0], "Lock")
    assert inter.response.sent and not mi.lobby_lock
    await w.click(lobby, host, "Lock")
    assert mi.lobby_lock
    n = len(ch.messages)
    await w.click(lobby, host, "Toss")
    assert any(m.view is not None and getattr(m.view, "allowed_user", None) is not None for m in ch.messages[n:])
