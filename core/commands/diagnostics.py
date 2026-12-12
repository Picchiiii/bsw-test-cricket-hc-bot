"""Owner diagnostics: webhooks, recent log lines and error reports (the same data as the website owner console)."""
import io
import json
import time

import discord
from discord.ext import commands

from core.backend import telemetry as tm
from core.config import config
from core.ui import theme

P = config.prefix
LEVEL_ORDER = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40, "CRITICAL": 50}


class DeliberateTestError(RuntimeError):
    """Raised by +testerror so the owner can see a full error report end to end."""


def diagnostics(bot: commands.Bot):
    t = bot.telemetry

    @bot.command(name="webhooks", aliases=["webhook", "hooks"], hidden=True,
                 help="Owner: which webhooks are set up; webhooks test [errors|guilds|status]")
    @commands.is_owner()
    async def webhooks(ctx: commands.Context, *args):
        if args and args[0].lower() == "test":
            kinds = [a.lower() for a in args[1:] if a.lower() in t.urls] or list(t.urls)
            lines = []
            for kind in kinds:
                if not t.urls.get(kind):
                    lines.append(f"`{kind}` — not set")
                    continue
                if not config.webhooks.get(kind, True):
                    lines.append(f"`{kind}` — turned off in config.toml [webhooks]")
                    continue
                e = theme.embed(f"🧪 Test post — {kind}", f"Sent by {ctx.author} with `{P}webhooks test`. "
                                f"If you can read this, the **{kind}** webhook works.", theme.BLUE)
                ok = await t.post(kind, embed=e)
                lines.append(f"`{kind}` — {'✅ sent' if ok else '❌ failed: ' + (t.last_failure or 'unknown')}")
            await ctx.send("\n".join(lines))
            return
        env = {"errors": "ERROR_WEBHOOK_URL", "guilds": "GUILD_WEBHOOK_URL", "status": "STATUS_WEBHOOK_URL"}
        what = {"errors": "error reports with full context + traceback file",
                "guilds": "the bot joined / left a server", "status": "the bot started / shut down"}
        e = theme.embed("🪝 Webhooks", color=theme.BLUE)
        for kind, var in env.items():
            state = ("✅ set" if t.urls.get(kind) else "➖ not set") + ("" if config.webhooks.get(kind, True) else " (turned off)")
            e.add_field(name=f"{kind} — {state}", value=f"{what[kind]}\n.env: `{var}`", inline=False)
        e.add_field(name="Posts", value=f"{len(t.sent)} recent • {t.failures} failed"
                    + (f"\nLast failure: {t.last_failure}" if t.last_failure else ""), inline=False)
        e.set_footer(text=theme.footer_text(f"{P}webhooks test [errors|guilds|status] • {P}testerror"))
        await ctx.send(embed=e)

    @bot.command(name="logs", aliases=["console", "tail"], hidden=True,
                 help="Owner: recent log lines. logs [count] [info|warning|error] [search words]")
    @commands.is_owner()
    async def logs(ctx: commands.Context, *args):
        count, level, words = 25, "INFO", []
        for a in args:
            if str(a).isdecimal():
                count = max(1, min(200, int(a)))
            elif str(a).upper() in LEVEL_ORDER or str(a).upper() == "WARN":
                level = "WARNING" if str(a).upper() == "WARN" else str(a).upper()
            else:
                words.append(str(a).lower())
        floor = LEVEL_ORDER[level]
        rows = [r for r in tm.BUFFER.recent if LEVEL_ORDER.get(r["level"], 0) >= floor
                and all(w in (r["message"] + r["source"]).lower() for w in words)][-count:]
        if not rows:
            await ctx.send("No log lines match.")
            return
        text = "\n".join(f"{time.strftime('%H:%M:%S', time.localtime(r['ts']))} {r['level'][:4]} {r['source']}: {r['message']}"
                         for r in rows)
        if len(text) <= 1900:
            await ctx.send(f"```\n{text}\n```")
        else:
            full = "\n".join(f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(r['ts']))} [{r['level']}] {r['source']}: "
                             f"{r['message']}" + (f"\n{r['detail']}" if r["detail"] else "") for r in rows)
            await ctx.send(f"Last {len(rows)} line(s):", file=discord.File(io.BytesIO(full.encode()), filename="logs.txt"))

    @bot.command(name="errors", aliases=["errs"], hidden=True, help="Owner: recent error reports. errors [count] [all]")
    @commands.is_owner()
    async def errors(ctx: commands.Context, *args):
        count = next((max(1, min(25, int(a))) for a in args if str(a).isdecimal()), 10)
        show_all = any(str(a).lower() == "all" for a in args)
        where = "" if show_all else "WHERE resolved = 0 "
        rows = await bot.db.fetch(f"SELECT id, kind, message, where_, count, last_seen, resolved FROM bot_errors {where}"
                                  f"ORDER BY last_seen DESC LIMIT ?", [count])
        if not rows:
            await ctx.send("✅ No open error reports." if not show_all else "No error reports yet.")
            return
        lines = [f"`#{r['id']}` **{r['kind']}** ×{r['count']} — {discord.utils.escape_markdown(str(r['message'])[:80])}\n"
                 f"-# {r['where_'][:90]} • <t:{r['last_seen']}:R>{' • resolved' if r['resolved'] else ''}" for r in rows]
        e = theme.embed("🧯 Error reports", "\n".join(lines)[:4000], theme.RED,
                        footer=f"{P}error <id> for the full report • {P}error <id> resolve • {P}errors all")
        await ctx.send(embed=e)

    @bot.command(name="error", aliases=["err"], hidden=True, help="Owner: one error report in full. error <id> [resolve]")
    @commands.is_owner()
    async def error(ctx: commands.Context, error_id: str = None, action: str = None):
        if not error_id or not error_id.lstrip("#").isdecimal():
            await ctx.send(f"Usage: `{P}error <id> [resolve]` — see `{P}errors` for ids.")
            return
        eid = int(error_id.lstrip("#"))
        row = await bot.db.fetchone("SELECT * FROM bot_errors WHERE id = ?", [eid])
        if row is None:
            await ctx.send(f"There's no error report #{eid}.")
            return
        if action and action.lower() in ("resolve", "resolved", "fixed", "done", "close"):
            await bot.db.execute("UPDATE bot_errors SET resolved = 1 WHERE id = ?", [eid])
            await ctx.send(f"✅ Error #{eid} marked as resolved (it opens again if it happens again).")
            return
        try:
            context = json.loads(row["context"] or "{}")
        except ValueError:
            context = {}
        text = (f"Error #{eid}: {row['kind']}: {row['message']}\nWhere: {row['where_']}\n"
                f"Seen {row['count']} time(s), first {time.ctime(row['first_seen'])}, last {time.ctime(row['last_seen'])}\n\n"
                f"──── Traceback ────\n{row['traceback']}\n──── Context ────\n{json.dumps(context, indent=2)}\n")
        e = theme.embed(f"🧯 Error #{eid} — {row['kind']}", f"{discord.utils.escape_markdown(str(row['message'])[:500])}\n"
                        f"**Where:** {row['where_']}\n**Seen:** {row['count']}× • last <t:{row['last_seen']}:R>"
                        + (" • resolved" if row["resolved"] else ""), theme.RED)
        await ctx.send(embed=e, file=discord.File(io.BytesIO(text.encode()), filename=f"error-{eid}.txt"))

    @bot.command(name="testerror", aliases=["errortest"], hidden=True,
                 help="Owner: raise a harmless test error to check the error webhook and the website console.")
    @commands.is_owner()
    async def testerror(ctx: commands.Context, *args):
        raise DeliberateTestError(f"test error requested by {ctx.author} — everything is fine")
