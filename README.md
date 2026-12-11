# BSW Test Cricket — Discord bot + website

Test-match hand cricket for Discord: two teams of up to 11, four innings, multiple days, declarations,
the follow-on, live scorecards, career stats and a coin economy — plus **tournament mode**
(teams, pools, fixtures, points tables, knockout brackets, tournament stats), a **server whitelist**
and **owner-controlled economy**, and a website with live scores, tournament pages and Discord login.

## What's in the box

| Area | What it does | Read more |
|---|---|---|
| Matches | Lobby → toss → four innings over several days, saved after every ball | `docs/PLAYER_GUIDE.md` |
| **Multiplayer mode** | `+create multi`: two batters bat together; odd runs and the end of an over swap the strike; the non-striker gets a DM every ball; partnerships; classic and multiplayer stats and leaderboards | `docs/PLAYER_GUIDE.md` §4a |
| **Reps, subs & CPUs** | Representatives (R) with a run cap (default 30) who can't bowl; substitutes from the squad (bench / tournament roster), even mid-match; CPU players for friendlies | `docs/PLAYER_GUIDE.md` §5a–5c |
| **Match sheet** | `match_<id>.json` with all public match data, posted after every result (`+matchsheet`) | `docs/MATCH_SHEET.md` |
| **Tournaments** | One tournament per server: registration, teams, pools, fixtures, table, bracket, roles, stats; PNG pictures of the table, fixtures and bracket; a button panel; creating needs Administrator | `docs/TOURNAMENTS.md` |
| **Server whitelist** | Only servers you allow can use the bot; optional expiry dates | `docs/OWNER_GUIDE.md` |
| **Owner economy** | Add / remove / set anyone's coins, pay a role, change every amount, switch features off | `docs/OWNER_GUIDE.md` |
| Website | Live scoreboard, results, player pages (friendly/tournament split), leaderboards, **Guide (how to play, features, every command, rules)**, **tournament section with bracket line diagram, Discord login, manage + owner panels** | `docs/WEBSITE_SETUP.md` |
| **Live match control** | Scoreboard that follows the chat, `+np` next player, resume confirmed by both captains, AFK rule (total misses), DMs with the match situation, lobby buttons | `docs/PLAYER_GUIDE.md` |
| **Match info** | `+mstats` `+timeline` `+prevovers` `+h2h` `+comm` `+squads` `+required`, `+pl` with the match link | `docs/COMMANDS.md` §3 |
| **Stats** | Overall / friendly / tournament / per-tournament / past matches (`+stats`), **stats picture card**, `+compare` | `docs/COMMANDS.md` §4 |
| **Rankings & leaderboards** | ICC-style batting / bowling / all-rounder rankings and leaderboards, **overall** (every match) and **tournament** (all tournaments combined) (`+rankings` / `+trank`, `+lb` / `+tlb`, `+myrank`, separate website pages) | `docs/PLAYER_GUIDE.md` (Rankings) |
| **Webhooks & monitoring** | Error reports with full context, server join/leave and start/stop posts to your channels; quiet terminal; public **status page** and an owner-only **console** (live log, errors, events) on the website | `docs/OWNER_GUIDE.md` §3a |
| **Owner tools** | `+resetstats`, `+forceend`, `+maintenance`, `+blacklist`, `+botstats`, `+tour takeover`, **`+disable` / `+enable` / `+packs`** (switch command packs, single commands or multiplayer off for a while) | `docs/OWNER_GUIDE.md` |
| Every command | Aliases, usage and who may use it | **`docs/COMMANDS.md`**, and the website's **Guide → Commands** |
| **Guides to read or print** | A Player Guide and a Developer Guide, each as Word and PDF | **`docs/reads/`** |
| Version history | What changed in each version (now **2.5.0**) | **`docs/CHANGELOG.md`** |
| **Working on the code** | Rules for people and AI assistants changing this project | **`MAINTAINING.md`** |
| What changed in the code | Every module, table and design decision | `docs/IMPLEMENTATION.md` |

```
bsw/
├─ main.py                 entry point (logging set-up, then the bot)
├─ MAINTAINING.md          how to change the code safely (for people and AI); CLAUDE.md points here
├─ config.toml             prefix, game rules, economy amounts, owner IDs, whitelist, tournament loops
├─ .env.example            secrets template (copy to .env)
├─ core/
│  ├─ init.py              bot creation, DB init, whitelist, tournament manager, restore saved matches
│  ├─ load.py              registers all command groups
│  ├─ backend/             match engine + access.py (whitelist) + resolve.py (mentions → members)
│  │                       + cpu.py (CPU players) + match_sheet.py (JSON match sheet)
│  │                       + telemetry.py (logging, webhooks, error reports, status heartbeat)
│  ├─ commands/            host, players, match, squad (sub/setrep/cpu), live (np, mstats, timeline…),
│  │                       economy (stats, compare), tournament, help, owner, admin (owner tools), error,
│  │                       rankings (+rankings/+myrank), diagnostics (+webhooks/+logs/+errors)
│  ├─ economy/             profiles, match recording, shop, settings.py (owner-editable amounts)
│  ├─ tournament/          schema (settings) • logic (fixtures/tables) • store (SQL) • actions (rules)
│  │                       manager (Discord side, website queue) • render (embeds) • views (buttons)
│  │                       • images (table/fixtures/bracket PNGs) • rankings (ICC-style ratings)
│  └─ ui/                  theme, scorecard cards & image, match_info, player_stats, stats_image, paginator
├─ website/                the website repository (Vercel: static pages + /api serverless functions)
├─ tests/                  simulated-Discord test suite (116 tests)
└─ docs/                   guides (see the table above)
```

