# Changelog

The bot's version is in `core/version.py`, and `+botstats` shows it. Each command is described in `docs/COMMANDS.md`.

---

## 2.6.0 — 2026-12-12

### New

- **`+talk` and `/talk`: captains talk to their players in private.** During an innings a captain can DM
  their own players in action: their batter (both batters in multiplayer) when the team bats, their bowler
  when it bowls. Example: `+talk rotate the strike, no risks`. The channel only sees "**Sam** (captain) sent
  a message to their batter", never the text. With the slash command `/talk` the reply is shown only to you;
  with `+talk` the bot deletes your message if it has **Manage Messages**. One message every 10 seconds.
- **Captains can rename their own team.** `+ctn A Lions`, or just `+ctn Lions` for your own team. The
  host can still rename both teams.
- **`+swap` by number.** `+swap 1 5` swaps the 1st player of Team A with the 5th of Team B (the numbers in
  the lobby list). Mentions still work, and `+swap @Ravi 2` swaps Ravi with the 2nd player of the other team.
- **`+pl` in the lobby shows the lobby buttons** (Join, Leave, Lock, Toss, Start…), the same as when the
  match was created. Only the newest lobby card keeps the buttons; older ones lose them.
- **DMs when your part of play stops.** The bowler gets a DM when their over is done (or when they're taken
  off mid-over). The batters and the bowler in action get a DM when the innings ends (all out, declared,
  target chased…), at stumps and if the match is abandoned.

### Changed

- **No-balls: the batter's number counts too.** A no-ball is now +1 **plus the number the batter picked**.
  Example: bowler 0, batter 4 → **5 runs**: 1 extra and 4 to the batter (a four in their figures). The
  bowler concedes all 5. The ball is still bowled again, and the batter still can't be out. In multiplayer,
  an odd number off a no-ball swaps the strike. If the batter doesn't answer, it's only an AFK, with no
  no-ball run (as before).
- **Old scoreboards lose their buttons.** When the live scoreboard is sent again, the old one's buttons
  stop working and are removed. The last scoreboard of each innings stays in the channel as a record,
  without buttons.

### For server owners

- New settings in `config.toml` → `[game]`: `talk_cooldown_seconds` (default `10`) and `talk_max_chars`
  (default `500`).
- `/talk` is the bot's first slash command. The bot registers it when it starts (or run `+sync`). It may
  take a few minutes to show in Discord.

---

## 2.5.2 — 2026-12-12

### Changed

- **Multiplayer: 4 dots per over for both batters together.** Before, each batter had their own four dots,
  so two batters could play dots for a whole over just by taking a single in between. Now the over has 4
  dots, shared by both batters. The **5th dot in the over is out**, whoever plays it, and a new batter
  carries on with the over's count. The count starts again at 0 every over.

  Example: A plays 2 dots, takes a single, then B plays 2 dots. That's 4 for the over, so B's next dot is
  out.

  The ball DM and `+strike` show the over's count ("Dots this over (both batters): 3/4"). Classic matches
  are unchanged: each batter has their own four dots, and a new batter starts at 0.

---

## 2.5.1 — 2026-12-12

Bug fixes from a full test and security review. Gameplay rules are unchanged.

### Fixed

- **A match can't start twice.** Two `+start` commands at the same moment (or a double click on **Start**)
  started two games in one channel, and the score could jump between them. Now the second one is told
  "The match is already starting." If a start fails (for example during maintenance), `+start` works again.
- **The toss can't be redone.** Once the toss is decided, `+toss` says who bats first instead of starting a
  new toss, and two `+toss` at once open only one toss. If nobody answers the toss in time, `+toss` can be
  run again. A new captain after the toss still gets a fresh toss, as before.
- **Odd digits in a DM pick.** A character like `²` that looks like a digit could crash a match or count as
  AFK. Now the bot answers "Only numbers from 0 to 6 count" and waits for a real pick. Digits from other
  scripts that are real numbers (like `٣` = 3) are read as that number.
- **Buying twice at once.** Sending `+buy` twice very fast could charge you twice for one item. Each
  purchase now finishes before the next one starts.
- **No accidental mass pings.** Nothing the bot sends can ping `@everyone`, `@here` or roles, even if a
  player's name or team name contains them. Tournament announcements still ping the role set up for them.
