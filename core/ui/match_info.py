"""Read-only views of a running match: the full `players` card, per-player match stats, timelines, overs, h2h."""
import discord

from core.backend.checks import GameChecks
from core.backend.cpu import is_cpu
from core.backend.lobby import get_player_suffix, settings_lines, tournament_stage_text
from core.config import config
from core.ui import theme

AFK_TOKEN = "⏱️"


def code_token(code: str, pick=None, role: str = "bat") -> str:
    """Emoji for one logged delivery from this player's point of view."""
    if code == "A":
        return AFK_TOKEN
    if code == "NB":
        return theme.ball_emoji("NB")
    if code == "W":
        return theme.ball_emoji("W")
    return theme.ball_emoji(code)


def pick_token(pick) -> str:
    if pick is None:
        return AFK_TOKEN
    if int(pick) == 0:
        return theme.ball_emoji("0")
    return theme.ball_emoji(str(pick))


def own_entries(mi, player_id, role: str) -> list[dict]:
    """This player's deliveries for a role, without the balls replayed because the *other* player was AFK."""
    out = []
    for b in mi.balls_for(player_id, role):
        if b["code"] == "A" and b["pick"] is not None:
            continue
        out.append(b)
    return out


def default_role(mi, player) -> str:
    """'bat' if they are batting (or batted last), 'bowl' if they are bowling (or bowled last)."""
    if player == mi.curr_batsman or player == getattr(mi, "non_striker", None):
        return "bat"
    if player == mi.curr_bowler:
        return "bowl"
    entries = mi.balls_for(player.id)
    if entries:
        return entries[-1]["role"]
    side = mi.side_of_any(player)
    return "bat" if side == mi.batting_turn else "bowl"


def name_of(mi, pid) -> str:
    pid = str(pid)
    for p in mi.featured_players():
        if str(p.id) == pid:
            return p.name
    return "?"


def summarise(entries: list[dict], role: str) -> dict:
    """Totals over a list of logged deliveries."""
    t = {"balls": 0, "runs": 0, "dots": 0, "fours": 0, "sixes": 0, "outs": 0, "no_balls": 0, "afk": 0}
    for b in entries:
        code = b["code"]
        if code == "A":
            t["afk"] += 1
        elif code == "NB":
            # +1 to the bowler's figures, plus the batter's number (off the bat; it is not a ball faced)
            t["no_balls"] += 1
            bat_pick = int((b.get("pick") if role == "bat" else b.get("opp_pick")) or 0)
            t["runs"] += bat_pick + (1 if role == "bowl" else 0)
            t["fours"] += role == "bat" and bat_pick == 4
            t["sixes"] += role == "bat" and bat_pick == 6
        elif code == "W":
            t["balls"] += 1
            t["outs"] += 1
        else:
            r = int(code)
            t["balls"] += 1
            t["runs"] += r
            t["dots"] += r == 0
            t["fours"] += r == 4
            t["sixes"] += r == 6
    return t


