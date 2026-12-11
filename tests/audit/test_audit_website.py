"""Audit: the website and its API against a fake Turso filled by the real bot, rendered in headless Chrome.

* XSS: team, player, tournament, server and channel names carry HTML payloads; every page is rendered by a real
  browser engine and the DOM is checked for elements created from those payloads.
* API: malformed / hostile parameters, status codes, error bodies, cache and security headers, parallel load.
* Screenshots (desktop and phone width) and browser console errors are saved as evidence.

Needs node and Google Chrome or Microsoft Edge; skipped otherwise. Nothing leaves 127.0.0.1.
"""
import asyncio
import json
import os
import random
import re
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pytest

from fake_hrana import HranaServer
from harness import World, make_players, random_strategy, Player
from util import run
from audit_util import save_evidence, EVIDENCE_DIR
from core.backend.turso.db import TursoDB

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SITE = os.path.join(ROOT, "website", "BSW Test Cricket Bot Website")
BROWSERS = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            shutil.which("google-chrome") or "", shutil.which("chromium") or ""]
BROWSER = next((b for b in BROWSERS if b and os.path.exists(b)), None)

# each payload gets its own marker id, so we can tell which field was rendered unescaped
def payload(tag):
    return f'<img src=x id=xss{tag}>'


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def http(url, method="GET", body=None, headers=None, timeout=15):
    req = urllib.request.Request(url, method=method, data=body, headers=headers or {})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace"), time.perf_counter() - t0
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode("utf-8", "replace"), time.perf_counter() - t0


HEADLESS_MIN_WIDTH = 500   # headless Chrome never makes its viewport narrower than this (measured: 390 → 500)


