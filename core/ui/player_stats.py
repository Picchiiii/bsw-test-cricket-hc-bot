"""Player statistics split by scope: overall (career profile), friendly matches, tournament matches,
each tournament on its own, and past matches. Also the side-by-side +compare card and the PNG stats card."""
import asyncio
import io
import logging

import discord

from core.config import config
from core.tournament import logic
from core.ui import theme

SCOPES = ("overall", "friendly", "tournament", "tournaments", "matches", "classic", "multi")
SCOPE_ALIASES = {"all": "overall", "career": "overall", "o": "overall", "f": "friendly", "friendlies": "friendly",
                 "casual": "friendly", "t": "tournament", "tour": "tournament", "tourney": "tournament",
                 "tours": "tournaments", "pt": "tournaments", "each": "tournaments", "m": "matches",
                 "past": "matches", "history": "matches", "log": "matches", "multiplayer": "multi", "mp": "multi",
                 "duo": "multi", "normal": "classic", "single": "classic", "cl": "classic"}
logger = logging.getLogger(__name__)
# the picture card shows one combined line: per-tournament / past-match pages use the nearest combined scope
CARD_SCOPE = {"overall": "overall", "friendly": "friendly", "tournament": "tournament", "tournaments": "tournament",
              "matches": "overall", "classic": "classic", "multi": "multi"}
CARD_TITLES = {"overall": "Overall", "friendly": "Friendly", "tournament": "Tournament", "classic": "Classic",
               "multi": "Multiplayer"}
# the scopes that pick match lines by mode instead of by tournament / friendly
MODE_SCOPES = ("classic", "multi")


def lines_for(lines: list[dict], scope: str) -> list[dict]:
    """The match lines of one combined scope: friendly, tournament, classic or multi."""
    if scope in MODE_SCOPES:
        return [r for r in lines if (r.get("mode") or "classic") == scope]
    return [r for r in lines if bool(r.get("tournament_id")) == (scope == "tournament")]
RESULT_ICON = {"WIN": "🟢", "LOSS": "🔴", "DRAW": "⚪", "TIE": "🟡"}


async def match_lines(db, user_id) -> list[dict]:
    """Every finished-match line of a player, newest first, with the tournament it belonged to (if any)."""
    return await db.fetch(
        "SELECT p.*, m.team_a, m.team_b, m.result_text, m.tournament_id, t.name AS tournament_name, "
        "COALESCE(m.mode, 'classic') AS mode "
        "FROM player_match_stats p LEFT JOIN matches m ON m.match_id = p.match_id "
        "LEFT JOIN tournaments t ON t.tournament_id = m.tournament_id "
        "WHERE p.userid = ? ORDER BY p.created_at DESC", [str(user_id)])


def aggregate(lines: list[dict]) -> dict | None:
    """One combined stat line (same keys as tournament player tables) plus results, or None with no matches."""
    if not lines:
        return None
    row = logic.aggregate_players(lines)[0]
    row["won"] = sum(1 for r in lines if r.get("result") == "WIN")
    row["lost"] = sum(1 for r in lines if r.get("result") == "LOSS")
    row["drawn"] = sum(1 for r in lines if r.get("result") == "DRAW")
    row["tied"] = sum(1 for r in lines if r.get("result") == "TIE")
    return row


def from_profile(p: dict) -> dict:
    """The career profile in the same shape as `aggregate` (it also counts matches from before per-match lines)."""
    return {"matches": p["matches_played"] or 0, "innings": p["innings_batted"] or 0, "not_outs": p["not_outs"] or 0,
            "runs": p["runs"] or 0, "balls": p["balls"] or 0, "fours": p["fours"] or 0, "sixes": p["sixes"] or 0,
            "highest": p["highest_score"] or 0, "outs": p["wickets_lost"] or 0, "fifties": p["fifties"] or 0,
            "hundreds": p["hundreds"] or 0, "ducks": p["ducks"] or 0, "wickets": p["wickets"] or 0,
            "balls_bowled": p["balls_bowled"] or 0, "runs_conceded": p["runs_conceded"] or 0,
            "maidens": p["maidens"] or 0, "five_wickets": p["five_wickets"] or 0, "hattricks": p["hattricks"] or 0,
            "best_w": p["best_bowling_wickets"] or 0, "best_r": p["best_bowling_runs"] or 0, "potm": p["potm"] or 0,
            "average": float(p["batting_average"] or 0),
            "strike_rate": theme.strike_rate(p["runs"] or 0, p["balls"] or 0),
            "economy": theme.economy_rate(p["runs_conceded"] or 0, p["balls_bowled"] or 0),
            "bowling_average": round((p["runs_conceded"] or 0) / p["wickets"], 2) if p["wickets"] else 0.0,
            "won": p["matches_won"] or 0, "lost": p["matches_lost"] or 0, "drawn": p["matches_drawn"] or 0,
            "tied": p["matches_tied"] or 0}


