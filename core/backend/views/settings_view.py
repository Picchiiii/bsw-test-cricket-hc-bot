"""+settings buttons: ⚙️ Change a setting → (only the host sees) a button per setting → a form for the new value.
A change is announced as a reply to the settings message, and that message is updated with the new value."""
import logging

import discord

from core.backend import match_settings as ms

logger = logging.getLogger(__name__)
NO_PING = discord.AllowedMentions.none()


class SettingsView(discord.ui.View):
    """Under the +settings list: one button that opens the setting picker for the host."""

    def __init__(self, match_instance, timeout: float = 900):
        super().__init__(timeout=timeout)
        self.mi = match_instance
        self.message = None

    @discord.ui.button(label="Change a setting", emoji="⚙️", style=discord.ButtonStyle.primary)
    async def change(self, interaction: discord.Interaction, button: discord.ui.Button):
        problem = ms.change_problem(self.mi, interaction.user)
        if problem:
            await interaction.response.send_message(problem, ephemeral=True)
            return
        await interaction.response.send_message(
            "Which setting do you want to change?", ephemeral=True,
            view=SettingPickView(self.mi, interaction.message or self.message))

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


class SettingButton(discord.ui.Button):
    def __init__(self, key: str, row: int):
        super().__init__(label=key, style=discord.ButtonStyle.secondary, row=row)
        self.key = key

    async def callback(self, interaction: discord.Interaction):
        view = self.view
        problem = ms.change_problem(view.mi, interaction.user)
        if problem:
            await interaction.response.send_message(problem, ephemeral=True)
            return
        await interaction.response.send_modal(SettingModal(view.mi, self.key, view.settings_message))


class SettingPickView(discord.ui.View):
    """Ephemeral: a button per setting (13 of them, 5 per row)."""

    def __init__(self, match_instance, settings_message, timeout: float = 300):
        super().__init__(timeout=timeout)
        self.mi = match_instance
        self.settings_message = settings_message
        for i, key in enumerate(ms.SETTINGS):
            self.add_item(SettingButton(key, row=i // 5))


class SettingModal(discord.ui.Modal):
    """The form: one box for the new value, filled in with the current one."""

    def __init__(self, match_instance, key: str, settings_message):
        super().__init__(title=f"Change {key}"[:45])
        self.mi = match_instance
        self.key = key
        self.settings_message = settings_message
        desc, lo, hi = ms.SETTINGS[key]
        self.value_box = discord.ui.TextInput(
            label=f"New value ({lo}-{hi})", placeholder=desc[:100], default=str(ms.current(match_instance, key)[1]),
            required=True, max_length=4, style=discord.TextStyle.short)
        self.add_item(self.value_box)

    async def on_submit(self, interaction: discord.Interaction):
        problem = ms.change_problem(self.mi, interaction.user)
        if problem:
            await interaction.response.send_message(problem, ephemeral=True)
            return
        changed, text = ms.apply_setting(self.mi, self.key, self.value_box.value)
        await interaction.response.send_message(text, ephemeral=True)
        if not changed:
            return
        shown = ms.current(self.mi, self.key)[0]
        note = f"⚙️ {interaction.user.mention} changed **{self.key}** to **{shown}**."
        msg = self.settings_message
        try:
            if msg is not None:
                await msg.reply(note, allowed_mentions=NO_PING)
                await msg.edit(embed=ms.settings_embed(self.mi))
            else:
                await interaction.channel.send(note, allowed_mentions=NO_PING)
        except discord.HTTPException as e:
            # the settings message may have been deleted: still tell the channel
            logger.warning("could not reply to the settings message: %s", e)
            await interaction.channel.send(note, allowed_mentions=NO_PING)
