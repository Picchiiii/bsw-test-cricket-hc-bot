"""Player rankings, ICC style, in two scopes:

* **overall**: every recorded match (friendlies and tournaments);
* **tournament**: every tournament match in history, all tournaments combined.

Both use the same method. Tournament rows are stored under the plain kinds ("batting", "bowling",
"allrounder"); overall rows under "overall:batting" etc. (`stored_kind`), so older readers keep working.

How a rating is made (the numbers live in config.toml [rankings]):

1. **Match points.** Every tournament match a player plays gets batting and bowling points.
   * Batting: runs × a strike-rate factor (the player's strike rate against the average strike rate of all
     tournament matches, kept between 0.7 and 1.4) + 10 for a fifty, 25 for a hundred, + 10% if not out.
   * Bowling: 20 per wicket + half the runs saved against the average economy (can be negative)
     + 15 for five wickets + 20 for a hat-trick + 2 per maiden. Never below 0.
   * Both × the stage weight (knockout, semi-final, final count more) and × 1.05 for a win.
2. **Weighted average.** Recent matches count most: each older match counts `match_decay` times the one after
   it, and a match counts half as much once it is `half_life_days` old.
3. **Experience.** Fewer than `full_rating_matches` matches scale the average down (square root curve), so one
   lucky match can't top the table.
4. **Scale.** rating = 1000 × x / (x + typical), where typical is the average match points of everyone.
   An average player is about 500; the scale never passes 1000.
5. **All-rounders.** batting rating × bowling rating / 1000 (as the ICC does), for players with both ratings.

Players need `min_matches` matches in that scope, and drop out after `inactive_days` without one.
`refresh(db)` rebuilds the `player_rankings` table (the website reads it too). It only does the work when
matches were added or removed since the last time, and keeps each player's previous rank (for the
▲ ▼ arrows) and their best rating and best rank ever.
"""
import json
import logging
import math
import time

from core.config import config

logger = logging.getLogger(__name__)
KINDS = ("batting", "bowling", "allrounder")
KIND_ALIASES = {"bat": "batting", "batter": "batting", "batters": "batting", "batsmen": "batting", "b": "batting",
                "bowl": "bowling", "bowler": "bowling", "bowlers": "bowling", "w": "bowling",
                "ar": "allrounder", "all": "allrounder", "allrounders": "allrounder", "all-rounder": "allrounder",
                "allround": "allrounder"}
KIND_LABELS = {"batting": "Batting", "bowling": "Bowling", "allrounder": "All-rounder"}
SCOPES = ("overall", "tournament")
SCOPE_ALIASES = {"overall": "overall", "global": "overall", "career": "overall", "every": "overall",
                 "o": "overall", "tournament": "tournament", "tournaments": "tournament", "tour": "tournament",
                 "tours": "tournament", "tn": "tournament", "t": "tournament"}
SCOPE_LABELS = {"overall": "Overall", "tournament": "Tournament"}
SCOPE_TEXT = {"overall": "every match (friendlies and tournaments)",
              "tournament": "every tournament match, all tournaments combined"}
SIGNATURE_KEY = "rankings.signature"


def stored_kind(kind: str, scope: str = "tournament") -> str:
    """The `kind` value in player_rankings: tournament rows keep the plain name, overall rows get a prefix."""
    return kind if scope == "tournament" else f"overall:{kind}"


def split_kind(stored: str) -> tuple[str, str]:
    """(scope, kind) from a stored kind."""
    if stored.startswith("overall:"):
        return "overall", stored.split(":", 1)[1]
    return "tournament", stored


def settings() -> dict:
    return config.rankings


def stage_weight(stage: str | None) -> float:
    s = settings()
    if stage == "final":
        return float(s.get("final_weight", 1.4))
    if stage == "sf":
        return float(s.get("semi_weight", 1.25))
    if stage and stage != "group":
        return float(s.get("knockout_weight", 1.15))
    return 1.0


def averages(rows: list[dict]) -> tuple[float, float]:
    """(average strike rate, average economy) over every match line given."""
    runs = sum(r.get("runs") or 0 for r in rows)
    balls = sum(r.get("balls") or 0 for r in rows)
    conceded = sum(r.get("runs_conceded") or 0 for r in rows)
    bowled = sum(r.get("balls_bowled") or 0 for r in rows)
    sr = runs / balls * 100 if balls else 100.0
    econ = conceded / bowled * 6 if bowled else 6.0
    return sr or 100.0, econ or 6.0


def batting_points(r: dict, avg_sr: float) -> float | None:
    """None if the player didn't bat in that match."""
    if not (r.get("innings_batted") or r.get("balls")):
        return None
    runs, balls = r.get("runs") or 0, r.get("balls") or 0
    sr = runs / balls * 100 if balls else 0.0
    factor = min(1.4, max(0.7, sr / avg_sr)) if balls else 1.0
    pts = runs * factor + 10 * (r.get("fifties") or 0) + 25 * (r.get("hundreds") or 0)
    if (r.get("not_outs") or 0) > 0:
        pts *= 1.1
    return pts