def stat_fields(e: discord.Embed, r: dict):
    bb = r["balls_bowled"]
    best = f"{r['best_w']}/{r['best_r']}" if bb else "-"
    bowl_sr = bb / r["wickets"] if r["wickets"] else 0
    e.add_field(name=f"{theme.BAT} Batting", value=(
        f"Innings **{r['innings']}** • Not outs **{r['not_outs']}**\n"
        f"Runs **{r['runs']:,}** • HS **{r['highest']}**\n"
        f"Average **{r['average']:.2f}** • SR **{r['strike_rate']:.2f}**\n"
        f"50s / 100s **{r['fifties']} / {r['hundreds']}**\n"
        f"4s / 6s **{r['fours']} / {r['sixes']}** • Ducks **{r['ducks']}**"), inline=True)
    e.add_field(name=f"{theme.BALL} Bowling", value=(
        f"Overs **{theme.overs_str(bb)}** • Maidens **{r['maidens']}**\n"
        f"Wickets **{r['wickets']}** • Best **{best}**\n"
        f"Average **{r['bowling_average']:.2f}** • Econ **{r['economy']:.2f}**\n"
        f"SR **{bowl_sr:.1f}** • 5W **{r['five_wickets']}**\n"
        f"Hat-tricks **{r['hattricks']}**"), inline=True)
    played = r["matches"]
    e.add_field(name="🏆 Results", value=(
        f"Played **{played}** • Won **{r['won']}** • Lost **{r['lost']}** • Drawn **{r['drawn']}** • Tied **{r['tied']}**\n"
        f"Win rate **{(r['won'] / played * 100) if played else 0:.1f}%** • POTM **{r['potm']}**"), inline=False)


def scope_embed(user, title: str, row: dict | None, note: str, color: int) -> discord.Embed:
    e = discord.Embed(title=f"📊 {user.name} — {title}", color=color)
    e.set_thumbnail(url=user.display_avatar.url)
    if row is None or not row["matches"]:
        e.description = f"No {title.lower()} yet."
    else:
        stat_fields(e, row)
    if note:
        e.set_footer(text=theme.footer_text(note))
    url = theme.player_url(user.id)
    if url:
        e.url = url
    return e


def tournaments_pages(user, lines: list[dict]) -> list[discord.Embed]:
    """One summary line per tournament the player has played in (newest first), 6 per page."""
    groups: dict[str, list[dict]] = {}
    for r in lines:
        if r.get("tournament_id"):
            groups.setdefault(r["tournament_id"], []).append(r)
    if not groups:
        e = discord.Embed(title=f"🏟️ {user.name} — per tournament", color=theme.GOLD,
                          description="No tournament matches yet.")
        return [e]
    pages = []
    items = list(groups.items())
    for i in range(0, len(items), 6):
        e = discord.Embed(title=f"🏟️ {user.name} — per tournament", color=theme.GOLD)
        for tid, rows in items[i:i + 6]:
            a = aggregate(rows)
            best = f"{a['best_w']}/{a['best_r']}" if a["balls_bowled"] else "-"
            name = rows[0].get("tournament_name") or tid
            e.add_field(name=f"{name}", value=(
                f"M **{a['matches']}** (W{a['won']} L{a['lost']} D{a['drawn']}) • Team {rows[0].get('team_name') or '-'}\n"
                f"{theme.BAT} **{a['runs']}** runs @ {a['average']:.2f}, SR {a['strike_rate']:.1f}, HS {a['highest']}\n"
                f"{theme.BALL} **{a['wickets']}** wkts, econ {a['economy']:.2f}, best {best}"
                + (f" • 🌟 {a['potm']} POTM" if a["potm"] else "")
                + (f"\n-# [Tournament page]({config.website_url}/#/t/{tid})" if config.website_url else "")
                + f"\n-# `{tid}`"), inline=False)
        e.set_footer(text=theme.footer_text(f"{config.prefix}tour player @user — inside a tournament"))
        pages.append(e)
    return pages


