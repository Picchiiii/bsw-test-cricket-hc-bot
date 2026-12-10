"""Logging, error reports, server join/leave notices and the bot's status for the website.

* `setup_logging()` (called by main.py): the terminal format, mutes chatty libraries (httpx prints a line for
  every database request) and keeps every log line in memory for the owner console.
* `Telemetry` (bot.telemetry, installed by core/init.py):
    - `report(error, where, ctx=None, mi=None, **extra)` — a full error report: the ERROR_WEBHOOK_URL post
      (embed + a .txt file with the traceback and context) and a row in `bot_errors` (website owner console).
      Errors that are only logged (logger.exception anywhere, view callbacks, background tasks) are reported
      too, a moment later, unless code already reported them itself.
    - server join / leave → GUILD_WEBHOOK_URL; bot start / shutdown → STATUS_WEBHOOK_URL.
    - a loop that writes `bot.status` (website status page), uptime buckets (`bot_uptime`) and flushes log
      lines to `bot_logs`.
  Nothing here may ever raise into the code that called it: reporting must not cause a second error.

Webhook URLs are secrets and live in .env. The switches live in config.toml ([logging] and [webhooks]).
"""
import asyncio
import collections
import datetime as dt
import io
import json
import logging
import os
import platform
import sys
import time
import traceback

import discord

from core.config import config

logger = logging.getLogger(__name__)
activity_log = logging.getLogger("bsw.activity")

LEVELS = {"DEBUG": logging.DEBUG, "INFO": logging.INFO, "WARNING": logging.WARNING, "ERROR": logging.ERROR,
          "CRITICAL": logging.CRITICAL}
FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
_TELEMETRY = None          # the live Telemetry (log records that carry an error are forwarded to it)


def _level(name, default=logging.INFO) -> int:
    return LEVELS.get(str(name or "").upper(), default)


# ───────────────────────────────────────────────────────────── logging
class ConsoleFilter(logging.Filter):
    """Hides records logged with extra={"console": False} (command activity: owner console only)."""

    def filter(self, record):
        return getattr(record, "console", True) is not False


class LogBuffer(logging.Handler):
    """Keeps recent log lines in memory and queues them for the `bot_logs` table."""

    def __init__(self, keep: int = 3000):
        super().__init__(level=_level(config.log.get("store_level")))
        self.recent = collections.deque(maxlen=max(100, int(keep)))
        self.pending = collections.deque(maxlen=2000)

    def emit(self, record):
        try:
            detail = ""
            if record.exc_info and record.exc_info[1] is not None:
                detail = "".join(traceback.format_exception(*record.exc_info))[-8000:]
            entry = {"ts": round(record.created, 3), "level": record.levelname, "source": record.name[:80],
                     "message": record.getMessage()[:2000], "detail": detail}
            self.recent.append(entry)
            self.pending.append(entry)
            t = _TELEMETRY
            if t is not None and record.levelno >= logging.ERROR and record.name != __name__:
                t.from_log(record)
        except Exception:      # a broken log line must never break the bot
            pass


BUFFER = LogBuffer(config.log.get("keep_log_lines", 3000))


def setup_logging():
    """Terminal output + the in-memory buffer. Safe to call more than once."""
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    for h in list(root.handlers):
        if getattr(h, "_bsw", False):
            root.removeHandler(h)
    console = logging.StreamHandler(sys.stderr)
    console.setLevel(_level(config.log.get("console_level")))
    console.setFormatter(logging.Formatter(FORMAT))
    console.addFilter(ConsoleFilter())
    console._bsw = True
    BUFFER._bsw = True
    root.addHandler(console)
    root.addHandler(BUFFER)
    quiet_loggers()


def quiet_loggers():
    """Libraries in [logging] quiet_loggers only show warnings and errors (no 'HTTP Request: POST …' lines)."""
    for name in config.log.get("quiet_loggers") or []:
        logging.getLogger(str(name)).setLevel(logging.WARNING)
    # discord.py's own DEBUG chatter is never useful in the terminal
    logging.getLogger("discord").setLevel(max(logging.INFO, logging.getLogger("discord").level))


# ───────────────────────────────────────────────────────────── helpers
def now() -> int:
    return int(time.time())


