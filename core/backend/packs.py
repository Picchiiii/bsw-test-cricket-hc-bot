"""Command packs: the bot owner can switch groups of commands (or single commands, or features) off and on.

* A **pack** is one command module (`core/commands/<pack>.py`, registered in `core/load.py`): `economy`,
  `tournament`, `live` … `load()` records which commands each module added.
* A **feature** is something that isn't a whole command: `multiplayer` (creating multiplayer matches).
* A single **command** can be switched off by its name or any alias (`+disable lb`).

`+disable <pack|feature|command> [time] [reason]` switches off; `+enable …` (or `all`) switches back on;
`+packs` lists everything. A time such as `30m`, `2h` or `1d` switches it back on by itself.

Switched-off commands answer everyone except the bot owner with a short notice (once a minute per person).
Owner packs (`owner`, `admin`, `diagnostics`, `help`) can never be switched off, so the owner can't lock
themselves out. The state lives in `bot_settings` (key `bot.disabled`) and survives restarts.
"""
import json
import logging
import re
import time

from discord.ext import commands

logger = logging.getLogger(__name__)
STATE_KEY = "bot.disabled"

PACK_INFO = {
    "players": "Joining and leaving lobbies: join, leave, players, declare",
    "host": "Lobby set-up: create, mode, overs, days, teams, captains, settings, yeet",
    "match": "Playing: toss, start, pause, resume, score, scorecard, web, matchsheet",
    "economy": "Profiles, stats, leaderboards, coins and the shop",
    "tournament": "Tournaments: tour …, tm",
    "squad": "Substitutes, reps and CPU players",
    "live": "In-match info: np, mstats, timeline, commentary, squads, partnership …",
    "rankings": "Player rankings: rankings, trank, myrank",
    "server": "Server settings: prefix",
    "analysis": "Personal analysis: analysis",
    # owner packs: listed, but never switched off
    "owner": "Owner tools", "admin": "Owner tools", "diagnostics": "Owner tools", "help": "The help command",
}
LOCKED = {"owner", "admin", "diagnostics", "help"}
FEATURES = {
    "multiplayer": "Creating and starting multiplayer matches (create multi, mode multi)",
}
FEATURE_ALIASES = {"multi": "multiplayer", "mp": "multiplayer"}


class CommandDisabled(commands.CheckFailure):
    """Raised by the global check when the command (or its pack) is switched off."""

    def __init__(self, text: str):
        super().__init__(text)
        self.text = text


def parse_duration(word: str) -> int | None:
    """'30m' / '2h' / '1d' / '90s' -> seconds, else None."""
    m = re.fullmatch(r"(\d{1,5})([smhdw])", str(word or "").strip().lower())
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    return n * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[unit]


def human(seconds: int) -> str:
    seconds = max(0, int(seconds))
    for size, name in ((86400, "d"), (3600, "h"), (60, "m")):
        if seconds >= size:
            return f"{seconds // size}{name}" + (f" {seconds % size // 60}m" if name == "h" and seconds % size >= 60 else "")
    return f"{seconds}s"