- **Team names** set with `+ctn` are stored as typed, without backslashes, and characters that break
  formatting (`` ` * ~ | \ < > @ ``) are removed. Long names are cut to 32 characters.
- **"1 wickets", "1 runs".** The match situation now says "1 wicket" and "1 run".
- **Deleted match channel.** If a match's channel is deleted while the bot is offline, the match is now
  closed as *abandoned* on the website instead of staying "live" for ever.
- **Bot restart during a network problem.** A saved match is no longer thrown away because Discord
  couldn't be reached for a moment at start-up. It is tried again on the next start.
- **Bot removed from a server.** Running matches in that server are abandoned straight away; matches in
  other servers carry on.
- **Long-running bot memory.** Finished matches are no longer kept in memory for ever (see
  `recent_matches_kept` below), and the save queue forgets finished matches.
- **Faster saving.** The save queue waited by checking every few milliseconds; it now waits quietly. This
  used a lot of CPU when many matches ran at once.

### Website

- `/api/health` (the setup check) now shows only `set` or `MISSING` for each setting, never part of the
  database address, and no longer shows the server's Node version. Its database write test runs at most
  once a minute.
- The site can no longer be shown inside another site's frame.
- `node dev-server.js` (local testing only) now serves only the site itself, never other files in the
  folder, and only on this computer (`127.0.0.1`).

### For server owners

- New setting `recent_matches_kept` in `config.toml` → `[game]` (default `200`): how many finished
  matches stay in memory so `+scorecard` works in their channel right after the result.
- `requirements.txt` now asks for versions of `aiohttp`, `Pillow`, `h11`, `httpx` and `python-dotenv` with
  known security fixes. Run `pip install -r requirements.txt` when you update.
- Docs: the player guide's `+sub` line now says "that team's captain or the bot owner", as the bot does.

---

## 2.5.0 — 2026-12-11

### New

- **Multiplayer mode: two batters bat together.** Create one with `+create multi` (or switch a lobby with
  `+mode multi`; the host only, before the start). Every rule is the classic one, except:
  - The batting captain picks **two openers**. The first is on strike, the second waits at the other end.
  - Only the batter **on strike** gets the ball DM. **Odd runs** (1, 3, 5) swap the strike, and so does the
    **end of every over**.
  - The batter at the other end gets a DM after every ball, saying what happened and whether they face next.
  - When a batter is out, the new batter comes in **on strike**.
  - Each batter has their own dot count for the over (a 5th dot is still out).
  - **Last batter:** by default the innings ends when one batter is left (they have nobody to bat with). The
    host can let them bat on alone with `+settings last_man_bats 1`. The starting value comes from
    `multi_last_man_bats` in `config.toml` (default `false`).
  - Each team needs at least 2 players.

  The live scoreboard, `+players`, `+squads`, the over summary and the website show both batters (* = on
  strike) and the partnership. Scorecards list every partnership.
- **Multiplayer stats everywhere.** Every match now records its mode. Career totals (`+profile`, `+lb`)
  still count every match, and you can now look at one mode:
  - `+lb runs multi` / `+lb runs classic`, and the same on `+tlb`.
  - `+stats multi` / `+stats classic`, or the new **Classic** and **Multiplayer** buttons on `+stats`.
  - `+compare @a @b multi`.
  - `+matchlog` and past matches mark multiplayer matches with 👥.
  - The website shows a **👥 Multiplayer** badge on matches, both batters and partnerships on the match
    page, and **All matches / Classic / Multiplayer** tabs on the leaderboards.
  - Tournaments have a new **Match mode** setting (`+tour set match_mode multi`).
- **New commands:** `+mode` (the two modes, and the host's switch), `+strike` (who is on strike, the
  non-striker, the bowler and the dots this over) and `+partnership` (`+pship`, every partnership of the
  innings).
- **Owner: switch commands off.** `+disable <pack|feature|command> [time] [reason]` switches off a whole
  group of commands, one command or a feature for everyone except you. For example: `+disable economy 2h
  fixing coins`, `+disable lb`, `+disable multiplayer`. `+enable <name>` (or `+enable all`) switches it back
  on, and a time such as `30m`, `2h` or `1d` switches it back on by itself. `+packs` lists every pack and
  what is off. Players who use a switched-off command are told why (once a minute at most). Owner tools can
  never be switched off. The switches survive restarts.

### Changes

- The database gets a new `matches.mode` column. **Start the bot once before redeploying the website**, so
  the column exists.

---

## 2.4.0 — 2026-12-11

### New

- **Separate overall and tournament rankings.** Each has batting, bowling and all-rounder tables:
  - **Overall rankings**, from every match, friendlies and tournaments: `+rankings`, `+rankings bowl`.
  - **Tournament rankings**, from every tournament match in history, all tournaments combined: `+trank`, `+trank bowl`.

  `+myrank` shows your place in both, and player pages on the website show both.
- **Separate overall and tournament leaderboards.** `+lb runs` is everyone's career, as before. The new `+tlb runs` adds up every tournament match in history. All categories work there, except coins.
- **A Leaderboards menu on the website** with four pages: **Leaderboard**, **Tournament leaderboard**, **Player rankings** and **Tournament rankings**. Old links still work.
- **`+np` opens a menu.** `+np` with no player sends the captain the menu for their side (the next batter or the next over's bowler), so you can pick from the list. `+np @player` works as before.
- **Change settings with buttons.** Under `+settings` the host can press **⚙️ Change a setting**. Only the host sees a button for each setting; pressing one opens a form with the current value. Type the new value and press **Submit**. If the value is wrong, only the host is told why. If it's right, the bot replies to the settings message, for example "⚙️ @Sam changed **rep_run_cap** to **50**", and the list updates. `+settings <name> <value>` still works.

### Fixes

- **`+web` gives the match's website link.** Type `+web` (or `+website`) in a match channel to get the
  link to that match's page, with an **Open match page** button. Anywhere else, even in DMs, it gives the link
  of the match you are playing in. It no longer clashes with `+t` (the toss).
- **The website always loads the new look after an update.** Browsers keep the site's files for an hour, so
  just after an update a page could show the new menu with the old styling. The files are now tied to the bot
  version, so a new release always loads together.
- **A rep's runs no longer count for their own stats.** A representative's runs still count for the team and stay on the scorecard. But they no longer go into the rep's career runs, average, highest score, fifties, coins, leaderboards or rankings, and neither do their balls, outs or ducks. A rep's bowling (if reps may bowl) still counts. Matches recorded before this update are not changed.

---

## 2.3.0 — 2026-12-11

### New

- **Bot players: `+ab` (`+addbot`).** The host adds bot players to a friendly lobby. They are named **Bot 1**, **Bot 2** and so on. `+ab B 3` adds three to Team B. `+rb Bot 2` (`+removebot`) takes one out, and `+rb all` takes them all out. The older `+cpu add` / `+cpu remove` still work.
- **Captains can do the toss.** The host or either captain can type `+toss` or press **Toss**.
- **Server prefixes.** `+` works in every server. A server admin (Administrator) can add the server's own prefix with `+prefix !`, and remove it with `+prefix reset`. `+prefix` shows the prefixes. The global `+` keeps working, and so does mentioning the bot.
- **Substitutes must accept.** After `+sub <out> <in>`, the player coming in gets **Accept** and **Decline** buttons. Nothing changes until they accept. The captain who asked can press **Cancel**. Bot players don't need to accept.
- **Bat and Bowl buttons on the live scoreboard.** They show the last 6 inputs of the batter or bowler in now: what they picked, what the other player picked, and what happened, with the wicket ball marked. Only the person who pressed sees the list.
- **`+analysis` (`+an`).** It looks at the numbers you pick: how often you pick each one, the runs and outs on each, your favourite number, how often you repeat your last number, "after a 6 you go 4" patterns, your style, and tips. `+an @Sam bowl` shows Sam's bowling, and `+an match` looks at this match only. Picks are saved from the end of each match from this version on.

### Fixes

- **"Server disconnected without sending a response" warnings.** Turso closes idle connections, and the bot sometimes sent a request on one that was already closed, so the tournament loops logged `RemoteProtocolError`. The bot now sends such a request again (up to 2 times, `[database] retries`), and closes its own idle connections first (`keepalive_seconds`).

---

## 2.2.0 — 2026-12-11

### Guide on the website

- A new **Guide** section replaces the Rules link in the website menu. It has four tabs:
  - **How to play** (`/#/guide`): twelve steps from adding the bot to your first result, with tips.
  - **Features** (`/#/guide/features`): everything the bot does, in short.
  - **Commands** (`/#/guide/commands`): every command players, hosts, captains and tournament organisers can use, with usage, other names, who can use it, when it's useful, how to use it, examples and tips. Search it, or filter by group. `/#/guide/commands/declare` opens one command. Bot-owner commands are not listed.
  - **Rules** (`/#/guide/rules`): the full rules. Old `/#/rules` links still work.

### Guides to read or print

- `docs/reads/` has two guides, each as a Word document and a PDF:
  - the **Player Guide**, for anyone who plays or runs matches and tournaments;
  - the **Developer Guide**, for people working on the code: architecture, the code tree, every module, the database, the website, configuration and testing.

### Fixes

- **AFK out is never the bowler's wicket.** A batter who reaches the AFK limit a second time is out (AFK), and nothing points at the bowler: the wicket card no longer shows the bowler's figures, the bowler isn't sent an "is Out!" DM, the bowler's over shows "AFK" instead of a W, and the scorecard just says "AFK". The rest of the AFK rule is unchanged.
- `+link` and `+rerank` are owner commands and are now hidden like the other owner commands.
- The tournament guide said creating a tournament needs Manage Server; it needs **Administrator**.

---

## 2.1.0 — 2026-12-11

### Webhooks (set them up in `.env`)

- **Error webhook** (`ERROR_WEBHOOK_URL`). Every error is posted with everything needed to fix it:
  - the command and the exact message that caused it, with a jump link;
  - the user, server and channel (names and IDs);
  - the match in that channel (ID, phase, score and situation, teams, tournament);
  - the bot version, uptime, host, Python and discord.py versions;
  - the end of the traceback in the post, and the **full traceback and context as a `.txt` file**.
  - The same error again within 5 minutes is counted, not posted again (`[webhooks] error_repeat_seconds`).
  - The user who hit the error sees "Error #id", so they can quote it.
  - Errors that used to be only printed are reported too: errors in event handlers, buttons, slash commands, background tasks and anything logged with `logger.exception`.
- **Server webhook** (`GUILD_WEBHOOK_URL`). The bot joined or left a server: name, ID, owner, members, created date, whitelist state, how many servers the bot is in now, and (on leave) how long it was there.
- **Status webhook** (`STATUS_WEBHOOK_URL`, optional). The bot started (servers, matches restored, latency) or is shutting down.
- Each kind can be switched off in `config.toml` → `[webhooks]`. `+webhooks` shows what is set up; `+webhooks test` posts a test message to each.

### Quieter terminal

- The `httpx` line printed for **every** database request (`HTTP Request: POST …/v2/pipeline "HTTP/1.1 200 OK"`) is gone. Chatty libraries now only print warnings and errors. Change the list in `config.toml` → `[logging] quiet_loggers`.
- `[logging] console_level` sets what the terminal shows (`INFO` by default).

### Status page and owner console (website)

- **`/#/status`** (everyone): overall state ("All systems operational", "Degraded performance", "Bot offline"…), uptime since the last start, version, Discord latency, servers, live matches, running tournaments, each system with its state (Discord connection, database, match engine, website actions, tournament scheduler, error rate, website, login), **90-day uptime bars** with 24 h / 7 d / 30 d / 90 d percentages, and recent restarts.
- **Owner console** (only the bot owner, logged in with Discord):
  - **Console**: the bot's log like a terminal, newest at the bottom, live (refreshes every 4 s), level filter, search, "load older", click a line to see its traceback;
  - **Errors**: every error report with how often it happened, its full traceback and context, and Resolve / Reopen buttons;
  - **Events**: starts, shutdowns, reconnects and servers joined or left;
  - **Bot process** details on the status tab: host, OS, PID, memory, versions, commands since start, webhook state.
- The bot writes its status every 60 seconds (`[logging] status_seconds`) and keeps the newest 3,000 log lines and 500 error reports in the database (`keep_log_lines`, `keep_errors`).
- Owner commands for the same data in Discord: `+logs`, `+errors`, `+error <id> [resolve]`, `+testerror`.

### Player rankings (ICC style)

- New **batting, bowling and all-rounder rankings**, built only from **tournament matches**.
  - Match points from runs (scaled by strike rate), fifties and hundreds, wickets, runs saved, five-fors, hat-tricks and maidens.
  - Finals, semi-finals and knockouts count more; recent matches count most.
  - Ratings run from 0 to 1000 (about 500 is an average player). All-rounders: batting × bowling ÷ 1000.
  - You need 2 tournament matches to be ranked, and drop out after a year without one.
  - Every setting is in `config.toml` → `[rankings]`.
- Rebuilt automatically after each tournament match and when the bot starts. Each ranking keeps the previous rank (▲ / ▼), the best rating and the best rank ever.
- `+rankings [batting|bowling|allrounder]` (with a PNG table), `+rankings how`, `+myrank [@user]`, owner `+rerank`.
- Website: new **Rankings** page (`/#/rankings`), and ranking cards on player pages.

### Pictures

- **Stats card:** `+stats @user image` (any scope) or the new **🖼️ Image** button under `+stats` sends a PNG card: avatar, the three rankings, headline figures, batting and bowling panels.
- **Points table:**
  - posted as a picture in the match channel after every group match;
  - `+tour table image` sends just the picture, full size; `+tour table text` sends no picture;
  - the website table has a **Download as image** button.

### For developers

- New `core/backend/telemetry.py`, `core/tournament/rankings.py`, `core/ui/stats_image.py`, `core/commands/rankings.py` and `core/commands/diagnostics.py`.
- New tables: `bot_logs`, `bot_errors`, `bot_events`, `bot_uptime` and `player_rankings`. The bot creates them on start.
- `bot.report_error(error, where, ctx=None, mi=None, **extra)` replaces the old error-webhook class. Pass `ctx` or `mi` when you have them.
- New `MAINTAINING.md` (rules for anyone changing the code, people and AI) and `CLAUDE.md`, which points to it.
- Website: no new serverless functions (still 11). The status data is served by `/api/health?view=status`, and the console by `/api/manage?console=…`.

---

## 2.0.0 — 2026-12-11

### Matches

- **The scoreboard follows the chat.** When the score changes, the live scoreboard is sent again at the bottom of the channel and the old message is deleted, at most every 20 seconds. Between re-sends it is edited in place.
  - Config: `[game] scoreboard_resend_seconds`.
  - Each innings starts with a fresh scoreboard.
- **Match page button.** The scoreboard, the stumps message and `+pl` (during a match) have a link button to the match on the website.
- **`+np @player` (next player).** Captains choose who goes next at any time:
  - the batting captain chooses the next batter;
  - the bowling captain chooses the next over's bowler.
- **Next batter after a wicket.** If a batter is out and nobody was chosen, the batting captain gets the menu for 20 seconds (`next_player_timeout`). After that, the next player in the team list goes in. Before, an on-deck batter was picked in advance from a menu (or picked automatically), and they went in.
- **Resuming needs both captains.**
  - `+resume`, or the **Start next day** button, can be used by the host, either captain or the bot owner.
  - It posts a request that **both captains** must **Confirm** within 2 minutes (`resume_confirm_seconds`).
  - The person who asked counts as confirmed, and CPU captains confirm by themselves.
  - **Decline** keeps the match paused. On timeout the request expires and `+resume` must be run again.
  - `+resume force` (bot owner) skips the confirmation.
- **Pausing:** host, captains, tournament organisers (tournament matches) and the bot owner can pause. New alias: `+hold`.
- **New AFK rule.**
  - Misses are counted **in total per innings**, not in a row, and answering a ball no longer resets them. The count resets each innings.
  - **Batter:** the first time they reach the limit (3) they **retire (AFK)** and the next player comes in. The captain can send them back with `+np`. The second time they are **out (AFK)**, and the wicket counts for the bowling side.
  - **Bowler:** the first time, someone else finishes the over and they may bowl later. The second time, they can't bowl again that innings.
- **Ball DMs show the match.** Prompts and ball results show:
  - the score and situation (lead, deficit, target, overs left);
  - both players' figures and this over;
  - an AFK warning when you have missed balls.
- **Lobby card.** For tournament fixtures it shows the tournament name, match number and stage. A **⚙️ Match settings** field lists overs, days, innings cap, follow-on, declaration minimum, timers, AFK limit, rep rules and subs. New buttons: **Lock/Unlock**, **Toss** and **Start** (host only), next to Join and Leave.
- **`+sub`:**
  - only that team's **captain** or the **bot owner** (no longer the host as such);
  - a **Yes/No** confirmation, after which the request is checked again;
  - players from the **opposing team** (in the match, on its bench or in its tournament squad) are always refused.
- **`+pl` during a match** shows the score and situation, both squads, every setting, the tournament (if any) and a match-page button.

### New match commands

`+mstats` (`ms`), `+timeline` (`tl`, last 12 actions), `+prevovers` (`po`), `+h2h`, `+comm`, `+squads` (`xi`) and `+required` (`req`). See `docs/COMMANDS.md` §3.

### Stats

- **`+userstats` / `+stats`** has buttons for **Overall**, **Friendly**, **Tournament**, **Per tournament** and **Past matches**, and you can give a scope word directly (`+stats @user friendly`).
- **`+compare @a [@b] [overall|friendly|tournament]`** puts two players side by side and marks the better figure in each row.

### Tournaments

- **Creating a tournament needs Administrator** (or server owner, or bot owner), both in Discord and on the website. Manage Server still makes you an organiser of a running tournament.
- **`+tour takeover`** (bot owner) makes the owner the host. The previous host stays on as an organiser, and the change is logged.
- **`+tour panel`** posts a message with buttons:
  - for everyone: Overview, Table, Fixtures, Bracket, Leaders, Register, My matches, Teams, Rules, Results;
  - for organisers: Open/Close sign-ups, Start, Advance, Settings.
- **Pictures:** `+tour table`, `+tour fixtures` and `+tour bracket` attach a PNG.
  - The table shows qualifying places, NRR and the last-5 form.
  - The fixture list shows result, live or time.
  - The bracket is a line diagram: winners' paths in gold, live matches in red, and a champion box.
- Fixed the hint after marking a tournament lobby: it now says `+tour settings`, not `+t settings`.

### Bot owner

- `+resetstats @user [@user …]` wipes the career profile and every per-match line (friendly and tournament), and rebuilds the tournament tables involved. Coins and items are kept. It asks for confirmation first.
- `+forceend draw|abandon|A|B [#channel|match id]`
- `+maintenance on [reason]|off`: no new lobbies or starts except by the owner. Running matches carry on, and the setting survives restarts.
- `+blacklist @user [reason]`, `+blacklist list`, `+unblacklist @user`. Stored in the new `user_blacklist` table.
- `+botstats`
- `+owner` lists all of these.

### Website

- **Home:**
  - tournaments being played, with a progress bar and MVP;
  - the next tournament fixtures;
  - a "tournaments on" total;
  - a link to the rules.
- **Rules page** (`#/rules`): game rules, AFK, results, reps/subs and tournament rules.
- **Points table:** points bar, NR, runs for and against with overs, coloured NRR, team tags, a **Q** badge for qualifying places, the points system shown above the table, and less important columns hidden on phones.
- **Bracket:** an SVG line diagram. Winners' paths are drawn in gold, played matches link to the scorecard, and there is a champion box.
- **Player page:** a friendly/tournament table, one line per tournament, and a Friendly or 🏆 tournament tag on each recent match.
- **Leaderboard:** new categories for strike rate (30 balls to qualify), economy (5 overs, lowest first), 50s, fours and 5-wicket hauls.
- **API changes (still 11 serverless functions):**
  - `/api/overview` adds `tournaments`, `upcoming` and `totals.tournaments`;
  - `/api/player` adds `split` and `tournaments`;
  - `/api/leaderboard` has the new sorts;
  - the session stores an `admin` flag per server, used by the *Create* button. Users need to log in again once to get the flag.

### Fixes and internals

- **Race fixed:** a DM pick could arrive before the bot was listening for it. The listener is now registered before the prompt DMs are sent.
- **Save writer fixed:** `flush()` could wait forever while balls kept being bowled. It now waits only for the state at the time it was called.
- **Every ball is logged** (`ball_log`, saved with the match). Timelines, previous overs and head-to-head use it.
- **New modules:**
  - `core/backend/permissions.py` (who can pause, resume or choose the next player);
  - `core/backend/views/resume_view.py`;
  - `core/backend/moderation.py`;
  - `core/commands/live.py`, `core/commands/admin.py`;
  - `core/ui/match_info.py`, `core/ui/player_stats.py`;
  - `core/tournament/images.py`;
  - `core/version.py`.
- **New `[game]` config keys:** `scoreboard_resend_seconds`, `next_player_timeout`, `resume_confirm_seconds`, `sub_confirm_seconds`.
- **Tests:** 105 (new `tests/test_admin.py` and `tests/test_live.py`; AFK, resume and sub tests rewritten). `tests/test_website.py` now finds the website folder.

---

## 1.2 — representatives, substitutes, CPU players, match sheet

Rep (R) run cap and bowling rule, substitutes from the bench or tournament squad (also mid-match), a squad check when play resumes, CPU players for friendlies, and the `match_<id>.json` match sheet. Details: `docs/IMPLEMENTATION.md`, "Update — representatives…".

## 1.1 — tournaments, whitelist, owner economy, website login

Tournament mode (league, pools, knockout, tables, brackets, stats, roles), the server whitelist, owner economy controls, and the website's tournament section with Discord login and management. Details: `docs/IMPLEMENTATION.md`, "Update — tournament mode…".

## 1.0 — Test-match hand cricket

Four innings over several days, declarations, follow-on, saving after every ball, scorecard images, career stats, the coin economy and the website with live scores. Details: `docs/IMPLEMENTATION.md` §1–7.
