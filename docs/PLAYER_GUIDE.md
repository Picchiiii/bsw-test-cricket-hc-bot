# BSW Test Cricket — player guide

**BSW Test Cricket** brings the playground game of hand cricket to Discord in its longest, most
tactical form: the **Test match**. Two teams of up to 11 play four innings over several "days", with
declarations, the follow-on, nightly stumps and a full scorecard. Every ball is a blind duel played in
the bot's DMs: the batter and the bowler each pick a number from 0 to 6 at the same time.

The prefix is **`+`** and it works in every server. A server admin can add the server's own prefix as
well, for example `+prefix !`; then both `+help` and `!help` work there. `+help` opens the in-Discord guide.

---

## 1. Quick start

1. `+create` — opens a lobby in the channel. You are the **host** and the first player of Team A.
2. Friends join with `+join` or the **Join Match** button. Players alternate between the teams automatically.
   The first player in each team is its **captain**.
3. Host sets the format: `+so 20` (overs per day, 10–90) and `+sd 3` (days, 1–5).
4. Host or a captain: `+toss`. A captain calls **Heads/Tails**; the winner picks **Bat** or **Bowl**.
5. Host: `+start`. Captains choose their opening batter and bowler from dropdowns.
6. **Open your DMs from server members** — every ball is played there.

Want two batters at the crease? Type `+create multi` instead: see **§4a. Multiplayer mode**.

---

## 2. Playing a ball

When it's your turn the bot DMs you a prompt. **Type a number from 0 to 6** in that DM.
You have **30 seconds** (configurable). Nobody can see the other's pick.

| Batter picks | Bowler picks | Result |
|---|---|---|
| same number as the bowler | same number | **OUT** — the bowler takes the wicket |
| any number | a different number (1–6) | the batter scores **their own number** (0 = dot ball) |
| anything | **0** | **No ball** — +1 run to the batting side **plus the batter's number** (e.g. bat 4 = +5, and the 4 is the batter's), the ball is bowled again, the batter can't be out. If the batter doesn't answer, it's only an AFK (no no-ball run) |

**Five-dot rule:** a batter may play four 0s in an over. A **fifth 0 in the same over is out**
(this is not a wicket for the bowler). A new batter always starts with a fresh count. The prompt
shows your current dot count. In **multiplayer** the 4 dots are for the over, shared by both batters (§4a).

After each ball both players get a DM with what the other picked, the over so far, the **match score
and situation** (lead, deficit or target, overs left today). The prompt itself shows the score, both
players' figures, this over and — if you've missed balls — your AFK count.
Only numbers **0–6 typed in DMs** count; anything else is ignored, and numbers above 6 get a ❌.

You also get a DM when your part of play stops: the bowler when **their over is done** (or they are taken
off mid-over), and the batters and bowler in action when the **innings ends** (all out, declared, target
chased…), at **stumps** and if the match is **abandoned**.

---

## 3. Overs, bowlers and batters

