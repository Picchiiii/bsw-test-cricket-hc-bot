// node dev_guide.js <repo root> <facts.json> <out.docx>
const path = require("path");
const fs = require("fs");
const { Doc } = require("./lib");

const ROOT = process.argv[2];
const F = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const OUT = process.argv[4];
const WEB = path.join(ROOT, "website", "BSW Test Cricket Bot Website");
const G = JSON.parse(fs.readFileSync(path.join(WEB, "assets", "guide.json"), "utf8"));
const mod = (p) => F.modules.find((m) => m.path === p) || { lines: 0, doc: "" };
const totalPy = F.modules.reduce((n, m) => n + m.lines, 0);
const totalTests = F.tests.reduce((n, t) => n + t.tests, 0);

const doc = new Doc("Developer Guide", "How BSW Test Cricket is built: architecture, code tree, every module, the database, the website and how to change it safely");
doc.cover({ logo: path.join(ROOT, "core/assets/images/bot/Bot Logo.jpg"), kicker: "BSW Test Cricket", version: F.version, date: "December 2026", audience: "Developers and AI assistants who maintain or extend the bot and the website" });
doc.contents();

// ── 1
doc.h1("1. Introduction");
doc.lede("This guide explains every part of the BSW Test Cricket Discord bot and its website: what each feature does, where its code lives, how the pieces talk to each other, and the rules for changing it.");
doc.p(`The bot is a Python 3.12 application built on **discord.py** with the prefix \`${G.prefix}\`. It has about ${Math.round(totalPy / 100) * 100} lines of Python in ${F.modules.length} modules, ${F.public_count} public commands and ${F.owner_commands.length} owner commands, ${F.tables.length} database tables, and ${totalTests} automated tests. The website is plain JavaScript on Vercel with no build step.`);
doc.h2("Who this is for");
doc.bullets([
  "A developer picking up the code for the first time.",
  "An AI assistant (Claude, Copilot, ChatGPT) asked to change it. `CLAUDE.md` and `MAINTAINING.md` in the repository hold the same rules in a shorter form.",
  "The bot owner, who needs to configure, deploy and debug it.",
]);
doc.h2("Other documents in the repository");
doc.table(["File", "What it holds"], [
  ["MAINTAINING.md", "The rules for changing the code (summarised in section 18)"],
  ["CLAUDE.md", "Quick instructions for AI assistants; imports MAINTAINING.md"],
  ["docs/IMPLEMENTATION.md", "How each release was built, design decisions, per-update notes"],
  ["docs/COMMANDS.md", "Every command with aliases and who may use it"],
  ["docs/PLAYER_GUIDE.md", "Rules and commands for players"],
  ["docs/OWNER_GUIDE.md", "Setting up, running and owning the bot"],
  ["docs/TOURNAMENTS.md", "Tournaments for organisers"],
  ["docs/WEBSITE_SETUP.md", "Deploying the website on Vercel"],
  ["docs/MATCH_SHEET.md", "The format of the public JSON match sheet"],
  ["docs/CHANGELOG.md", "What changed in each version"],
  ["docs/reads/", "This guide and the Player Guide (Word and PDF); docs/reads/build/ rebuilds them"],
], [3, 7], { mono: [0] });

// ── 2
doc.h1("2. What the bot does");
doc.p("Test-match hand cricket: two teams, four innings, several days. Each ball, the batter and the bowler each type a number from 0 to 6 in a DM; the same number is out, otherwise the batter scores their number, and a bowler's 0 is a no-ball.");
doc.table(["Feature", "Summary"], G.features.map((f) => [f.title, `${f.text} ${f.points.join(". ")}.`]), [3, 8]);
doc.h2("Roles");
doc.table(["Role", "Who", "Powers"], [
  ["Player", "Anyone in a match", "Plays balls in DMs; live info commands"],
  ["Host", "Whoever ran +create", "Lobby set-up, toss, start, pause, resume, abandon, bot players"],
  ["Captain", "First player of a team (or set by +cc)", "Toss (start and call), batting order, bowling changes, +np, declare, follow-on, substitutes, resume confirmation"],
  ["Organiser", "Tournament host, staff, organiser role, Manage Server", "Runs the tournament; Administrator needed to create one"],
  ["Server admin", "Administrator permission in a server", "The server's own prefix (+prefix); creating a tournament"],
  ["Owner", "owner_ids in config.toml + OWNER_IDS in .env (else the application owner)", "Everything, plus the owner commands (section 16) and the website owner console"],
], [2, 4, 6]);

// ── 3
doc.h1("3. Architecture");
doc.p("There are **two git repositories** that share **one database** (Turso, a hosted libSQL/SQLite):");
doc.table(["Repository", "Folder", "Runs on"], [
  ["The bot (Python)", "the repository root", "Any machine that runs `python main.py`"],
  ["The website (Node, no build step)", "website/BSW Test Cricket Bot Website/ (own .git)", "Vercel (static files + serverless functions in api/)"],
], [3, 5, 4]);
doc.code(`Discord (gateway, DMs, buttons)
   |
   v
THE BOT  (python main.py)
   commands/*  ------------>  backend/game.py      match engine
                              backend/instance.py  state of one match
   backend/persistence.py     saves every ball  ----------------------+
   tournament/manager -> actions -> store                             |
   economy/profiles           stats and coins   ----------------------+
   backend/telemetry          logs, errors, status ------------------+
                                                                      |
                                                                      v
                                                  TURSO DATABASE (libSQL)
                                                                      ^
THE WEBSITE  (Vercel)                                                 |
   index.html + assets/*.js   hash-routed single-page app             |
   api/*.js                   reads  ---------------------------------+
                              writes only: web_sessions, web_tasks,
                              error report status`);