# ─────────────────────────────────────────────────────────────── +players (full match info)
def match_info_embed(mi) -> discord.Embed:
    """Everything about a match in play: scores, who's in, squads, settings, link."""
    game = mi.game
    a, b = mi.team_name("A"), mi.team_name("B")
    e = discord.Embed(title=f"{theme.STADIUM} {a} v/s {b}", color=theme.CREAM)
    url = theme.match_url(mi.match_id)
    if url:
        e.url = url
    info = getattr(mi, "tournament", None)
    head = []
    if info:
        stage = tournament_stage_text(info)
        head.append(f"🏆 **{info['name']}** — match **#{info['number']}**" + (f" • {stage}" if stage else ""))
    state = {"innings": "🏏 In play", "break": "☕ Innings break", "finished": "🏁 Finished"}.get(mi.phase, mi.phase)
    if mi.paused:
        state = "⏸️ Paused"
    elif mi.stumps_called:
        state = "🌙 Stumps"
    head.append(f"{state} • Day **{mi.crr_day}/{mi.match_settings.get('days') or '?'}** • Innings **{mi.innings}** • "
                f"{mi.match_settings.get('overs')} overs/day • Host **{mi.host.name if mi.host else '?'}**")
    if getattr(mi, "mode", "classic") == "multi":
        head.append("👥 **Multiplayer** — two batters bat together")
    if game is not None and mi.phase == "innings":
        head.append(game.compute_scorecard())
    elif mi.innings_scorecards:
        head.append("\n".join(
            f"`{c['team_name']} {theme.ordinal(n)} inns {c['runs']}/{c['wickets']}{'d' if c.get('declared') else ''} ({c['overs']})`"
            for n, c in sorted(mi.innings_scorecards.items())))
    e.description = theme.truncate("\n".join(head), 4000)

    if game is not None and mi.phase == "innings":
        bat, bowl = mi.curr_batsman, mi.curr_bowler
        crease = []
        if bat is not None:
            r = game.row(bat) or {}
            star = "*" if mi.is_multi else ""
            crease.append(f"{theme.BAT} **{bat.name}{star}** {r.get('runs', 0)} ({r.get('balls', 0)})")
            if mi.is_multi:
                if mi.non_striker is not None:
                    r = game.row(mi.non_striker) or {}
                    crease.append(f"{theme.BAT} {mi.non_striker.name} {r.get('runs', 0)} ({r.get('balls', 0)})")
                crease.append(f"-# 🤝 Partnership {mi.partnership.get('runs', 0)} ({mi.partnership.get('balls', 0)} balls)"
                              + (" • batting alone" if mi.non_striker is None else " • * = on strike"))
        if bowl is not None:
            r = game.row(bowl) or {}
            crease.append(f"{theme.BALL} **{bowl.name}** {r.get('wickets', 0)}-{r.get('runs_given', 0)} "
                          f"({theme.overs_str(r.get('balls_given', 0))})")
        nxt = []
        if mi.nxt_batsman is not None:
            nxt.append(f"next in: **{mi.nxt_batsman.name}**")
        if mi.nxt_bowler is not None:
            nxt.append(f"next over: **{mi.nxt_bowler.name}**")
        if nxt:
            crease.append("-# " + " • ".join(nxt))
        this_over = game.format_over_timeline()
        if this_over:
            crease.append(f"This over: {this_over}")
        if crease:
            e.add_field(name="At the crease", value=theme.truncate("\n".join(crease)), inline=False)

    for side in ("A", "B"):
        lines = []
        for p in mi.team(side):
            extra = ""
            if game is not None and mi.phase == "innings":
                r = game.row(p) or {}
                if side == mi.batting_turn:
                    if p == mi.curr_batsman or p == mi.non_striker:
                        extra = f" — 🏏 {r.get('runs', 0)}*"
                    elif r.get("is_out"):
                        extra = f" — {r.get('runs', 0)}"
                    elif r.get("retired"):
                        extra = f" — {r.get('runs', 0)}* (ret.)"
                elif r.get("balls_given"):
                    extra = f" — {r.get('wickets', 0)}/{r.get('runs_given', 0)}"
            lines.append(f"{p.name}{get_player_suffix(p, mi)}{extra}")
        gone = [s["name"] for s in mi.subbed_out if s.get("side") == side]
        if gone:
            lines.append(f"-# subbed out: {', '.join(gone)}")
        role = ""
        if mi.batting_turn == side and mi.phase == "innings":
            role = " (batting)"
        elif mi.bowling_turn == side and mi.phase == "innings":
            role = " (bowling)"
        e.add_field(name=f"{'🟡' if side == 'A' else '🟢'} {mi.team_name(side)}{role}",
                    value=theme.truncate("\n".join(lines) or "—"), inline=True)

    e.add_field(name="⚙️ Match settings", value=theme.truncate("\n".join(settings_lines(mi))), inline=False)
    links = [f"Match ID `{mi.match_id}`"]
    if url:
        links.append(f"[Live match page]({url})")
    e.add_field(name="Links", value=" • ".join(links), inline=False)
    e.set_footer(text=theme.footer_text(f"{config.prefix}mstats @player • {config.prefix}timeline @player • "
                                        f"{config.prefix}po @player • {config.prefix}sc"))
    return e


