import os
import tomllib
from dataclasses import dataclass, field

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_GAME_DEFAULTS = {
    "ball_timeout": 30,
    "selection_timeout": 30,
    "decision_timeout": 120,
    "afk_max_strikes": 3,
    "min_declare_overs": 5,
    "follow_on_pct": 50,
    "max_no_balls_per_over": 0,
    "max_players": 22,
    "min_overs": 10,
    "max_overs": 90,
    "min_days": 1,
    "max_days": 5,
    "lobby_ttl_minutes": 60,
    # finished matches kept in memory so +scorecard etc. work right after the result (oldest dropped first)
    "recent_matches_kept": 200,
    # +talk / /talk (a captain messages their players in action): seconds between two messages, longest message
    "talk_cooldown_seconds": 10,
    "talk_max_chars": 500,
    "last_man_bats": False,
    # ── multiplayer mode (+create multi): two batters at the crease ──
    # last_man_bats for multiplayer matches: false = the innings ends when one batter is left (nobody to bat
    # with), true = the last batter bats on alone. Hosts change it per match with +settings last_man_bats
    "multi_last_man_bats": False,
    # false = nobody can create multiplayer matches (the owner can also switch it off live: +disable multiplayer)
    "multi_enabled": True,
    "use_custom_emojis": True,
    # representatives (+join rep): most runs a rep may score in one innings (0 = no cap)
    "rep_run_cap": 30,
    # false = reps never bowl
    "rep_can_bowl": False,
    # true = a rep who reaches the cap is "retired out" (counts as a wicket); false = retired not out
    "rep_retire_counts_wicket": True,
    # most reps per team in one match (0 = no limit)
    "max_reps_per_team": 0,
    # seconds the bot shows both squads when play resumes (next day / after a pause) so captains can
    # sub out anyone who isn't there today; "Start play" starts sooner. 0 = no squad check
    "squad_check_seconds": 60,
    # substitutes: allow subs once the match has started
    "subs_during_match": True,
    # most substitutions per team per match (0 = no limit)
    "max_subs_per_team": 0,
    # CPU (computer) players for friendly matches
    "cpu_enabled": True,
    # seconds a CPU "thinks" before each pick (0 = instant)
    "cpu_delay": 1.0,
    # false = matches with a CPU player record no stats and pay no coins (stops farming)
    "cpu_matches_count": False,
    # post the public JSON match sheet as a file when a match ends
    "match_sheet_file": True,
    # ── live scoreboard ──
    # the live scoreboard is re-sent (old one deleted) at most this often, and only when the score changed;
    # between re-sends the existing message is edited in place. 0 = always edit in place
    "scoreboard_resend_seconds": 20,
    # ── next player ──
    # when a batter is out and the captain hasn't chosen who's next (+np), the captain gets this many seconds
    # to pick before the bot sends the next player in the team list
    "next_player_timeout": 20,
    # ── resume ──
    # both captains must confirm +resume within this many seconds, otherwise the request expires
    "resume_confirm_seconds": 120,
    # ── substitutes ──
    # seconds the incoming player has to Accept or Decline a +sub request
    "sub_confirm_seconds": 60,
    # ── analysis ──
    # how many of a player's most recent finished matches +analysis looks at
    "analysis_matches": 50,
    # fewest deliveries before +analysis gives tips
    "analysis_min_balls": 12,
}

_DATABASE_DEFAULTS = {
    # a request that fails because Turso closed the connection is retried this many times
    "retries": 2,
    # close idle connections after this many seconds, before Turso does
    "keepalive_seconds": 5,
}

_ECONOMY_DEFAULTS = {
    "currency_name": "Coins",
    "currency_emoji": "🪙",
    "start_balance": 500,
    "daily": 250,
    "daily_streak_bonus": 25,
    "daily_streak_cap": 7,
    "weekly": 1500,
    "participation": 50,
    "win": 150,
    "draw": 60,
    "tie": 100,
    "per_run": 1,
    "per_wicket": 10,
    "fifty": 50,
    "hundred": 150,
    "five_wickets": 100,
    "hattrick": 200,
    "potm": 100,
    "min_balls_for_rewards": 30,
    # switches the bot owner can flip at runtime with the eco command
    "daily_enabled": True,
    "weekly_enabled": True,
    "give_enabled": True,
    "shop_enabled": True,
    "match_rewards_enabled": True,
}

_ACCESS_DEFAULTS = {
    # true = only servers the owner has allowed may use the bot
    "whitelist_enabled": True,
    # shown to servers that are not allowed ("" = mention the owner)
    "contact": "",
    # true = the bot leaves a server that is not on the whitelist as soon as it is added
    "leave_unlisted": False,
    # DM the owner when the bot is added to a server
    "notify_owner_on_join": True,
}

