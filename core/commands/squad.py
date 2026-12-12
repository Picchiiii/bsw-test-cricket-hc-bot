"""Squad commands: substitutes (`sub`), representatives (`setrep`) and CPU players (`cpu`).

Substitutes
    `sub <out> <in> [rep]` — the captain of <out>'s team (or the bot owner). The incoming player must press
    Accept (or Decline); the captain can Cancel.
    <in> must be in that team's **squad**: in a tournament match the team's registered roster; in a friendly
    anyone who isn't in the match. Players from the opposing team (XI, bench, roster) can never come in.
    Works in the lobby and (unless switched off) during the match: the substitute takes over the
    outgoing player's place in the XI — at the crease, in the over, and the captaincy if they had it.

Representatives
    `join rep` joins as a rep (R). The host can also mark/unmark someone in the lobby with `setrep`.
    Reps bat with a run cap (`settings rep_run_cap`) and can't bowl unless `settings rep_can_bowl 1`.

CPU (bot) players
    `addbot` / `ab [A|B] [count]` adds Bot 1, Bot 2 …; `removebot` / `rb <Bot n|n|all>` removes them.
    `cpu add|remove` still works. Host only, friendly lobbies only.
"""
import logging

import discord
from discord.ext import commands

from core.config import config
from core.backend.cpu import is_cpu, new_cpu
from core.backend.instance import join_segregate_player, leave_segregate_player, player_busy_elsewhere
from core.backend.lobby import lobby_embed
from core.backend.resolve import find_member
from core.backend.permissions import is_bot_owner
from core.ui import theme

logger = logging.getLogger(__name__)
P = config.prefix
SIDE_WORDS = {"a": "A", "1": "A", "b": "B", "2": "B"}


def _norm(s) -> str:
    return str(s or "").strip().lower().lstrip("@")


async def resolve_person(mi, guild, text):
    """A player / bench player / CPU of this match by mention, ID or name, else any server member."""
    if text is None:
        return None
    if hasattr(text, "id") and hasattr(text, "name"):
        return text
    pool = list(mi.players) + [p for side in ("A", "B") for p in mi.bench.get(side, [])]
    pool += [s["member"] for s in mi.subbed_out if s.get("member") is not None]
    from core.backend.resolve import parse_id
    uid = parse_id(text)
    want = _norm(text)
    for p in pool:
        if uid is not None and p.id == uid:
            return p
        if want and want in (_norm(p.name), _norm(getattr(p, "display_name", ""))):
            return p
    if want.isdecimal() and len(want) <= 2:
        for p in mi.players:
            if is_cpu(p) and p.id == int(want):
                return p
    return await find_member(guild, text)


