"""PNG pictures of a tournament: the points table, the fixture list and the knockout bracket (with lines).

All renderers take plain data and return PNG bytes, so they can run in a worker thread
(`await asyncio.to_thread(render_table, ...)`). The look follows the scorecard image and the website.
"""
import datetime as dt
import io

from core.config import config
from core.tournament import logic
from core.ui.scorecard_image import (BOARD, BOARD_DEEP, BOLD, CHALK, GOLD, HEAD, INK, LINE, MUTED, PAPER, RED,
                                     REGULAR, SOFT, STONE)

GREEN_OK = (40, 130, 74)
LIVE = (205, 60, 50)
PAD = 40


def load_font(size, bold=False):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(BOLD if bold else REGULAR, size)
    except OSError:
        return ImageFont.load_default(size)


def fit(draw, text, f, width) -> str:
    text = str(text if text is not None else "")
    if draw.textlength(text, font=f) <= width:
        return text
    while text and draw.textlength(text + "…", font=f) > width:
        text = text[:-1]
    return text + "…"


def to_png(img) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def header(draw, width, title: str, subtitle: str):
    """Green board header (height 120)."""
    draw.rectangle([0, 0, width, 120], fill=BOARD)
    draw.rectangle([0, 112, width, 120], fill=GOLD)
    draw.text((PAD, 22), fit(draw, title, load_font(40, True), width - 2 * PAD), font=load_font(40, True), fill=CHALK)
    draw.text((PAD, 74), fit(draw, subtitle, load_font(20), width - 2 * PAD), font=load_font(20), fill=SOFT)


def footer(draw, width, height, t: dict):
    f = load_font(16)
    site = (config.website_url or "").replace("https://", "").replace("http://", "")
    left = f"{config.bot_name} • {t.get('tournament_id', '')}"
    draw.line([PAD, height - 44, width - PAD, height - 44], fill=LINE, width=1)
    draw.text((PAD, height - 34), left, font=f, fill=MUTED)
    if site:
        draw.text((width - PAD - draw.textlength(site, font=f), height - 34), site, font=f, fill=MUTED)


# ─────────────────────────────────────────────────────────── points table
TABLE_COLS = [("#", 46, "c"), ("Team", 0, "l"), ("P", 56, "c"), ("W", 56, "c"), ("L", 56, "c"), ("D", 56, "c"),
              ("T", 56, "c"), ("Pts", 74, "c"), ("NRR", 100, "r"), ("Form", 150, "c")]


