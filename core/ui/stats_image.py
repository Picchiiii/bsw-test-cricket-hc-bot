"""PNG pictures for players: the stats card (`+stats image`, the 🖼️ button) and the rankings table (`+rankings`).

Renderers take plain data and return PNG bytes, so they run in a worker thread
(`await asyncio.to_thread(render_stats_card, ...)`). The look matches the scorecard and tournament pictures.
"""
import io

from core.config import config
from core.tournament.images import PAD, GREEN_OK, fit, load_font, to_png
from core.ui.scorecard_image import BOARD, BOARD_DEEP, CHALK, GOLD, HEAD, INK, LINE, MUTED, PAPER, RED, SOFT, STONE

SILVER = (170, 178, 186)
BRONZE = (196, 128, 72)
MEDALS = {1: GOLD, 2: SILVER, 3: BRONZE}


def site_text() -> str:
    return (config.website_url or "").replace("https://", "").replace("http://", "")


def draw_footer(d, W, H, left: str):
    f = load_font(16)
    d.line([PAD, H - 44, W - PAD, H - 44], fill=LINE, width=1)
    d.text((PAD, H - 34), left, font=f, fill=MUTED)
    site = site_text()
    if site:
        d.text((W - PAD - d.textlength(site, font=f), H - 34), site, font=f, fill=MUTED)


def avatar_image(raw: bytes | None, size: int):
    """A round avatar from PNG/JPEG/WebP bytes, or None."""
    if not raw:
        return None
    try:
        from PIL import Image, ImageDraw
        img = Image.open(io.BytesIO(raw)).convert("RGBA").resize((size, size))
        mask = Image.new("L", (size, size), 0)
        ImageDraw.Draw(mask).ellipse([0, 0, size - 1, size - 1], fill=255)
        img.putalpha(mask)
        return img
    except Exception:
        return None


def tile(d, x, y, w, h, label, value, accent=GOLD):
    d.rounded_rectangle([x, y, x + w, y + h], radius=14, fill=HEAD, outline=LINE)
    d.rectangle([x, y + 14, x + 5, y + h - 14], fill=accent)
    fv, fl = load_font(34, True), load_font(16)
    d.text((x + 22, y + 14), fit(d, value, fv, w - 34), font=fv, fill=INK)
    d.text((x + 22, y + h - 30), fit(d, label, fl, w - 34), font=fl, fill=MUTED)