# ─────────────────────────────────────────────────────────────── +mstats
def player_match_lines(mi, player) -> tuple[list, list]:
    """(batting lines, bowling lines) for this player in this match, innings by innings (live innings included)."""
    cards = [mi.innings_scorecards[n] for n in sorted(mi.innings_scorecards)]
    game = mi.game
    if mi.phase == "innings" and game is not None:
        live = game.build_innings_card()
        cards = [c for c in cards if c["innings"] != mi.innings] + [live]
    pid = str(player.id)
    bat, bowl = [], []
    for c in cards:
        for r in c.get("batting", []):
            if r["id"] == pid:
                star = "" if r["is_out"] else "*"
                bat.append((c["innings"], f"**{r['runs']}{star}** ({r['balls']}) • 4s {r['fours']} • 6s {r['sixes']} • "
                                          f"SR {r['sr']:.1f} — {r['status']}", r))
        for r in c.get("bowling", []):
            if r["id"] == pid:
                bowl.append((c["innings"], f"**{r['wickets']}/{r['runs']}** ({r['overs']} ov) • maidens {r['maidens']} • "
                                           f"NB {r['no_balls']} • econ {r['econ']:.2f}", r))
    return bat, bowl


def mstats_embed(mi, player, tour_row: dict | None = None, tour_name: str | None = None) -> discord.Embed:
    bat, bowl = player_match_lines(mi, player)
    e = discord.Embed(title=f"📋 {player.name} — this match", color=theme.BLUE)
    side = mi.side_of_any(player)
    e.description = (f"**{mi.team_name(side) if side else '?'}** in **{mi.team_name('A')} v {mi.team_name('B')}**"
                     f"{get_player_suffix(player, mi) if side else ''}")
    if bat:
        runs = sum(r["runs"] for _, _, r in bat)
        balls = sum(r["balls"] for _, _, r in bat)
        lines = [f"`Inns {n}` {text}" for n, text, _ in bat]
        lines.append(f"Total **{runs}** runs off **{balls}** balls • SR {theme.strike_rate(runs, balls):.1f}")
        e.add_field(name=f"{theme.BAT} Batting", value=theme.truncate("\n".join(lines)), inline=False)
    else:
        e.add_field(name=f"{theme.BAT} Batting", value="Hasn't batted yet.", inline=False)
    if bowl:
        w = sum(r["wickets"] for _, _, r in bowl)
        rr = sum(r["runs"] for _, _, r in bowl)
        bb = sum(r["balls"] for _, _, r in bowl)
        lines = [f"`Inns {n}` {text}" for n, text, _ in bowl]
        lines.append(f"Total **{w}/{rr}** in **{theme.overs_str(bb)}** overs • econ {theme.economy_rate(rr, bb):.2f}")
        e.add_field(name=f"{theme.BALL} Bowling", value=theme.truncate("\n".join(lines)), inline=False)
    else:
        e.add_field(name=f"{theme.BALL} Bowling", value="Hasn't bowled yet.", inline=False)
    afk = mi.afk_strikes.get(player.id, 0)
    hits = mi.afk_hits.get(player.id, 0)
    limit = mi.match_settings.get("afk_max_strikes", 3)
    if afk or hits:
        e.add_field(name="⏱️ AFK this innings", value=f"{afk}/{limit} misses • limit reached {hits} time(s)", inline=False)
    if tour_name is not None:
        if tour_row:
            r = tour_row
            best = f"{r['best_w']}/{r['best_r']}" if r["balls_bowled"] else "-"
            e.add_field(name=f"🏆 {tour_name} (before this match)", value=(
                f"Matches **{r['matches']}** • Runs **{r['runs']}** (HS {r['highest']}, avg {r['average']:.2f}, "
                f"SR {r['strike_rate']:.1f})\nWickets **{r['wickets']}** (best {best}, econ {r['economy']:.2f}) • "
                f"POTM **{r['potm']}** • MVP **{r['mvp']}**"), inline=False)
        else:
            e.add_field(name=f"🏆 {tour_name}", value="No finished tournament matches yet.", inline=False)
    e.set_footer(text=theme.footer_text(f"Match ID {mi.match_id}"))
    url = theme.match_url(mi.match_id)
    if url:
        e.url = url
    return e


