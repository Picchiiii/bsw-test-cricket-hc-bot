"""Input analysis (`+analysis`): what numbers a player picks, what happens on each, and the patterns an
opponent could read.

Saved data: when a match is recorded, every human player's picks are stored per match and role in
`player_inputs` (`record_inputs`). A delivery is [innings, my pick, opponent's pick, code], where code is the
result as logged by the engine: runs "0"-"6", "W" (out), "NB" (no-ball), "A" (missed the ball, AFK).

`analyse()` works on plain lists, so it is easy to test and is used for both saved and live matches.
"""
import json
import logging
import math
import time
from collections import Counter

from core.backend.cpu import is_cpu

logger = logging.getLogger(__name__)

BAT_NUMBERS = range(0, 7)     # a batter may pick 0 (a safe dot: a bowler can't bowl 0)
BOWL_NUMBERS = range(1, 7)    # a bowler's 0 is a no-ball


def match_sequence(mi, player_id, role: str) -> list[list]:
    """This player's deliveries in a match as [innings, pick, opp_pick, code] (oldest first). Balls replayed
    because the *other* player was AFK are left out: they say nothing about this player."""
    out = []
    for b in mi.balls_for(player_id, role):
        if b["code"] == "A" and b["pick"] is not None:
            continue
        out.append([b["innings"], b["pick"], b["opp_pick"], b["code"]])
    return out


def input_statements(mi) -> list[tuple[str, list]]:
    """INSERT OR IGNORE rows for every human player's batting and bowling picks in this match."""
    players = mi.featured_players() if hasattr(mi, "featured_players") else mi.players
    now = int(time.time())
    stmts = []
    for p in players:
        if is_cpu(p):
            continue
        for role in ("bat", "bowl"):
            seq = match_sequence(mi, p.id, role)
            if seq:
                stmts.append(("INSERT OR IGNORE INTO player_inputs (match_id, userid, role, seq, created_at) "
                              "VALUES (?, ?, ?, ?, ?)", [mi.match_id, str(p.id), role, json.dumps(seq), now]))
    return stmts


async def record_inputs(db, mi):
    """Save the picks of a finished match (safe to call twice: rows are keyed by match, player and role)."""
    stmts = input_statements(mi)
    if stmts:
        await db.batch(stmts)


async def load_inputs(db, user_id, role: str, limit: int) -> list[tuple[str, list]]:
    """[(match_id, deliveries)] for a player's most recent `limit` matches, newest first."""
    rows = await db.fetch("SELECT match_id, seq FROM player_inputs WHERE userid = ? AND role = ? "
                          "ORDER BY created_at DESC LIMIT ?", [str(user_id), role, int(limit)])
    out = []
    for r in rows:
        try:
            out.append((r["match_id"], json.loads(r["seq"] or "[]")))
        except Exception:
            logger.warning("analysis: bad saved inputs for %s in match %s", user_id, r.get("match_id"))
    return out


# ─────────────────────────────────────────────────────────────── the analysis
def _share(n, total):
    return n / total if total else 0.0


def is_clash(pick, opp) -> bool:
    return pick is not None and opp is not None and int(pick) == int(opp)


def analyse(matches: list[list], role: str) -> dict:
    """Numbers and patterns over a list of matches (each a list of [innings, pick, opp_pick, code])."""
    numbers = BAT_NUMBERS if role == "bat" else BOWL_NUMBERS
    picks = Counter()
    runs_on = Counter()
    outs_on = Counter()          # bat: out when I picked n • bowl: wickets when I bowled n
    balls = runs = outs = afk = no_balls = five_dot_outs = 0
    pairs = repeats = 0
    follow = {}                  # previous pick -> Counter(next pick)
    match_count = 0
    for seq in matches:
        if seq:
            match_count += 1
        prev = None
        prev_innings = None
        for innings, pick, opp, code in seq:
            if code == "A" or pick is None:
                afk += 1
                continue
            pick = int(pick)
            picks[pick] += 1
            if prev is not None and innings == prev_innings:
                pairs += 1
                repeats += pick == prev
                follow.setdefault(prev, Counter())[pick] += 1
            prev, prev_innings = pick, innings
            if code == "NB":
                # +1 for the no-ball, plus the batter's number off the bat (not a ball faced)
                no_balls += 1
                off_bat = int((pick if role == "bat" else opp) or 0)
                r = off_bat + (1 if role == "bowl" else 0)
                runs += r
                runs_on[pick] += r
                continue
            balls += 1
            if code == "W":
                if is_clash(pick, opp):
                    outs += 1
                    outs_on[pick] += 1
                else:
                    five_dot_outs += 1
                    if role == "bat":
                        outs += 1
                        outs_on[pick] += 1
                continue
            r = int(code)
            runs += r
            runs_on[pick] += r
    inputs = sum(picks.values())
    choices = list(numbers) + ([0] if role == "bowl" and picks.get(0) else [])
    # variety: 100 = every number used equally often, 0 = always the same number
    if inputs:
        probs = [picks[n] / inputs for n in choices if picks[n]]
        entropy = -sum(p * math.log(p) for p in probs)
        variety = round(100 * entropy / math.log(len(list(numbers))))
    else:
        variety = 0
    top = picks.most_common(1)[0] if picks else (None, 0)
    return {
        "role": role, "matches": match_count, "inputs": inputs, "balls": balls, "runs": runs, "outs": outs,
        "afk": afk, "no_balls": no_balls, "five_dot_outs": five_dot_outs,
        "picks": {n: picks[n] for n in choices}, "runs_on": {n: runs_on[n] for n in choices},
        "outs_on": {n: outs_on[n] for n in choices}, "pairs": pairs, "repeats": repeats,
        "repeat_rate": _share(repeats, pairs), "random_repeat": 1 / len(list(numbers)),
        "follow": {k: dict(v) for k, v in follow.items()}, "variety": min(100, variety),
        "favourite": top[0], "favourite_share": _share(top[1], inputs),
    }