def panel(d, x, y, w, title, pairs, colour):
    """A titled box with label/value rows in two columns. Returns its height."""
    rows = (len(pairs) + 1) // 2
    h = 56 + rows * 46 + 14
    d.rounded_rectangle([x, y, x + w, y + h], radius=14, fill=PAPER, outline=LINE)
    d.rounded_rectangle([x, y, x + w, y + 48], radius=14, fill=colour)
    d.rectangle([x, y + 30, x + w, y + 48], fill=colour)
    d.text((x + 18, y + 11), title, font=load_font(22, True), fill=CHALK)
    col_w = (w - 36) // 2
    fl, fv = load_font(17), load_font(22, True)
    for i, (label, value) in enumerate(pairs):
        cx = x + 18 + (i % 2) * col_w
        cy = y + 62 + (i // 2) * 46
        d.text((cx, cy + 3), label, font=fl, fill=MUTED)
        text = fit(d, value, fv, col_w - 34 - d.textlength(label, font=fl))
        d.text((cx + col_w - 18 - d.textlength(text, font=fv), cy), text, font=fv, fill=INK)
        if i // 2 < rows - 1:
            d.line([cx, cy + 38, cx + col_w - 18, cy + 38], fill=LINE, width=1)
    return h


def render_stats_card(data: dict) -> bytes:
    """data = {name, scope, row (player_stats.aggregate shape) | None, avatar (bytes) | None,
    rankings: {kind: player_rankings row}, note}."""
    from PIL import Image, ImageDraw
    W = 1100
    r = data.get("row") or {}
    rankings = data.get("rankings") or {}
    H = 850 if r.get("matches") else 470
    img = Image.new("RGB", (W, H), STONE)
    d = ImageDraw.Draw(img)

    # header
    d.rectangle([0, 0, W, 170], fill=BOARD)
    d.rectangle([0, 162, W, 170], fill=GOLD)
    av = avatar_image(data.get("avatar"), 112)
    text_x = PAD
    if av is not None:
        d.ellipse([PAD - 4, 25, PAD + 116, 145], fill=GOLD)
        img.paste(av, (PAD, 29), av)
        text_x = PAD + 140
    d.text((text_x, 34), fit(d, data.get("name", "?"), load_font(46, True), W - text_x - PAD), font=load_font(46, True), fill=CHALK)
    d.text((text_x, 96), fit(d, f"{data.get('scope', 'Overall')} statistics", load_font(24), W - text_x - PAD),
           font=load_font(24), fill=SOFT)
    if data.get("note"):
        d.text((text_x, 130), fit(d, data["note"], load_font(16), W - text_x - PAD), font=load_font(16), fill=SOFT)

    # rankings strip
    y = 196
    chip_w = (W - 2 * PAD - 2 * 16) // 3
    from core.tournament.rankings import KIND_LABELS, movement
    for i, kind in enumerate(("batting", "bowling", "allrounder")):
        x = PAD + i * (chip_w + 16)
        rk = rankings.get(kind)
        d.rounded_rectangle([x, y, x + chip_w, y + 78], radius=14, fill=BOARD_DEEP if rk else HEAD, outline=LINE)
        label = f"{data.get('rank_scope', '')} {KIND_LABELS[kind].lower()} ranking".strip().capitalize()
        if rk:
            colour = MEDALS.get(rk["rank"], CHALK)
            d.text((x + 18, y + 10), label, font=load_font(16), fill=SOFT)
            d.text((x + 18, y + 34), f"#{rk['rank']}", font=load_font(30, True), fill=colour)
            info = f"{rk['rating']} pts  {movement(rk)}"
            d.text((x + chip_w - 18 - d.textlength(info, font=load_font(20, True)), y + 40), info,
                   font=load_font(20, True), fill=CHALK)
        else:
            d.text((x + 18, y + 10), label, font=load_font(16), fill=MUTED)
            d.text((x + 18, y + 38), "Not ranked", font=load_font(22, True), fill=MUTED)
    y += 104

    if not r.get("matches"):
        d.text((PAD, y + 20), "No matches in this scope yet.", font=load_font(26, True), fill=MUTED)
        draw_footer(d, W, H, f"{config.bot_name} • player card")
        return to_png(img)

    # headline tiles
    played = r["matches"]
    win_rate = f"{r.get('won', 0) / played * 100:.0f}%" if played else "-"
    tiles = [("Matches", str(played), GOLD), ("Won", str(r.get("won", 0)), GREEN_OK), ("Win rate", win_rate, GREEN_OK),
             ("Runs", f"{r['runs']:,}", GOLD), ("Wickets", str(r["wickets"]), RED), ("Player of match", str(r["potm"]), GOLD)]
    tw = (W - 2 * PAD - 5 * 14) // 6
    for i, (label, value, accent) in enumerate(tiles):
        tile(d, PAD + i * (tw + 14), y, tw, 96, label, value, accent)
    y += 120

    bb = r["balls_bowled"]
    overs = f"{bb // 6}.{bb % 6}"
    best = f"{r['best_w']}/{r['best_r']}" if bb else "-"
    bowl_sr = f"{bb / r['wickets']:.1f}" if r["wickets"] else "-"
    batting = [("Innings", r["innings"]), ("Not outs", r["not_outs"]), ("Runs", f"{r['runs']:,}"),
               ("Highest", r["highest"]), ("Average", f"{r['average']:.2f}"), ("Strike rate", f"{r['strike_rate']:.2f}"),
               ("50s / 100s", f"{r['fifties']} / {r['hundreds']}"), ("4s / 6s", f"{r['fours']} / {r['sixes']}"),
               ("Ducks", r["ducks"]), ("Balls faced", f"{r['balls']:,}")]
    bowling = [("Overs", overs), ("Maidens", r["maidens"]), ("Wickets", r["wickets"]), ("Best", best),
               ("Average", f"{r['bowling_average']:.2f}" if r["wickets"] else "-"),
               ("Economy", f"{r['economy']:.2f}" if bb else "-"), ("Strike rate", bowl_sr),
               ("5 wickets", r["five_wickets"]), ("Hat-tricks", r["hattricks"]), ("Runs conceded", f"{r['runs_conceded']:,}")]
    pw = (W - 2 * PAD - 20) // 2
    h1 = panel(d, PAD, y, pw, "Batting", [(a, str(b)) for a, b in batting], BOARD)
    panel(d, PAD + pw + 20, y, pw, "Bowling", [(a, str(b)) for a, b in bowling], RED)
    y += h1 + 20
    results = (f"W {r.get('won', 0)}  •  L {r.get('lost', 0)}  •  D {r.get('drawn', 0)}  •  T {r.get('tied', 0)}")
    d.text((PAD, y), results, font=load_font(22, True), fill=INK)
    draw_footer(d, W, H, f"{config.bot_name} • {data.get('scope', 'Overall')} • {config.prefix}stats")
    return to_png(img)


def render_rankings(kind: str, rows: list[dict], total: int | None = None, scope: str = "tournament") -> bytes:
    """The rankings table for one kind (batting | bowling | allrounder) and scope (overall | tournament):
    the first 20 rows given."""
    from PIL import Image, ImageDraw
    from core.tournament.rankings import KIND_LABELS, movement
    W, ROW = 1100, 50
    rows = rows[:20]
    H = 120 + 30 + 44 + max(1, len(rows)) * ROW + 30 + 60
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 120], fill=BOARD)
    d.rectangle([0, 112, W, 120], fill=GOLD)
    word = "Tournament" if scope == "tournament" else "Overall"
    d.text((PAD, 20), f"{word} {KIND_LABELS.get(kind, kind).lower()} rankings", font=load_font(40, True), fill=CHALK)
    sub = ("ICC-style ratings from every tournament match" if scope == "tournament"
           else "ICC-style ratings from every match")
    if total is not None:
        sub += f" • {total} ranked player{'s' if total != 1 else ''}"
    d.text((PAD, 74), sub, font=load_font(20), fill=SOFT)
    cols = [("Rank", 90, "c"), ("", 80, "c"), ("Player", 0, "l"), ("Matches", 120, "c"), ("Rating", 140, "c"),
            ("Best", 130, "c")]
    fixed = sum(c[1] for c in cols)
    x, laid = PAD, []
    for name, w, align in cols:
        w = w or (W - 2 * PAD - fixed)
        laid.append((name, x, w, align))
        x += w
    y = 150
    d.rectangle([PAD, y, W - PAD, y + 44], fill=BOARD_DEEP)
    f_th = load_font(17, True)
    for name, cx, cw, align in laid:
        tx = cx + 14 if align == "l" else cx + (cw - d.textlength(name, font=f_th)) / 2
        d.text((tx, y + 12), name, font=f_th, fill=CHALK)
    y += 44
    if not rows:
        d.text((PAD + 14, y + 14), f"Nobody is ranked yet — players need {config.rankings.get('min_matches', 2)} "
                                   f"{'tournament ' if scope == 'tournament' else ''}matches.", font=load_font(20), fill=MUTED)
    f_row, f_b = load_font(21), load_font(22, True)
    for i, r in enumerate(rows):
        top = y + i * ROW
        d.rectangle([PAD, top, W - PAD, top + ROW], fill=HEAD if i % 2 else PAPER)
        medal = MEDALS.get(r["rank"])
        for name, cx, cw, align in laid:
            if name == "Rank":
                if medal:
                    d.ellipse([cx + cw / 2 - 18, top + 7, cx + cw / 2 + 18, top + 43], fill=medal)
                text = str(r["rank"])
                d.text((cx + (cw - d.textlength(text, font=f_b)) / 2, top + 12), text, font=f_b,
                       fill=INK if medal else MUTED)
                continue
            if name == "":
                mv = movement(r)
                colour = GREEN_OK if mv.startswith("▲") else RED if mv.startswith("▼") else MUTED
                fm = load_font(17, True)
                d.text((cx + (cw - d.textlength(mv, font=fm)) / 2, top + 15), mv, font=fm, fill=colour)
                continue
            value = {"Player": r["name"], "Matches": str(r["matches"]), "Rating": str(r["rating"]),
                     "Best": f"{r['best_rating']} (#{r['best_rank']})" if r.get("best_rank") else str(r.get("best_rating", ""))}[name]
            font = f_b if name in ("Player", "Rating") else f_row
            text = fit(d, value, font, cw - 28)
            tx = cx + 14 if align == "l" else cx + (cw - d.textlength(text, font=font)) / 2
            d.text((tx, top + 12), text, font=font, fill=INK)
        # rating bar under the player's name
        bar_x = laid[2][1] + 14
        bar_w = laid[2][2] - 28
        d.rectangle([bar_x, top + ROW - 8, bar_x + bar_w * min(1, r["rating"] / 1000), top + ROW - 5], fill=medal or SOFT)
    draw_footer(d, W, H, f"{config.bot_name} • {config.prefix}{'rankings' if scope == 'overall' else 'trank'} {kind}")
    return to_png(img)