def render_table(t: dict, tables: dict) -> bytes:
    """tables = {group: [standing rows]} as logic.compute_standings returns (each row has its last-5 `form`)."""
    from PIL import Image, ImageDraw
    W = 1100
    ROW = 44
    qual = t["settings"].get("qualifiers", 0) if t["settings"].get("format") != "knockout" else 0
    groups = [(g, rows) for g, rows in tables.items()] or [("", [])]
    H = 120 + 30 + sum(52 + 40 + max(1, len(rows)) * ROW + 24 for _, rows in groups) + (34 if qual else 0) + 60
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    fmt = {"league": "League", "groups": "Pools", "knockout": "Knockout"}.get(t["settings"].get("format"), "")
    st = t["settings"]
    points = (f"Win {st.get('points_win', 4)} • Draw {st.get('points_draw', 2)} • Tie {st.get('points_tie', 2)} pts"
              if "points_win" in st else "")
    header(d, W, f"{t['name']} — points table", " • ".join(x for x in (fmt, t.get("status", "").title(), points) if x))
    fixed = sum(c[1] for c in TABLE_COLS)
    team_w = W - 2 * PAD - fixed
    cols, x = [], PAD
    for name, w, align in TABLE_COLS:
        w = w or team_w
        cols.append((name, x, w, align))
        x += w
    f_sec, f_th, f_row, f_b = load_font(26, True), load_font(17, True), load_font(20), load_font(20, True)
    y = 120 + 30
    for group, rows in groups:
        d.text((PAD, y), f"Pool {group}" if group else "League table", font=f_sec, fill=BOARD)
        y += 52
        d.rectangle([PAD, y, W - PAD, y + 40], fill=BOARD_DEEP)
        for name, cx, cw, align in cols:
            tx = cx + 12 if align == "l" else (cx + cw - 12 - d.textlength(name, font=f_th) if align == "r"
                                               else cx + (cw - d.textlength(name, font=f_th)) / 2)
            d.text((tx, y + 11), name, font=f_th, fill=CHALK)
        y += 40
        if not rows:
            d.text((PAD + 12, y + 12), "No teams yet", font=f_row, fill=MUTED)
            y += ROW
        for i, r in enumerate(rows):
            top = y + i * ROW
            q = qual and r["rank"] <= qual and r.get("played")
            d.rectangle([PAD, top, W - PAD, top + ROW], fill=HEAD if i % 2 else PAPER)
            if q:
                d.rectangle([PAD, top, PAD + 5, top + ROW], fill=GREEN_OK)
            cells = {"#": str(r["rank"]), "Team": r["name"], "P": r["played"], "W": r["won"], "L": r["lost"],
                     "D": r["drawn"], "T": r["tied"], "Pts": r["points"], "NRR": f"{r['nrr']:+.3f}"}
            for name, cx, cw, align in cols:
                if name == "Form":
                    fx = cx + 10
                    for ch in (r.get("form") or [])[-5:]:
                        colour = {"W": GREEN_OK, "L": RED, "D": MUTED, "T": GOLD, "N": SOFT}.get(ch, LINE)
                        d.ellipse([fx, top + 13, fx + 18, top + 31], fill=colour)
                        d.text((fx + 9 - d.textlength(ch, font=load_font(12, True)) / 2, top + 14), ch,
                               font=load_font(12, True), fill=CHALK)
                        fx += 26
                    continue
                font = f_b if name in ("Team", "Pts") else f_row
                text = fit(d, cells[name], font, cw - 24)
                tx = cx + 12 if align == "l" else (cx + cw - 12 - d.textlength(text, font=font) if align == "r"
                                                   else cx + (cw - d.textlength(text, font=font)) / 2)
                d.text((tx, top + 11), text, font=font, fill=INK)
        y += max(1, len(rows)) * ROW
        d.line([PAD, y, W - PAD, y], fill=LINE, width=2)
        y += 24
    if qual:
        d.rectangle([PAD, y + 6, PAD + 5, y + 26], fill=GREEN_OK)
        d.text((PAD + 16, y + 5), f"Qualifying place (top {qual} of each table)", font=load_font(17), fill=MUTED)
    footer(d, W, H, t)
    return to_png(img)


# ─────────────────────────────────────────────────────────── fixtures
def fixture_tag(f: dict) -> str:
    if f["stage"] != "group":
        return logic.stage_label(f["stage"])
    return f"Pool {f['group_name']}" if f.get("group_name") else f"Round {f['round']}"


