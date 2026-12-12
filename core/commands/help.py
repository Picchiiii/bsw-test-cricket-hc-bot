import discord
from discord.ext import commands

from core.config import config
from core.ui import theme


def _pages():
    p = config.prefix
    g = config.game
    eco = config.economy
    pages = {}

    pages["home"] = ("🏠", "Welcome", (
        f"**{config.bot_name}** brings **Test-match hand cricket** to Discord — two teams, up to "
        f"{g['max_players']} players, four innings, multiple days, declarations and the follow-on.\n\n"
        f"**Quick start**\n"
        f"1. `{p}create` — open a lobby (`{p}create multi` for **multiplayer**: two batters bat together)\n"
        f"2. Everyone `{p}join` (or press **Join Match**)\n"
        f"3. Host: `{p}so 20` overs/day and `{p}sd 3` days\n"
        f"4. Host or a captain: `{p}toss` → captain picks Heads/Tails → winner picks Bat/Bowl\n"
        f"5. Host: `{p}start` — then play your balls **in my DMs**\n\n"
        f"🏆 Running a competition? See **Tournaments** in the menu (`{p}tour help`).\n"
        f"⌨️ `{p}` works in every server. Server admins can add their own prefix with `{p}prefix <new>`.\n\n"
        f"Use the menu below to explore every command and rule."))

    pages["lobby"] = ("🏟️", "Lobby & host", (
        f"`{p}create` / `{p}c` — create a match in this channel\n"
        f"`{p}create multi` — a **multiplayer** match: two batters bat together (see **Multiplayer**)\n"
        f"`{p}mode [classic|multi]` — show the modes; the host switches the lobby's mode\n"
        f"`{p}join` / `{p}j` — join (`{p}join rep` = join as a representative **(R)**)\n"
        f"`{p}join sub A|B` — sit on a team's bench as a substitute\n"
        f"`{p}leave` / `{p}l` — leave before the start\n"
        f"`{p}players` / `{p}pl` — lobby & teams (during a match: score, settings, squads and the match link)\n"
        f"`{p}so <{g['min_overs']}-{g['max_overs']}>` — overs per day\n"
        f"`{p}sd <{g['min_days']}-{g['max_days']}>` — number of days\n"
        f"`{p}ctn <A|B> <name>` — rename a team (captains: their own, `{p}ctn <name>`)\n"
        f"`{p}cc <A|B> @user` — change captain (host or that captain)\n"
        f"`{p}swap @a @b` or `{p}swap 1 5` — swap players between teams (by lobby number)\n"
        f"`{p}kick @user` — remove a player\n"
        f"`{p}ll` / `{p}ul` — lock / unlock the lobby\n"
        f"`{p}ch @user` — hand over host\n"
        f"`{p}settings` — advanced rules (innings over cap, follow-on %, timers, rep run cap…); the host changes "
        f"them with the **⚙️ Change a setting** button\n"
        f"`{p}addbot [A|B] [n]` / `{p}ab` — add bot players Bot 1, Bot 2 … (friendlies); `{p}removebot <Bot n|all>` / `{p}rb`\n"
        f"`{p}yeet` — delete the lobby / abandon the match\n\n"
        "The lobby card shows the tournament and match number (for tournament matches) and every match setting, "
        "with buttons: **Join Match**, **Leave**, **Lock/Unlock**, **Toss** and **Start** (Lock and Start are host-only; "
        "the host or a captain can press Toss)."))

    pages["play"] = ("🏏", "Playing a match", (
        f"`{p}toss` / `{p}t` — the host or either captain starts the toss\n"
        f"`{p}start` — host starts the match\n"
        f"Captains pick the **opening batter & bowler**, then an **on-deck** batter and the **next over's bowler** "
        f"from dropdowns (auto-picked after {g['selection_timeout']}s).\n\n"
        f"**Each ball:** the batter and bowler get a DM. Type a number **0–6** in the DM within "
        f"**{g['ball_timeout']}s**. Picks are blind.\n\n"
        f"`{p}score` — re-post the live scoreboard (it also moves to the bottom of the chat by itself when the "
        f"score changes, at most every {g.get('scoreboard_resend_seconds', 20)}s). Its **Bat** and **Bowl** buttons "
        f"show the current batter's or bowler's last 6 inputs, with the wicket balls marked (only you see them)\n"
        f"`{p}np [@player]` — captain picks the next batter (batting side) or next over's bowler (bowling side); "
        f"`{p}np` alone opens the menu. "
        f"If a batter is out and nobody was picked, the captain gets {g.get('next_player_timeout', 20)}s, then the next "
        f"player in the list goes in\n"
        f"`{p}web` / `{p}website` — the website link of this match (or the one you are playing in)\n"
        f"`{p}scorecard [innings]` / `{p}sc` — full batting & bowling card\n"
        f"`{p}declare` / `{p}dec` — batting captain declares\n"
        f"`{p}pause` — host, captains, tournament organisers or the bot owner pause after the current ball\n"
        f"`{p}resume` / `{p}nd` — next day after stumps, or resume a pause (host, captain or bot owner). "
        f"**Both captains** must press Confirm within {int(g.get('resume_confirm_seconds', 120)) // 60} minutes\n"
        f"`{p}instance` / `{p}show <thing>` — match details\n"
        f"`{p}sub <out> <in> [rep]` — that team's captain (or the bot owner) asks a player to come in; they press "
        f"**Accept** or **Decline**\n"
        f"`{p}matchsheet [match id]` — download the public JSON match sheet"))

    pages["live"] = ("📡", "During a match", (
        f"`{p}mstats [@player]` / `{p}ms` — their batting & bowling in this match (+ tournament totals in a tournament match)\n"
        f"`{p}timeline [@player] [bat|bowl]` / `{p}tl` — their last 12 balls (batting or bowling, whichever fits)\n"
        f"`{p}prevovers [@player] [bat|bowl]` / `{p}po` — their previous overs, ball by ball\n"
        f"`{p}h2h @batter @bowler` — batter v bowler in this match\n"
        f"`{p}comm [count]` — recent commentary\n"
        f"`{p}squads` / `{p}xi` — both XIs: batted, yet to bat, bowling figures\n"
        f"`{p}required` / `{p}req` — runs needed, wickets left, overs left today and in the match\n"
        f"`{p}strike` / `{p}crease` — who is batting (and on strike), who is bowling, dots this over\n"
        f"`{p}partnership [innings]` / `{p}pship` — multiplayer: this innings' partnerships\n"
        f"`{p}talk <message>` or `/talk` — captain: DM your batter(s) or bowler in action\n"
        f"`{p}np @player` — captain picks who goes next\n"
        f"`{p}analysis [@player] [bat|bowl] [match]` / `{p}an` — the numbers they pick, their patterns and tips "
        f"(saved matches, or `match` for this one)\n"
        "**Bat** / **Bowl** buttons on the live scoreboard: the last 6 inputs of the batter or bowler in now\n\n"
        "Ball DMs show the score, the situation (lead/target), this over and your AFK count."))

    pages["multi"] = ("👥", "Multiplayer", (
        f"`{p}create multi` (or `{p}mode multi` in a lobby) — **two batters bat together**. Every other rule is the "
        f"classic one.\n\n"
        "• The batting captain picks **two openers**: the first is on strike, the second waits at the other end\n"
        "• Only the batter **on strike** gets the ball DM. **Odd runs** (1, 3, 5) swap the strike, and so does the "
        "**end of every over**\n"
        "• The batter at the other end gets a DM after every ball: what happened and whether they face next\n"
        "• When a batter is out, the new batter comes in **on strike**\n"
        "• Dots: **4 per over for both batters together** — the 5th dot in the over is out, whoever plays it\n"
        f"• Last batter: `{p}settings last_man_bats 0` (default here) ends the innings when one batter is left; "
        f"`1` lets them bat on alone\n"
        "• Each team needs at least **2 players**\n\n"
        f"`{p}strike` — who's on strike • `{p}partnership` — partnerships • `{p}userstats multi` and "
        f"`{p}lb runs multi` — multiplayer-only stats"))

    pages["squad"] = ("🎗️", "Reps, subs & bots", (
        "**Representatives (R)**\n"
        f"• Join with `{p}join rep`; the host can mark someone with `{p}setrep <player> on|off`\n"
        f"• A rep may score at most **{g.get('rep_run_cap', 30)}** runs an innings (host: `{p}settings rep_run_cap <n>`, 0 = no cap). "
        "Runs past the cap don't count; on reaching it the rep is **retired out** (a wicket) — or retired not out with "
        f"`{p}settings rep_retire_counts_wicket 0`\n"
        f"• Reps **don't bowl** unless `{p}settings rep_can_bowl 1`. A side needs at least one non-rep to start\n"
        "• Reps are shown as **(R)** on every scorecard and the website\n"
        "• A rep's runs count for the team, but **not** for the rep's own stats, coins, leaderboards or rankings\n\n"
        "**Substitutes**\n"
        f"• `{p}sub <out> <in>` — that team's captain or the bot owner asks; the player coming in must press "
        f"**Accept** (or **Decline**), and the captain can **Cancel**. Players from the "
        f"other team can't be brought in. **Friendly:** anyone who isn't already in the match. "
        f"**Tournament:** a player from the team's registered squad (organisers can allow outsiders with `{p}tour subs on`)\n"
        "• When play resumes (next day or after a pause) the bot shows both squads first — sub anyone who isn't "
        "there today, then press **Start play**\n"
        "• Mid-match the substitute takes over straight away — at the crease, in the over (a rep can't bowl, so "
        "someone else finishes it) and as captain if needed. The outgoing player's figures stay on the card\n"
        f"• Limit per team: `{p}settings max_subs_per_team <n>`\n\n"
        "**Bot players** (friendly matches only)\n"
        f"• `{p}ab [A|B] [count]` (`{p}addbot`) adds **Bot 1**, **Bot 2** …; `{p}rb <Bot n|all>` (`{p}removebot`) "
        "takes them out — host, in the lobby\n"
        "• Bots play their own numbers and make captain calls instantly"
        + ("; matches with a bot don't count for stats or coins" if not g.get("cpu_matches_count") else "")
        + "\n\n**Match sheet** — when a match ends the result comes with `match_<id>.json` "
        f"(teams, rules, every innings, substitutions, player totals). `{p}matchsheet [id]` gets it again."))

    pages["rules"] = ("📜", "Test rules", (
        "**Scoring**\n"
        "• Same number from batter and bowler → **OUT** (bowler gets the wicket)\n"
        "• Different numbers → batter scores **their** number\n"
        "• Bowler picks **0** → **No Ball**: +1 run **plus the batter's number**, ball replayed, batter can't be out "
        "(no answer from the batter = only an AFK)\n"
        "• A batter may play **four** 0s in an over — the **5th dot** in the same over is **out** (not a bowler's wicket)\n\n"
        "**Innings & overs**\n"
        "• 6 legal balls an over; nobody bowls two overs in a row\n"
        "• An innings ends when the side is **all out** (one batter left unpartnered), is **declared**, or hits "
        "the innings over cap (default = overs per day)\n\n"
        "**Days**\n"
        "• When the day's overs are bowled it's **Stumps** — resume the next day with the button or "
        f"`{p}resume`. Out of days → **Draw**.\n\n"
        "**Declarations** — batting captain only, not in the 4th innings, after "
        f"{g['min_declare_overs']} overs.\n"
        f"**Follow-on** — if the side batting 2nd makes less than **{g['follow_on_pct']}%** of the 1st-innings "
        "score, the leading captain may make them bat again.\n\n"
        "**Results** — chase the target in the 4th innings to win by wickets; bowl them out to win by runs; "
        "lead on aggregate after the 3rd innings to win by **an innings**; level scores all out = **Tie**.\n\n"
        f"**AFK** — misses are counted **in total** (not in a row) and reset each innings. A batter who reaches "
        f"{g['afk_max_strikes']} is **retired** and the next player comes in; the captain can send them back later "
        f"(`{p}np`). Reaching {g['afk_max_strikes']} again → **out (AFK)**. It is never the bowler's wicket. "
        f"A bowler who reaches {g['afk_max_strikes']} is replaced for the rest of the over (they may bowl later); "
        f"the second time they can't bowl again that innings."))

    pages["tournament"] = ("🏆", "Tournaments", (
        "Run a full tournament in your server — teams, pools, fixtures, points table, knockout bracket and "
        "tournament stats. **One tournament per server at a time.**\n\n"
        f"**Creating** needs the **Administrator** permission. **Organisers**: the host, Manage Server, the "
        f"tournament's organiser role or staff. The bot owner can `{p}tour takeover`.\n"
        f"`{p}tour create <name>` → `{p}tour set format league|groups|knockout` → `{p}tour open` → `{p}tour start`\n"
        f"`{p}tour settings` • `{p}tour schedule <no> <time>` • `{p}tour result <no> <team|draw|tie|nr>`\n\n"
        f"**Players & captains**\n"
        f"`{p}tour register` • `{p}tour team create <name>` • `{p}tour invite @user` • `{p}tour accept`\n\n"
        f"**Playing a tournament match**\n"
        f"`{p}create` — the bot asks if it's a tournament match — or `{p}tm <match number>` at any time before "
        f"`{p}start`. Only the two teams' players can join, the tournament's rules are applied, and the result "
        f"updates the table and bracket by itself.\n\n"
        f"**Everyone**\n"
        f"`{p}tour` • `{p}tour panel` (buttons) • `{p}tour fixtures` • `{p}tour table` • `{p}tour bracket` • "
        f"`{p}tour stats` • `{p}tour teams` • `{p}tour me`\n"
        f"Table, fixtures and bracket come with a **picture** (PNG); `{p}tour table image` sends just the picture, "
        f"and the table picture is posted after every group match.\n\n"
        f"`{p}tour help` lists every tournament command."
        + (f"\n🌐 Tournament pages & management: {config.website_url}/#/tournaments" if config.website_url else "")))

    pages["stats"] = ("📊", "Stats & profile", (
        f"`{p}profile [@user]` / `{p}me` — profile card\n"
        f"`{p}userstats [@user] [overall|friendly|tournament|tours|matches]` / `{p}stats` — buttons switch between "
        f"overall, friendly-only, tournament-only, each tournament, and past matches. Add `image` (or press "
        f"**🖼️ Image**) for a picture card\n"
        f"`{p}rankings [batting|bowling|allrounder]` / `{p}icc` — the overall ICC-style player rankings, from every "
        f"match (`{p}rankings how` explains them)\n"
        f"`{p}trank [batting|bowling|allrounder]` — the tournament rankings, from every tournament match in history, "
        f"all tournaments combined\n"
        f"`{p}myrank [@user]` — a player's rankings in both tables, best rating and movement\n"
        f"`{p}compare @a [@b] [overall|friendly|tournament|classic|multi]` — two players side by side\n"
        f"`{p}matchlog [@user]` / `{p}ml` — recent matches\n"
        f"`{p}analysis [@player] [bat|bowl] [match]` / `{p}an` — which numbers you pick, what happens on each, the "
        f"patterns an opponent could read, and tips\n"
        f"`{p}leaderboard <runs|wickets|coins|wins|matches|average|highest|hattricks|sixes|potm> [server]` "
        f"/ `{p}lb` — the overall leaderboard, from every match. Add `classic` or `multi` for one mode\n"
        f"`{p}tlb <runs|wickets|wins|…> [server]` — the tournament leaderboard, from every tournament match, all "
        f"tournaments combined\n"
        f"`{p}setdesc <text>` — profile description\n"
        f"`{p}exportprofile` — download your profile (HandCricket JSON format)"
        + (f"\n\n🌐 Live matches & full stats: {config.website_url}" if config.website_url else "")))

    pages["economy"] = ("🪙", eco["currency_name"], (
        f"`{p}balance` / `{p}bal` — your wallet\n"
        f"`{p}daily` — {eco['daily']} {theme.COIN} (+{eco['daily_streak_bonus']} per streak day, up to "
        f"{eco['daily_streak_cap']})\n"
        f"`{p}weekly` — {eco['weekly']} {theme.COIN}\n"
        f"`{p}give @user <amount>` — send coins\n"
        f"`{p}shop` • `{p}buy <item>` • `{p}inventory` • `{p}equip <item>` • `{p}unequip title|color`\n\n"
        f"**Match rewards** (completed matches of {eco['min_balls_for_rewards']}+ balls)\n"
        f"Play {eco['participation']} • Win +{eco['win']} • Draw +{eco['draw']} • Tie +{eco['tie']}\n"
        f"Per run +{eco['per_run']} • per wicket +{eco['per_wicket']} • 50 +{eco['fifty']} • 100 +{eco['hundred']}\n"
        f"5-for +{eco['five_wickets']} • Hat-trick +{eco['hattrick']} • Player of the Match +{eco['potm']}"))
    return pages