def matches_pages(user, lines: list[dict], limit: int = 50) -> list[discord.Embed]:
    rows = lines[:limit]
    if not rows:
        return [discord.Embed(title=f"📜 {user.name} — past matches", color=theme.CREAM,
                              description="No finished matches yet.")]
    pages = []
    for i in range(0, len(rows), 5):
        e = discord.Embed(title=f"📜 {user.name} — past matches", color=theme.CREAM)
        for r in rows[i:i + 5]:
            kind = f"🏟️ {r['tournament_name']}" if r.get("tournament_id") else "🤝 Friendly"
            if r.get("mode") == "multi":
                kind += " • 👥 Multiplayer"
            link = theme.match_url(r["match_id"])
            e.add_field(
                name=f"{RESULT_ICON.get(r['result'], '•')} {r['team_a'] or '?'} v {r['team_b'] or '?'} — {r['result'] or '-'}",
                value=(f"{kind} • Bat **{r['runs']}** ({r['balls']}) • Bowl **{r['wickets']}/{r['runs_conceded']}** "
                       f"({theme.overs_str(r['balls_bowled'])}){' • 🌟 POTM' if r['potm'] else ''}\n"
                       f"-# {r['result_text'] or ''} • <t:{r['created_at'] or 0}:R> • "
                       + (f"[`{r['match_id']}`]({link})" if link else f"`{r['match_id']}`")),
                inline=False)
        pages.append(e)
    return pages


async def stats_pages(db, user, profile: dict) -> dict[str, list[discord.Embed]]:
    """{scope: [embeds]} for every scope of `+userstats`."""
    lines = await match_lines(db, user.id)
    friendly = [r for r in lines if not r.get("tournament_id")]
    tour = [r for r in lines if r.get("tournament_id")]
    overall = from_profile(profile)
    missing = overall["matches"] - len(lines)
    note = (f"Includes {missing} older/imported match(es) without a per-match line" if missing > 0 else "")
    return {
        "overall": [scope_embed(user, "overall stats", overall, note or "Friendly + tournament", theme.CREAM)],
        "friendly": [scope_embed(user, "friendly matches", aggregate(friendly), "Matches outside tournaments", theme.BLUE)],
        "tournament": [scope_embed(user, "tournament matches", aggregate(tour),
                                   f"All tournaments together • {len({r['tournament_id'] for r in tour})} tournament(s)",
                                   theme.GOLD)],
        "tournaments": tournaments_pages(user, lines),
        "matches": matches_pages(user, lines),
        "classic": [scope_embed(user, "classic matches", aggregate(lines_for(lines, "classic")),
                                "One batter at a time • friendly + tournament", theme.CREAM)],
        "multi": [scope_embed(user, "multiplayer matches", aggregate(lines_for(lines, "multi")),
                              "Two batters bat together • friendly + tournament", theme.BLUE)],
    }