def render_fixtures(t: dict, fixtures: list, names: dict, title: str = "Fixtures", limit: int = 40) -> bytes:
    from PIL import Image, ImageDraw
    W, ROW = 1100, 64
    shown = fixtures[:limit]
    H = 120 + 30 + max(1, len(shown)) * ROW + (40 if len(fixtures) > limit else 0) + 70
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    done = sum(1 for f in fixtures if f["status"] in logic.DONE)
    header(d, W, f"{t['name']} — {title}", f"{len(fixtures)} match(es) • {done} played")
    f_no, f_team, f_tag, f_res = load_font(20, True), load_font(22, True), load_font(16, True), load_font(17)
    y = 150
    if not shown:
        d.text((PAD, y + 16), "No fixtures yet.", font=f_team, fill=MUTED)
    for i, f in enumerate(shown):
        top = y + i * ROW
        d.rounded_rectangle([PAD, top + 4, W - PAD, top + ROW - 4], 10, fill=HEAD if i % 2 else STONE)
        d.text((PAD + 16, top + 20), f"#{f['number']}", font=f_no, fill=MUTED)
        tag = fixture_tag(f)
        tw = d.textlength(tag, font=f_tag) + 20
        d.rounded_rectangle([PAD + 80, top + 18, PAD + 80 + tw, top + 44], 13, fill=BOARD)
        d.text((PAD + 90, top + 22), tag, font=f_tag, fill=CHALK)
        a, b = names.get(f.get("team_a_id"), "TBD"), names.get(f.get("team_b_id"), "TBD")
        win = f.get("winner_team_id")
        x = PAD + 80 + tw + 20
        for k, (tid, nm) in enumerate(((f.get("team_a_id"), a), (f.get("team_b_id"), b))):
            if k == 1:
                d.text((x, top + 17), "v", font=load_font(20), fill=MUTED)
                x += 26
            nm = fit(d, nm, f_team, 220)
            d.text((x, top + 15), nm, font=f_team, fill=GREEN_OK if win and win == tid else INK)
            x += d.textlength(nm, font=f_team) + 12
        if f["status"] in logic.DONE:
            status, colour = (f.get("result_text") or "Played"), INK
        elif f["status"] == "live":
            status, colour = "● LIVE", LIVE
        elif f["status"] == "cancelled":
            status, colour = "Cancelled", MUTED
        elif f.get("scheduled_at"):
            status = dt.datetime.fromtimestamp(f["scheduled_at"], dt.timezone.utc).strftime("%a %d %b, %H:%M UTC")
            colour = MUTED
        else:
            status, colour = "To be played", MUTED
        room = W - PAD - 16 - max(x, W * 0.58)
        status = fit(d, status, f_res, room)
        d.text((W - PAD - 16 - d.textlength(status, font=f_res), top + 21), status, font=f_res, fill=colour)
    if len(fixtures) > limit:
        d.text((PAD, y + len(shown) * ROW + 10), f"+ {len(fixtures) - limit} more — see the website for the full list",
               font=load_font(17), fill=MUTED)
    footer(d, W, H, t)
    return to_png(img)


# ─────────────────────────────────────────────────────────── bracket
def bracket_rounds(fixtures: list) -> list[list[dict]]:
    """Knockout fixtures grouped by round (earliest first), each round sorted by slot."""
    ko = [f for f in fixtures if f["stage"] in logic.KNOCKOUT_STAGES or (f["stage"].startswith("r") and f["stage"][1:].isdecimal())]
    rounds: dict[int, list] = {}
    for f in ko:
        rounds.setdefault(f["round"], []).append(f)
    return [sorted(rounds[r], key=lambda f: f["slot"]) for r in sorted(rounds)]


