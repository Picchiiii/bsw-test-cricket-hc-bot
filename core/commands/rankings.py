"""ICC-style player rankings: +rankings (overall), +trank (tournament), +myrank and the owner's +rerank.

Two scopes: **overall** (every recorded match) and **tournament** (every tournament match, all tournaments
combined). The ratings are worked out in core/tournament/rankings.py and kept in the `player_rankings` table,
which the website reads too. They are rebuilt after every finished match and when the bot starts.
"""
import asyncio
import io
import logging

import discord
from discord.ext import commands

from core.backend.resolve import find_user
from core.config import config
from core.tournament import rankings
from core.ui import theme
from core.ui.paginator import Paginator

logger = logging.getLogger(__name__)
P = config.prefix
PER_PAGE = 10


def rankings_url(kind: str, scope: str = "overall") -> str:
    """The website page: #/rankings/<kind> or #/tournament-rankings/<kind>."""
    if not config.website_url:
        return ""
    page = "rankings" if scope == "overall" else "tournament-rankings"
    return f"{config.website_url}/#/{page}/{kind}"


def rankings_command(scope: str) -> str:
    """The command for one scope's table: +rankings (overall) or +trank (tournament)."""
    return f"{P}rankings" if scope == "overall" else f"{P}trank"


def table_pages(kind: str, rows: list[dict], total: int, scope: str = "overall") -> list[discord.Embed]:
    label = f"{rankings.SCOPE_LABELS[scope]} {rankings.KIND_LABELS[kind].lower()}"
    other = "tournament" if scope == "overall" else "overall"
    if not rows:
        e = theme.embed(f"🏅 {label} rankings",
                        f"Nobody is ranked yet. Players need **{config.rankings.get('min_matches', 2)}** "
                        f"{'tournament ' if scope == 'tournament' else ''}matches to get a rating.", theme.GOLD)
        return [e]
    pages = []
    for i in range(0, len(rows), PER_PAGE):
        lines = []
        for r in rows[i:i + PER_PAGE]:
            medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(r["rank"], f"`{r['rank']:>2}`")
            lines.append(f"{medal} **{r['name']}** — **{r['rating']}** pts `{rankings.movement(r)}` "
                         f"• {r['matches']} M • best {r['best_rating']} (#{r['best_rank']})")
        e = theme.embed(f"🏅 {label} rankings",
                        f"-# From {rankings.SCOPE_TEXT[scope]}.\n" + "\n".join(lines), theme.GOLD,
                        footer=f"{total} ranked • {rankings_command(scope)} {kind} • {other}: {rankings_command(other)} • {P}myrank")
        url = rankings_url(kind, scope)
        if url:
            e.url = url
        pages.append(e)
    return pages


async def rankings_picture(kind: str, rows: list[dict], total: int, scope: str = "overall"):
    from core.ui.stats_image import render_rankings
    try:
        png = await asyncio.to_thread(render_rankings, kind, rows[:20], total, scope)
        return discord.File(io.BytesIO(png), filename=f"rankings-{scope}-{kind}.png")
    except Exception:
        logger.exception("could not draw the rankings picture")
        return None


