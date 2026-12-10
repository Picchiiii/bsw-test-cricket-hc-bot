"""Error reports, webhooks, server join/leave notices, the status heartbeat and the log console."""
import asyncio
import json
import logging

import discord

from harness import Player, World
from util import run

HOOK = "https://discord.example/api/webhooks/1/abc"


def last(ch):
    return ch.messages[-1].text()


async def owner_world(**urls):
    w = World()
    await w.setup()
    ch = w.channel()
    owner = Player(w, "Owner")
    w.bot.owner_ids.add(owner.member.id)
    for kind, url in urls.items():
        w.bot.telemetry.urls[kind] = url
    return w, ch, owner


@run
async def test_command_error_is_reported_with_full_context_and_counted_when_repeated():
    w, ch, owner = await owner_world(errors=HOOK)
    t = w.bot.telemetry
    await w.cmd("testerror", owner, ch)
    assert "unexpected error" in last(ch).lower() and "Error #" in last(ch)
    row = await w.db.fetchone("SELECT * FROM bot_errors")
    assert row["kind"] == "DeliberateTestError" and row["count"] == 1
    ctx = json.loads(row["context"])
    assert ctx["command"] == "testerror" and str(owner.member.id) in ctx["user"]
    assert ch.guild.name in ctx["server"] and ch.name in ctx["channel"]
    assert ctx["bot"]["version"] and "diagnostics.py" in row["traceback"]
    posts = [p for k, p in t.sent if k == "errors"]
    assert len(posts) == 1 and "DeliberateTestError" in posts[0]["embed"].title
    assert posts[0]["file"].startswith("error-")
    # the same error again within error_repeat_seconds: counted, not posted again
    await w.cmd("testerror", owner, ch)
    row = await w.db.fetchone("SELECT * FROM bot_errors")
    assert row["count"] == 2
    assert len([p for k, p in t.sent if k == "errors"]) == 1
    # owner commands show it
    await w.cmd("errors", owner, ch)
    assert "DeliberateTestError" in last(ch) and "×2" in last(ch)
    await w.cmd("error", owner, ch, str(row["id"]))
    assert ch.messages[-1].files and ch.messages[-1].files[0].filename == f"error-{row['id']}.txt"
    await w.cmd("error", owner, ch, str(row["id"]), "resolve")
    assert (await w.db.fetchone("SELECT resolved FROM bot_errors"))["resolved"] == 1
    await w.cmd("errors", owner, ch)
    assert "No open error reports" in last(ch)


@run
async def test_error_in_a_match_carries_the_match_snapshot():
    w, ch, owner = await owner_world()
    await w.cmd("create", owner, ch)
    mi = w.bot.active_matches[ch.id]
    try:
        raise ValueError("bad ball")
    except ValueError as e:
        eid = await w.bot.report_error(e, where="match loop (innings)", mi=mi)
    row = await w.db.fetchone("SELECT * FROM bot_errors WHERE id = ?", [eid])
    ctx = json.loads(row["context"])
    assert ctx["match"]["match_id"] == mi.match_id and ctx["match"]["phase"] == "lobby"
    assert "#" + ch.name in ctx["channel"]


@run
async def test_logged_errors_are_reported_but_not_twice():
    w, ch, owner = await owner_world()
    log = logging.getLogger("core.somewhere")
    try:
        raise KeyError("lost")
    except KeyError:
        log.exception("background job failed")
    # reported by code right after logging: only one report
    try:
        raise IndexError("twice?")
    except IndexError as e:
        log.exception("match loop crashed")
        await w.bot.report_error(e, where="match loop")
    await asyncio.sleep(1.8)
    rows = await w.db.fetch("SELECT kind, where_ FROM bot_errors ORDER BY id")
    kinds = [r["kind"] for r in rows]
    assert kinds.count("KeyError") == 1 and kinds.count("IndexError") == 1, rows
    assert any("background job failed" in r["where_"] for r in rows)


@run
async def test_guild_join_and_leave_go_to_the_guild_webhook():
    w, ch, owner = await owner_world(guilds=HOOK)
    g = discord.Guild("New Server")
    g.owner_id = 4242
    w.bot.guilds.append(g)
    await w.bot.fire("on_guild_join", g)
    w.bot.guilds.remove(g)
    await w.bot.fire("on_guild_remove", g)
    posts = [p for k, p in w.bot.telemetry.sent if k == "guilds"]
    assert [p["embed"].title for p in posts] == ["➕ Joined a server", "➖ Left a server"]
    text = posts[0]["embed"].text()
    assert "New Server" in text and str(g.id) in text and "4242" in text
    kinds = [r["kind"] for r in await w.db.fetch("SELECT kind FROM bot_events ORDER BY id")]
    assert kinds == ["guild_join", "guild_leave"]


@run
async def test_webhooks_command_and_unset_hooks_send_nothing():
    w, ch, owner = await owner_world(status=HOOK)
    await w.cmd("webhooks", owner, ch)
    assert "not set" in last(ch) and "✅ set" in last(ch)
    await w.cmd("webhooks", owner, ch, "test")
    assert "`status` — ✅ sent" in last(ch) and "`errors` — not set" in last(ch)
    await w.bot.telemetry.announce_ready(2)
    kinds = [k for k, _ in w.bot.telemetry.sent]
    assert kinds == ["status", "status"]
    user = Player(w, "User")
    n = len(ch.messages)
    await w.cmd("webhooks", user, ch)
    assert "Only the bot owner" in ch.messages[n].text()


@run
async def test_status_heartbeat_uptime_and_log_console():
    from core.backend import telemetry as tm
    w, ch, owner = await owner_world()
    await w.cmd("create", owner, ch)
    status = await w.bot.telemetry.write_status()
    await w.bot.telemetry.write_status()
    saved = json.loads((await w.db.fetchone("SELECT value FROM bot_settings WHERE key = 'bot.status'"))["value"])
    assert saved["version"] == status["version"] and saved["lobbies"] == 1
    keys = {s["key"]: s["status"] for s in saved["systems"]}
    assert keys["database"] == "ok" and keys["gateway"] == "ok" and set(keys) >= {"matches", "web_actions", "errors"}
    beats = await w.db.fetchone("SELECT beats, expected FROM bot_uptime")
    assert beats["beats"] == 2 and beats["expected"] >= 1
    assert await w.db.fetchone("SELECT value FROM bot_settings WHERE key = 'bot.heartbeat'")

    logging.getLogger("core.test").info("hello console %d", 7)
    logging.getLogger("bsw.activity").info("cmd line", extra={"console": False})
    assert await w.bot.telemetry.flush_logs() >= 2
    rows = await w.db.fetch("SELECT level, source, message FROM bot_logs")
    assert any(r["message"] == "hello console 7" and r["level"] == "INFO" for r in rows)
    assert not tm.ConsoleFilter().filter(logging.makeLogRecord({"console": False}))
    await w.cmd("logs", owner, ch, "5", "hello")
    assert "hello console 7" in last(ch)


@run
async def test_noisy_libraries_are_muted():
    from core.backend import telemetry as tm
    root = logging.getLogger()
    before = list(root.handlers)
    try:
        tm.setup_logging()
        assert logging.getLogger("httpx").level == logging.WARNING
        assert logging.getLogger("httpcore").level == logging.WARNING
        assert sum(1 for h in root.handlers if getattr(h, "_bsw", False)) == 2
        tm.setup_logging()     # safe to call twice: no duplicate handlers
        assert sum(1 for h in root.handlers if getattr(h, "_bsw", False)) == 2
    finally:
        for h in list(root.handlers):
            if h not in before:
                root.removeHandler(h)
