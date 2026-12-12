// node player_guide.js <repo root> <out.docx>
const path = require("path");
const fs = require("fs");
const { Doc } = require("./lib");

const ROOT = process.argv[2];
const OUT = process.argv[3];
const WEB = path.join(ROOT, "website", "BSW Test Cricket Bot Website");
const g = JSON.parse(fs.readFileSync(path.join(WEB, "assets", "guide.json"), "utf8"));
const SITE = "https://bsw-handcricket.vercel.app";

const doc = new Doc("Player Guide", "Everything you need to play, follow and enjoy Test-match hand cricket on Discord");
doc.cover({ logo: path.join(ROOT, "core/assets/images/bot/Bot Logo.jpg"), kicker: "BSW Test Cricket", version: g.version, date: "December 2026", audience: "Players, hosts, captains and tournament organisers" });
doc.contents();

// 1
doc.h1("1. Welcome");
doc.lede("BSW Test Cricket brings the playground game of hand cricket to Discord in its longest and most tactical form: the Test match.");
doc.p("Two teams of up to 11 players play **four innings over several days**, with declarations, the follow-on, stumps at the end of each day and a full scorecard. Every ball is a blind duel played in the bot's **direct messages (DMs)**: the batter and the bowler each pick a number from 0 to 6 at the same time, and nobody sees the other's pick.");
doc.p("The bot also keeps your career statistics, runs tournaments in your server, ranks the best players overall and in tournaments like the ICC does, pays coins you can spend on cosmetics, and has a website with live scores.");
doc.h2("How to read this guide");
doc.bullets([
  "Commands start with the prefix `+`, which works in every server. A server admin can add the server's own prefix as well (`+prefix !`). Type commands in the server channel where the match is, unless the guide says otherwise.",
  "Words in `<angle brackets>` must be filled in. Words in `[square brackets]` are optional. A `|` means \"one of these\".",
  "`@player` means mention someone (type @ and pick their name). Most commands also accept a name or a Discord ID.",
  "Section 2 is a 5-minute start. Sections 3 to 11 explain everything in detail. Section 12 lists every command.",
]);
doc.callout("Most important tip", "Allow DMs from server members. In Discord, open the server menu, then **Privacy settings**, and turn on **Direct messages**. If the bot can't DM you, you can't play your balls.");

// 2
doc.h1("2. Quick start: your first match");
doc.steps([
  "**Get the bot.** A server admin adds the bot (the Add to Discord link on the website's About page). It needs to read and send messages, embed links and attach files in your cricket channel.",
  "**Open your DMs** to server members (see the tip above).",
  "**Create a lobby.** In the channel, type `+create`. You are now the **host**. A lobby card shows both teams and the settings.",
  "**Everyone joins.** Players press **Join Match** or type `+join`. They go into Team A and Team B in turn. The first player in each team is its **captain**.",
  "**Set the length.** The host picks overs per day with `+so 20` and the number of days with `+sd 3`.",
  "**Toss.** The host or a captain presses **Toss** (or `+toss`). A captain calls Heads or Tails, and the winner chooses to bat or bowl.",
  "**Start.** The host presses **Start** (or `+start`). Captains pick the opening batter and bowler from menus.",
  "**Play.** When it's your turn, the bot DMs you. Type a number from **0 to 6** in that DM.",
  "**Follow along** on the live scoreboard in the channel, or on the match page of the website.",
  "**Finish.** The match ends with a win, a tie or a draw. A scorecard picture, the Player of the Match and everyone's coins are posted.",
]);
doc.callout("Short of players?", ["`+join rep` adds a **representative**: a player with a run cap who usually doesn't bowl (section 7).", "In a friendly, the host can add bot players (Bot 1, Bot 2 …) with `+ab B 2` (section 7)."]);

