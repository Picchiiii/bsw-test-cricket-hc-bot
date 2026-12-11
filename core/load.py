from .commands.players import players
from .commands.host import host
from .commands.match import match
from .commands.error import error_handler
from .commands.owner import owner
from .commands.economy import economy
from .commands.help import help_command
from .commands.tournament import tournament
from .commands.squad import squad
from .commands.live import live
from .commands.admin import admin
from .commands.rankings import rankings_commands
from .commands.diagnostics import diagnostics
from .commands.server import server_settings
from .commands.analysis import analysis


# (pack name, registration function). The pack names are what the owner switches off with +disable <pack>
# (core/backend/packs.py); a new command module needs a line here.
PACKS = [
    ("players", players), ("host", host), ("match", match), ("owner", owner), ("economy", economy),
    ("tournament", tournament), ("squad", squad), ("live", live), ("admin", admin),
    ("rankings", rankings_commands), ("diagnostics", diagnostics), ("server", server_settings),
    ("analysis", analysis), ("help", help_command),
]


def _names(bot) -> set:
    return {c.name for c in getattr(bot, "all_commands", {}).values()}


def load(bot):
    registry = getattr(bot, "packs", None)
    for pack, register in PACKS:
        before = _names(bot)
        register(bot)
        if registry is not None:
            registry.register(pack, _names(bot) - before)
    error_handler(bot)
