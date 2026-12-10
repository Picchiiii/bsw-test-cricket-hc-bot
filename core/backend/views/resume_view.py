"""Resuming a match needs both captains.

`+resume` (host, either captain or the bot owner) — or the "Start next day" button at stumps — posts a request.
The captain who asked counts as confirmed; CPU captains confirm at once. When both captains have pressed
**Confirm**, play resumes. If a captain presses **Decline**, or nobody answers within `resume_confirm_seconds`
(default 120), the request lapses and someone has to run `+resume` again.

The bot owner can skip the confirmation with `+resume force`.
"""
import discord

from core.backend.cpu import is_cpu
from core.config import config
from core.ui import theme


def _resume_now(mi) -> str:
    what = mi.game.resume_play() if mi.game is not None else ""
    return what or "▶️ Resuming."


async def request_resume(mi, user, channel, force: bool = False) -> str | None:
    """Start (or finish) a resume. Returns a short message for the person who asked, or None if a prompt was posted."""
    if not (mi.paused or mi.stumps_called):
        return "The match isn't paused."
    if force:
        if mi.resume_view is not None:
            await mi.resume_view.close("⏩ Resumed by the bot owner.")
        return _resume_now(mi)
    pending = mi.resume_view
    if pending is not None and not pending.is_finished():
        if pending.message is not None and hasattr(pending.message, "jump_url"):
            return f"A resume request is already waiting for the captains: {pending.message.jump_url}"
        return "A resume request is already waiting for the captains."
    view = ResumeConfirmView(mi, requested_by=user)
    if view.all_confirmed():
        return _resume_now(mi)
    mentions = " ".join(c.mention for c in view.pending_captains())
    view.message = await channel.send(content=mentions or None, embed=view.embed(), view=view)
    mi.resume_view = view
    return None


class ResumeConfirmView(discord.ui.View):
    def __init__(self, mi, requested_by=None):
        secs = float(config.game.get("resume_confirm_seconds", 120) or 120)
        super().__init__(timeout=secs)
        self.mi = mi
        self.requested_by = requested_by
        self.message = None
        self.finished = False
        self.confirmed = set()
        for side in ("A", "B"):
            cap = mi.captain(side)
            if cap is None or is_cpu(cap) or cap == requested_by:
                self.confirmed.add(side)

    # ---------------------------------------------------------------- state
    def side_of_captain(self, user):
        for side in ("A", "B"):
            if self.mi.captain(side) is not None and self.mi.captain(side) == user:
                return side
        return None

    def all_confirmed(self) -> bool:
        return {"A", "B"} <= self.confirmed

    def pending_captains(self):
        return [self.mi.captain(s) for s in ("A", "B") if s not in self.confirmed and self.mi.captain(s) is not None]

    def embed(self) -> discord.Embed:
        mi = self.mi
        what = f"Day {mi.crr_day + 1}" if mi.stumps_called else "play"
        lines = []
        for side in ("A", "B"):
            cap = mi.captain(side)
            mark = "✅" if side in self.confirmed else "⏳"
            lines.append(f"{mark} **{mi.team_name(side)}** — {cap.mention if cap else 'no captain'}")
        who = f" by **{self.requested_by.name}**" if self.requested_by is not None else ""
        e = discord.Embed(
            title="▶️ Resume the match?",
            description=(f"Resume {what} was requested{who}. **Both captains** must press **Confirm**.\n\n" + "\n".join(lines)),
            color=theme.BLUE)
        e.set_footer(text=theme.footer_text(f"Expires in {int(self.timeout)}s — then use {config.prefix}resume again"))
        return e

    async def close(self, text: str):
        self.finished = True
        self.stop()
        if self.mi.resume_view is self:
            self.mi.resume_view = None
        if self.message is not None:
            try:
                await self.message.edit(content=text, embed=self.embed(), view=None)
            except Exception:
                pass

    # ---------------------------------------------------------------- buttons
    @discord.ui.button(label="Confirm", emoji="✅", style=discord.ButtonStyle.green)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        side = self.side_of_captain(interaction.user)
        if side is None:
            await interaction.response.send_message("Only the two captains can confirm.", ephemeral=True)
            return
        if self.finished:
            await interaction.response.send_message("This request has already been answered.", ephemeral=True)
            return
        await interaction.response.defer()
        self.confirmed.add(side)
        if not self.all_confirmed():
            if self.message is not None:
                try:
                    await self.message.edit(embed=self.embed(), view=self)
                except Exception:
                    pass
            return
        mi = self.mi
        if not (mi.paused or mi.stumps_called):
            await self.close("Play is already in progress.")
            return
        await self.close("✅ Both captains confirmed.")
        await interaction.channel.send(_resume_now(mi))

    @discord.ui.button(label="Decline", emoji="✖️", style=discord.ButtonStyle.red)
    async def decline(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.side_of_captain(interaction.user) is None:
            await interaction.response.send_message("Only the two captains can answer.", ephemeral=True)
            return
        if self.finished:
            await interaction.response.send_message("This request has already been answered.", ephemeral=True)
            return
        await interaction.response.defer()
        await self.close(f"✖️ **{interaction.user.name}** declined — the match stays paused. "
                         f"Use `{config.prefix}resume` when everyone is ready.")

    async def on_timeout(self):
        if self.finished:
            return
        await self.close(f"⌛ The resume request expired (not every captain confirmed). "
                         f"Use `{config.prefix}resume` to ask again.")
