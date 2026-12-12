import discord
import logging
from core.backend.lobby import try_join, try_leave, lobby_embed
from core.backend.permissions import can_control

logger = logging.getLogger(__name__)


class JoinMatchView(discord.ui.View):
    """Lobby card buttons.

    Join / Leave apply exactly the same rules as the join/leave commands (fixes B17).
    Lock, Toss and Start are for the host and do exactly what `lock_lobby`/`unlock_lobby`, `toss` and `start` do."""

    def __init__(self, match_instance, message):
        super().__init__(timeout=900)
        self.match_instance = match_instance
        self.message = message

    async def refresh_card(self):
        if self.message:
            try:
                mi = self.match_instance
                self.lock_button.label = "Unlock" if mi.lobby_lock else "Lock"
                self.lock_button.emoji = "🔓" if mi.lobby_lock else "🔒"
                if mi.game_started:
                    self.stop()
                    await self.message.edit(embed=lobby_embed(mi), view=None)
                    return
                await self.message.edit(embed=lobby_embed(mi), view=self)
            except Exception:
                pass

    def persist_lobby(self):
        store = getattr(self.match_instance.bot, "store", None)
        if store is not None:
            store.schedule(self.match_instance)

    async def check_active(self, interaction) -> bool:
        mi = self.match_instance
        if interaction.client.active_matches.get(mi.channel.id) is not mi:
            await interaction.response.send_message("This lobby is no longer active.", ephemeral=True)
            return False
        return True

    async def host_only(self, interaction, what: str) -> bool:
        if interaction.user != self.match_instance.host:
            await interaction.response.send_message(f"Only the host can {what}.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Join Match", emoji="🏏", style=discord.ButtonStyle.green)
    async def create_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        mi = self.match_instance
        if not await self.check_active(interaction):
            return
        if getattr(mi, "tournament", None):
            await interaction.client.tournaments.refresh_rosters(mi)
        ok, msg = try_join(mi, interaction.user)
        if not ok:
            await interaction.response.send_message(msg, ephemeral=True)
            return
        await interaction.response.defer()
        await interaction.channel.send(msg)
        self.persist_lobby()
        await self.refresh_card()

    @discord.ui.button(label="Leave", style=discord.ButtonStyle.grey)
    async def leave_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        mi = self.match_instance
        ok, msg = try_leave(mi, interaction.user)
        if not ok:
            await interaction.response.send_message(msg, ephemeral=True)
            return
        await interaction.response.defer()
        await interaction.channel.send(msg)
        self.persist_lobby()
        await self.refresh_card()

    @discord.ui.button(label="Lock", emoji="🔒", style=discord.ButtonStyle.grey)
    async def lock_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        mi = self.match_instance
        if not await self.check_active(interaction) or not await self.host_only(interaction, "lock or unlock the lobby"):
            return
        if mi.game_started:
            await interaction.response.send_message("The match has already started.", ephemeral=True)
            return
        await interaction.response.defer()
        mi.lobby_lock = not mi.lobby_lock
        mi.touch()
        self.persist_lobby()
        await interaction.channel.send("The lobby has been locked. No new players can join. 🔒" if mi.lobby_lock
                                       else "The lobby has been unlocked. New players can now join. 🔓")
        await self.refresh_card()

    @discord.ui.button(label="Toss", emoji="🪙", style=discord.ButtonStyle.blurple)
    async def toss_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        from core.commands.match import run_toss
        mi = self.match_instance
        if not await self.check_active(interaction):
            return
        if not can_control(mi, interaction.user):
            await interaction.response.send_message("Only the host or a captain can do the toss.", ephemeral=True)
            return
        await interaction.response.defer()
        problem = await run_toss(mi, interaction.channel, interaction.user)
        if problem:
            await interaction.followup.send(problem, ephemeral=True)

    @discord.ui.button(label="Start", emoji="▶️", style=discord.ButtonStyle.green)
    async def start_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        from core.commands.match import run_start
        mi = self.match_instance
        if not await self.check_active(interaction) or not await self.host_only(interaction, "start the match"):
            return
        await interaction.response.defer()
        problem = await run_start(interaction.client, mi, interaction.channel, interaction.user)
        if problem:
            await interaction.followup.send(problem, ephemeral=True)
        else:
            await self.refresh_card()

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except Exception:
                pass


async def send_lobby_card(mi, send, content=None):
    """Post the lobby card with its buttons (Join, Leave, Lock, Toss, Start…) via `send` (ctx.send or
    channel.send). The previous card's buttons stop and are removed, so only the newest card has them."""
    view = JoinMatchView(mi, None)
    msg = await send(content=content, embed=lobby_embed(mi), view=view)
    view.message = msg
    old = getattr(mi, "lobby_view", None)
    mi.lobby_view = view
    if old is not None and old is not view:
        old.stop()
        if old.message is not None:
            try:
                await old.message.edit(view=None)
            except Exception:
                pass
    return msg
