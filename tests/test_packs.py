"""Owner switches for command packs, single commands and features (+packs, +disable, +enable)."""
import time

from harness import Player, World
from util import run

from core.backend.packs import Packs


def last(ch):
    return ch.messages[-1].text()


async def owner_world():
    w = World()
    await w.setup()
    ch = w.channel()
    owner = Player(w, "Owner")
    w.bot.owner_ids.add(owner.member.id)
    return w, ch, owner


@run
async def test_every_command_belongs_to_a_pack():
    w, ch, owner = await owner_world()
    reg = w.bot.packs
    names = {c.name for c in w.bot.all_commands.values()}
    assert names == set(reg.pack_of)
    assert reg.pack_of["leaderboard"] == "economy" and reg.pack_of["create"] == "host"
    assert reg.pack_of["disable"] == "admin" and reg.pack_of["partnership"] == "live"


@run
async def test_disable_a_pack_blocks_everyone_but_the_owner():
    w, ch, owner = await owner_world()
    user = Player(w, "User")
    await w.cmd("disable", owner, ch, "economy", "coins", "audit")
    assert "Switched off the **economy** pack" in last(ch) and "Reason: coins audit" in last(ch)
    await w.cmd("balance", user, ch)
    assert "The **economy** commands are switched off for now: coins audit" in last(ch)
    n = len(ch.messages)
    await w.cmd("lb", user, ch)                       # told once a minute per command, then quiet
    await w.cmd("lb", user, ch)
    assert len(ch.messages) == n + 1
    await w.cmd("balance", owner, ch)                  # the owner can still use it
    assert "wallet" in ch.messages[-1].embed.title
    await w.cmd("ping", user, ch)                      # other packs carry on
    await w.cmd("packs", owner, ch)
    assert "🔴 **off** `economy`" in ch.messages[-1].embed.description
    await w.cmd("enable", owner, ch, "economy")
    assert "switched on again" in last(ch)
    await w.cmd("balance", user, ch)
    assert "wallet" in ch.messages[-1].embed.title


@run
async def test_single_command_by_alias_for_a_time_and_locked_packs():
    w, ch, owner = await owner_world()
    user = Player(w, "User")
    await w.cmd("disable", owner, ch, "lb", "2h")
    assert "`+leaderboard`" in last(ch) and "for **2h**" in last(ch)
    await w.cmd("leaderboard", user, ch)
    assert "This command is switched off for now. Back <t:" in last(ch)
    await w.cmd("tlb", user, ch)                       # the rest of the pack works
    assert "switched off" not in last(ch)
    # the time runs out: on again by itself
    w.bot.packs.state["commands"]["leaderboard"]["until"] = int(time.time()) - 1
    await w.cmd("leaderboard", user, ch)
    assert "switched off" not in last(ch)
    # owner tools can never be switched off; unknown names are explained
    for name in ("admin", "owner", "help", "disable", "maintenance"):
        await w.cmd("disable", owner, ch, name)
        assert "can't be switched off" in last(ch), name
    await w.cmd("disable", owner, ch, "nothing")
    assert "There's no pack, feature or command called `nothing`" in last(ch)
    # only the owner may switch
    await w.cmd("disable", user, ch, "economy")
    assert not w.bot.packs.off_list()


@run
async def test_disable_multiplayer_feature_and_it_survives_a_restart():
    w, ch, owner = await owner_world()
    user = Player(w, "User")
    await w.cmd("disable", owner, ch, "multi", "new", "rules", "coming")
    assert "the **multiplayer** feature" in last(ch)
    await w.cmd("create", user, ch, "multi")
    assert "Multiplayer matches are switched off" in last(ch) and ch.id not in w.bot.active_matches
    await w.cmd("create", user, ch)                    # classic still works
    assert w.bot.active_matches[ch.id].mode == "classic"
    await w.cmd("mode", user, ch, "multi")
    assert "switched off" in last(ch)
    # a fresh registry reads the same switches from the database
    again = Packs(w.bot)
    await again.load()
    assert again.feature_off("multiplayer")
    await w.cmd("enable", owner, ch, "all")
    assert "Everything is switched on again (1 switch cleared)" in last(ch)
    await w.cmd("mode", user, ch, "multi")
    assert w.bot.active_matches[ch.id].mode == "multi"