doc.h2("Key ideas");
doc.bullets([
  "**The bot owns the database.** It creates every table (`schemas.sql` plus migrations in `db.py`). The website only reads, except login sessions, website requests (`web_tasks`) and resolving error reports.",
  "**One match per channel.** `bot.active_matches` maps a channel ID to a `MatchInstance`, and each running match has its own asyncio task (`Game.run`).",
  "**Never lose a match.** After every ball the state is saved; on start-up every lobby and match is restored.",
  "**One rule in one place.** Permissions in `permissions.py` and `tournament/manager.py`; tournament rules in `tournament/actions.py`; ratings in `tournament/rankings.py`.",
  "**The website never decides permissions.** It queues a request in `web_tasks`; the bot re-checks the member's permission in Discord and runs it.",
]);
doc.h2("Start-up sequence");
doc.steps([
  "`main.py` calls `telemetry.setup_logging()` first (console handler, in-memory log buffer, quiet loggers), then loads `.env`.",
  "`core/init.py: create_bot()` builds the bot: intents, owner IDs, the server whitelist (`access.py`), moderation (blacklist, maintenance), telemetry hooks (`telemetry.install`), and the tournament manager.",
  "`load_commands()` (`core/load.py`) registers every command module.",
  "In `setup_hook`, the database is opened and migrated, saved lobbies and matches are restored (`persistence.py`), the asyncio exception handler is attached (`telemetry.attach_loop`), and background loops start: the idle-lobby janitor, telemetry (status every `status_seconds`, log flush every 10 s, pruning), the tournament manager (website task polling, reminders, housekeeping) and a rankings refresh.",
  "On ready, the status webhook posts **Bot online**.",
]);

// ── 4
doc.h1("4. The code tree");
doc.p("Every Python file in the bot, with its size in lines. Section 5 explains each one.");
const tree = [];
const dirs = {};
for (const m of F.modules) {
  const parts = m.path.split("/");
  const dir = parts.slice(0, -1).join("/") || ".";
  (dirs[dir] = dirs[dir] || []).push(m);
}
for (const dir of Object.keys(dirs).sort((a, b) => (a === "." ? -1 : b === "." ? 1 : a.localeCompare(b)))) {
  const depth = dir === "." ? 0 : dir.split("/").length;
  if (dir !== ".") tree.push(`${"  ".repeat(depth - 1)}${dir.split("/").pop()}/`);
  for (const m of dirs[dir]) {
    const name = `${"  ".repeat(depth)}${m.path.split("/").pop()}`;
    tree.push(`${name.padEnd(44, " ")}${String(m.lines).padStart(5)}`);
  }
}
doc.code(tree.join("\n"));
doc.h2("Other folders");
doc.code(`config.toml                every setting and switch (no secrets)
.env / .env.example        secrets: BOT_TOKEN, Turso, webhook URLs, OWNER_IDS
requirements.txt           Python packages
core/backend/turso/schemas.sql   every table (CREATE TABLE IF NOT EXISTS)
core/assets/fonts/         DejaVu fonts for the pictures
core/assets/images/        bot logo, banner, ball emojis
core/assets/docs/          the original game-logic specification
tests/                     pytest suite, fake Discord (tests/fakediscord), fake Turso
docs/                      guides, CHANGELOG, COMMANDS, IMPLEMENTATION
website/BSW Test Cricket Bot Website/   the website (separate git repository)`);