def render(url, shot=None, width=1280, height=2200, budget=6000):
    """Load the page in headless Chrome; returns (dom, console_lines).

    Phone widths: headless Chrome clamps the window to 500 px, so a plain 390 px screenshot is really the left
    390 px of a 500 px layout. Instead, the page is loaded in a `width`-px iframe (a real 390 px viewport)
    inside a 500 px window, and the screenshot is cropped to the iframe."""
    prof = os.path.join(EVIDENCE_DIR, "_chrome_profile")
    narrow = bool(shot) and width < HEADLESS_MIN_WIDTH
    target = url
    if narrow:
        wrapper = os.path.join(EVIDENCE_DIR, "_phone_frame.html")
        with open(wrapper, "w", encoding="utf-8") as f:
            f.write(f'<!DOCTYPE html><html><body style="margin:0;background:#fff">'
                    f'<iframe src="{url}" style="display:block;width:{width}px;height:{height}px;border:0">'
                    f'</iframe></body></html>')
        target = "file:///" + wrapper.replace("\\", "/")
    args = [BROWSER, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
            f"--user-data-dir={prof}", f"--virtual-time-budget={budget}", "--enable-logging=stderr", "--v=0",
            f"--window-size={max(width, HEADLESS_MIN_WIDTH) if narrow else width},{height}"]
    if shot:
        args.append(f"--screenshot={shot}")
    else:
        args.append("--dump-dom")
    out = subprocess.run(args + [target], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
    console = [ln for ln in out.stderr.splitlines() if "CONSOLE" in ln or "Uncaught" in ln]
    if narrow and os.path.exists(shot):
        from PIL import Image
        with Image.open(shot) as im:
            im.crop((0, 0, width, im.height)).save(shot)
    return out.stdout, console


async def seed_database(srv):
    """Play real matches (one live, several finished) and a tournament, with HTML payloads in every name."""
    import discord
    import tutil
    w = World(db=TursoDB(url=srv.url, token="secret-token"))
    w.guild.name = payload("guild")
    await w.setup()
    ch = w.channel("lobby")
    ch.name = payload("channel")
    names_a = [payload("pa"), "Normal A1", "Ann"]
    names_b = [payload("pb"), "Normal B1", "Bob"]
    a = make_players(w, names_a, strategy=random_strategy)
    b = make_players(w, names_b, strategy=random_strategy)
    host = a[0]
    # a finished classic match with renamed teams
    random.seed(11)
    await w.cmd("create", host, ch)
    await w.cmd("ctn", host, ch, "A", new_name=payload("ta"))
    await w.cmd("ctn", host, ch, "B", new_name=payload("tb"))
    mi = w.bot.active_matches[ch.id]
    w.bot.active_matches.pop(ch.id)
    mi2 = await w.setup_match(ch, a, b, overs=2, days=4)
    mi2.team_settings.update(mi.team_settings)
    await w.finish(mi2, timeout=120)
    finished_id = mi2.match_id
    # a tournament with a hostile name and team names
    tutil.STRONG.clear()
    tch = w.channel("tour")
    admin = Player(w, "Admin", strategy=tutil.strength_strategy)
    admin.member.guild_permissions.manage_guild = True
    admin.member.guild_permissions.administrator = True
    teams = await tutil.make_teams(w, tch, admin, {"Lions": ["T1", "T2"], "Tigers": ["T3", "T4"]})
    # a live match left running (for the live scoreboard and polling)
    live_ch = w.channel("live")
    c = make_players(w, ["Live1", "Live2"], strategy=lambda r, p, m: 1 if r == "bowler" else 2)
    d = make_players(w, ["Live3", "Live4"], strategy=lambda r, p, m: 1 if r == "bowler" else 2)
    live = await w.setup_match(live_ch, c, d, overs=10, days=4)
    from harness import wait_until
    await wait_until(lambda: live.overs >= 1, timeout=30)
    await w.bot.store.flush(live)
    live.paused = True               # freeze it so the page shows a stable live match
    live.interrupt.set()
    await w.bot.store.flush(live)
    await w.bot.tournaments.housekeeping()
    await w.bot.telemetry.write_status()
    t = await tutil.tournament(w, tch)
    return {"finished": finished_id, "live": live.match_id, "player": str(a[0].member.id),
            "tournament": t["tournament_id"], "world": w}


@pytest.mark.skipif(shutil.which("node") is None or BROWSER is None, reason="needs node and Chrome/Edge")
@run
async def test_website_pages_xss_console_screenshots_and_api():
    srv = HranaServer().start()
    proc = None
    try:
        seeded = await seed_database(srv)
        port = free_port()
        env = dict(os.environ, TURSO_DATABASE_URL=srv.url, TURSO_AUTH_TOKEN="secret-token", PORT=str(port))
        for k in ("DISCORD_CLIENT_ID", "DISCORD_CLIENT_SECRET", "OWNER_IDS", "SITE_URL", "TURSO_WRITE_TOKEN"):
            env.pop(k, None)
        proc = subprocess.Popen(["node", "dev-server.js"], cwd=SITE, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT)
        base = f"http://127.0.0.1:{port}"
        for _ in range(100):
            try:
                if http(base + "/api/health")[0]:
                    break
            except Exception:
                await asyncio.sleep(0.1)
        routes = {
            "home": "/#/", "results": "/#/results", "match_finished": f"/#/match/{seeded['finished']}",
            "match_live": f"/#/match/{seeded['live']}", "player": f"/#/player/{seeded['player']}",
            "leaderboard": "/#/leaderboard", "leaderboard_wickets_multi": "/#/leaderboard/wickets/multi",
            "rankings": "/#/rankings", "tournaments": "/#/tournaments",
            "tournament": f"/#/tournament/{seeded['tournament']}", "status": "/#/status", "guide": "/#/guide",
            "dashboard_logged_out": "/#/dashboard", "admin_logged_out": "/#/admin", "missing_match": "/#/match/nope",
            "missing_player": "/#/player/1", "unknown_route": "/#/zzz", "about": "/#/about",
        }
        pages = {}
        shots = os.path.join(EVIDENCE_DIR, "screenshots")
        os.makedirs(shots, exist_ok=True)
        loop = asyncio.get_running_loop()
        for name, path in routes.items():
            dom, console = await loop.run_in_executor(None, render, base + path)
            injected = sorted(set(re.findall(r'<img[^>]*\bid="?(xss\w+)', dom)))
            main = re.search(r'<main[^>]*>(.*?)</main>', dom, re.S)
            text = re.sub(r"<[^>]+>", " ", main.group(1) if main else dom)
            pages[name] = {"path": path, "injected_elements": injected, "console": console[:10],
                           "error_box": "empty error" in dom, "loading_stuck": "Loading…" in (main.group(1) if main else ""),
                           "dom_bytes": len(dom), "text_sample": re.sub(r"\s+", " ", text)[:160]}
        for name in ("home", "match_finished", "match_live", "tournament", "leaderboard", "player"):
            await loop.run_in_executor(None, render, base + routes[name], os.path.join(shots, f"{name}_desktop.png"))
            await loop.run_in_executor(None, lambda: render(base + routes[name], os.path.join(shots, f"{name}_phone.png"),
                                                            width=390, height=1600))

        # ── API: hostile parameters ───────────────────────────────────────────
        hostile = {
            "match_sqli": "/api/match?id=%27%20OR%201%3D1--", "match_long": "/api/match?id=" + "a" * 5000,
            "player_text": "/api/player?id=abc", "player_sqli": "/api/player?id=1%20OR%201=1",
            "player_huge": "/api/player?id=99999999999999999999999999",
            "leader_sort_inject": "/api/leaderboard?sort=runs;DROP%20TABLE%20profiles", "leader_scope": "/api/leaderboard?scope=x&mode=y",
            "leader_limit": "/api/leaderboard?limit=-1", "leader_limit_big": "/api/leaderboard?limit=100000",
            "rankings_kind": "/api/leaderboard?rankings=../../etc", "search_pct": "/api/search?q=%25%25",
            "search_long": "/api/search?q=" + "x" * 3000, "matches_page": "/api/matches?page=-5&status=zzz",
            "matches_page_huge": "/api/matches?page=99999999999", "tournament_bad": "/api/tournament?id=..%2F..",
            "tournaments_x": "/api/tournaments?x=1", "health": "/api/health", "health_status": "/api/health?view=status",
            "manage_get_noauth": "/api/manage?admin=1", "manage_console_noauth": "/api/manage?console=logs",
            "auth_me": "/api/auth?action=me", "auth_login_unconfigured": "/api/auth?action=login",
            "unknown_api": "/api/doesnotexist", "dotdot_static": "/..%2F..%2Fconfig.toml",
            "dotgit": "/.git/config", "env_example": "/.env.example", "lib_source": "/api/_lib/turso.js",
        }
        api = {}
        for name, path in hostile.items():
            st, hd, body, dt = await loop.run_in_executor(None, http, base + path)
            api[name] = {"status": st, "ms": round(dt * 1000, 1), "content_type": hd.get("Content-Type"),
                         "cache": hd.get("Cache-Control"), "body": body[:200]}
        for name, body, hdrs in (
                ("manage_post_noauth", b'{"kind":"owner.coins"}', {"Content-Type": "application/json"}),
                ("logout_get", None, {}),
                ("manage_post_cross_origin", b'{"kind":"tournament"}',
                 {"Content-Type": "text/plain", "Origin": "https://evil.example"})):
            path = "/api/auth?action=logout" if name == "logout_get" else "/api/manage"
            st, hd, b, dt = await loop.run_in_executor(None, lambda: http(base + path, "POST" if body else "GET", body, hdrs))
            api[name] = {"status": st, "body": b[:200]}
        # data checks: profiles table unchanged after the injection attempts
        prof = await seeded["world"].db.fetch("SELECT COUNT(*) AS n FROM profiles")

        # ── API under parallel load (local machine, fake Turso) ───────────────────
        def burst(path, n):
            with ThreadPoolExecutor(max_workers=n) as ex:
                res = list(ex.map(lambda _: http(base + path), range(n)))
            lat = sorted(r[3] for r in res)
            return {"requests": n, "errors": sum(r[0] != 200 for r in res),
                    "p50_ms": round(lat[len(lat) // 2] * 1000, 1), "p95_ms": round(lat[int(n * 0.95) - 1] * 1000, 1),
                    "max_ms": round(lat[-1] * 1000, 1)}
        load = {}
        for path in ("/api/overview", f"/api/match?id={seeded['live']}", "/api/leaderboard?sort=runs",
                     f"/api/tournament?id={seeded['tournament']}"):
            load[path] = await loop.run_in_executor(None, burst, path, 50)

        # static security headers that Vercel would add (vercel.json) — the dev server adds none
        vercel = json.load(open(os.path.join(SITE, "vercel.json"), encoding="utf-8"))
        header_keys = sorted({h["key"] for rule in vercel.get("headers", []) for h in rule["headers"]})
        st, hd, _, _ = await loop.run_in_executor(None, http, base + "/")

        evidence = {"browser": BROWSER, "pages": pages, "api": api, "load": load, "profiles_rows_after": prof[0]["n"],
                    "vercel_json_headers": header_keys, "dev_server_root_headers": hd}
        save_evidence("website_audit", evidence)

        # ── assertions ───────────────────────────────────────────────────────
        assert not any(p["injected_elements"] for p in pages.values()), \
            {k: v["injected_elements"] for k, v in pages.items() if v["injected_elements"]}
        assert not any(p["loading_stuck"] for p in pages.values()), [k for k, v in pages.items() if v["loading_stuck"]]
        for name, r in api.items():
            assert r["status"] != 500, (name, r)
        assert api["manage_get_noauth"]["status"] in (401, 403) and api["manage_console_noauth"]["status"] in (401, 403)
        assert api["manage_post_noauth"]["status"] in (401, 403)
        assert all(v["errors"] == 0 for v in load.values()), load
    finally:
        if proc is not None:
            proc.kill()
        srv.stop()
