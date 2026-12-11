import discord
from discord.ext import commands
import logging

from core.backend.access import GuildNotAllowed
from core.backend.moderation import UserBlacklisted
from core.backend.packs import CommandDisabled
from core.config import config
from core.ui import theme

logger = logging.getLogger(__name__)


def error_handler(bot: commands.Bot):
    # error reports (webhook + website owner console) come from core/backend/telemetry.py

    @bot.event
    async def on_command_error(ctx: commands.Context, error: commands.CommandError):  # FIX: no stray `self`
        error = getattr(error, "original", error) if isinstance(error, commands.CommandInvokeError) else error
        p = config.prefix
        if isinstance(error, commands.CommandNotFound):
            return   # stay quiet: people type the prefix in normal chat
        if isinstance(error, commands.MissingRequiredArgument):
            usage = f"{p}{ctx.command.qualified_name} {ctx.command.signature}" if ctx.command else ""
            await ctx.send(f"Missing required argument: **{error.param.name}**\nUsage: `{usage}`")
        elif isinstance(error, (commands.MemberNotFound, commands.UserNotFound)):
            await ctx.send("I couldn't find that member. Mention them or use their ID.")
        elif isinstance(error, commands.BadArgument):
            await ctx.send(f"Bad argument: {error}")
        elif isinstance(error, commands.NoPrivateMessage):
            await ctx.send("That command only works in a server channel.")
        elif isinstance(error, GuildNotAllowed):
            access = getattr(ctx.bot, "access", None)
            if access is not None and access.should_tell(ctx.channel.id):
                try:
                    await ctx.send(access.denied_text(ctx.guild))
                except discord.HTTPException:
                    pass
        elif isinstance(error, UserBlacklisted):
            mod = getattr(ctx.bot, "moderation", None)
            if mod is not None and mod.should_tell(ctx.author.id):
                try:
                    await ctx.send(f"🚫 {ctx.author.mention}, you have been blocked from using **{config.bot_name}**.")
                except discord.HTTPException:
                    pass
        elif isinstance(error, CommandDisabled):
            packs = getattr(ctx.bot, "packs", None)
            if packs is None or packs.should_tell(ctx.author.id, getattr(ctx.command, "name", "")):
                try:
                    await ctx.send(error.text)
                except discord.HTTPException:
                    pass
        elif isinstance(error, commands.NotOwner):
            await ctx.send("Only the bot owner can use that command.")
        elif isinstance(error, commands.CommandOnCooldown):
            await ctx.send(f"Slow down! Try again in {error.retry_after:.0f}s.")
        elif isinstance(error, commands.CheckFailure):
            await ctx.send("You do not have permission to use this command.")
        else:
            embed = discord.Embed(
                title="Error",
                description="An unexpected error occurred. The developers have been notified.",
                color=discord.Color.red()
            )
            error_id = await bot.telemetry.report(error, where=f"command {ctx.command}", ctx=ctx)
            if error_id:
                embed.set_footer(text=f"Error #{error_id}")
            try:
                await ctx.send(embed=embed)
            except discord.HTTPException:
                pass
