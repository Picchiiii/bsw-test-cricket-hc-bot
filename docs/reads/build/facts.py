"""Collect facts from the bot repo for the developer guide. Run from the repo's tests/ folder:
    python ../docs/reads/build/facts.py ../docs/reads/build/facts.json
"""
import ast, glob, json, os, re, sys

sys.path.insert(0, os.getcwd()); sys.path.insert(0, os.path.join(os.getcwd(), "fakediscord")); sys.path.insert(0, os.path.dirname(os.getcwd()))
OUT = os.path.abspath(sys.argv[1])
ROOT = os.path.dirname(os.getcwd())
os.chdir(ROOT)

MANUAL = {
    "main.py": "Entry point. Sets up logging (telemetry.setup_logging), loads .env, creates the bot and runs it.",
    "core/init.py": "create_bot(): intents, owner IDs, the whitelist, moderation, telemetry, the tournament manager, restoring saved matches; load_commands(); the idle-lobby janitor.",
    "core/load.py": "Registers every command module with the bot. A new command module is added here.",
    "core/config.py": "The Config object: defaults for every setting, read from config.toml and .env (OWNER_IDS). Import it as `from core.config import config`.",
    "core/backend/game.py": "The match engine (class Game): the innings loop, asking both players for a pick, resolving the ball, captains' menus, AFK, reps, substitutions, follow-on, declarations, stumps, scoreboards and the result.",
    "core/backend/instance.py": "MatchInstance: every piece of state for one match (teams, captains, settings, scores, ball log, tournament info), plus join/leave helpers.",
    "core/backend/innings.py": "Innings routing: the phases One to Four and MatchDecisions (which side bats next, follow-on, target, result).",
    "core/backend/checks.py": "GameChecks: small rule checks used by the engine (all out, last man, innings over limit).",
    "core/backend/utils.py": "get_performance(): small helper used by result cards.",
    "core/backend/dropdown/player_select.py": "The captains' drop-down menus to choose a batter or bowler.",
    "core/backend/views/batball_view.py": "BatBallView: the Bat / Bowl choice after the toss.",
    "core/backend/views/declare_view.py": "The Yes/No confirmation for +declare.",
    "core/backend/views/follow_on_view.py": "FollowOnView: Enforce follow-on / Bat again buttons.",
    "core/backend/views/match_view.py": "JoinMatchView: the lobby card buttons (Join Match, Leave, Lock, Toss, Start).",
    "core/backend/views/pick_view.py": "PickView: generic pick buttons.",
    "core/backend/views/stumps_view.py": "StumpsView: the Start next day button at stumps.",
    "core/backend/views/toss_view.py": "The Heads / Tails toss buttons.",
    "core/backend/views/utilites_view.py": "ChannelLinkView and MatchLinksView: link buttons (back to the channel, Match page).",
    "core/backend/views/yeet_view.py": "The confirmation before +yeet abandons a match.",
    "core/commands/error.py": "error_handler(): the friendly reply for command errors; real errors go to bot.report_error with the error number.",
    "core/commands/help.py": "+help: a menu with a drop-down of help pages.",
    "core/commands/host.py": "Host commands: create, instance, show, yeet, change_host, lock/unlock, set_overs, stday, change_team_name, change_captain, kick, swap, settings.",
    "core/commands/match.py": "toss, start, pause, resume, score, scorecard, matchsheet; run_toss() and run_start() shared with the lobby buttons.",
    "core/commands/players.py": "join, leave, players, declare.",
    "core/ui/paginator.py": "Paginator: arrow buttons for embeds with several pages.",
    "core/economy/__init__.py": "Package marker.",
    "core/ui/__init__.py": "Package marker.",
}

mods = []
for p in sorted(glob.glob("main.py") + glob.glob("core/**/*.py", recursive=True)):
    p2 = p.replace("\\", "/")
    src = open(p, encoding="utf-8").read()
    doc = ""
    try:
        doc = ast.get_docstring(ast.parse(src)) or ""
    except SyntaxError:
        pass
    first = " ".join(doc.strip().split("\n\n")[0].split()) if doc.strip() else ""
    mods.append({"path": p2, "lines": src.count("\n"), "doc": MANUAL.get(p2) or first})

tests = []
for p in sorted(glob.glob("tests/test_*.py")):
    src = open(p, encoding="utf-8").read()
    doc = ast.get_docstring(ast.parse(src)) or ""
    n = len(re.findall(r"^(?:async )?def test_", src, re.M))
    tests.append({"file": p.replace("\\", "/"), "tests": n, "doc": " ".join(doc.strip().split("\n\n")[0].split())})

# config.toml: section -> [key, value, comment]
conf = {}
sec = "(top level)"
comment = []
for line in open("config.toml", encoding="utf-8"):
    s = line.strip()
    if s.startswith("[") and s.endswith("]"):
        sec = s[1:-1]; comment = []; continue
    if s.startswith("#"):
        t = s.lstrip("#").strip()
        if t and not set(t) <= set("─-") and not t.startswith("──"):
            comment.append(t)
        elif t.startswith("──"):
            comment = []
        continue
    if "=" in s:
        k, v = [x.strip() for x in s.split("=", 1)]
        v = v.split("  #")[0].strip()
        inline = s.split("#", 1)[1].strip() if "  #" in s else ""
        conf.setdefault(sec, []).append([k, v, " ".join(comment + ([inline] if inline else []))])
        comment = []
    elif not s:
        comment = []

from harness import World  # noqa: E402
bot = World().bot
owner = sorted({c for c in bot.all_commands.values() if c.hidden}, key=lambda c: c.name)
public = sorted({c for c in bot.all_commands.values() if not c.hidden}, key=lambda c: c.name)
ns = {}
exec(open("core/version.py", encoding="utf-8").read(), ns)

schema = open("core/backend/turso/schemas.sql", encoding="utf-8").read()
tables = re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", schema)

web = os.path.join(ROOT, "website", "BSW Test Cricket Bot Website")
webfiles = []
for p in sorted(glob.glob(os.path.join(web, "api", "**", "*.js"), recursive=True) + glob.glob(os.path.join(web, "assets", "*.js"))
                + glob.glob(os.path.join(web, "test", "*.js")) + [os.path.join(web, "index.html"), os.path.join(web, "dev-server.js"), os.path.join(web, "assets", "styles.css")]):
    src = open(p, encoding="utf-8").read()
    m = re.match(r"\s*(?:/\*(.*?)\*/|((?://[^\n]*\n)+))", src, re.S)
    head = ""
    if m:
        head = (m.group(1) or m.group(2) or "")
        head = " ".join(x.strip().lstrip("/").strip() for x in head.splitlines())
    webfiles.append({"path": os.path.relpath(p, web).replace("\\", "/"), "lines": src.count("\n"), "doc": head[:400]})

out = {"version": ns.get("__version__") or ns.get("VERSION"), "modules": mods, "tests": tests, "config": conf,
       "owner_commands": [{"name": c.name, "aliases": list(c.aliases or []), "help": c.help or ""} for c in owner],
       "public_count": len(public), "tables": tables, "web": webfiles}
json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(out["version"], len(mods), "modules", len(tests), "test files", sum(t["tests"] for t in tests), "tests",
      len(owner), "owner cmds", len(public), "public", len(tables), "tables", len(webfiles), "web files")