def human_duration(seconds: float) -> str:
    seconds = int(max(0, seconds))
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    if d:
        return f"{d}d {h}h {m}m"
    if h:
        return f"{h}h {m}m"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"


def memory_mb():
    """Resident memory of this process in MB, or None if the platform doesn't tell us."""
    try:
        import psutil  # optional
        return round(psutil.Process().memory_info().rss / 1048576, 1)
    except Exception:
        pass
    try:
        import resource  # unix
        kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(kb / 1024 / (1024 if sys.platform == "darwin" else 1), 1)
    except Exception:
        pass
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                            ("PeakPagefileUsage", ctypes.c_size_t)]
            c = Counters()
            c.cb = ctypes.sizeof(Counters)
            ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(c), c.cb)
            return round(c.WorkingSetSize / 1048576, 1)
        except Exception:
            pass
    return None


def error_signature(error: BaseException, where: str = "") -> str:
    """Same exception type at the same line = the same error (used to count repeats instead of re-posting)."""
    tb = traceback.extract_tb(error.__traceback__) if error.__traceback__ else []
    frame = next((f for f in reversed(tb) if "site-packages" not in f.filename), tb[-1] if tb else None)
    spot = f"{os.path.basename(frame.filename)}:{frame.lineno}" if frame else (where or "?")[:60]
    return f"{type(error).__name__}@{spot}"[:200]


def match_snapshot(mi) -> dict:
    """The parts of a match that help to understand an error (no DMs or hidden picks)."""
    if mi is None:
        return {}
    out = {}
    for key in ("match_id", "phase", "innings", "crr_day", "paused", "pause_reason", "game_started", "score",
                "wickets", "overs", "balls_this_over", "batting_turn", "total_overs", "days"):
        value = getattr(mi, key, None)
        if value is not None and not callable(value):
            out[key] = value if isinstance(value, (int, float, str, bool)) else str(value)
    try:
        out["team_a"] = mi.team_name("A")
        out["team_b"] = mi.team_name("B")
    except Exception:
        pass
    try:
        out["players"] = len(mi.players)
    except Exception:
        pass
    try:
        from core.backend.persistence import summary_line
        if mi.game_started:
            out["situation"] = summary_line(mi)
    except Exception:
        pass
    if getattr(mi, "tournament", None):
        t = mi.tournament
        out["tournament"] = t.get("id") if isinstance(t, dict) else str(t)
    host = getattr(mi, "host", None)
    if host is not None:
        out["host"] = f"{getattr(host, 'name', '?')} ({getattr(host, 'id', '?')})"
    return out


def _jsonable(value):
    try:
        json.dumps(value)
        return value
    except Exception:
        return str(value)