# ─────────────────────────────────────────────────────────────── +timeline
def timeline_embed(mi, player, role: str, count: int = 12) -> discord.Embed:
    entries = own_entries(mi, player.id, role)[-count:]
    label = "batting" if role == "bat" else "bowling"
    e = discord.Embed(title=f"🕒 {player.name} — last {len(entries) or count} {label} actions", color=theme.BLUE)
    if not entries:
        e.description = f"No {label} actions in this match yet."
        return e
    picks = " ".join(pick_token(b["pick"]) for b in entries)
    results = " ".join(code_token(b["code"]) for b in entries)
    t = summarise(entries, role)
    if role == "bat":
        e.description = (f"**Picked:** {picks}\n**Result:** {results}\n\n"
                         f"Runs **{t['runs']}** off **{t['balls']}** • dots {t['dots']} • 4s {t['fours']} • "
                         f"6s {t['sixes']} • out {t['outs']} • AFK {t['afk']}")
    else:
        e.description = (f"**Bowled:** {picks}\n**Result:** {results}\n\n"
                         f"Conceded **{t['runs']}** off **{t['balls']}** • wickets {t['outs']} • dots {t['dots']} • "
                         f"no-balls {t['no_balls']} • AFK {t['afk']}")
    opponents = []
    for b in entries:
        name = name_of(mi, b["opponent"])
        if not opponents or opponents[-1] != name:
            opponents.append(name)
    e.add_field(name="Against" if role == "bat" else "To", value=theme.truncate(" → ".join(opponents)), inline=False)
    e.add_field(name="From", value=f"Innings {entries[0]['innings']} over {entries[0]['over']} → "
                                   f"innings {entries[-1]['innings']} over {entries[-1]['over']}", inline=False)
    e.set_footer(text=theme.footer_text(f"{AFK_TOKEN} = missed the ball • {config.prefix}timeline @player bat|bowl"))
    return e


# ─────────────────────────────────────────────────────────────── Bat / Bowl buttons (live scoreboard)
def current_player(mi, role: str):
    """The batter (role 'bat') or bowler ('bowl') in play now, else whoever was in that role on the last ball."""
    now = mi.curr_batsman if role == "bat" else mi.curr_bowler
    if now is not None:
        return now
    for inn, over, ball, bi, wi, bp, wp, code in reversed(mi.ball_log):
        ix = bi if role == "bat" else wi
        if ix is None:
            continue
        pid = mi.ball_ids[ix]
        for p in mi.featured_players():
            if str(p.id) == pid:
                return p
        return None
    return None


def is_bowler_wicket(b: dict) -> bool:
    """A wicket ball that counts for the bowler: both picked the same number (not a 5th-dot out)."""
    return (b["code"] == "W" and b["pick"] is not None and b["opp_pick"] is not None
            and int(b["pick"]) == int(b["opp_pick"]))


def recent_line(b: dict, role: str, current_innings: int) -> str:
    """One delivery from this player's point of view: what they picked, what the opponent picked, the result."""
    where = f"`{b['over'] - 1}.{b['ball']}`"
    if b["innings"] != current_innings:
        where = f"`inns {b['innings']} • {b['over'] - 1}.{b['ball']}`"
    code, mine, theirs = b["code"], b["pick"], b["opp_pick"]
    if code == "A" or mine is None:
        return f"{where} {AFK_TOKEN} missed the ball (AFK)"
    other = "bowler" if role == "bat" else "batter"
    head = f"{where} {'picked' if role == 'bat' else 'bowled'} **{mine}** • {other} **{theirs if theirs is not None else '—'}**"
    if code == "W":
        if theirs is not None and int(theirs) == int(mine):      # a clash: the bowler's wicket
            return head + (" → ❌ **OUT**" if role == "bat" else " → 🎯 **WICKET**")
        # the fifth dot ball in an over: out, but not the bowler's wicket
        return head + (" → ❌ **OUT** (5th dot in the over)" if role == "bat" else " → batter out on a 5th dot (not your wicket)")
    if code == "NB":
        bat_pick = int((mine if role == "bat" else theirs) or 0)
        return head + (f" → no-ball (+1 and {bat_pick} off the bat, ball replayed)" if bat_pick
                       else " → no-ball (+1, ball replayed)")
    runs = int(code)
    word = {0: "dot", 4: "**FOUR**", 6: "**SIX**"}.get(runs, f"{runs} run{'s' if runs != 1 else ''}")
    if role == "bat" and runs != int(mine):
        word += " (capped)"
    return f"{head} → {word}"