* An over is **6 legal balls** (no-balls don't count).
* **Nobody bowls two overs in a row.** The bowling captain picks the next over's bowler while the
  current over is being bowled.
* **Choosing who goes next — `+np @player`.** The batting captain can pick the next batter, and the
  bowling captain the bowler for the next over, at any time. `+np` on its own opens the menu for your
  side, so you can pick from the list. When a batter is out and nobody was picked,
  the batting captain gets a menu for **20 seconds** (`next_player_timeout`); after that the **next player
  in the team list** goes in. A batter who retired for being AFK can be sent back with `+np`.
* If the bowling captain doesn't pick in time, the next bowler in rotation bowls, so the game never stalls.
* The live **scoreboard** in the channel updates after every ball: score, run rate, lead/target,
  current batter & bowler, this over, timeline, fall of wickets, overs left today. When the score
  changes it is **re-sent at the bottom of the chat** (the old one's buttons are removed and it is deleted) at most every **20 seconds**
  (`scoreboard_resend_seconds`), so it never scrolls away. It has a **Match page** button that opens the
  match on the website, and **Bat** and **Bowl** buttons: they show the last 6 inputs of the batter (or
  bowler) in now, ball by ball: what they picked, what the other player picked and what happened, with
  the wicket ball marked. Only the person who pressed sees the list.

---

## 4. Innings and the match

A Test has up to **four innings** — each team bats twice.

An innings ends when:
* the batting side is **all out** — when only one batter is left without a partner
  (in a team of 4, the third wicket ends the innings);
* the batting captain **declares**;
* it reaches the **innings over limit** (by default the same as the overs per day; the host can change
  it with `+settings innings_overs <n>`, 0 = no limit);
* the side batting fourth reaches the **target**.

### Declaring
The **batting captain** can close the innings with `+declare` (then press **Yes**). Rules:
* not in the 4th innings;
* at least **5 overs** must have been bowled in the innings (configurable).

The declaration takes effect immediately.

### The follow-on
If the team batting second scores less than **50 %** of the first innings score, the leading captain
gets a button: **Enforce follow-on** (the trailing team bats again straight away) or **Bat again
ourselves**. No answer in 2 minutes = not enforced.

### Days and stumps
`overs per day` sets how many overs are bowled each day. When they're done it's **Stumps**: the match
is saved and play stops. The host, a captain or the bot owner presses **Start next day** (or types
`+resume`) whenever everyone is back — later that day or next week. **Both captains must then press Confirm**
within **2 minutes** (`resume_confirm_seconds`); whoever asked counts as confirmed, and bot captains confirm
by themselves. If someone doesn't confirm in time the request expires and `+resume` must be run again. A captain can
also press **Decline** to keep the match paused. The bot owner can skip the confirmation with `+resume force`.
When the last day ends, the match is a **draw**.

### Results
* **Won by N wickets** — the side batting fourth reaches the target.
* **Won by N runs** — the side batting fourth is all out short of the target.
* **Won by an innings and N runs** — after three innings, the side yet to bat a second time already
  leads on aggregate.
* **Tie** — the side batting fourth is all out with the scores level.
* **Draw** — time runs out (days, or the 4th innings over limit) before a result.

A **Player of the Match** is named and coins are paid out (see §8).

### Scorecard images
At every **stumps** and when the **match ends**, the bot posts an image scorecard: the scoreboard plus
the full batting and bowling card of every innings so far — easy to save or share.

---

## 4a. Multiplayer mode

`+create multi` makes a **multiplayer** match: two batters bat together, as in real cricket. The host can
also switch a lobby with `+mode multi` (or back with `+mode classic`) before the start. `+mode` on its own
shows both modes. Every rule is the classic one, except:

* The batting captain picks **two openers**. The first is **on strike**; the second waits at the other end
  (the **non-striker**).
* Only the batter on strike gets the ball DM and picks a number.
* **Odd runs (1, 3, 5) swap the strike**, and so does the **end of every over**. Even runs and dots keep it.
  Example: on the last ball of an over the striker takes 1. The batters cross, then change ends for the new
  over, so the same batter faces the first ball of the next over.
* The non-striker gets a DM after **every ball**: what happened, their partner's score and whether they face next.
* When a batter is out, the new batter comes in **on strike**.
* **Dots are shared: 4 per over for both batters together.** The 5th dot in the over is out, whoever plays
  it, and a new batter carries on with the over's count. Example: A plays 2 dots, takes a single, then B
  plays 2 dots. That's 4 for the over, so B's next dot is out. The count starts again at 0 each over.
* **The last batter.** By default (`last_man_bats` = 0) the innings ends when one batter is left: they have
  nobody to bat with. The host can change it before the start with `+settings last_man_bats 1`; then the
  last batter bats on **alone** and faces every ball.
* Each team needs at least **2 players**.

The live scoreboard shows both batters (* = on strike) and the partnership. `+strike` shows who is on strike,
and `+partnership` (`+pship`) lists every partnership of the innings. Scorecards on the website list them too.

Multiplayer matches count for your career like any other match. To see one mode only: `+stats multi`,
`+lb runs multi` (or `classic`), and the **Classic** / **Multiplayer** buttons on `+stats`.

---

## 5. If someone is away

* Miss a ball and the ball is replayed; the channel and your next prompt show your miss count.
* Misses are counted **in total during an innings** — answering a ball does **not** reset them. The count
  starts again at 0 in every innings.
* **Batter, 3 misses** (`afk_max_strikes`): **retired (AFK)**, not out — the next player comes in. The
  batting captain can send them back later with `+np @player`.
  **3 misses again** after coming back: **out (AFK)**. It is **not the bowler's wicket**: nothing goes into the
  bowler's figures, and the scorecard just says "AFK".
* **Bowler, 3 misses:** someone else finishes the over; they can bowl again in a later over.
  **3 misses again:** they are taken off and **can't bowl again this innings**.
* If the bot can't DM you, it tells you in the channel — those balls count as misses.

---

## 5a. Representatives (R)

A **representative** joins with `+join rep` (the host can also mark someone in the lobby with
`+setrep <player> on|off`). Reps are shown as **(R)** in the lobby, on the live scoreboard, on every
scorecard (Discord, image and website) and in the match sheet.

| Rule | Default | Change it with |
|---|---|---|
| Most runs a rep can score in one innings | **30** | `+settings rep_run_cap <0-500>` (0 = no cap) |
| What happens at the cap | **retired out** — it counts as a wicket (not the bowler's) | `+settings rep_retire_counts_wicket 0` → *retired not out* |
| Can reps bowl? | **No** — they are never offered as bowlers | `+settings rep_can_bowl 1` |
| Reps per team | no limit | `+settings max_reps_per_team <n>` |

* Runs past the cap don't count: a rep on 28 who hits a six gets **2** (28 → 30) and walks off.
* **A rep's runs count for the team only.** They are on the scorecard and in the team's total, but not in
  the rep's own career stats, coins, leaderboards or rankings (nor are their balls, outs, fifties or
  ducks as a rep). A rep's bowling, if reps may bowl, still counts.
* The ball that takes a rep to the cap counts normally; the next batter comes in straight away.
* *Retired not out* uses up a batting place without a wicket, so a side can still run out of batters.
* If the winning runs take a rep to the cap, the match simply ends.
* A side needs **at least one non-rep** (someone who can bowl) before the host can `+start`.
* Tournaments have the same rules as tournament settings (`docs/TOURNAMENTS.md` §4).

## 5b. Substitutes

When a player can't carry on, **that team's captain** (or the bot owner) can bring in a substitute.
The player coming in is asked first: they press **Accept** or **Decline**, and nothing changes until they
accept (60 seconds, `sub_confirm_seconds`). Only they can answer. The captain who asked can press
**Cancel**. Bot players don't need to accept.

```
+sub <player out> <player in>          e.g.  +sub @Sam @Alex      (or by name: +sub Sam Alex)
+sub <player out> <player in> rep      the substitute comes in as a rep (R)
+sub                                   shows the bench and the substitutions made so far
```

**Who can come in:** never a player from the **other team** (in the match, on its bench, or in its
tournament squad).
* **Friendly (normal match):** **anyone who isn't already in the match.** Players can also wait on a team's
  bench with `+join sub A` / `+join sub B` so captains can see who's available — that's optional.
* **Tournament:** a player from the team's **registered squad** (made when the teams registered) who isn't
  already playing. The tournament host or an
  organiser can allow substitutes from **outside the squad** with `+tour subs on` (`+tour subs off` to stop).

**Squads when play resumes.** When the match resumes — the next day after stumps, or after a pause, once
both captains have confirmed — the bot first posts **📋 Squads — Day N** with everyone in the match (who's at the
crease, who's bowling, captains, reps, earlier subs). If someone who played before isn't there today,
replace them with `+sub` now. Play starts when the host or a captain presses **Start play** (or types
`+resume` again), or by itself after 60 seconds (`squad_check_seconds` in `config.toml`).

**In the lobby** the substitute simply takes the player's place in the team.

**During the match** (unless switched off) — during the squad check or between deliveries — the substitute
takes over at once (a ball in progress is replayed):
* If the outgoing player was **batting**, the substitute takes over at the crease. The outgoing player is
  shown as *retired — substituted* (not out, no wicket) with their runs kept.
* If they were **bowling**, the substitute finishes the over. A rep can't bowl, so the bot hands the over
  to another bowler and says so.
* Captaincy passes to the substitute if the captain was replaced. The host stays the host.
* The outgoing player can't come back. Their figures stay on the scorecard, and **both** players get
  stats for the match.
* Limit: `+settings max_subs_per_team <n>` (0 = no limit).
* Scorecards show the substitute as **(sub)** and list the substitutions under the innings.

## 5c. Bot players (friendly matches)

Short of players? The host can add bot players in the lobby. They are named **Bot 1**, **Bot 2** and so on:

```
+ab                 one bot, to the smaller team        (+addbot)
+ab B 3             three bots to Team B
+rb Bot 2           take Bot 2 out (+rb 2 also works)   (+removebot)
+rb all             take every bot out
```

The older `+cpu add` / `+cpu remove` still work. Bots play their own numbers (they never bowl no-balls), and a bot captain picks batters and bowlers,
calls the toss and decides the follow-on instantly. A human always takes over the captaincy from a bot
on the same team. Bots can't play in tournament matches. **A match with a bot in it records no stats
and pays no coins** (so they can't be used to farm). The bot owner can change that with
`cpu_matches_count = true` in `config.toml`, in which case only the human players are recorded.

## 5d. The match sheet (JSON)

When a match finishes, the bot posts **`match_<id>.json`** right after the result card. It holds everything
public about the match: teams and squads (captains, reps, substitutes, bots), rules, toss, every innings
(batting, bowling, fall of wickets, extras), substitutions, totals for every player, the result, the Player
of the Match and the commentary. It has no private Discord data. `+matchsheet` (in the channel) or
`+matchsheet <match id>` (anywhere) downloads it again; during a match it gives a live snapshot. The
format is described in `docs/MATCH_SHEET.md`.

---

## 6. Commands

### Lobby & host
| Command | What it does | Who |
|---|---|---|
| `+create` / `+c` | Create a lobby in this channel (`+create multi` = multiplayer, §4a) | anyone |
| `+mode [classic\|multi]` | See the two modes; the host switches the lobby's mode | anyone; host to switch |
| `+join` / `+j` | Join (`+join rep` joins as a representative, shown (R)) | anyone |
| `+join sub A\|B` | Wait on a team's bench as an available substitute (optional, friendlies) | anyone |
| `+sub <out> <in> [rep]` | Ask a player to come in for someone — lobby or mid-match; they press Accept (§5b) | that team's captain or the bot owner |
| `+setrep [player] [on\|off]` | Show the rep rules, or mark/unmark a rep in the lobby | host |
| `+ab [A\|B] [n]` / `+rb <Bot n\|all>` | Add / remove bot players Bot 1, Bot 2 … (friendlies, lobby) | host |
| `+leave` / `+l` | Leave before the start (host and captains must hand over first) | player |
| `+players` / `+pl` | Lobby card and teams, **with the lobby buttons** (Join, Leave, Lock, Toss, Start…; only the newest card keeps them); **during a match**: scores, situation, squads, every setting and the match link | anyone |
| `+so <10-90>` | Overs per day | host |
| `+sd <1-5>` | Number of days | host |
| `+ctn <A\|B> <name>` | Rename a team (a captain: only their own, and can leave out the letter: `+ctn Lions`) | host, or a captain for their team |
| `+cc <A\|B> @user` | Change a captain (must be in that team) | host or that captain |
| `+swap @a @b` / `+swap 1 5` | Swap two players between teams, by mention or by their numbers in the lobby list (`+swap 1 5` = 1st of Team A with 5th of Team B) | host |
| `+kick @user` | Remove a player | host, or a captain for their own team |
| `+ll` / `+ul` | Lock / unlock the lobby (or the **Lock** button on the lobby card) | host |
| `+ch @user` | Hand over host | host |
| `+settings` | View advanced settings, with a **⚙️ Change a setting** button (pick a setting, type the value in the form); `+settings <name> <value>` to change | host (before start) |
| `+yeet` / `+abandon` | Delete the lobby, or abandon a match (nothing is recorded) | host |

Advanced settings: `innings_overs`, `follow_on_pct`, `min_declare_overs`, `ball_timeout`,
`selection_timeout`, `afk_max_strikes`, `max_no_balls_per_over`, `last_man_bats`, `rep_run_cap`,
`rep_can_bowl`, `rep_retire_counts_wicket`, `max_reps_per_team`, `max_subs_per_team`.

### During the match
| Command | What it does | Who |
|---|---|---|
| `+toss` / `+t` | Start the toss (or the **Toss** button) | host or either captain |
| `+start` / `+s` | Start the match (or the **Start** button) | host |
| `+declare` / `+dec` | Declare the innings | batting captain |
| `+np [@player]` | Choose the next batter (batting side) or next over's bowler (bowling side); no player = the menu | that side's captain or the bot owner |
| `+pause` / `+hold` | Pause after the current ball | host, captains, tournament organisers, bot owner |
| `+resume` / `+nd` | Start the next day after stumps, or resume a pause — both captains confirm | host, captains, bot owner |
| `+mstats [@player]` / `+ms` | Their batting & bowling in this match (and tournament totals in a tournament match) | anyone |
| `+timeline [@player] [bat\|bowl]` / `+tl` | Their last 12 balls in this match | anyone |
| `+prevovers [@player] [bat\|bowl]` / `+po` | Their previous overs, ball by ball | anyone |
| `+h2h @batter @bowler` | Batter v bowler in this match | anyone |
| `+comm [count]` | Recent commentary | anyone |
| `+squads` / `+xi` | Both XIs: batted, yet to bat, bowling figures | anyone |
| `+required` / `+req` | Runs needed, wickets left, overs left today and in the match | anyone |
| `+strike` / `+crease` | Who is batting (and on strike, in multiplayer), who is bowling, dots this over | anyone |
| `+partnership [innings]` / `+pship` | Multiplayer: every partnership of the innings | anyone |
| `+talk <message>` / `/talk` | DM your own players in action: your batter(s) when you bat, your bowler when you bowl. The channel only sees that you sent a message; `/talk`'s reply only you see. Once every 10 s | captain |
| `+score` | Re-post the live scoreboard | anyone |
| `+web` / `+website` | The website link of this match (or of the match you are playing in) | anyone |
| `+scorecard [innings]` / `+sc` | Full batting & bowling card (menu to switch innings); `+sc <match id>` for an old match | anyone |
| `+instance` / `+i` | Match details | anyone |
| `+show <field>` | One detail: teams, captains, overs, days, score, target, settings… | anyone |
| `+sub <out> <in> [rep]` | Substitute a player mid-match (§5b) | that team's captain or the bot owner |
| `+matchsheet [match id]` / `+sheet` | Download the public JSON match sheet | anyone |

### Stats
| Command | What it does |
|---|---|
| `+profile [@user]` / `+me` | Profile card: matches, wins, runs, wickets, highest, hat-tricks, ducks, average, coins |
| `+userstats [@user] [scope] [image]` / `+stats` | Detailed batting, bowling and results. Buttons switch between **Overall**, **Friendly**, **Tournament**, **Per tournament**, **Past matches**, **Classic** and **Multiplayer** (scope words: `overall`, `friendly`, `tournament`, `tours`, `matches`, `classic`, `multi`). Add `image`, or press **🖼️ Image**, for a picture card |
| `+rankings [batting\|bowling\|allrounder]` / `+icc` | The overall player rankings (every match), as a picture and a list (see "Rankings" below) |
| `+trank [batting\|bowling\|allrounder]` | The tournament rankings (every tournament match, all tournaments combined) |
| `+myrank [@user]` | Your three rankings, rating, movement and best ever |
| `+compare @a [@b] [overall\|friendly\|tournament\|classic\|multi]` / `+cmp` | Two players side by side; the better figure of each row is marked |
| `+matchlog [@user]` / `+ml` | Recent matches |
| `+analysis [@player] [bat\|bowl] [match]` / `+an` | Input analysis (§6a) |
| `+lb <category> [server] [classic\|multi]` | The overall leaderboard: runs, wickets, coins, wins, matches, average, highest, hattricks, sixes, potm. Add `classic` or `multi` for one mode |
| `+tlb <category> [server]` | The tournament leaderboard: every tournament match, all tournaments combined (no coins) |
| `+setdesc <text>` | Profile description |
| `+exportprofile` | Download your profile (HandCricket JSON format) |

### Coins
| Command | What it does |
|---|---|
| `+balance` / `+bal` | Your wallet |
| `+daily` | 250 coins, +25 per streak day (up to 7 days) |
| `+weekly` | 1,500 coins |
| `+give @user <amount>` | Send coins |
| `+shop` | Titles, profile colours and badges |
| `+buy <item>` / `+inventory` / `+equip <item>` / `+unequip title\|color` | Manage cosmetics |

### Other
`+help` (menu), `+rules`, `+ping`, `+prefix` (server admins: `+prefix <new>` / `+prefix reset`).
Every command, with aliases and who may use it: `docs/COMMANDS.md`.

## 6a. Input analysis (`+analysis`)

`+analysis` (or `+an`) looks at the numbers a player picks and what an opponent could learn from them.

```
+an                 you: batting and bowling, as two pages
+an @Sam bowl       Sam's bowling only
+an match           only the match in this channel
```

It shows:
* how often each number is picked, with the runs and outs (or wickets) on each;
* runs, strike rate and average (or runs conceded, wickets and economy);
* the **favourite number**, how often the same number is picked twice in a row (random play: about 1 in 7),
  and patterns like "after a 6 you go 4 most of the time";
* a **style** (attacking, careful or balanced) and a **variety** score (100 = every number used equally);
* **tips**, once there are at least 12 inputs (`analysis_min_balls`).

It uses the player's last 50 finished matches (`analysis_matches`) plus the match in play here. Picks are
saved at the end of each match from version 2.3.0 on, including friendlies against bots.

---

### Rankings

The rankings work like the ICC's. There are two tables, each with batting, bowling and all-rounder rankings:

* **Overall rankings** (`+rankings`, `+rankings bowl`): **every match** you have played, friendlies and tournaments.
* **Tournament rankings** (`+trank`, `+trank bowl`): **every tournament match in history**, all
  tournaments combined. Friendlies never count here.

There are two leaderboards in the same way: the **overall leaderboard** (`+lb runs`) and the **tournament
leaderboard** (`+tlb runs`). `+myrank` shows your place in both rankings. On the website, the
**Leaderboards** menu has all four pages: Leaderboard, Tournament leaderboard, Rankings and Tournament rankings.

How a rating is worked out (the same in both tables):

* **Match points.** Each match gives you batting points and bowling points.
  * Batting points come from your runs, scaled by your strike rate compared with everyone's average (×0.7 to ×1.4). A fifty adds 10, a hundred adds 25, and not out adds 10%.
  * Bowling points: 20 per wicket, plus half the runs you saved compared with the average economy. A five-for adds 15, a hat-trick 20, and each maiden 2.
* **Big games count more.** A knockout match counts ×1.15, a semi-final ×1.25 and a final ×1.4. A win adds 5%.
* **Recent form counts most.** Each older match counts a little less than the one after it, and a match counts half once it is about six months old.
* **Experience.** You get your full rating after about 8 matches, so one great game can't put you top.
* **Scale.** About 500 is an average player. 1000 can never quite be reached. The all-rounder rating is batting × bowling ÷ 1000.
* **Who is ranked.** You need **2** matches in a table to be ranked in it (2 tournament matches for the tournament
  table), and you drop out after a year without one.
* **Movement.** ▲ / ▼ show your move since the last update, and "best" is your highest rating and rank ever.

`+rankings how` shows this in Discord. The bot owner can change every number in `config.toml` → `[rankings]`.

## 7. Restarts

Matches are saved as play goes on (at most about a second behind the last ball). If the bot restarts:
* lobbies come back with a new Join button;
* matches in play come back **paused** — the host or a captain types `+resume`;
* matches at stumps come back with the **Start next day** button.

---

## 8. Coins and rewards

New players start with 500 coins. Completed matches (at least 30 legal balls) pay every player:

| Reward | Coins |
|---|---|
| Playing | 50 |
| Win / draw / tie bonus | 150 / 60 / 100 |
| Each run / each wicket | 1 / 10 |
| Fifty / hundred | 50 / 150 |
| Five wickets in an innings | 100 |
| Hat-trick | 200 |
| Player of the Match | 100 |

Abandoned matches pay nothing and record no stats. Everything in the shop is cosmetic — coins never
affect a match. All amounts can be changed in `config.toml`.

---

## 9. Website

The website shows every match in play (scoreboard updates every few seconds), tournaments being played
and their next fixtures, all results with full scorecards and ball-by-ball commentary, leaderboards
(runs, wickets, average, strike rate, economy, 50s, 5-fors and more), a **Rules** page and a page for every
player — with friendly and tournament figures split, a line per tournament and their rankings. The
**Rankings** page has the batting, bowling and all-rounder tables, and the **Status** page shows whether the
bot is up (uptime, version, every system and 90 days of uptime). Points tables can be downloaded as a
picture. The scorecard and profile embeds in Discord link straight to it once `website_url` is set.

---

## 10. FAQ

**Nothing happens when I type a number.** Type it in the bot's **DMs**, not the server, and only after
the prompt arrives. Make sure server DMs are allowed (Server → Privacy Settings → Direct Messages).

**Can I be in two matches?** No — your DM picks would be ambiguous. Leave or finish the first one.

**Why didn't our last player bat?** Your match uses the rule "Innings ends with one batter left" (the
"last man" rule; the lobby card shows it). The host can change it before the start with
`+settings last_man_bats 1`. Multiplayer matches start with this rule on.

**In multiplayer, why didn't I get a ball DM?** You're the non-striker. You get a DM after every ball
telling you what happened; you bat when odd runs or the end of an over bring you on strike.

**We have to stop.** At stumps just leave it. Mid-day, the host, a captain or an organiser can `+pause`.
Everything is saved. To carry on, `+resume` and both captains press Confirm.

**Someone left the server.** Bring in a substitute from the bench (or the tournament roster) with
`+sub` — or the host can `+yeet` to abandon; nothing is recorded.

**Our rep stopped batting at 30.** That's the rep run cap (§5a). The host can change it before the start
with `+settings rep_run_cap <n>`.

**Why isn't our rep in the bowler list?** Reps can't bowl unless the host turns on `rep_can_bowl`.


---

## Tournaments

When your server runs a tournament, `+tour` shows it. Sign up with `+tour register` while registration
is open, then create a team (`+tour team create <name>`) or accept a captain's invite (`+tour accept`).
`+tour me` shows your team and next match; `+tour table`, `+tour bracket` and `+tour stats` follow the
competition (table, fixtures and bracket come with a picture), and `+tour panel` posts buttons for all of it. Tournament matches are played like any other — the captain opens a lobby with `+create`
and marks it with `+tm`, and only the two teams' players can join. Full guide: `docs/TOURNAMENTS.md`.
