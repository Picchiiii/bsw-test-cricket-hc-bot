# Owner guide — whitelist, economy and moderation

Everything here is for the **bot owner** only. Owners are the owner of the Discord application plus
any IDs in `owner_ids` (`config.toml`) or `OWNER_IDS` (`.env`). `+owner` shows this list in Discord.
The same controls are on the website at `/#/admin` (see `docs/WEBSITE_SETUP.md`).

## 1. Server whitelist

With `whitelist_enabled = true` (the default) the bot only runs commands in servers you have allowed.
In any other server it answers once (not on every command) with:

> 🔒 This server is **not authorised** to use the bot yet. Please ask @you to enable BSW Test Cricket here.
> Server ID: `1234…`

Set `[access] contact` in `config.toml` to replace the mention with your own text
("DM @name or join discord.gg/…").

| Command | What it does |
|---|---|
| `+server list` | Every server the bot is in, and every listed server, with its access |
| `+server allow` | Allow the server you are in, no end date |
| `+server allow <server id> [days] [note]` | Allow by ID. `days` makes it time-limited, e.g. `+server allow 1234 30 monthly plan` |
| `+server extend <server id> <days>` | Add days (from today if it already ran out) |
| `+server revoke [server id] [reason]` | Turn access off (the row is kept, marked blocked) |
| `+server forget <server id>` | Remove the row completely |
| `+server info [server id]` | Access, expiry, note, member count |
| `+server leave <server id>` | Make the bot leave a server |
| `+server whitelist on\|off` | Enforce the whitelist, or let every server in (remembered across restarts) |

Details that matter when you sell access:

* **Expiry is automatic.** When the date passes, commands stop and the server sees "access has expired".
* **You are told about new servers.** When the bot is added to an unlisted server you get a DM with the
  server name, ID and the exact `+server allow` command. (`notify_owner_on_join`, `leave_unlisted` in `config.toml`.)
* **You are never blocked.** Owner commands and `+ping` work everywhere.
* **DMs:** a user can use commands in the bot's DMs only if they share an allowed server with it.
* **Running matches** in a server whose access ends keep their state, but nobody can issue commands
  until you allow the server again.
* **The website** refuses tournament management for servers that are not allowed.

## 2. Economy control

| Command | What it does |
|---|---|
| `+eco add @user <amount> [reason]` | Add coins |
| `+eco remove @user <amount> [reason]` | Take coins (never below zero) |
| `+eco set @user <amount> [reason]` | Set the exact balance |
| `+eco reset @user` | Back to the starting balance |
| `+eco view @user` | Balance and the last transactions |
| `+eco role @role <amount> [reason]` | Pay everyone who has a role |
| `+eco stats` | Wallet count, coins in circulation, richest players |
| `+eco config` | Show every amount and switch |
| `+eco config <name> <value>` | Change one, e.g. `+eco config daily 500`, `+eco config give_enabled off` |
| `+eco config reset <name>` | Back to the value in `config.toml` |

Users can be given as a mention or an ID. Every change is written to the `transactions` ledger with
your ID and the reason, so the ledger always adds up to the balance.

**Switches** (all on by default): `daily_enabled`, `weekly_enabled`, `give_enabled`, `shop_enabled`,
`match_rewards_enabled`. To make the economy **owner-distributed only**, switch off `daily_enabled`,
`weekly_enabled`, `give_enabled` and `match_rewards_enabled` — then coins exist only where you put them.

**Amounts** you can change live: `start_balance`, `daily`, `daily_streak_bonus`, `daily_streak_cap`,
`weekly`, `participation`, `win`, `draw`, `tie`, `per_run`, `per_wicket`, `fifty`, `hundred`,
`five_wickets`, `hattrick`, `potm`, `min_balls_for_rewards`. Changes are stored in the database, apply
immediately and survive restarts; `config.toml` holds the defaults.

**Tournament prizes** create coins, so only you can set them, per tournament:
`+tour set prize_champion 5000`, `prize_runner_up`, `prize_mvp`, `prize_participation`. They are paid
once, automatically, when the tournament finishes.

## 3. Other owner commands

`+owner` lists everything below.