def style_of(a: dict) -> str:
    total = sum(a["picks"].values())
    if not total:
        return "—"
    high = _share(sum(a["picks"].get(n, 0) for n in (4, 5, 6)), total)
    low = _share(sum(a["picks"].get(n, 0) for n in (0, 1, 2)), total)
    if a["role"] == "bat":
        if high >= 0.55:
            return "Attacking: mostly 4, 5 and 6"
        if low >= 0.55:
            return "Careful: mostly 0, 1 and 2"
        return "Balanced: uses low and high numbers"
    if high >= 0.55:
        return "Bowls high: mostly 4, 5 and 6"
    if low >= 0.55:
        return "Bowls low: mostly 1 and 2"
    return "Mixed: uses low and high numbers"


def strong_follow_ups(a: dict, min_samples: int = 6, min_share: float = 0.5) -> list[tuple[int, int, float, int]]:
    """(previous, next, share, samples) where one number follows another at least half the time."""
    out = []
    for prev, nxt in a["follow"].items():
        total = sum(nxt.values())
        if total < min_samples:
            continue
        number, n = max(nxt.items(), key=lambda kv: kv[1])
        share = n / total
        if share >= min_share:
            out.append((int(prev), int(number), share, total))
    return sorted(out, key=lambda t: -t[2])


def tips(a: dict, min_balls: int = 12) -> list[str]:
    """Plain-language advice from the analysis (empty when there is too little data)."""
    if a["inputs"] < min_balls:
        return []
    out = []
    bat = a["role"] == "bat"
    uniform = 1 / (7 if bat else 6)
    fav, share = a["favourite"], a["favourite_share"]
    if fav is not None and share >= max(0.28, 2 * uniform):
        out.append(f"You pick **{fav}** on **{share:.0%}** of balls. "
                   + ("A bowler who notices will bowl it to get you out: use your other numbers more."
                      if bat else "A batter who notices will stay away from it: spread your numbers."))
    rr, base = a["repeat_rate"], a["random_repeat"]
    if a["pairs"] >= 10 and rr >= base * 1.8:
        out.append(f"You repeat your last number **{rr:.0%}** of the time (random play: about {base:.0%}). "
                   + ("A bowler can bowl your last number to get you out." if bat
                      else "A batter can simply avoid your last number."))
    elif a["pairs"] >= 20 and rr <= base * 0.3:
        out.append(f"You almost never pick the same number twice in a row ({rr:.0%}). "
                   "An opponent can rule your last number out.")
    for prev, nxt, s, n in strong_follow_ups(a)[:2]:
        out.append(f"After a **{prev}** you go **{nxt}** {s:.0%} of the time ({n} times). That's easy to read.")
    if bat:
        outs = {n: c for n, c in a["outs_on"].items() if c}
        if a["outs"] >= 2 and outs:
            worst = max(outs, key=lambda n: (outs[n] / max(1, a["picks"].get(n, 0)), outs[n]))
            out.append(f"You get out most on **{worst}** ({outs[worst]} of your {a['outs']} outs).")
        zeros = _share(a["picks"].get(0, 0), a["inputs"])
        if zeros >= 0.25:
            out.append(f"**0** is {zeros:.0%} of your picks. It's safe, but scores nothing, and the 5th dot ball "
                       "in an over is out.")
        elif a["inputs"] >= 30 and zeros == 0:
            out.append("You never pick **0**. A bowler can't bowl 0, so it's a safe dot ball when you need to "
                       "survive.")
        scoring = {n: a["runs_on"][n] / a["picks"][n] for n in a["picks"] if n and a["picks"][n] >= 5}
        if scoring:
            best = max(scoring, key=scoring.get)
            out.append(f"Your most productive number is **{best}** ({scoring[best]:.1f} runs each time you pick it).")
    else:
        if a["no_balls"]:
            out.append(f"You bowled **{a['no_balls']}** no-ball{'s' if a['no_balls'] != 1 else ''}. "
                       "A 0 gives away a run and the ball is bowled again.")
        wk = {n: c for n, c in a["outs_on"].items() if c}
        if wk:
            best = max(wk, key=wk.get)
            out.append(f"Your best wicket-taking number is **{best}** ({wk[best]} wicket{'s' if wk[best] != 1 else ''}).")
        costly = {n: a["runs_on"][n] / a["picks"][n] for n in a["picks"] if n and a["picks"][n] >= 5}
        if costly:
            worst = max(costly, key=costly.get)
            out.append(f"Batters score most off your **{worst}** ({costly[worst]:.1f} runs each time).")
    if a["afk"]:
        out.append(f"You missed **{a['afk']}** ball{'s' if a['afk'] != 1 else ''} (AFK). "
                   + ("Reach the AFK limit twice in an innings and you are out." if bat
                      else "Keep missing balls and you are taken off."))
    if not out:
        out.append("No obvious pattern: your numbers are hard to read. Keep it up.")
    return out
