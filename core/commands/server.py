"""Server settings for server admins: the server's own command prefix (`prefix`)."""
import logging

from discord.ext import commands

from core.backend.permissions import is_bot_owner
from core.backend.prefixes import prefix_problem
from core.config import config
from core.tournament.manager import is_admin
from core.ui import theme

logger = logging.getLogger(__name__)
P = config.prefix
RESET_WORDS = ("reset", "clear", "remove", "off", "default", "none")


def server_settings(bot: commands.Bot):

    @bot.command(name="prefix", aliases=["setprefix"],
                 help="Show this server's prefixes. Server admins: prefix <new> sets a custom one, prefix reset removes it.")
    @commands.guild_only()
    async def prefix(ctx: commands.Context, *args):
        store = ctx.bot.prefixes
        custom = store.custom(ctx.guild)
        if not args:
            lines = [f"Global prefix: `{P}` (works in every server)"]
            lines.append(f"This server's prefix: `{custom}`" if custom else "This server has no custom prefix.")
            lines.append(f"You can also mention the bot: {ctx.bot.user.mention} help")
            lines.append(f"\nServer admins: `{P}prefix <new>` sets a custom prefix, `{P}prefix reset` removes it.")
            await ctx.send(embed=theme.embed("⌨️ Prefixes", "\n".join(lines), theme.BLUE))
            return
        if not (is_admin(ctx.author) or await is_bot_owner(ctx.bot, ctx.author)):
            await ctx.send("Only a server admin (Administrator permission) can change this server's prefix.")
            return
        text = " ".join(args).strip()
        if text.lower() in RESET_WORDS:
            if not custom:
                await ctx.send(f"This server has no custom prefix. The global prefix is `{P}`.")
                return
            await store.reset(ctx.guild)
            logger.info("prefix: %s (%s) removed its custom prefix", ctx.guild.name, ctx.guild.id)
            await ctx.send(f"✅ Custom prefix removed. Use `{P}` here.")
            return
        problem = prefix_problem(text)
        if problem:
            await ctx.send(problem)
            return
        if text == P:
            if custom:
                await store.reset(ctx.guild)
            await ctx.send(f"`{P}` is the global prefix, which always works. This server has no custom prefix now.")
            return
        await store.set(ctx.guild, text, by=ctx.author)
        logger.info("prefix: %s (%s) set its prefix to %r", ctx.guild.name, ctx.guild.id, text)
        await ctx.send(embed=theme.embed("✅ Prefix set", (
            f"This server's prefix is now `{text}`. For example: `{text}help`.\n"
            f"The global prefix `{P}` still works here too."), theme.GREEN))