| Command | What it does |
|---|---|
| `+resetstats @user [@user …] [confirm]` | Wipes **all** match statistics of each user: the career profile (runs, wickets, results, highs, POTM, match log) and every per-match line, so friendly, tournament and per-tournament figures go too. Tournament tables/leaderboards they appeared in are rebuilt. **Coins, shop items, titles and the description are kept.** Asks Yes/Cancel first unless `confirm` is added. Can't be undone. |
| `+forceend draw\|abandon\|A\|B [#channel or match id]` | Ends a match now. `A`/`B` = that team wins ("decision"), `draw` = drawn; both record stats, coins and (for tournament fixtures) the result. `abandon` records nothing. Without a channel it acts on the match in this channel. |
| `+maintenance on [reason]` • `+maintenance off` • `+maintenance` | Maintenance mode: nobody but you can create a lobby or start a match; running matches carry on. Survives restarts. |
| `+blacklist @user [reason]` • `+blacklist list` • `+unblacklist @user` | A blacklisted user can't use any command (they're told once a minute at most). Bot owners can't be blacklisted. Survives restarts. |
| `+packs` • `+disable <pack\|feature\|command> [30m\|2h\|1d] [reason]` • `+enable <name\|all>` | Switch commands off for everyone except you, for example while you fix something. A **pack** is one group of commands: `players`, `host`, `match`, `economy`, `tournament`, `squad`, `live`, `rankings`, `server`, `analysis`. A **feature** is `multiplayer` (creating multiplayer matches). Or name one command: `+disable lb`. Add a time (`30m`, `2h`, `1d`) and it switches back on by itself. Players are told it is off, with your reason (once a minute at most). The owner packs (`owner`, `admin`, `diagnostics`, `help`) can't be switched off. Survives restarts. Matches in play carry on, but a switched-off command doesn't work inside them either: don't switch off `match` or `players` during a match unless you mean to. |
| `+botstats` | Version, servers, uptime, gateway and database latency, matches in play / paused, lobbies, players in games, matches this week and all time, running tournaments, and the maintenance / blacklist / whitelist switches. |
| `+resume force` | Resume a paused match or start the next day without waiting for both captains. |
| `+tour takeover` | Become the host of this server's tournament (the old host stays an organiser). |
| `+matches` • `+dump` • `+sync` • `+importprofile @user` | Every active match • state of the match in this channel • register the slash commands again (the bot does it at start-up; the only one is `/talk`) • merge a HandCricket profile JSON. |

The bot owner also counts as a captain for `+np` and `+sub`, and can `+pause` / `+resume` any match.

## 3a. Webhooks, logs and the status page

### Setting up the webhooks

1. In your own (private) server, make a channel for each kind of post, for example `#bot-errors` and `#bot-servers`. You can also use one channel for all of them.
2. In each channel, open **Edit Channel → Integrations → Webhooks → New Webhook**, then press **Copy Webhook URL**.
3. Paste each URL into `.env`:

   ```
   ERROR_WEBHOOK_URL="https://discord.com/api/webhooks/…"    # errors, with full context
   GUILD_WEBHOOK_URL="https://discord.com/api/webhooks/…"    # the bot joined / left a server
   STATUS_WEBHOOK_URL="https://discord.com/api/webhooks/…"   # the bot started / shut down (optional)
   ```

4. Restart the bot, then run `+webhooks test` in Discord. Each channel should get a test post.

A webhook URL works like a password for that channel: keep it in `.env` and never in `config.toml` or git. If one leaks, delete the webhook in Discord and make a new one.

### What each post contains

| Webhook | Post |
|---|---|
| Errors | Error type and message. Where it happened. The command and the exact message that caused it, with a jump link. The user, server and channel (names and IDs). The match in that channel (ID, phase, score and situation, teams, tournament). Bot version, uptime, host, Python and discord.py. The end of the traceback. A `.txt` file with the **full traceback and every bit of context**. The footer gives the error number, which is the same number the user saw. |
| Servers | **➕ Joined** or **➖ Left**: server name, ID, owner, members, created date, whitelist state, how many servers the bot is in now and, on leave, how long it was there |
| Status | **🟢 Bot online** (servers, matches restored, latency, versions) and **🔴 shutting down** (uptime, matches saved) |

The same error again within `error_repeat_seconds` (5 minutes) is counted instead of posted again, so a broken button can't flood the channel. Errors are always saved to the database, even with no webhook set up.

`config.toml` → `[webhooks]`:

| Key | Default | Meaning |
|---|---|---|
| `errors`, `guilds`, `status` | `true` | Turn each kind of post on or off |
| `error_repeat_seconds` | `300` | A repeat within this time is counted, not posted |
| `ping_owner_on_error` | `false` | Mention the bot owner(s) in error posts |

### The terminal

The bot no longer prints a line for every database request (`httpx: HTTP Request: POST …`). Those libraries now only print warnings and errors, so the terminal shows the bot's own messages and real problems.

`config.toml` → `[logging]`:

