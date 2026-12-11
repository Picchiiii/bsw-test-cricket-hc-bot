"""`analysis`: a player's inputs (the numbers they pick) and what they say about how they play.

    analysis [@player] [bat|bowl] [match]

Without `match` it looks at the player's last `analysis_matches` finished matches (saved in `player_inputs`)
plus the match in play in this channel, if they are in it. With `match` it looks at the match in this channel only.
The numbers and tips come from `core/backend/analysis.py`.
"""
import logging

import discord
from discord.ext import commands

from core.backend import analysis as an
from core.backend.resolve import find_member, find_user
from core.config import config
from core.ui import theme
from core.ui.paginator import send_pages

logger = logging.getLogger(__name__)
P = config.prefix
ROLE_WORDS = {"bat": "bat", "batting": "bat", "batter": "bat",
              "bowl": "bowl", "bowling": "bowl", "bowler": "bowl"}
MATCH_WORDS = ("match", "this", "live", "now")


def bar(share: float, width: int = 10) -> str:
    full = round(share * width)
    return "█" * full + "░" * (width - full)


def numbers_block(a: dict) -> str:
    """One line per number: how often it was picked and what happened."""
    total = sum(a["picks"].values()) or 1
    lines = []
    for n, count in a["picks"].items():
        if a["role"] == "bowl" and n == 0:
            label = "0 NB"
        else:
            label = f"{n}   "
        share = count / total
        runs = a["runs_on"].get(n, 0)
        outs = a["outs_on"].get(n, 0)
        if a["role"] == "bat":
            tail = f"{runs:>3} runs" + (f"  out {outs}" if outs else "")
        else:
            tail = f"{runs:>3} conceded" + (f"  {outs} wkt" if outs else "")
        lines.append(f"{label} {bar(share)} {share:>4.0%} {count:>3}x  {tail}")
    return "```\n" + "\n".join(lines) + "\n```"


def analysis_embed(name: str, a: dict, source: str) -> discord.Embed:
    bat = a["role"] == "bat"
    title = f"📈 {name}: {'batting' if bat else 'bowling'} analysis"
    e = discord.Embed(title=title, color=theme.PURPLE)
    if not a["inputs"]:
        e.description = (f"No {'batting' if bat else 'bowling'} inputs {source} yet. "
                         "Inputs are saved from the end of each finished match.")
        return e
    if bat:
        sr = theme.strike_rate(a["runs"], a["balls"])
        avg = f"{a['runs'] / a['outs']:.1f}" if a["outs"] else "—"
        line = (f"Runs **{a['runs']}** off **{a['balls']}** balls • SR **{sr:.1f}** • out **{a['outs']}** • "
                f"average **{avg}**")
    else:
        econ = a["runs"] / (a["balls"] / 6) if a["balls"] else 0.0
        sr = f"{a['balls'] / a['outs']:.1f}" if a["outs"] else "—"
        line = (f"Conceded **{a['runs']}** in **{a['balls']}** balls • wickets **{a['outs']}** • "
                f"economy **{econ:.2f}** • balls per wicket **{sr}**")
    e.description = (f"Based on **{a['inputs']}** inputs in **{a['matches']}** match{'es' if a['matches'] != 1 else ''} "
                     f"({source}).\n{line}\n"
                     f"Style: **{an.style_of(a)}**\n"
                     f"Variety: **{a['variety']}/100** (100 = every number used equally often)")
    e.add_field(name="Your numbers", value=numbers_block(a), inline=False)
    patterns = []
    if a["favourite"] is not None:
        patterns.append(f"Favourite number: **{a['favourite']}** ({a['favourite_share']:.0%} of picks)")
    if a["pairs"]:
        patterns.append(f"Same number as the ball before: **{a['repeat_rate']:.0%}** "
                        f"(random play: about {a['random_repeat']:.0%})")
    follow = an.strong_follow_ups(a, min_samples=4, min_share=0.4)[:3]
    for prev, nxt, s, n in follow:
        patterns.append(f"After **{prev}** → **{nxt}** {s:.0%} of the time ({n}x)")
    if bat and a["five_dot_outs"]:
        patterns.append(f"Out on a 5th dot ball: **{a['five_dot_outs']}**")
    if patterns:
        e.add_field(name="Patterns", value="\n".join(patterns), inline=False)
    min_balls = int(config.game.get("analysis_min_balls", 12) or 0)
    advice = an.tips(a, min_balls)
    if advice:
        e.add_field(name="Tips", value=theme.truncate("\n".join(f"• {t}" for t in advice), 1024), inline=False)
    else:
        e.add_field(name="Tips", value=f"Tips appear after {min_balls} inputs.", inline=False)
    return e


def analysis(bot: commands.Bot):

    @bot.command(name="analysis", aliases=["analyse", "analyze", "an"],
                 help="The numbers you pick and what they say about your play. analysis [@player] [bat|bowl] [match]")
    async def analysis_cmd(ctx: commands.Context, *args):
        role, only_match, rest = None, False, []
        for a in args:
            word = str(a).lower()
            if word in ROLE_WORDS:
                role = ROLE_WORDS[word]
            elif word in MATCH_WORDS:
                only_match = True
            else:
                rest.append(a)
        player = ctx.author
        if rest:
            who = rest[0] if len(rest) == 1 and hasattr(rest[0], "id") else " ".join(str(r) for r in rest)
            player = await find_member(ctx.guild, who) if ctx.guild else None
            if player is None:
                player = await find_user(ctx.bot, who)
            if player is None:
                await ctx.send("I couldn't find that player. Mention them or give their ID.")
                return
        mi = ctx.bot.active_matches.get(ctx.channel.id)
        live = mi if (mi is not None and mi.game_started and mi.side_of_any(player) is not None) else None
        if only_match and live is None:
            await ctx.send(f"**{player.name}** isn't playing in a match in this channel. "
                           f"Leave out `match` to see their saved matches.")
            return
        limit = int(config.game.get("analysis_matches", 50) or 50)
        results = []
        for r in ([role] if role else ["bat", "bowl"]):
            matches = []
            if not only_match:
                saved = await an.load_inputs(ctx.bot.db, player.id, r, limit)
                matches = [seq for mid, seq in saved if live is None or mid != live.match_id]
            if live is not None:
                matches.append(an.match_sequence(live, player.id, r))
            results.append(an.analyse(matches, r))
        results.sort(key=lambda a: -a["inputs"])          # the role with more data first
        source = "this match" if only_match else ("saved matches" + " + this match" if live else "saved matches")
        pages = [analysis_embed(player.name, a, source) for a in results]
        for i, page in enumerate(pages):
            page.set_footer(text=theme.footer_text(
                (f"Page {i + 1}/{len(pages)} • " if len(pages) > 1 else "")
                + f"{P}analysis @player bat|bowl|match"))
        await send_pages(ctx, pages)
