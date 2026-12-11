import discord
import logging

from core.ui import theme

logger = logging.getLogger(__name__)


class ChannelLinkView(discord.ui.View):
    def __init__(self, match_instance):
        super().__init__(timeout=60)  # 1 minute timeout
        self.mi = match_instance

        url = getattr(self.mi.channel, "jump_url", None)
        if url:
            self.add_item(
                discord.ui.Button(
                    label="Back to Pavilion",
                    style=discord.ButtonStyle.link,
                    url=url
                )
            )

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True


class MatchLinksView(discord.ui.View):
    """Link button to the match page on the website (result card, live scoreboard, stumps, +pl)."""

    def __init__(self, match_instance, label: str = "Full scorecard"):
        super().__init__(timeout=None)
        url = theme.match_url(match_instance.match_id)
        if url:
            self.add_item(discord.ui.Button(label=label, emoji="📊", style=discord.ButtonStyle.link, url=url))


class LiveScoreView(MatchLinksView):
    """Under the live scoreboard: Bat and Bowl show the current batter's / bowler's last 6 inputs (only to
    the person who pressed), plus the match page link."""

    def __init__(self, match_instance):
        super().__init__(match_instance, label="Match page")
        self.match_instance = match_instance

    async def show(self, interaction: discord.Interaction, role: str):
        from core.ui.match_info import recent_inputs_embed
        mi = self.match_instance
        if not mi.game_started:
            await interaction.response.send_message("The match hasn't started.", ephemeral=True)
            return
        await interaction.response.send_message(embed=recent_inputs_embed(mi, role), ephemeral=True)

    @discord.ui.button(label="Bat", emoji="🏏", style=discord.ButtonStyle.grey)
    async def bat(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.show(interaction, "bat")

    @discord.ui.button(label="Bowl", emoji="🎯", style=discord.ButtonStyle.grey)
    async def bowl(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.show(interaction, "bowl")
