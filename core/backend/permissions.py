"""Small permission helpers shared by commands and views."""


def is_host(mi, user) -> bool:
    return user == mi.host


def is_captain(mi, user) -> bool:
    return user == mi.teamA_captain or user == mi.teamB_captain


def captain_side(mi, user) -> str | None:
    """"A" or "B" if this user captains that team, else None."""
    for side in ("A", "B"):
        cap = mi.captain(side)
        if cap is not None and user is not None and cap.id == user.id:
            return side
    return None


def can_control(mi, user) -> bool:
    """Host or either captain (start play after the squad check, etc.)."""
    return is_host(mi, user) or is_captain(mi, user)


async def is_bot_owner(bot, user) -> bool:
    try:
        return bool(user is not None and await bot.is_owner(user))
    except Exception:
        return False


async def is_tournament_organiser(bot, mi, user) -> bool:
    """True if this is a tournament match and `user` organises that tournament."""
    info = getattr(mi, "tournament", None)
    mgr = getattr(bot, "tournaments", None)
    if not info or mgr is None or user is None:
        return False
    try:
        from core.tournament import store
        t = await store.get(bot.db, info["id"])
        return bool(t and await mgr.is_organizer(t, user))
    except Exception:
        return False


async def can_resume(bot, mi, user) -> bool:
    """Host, either captain, or the bot owner."""
    return can_control(mi, user) or await is_bot_owner(bot, user)


async def can_pause(bot, mi, user) -> bool:
    """Host, either captain, the bot owner, or (in a tournament match) a tournament organiser."""
    return can_control(mi, user) or await is_bot_owner(bot, user) or await is_tournament_organiser(bot, mi, user)


async def can_set_next(bot, mi, user, side: str) -> bool:
    """The captain of `side`, or the bot owner."""
    return user == mi.captain(side) or await is_bot_owner(bot, user)