// 3
doc.h1("3. Playing a ball");
doc.p("When it's your turn, the bot sends you a DM with the situation. **Type one number from 0 to 6** in that DM. You have **30 seconds** (the host may change this). The other player picks at the same time.");
doc.table(["Batter picks", "Bowler picks", "What happens"], [
  ["The same number as the bowler", "The same number", "**OUT.** The bowler takes the wicket."],
  ["Any number", "A different number from 1 to 6", "The batter scores **their own number**. 0 is a dot ball."],
  ["Anything", "**0**", "**No-ball.** 1 run to the batting side plus the batter's number (theirs to keep), the ball is bowled again, and the batter can't be out. If the batter doesn't answer, it's only an AFK."],
], [3, 3, 5]);
doc.h2("The five-dot rule");
doc.p("A batter may play four 0s in one over. A **fifth 0 in the same over is out**. This isn't a wicket for the bowler. A new batter always starts with a fresh count, and your prompt shows how many dots you have. In multiplayer the four dots are for the over, shared by both batters.");
doc.h2("What the DMs show you");
doc.bullets([
  "**The prompt:** the score, the situation (lead, deficit or target, overs left today), both players' figures, this over so far, and a warning if you have missed balls.",
  "**After the ball:** what the other player picked, the result, and the updated situation.",
  "Only numbers 0 to 6 typed in the bot's DMs count. Anything else is ignored, and a number above 6 gets an error reply.",
]);
doc.h2("Picking well");
doc.p("Bowlers try to guess the batter's number; batters try to avoid the bowler's. Patterns get noticed: `+tl @player` shows someone's last 12 picks, `+h2h @batter @bowler` shows a duel, and the **Bat** and **Bowl** buttons on the scoreboard show the last 6 inputs of the players in. Mix it up.");
doc.h2("Analyse your play");
doc.p("`+analysis` (or `+an`) studies the numbers you pick: how often you pick each one, the runs and outs on each, your favourite number, how often you repeat your last number, and patterns such as \"after a 6 you go 4\". It gives you a style, a variety score (100 = every number used equally) and tips once there are 12 inputs.");
doc.code("+an                 you: batting and bowling, as two pages\n+an @Sam bowl       Sam's bowling only\n+an match           only the match in this channel");
doc.p("It uses your last 50 finished matches plus the match in play. Picks are saved at the end of each match, including friendlies against bots.");

