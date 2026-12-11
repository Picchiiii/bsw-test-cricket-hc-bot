"""Command prefixes: one global prefix (config.toml `prefix`) plus an optional custom prefix per server.

The global prefix works everywhere, so the help pages (which show it) are always right. A server admin can
add a custom prefix with `+prefix <new>`; in that server both prefixes work, and so does mentioning the bot.
Custom prefixes are stored in the `guild_prefixes` table and cached in memory (`bot.prefixes`).
"""
import logging
import time

from discord.ext import commands

from core.config import config

logger = logging.getLogger(__name__)


def prefix_problem(text: str) -> str | None:
    """Why `text` can't be a prefix, or None if it is fine."""
    limit = config.max_prefix_length
    if not text:
        return "The prefix can't be empty."
    if len(text) > limit:
        return f"A prefix can be at most {limit} characters long."
    if any(c.isspace() for c in text):
        return "A prefix can't contain spaces."
    if any(c in text for c in "`\\*_~|<>@#"):
        return "A prefix can't contain any of these characters: ` \\ * _ ~ | < > @ #"
    return None


class Prefixes:
    def __init__(self, bot):
        self.bot = bot
        self.by_guild: dict[int, str] = {}

    async def load(self):
        try:
            rows = await self.bot.db.fetch("SELECT guild_id, prefix FROM guild_prefixes")
        except Exception:
            logger.exception("could not load the custom prefixes")
            return
        self.by_guild = {int(r["guild_id"]): r["prefix"] for r in rows if r.get("prefix")}
        if self.by_guild:
            logger.info("prefixes: %d server(s) have a custom prefix", len(self.by_guild))

    def custom(self, guild) -> str | None:
        return self.by_guild.get(guild.id) if guild is not None else None

    def for_guild(self, guild) -> list[str]:
        """Every prefix that works in this server, longest first (so "++" is tried before "+")."""
        out = [config.prefix]
        extra = self.custom(guild)
        if extra and extra not in out:
            out.append(extra)
        return sorted(out, key=len, reverse=True)

    async def set(self, guild, prefix: str, by=None):
        await self.bot.db.execute(
            "INSERT INTO guild_prefixes (guild_id, prefix, set_by, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET prefix = excluded.prefix, set_by = excluded.set_by, "
            "updated_at = excluded.updated_at",
            [str(guild.id), prefix, str(by.id) if by is not None else None, int(time.time())])
        self.by_guild[guild.id] = prefix

    async def reset(self, guild):
        await self.bot.db.execute("DELETE FROM guild_prefixes WHERE guild_id = ?", [str(guild.id)])
        self.by_guild.pop(guild.id, None)


def install(bot):
    bot.prefixes = Prefixes(bot)

    def get_prefix(bot_, message):
        return commands.when_mentioned_or(*bot_.prefixes.for_guild(message.guild))(bot_, message)

    bot.command_prefix = get_prefix
    return bot.prefixes