async def card_file(db, user, profile: dict, scope: str = "overall") -> discord.File | None:
    """The stats card PNG for one scope (overall | friendly | tournament), with the player's rankings."""
    from core.tournament import rankings
    from core.ui.stats_image import render_stats_card
    scope = CARD_SCOPE.get(scope, "overall")
    try:
        if scope == "overall":
            row, lines = from_profile(profile), None
        else:
            lines = await match_lines(db, user.id)
            row = aggregate(lines_for(lines, scope))
        avatar = None
        try:
            avatar = await user.display_avatar.replace(size=128, format="png").read()
        except Exception:
            try:
                avatar = await user.display_avatar.read()
            except Exception:
                avatar = None
        note = ""
        if scope == "tournament" and lines is not None:
            n = len({r["tournament_id"] for r in lines if r.get("tournament_id")})
            note = f"{n} tournament{'s' if n != 1 else ''}"
        elif scope == "friendly":
            note = "Matches outside tournaments"
        elif scope == "classic":
            note = "One batter at a time"
        elif scope == "multi":
            note = "Two batters bat together"
        data = {"name": getattr(user, "display_name", None) or user.name, "scope": CARD_TITLES[scope], "row": row,
                "avatar": avatar, "note": note,
                "rankings": await rankings.for_player(db, user.id, "tournament" if scope == "tournament" else "overall"),
                "rank_scope": "Tournament" if scope == "tournament" else "Overall"}
        png = await asyncio.to_thread(render_stats_card, data)
        return discord.File(io.BytesIO(png), filename=f"stats-{scope}.png")
    except Exception:
        logger.exception("could not draw the stats card")
        return None


def compare_embed(a_user, a: dict, b_user, b: dict, scope: str) -> discord.Embed:
    """Two players side by side; the better figure of each row is marked with ◀ / ▶."""
    rows = [
        ("Matches", a["matches"], b["matches"], None, "{}"),
        ("Won", a["won"], b["won"], True, "{}"),
        ("Runs", a["runs"], b["runs"], True, "{:,}"),
        ("Batting avg", a["average"], b["average"], True, "{:.2f}"),
        ("Strike rate", a["strike_rate"], b["strike_rate"], True, "{:.2f}"),
        ("Highest", a["highest"], b["highest"], True, "{}"),
        ("50s / 100s", a["fifties"] + a["hundreds"] * 100, b["fifties"] + b["hundreds"] * 100, True, None),
        ("4s / 6s", a["fours"] + a["sixes"], b["fours"] + b["sixes"], True, None),
        ("Ducks", a["ducks"], b["ducks"], False, "{}"),
        ("Wickets", a["wickets"], b["wickets"], True, "{}"),
        ("Bowling avg", a["bowling_average"] or None, b["bowling_average"] or None, False, "{:.2f}"),
        ("Economy", a["economy"] if a["balls_bowled"] else None, b["economy"] if b["balls_bowled"] else None, False, "{:.2f}"),
        ("Best bowling", (a["best_w"], -a["best_r"]) if a["balls_bowled"] else None,
         (b["best_w"], -b["best_r"]) if b["balls_bowled"] else None, True, None),
        ("POTM", a["potm"], b["potm"], True, "{}"),
    ]
    text = {"50s / 100s": (f"{a['fifties']}/{a['hundreds']}", f"{b['fifties']}/{b['hundreds']}"),
            "4s / 6s": (f"{a['fours']}/{a['sixes']}", f"{b['fours']}/{b['sixes']}"),
            "Best bowling": (f"{a['best_w']}/{a['best_r']}" if a["balls_bowled"] else "-",
                             f"{b['best_w']}/{b['best_r']}" if b["balls_bowled"] else "-")}
    left, mid, right = [], [], []
    score = [0, 0]
    for label, x, y, higher, fmt in rows:
        if label in text:
            xs, ys = text[label]
        else:
            xs = fmt.format(x) if x is not None else "-"
            ys = fmt.format(y) if y is not None else "-"
        mark_a = mark_b = ""
        if higher is not None and x is not None and y is not None and x != y:
            a_better = (x > y) if higher else (x < y)
            if a_better:
                mark_a, score[0] = " ◀", score[0] + 1
            else:
                mark_b, score[1] = "▶ ", score[1] + 1
        left.append(f"**{xs}**{mark_a}")
        mid.append(label)
        right.append(f"{mark_b}**{ys}**")
    e = discord.Embed(title=f"⚔️ {a_user.name} vs {b_user.name}", color=theme.GOLD,
                      description=f"Scope: **{scope}** • Better figures: **{score[0]}** – **{score[1]}**")
    e.add_field(name=a_user.name, value="\n".join(left), inline=True)
    e.add_field(name="​", value="\n".join(mid), inline=True)
    e.add_field(name=b_user.name, value="\n".join(right), inline=True)
    e.set_footer(text=theme.footer_text(f"{config.prefix}compare @a @b [overall|friendly|tournament|classic|multi]"))
    return e