// 4
doc.h1("4. The rules of a Test match");
doc.h2("Overs, bowlers and batters");
doc.bullets([
  "An over has **6 legal balls**. No-balls don't count.",
  "**Nobody bowls two overs in a row.** The bowling captain picks the next bowler while the current over is bowled.",
  "When a batter is out, the batting captain picks who goes next. If they planned it with `+np @player`, that player goes in at once. Otherwise they get a menu for 20 seconds, then the next player in the team list goes in.",
  "If the bowling captain doesn't pick in time, the next bowler in rotation bowls, so the game never stops.",
]);
doc.h2("Innings");
doc.p("A Test has up to **four innings**: each team bats twice. An innings ends when:");
doc.bullets([
  "the batting side is **all out**. The lobby card shows which rule your match uses: **\"Last batter bats alone\"** (the innings ends when every batter is out) or **\"Innings ends with one batter left\"** (the last batter has no partner, so they don't bat). The host can switch with `+settings last_man_bats 1` or `0`;",
  "the batting captain **declares**;",
  "it reaches the **innings over limit** (by default the same as the overs per day; `+settings innings_overs <n>`, 0 = no limit);",
  "the side batting fourth reaches the **target**.",
]);
doc.h2("Multiplayer mode");
doc.p("Create a lobby with `+c multi` (or `+c mp`) for a **multiplayer** Test. The rules are the same as a classic match, but **two batters are at the crease together**:");
doc.bullets([
  "The batter **on strike** picks a number in DMs as usual. The other batter is the **non-striker** and waits at the other end.",
  "An **odd number of runs** (1, 3 or 5) swaps the strike. Strike also swaps at the **end of every over**.",
  "A **new batter** comes in on strike after a wicket.",
  "**Dots are shared:** 4 dots per over for both batters together. The 5th dot in the over is out, whoever plays it, and a new batter carries on with the over's count.",
  "Both batters get DMs: the non-striker sees what happens on every ball (titled **\"At the other end\"**).",
  "Each team needs **at least 2 players**. The host can switch an open lobby with `+mode multi` or `+mode classic`.",
  "The last-batter rule also applies. In multiplayer it is **off by default** (the innings ends when only one batter is left); the host can turn it on with `+settings last_man_bats 1`, and then the last batter bats on alone.",
  "`+strike` shows who is on strike and who is at the other end; `+partnership` shows the current and past partnerships.",
]);
doc.p("Multiplayer matches count in your career stats and have their own leaderboards: `+lb runs multi`, `+stats` (**Multiplayer** button), `+cmp @a @b multi`.");
doc.h2("Declaring");
doc.p("The **batting captain** can close the innings with `+declare` and then press **Yes**. It is allowed once at least **5 overs** have been bowled in the innings (the host can change this), but never in the 4th innings. It takes effect immediately.");
doc.h2("The follow-on");
doc.p("If the team batting second scores less than **50%** of the first innings score, the leading captain gets two buttons: **Enforce follow-on** (the trailing team bats again straight away) or **Bat again ourselves**. No answer within 2 minutes means the follow-on is not enforced.");
doc.h2("Days and stumps");
doc.p("The overs per day decide how long each day is. When they're bowled it's **stumps**: the match is saved and play stops. To start the next day, the host or a captain presses **Start next day** (or types `+resume`) when everyone is back, whether that's later the same day or next week.");
doc.bullets([
  "**Both captains must press Confirm** within 2 minutes. Whoever asked counts as confirmed, and computer captains confirm by themselves.",
  "A captain can press **Decline** to keep the match paused.",
  "Then the bot shows both squads for a minute, so captains can substitute anyone who isn't there today (section 7).",
  "When the last day ends without a result, the match is a **draw**.",
]);
doc.h2("Results");
doc.table(["Result", "When"], [
  ["Won by N wickets", "The side batting fourth reaches the target."],
  ["Won by N runs", "The side batting fourth is all out short of the target."],
  ["Won by an innings and N runs", "After three innings, the team that has batted twice is still behind the other team's one innings."],
  ["Tie", "The side batting fourth is all out with the scores level."],
  ["Draw", "Time runs out (the last day, or the 4th innings over limit) before a result."],
], [3, 7]);
doc.p("A **Player of the Match** is chosen from runs and wickets, and coins are paid (section 9). A **scorecard picture** is posted at every stumps and at the end. The bot also posts the **match sheet**, a JSON file with all the public details of the match (`+matchsheet` downloads it again).");
doc.h2("If you are away (AFK)");
doc.p("If you don't answer in time, the ball is replayed, and the channel and your next prompt show how many balls you have missed. Misses are counted **in total during an innings**; answering doesn't reset them, but each new innings starts at 0.");
doc.table(["Who", "3 misses", "3 more misses after that"], [
  ["Batter", "**Retired (AFK), not out.** The next player comes in. The captain can send them back later with `+np @player`.", "**Out (AFK).** It is not the bowler's wicket. The scorecard says \"AFK\"."],
  ["Bowler", "Someone else finishes the over. They can bowl again later.", "Taken off: they **can't bowl again this innings**."],
], [2, 5, 5]);
doc.p("If the bot can't DM you, it says so in the channel, and those balls count as misses.");
doc.h2("Pausing and restarts");
doc.bullets([
  "`+pause` stops the match after the current ball (host, captains, or tournament organisers). Everything is saved. `+resume` carries on; both captains confirm.",
  "Every ball is saved. If the bot restarts, lobbies come back with a new Join button, matches in play come back **paused** (type `+resume`), and matches at stumps come back with **Start next day**.",
  "`+yeet` (host) abandons a match. Nothing is recorded and nobody is paid.",
]);