def bowling_points(r: dict, avg_econ: float) -> float | None:
    """None if the player didn't bowl in that match."""
    balls = r.get("balls_bowled") or 0
    if not balls:
        return None
    saved = avg_econ * balls / 6 - (r.get("runs_conceded") or 0)
    pts = (20 * (r.get("wickets") or 0) + 0.5 * saved + 15 * (r.get("five_wickets") or 0)
           + 20 * (r.get("hattricks") or 0) + 2 * (r.get("maidens") or 0))
    return max(0.0, pts)


def weighted(points: list[tuple[float, int]], now_ts: int) -> float:
    """points = [(match points, match time)] oldest first → recency-weighted average."""
    s = settings()
    decay = float(s.get("match_decay", 0.9))
    half = float(s.get("half_life_days", 180)) or 0
    total = weight_sum = 0.0
    for i, (pts, ts) in enumerate(reversed(points)):           # newest first
        w = decay ** i
        if half > 0 and ts:
            w *= 0.5 ** (max(0, now_ts - ts) / 86400 / half)
        total += pts * w
        weight_sum += w
    return total / weight_sum if weight_sum else 0.0


def experience(n: int) -> float:
    full = max(1, int(settings().get("full_rating_matches", 8)))
    return math.sqrt(min(1.0, n / full))


def scale(x: float, typical: float) -> int:
    if x <= 0:
        return 0
    return int(round(1000 * x / (x + max(typical, 1.0))))


def compute(rows: list[dict], now_ts: int | None = None) -> dict[str, list[dict]]:
    """rows: player_match_stats lines with `stage` (tournament fixtures only) and `ts` (match end time).

    Returns {kind: [{userid, name, rating, matches, last_match_at}] sorted best first}."""
    now_ts = now_ts or int(time.time())
    s = settings()
    min_matches = int(s.get("min_matches", 2))
    inactive = int(s.get("inactive_days", 365) or 0)
    seen = set()
    lines = []
    for r in rows:
        key = (str(r.get("match_id")), str(r.get("userid")))
        if key in seen:
            continue
        seen.add(key)
        lines.append(r)
    lines.sort(key=lambda r: (r.get("ts") or 0))
    avg_sr, avg_econ = averages(lines)
    per_player: dict[str, dict] = {}
    for r in lines:
        uid = str(r["userid"])
        p = per_player.setdefault(uid, {"name": r.get("name") or uid, "bat": [], "bowl": [], "matches": 0, "last": 0})
        p["name"] = r.get("name") or p["name"]
        p["matches"] += 1
        p["last"] = max(p["last"], r.get("ts") or 0)
        w = stage_weight(r.get("stage")) * (1.05 if r.get("result") == "WIN" else 1.0)
        b = batting_points(r, avg_sr)
        if b is not None:
            p["bat"].append((b * w, r.get("ts") or 0))
        o = bowling_points(r, avg_econ)
        if o is not None:
            p["bowl"].append((o * w, r.get("ts") or 0))
    all_bat = [x for p in per_player.values() for x, _ in p["bat"]]
    all_bowl = [x for p in per_player.values() for x, _ in p["bowl"]]
    typical_bat = sum(all_bat) / len(all_bat) if all_bat else 1.0
    typical_bowl = sum(all_bowl) / len(all_bowl) if all_bowl else 1.0
    out = {k: [] for k in KINDS}
    for uid, p in per_player.items():
        if p["matches"] < min_matches:
            continue
        if inactive and p["last"] and now_ts - p["last"] > inactive * 86400:
            continue
        base = {"userid": uid, "name": p["name"], "matches": p["matches"], "last_match_at": p["last"]}
        bat = scale(weighted(p["bat"], now_ts) * experience(len(p["bat"])), typical_bat) if p["bat"] else 0
        bowl = scale(weighted(p["bowl"], now_ts) * experience(len(p["bowl"])), typical_bowl) if p["bowl"] else 0
        if bat:
            out["batting"].append({**base, "rating": bat})
        if bowl:
            out["bowling"].append({**base, "rating": bowl})
        if bat and bowl:
            out["allrounder"].append({**base, "rating": int(round(bat * bowl / 1000))})
    for kind in KINDS:
        out[kind].sort(key=lambda x: (-x["rating"], -x["matches"], x["name"].lower()))
        rank = 0
        prev = None
        for i, row in enumerate(out[kind], 1):
            if row["rating"] != prev:            # equal ratings share a rank
                rank, prev = i, row["rating"]
            row["rank"] = rank
    return out


def is_tournament_line(r: dict) -> bool:
    return bool(r.get("tournament_id"))


