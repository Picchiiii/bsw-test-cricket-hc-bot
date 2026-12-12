"""In-match commands: who goes next (`np`), per-player match stats, timelines, previous overs, head-to-head,
commentary, squads and the match situation."""
import logging
import time

import discord
from discord import app_commands
from discord.ext import commands

from core.backend.permissions import can_set_next, captain_side, is_bot_owner
from core.commands.squad import resolve_person
from core.config import config
from core.tournament import store as tstore
from core.ui import theme
from core.ui import match_info as mview
from core.ui.paginator import send_pages

logger = logging.getLogger(__name__)
P = config.prefix
ROLE_WORDS = {"bat": "bat", "batting": "bat", "batter": "bat", "b": "bat",
              "bowl": "bowl", "bowling": "bowl", "bowler": "bowl", "w": "bowl"}


# +talk / /talk: when each captain last sent a message (one cooldown for both forms, in memory)
_talk_last: dict[int, float] = {}


def talk_targets(mi, captain) -> tuple[list, str]:
    """Who a captain's +talk goes to: their own team's batter(s) at the crease, or their own team's bowler.
    Returns (players, what) with what = "batter", "batters" or "bowler"; ([], reason) when nobody."""
    from core.backend.cpu import is_cpu
    if mi is None or not mi.game_started or mi.phase != "innings":
        return [], "There's no match in play in this channel right now."
    side = captain_side(mi, captain)
    if side is None:
        return [], "Only a team's captain can use talk."
    if side == mi.batting_turn:
        people, what = list(mi.at_crease()), "batter"
    else:
        people, what = [mi.curr_bowler], "bowler"
    people = [p for p in people if p is not None and p.id != captain.id and not is_cpu(p)]
    if not people:
        return [], f"None of your players is {what == 'bowler' and 'bowling' or 'batting'} right now (apart from you)."
    return people, (what + "s" if len(people) > 1 else what)


async def run_talk(bot, channel, captain, text: str) -> tuple[bool, str, str | None]:
    """The rules of +talk and /talk. Returns (ok, reply to the captain, public notice for the channel or None)."""
    mi = bot.active_matches.get(channel.id)
    text = (text or "").strip()
    limit = int(config.game.get("talk_max_chars", 500))
    if not text:
        return False, f"Write the message after the command, e.g. `{P}talk play straight, no risks`.", None
    if len(text) > limit:
        return False, f"That message is too long: {limit} characters at most.", None
    people, what = talk_targets(mi, captain)
    if not people:
        return False, what, None
    wait = float(config.game.get("talk_cooldown_seconds", 10))
    left = _talk_last.get(captain.id, 0) + wait - time.monotonic()
    if left > 0:
        return False, f"⏳ Wait **{left:.0f}s** before sending another message to your players.", None
    _talk_last[captain.id] = time.monotonic()
    e = discord.Embed(title=f"📣 Message from your captain, {captain.name}", description=text, color=theme.GOLD)
    e.set_footer(text=f"{mi.team_name('A')} v {mi.team_name('B')} • #{getattr(channel, 'name', '')}")
    sent = []
    for p in people:
        try:
            await p.send(embed=e)
            sent.append(p.name)
        except (discord.Forbidden, discord.HTTPException):
            pass
    if not sent:
        return False, f"I couldn't DM your {what}: their Direct Messages are closed.", None
    reply = f"✅ Sent to your {what} **{', '.join(sent)}**:\n> {text[:300]}"
    if len(sent) < len(people):
        reply += "\n(Someone's DMs are closed, so not everyone got it.)"
    public = f"📣 **{captain.name}** (captain) sent a message to their {what}."
    return True, reply, public