def render_bracket(t: dict, fixtures: list, names: dict) -> bytes:
    from PIL import Image, ImageDraw
    rounds = bracket_rounds(fixtures)
    BOX_W, BOX_H, GAP_X, GAP_Y = 250, 76, 70, 26
    first = max(1, max((len(r) for r in rounds), default=1))
    inner_h = first * (BOX_H + GAP_Y)
    W = max(900, PAD * 2 + len(rounds) * (BOX_W + GAP_X) + BOX_W - 20)
    H = 120 + 70 + inner_h + 80
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    header(d, W, f"{t['name']} — knockout bracket", "Winners move right along the lines")
    if not rounds:
        d.text((PAD, 170), "The bracket appears when the knockout stage is drawn.", font=load_font(22), fill=MUTED)
        footer(d, W, H, t)
        return to_png(img)
    by_id = {f["fixture_id"]: f for f in fixtures}
    pos: dict[str, tuple] = {}
    f_stage, f_team, f_no = load_font(20, True), load_font(18, True), load_font(14)
    top0 = 120 + 70
    for k, rnd in enumerate(rounds):
        x = PAD + k * (BOX_W + GAP_X)
        label = logic.stage_label(rnd[0]["stage"])
        d.text((x + (BOX_W - d.textlength(label, font=f_stage)) / 2, 140), label, font=f_stage, fill=BOARD)
        slot_h = inner_h / len(rnd)
        for j, f in enumerate(rnd):
            # centre between the two feeders if both are drawn, else evenly spaced
            feeders = [pos[s[2:]] for s in (f.get("source_a") or "", f.get("source_b") or "")
                       if s.startswith("W:") and s[2:] in pos]
            cy = (sum(p[1] for p in feeders) / len(feeders)) if len(feeders) == 2 else top0 + slot_h * (j + 0.5)
            pos[f["fixture_id"]] = (x, cy)
    # connector lines first (under the boxes)
    for f in [f for r in rounds for f in r]:
        x, cy = pos[f["fixture_id"]]
        for src in (f.get("source_a") or "", f.get("source_b") or ""):
            if src.startswith("W:") and src[2:] in pos:
                fx, fy = pos[src[2:]]
                done = by_id.get(src[2:], {}).get("status") in logic.DONE
                colour = GOLD if done else LINE
                mid = fx + BOX_W + GAP_X / 2
                d.line([(fx + BOX_W, fy), (mid, fy), (mid, cy), (x, cy)], fill=colour, width=4 if done else 3,
                       joint="curve")
    for f in [f for r in rounds for f in r]:
        x, cy = pos[f["fixture_id"]]
        top = cy - BOX_H / 2
        live = f["status"] == "live"
        d.rounded_rectangle([x, top, x + BOX_W, top + BOX_H], 10, fill=CHALK, outline=LIVE if live else BOARD,
                            width=3 if live else 2)
        win = f.get("winner_team_id")
        for k, (tid, src) in enumerate(((f.get("team_a_id"), f.get("source_a")), (f.get("team_b_id"), f.get("source_b")))):
            if tid:
                name = names.get(tid, "?")
            elif (src or "").startswith("W:"):
                name = f"Winner #{by_id.get(src[2:], {}).get('number', '?')}"
            else:
                name = "TBD"
            ty = top + 10 + k * 32
            if win and win == tid:
                d.rounded_rectangle([x + 4, ty - 3, x + BOX_W - 4, ty + 26], 6, fill=(232, 244, 234))
            d.text((x + 12, ty), fit(d, name, f_team, BOX_W - 60), font=f_team,
                   fill=GREEN_OK if win and win == tid else (MUTED if not tid else INK))
        d.line([x + 8, top + BOX_H / 2, x + BOX_W - 72, top + BOX_H / 2], fill=LINE, width=1)
        tag = f"#{f['number']}" + (" • LIVE" if live else "")
        d.text((x + BOX_W - 10 - d.textlength(tag, font=f_no), top + BOX_H / 2 - 9), tag, font=f_no,
               fill=LIVE if live else MUTED)
    # champion box
    final = rounds[-1][-1]
    x, cy = pos[final["fixture_id"]]
    cx = x + BOX_W + GAP_X
    champ = names.get(final.get("winner_team_id"), None) if final["status"] in logic.DONE else None
    d.line([(x + BOX_W, cy), (cx, cy)], fill=GOLD if champ else LINE, width=4 if champ else 3)
    d.rounded_rectangle([cx, cy - 34, cx + BOX_W - 20, cy + 34], 12, fill=GOLD if champ else STONE, outline=BOARD, width=2)
    label = f"🏆 {champ}" if champ else "Champion"
    label = fit(d, label.replace("🏆 ", ""), load_font(20, True), BOX_W - 50)
    d.text((cx + 14, cy - 13), label, font=load_font(20, True), fill=BOARD_DEEP if champ else MUTED)
    footer(d, W, H, t)
    return to_png(img)