// 5
doc.h1("5. Hosts: running the lobby");
doc.p("The person who types `+create` is the **host**. Until the match starts, the host shapes it:");
doc.table(["To do this", "Type"], [
  ["Set overs per day (10 to 90)", "`+so 20`"],
  ["Set the number of days (1 to 5)", "`+sd 3`"],
  ["Rename a team", "`+ctn A Lions`"],
  ["Change a captain", "`+cc B @player`"],
  ["Swap two players between teams", "`+swap @a @b`"],
  ["Remove a player", "`+kick @player`"],
  ["Stop or allow new joiners", "`+ll` / `+ul` (or the **Lock** button)"],
  ["Switch between classic and multiplayer", "`+mode multi` / `+mode classic`"],
  ["Hand the host role to someone else", "`+ch @player`"],
  ["See or change advanced rules", "`+settings` / `+settings ball_timeout 45`"],
  ["Mark someone as a representative", "`+setrep @player on`"],
  ["Add or remove bot players (friendlies)", "`+ab B 2` / `+rb Bot 2` / `+rb all`"],
  ["Delete the lobby or abandon the match", "`+yeet`"],
], [6, 5]);
doc.h2("Advanced settings");
doc.p("Type `+settings` to see every rule and its value, and `+settings <name> <value>` to change one before the start. The host can also press **⚙️ Change a setting** under the list: only the host sees a button for each setting, and pressing one opens a form with the current value. Type the new value and press **Submit**. A wrong value is explained only to the host; a change is announced as a reply to the settings list, and the list updates. On/off settings take 1 or 0. In tournament matches the tournament decides, and these are locked.");
doc.table(["Setting", "What it controls"], [
  ["innings_overs", "Most overs in one innings (0 = no limit)"],
  ["follow_on_pct", "The follow-on is offered below this % of the first innings score"],
  ["min_declare_overs", "Overs that must be bowled before a declaration"],
  ["ball_timeout", "Seconds to send your number"],
  ["selection_timeout", "Seconds a captain has to pick a batter or bowler"],
  ["afk_max_strikes", "Missed balls before AFK action"],
  ["max_no_balls_per_over", "Change the bowler after this many no-balls in an over (0 = off)"],
  ["last_man_bats", "1 = the last batter bats alone; 0 = the innings ends with one batter left (multiplayer starts at 0)"],
  ["rep_run_cap", "Most runs a representative can score in an innings (0 = no cap)"],
  ["rep_can_bowl", "1 = representatives may bowl"],
  ["rep_retire_counts_wicket", "1 = a rep reaching the cap is retired out (a wicket); 0 = retired not out"],
  ["max_reps_per_team", "Most representatives per team (0 = no limit)"],
  ["max_subs_per_team", "Most substitutions per team (0 = no limit)"],
], [4, 7], { mono: [0] });

// 6
doc.h1("6. Captains");
doc.p("The first player in each team is its captain. The host (or the captain) can change it with `+cc A @player`. Captains:");
doc.bullets([
  "call the **toss** and choose to bat or bowl;",
  "choose the **opening batter and bowler**, then who comes in next and who bowls each over, from menus;",
  "can plan ahead with `+np @player`: a player from your batting side bats next, one from your bowling side bowls the next over. It also brings back a batter who retired AFK. Type just `+np` to get a menu of your side's players and pick from it;",
  "**declare** (`+declare`) and decide the **follow-on**;",
  "**confirm** a resume after stumps or a pause;",
  "**substitute** players (`+sub`, section 7) and kick players from their own team in the lobby.",
]);
doc.callout("Captain's checklist", ["Use `+xi` to see who has batted and who is yet to bat.", "Use `+req` in a chase for runs needed, wickets left and overs left today and in the match.", "Plan your next batter with `+np` before a wicket falls, so the game never waits."]);

