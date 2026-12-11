"""Match modes: classic (one batter at a time) and multiplayer (two batters bat together).

The one place that knows the mode names, their labels and the rules that differ between them. Everything else
asks `is_multi(mi)` or uses `label(mode)`.

* **classic** — the original game: one batter faces every ball until they are out.
* **multi** (multiplayer) — a striker and a non-striker. Odd runs (1, 3, 5) and the end of an over swap the
  strike; a new batter comes in on strike; the non-striker gets a DM after every ball. Every other rule is the
  classic one. `last_man_bats` starts from `multi_last_man_bats` in config.toml.
"""
from core.config import config

CLASSIC = "classic"
MULTI = "multi"
MODES = (CLASSIC, MULTI)

# words players may type after +create / +mode / +lb / +userstats
ALIASES = {
    "classic": CLASSIC, "normal": CLASSIC, "single": CLASSIC, "solo": CLASSIC, "cl": CLASSIC,
    "multi": MULTI, "multiplayer": MULTI, "mp": MULTI, "duo": MULTI, "pairs": MULTI, "partnership": MULTI,
}

LABELS = {CLASSIC: "Classic", MULTI: "Multiplayer"}
ICONS = {CLASSIC: "🏏", MULTI: "👥"}
BLURBS = {
    CLASSIC: "One batter at a time faces every ball until they are out.",
    MULTI: "Two batters bat together. Odd runs (1, 3, 5) and the end of an over swap the strike, a new batter "
           "comes in on strike, and the batter at the other end gets a DM after every ball.",
}
# fewest players a team needs before a match in this mode can start
MIN_PER_TEAM = {CLASSIC: 1, MULTI: 2}


def parse(word) -> str | None:
    """'multi' / 'mp' / 'classic' … -> a mode, or None."""
    return ALIASES.get(str(word or "").strip().lower())


def mode_of(mi) -> str:
    return getattr(mi, "mode", None) or CLASSIC


def is_multi(mi) -> bool:
    return mode_of(mi) == MULTI


def label(mode: str | None) -> str:
    return LABELS.get(mode or CLASSIC, LABELS[CLASSIC])


def badge(mode: str | None) -> str:
    """'👥 Multiplayer' / '🏏 Classic'."""
    mode = mode or CLASSIC
    return f"{ICONS.get(mode, '🏏')} {label(mode)}"


def default_last_man_bats(mode: str) -> bool:
    if mode == MULTI:
        return bool(config.game.get("multi_last_man_bats", False))
    return bool(config.game.get("last_man_bats", False))


def multi_enabled(bot=None) -> bool:
    """False when config.toml turns multiplayer off or the owner has switched it off (+disable multiplayer)."""
    if not config.game.get("multi_enabled", True):
        return False
    packs = getattr(bot, "packs", None) if bot is not None else None
    if packs is not None and packs.feature_off("multiplayer"):
        return False
    return True


def set_mode(mi, mode: str):
    """Switch a lobby's mode. The last-batter rule goes back to that mode's default."""
    mi.mode = mode
    mi.match_settings["last_man_bats"] = default_last_man_bats(mode)