| Key | Default | Meaning |
|---|---|---|
| `console_level` | `"INFO"` | Lowest level printed: `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `quiet_loggers` | `["httpx", "httpcore", "urllib3", "PIL", "aiohttp.access"]` | Libraries that only show warnings/errors. Remove `"httpx"` to see the database requests again |
| `store_level` | `"INFO"` | Lowest level saved for the website console |
| `keep_log_lines` / `keep_errors` | `3000` / `500` | How many log lines / error reports the database keeps |
| `log_commands` | `true` | Save one line per command used (console only, never printed in the terminal) |
| `status_seconds` | `60` | How often the bot updates the status page |

### Status page and owner console (website)

* **`/#/status`** is public: overall state, uptime, version, latency, servers, matches, each system, 90-day uptime bars and recent restarts. It shows no server names, hosts or error text.
* Log in on the website with your Discord account (your ID must be in the website's `OWNER_IDS`) to get the extra tabs:
  * **Console:** the log, live.
  * **Errors:** full reports, with Resolve / Reopen.
  * **Events:** starts, shutdowns, reconnects, and servers joined or left.
  * **Bot process:** host, PID, memory, versions, webhooks.
* "Bot offline" means no heartbeat for 3 minutes. The uptime bars count heartbeats per hour.

### Discord commands for the same data

| Command | What it does |
|---|---|
| `+webhooks` • `+webhooks test [errors\|guilds\|status]` | What is set up • send a test post |
| `+logs [count] [info\|warning\|error] [words]` | Recent log lines from memory (a file when long) |
| `+errors [all]` • `+error <id> [resolve]` | Open error reports • one report in full (file) or mark it resolved |
| `+testerror` | Raise a harmless error, to check the whole path: reply, webhook, website |
| `+rerank` | Rebuild the overall and tournament rankings now (normally automatic, after every match) |

### Prefixes and the database connection (`config.toml`)

| Key | Default | Meaning |
|---|---|---|
| `prefix` | `"+"` | The global prefix. It works in every server, and the help pages show it |
| `max_prefix_length` | `5` | Longest custom prefix a server admin can set with `+prefix <new>` |
| `[database]` `retries` | `2` | Turso closes idle connections. A request sent on a closed connection ("Server disconnected without sending a response") is sent again this many times before it counts as an error |
| `[database]` `keepalive_seconds` | `5` | The bot closes its own idle connections after this many seconds, before Turso does |

Server admins (Administrator permission) set their server's own prefix with `+prefix <new>` and remove it
with `+prefix reset`. The global prefix keeps working in that server, and so does mentioning the bot. Custom
prefixes are stored in the `guild_prefixes` table. The bot owner can change any server's prefix too.

## 4. Reps, substitutes, bot players, analysis and the match sheet (`config.toml` → `[game]`)

These are the defaults for every friendly match. Hosts can change the rep and substitution values for
their own match with `+settings`, and tournaments have their own copies (`docs/TOURNAMENTS.md` §4).

| Key | Default | Meaning |
|---|---|---|
| `last_man_bats` | `true` | Classic matches: `true` = the last batter bats alone, `false` = the innings ends with one batter left |
| `multi_last_man_bats` | `false` | The same rule for **multiplayer** matches (`+create multi`, two batters bat together). `false` = the innings ends when one batter is left; `true` = they bat on alone. Hosts change either per match with `+settings last_man_bats 1` / `0` |
| `multi_enabled` | `true` | `false` = nobody can create multiplayer matches. To switch it off without a restart: `+disable multiplayer` |
| `rep_run_cap` | `30` | Most runs a representative (R) may score in one innings (0 = no cap) |
| `rep_can_bowl` | `false` | Whether reps may bowl |
| `rep_retire_counts_wicket` | `true` | A rep reaching the cap is *retired out* (wicket); `false` = *retired not out* |
| `max_reps_per_team` | `0` | Most reps per team (0 = no limit) |
| `scoreboard_resend_seconds` | `20` | When the score changes the live scoreboard is re-sent at the bottom of the channel (old one deleted), at most this often. Between re-sends it is edited in place |
| `next_player_timeout` | `20` | Seconds the batting captain has to pick the next batter after a wicket (if nobody was chosen with `+np`); then the next player in the list goes in |
| `resume_confirm_seconds` | `120` | Time both captains have to confirm a `+resume` / next day before the request expires |
| `sub_confirm_seconds` | `60` | Time the incoming player has to press Accept or Decline on a `+sub` request |
| `afk_max_strikes` | `3` | Missed balls (in total per innings) before an AFK batter retires / an AFK bowler is replaced; the second time it's out (AFK), never the bowler's wicket / banned from bowling for the innings |
| `recent_matches_kept` | `200` | Finished matches kept in memory so `+scorecard` and the like still work in their channel right after the result. The oldest is dropped first; older matches are still found by match id from the database |
| `talk_cooldown_seconds` | `10` | Seconds a captain waits between two `+talk` / `/talk` messages |
| `talk_max_chars` | `500` | The longest `+talk` / `/talk` message |
| `squad_check_seconds` | `60` | When play resumes (next day / after a pause) the bot shows both squads for this long so captains can `+sub` absent players; **Start play** or `+resume` starts sooner. 0 = off |
| `subs_during_match` | `true` | Allow `+sub` after the start (always allowed in the lobby) |
| `max_subs_per_team` | `0` | Most substitutions per team per match (0 = no limit) |
| `cpu_enabled` | `true` | Allow bot players (`+ab` / `+addbot`, also `+cpu add`) in friendly lobbies |
| `cpu_delay` | `1.0` | Seconds a bot "thinks" before each pick (0 = instant) |
| `cpu_matches_count` | `false` | `false`: a match with a bot records no stats and pays no coins (no farming). `true`: the humans are recorded and paid. The humans' picks are saved for `+analysis` either way |
| `analysis_matches` | `50` | How many of a player's most recent finished matches `+analysis` looks at |
| `analysis_min_balls` | `12` | Fewest inputs before `+analysis` gives tips |
| `match_sheet_file` | `true` | Post `match_<id>.json` after every finished match |