def live(bot: commands.Bot):

    def match_here(ctx, finished_ok: bool = True):
        mi = ctx.bot.active_matches.get(ctx.channel.id)
        if mi is None and finished_ok:
            mi = getattr(ctx.bot, "recent_matches", {}).get(ctx.channel.id)
        return mi

    async def need_started(ctx, finished_ok: bool = True):
        mi = match_here(ctx, finished_ok)
        if mi is None or not mi.game_started or mi.game is None:
            await ctx.send("There is no match in play in this channel.")
            return None
        return mi

    async def player_and_role(ctx, mi, args) -> tuple:
        """(player, role|None) from free-form args: a mention/name and optionally bat|bowl."""
        role = None
        rest = []
        for a in args:
            if str(a).lower() in ROLE_WORDS:
                role = ROLE_WORDS[str(a).lower()]
            else:
                rest.append(a)
        who = rest[0] if len(rest) == 1 and hasattr(rest[0], "id") else " ".join(str(r) for r in rest).strip()
        if not who:
            return ctx.author, role
        player = await resolve_person(mi, ctx.guild, who)
        return player, role

    # ─────────────────────────────────────────────────────────── next player
    @bot.command(name="nextplayer", aliases=["np", "sendnext", "nextbat", "nextbowl"],
                 help="Captain: choose who bats next (your batting side) or bowls the next over (your bowling side). np [@player] (no player = a menu)")
    @commands.guild_only()
    async def next_player(ctx: commands.Context, *args):
        who = args[0] if len(args) == 1 and hasattr(args[0], "id") else (" ".join(str(a) for a in args).strip() or None)
        mi = match_here(ctx, finished_ok=False)
        if mi is None or not mi.game_started or mi.game is None:
            await ctx.send("There is no match in play in this channel.")
            return
        if mi.phase != "innings":
            await ctx.send("Wait for the next innings to start, then choose.")
            return
        if who is None:
            await send_np_menu(ctx, mi)
            return
        player = await resolve_person(mi, ctx.guild, who)
        side = mi.side_of(player) if player is not None else None
        if side is None:
            await ctx.send("That player isn't in this match.")
            return
        if not await can_set_next(ctx.bot, mi, ctx.author, side):
            await ctx.send(f"Only **{mi.team_name(side)}**'s captain (or the bot owner) can choose who goes next.")
            return
        game = mi.game
        if side == mi.batting_turn:
            if player == mi.curr_batsman or player == mi.non_striker:
                await ctx.send(f"**{player.name}** is already batting.")
                return
            eligible = game.get_eligible_batsmen()
            if player.id not in eligible:
                r = game.row(player) or {}
                why = "is out" if r.get("is_out") else "has retired and can't bat again" if r.get("retired") else "can't bat now"
                await ctx.send(f"**{player.name}** {why} in this innings.")
                return
            view = mi.pending_views.get("batsman")
            if view is not None and view.chosen is None and not view.is_finished():
                await view.apply_choice(player.id, auto=False)
            else:
                mi.nxt_batsman = player
            back = " (back from an AFK retirement)" if (game.row(player) or {}).get("retired") == "afk" else ""
            await ctx.send(f"{theme.BAT} **{player.name}** will bat next{back}.")
        else:
            if player == mi.curr_bowler:
                await ctx.send(f"**{player.name}** is bowling this over — a bowler can't bowl two overs in a row.")
                return
            if player in mi.afk_players:
                await ctx.send(f"**{player.name}** was taken off for being AFK and can't bowl again this innings.")
                return
            if not game.can_bowl(player):
                await ctx.send(f"**{player.name}** can't bowl in this match (reps don't bowl).")
                return
            view = mi.pending_views.get("bowler")
            if view is not None and view.chosen is None and not view.is_finished():
                await view.apply_choice(player.id, auto=False)
            else:
                mi.nxt_bowler = player
            await ctx.send(f"{theme.BALL} **{player.name}** will bowl the next over.")
        game.persist(force=True)

    async def send_np_menu(ctx, mi):
        """`np` without a player: the captain gets the menu for their side (`nextbat` / `nextbowl` pick the side
        for the bot owner, or a captain of both)."""
        game = mi.game
        bat_cap = ctx.author == mi.captain(mi.batting_turn)
        bowl_cap = ctx.author == mi.captain(mi.bowling_turn)
        owner = await is_bot_owner(ctx.bot, ctx.author)
        side = None
        if ctx.invoked_with in ("nextbat", "nextbowl"):
            side = mi.batting_turn if ctx.invoked_with == "nextbat" else mi.bowling_turn
            if not (bat_cap if side == mi.batting_turn else bowl_cap) and not owner:
                side = None
        elif bat_cap != bowl_cap:
            side = mi.batting_turn if bat_cap else mi.bowling_turn
        if side is None:
            await ctx.send(f"Only a captain can choose who goes next. Captains: `{P}np` opens the menu for your side, "
                           f"or `{P}np @player` picks straight away. If a batter is out and nobody was chosen, I ask "
                           f"the captain and then send the next player in the list.")
            return
        kind = "batsman" if side == mi.batting_turn else "bowler"
        open_view = mi.pending_views.get(kind)
        if open_view is not None and open_view.chosen is None and not open_view.is_finished():
            link = getattr(getattr(open_view, "message", None), "jump_url", None)
            await ctx.send(f"The menu for the next {'batter' if kind == 'batsman' else 'bowler'} is already open"
                           + (f": {link}" if link else " above") + ".")
            return
        if kind == "batsman":
            eligible = game.get_eligible_batsmen()
            if not eligible:
                await ctx.send("Nobody is left to bat next.")
                return
            view = await game._send_selection("batsman", eligible, on_deck=True)
            if view is None and mi.nxt_batsman is not None:
                await ctx.send(f"{theme.BAT} **{mi.nxt_batsman.name}** is the only one left, so they bat next.")
        else:
            view = await game.next_bowler()
            if view is None and mi.nxt_bowler is not None:
                await ctx.send(f"{theme.BALL} **{mi.nxt_bowler.name}** is the only one who can bowl next.")
        game.persist(force=True)

    # ─────────────────────────────────────────────────────────── per-player match stats
    @bot.command(name="mstats", aliases=["ms", "matchstats", "pstats", "playerstats"],
                 help="A player's figures in this match (and in the tournament for tournament matches). mstats [@player]")
    @commands.guild_only()
    async def match_stats(ctx: commands.Context, *args):
        who = args[0] if len(args) == 1 and hasattr(args[0], "id") else (" ".join(str(a) for a in args).strip() or None)
        mi = await need_started(ctx)
        if mi is None:
            return
        player = ctx.author if not who else await resolve_person(mi, ctx.guild, who)
        if player is None or mi.side_of_any(player) is None:
            await ctx.send("That player isn't in this match.")
            return
        tour_row, tour_name = None, None
        info = getattr(mi, "tournament", None)
        mgr = getattr(ctx.bot, "tournaments", None)
        if info and mgr is not None:
            t = await tstore.get(ctx.bot.db, info["id"])
            if t is not None:
                tour_name = t["name"]
                tour_row = next((r for r in await mgr.player_table(t) if r["userid"] == str(player.id)), None)
        await ctx.send(embed=mview.mstats_embed(mi, player, tour_row, tour_name))

    # ─────────────────────────────────────────────────────────── timeline / previous overs
    @bot.command(name="timeline", aliases=["tl", "actions"],
                 help="A player's last 12 actions in this match (batting or bowling). timeline [@player] [bat|bowl]")
    @commands.guild_only()
    async def timeline(ctx: commands.Context, *args):
        mi = await need_started(ctx)
        if mi is None:
            return
        player, role = await player_and_role(ctx, mi, args)
        if player is None or mi.side_of_any(player) is None:
            await ctx.send("That player isn't in this match.")
            return
        await ctx.send(embed=mview.timeline_embed(mi, player, role or mview.default_role(mi, player)))

    @bot.command(name="prevovers", aliases=["po", "previousovers", "overlog"],
                 help="A player's previous overs in this match, ball by ball. po [@player] [bat|bowl]")
    @commands.guild_only()
    async def prev_overs(ctx: commands.Context, *args):
        mi = await need_started(ctx)
        if mi is None:
            return
        player, role = await player_and_role(ctx, mi, args)
        if player is None or mi.side_of_any(player) is None:
            await ctx.send("That player isn't in this match.")
            return
        await send_pages(ctx, mview.prev_overs_pages(mi, player, role or mview.default_role(mi, player)))

    # ─────────────────────────────────────────────────────────── head to head
    @bot.command(name="h2h", aliases=["headtohead", "vs"],
                 help="Batter v bowler in this match: h2h @batter @bowler")
    @commands.guild_only()
    async def head_to_head(ctx: commands.Context, batter: str = None, bowler: str = None):
        mi = await need_started(ctx)
        if mi is None:
            return
        if batter is None or bowler is None:
            await ctx.send(f"Usage: `{P}h2h @batter @bowler`")
            return
        a = await resolve_person(mi, ctx.guild, batter)
        b = await resolve_person(mi, ctx.guild, bowler)
        if a is None or b is None or mi.side_of_any(a) is None or mi.side_of_any(b) is None:
            await ctx.send("Both players must be in this match.")
            return
        if mi.side_of_any(a) == mi.side_of_any(b):
            await ctx.send("Pick a batter and a bowler from opposite teams.")
            return
        await ctx.send(embed=mview.h2h_embed(mi, a, b))

    # ─────────────────────────────────────────────────────────── commentary
    @bot.command(name="commentary", aliases=["comm", "cm"], help="The last balls of commentary. comm [count]")
    @commands.guild_only()
    async def commentary(ctx: commands.Context, count: int = 15):
        mi = await need_started(ctx)
        if mi is None:
            return
        count = max(1, min(count, 30))
        items = list(mi.commentary)[-count:]
        if not items:
            await ctx.send("No commentary yet.")
            return
        lines = [f"`{c.get('i', '?')}• {c.get('o', '?')}` {c.get('t', '')}" for c in reversed(items)]
        e = theme.embed(f"🎙️ Commentary — {mi.team_name('A')} v {mi.team_name('B')}",
                        theme.truncate("\n".join(lines), 4000), theme.BLUE, footer="newest first • innings• over.ball")
        await ctx.send(embed=e)

    # ─────────────────────────────────────────────────────────── squads / required
    @bot.command(name="squads", aliases=["xi", "lineups"], help="Both XIs: who has batted, who is yet to bat, bowling figures.")
    @commands.guild_only()
    async def squads(ctx: commands.Context):
        mi = await need_started(ctx)
        if mi is None:
            return
        await ctx.send(embed=mview.squads_detail_embed(mi))

    @bot.command(name="required", aliases=["req", "need", "situation"],
                 help="Runs needed, wickets left, overs left today and in the match.")
    @commands.guild_only()
    async def required(ctx: commands.Context):
        mi = await need_started(ctx)
        if mi is None:
            return
        await ctx.send(embed=mview.required_embed(mi))

    # ─────────────────────────────────────────────────────────── crease and partnerships
    @bot.command(name="strike", aliases=["crease", "onstrike"],
                 help="Who is batting (and who is on strike in multiplayer), who is bowling, and the dots this over.")
    @commands.guild_only()
    async def strike(ctx: commands.Context, *args):
        mi = await need_started(ctx, finished_ok=False)
        if mi is None:
            return
        if mi.phase != "innings" or mi.curr_batsman is None:
            await ctx.send("Nobody is at the crease right now.")
            return
        game = mi.game
        r = game.row(mi.curr_batsman) or {}
        lines = [f"{theme.BAT} **{mi.curr_batsman.name}**{' — on strike' if mi.is_multi else ''}: "
                 f"{r.get('runs', 0)} ({r.get('balls', 0)}) • dots this over {mi.zeros_by_batsman}/4"
                 + (" (both batters)" if mi.is_multi else "")]
        if mi.is_multi:
            if mi.non_striker is not None:
                n = game.row(mi.non_striker) or {}
                lines.append(f"{theme.BAT} **{mi.non_striker.name}** — non-striker: {n.get('runs', 0)} ({n.get('balls', 0)})")
                lines.append(f"🤝 Partnership **{mi.partnership.get('runs', 0)}** ({mi.partnership.get('balls', 0)} balls)")
            else:
                lines.append("🤝 Batting alone (last batter)")
        if mi.curr_bowler is not None:
            b = game.row(mi.curr_bowler) or {}
            lines.append(f"{theme.BALL} **{mi.curr_bowler.name}**: {b.get('wickets', 0)}-{b.get('runs_given', 0)} "
                         f"({theme.overs_str(b.get('balls_given', 0))}) • ball {mi.balls_this_over + 1} of the over")
        e = theme.embed(f"🏏 At the crease — {mi.team_name(mi.batting_turn)} {mi.score}/{mi.wickets} "
                        f"({mi.overs}.{mi.balls_this_over})", "\n".join(lines), theme.GREEN,
                        footer=(f"Odd runs and the end of an over swap the strike • {P}partnership"
                                if mi.is_multi else f"{P}squads for everyone"))
        await ctx.send(embed=e)

    @bot.command(name="partnership", aliases=["pship", "partners", "partnerships"],
                 help="Multiplayer: the current partnership and every partnership of this innings. partnership [innings]")
    @commands.guild_only()
    async def partnership(ctx: commands.Context, *args):
        mi = await need_started(ctx)
        if mi is None:
            return
        if not mi.is_multi:
            await ctx.send(f"Partnerships are for multiplayer matches (two batters bat together). "
                           f"Start one with `{P}create multi`.")
            return
        want = int(args[0]) if args and str(args[0]).isdecimal() else None
        if want is not None and want != mi.innings or mi.phase != "innings":
            n = want or max(mi.innings_scorecards or [0])
            card = mi.innings_scorecards.get(n)
            if card is None:
                await ctx.send(f"Innings {n} hasn't been played." if n else "No innings has finished yet.")
                return
            rows, team = card.get("partnerships") or [], card.get("team_name", "")
        else:
            n, rows, team = mi.innings, mi.game.partnership_rows(), mi.team_name(mi.batting_turn)
        lines = []
        for p in rows:
            pair = p["a"] + (f" & {p['b']}" if p.get("b") else " (alone)")
            tag = " — *unbroken*" if p.get("unbroken") else ""
            lines.append(f"`{theme.ordinal(p['wicket']):>4} wkt` **{p['runs']}** ({p['balls']} balls) • {pair}{tag}")
        best = max(rows, key=lambda p: p["runs"], default=None)
        e = theme.embed(f"🤝 Partnerships — {team}, innings {n}", "\n".join(lines) or "No partnerships yet.",
                        theme.BLUE, footer=(f"Best: {best['runs']} for the {theme.ordinal(best['wicket'])} wicket"
                                            if best else f"{P}partnership <innings> for another innings"))
        await ctx.send(embed=e)

    # ------------------------------------------------------------------ +talk and /talk
    @bot.command(name="talk",
                 help="Captain: send a private message to your players in action now: your batter(s) when you "
                      "bat, your bowler when you bowl. talk <message>. Also /talk (only you see the reply).")
    @commands.guild_only()
    async def talk(ctx: commands.Context, *args):
        ok, reply, public = await run_talk(ctx.bot, ctx.channel, ctx.author, " ".join(str(a) for a in args))
        if not ok:
            await ctx.send(reply)
            return
        # keep the text private: remove the captain's command message (needs Manage Messages; skipped if not)
        try:
            await ctx.message.delete()
        except Exception:
            pass
        await ctx.send(public)

    @app_commands.command(name="talk", description="Captain: privately message your batter(s) or bowler in this match")
    @app_commands.guild_only()
    @app_commands.describe(message="What to tell your players (only they see it)")
    async def talk_slash(interaction: discord.Interaction, message: str):
        packs = getattr(interaction.client, "packs", None)
        off = packs.why_off("talk") if packs is not None else None
        if off and not await interaction.client.is_owner(interaction.user):
            await interaction.response.send_message(off, ephemeral=True)
            return
        ok, reply, public = await run_talk(interaction.client, interaction.channel, interaction.user, message)
        await interaction.response.send_message(reply, ephemeral=True)
        if ok:
            await interaction.channel.send(public)

    bot.tree.add_command(talk_slash)
    bot.talk_slash = talk_slash      # for tests