async def scoped_line(db, user, profile: dict, scope: str) -> dict:
    """The stat line of one player for +compare."""
    if scope == "overall":
        return from_profile(profile)
    lines = await match_lines(db, user.id)
    return aggregate(lines_for(lines, scope)) or aggregate([{"userid": str(user.id), "name": user.name}]) | {"matches": 0}


SCOPE_LABELS = {"overall": "Overall", "friendly": "Friendly", "tournament": "Tournament",
                "tournaments": "Per tournament", "matches": "Past matches", "classic": "Classic",
                "multi": "Multiplayer"}


class StatsView(discord.ui.View):
    """Scope buttons (overall / friendly / tournament / per tournament / past matches) and ◀ ▶ page buttons."""

    def __init__(self, pages: dict[str, list[discord.Embed]], owner_id: int, scope: str = "overall", timeout: float = 240,
                 image_fn=None):
        super().__init__(timeout=timeout)
        self.image_fn = image_fn      # async (scope) -> discord.File | None; None hides nothing, the button says so
        self.pages = pages
        self.owner_id = owner_id
        self.scope = scope
        self.index = 0
        self.message = None
        self.sync_buttons()

    def current(self) -> discord.Embed:
        return self.pages[self.scope][self.index]

    def sync_buttons(self):
        for name, btn in (("overall", self.overall), ("friendly", self.friendly), ("tournament", self.tournament),
                          ("tournaments", self.per_tournament), ("matches", self.past_matches),
                          ("classic", self.classic), ("multi", self.multi)):
            btn.style = discord.ButtonStyle.blurple if name == self.scope else discord.ButtonStyle.grey
        n = len(self.pages[self.scope])
        self.prev.disabled = self.index == 0
        self.next.disabled = self.index >= n - 1
        self.counter.label = f"{self.index + 1}/{n}"

    async def show(self, interaction: discord.Interaction, scope: str = None, delta: int = 0):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Run the command yourself to switch pages.", ephemeral=True)
            return
        if scope is not None and scope != self.scope:
            self.scope, self.index = scope, 0
        self.index = max(0, min(len(self.pages[self.scope]) - 1, self.index + delta))
        self.sync_buttons()
        await interaction.response.edit_message(embed=self.current(), view=self)

    @discord.ui.button(label="Overall", row=0)
    async def overall(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.show(interaction, "overall")

    @discord.ui.button(label="Friendly", row=0)
    async def friendly(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.show(interaction, "friendly")

    @discord.ui.button(label="Tournament", row=0)
    async def tournament(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.show(interaction, "tournament")

    @discord.ui.button(label="Per tournament", row=0)
    async def per_tournament(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.show(interaction, "tournaments")

    @discord.ui.button(label="Past matches", row=0)
    async def past_matches(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.show(interaction, "matches")

    @discord.ui.button(label="Classic", emoji="🏏", row=2)
    async def classic(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.show(interaction, "classic")

    @discord.ui.button(label="Multiplayer", emoji="👥", row=2)
    async def multi(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.show(interaction, "multi")

    @discord.ui.button(emoji="◀️", style=discord.ButtonStyle.grey, row=1)
    async def prev(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.show(interaction, delta=-1)

    @discord.ui.button(label="1/1", style=discord.ButtonStyle.grey, disabled=True, row=1)
    async def counter(self, interaction: discord.Interaction, button: discord.ui.Button):
        pass

    @discord.ui.button(emoji="▶️", style=discord.ButtonStyle.grey, row=1)
    async def next(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.show(interaction, delta=1)

    @discord.ui.button(label="Image", emoji="🖼️", style=discord.ButtonStyle.green, row=1)
    async def image(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.image_fn is None:
            await interaction.response.send_message("Pictures aren't available here.", ephemeral=True)
            return
        await interaction.response.defer()
        file = await self.image_fn(self.scope)
        if file is None:
            await interaction.followup.send("I couldn't draw the picture this time.", ephemeral=True)
            return
        await interaction.followup.send(file=file)

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except Exception:
                pass