// 7
doc.h1("7. Representatives, substitutes and bot players");
doc.h2("Representatives (R)");
doc.p("A **representative** lets a short side play. Join with `+join rep`, or the host marks someone with `+setrep @player on`. Reps are shown as **(R)** on the lobby card, the scoreboard, every scorecard and the match sheet.");
doc.table(["Rule", "Default", "Change it with"], [
  ["Most runs a rep can score in one innings", "30", "`+settings rep_run_cap <n>` (0 = no cap)"],
  ["What happens at the cap", "Retired out: a wicket, not the bowler's", "`+settings rep_retire_counts_wicket 0` (retired not out)"],
  ["Can reps bowl?", "No", "`+settings rep_can_bowl 1`"],
  ["Reps per team", "No limit", "`+settings max_reps_per_team <n>`"],
], [4, 3, 4]);
doc.bullets([
  "Runs past the cap don't count: a rep on 28 who hits a six gets 2 and walks off.",
  "A side needs **at least one non-rep** who can bowl before the match can start.",
  "A rep's runs count for the team, but **not for the rep's own stats**: no career runs, coins for runs, leaderboards or rankings. A rep's bowling (if reps may bowl) still counts.",
]);
doc.h2("Substitutes");
doc.p("When a player can't carry on, **that team's captain** asks a substitute to come in. The player coming in gets **Accept** and **Decline** buttons, and nothing changes until they press **Accept** (within 60 seconds). The captain who asked can press **Cancel**. Bot players don't need to accept.");
doc.code("+sub <player out> <player in>         e.g. +sub @Sam @Alex\n+sub <player out> <player in> rep     the substitute comes in as a rep (R)\n+sub                                  shows the bench and the substitutions so far");
doc.bullets([
  "**Never from the other team.** Players from the opposing side (in the match, on its bench or in its squad) are always refused.",
  "**Friendly:** anyone not already in the match. Players can wait on a team's bench with `+join sub A` or `+join sub B`.",
  "**Tournament:** a player from the team's registered squad, unless organisers allow outsiders with `+tour subs on`.",
  "In the lobby the substitute simply takes the place. During the match they take over at once (a ball in progress is replayed): at the crease if the player was batting, or finishing the over if bowling. The player who left is shown as \"retired, substituted\" and keeps their figures; both players get stats.",
  "If the captain was replaced, the captaincy passes to the substitute.",
]);
doc.h2("Bot players (friendlies only)");
doc.p("Short of people? The host adds bot players in the lobby with `+ab` (one, to the smaller team) or `+ab B 3`. They are named **Bot 1**, **Bot 2** and so on. Remove one with `+rb Bot 2` (or `+rb 2`), or all with `+rb all`. The longer names are `+addbot` and `+removebot`, and the older `+cpu add` / `+cpu remove` still work. Bots pick their own numbers and never bowl no-balls. A bot captain picks batters and bowlers, calls the toss and decides the follow-on instantly; a human on the same team always takes over the captaincy.");
doc.callout("Bots and stats", "By default, a match with a bot in it records **no stats and pays no coins**, so bots can't be used to farm. Your picks are still saved for `+analysis`. Bots can't play in tournaments.");

