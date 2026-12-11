"""More bot-owner commands: reset stats, force-end a match, maintenance mode, blacklist and bot statistics."""
import asyncio
import logging
import time

import discord
from discord.ext import commands

from core.backend.resolve import find_user, parse_id
from core.config import config
from core.economy.profiles import EXTENDED_FIELDS
from core.tournament import store as tstore
from core.tournament.views import ConfirmView
from core.ui import theme
from core.version import __version__

logger = logging.getLogger(__name__)
P = config.prefix
NO_PING = discord.AllowedMentions.none()

# profile columns that hold match statistics (coins, shop items, description and titles are kept)
STAT_INT_FIELDS = ["matches_played", "matches_won", "matches_lost", "runs", "balls", "wickets", "wickets_lost",
                   "highest_score", "hattricks", "ducks"] + EXTENDED_FIELDS


async def reset_user_stats(bot, user_id) -> dict:
    """Wipe every match statistic of one user: career profile, per-match lines (friendly and tournament).
    Coins, items and the description are kept. Returns what was removed."""
    db = bot.db
    uid = str(user_id)
    tids = [r["tournament_id"] for r in await db.fetch(
        "SELECT DISTINCT m.tournament_id FROM player_match_stats p JOIN matches m ON m.match_id = p.match_id "
        "WHERE p.userid = ? AND m.tournament_id IS NOT NULL", [uid])]
    count = await db.fetchone("SELECT COUNT(*) AS n FROM player_match_stats WHERE userid = ?", [uid])
    sets = ", ".join(f"{c} = 0" for c in STAT_INT_FIELDS)
    await db.batch([
        ("DELETE FROM player_match_stats WHERE userid = ?", [uid]),
        (f"UPDATE profiles SET {sets}, batting_average = 0, match_log = '[]', updated_at = ? WHERE userid = ?",
         [int(time.time()), uid]),
    ])
    mgr = getattr(bot, "tournaments", None)
    for tid in tids:
        t = await tstore.get(db, tid)
        if t is not None and mgr is not None:
            try:
                await mgr.refresh_cache(t)          # tournament leaderboards / website without this player's lines
            except Exception:
                logger.exception("could not refresh tournament %s after a stats reset", tid)
    return {"matches": (count or {}).get("n", 0), "tournaments": len(tids)}


