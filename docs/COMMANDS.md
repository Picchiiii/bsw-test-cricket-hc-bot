# Command reference (v2.1.0)

This page lists every command, with its aliases and who may use it. The prefix is `+` (set in `config.toml`).
`<x>` means required and `[x]` optional. `A|B` means "one of these". You can name a player with a mention, an ID, or (inside a match) their name.

**Who can use a command:**
- **anyone**
- **host**: whoever created the lobby
- **captain**: that team's captain
- **organiser**: a tournament organiser (see `docs/TOURNAMENTS.md` §2)
- **admin**: the server's Administrator permission
- **owner**: the bot owner (`owner_ids` in `config.toml`)

The bot owner can also do everything a captain or host can.

---

## 1. Lobby and set-up

| Command | Aliases | What it does | Who |
|---|---|---|---|
| `+create` | `c` | Open a lobby in this channel. In a server with a running tournament, the bot asks whether it is a tournament match | anyone |
| `+join` | `j` | Join the lobby. `+join rep` joins as a representative (R). `+join sub A\|B` waits on a team's bench | anyone |
| `+leave` | `l` | Leave before the start | player |
| `+players` | `pl`, `lobby`, `matchinfo`, `mi` | In the lobby: the lobby card and teams. During a match: score, situation, both squads, every setting and a **Match page** button | anyone |
| `+set_overs <n>` | `so` | Overs per day | host |
| `+stday <n>` | `sd`, `set_days` | Number of days | host |
| `+change_team_name <A\|B> <name>` | `ctn` | Rename a team | host |
| `+change_captain <A\|B> @user` | `cc` | Change a captain | host or that captain |
| `+swap @a @b` | `sw` | Swap two players between the teams | host |
| `+kick @user` | `k` | Remove a player | host; a captain for their own team |
| `+lock_lobby` / `+unlock_lobby` | `ll` / `ul` | Stop or allow new players joining | host |
| `+change_host @user` | `ch` | Hand over host | host |
| `+settings [name] [value]` | `set` | View or change the advanced rules: innings over cap, follow-on %, timers, AFK limit, rep run cap, subs… | host (before the start) |
| `+setrep <player> [on\|off]` | `rep`, `markrep` | Mark a player as a representative (R) | host |
| `+cpu add [A\|B] [n]` / `+cpu remove <name\|all>` | `cpus`, `ai` | CPU players (friendlies, lobby only) | host |
| `+tm [match number]` / `+tm off` | `tmatch`, `tournamentmatch` | Mark this lobby as a tournament fixture, or make it a friendly again (captains only see their own team's fixtures) | host of the lobby, organiser |
| `+yeet` | `y`, `abandon` | Delete the lobby or abandon the match (nothing is recorded) | host |

**Lobby card buttons:**
- **Join Match** and **Leave**: anyone.
- **Lock/Unlock**, **Toss** and **Start**: host only.

The card shows the tournament name, match number and stage for tournament fixtures, and a **⚙️ Match settings** field (overs, days, innings cap, follow-on, declaration minimum, timers, AFK limit, rep rules, subs).

## 2. Playing

| Command | Aliases | What it does | Who |
|---|---|---|---|
| `+toss` | `t` | Start the toss (or press **Toss**) | host |
| `+start` | `s` | Start the match (or press **Start**) | host |
| `+nextplayer @player` | `np`, `sendnext`, `nextbat`, `nextbowl` | For a batting-side player: they bat next. For a bowling-side player: they bowl the next over. Can bring back a batter who retired AFK | that side's captain, owner |
| `+declare` | `dec` | Declare the innings closed (not in the 4th innings, after the minimum overs) | batting captain |
| `+pause` | `hold` | Pause after the current ball | host, captains, organisers (tournament matches), owner |
| `+resume [force]` | `r`, `nextday`, `nd`, `continue` | Resume a pause or start the next day. **Both captains must press Confirm within 2 minutes.** `force` skips that (owner only) | host, captains, owner |
| `+sub <out> <in> [rep]` | `substitute`, `subs` | Bring a player in for someone, after a **Yes/No** check. Players from the other team are refused. With no arguments it shows the bench and the substitutions so far | that team's captain, owner |
| `+score` | `sb`, `live` | Post the live scoreboard again | anyone |
| `+scorecard [innings \| match id]` | `sc`, `card` | Full batting and bowling card | anyone |
| `+instance` | `i` | Match details | anyone |
| `+show <thing>` | `sho` | One detail (teams, captains, overs, days, score, target, settings…) | anyone |
| `+matchsheet [match id]` | `sheet`, `msheet`, `matchjson` | Download the JSON match sheet | anyone |

**Every ball** is played in the bot's DMs: type `0`–`6`. Prompts and result DMs show:
- the score and situation
- the batter's and bowler's figures
- this over
- your AFK count

## 3. Live match information

| Command | Aliases | What it does | Who |
|---|---|---|---|
| `+mstats [@player]` | `ms`, `matchstats`, `pstats`, `playerstats` | A player's batting and bowling in this match. In a tournament match it also shows their tournament totals | anyone |
| `+timeline [@player] [bat\|bowl]` | `tl`, `actions` | Their last 12 balls in this match, as the batter or the bowler (whichever they are doing, unless you say) | anyone |
| `+prevovers [@player] [bat\|bowl]` | `po`, `previousovers`, `overlog` | Their previous overs, ball by ball, with pages | anyone |
| `+h2h @batter @bowler` | `headtohead`, `vs` | Batter against bowler in this match: balls, runs, strike rate, dots, 4s, 6s, dismissals, and their last picks side by side | anyone |
| `+commentary [count]` | `comm`, `cm` | The last balls of commentary (default 15, up to 30) | anyone |
| `+squads` | `xi`, `lineups` | Both XIs: who has batted, who is yet to bat, bowling figures, captains, reps, subs | anyone |
| `+required` | `req`, `need`, `situation` | Runs needed, wickets left, overs left today and in the match | anyone |

## 4. Stats and profile

| Command | Aliases | What it does |
|---|---|---|
| `+profile [@user]` | `me` | Profile card |
| `+userstats [@user] [scope] [image]` | `us`, `stats` | Batting, bowling and results. Buttons switch between **Overall** (career), **Friendly**, **Tournament** (all tournaments), **Per tournament** (one line each) and **Past matches**. Scope words: `overall`, `friendly`, `tournament`, `tours`, `matches`. Add `image` (or `card`, `pic`), or press **🖼️ Image**, for a PNG stats card with the player's rankings |
| `+rankings [batting\|bowling\|allrounder] [text]` | `ranking`, `ranks`, `icc`, `ratings` | ICC-style rankings from tournament matches, with a PNG table (`text` = no picture). `+rankings how` explains the rating. Kind words: `bat`, `bowl`, `ar`, `all` |
| `+myrank [@user]` | `myranking`, `mr`, `rating` | A player's batting, bowling and all-rounder rank, rating, movement, best rating and best rank |
| `+compare @a [@b] [overall\|friendly\|tournament]` | `cmp` | Two players side by side. With one mention you are compared with them |
| `+matchlog [@user]` | `ml`, `history` | Recent matches |
| `+leaderboard [category] [server]` | `lb`, `top` | runs, wickets, coins, wins, matches, average, highest, hattricks, sixes, potm |
| `+setdesc <text>` | `description`, `bio` | Profile description |
| `+exportprofile` | `export` | Your profile as HandCricket JSON |

## 5. Coins

| Command | Aliases | What it does |
|---|---|---|
| `+balance` | `bal`, `coins`, `wallet` | Your wallet |
| `+daily` / `+weekly` | | Claim coins |
| `+give @user <amount>` | `pay`, `send` | Send coins |
| `+shop` | `store` | Cosmetics |
| `+buy <item>` • `+inventory` (`inv`) • `+equip <item>` • `+unequip title\|color` | | Manage cosmetics |

## 6. Tournaments: `+tour <sub-command>`

Aliases of `+tour`: `tournament`, `tn`, `tourney`. `+tour help` shows every sub-command in Discord. `docs/TOURNAMENTS.md` explains them in full.

| Sub-command | What it does | Who |
|---|---|---|
| (none), `info`, `overview`, `status` | Overview | anyone |
| `panel` (`buttons`, `menu`, `dashboard`) | Message with buttons; the last row is for organisers | anyone (organiser buttons are checked) |
| `table [pool] [image\|text]` (`standings`, `points`, `pt`) | Points table, with a PNG picture. `image` = just the picture (full size), `text` = no picture. The picture is also posted after every group match | anyone |
| `fixtures [filter]` (`matches`), `results` | Fixtures, with a PNG picture | anyone |
| `bracket` (`knockout`) | Knockout bracket, with a PNG line diagram | anyone |
| `stats [category]` (`leaders`, `lb`, `top`), `player [@user]`, `me` (`mine`, `next`) | Tournament stats | anyone |
| `teams`, `team <name>`, `players` (`freeagents`, `fa`), `rules`, `history`, `help` | Information | anyone |
| `register` (`signup`, `join`), `unregister`, `leave`, `invite`, `accept`, `decline`, `team create/join/...` | Players and captains | players, captains |
| `create <name>` (`new`) | Create a tournament | **admin**, owner |
| `takeover` (`takeown`) | Become the host; the old host stays an organiser | owner |
| `set`, `settings`, `name`, `desc`, `format`, `open`, `close`, `lock`, `unlock`, `draw`, `generate`, `start`, `advance`, `end`, `cancel`, `delete`, `reopen`, `add`, `ban`, `unban`, `autofill`, `move`, `result`, `walkover` (`wo`), `schedule`, `fixture`, `staff`, `host`, `role`, `channel`, `announce` (`say`), `subs on\|off`, `log` (`audit`) | Running the tournament | organiser |

## 7. Bot owner

| Command | Aliases | What it does |
|---|---|---|
| `+owner` | `o` | List of owner tools |
| `+resetstats @user [@user …] [confirm]` | `statsreset`, `wipestats` | Wipe all match stats (career, friendly, tournament). Coins and items are kept |
| `+forceend draw\|abandon\|A\|B [#channel\|match id]` | `fe`, `forceresult` | End a match now |
| `+maintenance [on [reason]\|off]` | `maint` | Block new lobbies and starts for everyone else |
| `+blacklist @user [reason]` / `+blacklist list` | `bl`, `block` | Stop a user using the bot |
| `+unblacklist @user` | `ubl`, `unblock` | Undo a blacklist |
| `+botstats` | `bs`, `status` | Version, servers, uptime, latency, live matches, totals, switches |
| `+server …` | `servers`, `guilds`, `whitelist`, `wl` | Server whitelist: `list`, `allow`, `revoke`, `extend`, `info`, `forget`, `leave`, `whitelist on\|off` |
| `+eco …` | `economy`, `ecoadmin` | Economy: `add/remove/set`, `reset`, `view`, `role`, `config`, `stats` |
| `+addcoins` / `+removecoins` | | Shortcuts for `+eco add/remove` |
| `+matches` | `active` | Every active match |
| `+dump` • `+sync` • `+importprofile @user` | | Debug state • sync slash commands • import a HandCricket profile |
| `+link <server id>` | | Create an invite to a server the bot is in |
| `+resume force` • `+tour takeover` | | See above |
| `+webhooks` / `+webhooks test [errors\|guilds\|status]` | `webhook`, `hooks` | Which webhooks are set up; post a test message |
| `+logs [count] [info\|warning\|error] [words]` | `console`, `tail` | Recent log lines (a `.txt` file when long) |
| `+errors [count] [all]` | `errs` | Open error reports (`all` includes resolved ones) |
| `+error <id> [resolve]` | `err` | One error report in full (traceback and context as a file), or mark it resolved |
| `+testerror` | `errortest` | Raise a harmless error to check the error webhook and the website console |
| `+rerank` | `rebuildrankings` | Rebuild the player rankings now |

## 8. Other

| Command | Aliases | What it does |
|---|---|---|
| `+help [topic]` | `h`, `commands`, `rules` | Help menu (`+rules` opens the rules page) |
| `+ping` | `p` | Latency |