// 8
doc.h1("8. Following a match, stats and rankings");
doc.h2("Live information");
doc.p("The **live scoreboard** in the channel updates after every ball: score, run rate, lead or target, the batter and bowler, this over, fall of wickets and overs left today. When the score changes it moves back to the bottom of the chat (at most every 20 seconds) so it never scrolls away. Its **Match page** button opens the match on the website. Its **Bat** and **Bowl** buttons show the last 6 inputs of the batter or bowler in now: what they picked, what the other player picked and what happened, with the wicket ball marked. Only you see the list.");
doc.table(["Command", "Shows"], [
  ["+score", "The live scoreboard again"],
  ["+web", "The website link of the match (live score, scorecard, commentary)"],
  ["+pl", "Teams, score, situation, squads and every setting"],
  ["+strike", "Multiplayer: who is on strike and who is at the other end"],
  ["+partnership", "Multiplayer: the current and past partnerships"],
  ["+req", "Runs needed, wickets left, overs left today and in the match"],
  ["+xi", "Both XIs: who has batted, who is yet to bat, bowling figures"],
  ["+comm [count]", "The last balls of commentary"],
  ["+mstats [@player]", "A player's batting and bowling in this match"],
  ["+tl [@player] [bat|bowl]", "A player's last 12 balls"],
  ["+po [@player] [bat|bowl]", "Previous overs, ball by ball"],
  ["+h2h @batter @bowler", "The duel between two players in this match"],
  ["+an [@player] [match]", "Input analysis: patterns and tips"],
  ["+sc [innings | match id]", "The full batting and bowling card"],
  ["+show <thing>", "One detail, e.g. +show target"],
], [4, 7], { mono: [0] });
doc.h2("Your career stats");
doc.bullets([
  "`+me` or `+profile @user`: a profile card with matches, wins, runs, wickets, highest score, hat-tricks, ducks, average, coins, title and badges.",
  "`+stats`: detailed batting, bowling and results. Buttons switch between **Overall**, **Friendly**, **Tournament**, **Classic**, **Multiplayer**, **Per tournament** and **Past matches**. Add `image` or press **🖼️ Image** for a picture card you can share.",
  "`+cmp @a @b`: two players side by side; the better figure in each row is marked.",
  "`+ml`: your recent matches. `+lb runs`: leaderboards (runs, wickets, coins, wins, matches, average, highest, hattricks, sixes, potm; add `server` for this server only, or `classic` / `multi` for one mode). `+tlb runs`: the **tournament leaderboard**, which adds up every tournament match in history (no coins board).",
  "`+setdesc <text>` sets your profile description; `+export` downloads your profile as a file.",
]);
doc.p("Matches shorter than 30 legal balls, abandoned matches and (by default) matches with bot players record no stats.");
doc.h2("Rankings (ICC style)");
doc.p("There are two sets of rankings, each with three tables: **batting**, **bowling** and **all-rounder**.");
doc.table(["Rankings", "Uses", "See them with"], [
  ["Overall (the default)", "Every match: friendlies and tournaments", "`+rankings`, `+rankings bowl`, `+icc ar`"],
  ["Tournament", "Every tournament match in history, all tournaments combined", "`+trank`, `+trank bowl`"],
], [3, 4, 4]);
doc.p("`+myrank` shows your place in both. On the website, the **Leaderboards** menu has four pages: Leaderboard, Tournament leaderboard, Player rankings and Tournament rankings.");
doc.bullets([
  "**Match points.** Batting points come from your runs, scaled by your strike rate against the average (×0.7 to ×1.4); a fifty adds 10, a hundred 25, and not out adds 10%. Bowling points: 20 per wicket plus half the runs you saved against the average economy; a five-for adds 15, a hat-trick 20, each maiden 2.",
  "**Big games count more.** Knockout ×1.15, semi-final ×1.25, final ×1.4. A win adds 5%.",
  "**Recent form counts most.** Older matches count a little less each time, and a match counts half after about six months.",
  "**Experience.** You reach your full rating after about 8 matches, so one great game can't put you top.",
  "**Scale.** About 500 is an average player; 1000 can never quite be reached. All-rounder = batting × bowling ÷ 1000.",
  "**Who is ranked.** You need **2** matches (tournament matches for the tournament rankings), and you drop out after a year without one. ▲ ▼ show your movement; \"best\" is your highest rating and rank ever.",
]);