def squad(bot: commands.Bot):

    def get_match(ctx):
        return ctx.bot.active_matches.get(ctx.channel.id)

    def persist(mi):
        store = getattr(bot, "store", None)
        if store is not None:
            store.schedule(mi, force=True)

    # ─────────────────────────────────────────────────────────── substitutes
    @bot.command(name="sub", aliases=["substitute", "subs"],
                 help="Captain/owner: bring a squad player in for someone (they must Accept). sub <out> <in> [rep]")
    @commands.guild_only()
    async def substitute(ctx: commands.Context, out_text=None, in_text=None, *flags):
        mi = get_match(ctx)
        if not mi:
            await ctx.send(f"No active match in this channel. Create one with `{P}create`.")
            return
        if out_text is None or in_text is None:
            await ctx.send(embed=sub_help(mi))
            return
        out = await resolve_person(mi, ctx.guild, out_text)
        sub = await resolve_person(mi, ctx.guild, in_text)
        as_rep = any(_norm(f) in ("r", "rep", "representative") for f in flags)
        problem = await sub_problem(ctx, mi, out, sub)
        if problem:
            await ctx.send(problem)
            return
        side = mi.side_of(out)
        when = "in the lobby" if not mi.game_started else f"(innings {mi.innings}, over {mi.overs}.{mi.balls_this_over})"
        if not is_cpu(sub):
            # the player coming in must agree; the captain who asked can still cancel
            view = SubAcceptView(sub, ctx.author)
            view.message = await ctx.send(content=sub.mention, embed=theme.embed("🔁 Substitution request", (
                f"{ctx.author.mention} wants **{sub.name}**{' (R)' if as_rep else ''} to come **in** for "
                f"**{out.name}** in **{mi.team_name(side)}** {when}.\n**{out.name}** can't come back into this match."
                f"\n\n{sub.mention}, do you accept to be the substitute?"),
                theme.GOLD, footer=f"Cancels itself after {int(view.timeout)}s"), view=view)
            await view.wait()
            if not view.value:
                return
        # things may have changed while the prompt was open: check again
        problem = await sub_problem(ctx, mi, out, sub)
        if problem:
            await ctx.send(problem)
            return
        side = mi.side_of(out)
        if not mi.game_started:
            # lobby: a straight swap in the team list
            team = mi.team(side)
            team[team.index(out)] = sub
            mi.players[mi.players.index(out)] = sub
            if mi.captain(side) == out:
                if side == "A":
                    mi.teamA_captain = sub
                else:
                    mi.teamB_captain = sub
            if out in mi.reps:
                mi.reps.remove(out)
            if as_rep and sub not in mi.reps:
                mi.reps.append(sub)
            for members in mi.bench.values():
                if sub in members:
                    members.remove(sub)
            if is_cpu(out):
                mi.cpu_names.pop(str(out.id), None)
            mi.substitutions.append({"side": side, "out_id": out.id, "out_name": out.name, "in_id": sub.id,
                                     "in_name": sub.name, "rep": as_rep, "innings": 0, "over": "0.0", "day": 0,
                                     "phase": "lobby", "by": ctx.author.name})
            mi.touch()
            persist(mi)
            await ctx.send(f"🔁 **{sub.name}**{' (R)' if as_rep else ''} comes in for **{out.name}** "
                           f"in **{mi.team_name(side)}**.")
            return
        game = mi.game
        async with mi.lock:
            reason = game.substitution_problem(out, sub)
            if reason:
                await ctx.send(reason)
                return
            entry = game.apply_substitution(out, sub, as_rep, by=ctx.author)
        e = theme.embed("🔁 Substitution", (
            f"**{sub.name}**{' (R)' if as_rep else ''} replaces **{out.name}** for **{mi.team_name(side)}** "
            f"(innings {entry['innings']}, over {entry['over']})."), theme.BLUE)
        notes = []
        if mi.curr_batsman == sub or getattr(mi, "non_striker", None) == sub:
            notes.append(f"{sub.mention} takes over at the crease — {out.name} is *retired (substituted)*.")
        if entry.get("bowler_now"):
            if mi.curr_bowler == sub:
                notes.append(f"{sub.mention} finishes the over.")
            else:
                notes.append(f"Reps can't bowl, so **{entry['bowler_now']}** finishes the over.")
        if mi.captain(side) == sub:
            notes.append(f"{sub.name} is now captain of {mi.team_name(side)}.")
        if notes:
            e.add_field(name="What changes", value="\n".join(notes), inline=False)
        used = mi.subs_used(side)
        cap = mi.match_settings.get("max_subs_per_team") or 0
        e.set_footer(text=theme.footer_text(f"Substitutions used by {mi.team_name(side)}: {used}" + (f"/{cap}" if cap else "")))
        await ctx.send(embed=e)
        if mi.game and mi.phase == "innings" and not (mi.paused or mi.stumps_called):
            await mi.game.refresh_scorecard()

    async def sub_problem(ctx, mi, out, sub) -> str | None:
        if out is None:
            return "I couldn't find the player going out. Mention them or type their name."
        if sub is None:
            return "I couldn't find the substitute. Mention them or type their name."
        side = mi.side_of(out)
        if side is None:
            return f"**{out.name}** isn't playing in this match."
        info = getattr(mi, "tournament", None)
        allowed = ctx.author == mi.captain(side) or await is_bot_owner(ctx.bot, ctx.author)
        if info and not allowed:
            allowed = ctx.author.id in (info.get("captains") or {}).get(side, [])
        if not allowed:
            return f"Only **{mi.team_name(side)}**'s captain (or the bot owner) can make substitutions for them."
        if sub == out:
            return "That's the same player."
        other_side = mi.other(side)
        if sub in mi.team(other_side) or sub in mi.bench.get(other_side, []) or \
                any(s.get("member") == sub and s.get("side") == other_side for s in mi.subbed_out):
            return (f"**{sub.name}** belongs to the opposing team (**{mi.team_name(other_side)}**) and can't be "
                    f"substituted in for **{mi.team_name(side)}**.")
        if sub in mi.players:
            return f"**{sub.name}** is already playing in this match."
        if any(s.get("member") == sub for s in mi.subbed_out):
            return f"**{sub.name}** was substituted out of this match and can't come back."
        if getattr(sub, "bot", False):
            return "Bots can't play."
        if mi.phase == "finished":
            return "The match is over."
        if mi.game_started:
            if not mi.match_settings.get("subs_during_match", config.game.get("subs_during_match", True)):
                return "Substitutions are switched off once the match has started."
            cap = mi.match_settings.get("max_subs_per_team") or 0
            if cap and mi.subs_used(side) >= cap:
                return f"**{mi.team_name(side)}** has used all {cap} substitution(s)."
        # the squad rule: friendlies — anyone who isn't in the match; tournaments — the team's registered squad,
        # or (if the tournament allows it) anyone except players registered with the opponent
        if info:
            await ctx.bot.tournaments.refresh_rosters(mi)
            other = mi.other(side)
            if sub.id in info["rosters"][other]:
                return (f"**{sub.name}** is registered with **{mi.team_name(other)}** and can't play for "
                        f"**{mi.team_name(side)}**.")
            if sub.id not in info["rosters"][side]:
                if not await ctx.bot.tournaments.outside_subs_allowed(mi):
                    return (f"**{sub.name}** isn't in **{mi.team_name(side)}**'s squad (tournament roster), so they "
                            f"can't come on as a substitute. A tournament organiser can allow substitutes from "
                            f"outside the squad with `{P}tour subs on`.")
                guests = info.setdefault("guests", {"A": [], "B": []})
                if sub.id not in guests[side]:
                    guests[side].append(sub.id)
        other = player_busy_elsewhere(ctx.bot, sub, ctx.channel.id)
        if other:
            return f"**{sub.name}** is playing in another match in <#{other}>."
        return None

    def sub_help(mi):
        p = P
        info = getattr(mi, "tournament", None)
        if info:
            squad_txt = ("on the team's registered tournament squad"
                         + (" — or, because this tournament allows it, anyone outside the squad (not the opponent's players)"
                            if info.get("outside_subs") else f" (organisers: `{p}tour subs on` allows outsiders)"))
        else:
            squad_txt = (f"anyone who isn't already in this match (players can also wait on the bench with "
                         f"`{p}join sub A|B` so captains can see who's available)")
        e = theme.embed("🔁 Substitutes", (
            f"`{p}sub <player out> <player in>` — add `rep` to bring them in as a rep (R). The player coming in "
            "must press **Accept** (or **Decline**); you can **Cancel**.\n"
            f"Who: that team's captain (or the bot owner). Players from the other team can never come in.\n"
            f"Who can come in: {squad_txt}.\n"
            "When play resumes (next day or after a pause) the bot shows both squads first, so you can replace "
            "anyone who isn't there today.\n"
            "During a match the substitute takes the outgoing player's place at once — at the crease, in the over "
            "and as captain if needed. The outgoing player's figures stay on the scorecard."), theme.BLUE)
        bench = [f"**{mi.team_name(s)}**: {', '.join(x.name for x in mi.bench[s])}" for s in ("A", "B") if mi.bench.get(s)]
        if bench:
            e.add_field(name="Bench", value=theme.truncate("\n".join(bench)), inline=False)
        done = [f"{s['in_name']} for {s['out_name']} ({mi.team_name(s['side'])}"
                + (f", inns {s['innings']} ov {s['over']})" if s["phase"] == "match" else ", lobby)")
                for s in mi.substitutions]
        if done:
            e.add_field(name="Substitutions made", value=theme.truncate("\n".join(done)), inline=False)
        return e

    # ─────────────────────────────────────────────────────────── representatives
    @bot.command(name="setrep", aliases=["rep", "markrep"], help="Host: mark a player as a rep (R) or not. setrep <player> [on|off]")
    @commands.guild_only()
    async def set_rep(ctx: commands.Context, who=None, state: str = None):
        mi = get_match(ctx)
        if not mi:
            await ctx.send("No active match in this channel.")
            return
        if who is None:
            cap = mi.match_settings.get("rep_run_cap") or 0
            reps = ", ".join(p.name for p in mi.reps) or "none"
            await ctx.send(embed=theme.embed("🎗️ Representatives (R)", (
                f"Reps in this match: **{reps}**\n"
                f"Run cap: **{cap or 'none'}** • Reps bowl: **{'yes' if mi.match_settings.get('rep_can_bowl') else 'no'}** • "
                f"Reaching the cap: **{'retired out (wicket)' if mi.match_settings.get('rep_retire_counts_wicket', True) else 'retired not out'}**\n"
                f"Join as a rep with `{P}join rep`. Host: `{P}setrep <player> on|off`, `{P}settings rep_run_cap <n>`."),
                theme.BLUE))
            return
        if ctx.author != mi.host:
            await ctx.send("Only the host can change who is a rep.")
            return
        if mi.game_started:
            await ctx.send("Reps can only be changed in the lobby, before the match starts.")
            return
        member = await resolve_person(mi, ctx.guild, who)
        if member is None or member not in mi.players:
            await ctx.send("That player isn't in this match.")
            return
        turn_on = member not in mi.reps if state is None else _norm(state) in ("1", "on", "yes", "true", "rep")
        if turn_on and member not in mi.reps:
            cap = mi.match_settings.get("max_reps_per_team") or 0
            side = mi.side_of(member)
            if cap and len(mi.reps_in(side)) >= cap:
                await ctx.send(f"**{mi.team_name(side)}** already has {cap} rep(s).")
                return
            mi.reps.append(member)
        elif not turn_on and member in mi.reps:
            mi.reps.remove(member)
        persist(mi)
        await ctx.send(f"🎗️ **{member.name}** is {'now a rep (R)' if member in mi.reps else 'no longer a rep'}.")

    # ─────────────────────────────────────────────────────────── CPU players
    @bot.command(name="cpu", aliases=["cpus", "ai"],
                 help="Host: add or remove bot players (same as ab / rb). cpu add [A|B] [count] • cpu remove <name|all>")
    @commands.guild_only()
    async def cpu(ctx: commands.Context, *args):
        mi = get_match(ctx)
        if args:
            action = _norm(args[0])
            if action in ("add", "+", "new"):
                return await cpu_add(ctx, *args[1:])
            if action in ("remove", "rm", "kick", "-", "del", "delete"):
                return await cpu_remove(ctx, *args[1:])
        names = ", ".join(p.name for p in mi.players if is_cpu(p)) if mi else ""
        await ctx.send(embed=theme.embed("🤖 Bot players", (
            f"`{P}ab [A|B] [count]` (`{P}addbot`) — add bot players (Bot 1, Bot 2 …) to a friendly lobby (host)\n"
            f"`{P}rb <Bot n|all>` (`{P}removebot`) — take them out again\n"
            "Bots pick their own numbers, never bowl no-balls and make captain decisions instantly. "
            + ("Matches with a bot don't count for stats or coins." if not config.game.get("cpu_matches_count")
               else "Only the human players get stats and coins.")
            + (f"\nIn this lobby: **{names}**" if names else "")), theme.BLUE))

    @bot.command(name="addbot", aliases=["ab"],
                 help="Host: add bot players (Bot 1, Bot 2 …) to a friendly lobby. ab [A|B] [count]")
    @commands.guild_only()
    async def add_bot(ctx: commands.Context, *args):
        await cpu_add(ctx, *args)

    @bot.command(name="removebot", aliases=["rb"],
                 help="Host: take bot players out of a friendly lobby. rb <Bot n|n|all>")
    @commands.guild_only()
    async def remove_bot(ctx: commands.Context, *args):
        await cpu_remove(ctx, *args)

    async def cpu_guard(ctx, mi) -> bool:
        if not mi:
            await ctx.send(f"No active match in this channel. Create one with `{P}create`.")
            return False
        if not config.game.get("cpu_enabled", True):
            await ctx.send("Bot players are switched off on this bot.")
            return False
        if ctx.author != mi.host:
            await ctx.send("Only the host can add or remove bot players.")
            return False
        if mi.game_started:
            await ctx.send("Bot players can only be changed in the lobby.")
            return False
        if getattr(mi, "tournament", None):
            await ctx.send("Bot players can't take part in tournament matches.")
            return False
        return True

    async def cpu_add(ctx, *args):
        mi = get_match(ctx)
        if not await cpu_guard(ctx, mi):
            return
        side, count = None, 1
        for a in args:
            t = _norm(a)
            if t in ("a", "b") and side is None:
                side = t.upper()
            elif t.isdecimal():
                count = int(t)
        count = max(1, min(count, 11))
        added = []
        for _ in range(count):
            if len(mi.players) >= config.game["max_players"]:
                break
            bot_player = new_cpu(mi)
            if bot_player is None:
                break
            mi.players.append(bot_player)
            if side is None:
                join_segregate_player(mi, bot_player)
            else:
                mi.team(side).append(bot_player)
                if mi.captain(side) is None:
                    if side == "A":
                        mi.teamA_captain = bot_player
                    else:
                        mi.teamB_captain = bot_player
            added.append(bot_player)
        if not added:
            await ctx.send(f"The lobby is full ({config.game['max_players']} players).")
            return
        mi.touch()
        persist(mi)
        where = f" to **{mi.team_name(side)}**" if side else ""
        await ctx.send(f"🤖 Added {', '.join(f'**{b.name}**' for b in added)}{where}.", embed=lobby_embed(mi))

    async def cpu_remove(ctx, *args):
        mi = get_match(ctx)
        if not await cpu_guard(ctx, mi):
            return
        cpus = [p for p in mi.players if is_cpu(p)]
        if not cpus:
            await ctx.send("There are no bot players in this lobby.")
            return
        want = " ".join(args).strip()
        if not want or _norm(want) == "all":
            gone = cpus
        else:
            target = await resolve_person(mi, ctx.guild, want)
            gone = [target] if target is not None and is_cpu(target) else []
        if not gone:
            await ctx.send(f"No bot player by that name. Use `{P}rb all` to remove every bot.")
            return
        for b in gone:
            mi.players.remove(b)
            leave_segregate_player(mi, b)
        mi.touch()
        persist(mi)
        await ctx.send(f"🤖 Removed {', '.join(f'**{b.name}**' for b in gone)}.")


