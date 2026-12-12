# Command reference (v2.5.0)

This page lists every command, with its aliases and who may use it. The global prefix is `+` (set in `config.toml`): it works in every server. A server admin can add the server's own prefix with `+prefix <new>`; both then work there, and so does mentioning the bot.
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
| `+create [multi]` | `c` | Open a lobby in this channel. `+create multi` makes a **multiplayer** match (two batters bat together). In a server with a running tournament, the bot asks whether it is a tournament match | anyone |
| `+mode [classic\|multi]` | `gamemode`, `gm` | The two match modes. In a lobby, the host switches it: `+mode multi`. Switching resets `last_man_bats` to that mode's default | anyone to see; host to switch (before the start) |
| `+join` | `j` | Join the lobby. `+join rep` joins as a representative (R). `+join sub A\|B` waits on a team's bench | anyone |
| `+leave` | `l` | Leave before the start | player |
| `+players` | `pl`, `lobby`, `matchinfo`, `mi` | In the lobby: the lobby card and teams with the lobby buttons (the same as `+create`; only the newest card keeps them). During a match: score, situation, both squads, every setting and a **Match page** button | anyone |
| `+set_overs <n>` | `so` | Overs per day | host |
| `+stday <n>` | `sd`, `set_days` | Number of days | host |
| `+change_team_name <A\|B> <name>` | `ctn` | Rename a team. A captain renames only their own team and may leave out the letter (`+ctn Lions`) | host; a captain for their own team |
| `+change_captain <A\|B> @user` | `cc` | Change a captain | host or that captain |
| `+swap <@a\|n> <@b\|n>` | `sw` | Swap two players between the teams, by mention or by lobby number: `+swap 1 5` = 1st of Team A with 5th of Team B; next to a mention, a number is a place in the other team | host |
| `+kick @user` | `k` | Remove a player | host; a captain for their own team |
| `+lock_lobby` / `+unlock_lobby` | `ll` / `ul` | Stop or allow new players joining | host |
| `+change_host @user` | `ch` | Hand over host | host |
| `+settings [name] [value]` | `set` | View or change the advanced rules: innings over cap, follow-on %, timers, AFK limit, rep run cap, subs… The host can press **⚙️ Change a setting**, pick the setting, type the new value in the form and press Submit: wrong values are explained only to the host, and a change is announced as a reply to the settings message. Or type `+settings rep_run_cap 50` | host (before the start) |
| `+setrep <player> [on\|off]` | `rep`, `markrep` | Mark a player as a representative (R) | host |
| `+addbot [A\|B] [n]` | `ab` | Add bot players, named **Bot 1**, **Bot 2** … (friendlies, lobby only). `+ab B 2` adds two to Team B | host |
| `+removebot <Bot n\|n\|all>` | `rb` | Take bot players out again: `+rb Bot 2`, `+rb 2` or `+rb all` | host |
| `+cpu add\|remove …` | `cpus`, `ai` | The older form of `+ab` / `+rb`; still works | host |
| `+tm [match number]` / `+tm off` | `tmatch`, `tournamentmatch` | Mark this lobby as a tournament fixture, or make it a friendly again (captains only see their own team's fixtures) | host of the lobby, organiser |
| `+yeet` | `y`, `abandon` | Delete the lobby or abandon the match (nothing is recorded) | host |

**Lobby card buttons:**
- **Join Match** and **Leave**: anyone.
- **Lock/Unlock**, **Toss** and **Start**: host only.

The card shows the tournament name, match number and stage for tournament fixtures, and a **⚙️ Match settings** field (overs, days, innings cap, follow-on, declaration minimum, timers, AFK limit, rep rules, subs).

## 2. Playing

| Command | Aliases | What it does | Who |
|---|---|---|---|
| `+toss` | `t` | Start the toss (or press **Toss**). Once decided, it says who bats first; it runs again only if a captain changed or nobody answered in time | host, either captain |
| `+start` | `s` | Start the match (or press **Start**) | host |
| `+nextplayer [@player]` | `np`, `sendnext`, `nextbat`, `nextbowl` | For a batting-side player: they bat next. For a bowling-side player: they bowl the next over. Can bring back a batter who retired AFK. With no player, the captain gets the menu for their side (`+nextbat` / `+nextbowl` choose the side) | that side's captain, owner |
| `+declare` | `dec` | Declare the innings closed (not in the 4th innings, after the minimum overs) | batting captain |
| `+pause` | `hold` | Pause after the current ball | host, captains, organisers (tournament matches), owner |
| `+resume [force]` | `r`, `nextday`, `nd`, `continue` | Resume a pause or start the next day. **Both captains must press Confirm within 2 minutes.** `force` skips that (owner only) | host, captains, owner |
| `+sub <out> <in> [rep]` | `substitute`, `subs` | Ask a player to come in for someone. The player coming in presses **Accept** or **Decline**; the captain can **Cancel**. Nothing changes until they accept. Players from the other team are refused. With no arguments it shows the bench and the substitutions so far | that team's captain, owner |
| `+score` | `sb`, `live` | Post the live scoreboard again | anyone |
| `+web` | `website`, `matchlink`, `url` | The website link of the match in this channel, with an **Open match page** button. Anywhere else, the link of the match you are playing in. Works in DMs too | anyone |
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
| `+strike` | `crease`, `onstrike` | Who is batting (in multiplayer: who is on strike and the non-striker, with the partnership), who is bowling, and the dots this over | anyone |
| `+partnership [innings]` | `pship`, `partners`, `partnerships` | Multiplayer: every partnership of the innings, the unbroken one last | anyone |
| `+talk <message>` (and the slash command `/talk`) | — | DM your own players in action: your batter(s) when your team bats (both in multiplayer), your bowler when it bowls. The channel gets one notice without the text; `/talk` answers only you. 10 s cooldown (`talk_cooldown_seconds`) | captain |
| **Bat** / **Bowl** buttons | | On the live scoreboard: the last 6 inputs of the batter (or bowler) in now — what they picked, what the other player picked, and the result, with the wicket ball marked. Only the person who pressed sees it | anyone |

## 4. Stats and profile

| Command | Aliases | What it does |
|---|---|---|
| `+profile [@user]` | `me` | Profile card |
| `+userstats [@user] [scope] [image]` | `us`, `stats` | Batting, bowling and results. Buttons switch between **Overall** (career), **Friendly**, **Tournament** (all tournaments), **Per tournament** (one line each) and **Past matches**. **Classic** and **Multiplayer**. Scope words: `overall`, `friendly`, `tournament`, `tours`, `matches`, `classic`, `multi`. Add `image` (or `card`, `pic`), or press **🖼️ Image**, for a PNG stats card with the player's rankings |
| `+rankings [batting\|bowling\|allrounder] [text]` | `ranking`, `ranks`, `icc`, `ratings` | The **overall** ICC-style rankings, from every match, with a PNG table (`text` = no picture). `+rankings how` explains the rating. Kind words: `bat`, `bowl`, `ar`, `all`. Example: `+rankings bowl` |
| `+trank [batting\|bowling\|allrounder] [text]` | `tournamentrankings`, `trankings`, `tranks`, `ticc` | The **tournament** rankings, from every tournament match in history, all tournaments combined. Example: `+trank ar`. (`+rankings bowl tournament` gives the same table.) |
| `+myrank [@user]` | `myranking`, `mr`, `rating` | A player's batting, bowling and all-rounder rank, rating, movement, best rating and best rank, in both tables (overall and tournament) |
| `+compare @a [@b] [overall\|friendly\|tournament\|classic\|multi]` | `cmp` | Two players side by side. With one mention you are compared with them |
| `+matchlog [@user]` | `ml`, `history` | Recent matches |
| `+analysis [@player] [bat\|bowl] [match]` | `an`, `analyse`, `analyze` | Input analysis: how often they pick each number, runs and outs on each, favourite number, repeats, "after X they pick Y" patterns, style and tips. Looks at their saved matches (the last 50) plus the match in play here; `match` = this match only. Two pages: batting and bowling. Example: `+an @Sam bowl` |
| `+leaderboard [category] [server]` | `lb`, `top` | The **overall** leaderboard, everyone's career from every match: runs, wickets, coins, wins, matches, average, highest, hattricks, sixes, potm. `server` = this server's members only. `classic` or `multi` = one match mode only (no coins). Example: `+lb wickets server`, `+lb runs multi` |
| `+tlb [category] [server]` | `tournamentleaderboard`, `tleaderboard`, `ttop` | The **tournament** leaderboard: every tournament match in history, all tournaments combined. Same categories except coins. Example: `+tlb wickets`. (`+lb wickets tournament` gives the same board.) |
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
| `+packs` | `pack`, `cmdpacks` | Every command pack and feature, and what is switched off |
| `+disable <pack\|feature\|command> [30m\|2h\|1d] [reason]` | `switchoff` | Switch off a pack (`economy`, `tournament`, `live` …), a feature (`multiplayer`) or one command (by name or alias) for everyone except the owner. A time switches it back on by itself. Owner packs can't be switched off |
| `+enable <pack\|feature\|command\|all>` | `switchon` | Switch it back on |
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
| `+prefix [new\|reset]` | `setprefix` | Show the prefixes. Server admins (Administrator) set the server's own prefix (`+prefix !`, at most 5 characters, no spaces) or remove it (`+prefix reset`). The global `+` keeps working |
