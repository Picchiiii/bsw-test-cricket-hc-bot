"""Owner moderation: the user blacklist and maintenance mode.

* **Blacklist** (`+blacklist @user [reason]`): blocked users can't use any command, anywhere. Stored in the
  `user_blacklist` table; an in-memory copy makes the per-command check free. The bot owner can never be blocked.
* **Maintenance** (`+maintenance on [reason]` / `off`): no new lobbies (`create`) and no new matches (`start`) for
  anyone but the owner; matches already running carry on. Remembered across restarts in `bot_settings`.
"""
import json
import logging
import time

from discord.ext import commands

from core.config import config

logger = logging.getLogger(__name__)
MAINT_KEY = "bot.maintenance"


class UserBlacklisted(commands.CheckFailure):
    """Raised by the global check for a blacklisted user."""


def _now() -> int:
    return int(time.time())


class Moderation:
    def __init__(self, bot):
        self.bot = bot
        self.blocked: dict[str, dict] = {}
        self.maint: dict = {}
        self._told: dict[int, float] = {}

    # ---------------------------------------------------------------- storage
    async def load(self):
        try:
            rows = await self.bot.db.fetch("SELECT * FROM user_blacklist")
            self.blocked = {str(r["user_id"]): r for r in rows}
            row = await self.bot.db.fetchone("SELECT value FROM bot_settings WHERE key = ?", [MAINT_KEY])
            self.maint = json.loads(row["value"]) if row and row.get("value") else {}
        except Exception:
            logger.exception("could not load moderation state")

    # ---------------------------------------------------------------- blacklist
    def is_blocked(self, user_id) -> bool:
        return str(user_id) in self.blocked

    async def block(self, user, reason: str = "", by=None):
        await self.bot.db.execute(
            "INSERT INTO user_blacklist (user_id, name, reason, added_by, added_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET name = excluded.name, reason = excluded.reason, "
            "added_by = excluded.added_by, added_at = excluded.added_at",
            [str(user.id), getattr(user, "name", ""), reason or "", str(getattr(by, "id", by) or ""), _now()])
        await self.load()

    async def unblock(self, user_id) -> bool:
        res = await self.bot.db.execute("DELETE FROM user_blacklist WHERE user_id = ?", [str(user_id)])
        await self.load()
        return bool(res.get("affected")) if isinstance(res, dict) else True

    # ---------------------------------------------------------------- maintenance
    @property
    def active(self) -> bool:
        return bool(self.maint.get("on"))

    async def set_maintenance(self, on: bool, reason: str = "", by=None):
        self.maint = {"on": bool(on), "reason": reason or "", "since": _now(), "by": str(getattr(by, "id", "") or "")}
        await self.bot.db.execute(
            "INSERT INTO bot_settings (key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            [MAINT_KEY, json.dumps(self.maint), _now()])

    def blocked_text(self) -> str:
        reason = self.maint.get("reason") or ""
        return ("🛠️ **Maintenance** — the bot isn't starting new matches right now"
                + (f": {reason}" if reason else ".") + " Matches already in play carry on. Please try again later.")

    # ---------------------------------------------------------------- the global check
    def should_tell(self, user_id: int, every: float = 60.0) -> bool:
        now = time.time()
        if now - self._told.get(user_id, 0) < every:
            return False
        self._told[user_id] = now
        return True

    async def check(self, ctx) -> bool:
        if not self.blocked or not self.is_blocked(ctx.author.id):
            return True
        if await self.bot.is_owner(ctx.author):
            return True
        raise UserBlacklisted(str(ctx.author.id))


def install(bot) -> Moderation:
    mod = Moderation(bot)
    bot.maintenance = mod
    bot.moderation = mod
    bot.add_check(mod.check)
    return mod