class SubAcceptView(discord.ui.View):
    """The incoming player Accepts or Declines a substitution; the captain who asked can Cancel it."""

    def __init__(self, sub, requester):
        super().__init__(timeout=float(config.game.get("sub_confirm_seconds", 60) or 60))
        self.sub = sub
        self.requester = requester
        self.value = None
        self.message = None

    async def finish(self, interaction, value: bool, text: str):
        if self.value is not None or self.is_finished():
            await interaction.response.send_message("This request has already been answered.", ephemeral=True)
            return
        self.value = value
        self.stop()
        await interaction.response.defer()
        if self.message is not None:
            try:
                await self.message.edit(content=text, view=None)
            except Exception:
                pass

    async def answer(self, interaction, value: bool):
        if interaction.user.id != self.sub.id:
            await interaction.response.send_message(f"Only **{self.sub.name}** can answer this request.",
                                                    ephemeral=True)
            return
        await self.finish(interaction, value, f"✅ **{self.sub.name}** accepted." if value
                          else f"✖️ **{self.sub.name}** declined. The substitution was cancelled.")

    @discord.ui.button(label="Accept", emoji="✅", style=discord.ButtonStyle.green)
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.answer(interaction, True)

    @discord.ui.button(label="Decline", emoji="✖️", style=discord.ButtonStyle.red)
    async def decline(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.answer(interaction, False)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.grey)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.requester.id:
            await interaction.response.send_message("Only the captain who asked can cancel this request.",
                                                    ephemeral=True)
            return
        await self.finish(interaction, False, "✖️ Substitution cancelled by the captain.")

    async def on_timeout(self):
        if self.value is None and self.message is not None:
            try:
                await self.message.edit(content=f"⌛ **{self.sub.name}** didn't answer. The substitution was cancelled.",
                                        view=None)
            except Exception:
                pass
