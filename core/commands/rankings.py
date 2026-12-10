"""ICC-style player rankings (tournament matches only): +rankings, +myrank and the owner's +rerank.

The ratings are worked out in core/tournament/rankings.py and kept in the `player_rankings` table, which the
website reads too. They are rebuilt after every tournament match and when the bot starts.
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


def rankings_url(kind: str) -> str:
    return f"{config.website_url}/#/rankings/{kind}" if config.website_url else ""


def table_pages(kind: str, rows: list[dict], total: int) -> list[discord.Embed]:
    label = rankings.KIND_LABELS[kind]
    if not rows:
        e = theme.embed(f"🏅 {label} rankings",
                        f"Nobody is ranked yet. Players need **{config.rankings.get('min_matches', 2)}** tournament "
                        f"matches to get a rating.", theme.GOLD)
        return [e]
    pages = []
    for i in range(0, len(rows), PER_PAGE):
        lines = []
        for r in rows[i:i + PER_PAGE]:
            medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(r["rank"], f"`{r['rank']:>2}`")
            lines.append(f"{medal} **{r['name']}** — **{r['rating']}** pts `{rankings.movement(r)}` "
                         f"• {r['matches']} M • best {r['best_rating']} (#{r['best_rank']})")
        e = theme.embed(f"🏅 {label} rankings", "\n".join(lines), theme.GOLD,
                        footer=f"{total} ranked • {P}rankings batting|bowling|allrounder • {P}myrank")
        url = rankings_url(kind)
        if url:
            e.url = url
        pages.append(e)
    return pages


async def rankings_picture(kind: str, rows: list[dict], total: int):
    from core.ui.stats_image import render_rankings
    try:
        png = await asyncio.to_thread(render_rankings, kind, rows[:20], total)
        return discord.File(io.BytesIO(png), filename=f"rankings-{kind}.png")
    except Exception:
        logger.exception("could not draw the rankings picture")
        return None


def rankings_commands(bot: commands.Bot):
    db = bot.db

    @bot.command(name="rankings", aliases=["ranking", "ranks", "icc", "ratings"],
                 help="ICC-style player rankings from tournament matches. rankings [batting|bowling|allrounder] [text]")
    async def rankings_cmd(ctx: commands.Context, *args):
        kind, text_only = "batting", False
        for a in args:
            word = str(a).lower()
            word = rankings.KIND_ALIASES.get(word, word)
            if word in rankings.KINDS:
                kind = word
            elif word in ("text", "list", "embed"):
                text_only = True
            elif word in ("how", "help", "info", "explain"):
                await ctx.send(embed=explain_embed())
                return
        rows = await rankings.table(db, kind, limit=100)
        total = (await rankings.counts(db)).get(kind, 0)
        pages = table_pages(kind, rows, total)
        file = None if text_only or not rows else await rankings_picture(kind, rows, total)
        if file is not None:
            pages[0].set_image(url=f"attachment://{file.filename}")
        kw = {"file": file} if file is not None else {}
        if len(pages) == 1:
            await ctx.send(embed=pages[0], **kw)
            return
        view = Paginator(pages, ctx.author.id)
        view.message = await ctx.send(embed=pages[0], view=view, **kw)

    @bot.command(name="myrank", aliases=["myranking", "mr", "rating"],
                 help="A player's batting, bowling and all-rounder rankings. myrank [@user]")
    async def myrank(ctx: commands.Context, *args):
        user = ctx.author
        if args:
            found = await find_user(bot, args[0])
            if found is None:
                await ctx.send(f"I couldn't find that user. Usage: `{P}myrank [@user]`")
                return
            user = found
        mine = await rankings.for_player(db, user.id)
        counts = await rankings.counts(db)
        e = discord.Embed(title=f"🏅 {user.name} — rankings", color=theme.GOLD)
        e.set_thumbnail(url=user.display_avatar.url)
        for kind in rankings.KINDS:
            r = mine.get(kind)
            if r:
                value = (f"**#{r['rank']}** of {counts.get(kind, 0)} • **{r['rating']}** pts `{rankings.movement(r)}`\n"
                         f"Best: {r['best_rating']} pts, #{r['best_rank']} • {r['matches']} matches")
            else:
                value = "Not ranked"
            e.add_field(name=rankings.KIND_LABELS[kind], value=value, inline=True)
        if not mine:
            played = await db.fetchone(
                "SELECT COUNT(*) AS n FROM player_match_stats p JOIN matches m ON m.match_id = p.match_id "
                "WHERE p.userid = ? AND m.tournament_id IS NOT NULL AND m.tournament_id != ''", [str(user.id)])
            need = config.rankings.get("min_matches", 2)
            e.description = (f"{played['n']} tournament match(es) so far — **{need}** are needed for a ranking."
                             if played["n"] < need else "Not ranked right now (inactive, or no batting/bowling yet).")
        e.set_footer(text=theme.footer_text(f"{P}rankings • {P}rankings how"))
        url = theme.player_url(user.id)
        if url:
            e.url = url
        await ctx.send(embed=e)

    @bot.command(name="rerank", aliases=["rebuildrankings"], help="Owner: rebuild the player rankings now.", hidden=True)
    @commands.is_owner()
    async def rerank(ctx: commands.Context, *args):
        await rankings.refresh(db, force=True)
        counts = await rankings.counts(db)
        await ctx.send("🏅 Rankings rebuilt: " + ", ".join(f"{counts.get(k, 0)} {rankings.KIND_LABELS[k].lower()}"
                                                          for k in rankings.KINDS) + ".")


def explain_embed() -> discord.Embed:
    s = config.rankings
    return theme.embed("🏅 How the rankings work", (
        "Ratings come from **tournament matches only**, a bit like the ICC rankings.\n\n"
        "**1. Match points** — every match gives batting points (runs, scaled by strike rate, plus 50 / 100 "
        "bonuses and a little extra for not out) and bowling points (20 per wicket, runs saved against the "
        "average economy, five-fors, hat-tricks, maidens). Knockouts, semi-finals and finals count more, and a win "
        "adds 5%.\n"
        f"**2. Recent form counts most** — each older match counts {s.get('match_decay', 0.9)}× the next one, and a "
        f"match counts half once it is {s.get('half_life_days', 180)} days old.\n"
        f"**3. Experience** — you reach your full rating after {s.get('full_rating_matches', 8)} matches.\n"
        "**4. Scale** — about 500 is an average player; 1000 can never quite be reached.\n"
        "**All-rounders** — batting × bowling ÷ 1000.\n\n"
        f"You need **{s.get('min_matches', 2)}** tournament matches to be ranked"
        + (f", and drop out after {s['inactive_days']} days without one." if s.get("inactive_days") else ".")
        + "\n▲ / ▼ show the move since the last update."), theme.GOLD)