## 1. Run the bot

Requirements: Python 3.11+.

```bash
pip install -r requirements.txt
cp .env.example .env          # fill in BOT_TOKEN and the Turso variables
python main.py
```

Discord Developer Portal → your application → **Bot**: enable **Message Content Intent** and
**Server Members Intent**. Invite the bot with: View Channels, Send Messages, Embed Links, Attach
Files, Read Message History, Add Reactions, Use External Emojis, and **Manage Roles** (only needed if
tournaments should hand out roles — put the bot's role above the roles it assigns).

**First start checklist**

1. The **whitelist is on by default**. In your own server type `+server allow` — until you do, nobody
   except you can use the bot there. (`whitelist_enabled = false` in `config.toml` turns this off.)
2. If the bot is owned by a team, or you want more owners, put the user IDs in `owner_ids`
   (`config.toml`) or `OWNER_IDS` (`.env`).
3. `+owner` lists the owner commands, `+help` the player commands, `+tour help` the tournament ones.
4. Optional: paste Discord webhook URLs into `.env` (`ERROR_WEBHOOK_URL`, `GUILD_WEBHOOK_URL`,
   `STATUS_WEBHOOK_URL`) to get error reports and server join/leave posts in your own channels, then
   `+webhooks test` (see `docs/OWNER_GUIDE.md` §3a).

The custom number emojis in `core/ui/theme.py` are the bot's own application emojis. For a different
bot application, upload `core/assets/images/emojis/*.png` as application emojis and paste the new
IDs, or set `use_custom_emojis = false`.

### Database

* **Turso (production, needed for the website):** set `TURSO_DATABASE_URL` and `TURSO_AUTH_TOKEN`
  (read-write) in `.env`. Tables and new columns are created automatically on start-up — updating
  from the previous version needs no manual migration.
* **Local SQLite (development):** leave the Turso variables empty — the bot uses `bsw.sqlite3`.

## 2. Deploy the website

Full steps, including Discord login: **`docs/WEBSITE_SETUP.md`**. Short version:

1. Vercel → **Add New → Project**, framework *Other*, no build command. The site is in
   `website/BSW Test Cricket Bot Website` (its own git repository): import that repository with an empty
   root directory, or use that folder as the root directory.
2. Environment variables: `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN` (read-only), `TURSO_WRITE_TOKEN`
   (read-write), `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET`, optional `OWNER_IDS`.
3. Discord Developer Portal → OAuth2 → add the redirect `https://<your-site>/api/auth`.
4. Put the site address in `config.toml` → `website_url`.
5. Open `https://<your-site>/api/health` — it reports anything that is still missing.

Without the Discord variables the site still works exactly as before (live scores, stats and public
tournament pages); only login, management and the owner panel are hidden.

## 3. Run the tests

discord.py is not needed — the tests use a fake Discord layer (`tests/fakediscord`) with simulated
players, captains, roles and permissions, a fake Turso server, and (for the website) Node.

```bash
pip install pytest python-dotenv
cd tests && python -m pytest -q
```

## 4. Commands at a glance

| Who | Commands |
|---|---|
| Everyone | `+help` • `+create` (`+create multi`) `+mode` `+join` `+toss` `+start` … • `+profile` `+lb` `+daily` `+shop` • `+matchsheet` |
| During a match | `+np @player` (captains) • `+pause` / `+resume` (both captains confirm) • `+mstats` `+timeline` `+po` `+h2h` `+comm` `+squads` `+required` `+strike` `+partnership` `+pl` |
| Stats | `+stats [@user] [overall\|friendly\|tournament\|tours\|matches\|classic\|multi] [image]` • `+rankings` • `+trank` • `+myrank` • `+compare @a @b` • `+matchlog` • `+lb` • `+tlb` |
| Reps & subs | `+join rep` • `+sub <out> <in> [rep]` (that team's captain or the bot owner, Yes/No check, never the opponent's players) • `+tour subs on\|off` • `+setrep` • `+settings rep_run_cap 30` |
| CPU players | `+cpu add [A\|B] [n]` • `+cpu remove <name\|all>` (host, friendly lobbies) |
| Tournaments | `+tour` (overview) • `+tour panel` (buttons) • `+tour table` / `fixtures` / `bracket` (with pictures) • `+tour help` • `+tm <match number>` marks a lobby as a tournament match |
| Organisers | `+tour create` (Administrator) `set` `open` `start` `schedule` `result` `walkover` `end` … |
| Bot owner | `+owner` • `+server allow/revoke/extend/list` • `+eco add/remove/set/role/config` • `+resetstats` `+forceend` `+maintenance` `+blacklist` `+botstats` • `+packs` `+disable` `+enable` • `+webhooks` `+logs` `+errors` `+error <id>` `+testerror` `+rerank` • `+tour takeover` • `+resume force` |

`+t` was already the toss, so the tournament command is `+tour` (also `+tournament`, `+tn`).
