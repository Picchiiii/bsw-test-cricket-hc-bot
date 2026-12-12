"""Website hardening from the December 2026 audit (SEC-07, SEC-08, SEC-09), fixed in 2.5.1.

Runs the real dev-server.js against the fake Turso. Needs node; nothing leaves 127.0.0.1.
"""
import json
import os
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request

import pytest

from fake_hrana import HranaServer
from harness import World
from test_website import WEBSITE
from util import run
from core.backend.turso.db import TursoDB


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@run
async def test_health_dotfiles_and_headers():
    srv = HranaServer().start()
    proc = None
    try:
        w = World(db=TursoDB(url=srv.url, token="secret-token"))
        await w.setup()                              # creates the tables, like the real bot
        port = _free_port()
        env = dict(os.environ, TURSO_DATABASE_URL=srv.url, TURSO_AUTH_TOKEN="secret-token", PORT=str(port))
        proc = subprocess.Popen(["node", "dev-server.js"], cwd=WEBSITE, env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = f"http://127.0.0.1:{port}"
        for _ in range(100):
            try:
                _get(base + "/")
                break
            except OSError:
                time.sleep(0.1)

        # SEC-07: the public setup check says what is set, never part of a value or the server's versions
        probes = {"n": 0}
        exec_sql = srv._exec

        def spy(stmt):
            if "DELETE FROM web_sessions WHERE expires_at < 1" in stmt.get("sql", ""):
                probes["n"] += 1
            return exec_sql(stmt)
        srv._exec = spy
        status, body = _get(base + "/api/health")
        health = json.loads(body)
        assert status == 200 and health["ok"] is True
        assert health["TURSO_DATABASE_URL"] == "set"
        assert "127.0.0.1" not in body and srv.url not in body       # no part of the database address
        assert "node" not in health                                  # no server version
        assert health["database_writes"] == "ok"
        # the write probe runs at most once a minute: more calls don't write again
        for _ in range(3):
            assert json.loads(_get(base + "/api/health")[1])["database_writes"] == "ok"
        assert probes["n"] == 1, probes

        # SEC-09: only the site is served, never repository files
        page = _get(base + "/")[1]
        for path in ("/.git/config", "/.env.example", "/test/api_check.js", "/package.json",
                     "/dev-server.js", "/..%2F..%2Fconfig.toml"):
            status, body = _get(base + path)
            assert status == 200 and body == page, path          # the page shell, not the file
        # /api/* runs functions (as on Vercel): asking for a function's file is "not found", never its source
        status, body = _get(base + "/api/health.js")
        assert status == 404 and "require(" not in body and "TURSO" not in body
        assert "[core]" not in _get(base + "/.git/config")[1]
        status, css = _get(base + "/assets/styles.css")
        assert status == 200 and css != page                     # site files still work

        # SEC-08: frame protection on every page (Vercel config)
        with open(os.path.join(WEBSITE, "vercel.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        every = next(h for h in cfg["headers"] if h["source"] == "/(.*)")
        hdr = {x["key"]: x["value"] for x in every["headers"]}
        assert hdr["X-Frame-Options"] == "DENY"
        assert "frame-ancestors 'none'" in hdr["Content-Security-Policy"]
    finally:
        if proc is not None:
            proc.terminate()
            proc.wait(timeout=10)
        srv.stop()
