"""The advanced match settings (+settings): the list, who may change them, and changing one.

Used by both the `+settings <name> <value>` command (core/commands/host.py) and the ⚙️ button form
(core/backend/views/settings_view.py), so the two always follow the same rules.
"""
import logging

from core.config import config
from core.ui import theme
from core.backend import modes

logger = logging.getLogger(__name__)

# name: (what it does, lowest, highest)
SETTINGS = {
    "innings_overs": ("Max overs in one innings (0 = unlimited, default = overs per day)", 0, 450),
    "follow_on_pct": ("Follow-on if 2nd innings < this % of the 1st", 0, 100),
    "min_declare_overs": ("Overs before a declaration is allowed", 0, 90),
    "ball_timeout": ("Seconds to pick a number", 10, 120),
    "selection_timeout": ("Seconds for captains to pick players", 10, 120),
    "afk_max_strikes": ("Missed balls before AFK action", 1, 10),
    "max_no_balls_per_over": ("No-balls in an over before the bowler is changed (0 = off)", 0, 10),
    "last_man_bats": ("1 = last batter bats alone, 0 = innings ends with one batter left", 0, 1),
    "rep_run_cap": ("Most runs a rep (R) may score in one innings (0 = no cap)", 0, 500),
    "rep_can_bowl": ("1 = reps may bowl, 0 = reps never bowl", 0, 1),
    "rep_retire_counts_wicket": ("1 = a rep reaching the cap is retired out (wicket), 0 = retired not out", 0, 1),
    "max_reps_per_team": ("Most reps per team (0 = no limit)", 0, 11),
    "max_subs_per_team": ("Most substitutions per team during the match (0 = no limit)", 0, 11),
}
BOOL_SETTINGS = {"last_man_bats", "rep_can_bowl", "rep_retire_counts_wicket"}


def current(mi, key: str) -> tuple[str, int]:
    """(what the list shows, the number to put in the form) for one setting."""
    cur = mi.match_settings.get(key)
    if key in BOOL_SETTINGS:
        cur = int(bool(cur))
    if key == "innings_overs" and cur is None:
        overs = mi.match_settings.get("overs") or 0
        return f"{overs or '='} (overs per day)", overs
    return str(cur), cur if cur is not None else 0


def settings_embed(mi):
    e = theme.embed("⚙️ Match settings", (
        "The host can press **⚙️ Change a setting** below, pick a setting and type the new value.\n"
        f"Or type `{config.prefix}settings <name> <value>`, for example `{config.prefix}settings rep_run_cap 50`.\n"
        f"Mode: **{modes.badge(modes.mode_of(mi))}** (`{config.prefix}mode classic|multi`)"),
        theme.BLUE)
    for k, (desc, lo, hi) in SETTINGS.items():
        e.add_field(name=f"{k} = {current(mi, k)[0]}", value=f"{desc} ({lo}-{hi})", inline=False)
    e.set_footer(text=theme.footer_text("Host only, before the start"))
    return e


def change_problem(mi, user) -> str | None:
    """Why this user can't change the settings now, or None if they can."""
    if mi.host is None or user.id != mi.host.id:
        return "Only the host can change settings."
    if mi.game_started:
        return "You cannot do that. A match is already started in this channel."
    info = getattr(mi, "tournament", None)
    if info:
        return (f"This is a tournament match — the match rules come from **{info['name']}** "
                f"(`{config.prefix}tour settings`). Use `{config.prefix}tm off` to make it a friendly.")
    return None


def apply_setting(mi, key: str, value) -> tuple[bool, str]:
    """Check and set one setting. Returns (changed, message). Saves the match when it changed."""
    key = str(key).lower()
    if key not in SETTINGS:
        return False, "There's no setting called that. Names: " + ", ".join(f"`{k}`" for k in SETTINGS)
    desc, lo, hi = SETTINGS[key]
    try:
        value = int(str(value).strip())
    except (TypeError, ValueError):
        return False, f"`{key}` needs a whole number from {lo} to {hi}."
    if not lo <= value <= hi:
        return False, f"`{key}` must be between {lo} and {hi}."
    mi.match_settings[key] = bool(value) if key in BOOL_SETTINGS else value
    if key == "min_declare_overs":
        mi.min_declare_overs = value
    store = getattr(getattr(mi, "bot", None), "store", None)
    if store is not None:
        store.schedule(mi)
    return True, f"⚙️ `{key}` set to **{value}**."