def _embed(key, pages):
    emoji, title, body = pages[key]
    e = discord.Embed(title=f"{emoji} {title}", description=body, color=theme.CREAM)
    e.set_footer(text=theme.footer_text(f"Prefix: {config.prefix}"))
    return e


class HelpSelect(discord.ui.Select):
    def __init__(self, pages):
        self.pages = pages
        super().__init__(placeholder="Choose a help topic…", options=[
            discord.SelectOption(label=title, emoji=emoji, value=key) for key, (emoji, title, _) in pages.items()])

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.edit_message(embed=_embed(self.values[0], self.pages), view=self.view)


class HelpView(discord.ui.View):
    def __init__(self, pages):
        super().__init__(timeout=300)
        self.add_item(HelpSelect(pages))
        if config.website_url:
            self.add_item(discord.ui.Button(label="Website", emoji="🌐", style=discord.ButtonStyle.link, url=config.website_url))
        if config.support_url:
            self.add_item(discord.ui.Button(label="Support", style=discord.ButtonStyle.link, url=config.support_url))


def help_command(bot: commands.Bot):

    @bot.command(name="help", aliases=["h", "commands", "rules"], help="Show this help menu.")
    async def help_cmd(ctx: commands.Context, topic: str = None):
        pages = _pages()
        key = "home"
        if ctx.invoked_with == "rules":
            key = "rules"
        if topic and topic.lower() in pages:
            key = topic.lower()
        await ctx.send(embed=_embed(key, pages), view=HelpView(pages))