def admin(bot: commands.Bot):

    async def ask(ctx, args, question: str) -> bool:
        if any(str(a).lower() in ("confirm", "yes", "-y") for a in args):
            return True
        view = ConfirmView(ctx.author.id)
        view.message = await ctx.send(f"⚠️ {question}\n-# Add `confirm` to the command to skip this question.", view=view)
        await view.wait()
        if view.value:
            try:
                await view.message.edit(content="Confirmed.", view=None)
            except Exception:
                pass
            return True
        return False

    # ─────────────────────────────────────────────────────────── reset stats
    @bot.command(name="resetstats", aliases=["statsreset", "wipestats"], hidden=True)
    @commands.is_owner()
    async def reset_stats(ctx: commands.Context, *args):
        """Owner: wipe all match stats (career, friendly, tournament) of one or more users."""
        targets = []
        for a in args:
            if str(a).lower() in ("confirm", "yes", "-y"):
                continue
            uid = parse_id(a)
            if uid is None:
                continue
            user = await find_user(bot, uid) if uid else None
            targets.append((uid, getattr(user, "name", None) or str(uid)))
        if not targets:
            await ctx.send(f"Usage: `{P}resetstats @user [@user …]` — wipes their career, friendly and tournament stats "
                           f"(coins and shop items are kept).")
            return
        names = ", ".join(f"**{n}**" for _, n in targets)
        if not await ask(ctx, args, f"Reset **all** match stats of {names}? Career profile, friendly and tournament "
                                    f"figures and match history are deleted. Coins and items are kept. This can't be undone."):
            await ctx.send("Cancelled — nothing was changed.")
            return
        lines = []
        for uid, name in targets:
            done = await reset_user_stats(bot, uid)
            lines.append(f"♻️ **{name}** — {done['matches']} match line(s) removed"
                         + (f", {done['tournaments']} tournament table(s) refreshed" if done["tournaments"] else ""))
        await ctx.send(embed=theme.embed("Stats reset", "\n".join(lines), theme.GOLD), allowed_mentions=NO_PING)

    # ─────────────────────────────────────────────────────────── force end
    def find_match(ctx, where):
        if where is None:
            return ctx.bot.active_matches.get(ctx.channel.id)
        cid = parse_id(where)
        if cid is not None and cid in ctx.bot.active_matches:
            return ctx.bot.active_matches[cid]
        for m in ctx.bot.active_matches.values():
            if m.match_id == str(where):
                return m
        return None

    @bot.command(name="forceend", aliases=["fe", "forceresult"], hidden=True)
    @commands.is_owner()
    async def force_end(ctx: commands.Context, outcome: str = None, where: str = None):
        """Owner: end a match now. forceend draw|abandon|A|B [#channel | match id]"""
        outcome = (outcome or "").lower()
        if outcome not in ("draw", "abandon", "abandoned", "a", "b"):
            await ctx.send(f"Usage: `{P}forceend draw|abandon|A|B [#channel or match id]` — A/B = that team wins. "
                           f"Draw and wins record stats; abandon records nothing.")
            return
        mi = find_match(ctx, where)
        if mi is None:
            await ctx.send("I couldn't find a running match there.")
            return
        from core.backend.views.yeet_view import yeet
        if outcome.startswith("abandon") or not mi.game_started or mi.game is None:
            await yeet(ctx.bot, mi)
            await ctx.send(f"🛑 Match `{mi.match_id}` in <#{mi.channel.id}> was abandoned.")
            return
        game = mi.game
        if mi.task is not None and not mi.task.done():
            mi.task.cancel()
            try:
                await mi.task
            except (asyncio.CancelledError, Exception):
                pass
        for v in list(mi.pending_views.values()):
            v.stop()
        mi.pending_views = {}
        mi.paused = False
        mi.stumps_called = False
        if mi.phase == "innings" and mi.innings not in mi.innings_scorecards and \
                (mi.overs * 6 + mi.balls_this_over or mi.batting_order):
            await game.snapshot_innings(mi.innings)
        if outcome == "draw":
            mi.result = {"type": "draw", "reason": "owner"}
        else:
            side = outcome.upper()
            mi.result = {"type": "win", "winner": side, "margin": "decision (ended by the bot owner)", "reason": "owner"}
        mi.phase = "finished"
        await game.send(embed=theme.embed("⏹️ Match ended by the bot owner",
                                          f"Result: **{game.result_text()}**", theme.GOLD))
        await game.finalise_result()
        await ctx.send(f"⏹️ Match `{mi.match_id}` ended — **{game.result_text()}**.")

    # ─────────────────────────────────────────────────────────── maintenance
    @bot.command(name="maintenance", aliases=["maint"], hidden=True)
    @commands.is_owner()
    async def maintenance(ctx: commands.Context, state: str = None, *words):
        reason = " ".join(words)
        """Owner: maintenance on [reason] | off — blocks new lobbies and starts; running matches carry on."""
        mod = ctx.bot.maintenance
        if state is None:
            since = mod.maint.get("since")
            await ctx.send(embed=theme.embed("🛠️ Maintenance", (
                f"Status: **{'ON' if mod.active else 'off'}**"
                + (f" since <t:{since}:R>" if mod.active and since else "")
                + (f"\nReason: {mod.maint.get('reason')}" if mod.active and mod.maint.get("reason") else "")
                + f"\n`{P}maintenance on [reason]` • `{P}maintenance off`"), theme.GOLD))
            return
        on = state.lower() in ("on", "1", "true", "yes", "start")
        await mod.set_maintenance(on, reason, by=ctx.author)
        running = sum(1 for m in ctx.bot.active_matches.values() if m.game_started and m.phase != "finished")
        if on:
            await ctx.send(f"🛠️ Maintenance is **ON** — no new lobbies or matches (except for you). "
                           f"{running} match(es) in play will carry on." + (f"\nReason: {reason}" if reason else ""))
        else:
            await ctx.send("✅ Maintenance is **off** — everyone can create and start matches again.")

    # ─────────────────────────────────────────────────────────── command packs
    def packs_embed(reg) -> discord.Embed:
        from core.backend.packs import PACK_INFO, FEATURES, LOCKED, human
        reg.expire()
        lines = []
        for pack in reg.commands_in:
            e = reg.entry("pack", pack)
            n = len(reg.commands_in[pack])
            state = "🔒 always on" if pack in LOCKED else ("🔴 **off**" if e else "🟢 on")
            extra = ""
            if e:
                extra = (f" — {e['reason']}" if e.get("reason") else "") + \
                        (f" • back <t:{int(e['until'])}:R>" if e.get("until") else "")
            lines.append(f"{state} `{pack}` ({n}) {PACK_INFO.get(pack, '')}{extra}")
        feats = []
        for name, what in FEATURES.items():
            e = reg.entry("feature", name)
            feats.append(f"{'🔴 **off**' if e else '🟢 on'} `{name}` {what}"
                         + ((f" — {e['reason']}" if e.get("reason") else "")
                            + (f" • back <t:{int(e['until'])}:R>" if e.get("until") else "") if e else ""))
        cmds = [f"🔴 `{P}{name}`" + (f" — {e['reason']}" if e.get("reason") else "")
                + (f" • back <t:{int(e['until'])}:R>" if e.get("until") else "")
                for kind, name, e in reg.off_list() if kind == "command"]
        e = theme.embed("🧩 Command packs", theme.truncate("\n".join(lines), 4000), theme.BLUE,
                        footer=f"{P}disable <pack|feature|command> [30m|2h|1d] [reason] • {P}enable <name|all>")
        e.add_field(name="Features", value=theme.truncate("\n".join(feats) or "—"), inline=False)
        e.add_field(name="Single commands switched off", value=theme.truncate("\n".join(cmds) or "None."), inline=False)
        e.add_field(name="Who is affected", value="Everyone except the bot owner. Matches already in play carry on, "
                                                  "but switched-off commands don't work inside them either.",
                    inline=False)
        return e

    @bot.command(name="packs", aliases=["pack", "cmdpacks"], hidden=True)
    @commands.is_owner()
    async def packs_cmd(ctx: commands.Context, *args):
        """Owner: every command pack and feature, and what is switched off."""
        await ctx.send(embed=packs_embed(ctx.bot.packs))

    @bot.command(name="disable", aliases=["switchoff"], hidden=True)
    @commands.is_owner()
    async def disable_cmd(ctx: commands.Context, *args):
        """Owner: disable <pack|feature|command> [30m|2h|1d] [reason]"""
        from core.backend.packs import parse_duration, human
        reg = ctx.bot.packs
        if not args:
            await ctx.send(f"Usage: `{P}disable <pack|feature|command> [30m|2h|1d] [reason]`, for example "
                           f"`{P}disable economy 2h fixing coins` or `{P}disable multiplayer`. See `{P}packs`.")
            return
        target = reg.resolve(args[0])
        if target is None:
            await ctx.send(f"There's no pack, feature or command called `{args[0]}`. See `{P}packs`.")
            return
        kind, name = target
        if reg.locked(kind, name):
            await ctx.send(f"`{name}` is an owner {'pack' if kind == 'pack' else 'command'} and can't be switched off.")
            return
        rest = list(args[1:])
        seconds = parse_duration(rest[0]) if rest else None
        if seconds:
            rest = rest[1:]
        reason = " ".join(str(x) for x in rest)[:200]
        await reg.disable(kind, name, reason, by=ctx.author, seconds=seconds)
        what = {"pack": f"the **{name}** pack ({len(reg.commands_in.get(name, []))} commands)",
                "feature": f"the **{name}** feature", "command": f"`{P}{name}`"}[kind]
        running = sum(1 for m in ctx.bot.active_matches.values() if m.game_started and m.phase != "finished")
        note = (f"\n-# {running} match(es) in play carry on, but these commands don't work in them either."
                if running and kind != "feature" else "")
        await ctx.send(f"🔴 Switched off {what}" + (f" for **{human(seconds)}**" if seconds else " until you switch it on")
                       + (f". Reason: {reason}" if reason else ".") + f" You (the owner) can still use it.{note}\n"
                       f"-# `{P}enable {name}` switches it back on.")

    @bot.command(name="enable", aliases=["switchon"], hidden=True)
    @commands.is_owner()
    async def enable_cmd(ctx: commands.Context, *args):
        """Owner: enable <pack|feature|command> | enable all"""
        reg = ctx.bot.packs
        if not args:
            await ctx.send(f"Usage: `{P}enable <pack|feature|command>` or `{P}enable all`. See `{P}packs`.")
            return
        if str(args[0]).lower() == "all":
            n = await reg.enable_all()
            await ctx.send(f"🟢 Everything is switched on again ({n} switch{'es' if n != 1 else ''} cleared).")
            return
        target = reg.resolve(args[0])
        if target is None:
            await ctx.send(f"There's no pack, feature or command called `{args[0]}`. See `{P}packs`.")
            return
        kind, name = target
        if await reg.enable(kind, name):
            await ctx.send(f"🟢 `{name}` is switched on again.")
        else:
            await ctx.send(f"`{name}` wasn't switched off.")

    # ─────────────────────────────────────────────────────────── blacklist
    @bot.command(name="blacklist", aliases=["bl", "block"], hidden=True)
    @commands.is_owner()
    async def blacklist(ctx: commands.Context, who: str = None, *words):
        reason = " ".join(words)
        """Owner: blacklist @user [reason] • blacklist list • unblacklist @user"""
        mod = ctx.bot.moderation
        if who is None or who.lower() == "list":
            rows = sorted(mod.blocked.values(), key=lambda r: -(r.get("added_at") or 0))
            lines = [f"<@{r['user_id']}> **{r.get('name') or ''}** — {r.get('reason') or 'no reason'} • <t:{r.get('added_at') or 0}:R>"
                     for r in rows[:40]]
            await ctx.send(embed=theme.embed(f"🚫 Blacklist ({len(rows)})", theme.truncate("\n".join(lines) or "Nobody.", 4000),
                                             theme.RED, footer=f"{P}blacklist @user [reason] • {P}unblacklist @user"),
                           allowed_mentions=NO_PING)
            return
        uid = parse_id(who)
        user = await find_user(ctx.bot, uid) if uid else None
        if user is None:
            await ctx.send("I couldn't find that user. Mention them or use their ID.")
            return
        if await ctx.bot.is_owner(user):
            await ctx.send("You can't blacklist a bot owner.")
            return
        await mod.block(user, reason, by=ctx.author)
        await ctx.send(f"🚫 **{user.name}** is blacklisted — they can't use any command." + (f" Reason: {reason}" if reason else ""),
                       allowed_mentions=NO_PING)

    @bot.command(name="unblacklist", aliases=["ubl", "unblock"], hidden=True)
    @commands.is_owner()
    async def unblacklist(ctx: commands.Context, who: str = None):
        uid = parse_id(who) if who else None
        if uid is None:
            await ctx.send(f"Usage: `{P}unblacklist @user`")
            return
        mod = ctx.bot.moderation
        if not mod.is_blocked(uid):
            await ctx.send("That user isn't blacklisted.")
            return
        await mod.unblock(uid)
        await ctx.send(f"✅ <@{uid}> can use the bot again.", allowed_mentions=NO_PING)

    # ─────────────────────────────────────────────────────────── bot statistics
    @bot.command(name="botstats", aliases=["bs", "status"], hidden=True)
    @commands.is_owner()
    async def bot_stats(ctx: commands.Context):
        """Owner: servers, live matches, lobbies, uptime, database latency, recent activity."""
        db = ctx.bot.db
        t0 = time.perf_counter()
        try:
            await db.fetchone("SELECT 1 AS ok")
            db_ms = f"{(time.perf_counter() - t0) * 1000:.0f} ms"
        except Exception as e:
            db_ms = f"error: {e}"
        week = int(time.time()) - 7 * 86400
        played = await db.fetchone("SELECT COUNT(*) AS n FROM matches WHERE status = 'completed' AND ended_at > ?", [week])
        total = await db.fetchone("SELECT COUNT(*) AS n FROM matches WHERE status = 'completed'")
        players = await db.fetchone("SELECT COUNT(*) AS n FROM profiles WHERE matches_played > 0")
        tours = await db.fetchone("SELECT COUNT(*) AS n FROM tournaments WHERE status IN ('registration', 'ongoing')")
        new_tours = await db.fetchone("SELECT COUNT(*) AS n FROM tournaments WHERE created_at > ?", [week])
        matches = list(ctx.bot.active_matches.values())
        live = [m for m in matches if m.game_started and m.phase != "finished"]
        lobbies = [m for m in matches if not m.game_started]
        in_games = {p.id for m in live for p in m.players}
        up = int(time.time() - getattr(ctx.bot, "started_at", time.time()))
        d, rem = divmod(up, 86400)
        h, rem = divmod(rem, 3600)
        mins = rem // 60
        gateway = getattr(ctx.bot, "latency", None)
        e = theme.embed(f"📈 {config.bot_name} v{__version__} — status", color=theme.BLUE)
        e.add_field(name="Bot", value=(f"Servers **{len(getattr(ctx.bot, 'guilds', []) or [])}**\n"
                                       f"Uptime **{d}d {h}h {mins}m**\n"
                                       f"Gateway **{gateway * 1000:.0f} ms**\n" if isinstance(gateway, (int, float)) else
                                       f"Servers **{len(getattr(ctx.bot, 'guilds', []) or [])}**\nUptime **{d}d {h}h {mins}m**\n")
                    + f"Database **{db_ms}**", inline=True)
        e.add_field(name="Right now", value=(f"Matches in play **{len(live)}**\n"
                                             f"• paused/stumps {sum(1 for m in live if m.paused or m.stumps_called)}\n"
                                             f"Lobbies **{len(lobbies)}**\nPlayers in games **{len(in_games)}**"), inline=True)
        e.add_field(name="Totals", value=(f"Matches this week **{(played or {}).get('n', 0)}**\n"
                                          f"All-time matches **{(total or {}).get('n', 0)}**\n"
                                          f"Players with stats **{(players or {}).get('n', 0)}**\n"
                                          f"Tournaments running **{(tours or {}).get('n', 0)}** • new this week "
                                          f"{(new_tours or {}).get('n', 0)}"), inline=True)
        mod = ctx.bot.moderation
        e.add_field(name="Switches", value=(f"Maintenance **{'ON' if mod.active else 'off'}** • "
                                            f"Blacklisted users **{len(mod.blocked)}** • "
                                            f"Whitelist **{'on' if ctx.bot.access.enabled else 'off'}** • "
                                            f"Switched off **{len(ctx.bot.packs.off_list()) if getattr(ctx.bot, 'packs', None) else 0}** "
                                            f"(`{P}packs`)"), inline=False)
        await ctx.send(embed=e)