// ── 5
doc.h1("5. Module by module");
const groups = [
  ["Entry and set-up", ["main.py", "core/init.py", "core/load.py", "core/config.py", "core/version.py"]],
  ["Match engine (core/backend)", F.modules.filter((m) => m.path.startsWith("core/backend/") && !m.path.includes("/views/") && !m.path.includes("/dropdown/") && !m.path.includes("/turso/")).map((m) => m.path)],
  ["Discord views (core/backend/views, dropdown)", F.modules.filter((m) => m.path.includes("/views/") || m.path.includes("/dropdown/")).map((m) => m.path)],
  ["Database (core/backend/turso)", F.modules.filter((m) => m.path.includes("/turso/")).map((m) => m.path)],
  ["Commands (core/commands)", F.modules.filter((m) => m.path.startsWith("core/commands/")).map((m) => m.path)],
  ["Tournaments and rankings (core/tournament)", F.modules.filter((m) => m.path.startsWith("core/tournament/")).map((m) => m.path)],
  ["Stats and coins (core/economy)", F.modules.filter((m) => m.path.startsWith("core/economy/") && m.lines > 0).map((m) => m.path)],
  ["Embeds and pictures (core/ui)", F.modules.filter((m) => m.path.startsWith("core/ui/") && m.lines > 0).map((m) => m.path)],
];
for (const [title, paths] of groups) {
  doc.h2(title);
  doc.table(["File", "Lines", "What it does"], paths.map((p) => {
    const m = mod(p);
    return [p.replace(/^core\//, ""), String(m.lines), m.doc || (p === "core/version.py" ? "`__version__`, shown by +botstats and the status page." : "")];
  }), [4, 1, 8], { mono: [0], size: 18 });
}

// ── 6
doc.h1("6. How a match runs");
doc.h2("Lobby");
doc.steps([
  "`+create` (`commands/host.py`) makes a `MatchInstance` for the channel, stores it in `bot.active_matches` and posts the lobby card with `JoinMatchView` (Join Match, Leave, Lock, Toss, Start). In a server with a running tournament it first asks whether this is a tournament match.",
  "`+join` / the button call `lobby.try_join()`, which places the player in the smaller team (or their tournament team), handles `rep` and `sub A|B`, and refuses a player already busy in another match (`player_busy_elsewhere`).",
  "Host commands change the instance (overs, days, names, captains, settings). In tournament lobbies these are locked; the tournament's settings apply.",
  "`run_toss()` and `run_start()` (`commands/match.py`) are shared by the commands and the buttons. The host or either captain may toss (`permissions.can_control`); only the host starts. `start_problems()` checks teams, captains, a non-rep bowler on each side, and maintenance mode.",
]);
doc.h2("The match loop (core/backend/game.py)");
doc.code(`Game.start_game() → start_task() → run()
  run():  for innings 1..4 (routed by innings.py / MatchDecisions)
            begin_innings_state(n)          reset per-innings counters (AFK, dots…)
            play_innings(n):
              ensure_openers()             captains pick batter + bowler (menus)
              loop:
                request_ball()             _PickWaiter registers wait_for first,
                                           then DMs both players (_prompt_embed)
                get_players_response()     waits ball_timeout; CPU picks itself
                resolve_ball(bat, bowl)    out / runs / no-ball / five-dot rule
                log_ball(), persist()      ball log + save after every ball
                refresh_scorecard()        edit or re-send the live scoreboard
                check_rep_cap(), AFK, over end → next bowler
                check_day_end() → call_stumps() → wait_for_resume()
                declaration / target / all out → end_innings(n)
            offer_follow_on() after innings 2 when eligible
          finalise result → stats, coins, match sheet, tournament hooks, rankings`);
doc.h2("Match modes: classic and multiplayer (backend/modes.py)");
doc.bullets([
  "`modes.py` is the one place modes are defined: `CLASSIC`, `MULTI`, their aliases (`multi`, `mp`, `duo`…), labels, badges, the minimum team size (`MIN_PER_TEAM`: 1 and 2) and `default_last_man_bats(mode)` (config `last_man_bats` / `multi_last_man_bats`). `multi_enabled(bot)` checks `[game] multi_enabled` and the `multiplayer` feature switch.",
  "`MatchInstance.mode` is saved in the state; an old state without it loads as classic. `mi.is_multi`, `mi.non_striker` and `mi.at_crease()` cover the second batter. **`curr_batsman` is always the batter on strike**, so the classic code paths are unchanged.",
  "Strike swaps (`Game.swap_strike`) after an odd number of credited runs and at the end of every over; a new batter comes in on strike (`bring_in_next_batter`). With `last_man_bats` on, the non-striker bats on alone (`bat_on_alone`) when nobody can come in.",
  "Partnerships (`mi.partnership`, `mi.partnerships`) are closed on a wicket, a rep-cap retirement or an AFK retirement and shown on the scoreboard, the innings card, `+partnership` and the website.",
  "The non-striker gets an **At the other end** DM for every ball (`dm_partner`). Stats are stored per match in `matches.mode` (migration) and `data.mode`; leaderboards and `+stats` filter on it.",
]);
doc.h2("Resolving a ball");
doc.bullets([
  "Same number: out, the bowler gets the wicket (unless the pick was the batter's fifth dot of the over: out, but not a bowler's wicket).",
  "Bowler 0: no-ball, +1 run, the ball is bowled again and the batter can't be out. Optional `max_no_balls_per_over` changes the bowler.",
  "Different numbers: the batter scores their number. A representative's runs are capped by `capped_runs()`; reaching the cap retires them (`check_rep_cap`).",
  "Every ball is logged with `MatchInstance.log_ball()` (innings, over, ball, batter, bowler, both picks, code `0`–`6`, `W`, `NB`, `A`). `+timeline`, `+prevovers`, `+h2h` and `+mstats` read it.",
]);
doc.h2("Picks in DMs");
doc.p("`_PickWaiter` registers the `wait_for` listener **before** the prompt DMs are sent, so an instant reply is never missed. A pick is matched by player, DM channel and time, so two matches can never take each other's picks. One player can only be in one match at a time.");
doc.h2("Innings, days and results");
doc.bullets([
  "`overs` on the instance is overs per day. When the day's overs are done, `call_stumps()` posts the Stumps card (scorecard picture, **Start next day**). Running out of days is a draw.",
  "`innings_overs` (default: same as overs per day; 0 = no limit) caps one innings.",
  "Target = opponent aggregate − own aggregate + 1. An innings victory is detected after innings 3.",
  "Follow-on: offered when the side batting second is below `follow_on_pct` of the first innings (`FollowOnView`; no answer = not enforced).",
  "Declaration: batting captain only, after `min_declare_overs`, never in the 4th innings; it interrupts the pending ball.",
  "All out: `last_man_bats` decides whether the last batter bats alone or the innings ends with one batter left (code default false; the shipped config.toml sets true).",
]);
doc.h2("AFK");
doc.p("`afk_strikes` counts missed balls **in total** per innings (reset only in `begin_innings_state`). At `afk_max_strikes`: a batter is first retired (not out, `retired=\"afk\"`, can come back via `+np`), then out AFK on the 2nd violation (`handle_four_ball_dismissal(method=\"afk_timeout\")`: never the bowler's wicket, no `dismissed_by`, no W in the bowler's over, no bowler DM or figures on the wicket card); a bowler is first replaced for the over (`replace_afk_bowler(ban=False)`), then banned for the innings (`ban=True`). Closed DMs are announced in the channel and count as misses.");
doc.h2("Captains' choices");
doc.p("`promote_next_batsman()` uses, in order: a `+np` choice (`mi.nxt_batsman`), the captain's menu for `next_player_timeout` seconds, then the first eligible batter in team order. `get_eligible_batsmen()` lists fresh batters first, then AFK-retired ones. `send_next_bowler()` falls back to `bowler_rotation()`; nobody bowls two overs in a row.");
doc.h2("Pause, resume, stumps and squads");
doc.bullets([
  "`+pause` (permissions.can_pause: host, captain, owner, tournament organiser) stops after the current ball and saves.",
  "`+resume` / **Start next day** call `request_resume()` (`views/resume_view.py`): a `ResumeConfirmView` needs both captains within `resume_confirm_seconds`; the requester and CPU captains count as confirmed; **Decline** keeps it paused; `+resume force` (owner) skips it.",
  "After resuming, `squad_check()` shows both squads for `squad_check_seconds` so captains can `+sub` absent players; **Start play** begins sooner.",
  "Any unexpected error inside the match task pauses and saves the match instead of killing it, and is reported (section 11).",
]);
doc.h2("Reps, substitutes and bot players");
doc.bullets([
  "**Representatives (R):** run cap `rep_run_cap` (default 30), don't bowl unless `rep_can_bowl`, retire out (a wicket) or not out per `rep_retire_counts_wicket`, limit `max_reps_per_team`.",
  "**Substitutes** (`commands/squad.py`): the team's captain or the owner. Opponents are always refused. Friendlies: anyone not in the match (optional bench via `+join sub A|B`). Tournaments: the team's squad unless `+tour subs on`. `SubAcceptView` sends the incoming player Accept / Decline buttons (the captain who asked can Cancel; a bot coming in is accepted at once), and the whole request is checked again after Accept. `Game.substitution_problem()` holds the rules; mid-match the sub takes the crease or finishes the over.",
  "**Bot players** (`backend/cpu.py`; `+addbot`/`+ab`, `+removebot`/`+rb`, older `+cpu`): named `Bot <id>` with the lowest free id; friendlies only; pick numbers after `cpu_delay`, never bowl no-balls, captain instantly. By default a match with a bot records no stats and pays no coins (`cpu_matches_count`), but the humans' picks are saved for `+analysis`.",
]);
doc.h2("Live scoreboard buttons and input analysis");
doc.bullets([
  "`Game.live_view()` puts a `LiveScoreView` (`views/utilites_view.py`) under the live scoreboard: the match page link plus **Bat** and **Bowl**. They answer with an ephemeral `match_info.recent_inputs_embed(mi, role)`: the last 6 entries of `mi.ball_log` for the batter or bowler in now (`own_entries`). A `W` counts as the bowler's wicket only when both picks are equal (`is_bowler_wicket`); otherwise it was a 5th-dot out.",
  "`record_match` calls `analysis.record_inputs`, which saves `[innings, pick, opponent's pick, code]` per delivery for each human, per match and role, in `player_inputs` (`INSERT OR IGNORE`, so it is idempotent).",
  "`analysis.analyse()` works on plain lists: counts, runs and outs per number, repeats and follow-ups within an innings, variety (normalised entropy) and style. `tips()` turns these into advice once there are `analysis_min_balls` inputs. `+analysis` (`commands/analysis.py`) combines the last `analysis_matches` saved matches with the match in play in the channel.",
]);
doc.h2("The end of a match");
doc.steps([
  "The result text, Player of the Match (runs and wickets across the match) and the final scorecard picture are posted.",
  "`economy/profiles.py` records every player's figures in `player_match_stats` and their profile, and pays coins, in one atomic, idempotent batch (a restart can never pay twice). Matches under `min_balls_for_rewards` legal balls pay and record nothing.",
  "`match_sheet.py` builds the public JSON match sheet and posts `match_<id>.json`.",
  "For tournament matches, `TournamentManager` records the fixture result, refreshes tables, posts the points-table picture after group matches and advances the knockout. After every match with stats, `rankings.refresh()` runs.",
  "`+yeet` abandons: nothing is recorded; a tournament fixture goes back to \"to be played\". The owner's `+forceend` sets a result and finalises normally.",
]);

// ── 7
doc.h1("7. Saving and restoring matches");
doc.p("`core/backend/persistence.py` keeps two things up to date after every ball:");
doc.table(["Where", "What", "Used by"], [
  ["ongoing_matches", "The full private state of the MatchInstance (JSON)", "Restoring after a restart"],
  ["matches", "A public snapshot: teams, innings, scorecards, commentary, result, tournament IDs", "The website (live and finished matches), +scorecard <id>, +matchsheet <id>"],
], [3, 6, 5], { mono: [0] });
doc.bullets([
  "A coalescing writer keeps at most one write in flight per match and never blocks play; a failed write is logged and retried with the next ball.",
  "On start-up: lobbies come back with a fresh Join button, running matches come back **paused** (`+resume`), matches at stumps come back with **Start next day**.",
  "**Rule:** a new field on `MatchInstance` that must survive a restart has to be added to the saved state, and old saved states without it must still load.",
]);

// ── 8
doc.h1("8. The database");
doc.p("Turso in production; SQLite in the tests (`DB_BACKEND=sqlite`). `core/backend/turso/db.py` gives both the same API (`execute`, `fetchone`, `fetchall`, `batch` for atomic multi-statement writes). Tables are created from `schemas.sql` with `CREATE TABLE IF NOT EXISTS`; new columns go in the `MIGRATIONS` list in `db.py`.");
doc.p("Turso closes idle HTTP connections. The client closes its own first (`[database] keepalive_seconds`) and sends a request again when the connection was already closed (`RemoteProtocolError`, `ConnectError`, `ConnectTimeout`, `PoolTimeout`; `[database] retries`). In those cases Turso never got the request, so sending it again is safe.");
const TABLES = {
  ongoing_matches: "Saved state of lobbies and running matches (restored on start-up)",
  matches: "Public match snapshot: live and finished matches, read by the website",
  profiles: "Career profile per player: HandCricket-compatible stats, coins, cosmetics, streaks",
  player_match_stats: "One line per player per match: batting, bowling, result; source of friendly/tournament splits and rankings",
  transactions: "Coin ledger: every coin change",
  guild_access: "Server whitelist (allowed servers, expiry)",
  bot_settings: "Key/value: owner economy settings, maintenance, status JSON, heartbeat, rankings signature, settings schema",
  user_blacklist: "Users blocked from the bot",
  guild_meta: "Each server's roles and channels, published for the website",
  tournaments: "One tournament per server (unique index): settings, status, cached tables",
  tournament_staff: "Tournament organisers",
  tournament_teams: "Teams, tags, pools, seeds, captains",
  tournament_players: "Registered players and their teams",
  tournament_invites: "Captains' invitations",
  tournament_fixtures: "Fixtures: teams, stage, schedule, result, match ID",
  tournament_audit: "Who changed what in a tournament",
  web_tasks: "Requests made on the website, run by the bot after re-checking permissions",
  web_sessions: "Website login sessions",
  bot_logs: "Log lines for the owner console (trimmed to keep_log_lines)",
  bot_errors: "Error reports with full context (trimmed to keep_errors)",
  bot_events: "Start, stop, reconnect, server join and leave",
  bot_uptime: "Heartbeats per hour, for the uptime bars (90 days)",
  player_rankings: "Batting, bowling and all-rounder ratings, ranks, movement and bests. Tournament rows use the plain kind (`batting`); overall rows use `overall:batting` etc.",
  guild_prefixes: "Each server's own command prefix (+prefix); the global prefix always works too",
  player_inputs: "Every human's picks per finished match and role, for +analysis",
};
doc.table(["Table", "Holds"], F.tables.map((t) => [t, TABLES[t] || ""]), [3, 8], { mono: [0] });
doc.h2("Rules");
doc.bullets([
  "Changes are **additive**: new tables with `CREATE TABLE IF NOT EXISTS`, new columns through `MIGRATIONS`. Never rename or drop a column the website reads.",
  "Discord IDs are stored as **TEXT** (JavaScript can't hold them as numbers).",
  "Always use `?` parameters. Multi-step writes use `db.batch([...])` so they succeed or fail together.",
  "Tables that grow forever must be trimmed in `Telemetry.prune()`.",
  "Release order: start the bot first (it creates new tables), then redeploy the website.",
]);

// ── 9
doc.h1("9. Stats, profiles and coins");
doc.bullets([
  "`economy/profiles.py`: profiles, coins and match recording. Profile columns use the HandCricket bot's names (`matches_played`, `runs`, `wickets`, `batting_average` = runs / wickets_lost, `match_log`…), so `+exportprofile` and the owner's `+importprofile` work with HandCricket JSON.",
  "`ui/player_stats.py`: the scopes **Overall** (the profile), **Friendly**, **Tournament**, **Classic** and **Multiplayer** (from `player_match_stats` joined to `matches.tournament_id`, added up with `tournament.logic.aggregate_players()`), **Per tournament** and **Past matches**. `StatsView` switches with buttons; its **Image** button calls `card_file()`, which renders `ui/stats_image.render_stats_card()` in a worker thread.",
  "`aggregate_player()` skips the **batting** of a representative (`rep` on the batting row): a rep's runs count for the team and the scorecard, but not for their profile, coins, `player_match_stats`, leaderboards or rankings. Their bowling still counts. Old records are not recomputed.",
  "Leaderboards (`commands/economy.py`, website `api/leaderboard.js`): **overall** (`+lb`, `#/leaderboard`) sorts `profiles`; **tournament** (`+tlb`, `#/tournament-leaderboard`) sorts the same column names from a SQL sum over `player_match_stats` joined to `matches` with a `tournament_id` (`TOURNAMENT_TOTALS_SQL` / `TOURNAMENT_TOTALS`). There is no tournament coins board.",
  "`economy/settings.py`: amounts and switches the owner can change live (`+eco config`), stored in `bot_settings` with config.toml as defaults.",
  "`economy/shop.py`: the cosmetic catalogue (titles, colours, badges). Coins never affect a match.",
  "Rewards (config `[economy]`): participation, win/draw/tie, per run, per wicket, fifty, hundred, five-for, hat-trick, POTM; daily (with streak bonus) and weekly.",
]);

// ── 10
doc.h1("10. Tournaments and rankings");
doc.code(`Discord command ─┐
                 ├─► TournamentManager.run() ─► actions.perform() ─► store (SQL)
website request ─┘      (permission check)        (all the rules)       │
  (web_tasks row,                                                       ▼
   polled every web_poll_seconds)   Discord effects ◄── Result.effects   cached tables
                                    (announce, roles, DMs)              read by the website`);
doc.table(["Module", "Role"], [
  ["tournament/actions.py", "The only place tournament rules live. Commands and the website both call it."],
  ["tournament/logic.py", "Pure maths: round-robins, bracket seeding, points tables with net run rate, player tables, time parsing. Unit-tested directly."],
  ["tournament/store.py", "All tournament SQL, thin and explicit."],
  ["tournament/schema.py", "The settings definition shared by +tour set and the website form."],
  ["tournament/manager.py", "Discord side: permissions (is_organizer, can_create = Administrator), roles, announcements, reminders, match hooks, web_tasks polling, table_picture()."],
  ["tournament/render.py, views.py, images.py", "Embeds and +tour help; buttons and the TournamentPanel; Pillow pictures of the table, fixtures and bracket."],
  ["commands/tournament.py", "+tour (aliases tournament, tn, tourney) and +tm."],
], [4, 8], { mono: [0] });
doc.p("Formats: league, pools then knockout, or knockout. Tournament matches are normal matches marked with `MatchInstance.tournament` (saved with the match); the lobby admits only the two teams' players and uses the tournament's rules. Drawn knockout matches use the first-innings lead by default.");
doc.h2("Rankings formula (tournament/rankings.py)");
doc.p("There are two **scopes**, worked out the same way from different lines of `player_match_stats`: **overall** (every match with stats) and **tournament** (lines whose match has a `tournament_id`, all tournaments combined). `compute_all()` runs `compute()` once per scope. In `player_rankings`, tournament rows keep the plain kind and overall rows are stored as `overall:<kind>` (`stored_kind()` / `split_kind()`), so older website code still reads the tournament tables. `table()`, `for_player()` and `counts()` take a `scope`. `+rankings` shows the overall tables and `+trank` the tournament ones; the website has a page for each (`#/rankings`, `#/tournament-rankings`).");
doc.steps([
  "**Match points.** Batting: runs × a strike-rate factor (player SR ÷ average SR of all matches in that scope, kept between 0.7 and 1.4) + 10 for a fifty, 25 for a hundred, +10% if not out. Bowling: 20 per wicket + half the runs saved against the average economy + 15 for five wickets + 20 for a hat-trick + 2 per maiden, never below 0. Both × the stage weight (knockout 1.15, semi 1.25, final 1.4) and × 1.05 for a win.",
  "**Weighted average.** Each older match counts `match_decay` (0.9) times the next; a match counts half once `half_life_days` (180) old.",
  "**Experience.** Fewer than `full_rating_matches` (8) scale the average down on a square-root curve.",
  "**Scale.** rating = 1000 × x ÷ (x + typical), where typical is everyone's average match points; about 500 is average.",
  "**All-rounders.** batting × bowling ÷ 1000, for players with both ratings.",
]);
doc.p("`refresh(db)` rebuilds `player_rankings` only when a signature (row count, newest line, totals, the `[rankings]` settings) changed, keeping previous rank (▲ ▼), best rating and best rank. It runs after every match, on start-up and via `+rerank`. The website only reads the table.");

// ── 11
doc.h1("11. Logging, errors, webhooks and status");
doc.p("`core/backend/telemetry.py` handles everything the owner needs to see.");
doc.table(["Part", "How it works"], [
  ["setup_logging()", "Console handler at `[logging] console_level`; the in-memory `BUFFER`; loggers in `quiet_loggers` (httpx, httpcore…) set to WARNING, so the per-request database lines are hidden unless something goes wrong."],
  ["bot.report_error(error, where, ctx=None, mi=None, **extra)", "The one error path (= `Telemetry.report`). Builds the context (command, message, user, server, channel, jump link, match snapshot, bot facts), saves a `bot_errors` row and posts the error webhook with a .txt file. Repeats within `error_repeat_seconds` only bump a count. Never raises."],
  ["Logged errors", "`logger.exception(...)` is reported automatically after 1.5 s unless the same exception was already reported with richer context."],
  ["Hooks", "`install()` sets bot.on_error, tree.on_error and listeners for guild join/leave and every command (activity lines for the console only). `attach_loop()` catches unhandled task errors."],
  ["Status", "`write_status()` every `status_seconds`: `bot_settings['bot.status']` (version, uptime, latency, DB latency, counts, systems) and an hourly heartbeat in `bot_uptime`."],
  ["Logs", "`flush_logs()` every 10 s writes `bot_logs`; `prune()` every 5 minutes trims logs, errors, events and uptime."],
  ["Webhooks", "URLs from `.env` (ERROR_, GUILD_, STATUS_WEBHOOK_URL); switches in `[webhooks]`. Errors, server join/leave, and bot online/offline."],
], [4, 9], { mono: [0] });
doc.p("The owner sees the same data with `+logs`, `+errors`, `+error <id>`, `+webhooks` and on the website's owner console (Status → Console, Errors, Events).");

// ── 12
doc.h1("12. Access, permissions and moderation");
doc.bullets([
  "**Whitelist** (`backend/access.py`, `[access]`): with `whitelist_enabled`, only servers allowed with `+server allow` can use the bot. Optional expiry, owner DM on join, `leave_unlisted`.",
  "**Moderation** (`backend/moderation.py`): the user blacklist (`user_blacklist`) as a global command check, and maintenance mode (`bot_settings['bot.maintenance']`) which blocks new lobbies and starts for everyone but the owner.",
  "**Command packs** (`backend/packs.py`): every command module is a pack (`PACKS` in `load.py`). The owner switches a pack, a single command or a feature (`multiplayer`) off with `+disable <name> [time] [reason]` and on with `+enable`, listed by `+packs`. Switches are stored in `bot_settings['bot.disabled']` with an optional expiry; a global check raises `CommandDisabled` for everyone but the owner. `owner`, `admin`, `diagnostics` and `help` are locked.",
  "**Prefixes** (`backend/prefixes.py`): `bot.command_prefix` returns the mentions, the global `config.prefix` and the server's own prefix from `guild_prefixes` (longest first). Server admins change it with `+prefix` (`commands/server.py`).",
  "**Permissions** (`backend/permissions.py`): `can_control` (host or captain: the toss), `can_pause`, `can_resume`, `can_set_next`. Tournament permissions in `tournament/manager.py`. Never copy a check: call these.",
  "**Owner** IDs: `owner_ids` in config.toml plus `OWNER_IDS` in .env; empty means the Discord application's owner. Owner commands use `@commands.is_owner()` and `hidden=True`.",
]);

// ── 13
doc.h1("13. Pictures");
doc.p("All pictures are drawn with Pillow from plain data and returned as PNG bytes; they never touch Discord or the database. They are rendered with `await asyncio.to_thread(...)`, and if drawing fails the text version is sent instead.");
doc.table(["Renderer", "Picture"], [
  ["ui/scorecard_image.py", "Scorecard at stumps and at the end (header plus every innings' batting and bowling)"],
  ["ui/stats_image.py", "Player stats card (+stats image) and the rankings table (+rankings)"],
  ["tournament/images.py", "Points table, fixture list, knockout bracket with lines"],
], [4, 8], { mono: [0] });
doc.p("Reuse the colours and fonts of `scorecard_image.py` and the helpers in `images.py` (`load_font`, `fit`, `to_png`). Long names must be cut with `fit`. After changing a picture, render it with sample data (long names, zeros, many rows) and look at it.");

// ── 14
doc.h1("14. The website");
doc.p("A single-page app with hash routes (`#/match/<id>`, `#/player/<id>`…) and Vercel serverless functions. No npm packages, no build step. Vercel allows **12** functions and **11 are used**: never add a file to `api/`; extend an existing one with a query parameter and put shared code in `api/_lib/`.");
doc.table(["File", "Lines", "Purpose"], F.web.map((w) => [w.path, String(w.lines), w.doc || (w.path === "index.html" ? "The page shell, navigation and the <template> text pages (About, Rules, Privacy, Terms)" : "")]), [4, 1, 9], { mono: [0], size: 17 });
doc.h2("Pages");
doc.table(["Route", "Page"], [
  ["#/", "Live matches, tournaments, recent results, leaders"],
  ["#/results, #/match/<id>", "Finished matches; full scorecard, commentary and squads"],
  ["#/leaderboard, #/tournament-leaderboard, #/rankings/<kind>, #/tournament-rankings/<kind>, #/player/<id>", "Leaders and ICC-style rankings (overall and tournament pages), player pages"],
  ["#/guide, #/guide/features, #/guide/commands[/<name>], #/guide/rules (#/rules)", "The Guide: how to play, features, every public command (from assets/guide.json), rules"],
  ["#/tournaments, #/tournament/<id>, #/dashboard, #/admin", "Tournament directory and pages; My tournaments and Manage (logged in); owner panel"],
  ["#/status, #/status/console|errors|events", "Public status page; owner console"],
  ["#/about, #/privacy, #/terms", "Text pages"],
], [6, 7], { mono: [0] });
doc.h2("Rules for website code");
doc.bullets([
  "Escape everything from the database or a user with `esc()`.",
  "Private data (logs, errors, user lists, server names) only after `auth.getSession()` and an owner check; public endpoints must not include it (there's a test).",
  "Use `{ cache: 0 }` for anything that depends on who is logged in, and `status.soft()` when reading a table an older bot may not have yet.",
  "Public commands shown on the Guide live in `assets/guide.json`; `tests/test_guide.py` fails if it lists an unknown or owner command or misses a public one.",
  "Try changes locally with `node dev-server.js` and check a narrow (mobile) window.",
]);

// ── 15
doc.h1("15. Configuration");
doc.p("Settings live in `config.toml`, each with a default in `core/config.py`. Secrets live only in `.env`. The tests use `tests/test_config.toml`.");
doc.h2(".env (secrets)");
doc.table(["Variable", "Purpose"], [
  ["BOT_TOKEN", "The Discord bot token"],
  ["TURSO_DATABASE_URL, TURSO_AUTH_TOKEN", "The database"],
  ["OWNER_IDS", "Extra owner Discord IDs (comma-separated)"],
  ["ERROR_WEBHOOK_URL, GUILD_WEBHOOK_URL, STATUS_WEBHOOK_URL", "Discord webhooks for errors, server join/leave, and bot online/offline"],
], [5, 6], { mono: [0] });
doc.p("The website has its own environment in Vercel (Turso read token, Discord OAuth client, `OWNER_IDS`): see `docs/WEBSITE_SETUP.md`.");
for (const [sec, keys] of Object.entries(F.config)) {
  doc.h2(sec === "(top level)" ? "config.toml: top level" : `config.toml: [${sec}]`);
  doc.table(["Key", "Default", "Meaning"], keys.map(([k, v, c]) => [k, k === "currency_emoji" ? "(a coin emoji)" : v, c]), [3, 2, 7], { mono: [0], size: 17 });
}

// ── 16
doc.h1("16. Commands");
doc.p(`There are ${F.public_count} public commands (all listed with usage, examples and use cases in the Player Guide and on the website's Guide → Commands) and ${F.owner_commands.length} owner commands. Commands are registered in a function per group in \`core/commands/<group>.py\` and called from \`core/load.py\`.`);
doc.h2("Public commands by group");
doc.table(["Group", "Commands"], G.categories.map((c) => [c.title, c.commands.map((x) => x.name).join(", ")]), [3, 9]);
doc.h2("Owner commands");
const OWNER = {
  owner: "List of owner tools", resetstats: "Wipe a user's match stats (coins and items kept)", forceend: "End a match now (draw, abandon, or a winner)",
  maintenance: "Block new lobbies and starts for everyone else", blacklist: "Stop a user using the bot", unblacklist: "Undo a blacklist",
  botstats: "Version, servers, uptime, latency, live matches, totals", server: "Server whitelist: list, allow, revoke, extend, info, forget, leave",
  eco: "Economy: add/remove/set, reset, view, role, config, stats", addcoins: "Shortcut for +eco add", removecoins: "Shortcut for +eco remove",
  matches: "Every active match", dump: "Debug state of a match", sync: "Sync slash commands", importprofile: "Import a HandCricket profile",
  link: "Create an invite to a server the bot is in", webhooks: "Which webhooks are set up; post a test", logs: "Recent log lines",
  errors: "Open error reports", error: "One error report in full, or mark it resolved", testerror: "Raise a harmless error to test reporting",
  rerank: "Rebuild the player rankings now",
};
doc.table(["Command", "Aliases", "What it does"], F.owner_commands.map((c) => [`+${c.name}`, c.aliases.join(", "), OWNER[c.name] || c.help]), [3, 3, 7], { mono: [0] });
doc.p("Owner-only options of public commands: `+resume force` (skip the captains' confirmation) and `+tour takeover`.");
doc.h2("Adding a command");
doc.steps([
  "Pick a name and aliases that are unique across the bot (check `docs/COMMANDS.md`; the fake bot raises on duplicates).",
  "Add it in the right `core/commands/<group>.py` with `@bot.command(name=..., aliases=[...])`. Take `*args` and parse them yourself; use `core.backend.resolve.find_user` for mentions.",
  "Use `config.prefix` in every user-facing text, never a literal `+`.",
  "Check permissions with the helpers in `permissions.py` / `manager.py`.",
  "Owner-only: `@commands.is_owner()` and `hidden=True`, and list it in `+owner`.",
  "Add tests (it replies, others are refused, edge cases). For public commands, add it to `assets/guide.json` on the website.",
  "Update `docs/COMMANDS.md`, the `+help` page, the CHANGELOG and the version.",
]);

// ── 17
doc.h1("17. Testing");
doc.p("The tests need no Discord and no internet: `tests/fakediscord` replaces discord.py (with roles, permissions, checks and gateway listeners), and a fake Turso (Hrana) server stands in for the database. `tests/harness.py` builds a `World` with a bot, a guild, channels and simulated players who answer DMs.");
doc.code(`pip install pytest python-dotenv Pillow httpx
cd tests
python -m pytest -q                       # everything (about 2 minutes)
python -m pytest -q test_rankings.py -x   # one file, stop at the first failure`);
const TESTDOC = {
  "tests/test_commands.py": "Lobby commands: create, join, leave, limits, the Join button and lock, host settings, captains, kick, swap, toss and start guards, DM refusal, scorecard and help.",
  "tests/test_economy.py": "Profiles and coins after a match, stat commands, daily, weekly, give, shop, owner coin tools, HandCricket import.",
  "tests/test_lifecycle.py": "Declarations, follow-on, stumps and the next day, draws, pause and resume, abandoning, targets and results, innings victories, no-balls, all-out limits, uneven teams.",
  "tests/test_persistence.py": "Restarts: resuming after a pause or a crash, lobbies and stumps surviving, many matches at once, one match per player, the live snapshot for the website.",
  "tests/test_scorecard_image.py": "The scorecard picture at stumps and the result, long names and full teams, and the result still posting without Pillow.",
  "tests/test_smoke.py": "A full random match from start to finish.",
  "tests/test_turso.py": "The Turso client (types, batches, errors, retrying a closed connection) and a full match on the Turso backend.",
  "tests/test_analysis.py": "Input analysis and tips, the Bat / Bowl scoreboard buttons, and +analysis before and after a match.",
  "tests/test_website.py": "Runs the website's API and tournament/login checks against the bot on the fake Turso (needs node).",
};
doc.table(["File", "Tests", "Covers"], F.tests.map((t) => [t.file.replace("tests/", ""), String(t.tests), t.doc || TESTDOC[t.file] || ""]), [3, 1, 9], { mono: [0], size: 17 });
doc.bullets([
  "The website tests (`test_website.py`) run when `node` is installed: they start the bot on the fake Turso and run `test/api_check.js` and `test/tournament_check.js`.",
  "`conftest.py` blanks the webhook variables, so tests never post to real channels.",
  "A flaky test is a bug: wait for the condition (`harness.wait_until`), never add sleeps.",
  "Every change needs a test that fails without it.",
]);

// ── 18
doc.h1("18. Running, deploying and maintaining");
doc.h2("Run the bot");
doc.code(`python -m venv .venv && .venv\\Scripts\\activate     (Windows)
pip install -r requirements.txt
copy .env.example .env          then fill in BOT_TOKEN, Turso and webhooks
python main.py`);
doc.p("The Discord application needs the Message Content and Server Members intents. The bot needs to read and send messages, embed links, attach files and use external emojis in match channels, and Manage Roles for tournament roles.");
doc.h2("Release checklist");
doc.steps([
  "All tests pass.",
  "Version bumped in `core/version.py` (patch = fixes, minor = features, major = breaking) and the CHANGELOG written for players.",
  "If there are new tables or columns, start the bot first so it creates them, then redeploy the website.",
  "Restart the bot. Running matches are saved and continue.",
  "Check the Bot online post, the website Status page, `+botstats`, and `+webhooks test` if webhooks changed.",
  "Commit each repository separately. Never commit `.env`, `*.sqlite3` or `env_web.txt`.",
]);
doc.h2("The golden rules (from MAINTAINING.md)");
doc.steps([
  "Run the tests before and after every change.",
  "Never put a secret in code, config.toml, docs, tests or a commit. A leaked webhook URL must be deleted and recreated.",
  "Numbers and switches go in config.toml with a default in core/config.py and a comment.",
  "Never lose a running match: saved state must stay loadable.",
  "Database changes are additive.",
  "One rule in one place: call the existing check, don't copy it.",
  "The website never decides permissions.",
  "Errors go through bot.report_error (with ctx or mi); never swallow an exception.",
  "Update the docs in the same change and bump the version.",
  "Keep it small: no new dependency, framework or build step without a real need.",
]);
doc.h2("Discord UI and async pitfalls");
doc.bullets([
  "Never define a method starting with one underscore on a `discord.ui.View` or `Item` subclass: discord.py uses names like `_refresh` internally (enforced by `test_discord_safety.py`).",
  "Check `interaction.user.id` before acting; answer within 3 seconds (`defer()` before slow work); disable buttons in `on_timeout`.",
  "Never block the event loop; background loops catch, log and continue; keep a reference to every task you start.",
]);
doc.h2("When something breaks in production");
doc.p("Open the error report (the webhook post, `+error <id>`, or Status → Errors on the website). It has the command, the message, the match snapshot and the traceback. Reproduce it in a test, fix it, then mark the report **Resolved**.");

// ── 19
doc.h1("19. Glossary");
doc.table(["Term", "Meaning"], [
  ["MatchInstance", "All state of one match (backend/instance.py)"],
  ["Game", "The engine object that runs a match (backend/game.py)"],
  ["active_matches", "bot.active_matches: channel ID → MatchInstance"],
  ["Snapshot", "The public JSON of a match in the matches table"],
  ["Match sheet", "The downloadable public JSON of a match (docs/MATCH_SHEET.md)"],
  ["Fixture", "A scheduled tournament match (tournament_fixtures)"],
  ["web_tasks", "Website requests queued for the bot to check and run"],
  ["Telemetry", "Logging, error reports, webhooks and status (backend/telemetry.py)"],
  ["Rep (R)", "Representative: a player with a run cap who usually can't bowl"],
  ["Fake Discord", "tests/fakediscord: a stand-in for discord.py used by the tests"],
], [3, 8]);

doc.save(OUT).then(() => console.log("wrote", OUT));