class Packs:
    def __init__(self, bot):
        self.bot = bot
        self.pack_of: dict[str, str] = {}          # command name -> pack
        self.commands_in: dict[str, list[str]] = {}  # pack -> command names
        # {"packs": {name: entry}, "commands": {name: entry}, "features": {name: entry}}
        # entry = {"reason", "by", "since", "until"(0 = until switched on)}
        self.state: dict = {"packs": {}, "commands": {}, "features": {}}
        self._told: dict[tuple, float] = {}

    # ---------------------------------------------------------------- registry (core/load.py)
    def register(self, pack: str, names):
        names = sorted(set(names))
        self.commands_in[pack] = names
        for n in names:
            self.pack_of[n] = pack

    def resolve(self, word: str) -> tuple[str, str] | None:
        """A word -> ("pack", name) | ("feature", name) | ("command", name) | None."""
        w = str(word or "").strip().lower().lstrip("+")
        if w in self.commands_in or w in PACK_INFO:
            return ("pack", w)
        w2 = FEATURE_ALIASES.get(w, w)
        if w2 in FEATURES:
            return ("feature", w2)
        cmd = getattr(self.bot, "all_commands", {}).get(w)
        if cmd is not None:
            return ("command", cmd.name)
        return None

    def locked(self, kind: str, name: str) -> bool:
        if kind == "pack":
            return name in LOCKED
        if kind == "command":
            return self.pack_of.get(name) in LOCKED
        return False

    # ---------------------------------------------------------------- storage
    async def load(self):
        try:
            row = await self.bot.db.fetchone("SELECT value FROM bot_settings WHERE key = ?", [STATE_KEY])
            data = json.loads(row["value"]) if row and row.get("value") else {}
            self.state = {k: dict(data.get(k) or {}) for k in ("packs", "commands", "features")}
        except Exception:
            logger.exception("could not load the switched-off commands")

    async def save(self):
        await self.bot.db.execute(
            "INSERT INTO bot_settings (key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            [STATE_KEY, json.dumps(self.state), int(time.time())])

    # ---------------------------------------------------------------- switching
    def _bucket(self, kind: str) -> dict:
        return self.state.setdefault({"pack": "packs", "command": "commands", "feature": "features"}[kind], {})

    async def disable(self, kind: str, name: str, reason: str = "", by=None, seconds: int | None = None):
        now = int(time.time())
        self._bucket(kind)[name] = {"reason": reason or "", "by": str(getattr(by, "id", by) or ""), "since": now,
                                    "until": now + seconds if seconds else 0}
        await self.save()
        logger.info("switched off %s %s%s", kind, name, f" for {human(seconds)}" if seconds else "")

    async def enable(self, kind: str, name: str) -> bool:
        gone = self._bucket(kind).pop(name, None) is not None
        if gone:
            await self.save()
            logger.info("switched on %s %s", kind, name)
        return gone

    async def enable_all(self) -> int:
        n = sum(len(v) for v in self.state.values())
        self.state = {"packs": {}, "commands": {}, "features": {}}
        await self.save()
        return n

    def entry(self, kind: str, name: str) -> dict | None:
        """The switch-off entry if it is off right now (an entry whose time ran out counts as on)."""
        e = self._bucket(kind).get(name)
        if e is None:
            return None
        if e.get("until") and time.time() >= e["until"]:
            return None
        return e

    def expire(self) -> list[str]:
        """Drop entries whose time ran out (they are already treated as on). Returns what was dropped."""
        dropped = []
        now = time.time()
        for bucket in self.state.values():
            for name, e in list(bucket.items()):
                if e.get("until") and now >= e["until"]:
                    bucket.pop(name)
                    dropped.append(name)
        return dropped

    def feature_off(self, name: str) -> bool:
        return self.entry("feature", name) is not None

    def why_off(self, command_name: str) -> str | None:
        """The notice for a switched-off command, or None if it can be used."""
        pack = self.pack_of.get(command_name)
        if pack in LOCKED:
            return None
        e = self.entry("command", command_name)
        what = None
        if e is not None:
            what = "This command is"
        elif pack is not None:
            e = self.entry("pack", pack)
            if e is not None:
                what = f"The **{pack}** commands are"
        if what is None:
            return None
        text = f"🛠️ {what} switched off for now"
        if e.get("reason"):
            text += f": {e['reason']}"
        if e.get("until"):
            text += f". Back <t:{int(e['until'])}:R>"
        return text + "."

    def off_list(self) -> list[tuple[str, str, dict]]:
        out = []
        for kind, bucket in (("pack", "packs"), ("feature", "features"), ("command", "commands")):
            for name in sorted(self.state.get(bucket, {})):
                e = self.entry(kind, name)
                if e is not None:
                    out.append((kind, name, e))
        return out

    # ---------------------------------------------------------------- the global check
    async def check(self, ctx) -> bool:
        cmd = getattr(ctx, "command", None)
        if cmd is None or not any(self.state.values()):
            return True
        text = self.why_off(cmd.name)
        if text is None:
            return True
        if await self.bot.is_owner(ctx.author):
            return True
        raise CommandDisabled(text)

    def should_tell(self, user_id: int, name: str, every: float = 60.0) -> bool:
        key = (user_id, name)
        now = time.time()
        if now - self._told.get(key, 0) < every:
            return False
        self._told[key] = now
        return True


def install(bot) -> Packs:
    packs = Packs(bot)
    bot.packs = packs
    bot.add_check(packs.check)
    return packs