// 9
doc.h1("9. Coins and the shop");
doc.p("New players start with **500 coins**. Everything in the shop is cosmetic: coins never change a match. A completed match (at least 30 legal balls) pays every player:");
doc.table(["Reward", "Coins"], [
  ["Playing", "50"], ["Win / draw / tie bonus", "150 / 60 / 100"], ["Each run / each wicket", "1 / 10"],
  ["Fifty / hundred", "50 / 150"], ["Five wickets in an innings", "100"], ["Hat-trick", "200"], ["Player of the Match", "100"],
], [7, 4]);
doc.bullets([
  "`+daily`: 250 coins, plus 25 for each day in a row you claim (up to 7 days). `+weekly`: 1,500 coins.",
  "`+bal` shows your wallet; `+give @user 200` sends coins.",
  "`+shop` lists titles, profile colours and badges. `+buy <id>`, `+inv`, `+equip <id>` and `+unequip title|color` manage them.",
]);
doc.p("The bot owner can change these amounts, so your server may differ.");

// 10
doc.h1("10. Tournaments");
doc.p("A server can run one tournament at a time: a **league**, **pools then knockouts**, or a **straight knockout**. Tournament matches count for both the overall and the tournament rankings.");
doc.h2("As a player");
doc.steps([
  "`+tour` shows the tournament. `+tour panel` posts buttons for the table, fixtures, bracket, leaders and teams.",
  "Sign up with `+tour register` while registration is open.",
  "Create a team with `+tour team create <name> [tag]` (you become captain), accept a captain's invite with `+tour accept`, or join directly with `+tour team join <team>` if allowed.",
  "`+tour me` shows your team, next match and stats.",
  "To play a fixture, someone runs `+create`, then `+tm <match number>` (or answers Yes when `+create` asks). The lobby takes the tournament's team names and rules, and only the two teams' players can join.",
  "Results, the points table picture and the rankings update by themselves after each match.",
]);
doc.h2("As a captain");
doc.bullets([
  "Invite players with `+tour invite @user`; manage your team with `+tour team kick|captain|vice @user`, `rename`, `tag` or `disband` while rosters are open.",
  "Host your own fixtures with `+create` and `+tm <number>`.",
]);
doc.h2("As an organiser");
doc.p("Organisers are the tournament host, staff added with `+tour staff add`, members with the organiser role, and anyone with Manage Server. **Creating** a tournament needs Administrator.");
doc.steps([
  "`+tour create <name>` creates it.",
  "`+tour set` changes the format, pools, overs, days, points, registration and more (`+tour settings` lists them).",
  "`+tour open` opens registration; teams form; `+tour lock` closes the transfer window.",
  "`+tour generate` previews the fixtures; `+tour start` starts the tournament.",
  "`+tour schedule <number> <time>` sets match times (players get reminders). `+tour result`, `+tour walkover` and `+tour fixture reset` fix results by hand.",
  "The knockout is built automatically, and the tournament ends after the final.",
]);
doc.p("Organisers can also manage the tournament on the website after logging in with Discord. The full list of organiser commands is in section 12.");

// 11
doc.h1("11. The website");
doc.p(`The website (${SITE}) shows:`);
doc.bullets([
  "**Live:** every match in play, with a scoreboard that updates every few seconds.",
  "**Results:** finished matches with full scorecards, ball-by-ball commentary and squads.",
  "**Leaderboard and Rankings:** career leaders and the batting, bowling and all-rounder tables.",
  "**Player pages:** friendly and tournament figures, a line per tournament, form and rankings. Use the search box to find someone.",
  "**Guide:** How to play, Features, every command, and the Rules.",
  "**Tournaments:** tables (downloadable as a picture), fixtures and brackets. Log in with Discord to see your tournaments, and, as an organiser, manage them.",
  "**Status:** whether the bot is up, its version, every system and 90 days of uptime.",
]);