# ───────────────────────────────────────────────────────────── telemetry
class Telemetry:
    def __init__(self, bot):
        self.bot = bot
        self.started_at = time.time()
        self.urls = {
            "errors": os.getenv("ERROR_WEBHOOK_URL", "").strip().strip('"'),
            "guilds": os.getenv("GUILD_WEBHOOK_URL", "").strip().strip('"'),
            "status": os.getenv("STATUS_WEBHOOK_URL", "").strip().strip('"'),
        }
        self.sent = collections.deque(maxlen=50)        # (kind, payload) of recent webhook posts (tests, +webhooks)
        self.failures = 0
        self.last_failure = ""
        self.errors_seen = 0
        self.last_error_at = 0
        self.commands_run = 0
        self._session = None
        self._loop = None
        self._reported: dict[int, float] = {}          # id(exception) -> time it was reported
        self._recent: dict[str, dict] = {}             # signature -> {"at", "id", "count"}
        self._tasks: list[asyncio.Task] = []
        self._last_prune = 0
        self._announced = False

    # ------------------------------------------------------------------ webhooks
    def enabled(self, kind: str) -> bool:
        return bool(self.urls.get(kind)) and bool(config.webhooks.get(kind, True))

    async def post(self, kind: str, *, content=None, embed=None, file_name=None, file_text=None) -> bool:
        """Send to the webhook of `kind` (errors | guilds | status). Returns True if it was sent."""
        if not self.enabled(kind):
            return False
        payload = {"content": content, "embed": embed, "file": file_name}
        self.sent.append((kind, payload))
        try:
            session = None
            try:
                import aiohttp  # ships with discord.py
                if self._session is None or self._session.closed:
                    self._session = aiohttp.ClientSession()
                session = self._session
            except Exception:
                session = None
            hook = discord.Webhook.from_url(self.urls[kind], session=session)
            kwargs = {"username": f"{config.bot_name} • {kind}"}
            if content:
                kwargs["content"] = content[:2000]
                kwargs["allowed_mentions"] = discord.AllowedMentions(users=True, roles=False, everyone=False)
            if embed is not None:
                kwargs["embed"] = embed
            if file_text:
                kwargs["file"] = discord.File(io.BytesIO(file_text.encode("utf-8", "replace")), filename=file_name or "details.txt")
            avatar = getattr(getattr(self.bot, "user", None), "display_avatar", None)
            if avatar is not None and getattr(avatar, "url", None):
                kwargs["avatar_url"] = avatar.url
            await hook.send(**kwargs)
            return True
        except Exception as e:
            self.failures += 1
            self.last_failure = f"{type(e).__name__}: {e}"[:300]
            logger.warning("could not post to the %s webhook: %s", kind, self.last_failure)
            return False

    async def close(self):
        for task in self._tasks:
            task.cancel()
        self._tasks.clear()
        try:
            await self.flush_logs()
        except Exception:
            pass
        if self._session is not None and not self._session.closed:
            await self._session.close()

    # ------------------------------------------------------------------ context
    def bot_context(self) -> dict:
        bot = self.bot
        matches = list(getattr(bot, "active_matches", {}).values())
        return {
            "version": self.version(),
            "uptime": human_duration(time.time() - self.started_at),
            "servers": len(getattr(bot, "guilds", []) or []),
            "active_matches": sum(1 for m in matches if getattr(m, "game_started", False)),
            "lobbies": sum(1 for m in matches if not getattr(m, "game_started", False)),
            "latency_ms": self.latency_ms(),
            "python": platform.python_version(),
            "discord.py": getattr(discord, "__version__", "?"),
            "host": platform.node()[:40],
            "os": f"{platform.system()} {platform.release()}",
            "pid": os.getpid(),
        }

    @staticmethod
    def version() -> str:
        try:
            from core.version import __version__
            return __version__
        except Exception:
            return "?"

    def latency_ms(self):
        lat = getattr(self.bot, "latency", None)
        try:
            if lat is None or lat != lat or lat == float("inf"):
                return None
            return round(lat * 1000)
        except Exception:
            return None

    def build_context(self, where: str, ctx=None, mi=None, extra: dict | None = None) -> dict:
        c = {"where": where}
        if ctx is not None:
            cmd = getattr(ctx, "command", None)
            msg = getattr(ctx, "message", None)
            author = getattr(ctx, "author", None)
            guild = getattr(ctx, "guild", None)
            channel = getattr(ctx, "channel", None)
            c["command"] = getattr(cmd, "qualified_name", None) or str(cmd or "")
            c["invoked_with"] = getattr(ctx, "invoked_with", None)
            c["message"] = (getattr(msg, "content", "") or "")[:1500]
            c["jump_url"] = getattr(msg, "jump_url", None)
            if author is not None:
                c["user"] = f"{getattr(author, 'name', '?')} ({getattr(author, 'id', '?')})"
                c["user_id"] = str(getattr(author, "id", ""))
            if guild is not None:
                c["server"] = f"{getattr(guild, 'name', '?')} ({getattr(guild, 'id', '?')})"
                c["server_id"] = str(getattr(guild, "id", ""))
            if channel is not None:
                c["channel"] = f"#{getattr(channel, 'name', 'DM')} ({getattr(channel, 'id', '?')})"
                c["channel_id"] = str(getattr(channel, "id", ""))
                if mi is None:
                    mi = getattr(self.bot, "active_matches", {}).get(getattr(channel, "id", None))
        if mi is not None:
            c["match"] = match_snapshot(mi)
            if "channel" not in c and getattr(mi, "channel", None) is not None:
                ch = mi.channel
                c["channel"] = f"#{getattr(ch, 'name', '?')} ({getattr(ch, 'id', '?')})"
                g = getattr(ch, "guild", None)
                if g is not None:
                    c["server"] = f"{getattr(g, 'name', '?')} ({getattr(g, 'id', '?')})"
        for k, v in (extra or {}).items():
            c[k] = _jsonable(v)
        c["bot"] = self.bot_context()
        return c

    # ------------------------------------------------------------------ errors
    async def report(self, error: BaseException, where: str = "", ctx=None, mi=None, **extra) -> int | None:
        """Record and post an error with everything that helps to fix it. Returns the error id (or None)."""
        try:
            return await self._report(error, where, ctx, mi, extra)
        except Exception as e:  # never let reporting crash anything
            logger.warning("could not report an error: %r", e)
            return None

    async def _report(self, error, where, ctx, mi, extra):
        self._reported[id(error)] = time.time()
        if len(self._reported) > 500:
            cutoff = time.time() - 120
            self._reported = {k: v for k, v in self._reported.items() if v > cutoff}
        self.errors_seen += 1
        self.last_error_at = now()
        tb = "".join(traceback.format_exception(type(error), error, error.__traceback__))
        sig = error_signature(error, where)
        context = self.build_context(where, ctx, mi, extra)
        logger.error("error in %s: %s: %s", where or "?", type(error).__name__, error, extra={"console": True})

        repeat = float(config.webhooks.get("error_repeat_seconds", 300) or 0)
        seen = self._recent.get(sig)
        if seen and time.time() - seen["at"] < repeat:
            seen["count"] += 1
            await self._db_bump(seen.get("id"))
            return seen.get("id")

        error_id = await self._db_insert(sig, error, where, tb, context)
        self._recent[sig] = {"at": time.time(), "id": error_id, "count": 1}
        if len(self._recent) > 300:
            self._recent = dict(list(self._recent.items())[-200:])
        if self.enabled("errors"):
            embed = self.error_embed(error, where, tb, context, error_id, (seen or {}).get("count", 0))
            text = self.error_file(error, where, tb, context, error_id)
            ping = ""
            if config.webhooks.get("ping_owner_on_error"):
                owners = list(getattr(self.bot, "owner_ids", None) or [])
                ping = " ".join(f"<@{o}>" for o in owners[:3])
            await self.post("errors", content=ping or None, embed=embed,
                            file_name=f"error-{error_id or 'x'}.txt", file_text=text)
        return error_id

    def error_embed(self, error, where, tb, c, error_id, repeats_before=0) -> discord.Embed:
        title = f"⚠️ {type(error).__name__}: {error}"[:250]
        lines = [f"**Where:** {where or '?'}"]
        if c.get("command"):
            lines.append(f"**Command:** `{config.prefix}{c.get('invoked_with') or c['command']}`")
        if c.get("message"):
            lines.append(f"**Message:** `{c['message'][:300]}`")
        if repeats_before:
            lines.append(f"-# Also happened {repeats_before} more time(s) in the last few minutes.")
        e = discord.Embed(title=title, description="\n".join(lines)[:3900], color=0xC0392B,
                          timestamp=dt.datetime.now(dt.timezone.utc))
        if c.get("user"):
            e.add_field(name="User", value=f"{c['user']}" + (f"\n<@{c['user_id']}>" if c.get("user_id") else ""), inline=True)
        if c.get("server"):
            e.add_field(name="Server", value=c["server"][:1000], inline=True)
        if c.get("channel"):
            link = f"\n[Jump to message]({c['jump_url']})" if c.get("jump_url") else ""
            e.add_field(name="Channel", value=(c["channel"] + link)[:1000], inline=True)
        m = c.get("match") or {}
        if m:
            parts = [f"`{m.get('match_id', '?')}` • {m.get('phase', '?')}"]
            if m.get("situation"):
                parts.append(m["situation"])
            if m.get("team_a"):
                parts.append(f"{m.get('team_a')} v {m.get('team_b')} • {m.get('players', '?')} players")
            if m.get("tournament"):
                parts.append(f"Tournament `{m['tournament']}`")
            e.add_field(name="Match", value="\n".join(parts)[:1000], inline=False)
        b = c.get("bot") or {}
        e.add_field(name="Bot", value=(f"v{b.get('version')} • up {b.get('uptime')} • {b.get('servers')} servers • "
                                       f"{b.get('active_matches')} matches • {b.get('latency_ms')} ms\n"
                                       f"{b.get('host')} • Python {b.get('python')} • discord.py {b.get('discord.py')}")[:1000],
                    inline=False)
        e.add_field(name="Traceback (end)", value=f"```py\n{tb[-900:]}\n```", inline=False)
        e.set_footer(text=f"Error #{error_id} • full details in the file and on the website owner console"
                     if error_id else "full details in the attached file")
        return e

    @staticmethod
    def error_file(error, where, tb, c, error_id) -> str:
        return (f"Error #{error_id}  {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}\n"
                f"{type(error).__name__}: {error}\nWhere: {where}\n\n"
                f"──── Traceback ────\n{tb}\n"
                f"──── Context ────\n{json.dumps(c, indent=2, default=str)}\n")

    async def _db_insert(self, sig, error, where, tb, context) -> int | None:
        db = getattr(self.bot, "db", None)
        if db is None:
            return None
        try:
            res = await db.execute(
                "INSERT INTO bot_errors (signature, kind, message, where_, traceback, context, count, first_seen, last_seen) "
                "VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)",
                [sig, type(error).__name__, str(error)[:1000], (where or "")[:300], tb[-20000:],
                 json.dumps(context, default=str)[:20000], now(), now()])
            return res.get("last_id")
        except Exception as e:
            logger.warning("could not save an error report: %r", e)
            return None

    async def _db_bump(self, error_id):
        if not error_id:
            return
        try:
            await self.bot.db.execute("UPDATE bot_errors SET count = count + 1, last_seen = ?, resolved = 0 WHERE id = ?",
                                      [now(), error_id])
        except Exception:
            pass

    def from_log(self, record):
        """An ERROR log line: report it a moment later unless the code reports it itself (with more context)."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        exc = record.exc_info[1] if record.exc_info else None
        where = f"{record.name}: {record.getMessage()}"[:300]

        def schedule():
            task = asyncio.ensure_future(self._report_later(exc, where, record))
            task.add_done_callback(lambda t: t.exception() if not t.cancelled() else None)
        try:
            loop.call_soon_threadsafe(schedule)
        except Exception:
            pass

    async def _report_later(self, exc, where, record):
        await asyncio.sleep(1.5)
        if exc is not None:
            if id(exc) in self._reported:
                return
            await self.report(exc, where=where, source="log")
        else:
            # an error message without an exception: still worth seeing
            err = RuntimeError(record.getMessage()[:500])
            await self.report(err, where=f"{record.name} (logged error)", source="log",
                              location=f"{record.pathname}:{record.lineno}")

    # ------------------------------------------------------------------ server join / leave
    def guild_embed(self, guild, joined: bool) -> discord.Embed:
        access = getattr(self.bot, "access", None)
        state = access.state(guild.id) if access is not None and access.enabled else "whitelist off"
        e = discord.Embed(title=("➕ Joined a server" if joined else "➖ Left a server"),
                          description=f"**{getattr(guild, 'name', '?')}**",
                          color=0x2E8B57 if joined else 0xB03A2E, timestamp=dt.datetime.now(dt.timezone.utc))
        e.add_field(name="Server ID", value=f"`{guild.id}`", inline=True)
        owner_id = getattr(guild, "owner_id", None)
        if owner_id:
            e.add_field(name="Owner", value=f"<@{owner_id}>\n`{owner_id}`", inline=True)
        e.add_field(name="Members", value=str(getattr(guild, "member_count", "?")), inline=True)
        created = getattr(guild, "created_at", None)
        if created is not None:
            e.add_field(name="Created", value=f"<t:{int(created.timestamp())}:R>", inline=True)
        e.add_field(name="Whitelist", value=state, inline=True)
        e.add_field(name="Now in", value=f"{len(getattr(self.bot, 'guilds', []) or [])} servers", inline=True)
        if not joined:
            me = getattr(guild, "me", None)
            joined_at = getattr(me, "joined_at", None) if me is not None else None
            if joined_at is not None:
                e.add_field(name="Was there for", value=human_duration(time.time() - joined_at.timestamp()), inline=True)
        icon = getattr(guild, "icon", None)
        if icon is not None and getattr(icon, "url", None):
            e.set_thumbnail(url=icon.url)
        return e

    async def on_guild(self, guild, joined: bool):
        verb = "joined" if joined else "left"
        logger.info("%s server %s (%s), %s members — now in %d servers", verb, getattr(guild, "name", "?"),
                    guild.id, getattr(guild, "member_count", "?"), len(getattr(self.bot, "guilds", []) or []))
        await self.event("guild_join" if joined else "guild_leave",
                         {"id": str(guild.id), "name": getattr(guild, "name", ""), "members": getattr(guild, "member_count", None)})
        await self.post("guilds", embed=self.guild_embed(guild, joined))

    # ------------------------------------------------------------------ start / stop
    async def event(self, kind: str, detail: dict | None = None):
        try:
            await self.bot.db.execute("INSERT INTO bot_events (ts, kind, detail) VALUES (?, ?, ?)",
                                      [now(), kind, json.dumps(detail or {}, default=str)[:4000]])
        except Exception:
            pass

    async def announce_ready(self, restored: int = 0):
        if self._announced:
            await self.event("reconnect", {})
            return
        self._announced = True
        b = self.bot_context()
        await self.event("start", {"version": b["version"], "servers": b["servers"], "restored": restored})
        e = discord.Embed(title="🟢 Bot online", color=0x2E8B57, timestamp=dt.datetime.now(dt.timezone.utc),
                          description=f"**{config.bot_name}** v{b['version']} started on `{b['host']}`.")
        e.add_field(name="Servers", value=str(b["servers"]), inline=True)
        e.add_field(name="Matches restored", value=str(restored), inline=True)
        e.add_field(name="Latency", value=f"{b['latency_ms']} ms", inline=True)
        e.add_field(name="Runtime", value=f"Python {b['python']} • discord.py {b['discord.py']} • {b['os']}", inline=False)
        await self.post("status", embed=e)

    async def announce_shutdown(self):
        b = self.bot_context()
        await self.event("stop", {"uptime": b["uptime"]})
        e = discord.Embed(title="🔴 Bot shutting down", color=0xB03A2E, timestamp=dt.datetime.now(dt.timezone.utc),
                          description=f"Up for {b['uptime']}. {b['active_matches']} match(es) were saved to continue later.")
        await self.post("status", embed=e)

    # ------------------------------------------------------------------ status (website)
    async def collect_status(self) -> dict:
        bot = self.bot
        db = bot.db
        t0 = time.perf_counter()
        db_ok = True
        try:
            await db.fetchone("SELECT 1 AS ok")
        except Exception:
            db_ok = False
        db_ms = round((time.perf_counter() - t0) * 1000)
        matches = list(getattr(bot, "active_matches", {}).values())
        live = [m for m in matches if getattr(m, "game_started", False)]
        crashed = [m for m in live if getattr(m, "paused", False) and getattr(m, "pause_reason", "") == "error"]
        queue, oldest, tours, errors_hour, errors_day = 0, 0, 0, 0, 0
        try:
            row = await db.fetchone("SELECT COUNT(*) AS n, MIN(created_at) AS oldest FROM web_tasks WHERE status = 'pending'")
            queue = row["n"] or 0
            oldest = now() - row["oldest"] if row["oldest"] else 0
            row = await db.fetchone("SELECT COUNT(*) AS n FROM tournaments WHERE status IN ('registration', 'ongoing')")
            tours = row["n"] or 0
            row = await db.fetchone("SELECT COALESCE(SUM(CASE WHEN last_seen > ? THEN 1 ELSE 0 END), 0) AS h, "
                                    "COUNT(*) AS d FROM bot_errors WHERE last_seen > ?", [now() - 3600, now() - 86400])
            errors_hour, errors_day = row["h"] or 0, row["d"] or 0
        except Exception:
            pass
        latency = self.latency_ms()
        mgr = getattr(bot, "tournaments", None)
        loops = [t for t in getattr(mgr, "_tasks", []) if not t.done()]
        poll = float(config.tournament.get("web_poll_seconds") or 0)
        maint = getattr(bot, "maintenance", None)
        maint_on = bool(maint is not None and maint.active)

        def sysrow(key, name, status, detail):
            return {"key": key, "name": name, "status": status, "detail": detail}

        systems = [
            sysrow("gateway", "Discord connection",
                   "down" if latency is None else ("degraded" if latency > 1000 else "ok"),
                   "not connected" if latency is None else f"{latency} ms heartbeat"),
            sysrow("database", "Database", "ok" if db_ok and db_ms < 1500 else ("degraded" if db_ok else "down"),
                   f"{db_ms} ms" if db_ok else "not answering"),
            sysrow("matches", "Match engine", "degraded" if crashed else ("maintenance" if maint_on else "ok"),
                   f"{len(live)} live, {len(matches) - len(live)} lobbies"
                   + (f", {len(crashed)} paused by an error" if crashed else "")
                   + (" • maintenance: no new matches" if maint_on else "")),
            sysrow("web_actions", "Website actions",
                   "off" if poll <= 0 else ("degraded" if queue and oldest > 60 else "ok"),
                   "turned off" if poll <= 0 else (f"{queue} waiting" + (f", oldest {oldest}s" if queue else ""))),
            sysrow("scheduler", "Tournament scheduler",
                   "ok" if loops or not (poll > 0 or config.tournament.get("housekeeping_seconds")) else "down",
                   f"{tours} tournament(s) running"),
            sysrow("errors", "Error rate", "degraded" if errors_hour >= 5 else "ok",
                   f"{errors_hour} in the last hour, {errors_day} in 24 h"),
        ]
        b = self.bot_context()
        return {
            "version": b["version"], "started_at": int(self.started_at), "updated_at": now(),
            "interval": int(config.log.get("status_seconds", 60) or 60),
            "latency_ms": latency, "db_ms": db_ms, "guilds": b["servers"],
            "members": sum(getattr(g, "member_count", 0) or 0 for g in getattr(bot, "guilds", []) or []),
            "matches_live": len(live), "lobbies": len(matches) - len(live), "tournaments_running": tours,
            "web_queue": queue, "web_oldest": oldest, "errors_hour": errors_hour, "errors_day": errors_day,
            "last_error_at": self.last_error_at, "commands_run": self.commands_run, "maintenance": maint_on,
            "python": b["python"], "discord": b["discord.py"], "host": b["host"], "os": b["os"], "pid": b["pid"],
            "memory_mb": memory_mb(), "webhooks": {k: bool(v) for k, v in self.urls.items()},
            "webhook_failures": self.failures, "systems": systems,
        }

    async def write_status(self):
        status = await self.collect_status()
        ts = now()
        interval = status["interval"]
        hour = ts // 3600
        await self.bot.db.batch([
            ("INSERT INTO bot_settings (key, value, updated_at) VALUES ('bot.status', ?, ?) "
             "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
             [json.dumps(status, default=str), ts]),
            ("INSERT INTO bot_settings (key, value, updated_at) VALUES ('bot.heartbeat', ?, ?) "
             "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at", [str(ts), ts]),
            ("INSERT INTO bot_uptime (hour, beats, expected) VALUES (?, 1, ?) "
             "ON CONFLICT(hour) DO UPDATE SET beats = bot_uptime.beats + 1, expected = excluded.expected",
             [hour, max(1, 3600 // max(1, interval))]),
        ])
        return status

    async def flush_logs(self) -> int:
        """Write queued log lines to bot_logs (oldest first). Returns how many were written."""
        rows = []
        while BUFFER.pending and len(rows) < 400:
            rows.append(BUFFER.pending.popleft())
        if not rows:
            return 0
        db = self.bot.db
        try:
            for i in range(0, len(rows), 100):
                part = rows[i:i + 100]
                sql = ("INSERT INTO bot_logs (ts, level, source, message, detail) VALUES "
                       + ", ".join(["(?, ?, ?, ?, ?)"] * len(part)))
                args = []
                for r in part:
                    args += [r["ts"], r["level"], r["source"], r["message"], r["detail"]]
                await db.execute(sql, args)
        except Exception as e:
            # put them back for the next try (the deque drops the oldest if it overflows)
            for r in reversed(rows):
                BUFFER.pending.appendleft(r)
            raise e
        if time.time() - self._last_prune > 300:
            self._last_prune = time.time()
            await self.prune()
        return len(rows)

    async def prune(self):
        db = self.bot.db
        keep_logs = int(config.log.get("keep_log_lines", 3000) or 3000)
        keep_err = int(config.log.get("keep_errors", 500) or 500)
        try:
            await db.execute("DELETE FROM bot_logs WHERE id <= (SELECT MAX(id) FROM bot_logs) - ?", [keep_logs])
            await db.execute("DELETE FROM bot_errors WHERE id <= (SELECT MAX(id) FROM bot_errors) - ?", [keep_err])
            await db.execute("DELETE FROM bot_events WHERE id <= (SELECT MAX(id) FROM bot_events) - 1000")
            await db.execute("DELETE FROM bot_uptime WHERE hour < ?", [now() // 3600 - 24 * 90])
        except Exception as e:
            logger.warning("could not prune logs: %r", e)

    def start(self):
        """Background loops: status every [logging] status_seconds, logs every 10 s."""
        if self._tasks:
            return
        status_every = float(config.log.get("status_seconds", 60) or 60)

        async def loop(fn, every, name):
            while not self.bot.is_closed():
                try:
                    await fn()
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    logger.warning("%s loop: %r", name, e)
                await asyncio.sleep(every)

        self._tasks.append(asyncio.create_task(loop(self.write_status, status_every, "status")))
        self._tasks.append(asyncio.create_task(loop(self.flush_logs, 10, "log flush")))


def install(bot) -> Telemetry:
    """bot.telemetry, bot.report_error (old name, same function), error hooks and join/leave notices."""
    global _TELEMETRY
    # the log buffer must see every record even when main.py's setup_logging() didn't run (tests, embedding)
    root = logging.getLogger()
    if BUFFER not in root.handlers:
        BUFFER._bsw = True
        root.addHandler(BUFFER)
    store_level = _level(config.log.get("store_level"))
    if root.level == logging.NOTSET or root.level > store_level:
        root.setLevel(store_level)
    quiet_loggers()
    t = Telemetry(bot)
    bot.telemetry = t
    bot.report_error = t.report
    _TELEMETRY = t
    try:
        t._loop = asyncio.get_running_loop()
    except RuntimeError:
        t._loop = None

    async def on_error(event_method, *args, **kwargs):
        """Errors in event handlers (discord.py calls this instead of printing them)."""
        exc = sys.exc_info()[1]
        if exc is None:
            return
        logger.error("unhandled error in event %s", event_method, exc_info=(type(exc), exc, exc.__traceback__),
                     extra={"console": True})
        await t.report(exc, where=f"event {event_method}", event_args=[str(a)[:200] for a in args[:4]])
    bot.on_error = on_error

    tree = getattr(bot, "tree", None)
    if tree is not None:
        async def on_app_command_error(interaction, error):
            original = getattr(error, "original", error)
            await t.report(original, where=f"slash command {getattr(getattr(interaction, 'command', None), 'name', '?')}",
                           user=f"{getattr(interaction.user, 'name', '?')} ({getattr(interaction.user, 'id', '?')})",
                           server=str(getattr(interaction, "guild", None)))
        try:
            tree.on_error = on_app_command_error
        except Exception:
            pass

    @bot.listen("on_guild_join")
    async def _telemetry_guild_join(guild):
        await t.on_guild(guild, True)

    @bot.listen("on_guild_remove")
    async def _telemetry_guild_remove(guild):
        await t.on_guild(guild, False)

    @bot.listen("on_command")
    async def _telemetry_command(ctx):
        t.commands_run += 1
        if config.log.get("log_commands", True):
            content = (getattr(getattr(ctx, "message", None), "content", "") or "")[:200]
            guild = getattr(ctx, "guild", None)
            activity_log.info("%s (%s) in %s #%s: %s", getattr(ctx.author, "name", "?"), getattr(ctx.author, "id", "?"),
                              getattr(guild, "name", "DM"), getattr(ctx.channel, "name", "dm"), content,
                              extra={"console": False})

    return t


def attach_loop(bot):
    """Called from setup_hook (the event loop is running there): unhandled task errors are reported too."""
    t = getattr(bot, "telemetry", None)
    if t is None:
        return
    loop = asyncio.get_running_loop()
    t._loop = loop

    def handler(loop_, context):
        exc = context.get("exception")
        msg = context.get("message", "")
        if exc is None:
            logger.warning("asyncio: %s", msg)
            return
        if id(exc) in t._reported:
            return
        logger.error("asyncio: %s", msg, exc_info=(type(exc), exc, exc.__traceback__), extra={"console": True})
        asyncio.ensure_future(t.report(exc, where=f"background task: {msg}"[:300]))
    loop.set_exception_handler(handler)