_TOURNAMENT_DEFAULTS = {
    # seconds between checks for actions requested on the website (0 = website actions off)
    "web_poll_seconds": 3,
    # seconds between reminder / housekeeping passes
    "housekeeping_seconds": 60,
}


_LOG_DEFAULTS = {
    # lowest level printed in the terminal: DEBUG | INFO | WARNING | ERROR
    "console_level": "INFO",
    # chatty libraries: only their warnings and errors are shown (and kept). httpx prints a line for every
    # database request ("HTTP Request: POST …/v2/pipeline 200 OK") at INFO, so it is quiet by default
    "quiet_loggers": ["httpx", "httpcore", "urllib3", "PIL", "aiohttp.access"],
    # lowest level kept for the owner console on the website (bot_logs table)
    "store_level": "INFO",
    # how many log lines / error reports the database keeps (oldest are removed)
    "keep_log_lines": 3000,
    "keep_errors": 500,
    # add one line per command used to the owner console (never printed in the terminal)
    "log_commands": True,
    # seconds between status updates for the website status page (heartbeat + uptime)
    "status_seconds": 60,
}

_WEBHOOK_DEFAULTS = {
    # the webhook URLs themselves are secrets: put them in .env (ERROR_WEBHOOK_URL, GUILD_WEBHOOK_URL,
    # STATUS_WEBHOOK_URL). These switches turn each kind of post on or off.
    "errors": True,
    "guilds": True,
    "status": True,
    # the same error again within this many seconds is counted, not posted again
    "error_repeat_seconds": 300,
    # mention the bot owner(s) in error posts
    "ping_owner_on_error": False,
}

_RANKING_DEFAULTS = {
    # tournament matches a player needs before they appear in the rankings
    "min_matches": 2,
    # players without a tournament match for this many days drop out of the rankings (0 = never)
    "inactive_days": 365,
    # each older match counts this much less than the one after it (ICC-style weighted average)
    "match_decay": 0.9,
    # matches count half as much once they are this many days old
    "half_life_days": 180,
    # full rating only after this many matches (fewer matches = rating scaled down, like the ICC)
    "full_rating_matches": 8,
    # extra weight for knockout matches
    "knockout_weight": 1.15,
    "semi_weight": 1.25,
    "final_weight": 1.4,
}


@dataclass(frozen=True)
class Config:
    prefix: str
    bot_name: str = "BSW Test Cricket"
    website_url: str = ""
    support_url: str = ""
    game: dict = field(default_factory=dict)
    economy: dict = field(default_factory=dict)
    access: dict = field(default_factory=dict)
    tournament: dict = field(default_factory=dict)
    log: dict = field(default_factory=dict)
    webhooks: dict = field(default_factory=dict)
    rankings: dict = field(default_factory=dict)
    database: dict = field(default_factory=dict)
    owner_ids: tuple = ()
    max_prefix_length: int = 5


def _load() -> Config:
    path = os.getenv("BSW_CONFIG", os.path.join(ROOT_DIR, "config.toml"))
    raw = {}
    if os.path.exists(path):
        with open(path, "rb") as f:
            raw = tomllib.load(f)

    game = dict(_GAME_DEFAULTS)
    game.update(raw.get("game", {}))
    economy = dict(_ECONOMY_DEFAULTS)
    economy.update(raw.get("economy", {}))

    access = dict(_ACCESS_DEFAULTS)
    access.update(raw.get("access", {}))
    tournament = dict(_TOURNAMENT_DEFAULTS)
    tournament.update(raw.get("tournament", {}))
    log = dict(_LOG_DEFAULTS)
    log.update(raw.get("logging", {}))
    webhooks = dict(_WEBHOOK_DEFAULTS)
    webhooks.update(raw.get("webhooks", {}))
    rankings = dict(_RANKING_DEFAULTS)
    rankings.update(raw.get("rankings", {}))
    database = dict(_DATABASE_DEFAULTS)
    database.update(raw.get("database", {}))
    owners = []
    for part in str(os.getenv("OWNER_IDS") or "").replace(";", ",").split(","):
        if part.strip().isdecimal():
            owners.append(int(part.strip()))
    for value in raw.get("owner_ids", []) or []:
        if str(value).strip().isdecimal() and int(value) not in owners:
            owners.append(int(value))

    return Config(
        prefix=raw.get("prefix", "$"),
        bot_name=raw.get("bot_name", "BSW Test Cricket"),
        website_url=(os.getenv("WEBSITE_URL") or raw.get("website_url", "")).rstrip("/"),
        support_url=raw.get("support_url", ""),
        game=game,
        economy=economy,
        access=access,
        tournament=tournament,
        log=log,
        webhooks=webhooks,
        rankings=rankings,
        database=database,
        owner_ids=tuple(owners),
        max_prefix_length=int(raw.get("max_prefix_length", 5) or 5),
    )


config = _load()   # ✅ global instance