async def load_rows(db) -> list[dict]:
    """Every recorded match line, with the tournament (if any), the knockout stage and the match end time."""
    return await db.fetch(
        "SELECT p.*, m.tournament_id AS tournament_id, COALESCE(m.ended_at, p.created_at) AS ts, f.stage AS stage "
        "FROM player_match_stats p JOIN matches m ON m.match_id = p.match_id "
        "LEFT JOIN tournament_fixtures f ON f.match_id = p.match_id")


async def signature(db) -> str:
    row = await db.fetchone(
        "SELECT COUNT(*) AS n, COALESCE(MAX(p.created_at), 0) AS last, COALESCE(SUM(p.runs), 0) AS runs, "
        "COALESCE(SUM(p.wickets), 0) AS wkts, "
        "SUM(CASE WHEN m.tournament_id IS NOT NULL AND m.tournament_id != '' THEN 1 ELSE 0 END) AS tn "
        "FROM player_match_stats p JOIN matches m ON m.match_id = p.match_id")
    return json.dumps([2, row["n"], row["last"], row["runs"], row["wkts"], row["tn"], sorted(settings().items())],
                      default=str)


def compute_all(rows: list[dict], now_ts: int | None = None) -> dict[str, list[dict]]:
    """{stored kind: ranked rows} for both scopes."""
    out = {}
    for scope in SCOPES:
        lines = rows if scope == "overall" else [r for r in rows if is_tournament_line(r)]
        for kind, ranked in compute(lines, now_ts).items():
            out[stored_kind(kind, scope)] = ranked
    return out


async def refresh(db, force: bool = False) -> bool:
    """Rebuild player_rankings if any recorded match changed. Returns True if it was rebuilt."""
    sig = await signature(db)
    old = await db.fetchone("SELECT value FROM bot_settings WHERE key = ?", [SIGNATURE_KEY])
    if not force and old is not None and old["value"] == sig:
        return False
    table = compute_all(await load_rows(db))
    previous = {(str(r["userid"]), r["kind"]): r for r in await db.fetch("SELECT * FROM player_rankings")}
    ts = int(time.time())
    statements = [("DELETE FROM player_rankings", [])]
    for kind, rows in table.items():
        for r in rows:
            p = previous.get((r["userid"], kind)) or {}
            best_rating = max(int(p.get("best_rating") or 0), r["rating"])
            best_rank = min(int(p.get("best_rank") or r["rank"]) or r["rank"], r["rank"])
            prev_rank = int(p.get("rank") or 0)
            statements.append((
                "INSERT INTO player_rankings (userid, kind, name, rating, rank, prev_rank, best_rating, best_rank, "
                "matches, last_match_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [r["userid"], kind, r["name"], r["rating"], r["rank"], prev_rank, best_rating, best_rank,
                 r["matches"], r["last_match_at"], ts]))
    statements.append(("INSERT INTO bot_settings (key, value, updated_at) VALUES (?, ?, ?) "
                       "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                       [SIGNATURE_KEY, sig, ts]))
    for i in range(0, len(statements), 400):
        await db.batch(statements[i:i + 400])
    logger.info("player rankings rebuilt: %s", ", ".join(f"{len(v)} {k}" for k, v in table.items()))
    return True


async def refresh_safe(db):
    try:
        await refresh(db)
    except Exception:
        logger.exception("could not rebuild the player rankings")


async def table(db, kind: str, limit: int = 100, offset: int = 0, scope: str = "tournament") -> list[dict]:
    return await db.fetch("SELECT * FROM player_rankings WHERE kind = ? ORDER BY rank, name LIMIT ? OFFSET ?",
                          [stored_kind(kind, scope), limit, offset])


async def for_player(db, user_id, scope: str = "tournament") -> dict[str, dict]:
    """{kind: row} of one player's rankings in one scope."""
    rows = await db.fetch("SELECT * FROM player_rankings WHERE userid = ?", [str(user_id)])
    out = {}
    for r in rows:
        s, kind = split_kind(r["kind"])
        if s == scope:
            out[kind] = r
    return out


async def counts(db, scope: str = "tournament") -> dict[str, int]:
    """{kind: how many players are ranked} in one scope."""
    rows = await db.fetch("SELECT kind, COUNT(*) AS n FROM player_rankings GROUP BY kind")
    out = {}
    for r in rows:
        s, kind = split_kind(r["kind"])
        if s == scope:
            out[kind] = r["n"]
    return out


def movement(r: dict) -> str:
    """▲3 / ▼2 / – / NEW."""
    prev, now_rank = int(r.get("prev_rank") or 0), int(r.get("rank") or 0)
    if not prev:
        return "NEW"
    if prev > now_rank:
        return f"▲{prev - now_rank}"
    if prev < now_rank:
        return f"▼{now_rank - prev}"
    return "–"