def recent_inputs_embed(mi, role: str, count: int = 6) -> discord.Embed:
    """The current batter's (or bowler's) last `count` inputs, newest last, with the wicket balls marked."""
    player = current_player(mi, role)
    label = "batting" if role == "bat" else "bowling"
    icon = "🏏" if role == "bat" else "🎯"
    if player is None:
        return discord.Embed(title=f"{icon} Last {count} {label} inputs",
                             description=f"No one is {label} yet.", color=theme.BLUE)
    entries = own_entries(mi, player.id, role)[-count:]
    e = discord.Embed(title=f"{icon} {player.name} — last {count} {label} inputs", color=theme.BLUE)
    if not entries:
        e.description = f"**{player.name}** hasn't {'faced' if role == 'bat' else 'bowled'} a ball yet."
        return e
    e.description = "\n".join(recent_line(b, role, mi.innings) for b in entries)
    t = summarise(entries, role)
    if role == "bat":
        tail = f"{t['runs']} runs off these {t['balls']} balls" + (f" • out {t['outs']}" if t["outs"] else "")
    else:
        wk = sum(1 for b in entries if is_bowler_wicket(b))
        tail = (f"{t['runs']} runs, {wk} wicket{'s' if wk != 1 else ''} in these balls"
                + (f" • {t['no_balls']} no-ball{'s' if t['no_balls'] != 1 else ''}" if t["no_balls"] else ""))
    e.set_footer(text=theme.footer_text(f"Oldest first • {tail} • {config.prefix}timeline for more"))
    return e


# ─────────────────────────────────────────────────────────────── +prevovers
def prev_overs_pages(mi, player, role: str, per_page: int = 8) -> list[discord.Embed]:
    entries = own_entries(mi, player.id, role)
    overs: dict[tuple, list] = {}
    for b in entries:
        overs.setdefault((b["innings"], b["over"]), []).append(b)
    keys = sorted(overs, reverse=True)       # newest first
    label = "batting" if role == "bat" else "bowling"
    if not keys:
        return [discord.Embed(title=f"📜 {player.name} — previous overs ({label})",
                              description=f"No {label} overs in this match yet.", color=theme.BLUE)]
    pages = []
    for i in range(0, len(keys), per_page):
        lines = []
        for inn, over in keys[i:i + per_page]:
            balls = overs[(inn, over)]
            t = summarise(balls, role)
            picks = " ".join(pick_token(b["pick"]) for b in balls)
            res = " ".join(code_token(b["code"]) for b in balls)
            opp = sorted({name_of(mi, b["opponent"]) for b in balls})
            if role == "bat":
                tail = f"**{t['runs']}** runs off {t['balls']}" + (" • **out**" if t["outs"] else "")
            else:
                tail = f"**{t['runs']}** runs, **{t['outs']}** wkt" + (f", {t['no_balls']} NB" if t["no_balls"] else "")
            lines.append(f"**Inns {inn} • Over {over}** ({'vs' if role == 'bat' else 'to'} {', '.join(opp)}) — {tail}\n"
                         f"{'Picked' if role == 'bat' else 'Bowled'}: {picks}\nResult: {res}")
        e = discord.Embed(title=f"📜 {player.name} — previous overs ({label})",
                          description=theme.truncate("\n\n".join(lines), 4000), color=theme.BLUE)
        e.set_footer(text=theme.footer_text(f"{len(keys)} over(s) • newest first • {AFK_TOKEN} = missed the ball"))
        pages.append(e)
    return pages


# ─────────────────────────────────────────────────────────────── +h2h
def h2h_embed(mi, batter, bowler) -> discord.Embed:
    balls = [b for b in mi.balls_for(batter.id, "bat") if b["opponent"] == str(bowler.id)]
    t = summarise([b for b in balls if not (b["code"] == "A" and b["pick"] is not None)], "bat")
    e = discord.Embed(title=f"⚔️ {batter.name} (bat) v {bowler.name} (bowl)", color=theme.PURPLE)
    if not balls:
        e.description = "They haven't faced each other in this match yet."
        return e
    e.description = (f"Balls **{t['balls']}** • Runs **{t['runs']}** • SR {theme.strike_rate(t['runs'], t['balls']):.1f}\n"
                     f"Dots {t['dots']} • 4s {t['fours']} • 6s {t['sixes']} • Dismissals **{t['outs']}** • "
                     f"No-balls {t['no_balls']}")
    recent = balls[-18:]
    e.add_field(name=f"{batter.name} picked", value=" ".join(pick_token(b["pick"]) for b in recent), inline=False)
    e.add_field(name=f"{bowler.name} bowled", value=" ".join(pick_token(b["opp_pick"]) for b in recent), inline=False)
    e.add_field(name="Result", value=" ".join(code_token(b["code"]) for b in recent), inline=False)
    e.set_footer(text=theme.footer_text(f"This match only • last {len(recent)} deliveries shown"))
    return e