def rankings_commands(bot: commands.Bot):
    db = bot.db

    @bot.command(name="rankings", aliases=["ranking", "ranks", "icc", "ratings"],
                 help="The overall ICC-style player rankings (every match). rankings [batting|bowling|allrounder] [text]. "
                      "Tournament rankings: trank.")
    async def rankings_cmd(ctx: commands.Context, *args):
        await show_rankings(ctx, args, "overall")

    @bot.command(name="tournamentrankings", aliases=["trank", "trankings", "tranks", "ticc"],
                 help="The tournament rankings: every tournament match in history, all tournaments combined. "
                      "trank [batting|bowling|allrounder] [text]")
    async def tournament_rankings_cmd(ctx: commands.Context, *args):
        await show_rankings(ctx, args, "tournament")

    async def show_rankings(ctx: commands.Context, args, scope: str):
        kind, text_only = "batting", False
        for a in args:
            word = str(a).lower()
            if word in rankings.SCOPE_ALIASES:  # still works: +rankings tournament is the same as +trank
                scope = rankings.SCOPE_ALIASES[word]
                continue
            word = rankings.KIND_ALIASES.get(word, word)
            if word in rankings.KINDS:
                kind = word
            elif word in ("text", "list", "embed"):
                text_only = True
            elif word in ("how", "help", "info", "explain"):
                await ctx.send(embed=explain_embed())
                return
        rows = await rankings.table(db, kind, limit=100, scope=scope)
        total = (await rankings.counts(db, scope)).get(kind, 0)
        pages = table_pages(kind, rows, total, scope)
        file = None if text_only or not rows else await rankings_picture(kind, rows, total, scope)
        if file is not None:
            pages[0].set_image(url=f"attachment://{file.filename}")
        kw = {"file": file} if file is not None else {}
        if len(pages) == 1:
            await ctx.send(embed=pages[0], **kw)
            return
        view = Paginator(pages, ctx.author.id)
        view.message = await ctx.send(embed=pages[0], view=view, **kw)

    @bot.command(name="myrank", aliases=["myranking", "mr", "rating"],
                 help="A player's batting, bowling and all-rounder rankings, overall and in tournaments. myrank [@user]")
    async def myrank(ctx: commands.Context, *args):
        user = ctx.author
        if args:
            found = await find_user(bot, args[0])
            if found is None:
                await ctx.send(f"I couldn't find that user. Usage: `{P}myrank [@user]`")
                return
            user = found
        e = discord.Embed(title=f"🏅 {user.name} — rankings", color=theme.GOLD)
        e.set_thumbnail(url=user.display_avatar.url)
        need = config.rankings.get("min_matches", 2)
        notes = []
        for scope in rankings.SCOPES:
            mine = await rankings.for_player(db, user.id, scope)
            counts = await rankings.counts(db, scope)
            for kind in rankings.KINDS:
                r = mine.get(kind)
                if r:
                    value = (f"**#{r['rank']}** of {counts.get(kind, 0)} • **{r['rating']}** pts "
                             f"`{rankings.movement(r)}`\nBest: {r['best_rating']} pts, #{r['best_rank']} • "
                             f"{r['matches']} matches")
                else:
                    value = "Not ranked"
                e.add_field(name=f"{rankings.SCOPE_LABELS[scope]} · {rankings.KIND_LABELS[kind]}", value=value,
                            inline=True)
            if not mine:
                tour_only = " AND m.tournament_id IS NOT NULL AND m.tournament_id != ''" if scope == "tournament" else ""
                played = await db.fetchone(
                    "SELECT COUNT(*) AS n FROM player_match_stats p JOIN matches m ON m.match_id = p.match_id "
                    f"WHERE p.userid = ?{tour_only}", [str(user.id)])
                what = "tournament match(es)" if scope == "tournament" else "match(es)"
                notes.append(f"**{rankings.SCOPE_LABELS[scope]}:** {played['n']} {what} so far — **{need}** are "
                             f"needed for a ranking." if played["n"] < need else
                             f"**{rankings.SCOPE_LABELS[scope]}:** not ranked right now (inactive, or no "
                             f"batting/bowling yet).")
        if notes:
            e.description = "\n".join(notes)
        e.set_footer(text=theme.footer_text(f"{P}rankings • {P}rankings how"))
        url = theme.player_url(user.id)
        if url:
            e.url = url
        await ctx.send(embed=e)

    @bot.command(name="rerank", aliases=["rebuildrankings"], help="Owner: rebuild the player rankings now.", hidden=True)
    @commands.is_owner()
    async def rerank(ctx: commands.Context, *args):
        await rankings.refresh(db, force=True)
        parts = []
        for scope in rankings.SCOPES:
            counts = await rankings.counts(db, scope)
            parts.append(f"{rankings.SCOPE_LABELS[scope].lower()}: " + ", ".join(
                f"{counts.get(k, 0)} {rankings.KIND_LABELS[k].lower()}" for k in rankings.KINDS))
        await ctx.send("🏅 Rankings rebuilt — " + "; ".join(parts) + ".")


def explain_embed() -> discord.Embed:
    s = config.rankings
    return theme.embed("🏅 How the rankings work", (
        "Ratings work a bit like the ICC rankings, in two tables:\n"
        f"• **Overall** — every recorded match, friendlies and tournaments (`{P}rankings`)\n"
        f"• **Tournament** — every tournament match in history, all tournaments combined (`{P}trank`)\n\n"
        "**1. Match points** — every match gives batting points (runs, scaled by strike rate, plus 50 / 100 "
        "bonuses and a little extra for not out) and bowling points (20 per wicket, runs saved against the "
        "average economy, five-fors, hat-tricks, maidens). Knockouts, semi-finals and finals count more, and a win "
        "adds 5%.\n"
        f"**2. Recent form counts most** — each older match counts {s.get('match_decay', 0.9)}× the next one, and a "
        f"match counts half once it is {s.get('half_life_days', 180)} days old.\n"
        f"**3. Experience** — you reach your full rating after {s.get('full_rating_matches', 8)} matches.\n"
        "**4. Scale** — about 500 is an average player; 1000 can never quite be reached.\n"
        "**All-rounders** — batting × bowling ÷ 1000.\n\n"
        f"You need **{s.get('min_matches', 2)}** matches in a table to be ranked in it"
        + (f", and drop out after {s['inactive_days']} days without one." if s.get("inactive_days") else ".")
        + "\n▲ / ▼ show the move since the last update."), theme.GOLD)