// 12
doc.h1("12. Every command");
doc.p(`All ${g.categories.reduce((n, c) => n + c.commands.length, 0)} commands that players, hosts, captains and tournament organisers can use. Bot-owner commands are not listed. Each entry shows the usage, other names (aliases), who can use it, when it's useful, how to use it and examples.`);
for (const cat of g.categories) {
  doc.h2(`${cat.title}`);
  doc.p(cat.intro, { run: { color: "5D6A60" } });
  for (const c of cat.commands) {
    doc.h3("`" + c.usage + "`");
    doc.p(c.what);
    if (c.aliases.length) doc.label("Also", c.aliases.map((a) => "`" + a + "`").join(", "));
    doc.label("Who", c.who);
    doc.label("Use it when", c.use);
    doc.label("How", c.how.join(" "));
    doc.label("Examples", c.examples.map((x) => "`" + x + "`").join("   "));
    if (c.tips.length) doc.label("Good to know", c.tips.join(" "));
  }
}

// 13
doc.h1("13. Questions and answers");
const faq = [
  ["Nothing happens when I type a number.", "Type it in the bot's **DMs**, not the server, and only after the prompt arrives. Make sure DMs from server members are allowed."],
  ["Can I be in two matches at once?", "No. Your DM picks would be ambiguous. Finish or leave the first one."],
  ["Why didn't our last player bat?", "Your match uses the rule \"Innings ends with one batter left\". The lobby card shows it; the host can change it with `+settings last_man_bats 1` before the start."],
  ["How do I play with two batters at once?", "Create the lobby with `+c multi`, or switch an open lobby with `+mode multi`. Each team needs at least 2 players."],
  ["A command says it is switched off.", "The bot owner has switched off that command or group for a while (maintenance). Try again later."],
  ["We have to stop.", "At stumps, just leave it. During a day, the host or a captain types `+pause`. Everything is saved. Carry on with `+resume`; both captains confirm."],
  ["Someone left mid-match.", "Their captain brings in a substitute with `+sub @out @in`. Or the host abandons with `+yeet` (nothing is recorded)."],
  ["Our rep stopped batting at 30.", "That's the representative run cap. The host can change it before the start with `+settings rep_run_cap <n>`."],
  ["Why isn't our rep in the bowler list?", "Reps can't bowl unless the host turns on `+settings rep_can_bowl 1`."],
  ["My stats didn't change after a match.", "Matches under 30 legal balls, abandoned matches and (by default) matches with bot players record nothing."],
  ["I'm not in the rankings.", "You need at least 2 matches with stats for the overall rankings, and 2 tournament matches for the tournament rankings. Check both with `+myrank`."],
  ["The bot doesn't answer in our server.", "The bot only works in servers its owner has allowed. Ask your server admin, or check the website's Status page to see if the bot is up."],
];
for (const [q, a] of faq) {
  doc.h3(q);
  doc.p(a);
}

// 14
doc.h1("14. Words to know");
doc.table(["Word", "Meaning"], [
  ["Host", "The person who created the lobby. Sets it up and starts the match."],
  ["Captain", "Leads a team: toss, batting order, bowling changes, declarations, substitutes."],
  ["Innings", "One team's turn to bat. A Test has up to four."],
  ["Day / stumps", "Play is split into days of a set number of overs. Stumps is the end of a day."],
  ["Declare", "The batting captain ends their innings early."],
  ["Follow-on", "A team far behind is made to bat again straight away."],
  ["No-ball", "The bowler picked 0: one run plus the batter's number, the ball is bowled again, no wicket possible."],
  ["Multiplayer", "A mode with two batters at the crease; odd runs and the end of an over swap the strike."],
  ["Striker / non-striker", "The batter who picks the number / the batter waiting at the other end."],
  ["Partnership", "Runs two batters add together before one of them is out."],
  ["Representative (R)", "A player with a run cap who usually can't bowl, used when a side is short."],
  ["Substitute (sub)", "A player who replaces someone during the match."],
  ["Bot player", "A computer player (Bot 1, Bot 2 …), friendlies only."],
  ["AFK", "Away from keyboard: missing balls."],
  ["POTM", "Player of the Match."],
  ["Fixture", "A scheduled tournament match."],
], [3, 8]);

doc.save(OUT).then(() => console.log("wrote", OUT));