# ─────────────────────────────────────────────────────────────── +squads
def squads_detail_embed(mi) -> discord.Embed:
    game = mi.game
    e = discord.Embed(title=f"📋 Squads — Innings {mi.innings}", color=theme.BLUE)
    if game is None or mi.phase != "innings":
        e.description = "Squads with innings details are shown while an innings is in progress."
    for side in ("A", "B"):
        lines = []
        for p in mi.team(side):
            r = game.row(p) if game is not None else None
            tag = get_player_suffix(p, mi)
            if r is None or mi.phase != "innings":
                lines.append(f"{p.name}{tag}")
                continue
            if side == mi.batting_turn:
                if p == mi.curr_batsman:
                    st = f"🏏 {'on strike' if mi.is_multi else 'batting'} {r['runs']}* ({r['balls']})"
                elif p == mi.non_striker:
                    st = f"🏏 non-striker {r['runs']}* ({r['balls']})"
                elif r.get("is_out"):
                    st = f"out {r['runs']} ({r['balls']})"
                elif r.get("retired") == "afk":
                    st = f"retired AFK {r['runs']}* — can return"
                elif r.get("retired"):
                    st = f"retired {r['runs']}*"
                elif p == mi.nxt_batsman:
                    st = "next in"
                else:
                    st = "yet to bat"
            else:
                bits = []
                if p == mi.curr_bowler:
                    bits.append("🥎 bowling")
                if r.get("balls_given"):
                    bits.append(f"{r['wickets']}/{r['runs_given']} ({theme.overs_str(r['balls_given'])})")
                if p in mi.afk_players:
                    bits.append("barred (AFK)")
                elif not game.can_bowl(p):
                    bits.append("can't bowl")
                if p == mi.nxt_bowler:
                    bits.append("next over")
                st = " • ".join(bits) or "hasn't bowled"
            lines.append(f"{p.name}{tag} — {st}")
        e.add_field(name=f"{'🟡' if side == 'A' else '🟢'} {mi.team_name(side)}"
                         + (" (batting)" if side == mi.batting_turn else " (bowling)" if side == mi.bowling_turn else ""),
                    value=theme.truncate("\n".join(lines) or "—"), inline=False)
    return e


# ─────────────────────────────────────────────────────────────── +required
def required_embed(mi) -> discord.Embed:
    game = mi.game
    e = discord.Embed(title="🎯 Match situation", color=theme.GOLD)
    if game is None or mi.phase != "innings":
        e.description = "No innings in progress."
        return e
    balls = mi.overs * 6 + mi.balls_this_over
    left_today = max(0, mi.overs_per_day * 6 - mi.overs_in_the_day * 6 - mi.balls_this_over)
    days = mi.match_settings.get("days") or 1
    total_left = max(0, mi.overs_per_day * 6 * days - game.match_balls())
    cap = mi.innings_overs_cap
    lines = [f"**{mi.team_name(mi.batting_turn)} {mi.score}/{mi.wickets}** ({theme.overs_str(balls)} ov) • "
             f"Day {mi.crr_day}/{days} • Innings {mi.innings}"]
    wkts_left = max(0, GameChecks.all_out_limit(mi) - mi.wickets - mi.retired_not_out)
    if mi.innings == 4 and mi.target is not None:
        need = max(0, mi.target - mi.score)
        lines.append(f"🎯 Target **{mi.target}** — need **{need}** more with **{wkts_left}** wicket(s) left")
        if total_left:
            lines.append(f"Required rate: **{need / (total_left / 6):.2f}** an over over the rest of the match")
    else:
        sit = game.lead_trail_or_target()
        if sit:
            lines.append(sit)
        lines.append(f"Wickets left: **{wkts_left}**")
    if cap:
        lines.append(f"Innings limit: **{cap}** overs ({theme.overs_str(max(0, cap * 6 - balls))} left)")
    lines.append(f"Overs left today: **{theme.overs_str(left_today)}** • in the match: **{theme.overs_str(total_left)}**")
    lines.append(f"Run rate: **{theme.economy_rate(mi.score, balls):.2f}**")
    e.description = "\n".join(lines)
    return e
