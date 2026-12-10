import discord

from core.backend.permissions import can_resume
from core.ui import theme


class StumpsView(discord.ui.View):
    """'Start next day' button shown at stumps (plus a link to the match page).

    Same effect as the resume command: both captains have to confirm before the next day starts."""

    def __init__(self, match_instance):
        super().__init__(timeout=None)
        self.match_instance = match_instance
        self.message = None
        url = theme.match_url(match_instance.match_id)
        if url:
            self.add_item(discord.ui.Button(label="Match page", emoji="📊", style=discord.ButtonStyle.link, url=url))

    @discord.ui.button(label="Start next day", emoji="☀️", style=discord.ButtonStyle.green)
    async def next_day(self, interaction: discord.Interaction, button: discord.ui.Button):
        from core.backend.views.resume_view import request_resume
        mi = self.match_instance
        if not await can_resume(interaction.client, mi, interaction.user):
            await interaction.response.send_message("Only the host, a captain or the bot owner can start the next day.",
                                                    ephemeral=True)
            return
        if not mi.stumps_called or mi.game is None:
            await interaction.response.send_message("Play is already in progress.", ephemeral=True)
            return
        await interaction.response.defer()
        text = await request_resume(mi, interaction.user, interaction.channel)
        if text:
            await interaction.channel.send(text)
        if not mi.stumps_called:
            self.stop()
            try:
                await self.message.edit(view=None)
            except Exception:
                pass
