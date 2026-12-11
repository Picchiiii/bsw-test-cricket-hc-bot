# Security audit report

**Scope:** the BSW Test Cricket Discord bot (Python, this repository), its website (`website/BSW Test
Cricket Bot Website/`, Node on Vercel) and their shared Turso database schema.
**Date:** 11 December 2026. **Type:** audit only. No application code, configuration or website file was
changed.
**Method:** code review of every command, view, persistence and website API file; attack tests run
against the bot through the test suite's fake Discord; a real headless Chrome and hostile HTTP requests
against the website's `dev-server.js`, pointed at a **local fake Turso server**; a secrets scan of both
git histories; `pip-audit` on the dependencies.
**Not touched:** real Discord, the live bot, the production Turso database, the Vercel deployment and any
third party. No real secret was read into a report: `.env` was only checked for whether it is ignored by
git.

Evidence files named below are in `docs/audit_evidence/`. Test IDs refer to `QA_TESTING_REPORT.md`.

## 1. Summary

| ID | Severity | Status | Title |
|---|---|---|---|
| SEC-01 | Medium | Confirmed | Any player in a match can crash its game loop with a Unicode digit in a DM |
| SEC-02 | Medium | Confirmed (impact needs a bot permission) | `@everyone` / `@here` ping through a team name |
| SEC-03 | Medium | Confirmed | Shop purchase race: double charge, or a paid item lost |
| SEC-04 | Medium | Confirmed | The captain who lost the toss can redo it |
| SEC-05 | Medium | Confirmed | Double start creates two game engines and corrupts saved player figures |
| SEC-06 | Medium | Confirmed (installed environment) | Vulnerable packages in the installed Python; open version floors in `requirements.txt` |
| SEC-07 | Low | Confirmed | Public `/api/health` reveals configuration details and writes to the database on every call |
| SEC-08 | Low | Confirmed | No Content-Security-Policy or frame protection on the website |
| SEC-09 | Low | Confirmed (local dev only) | `dev-server.js` serves `.git/` and any other file under the site folder |
| SEC-10 | Low | Confirmed | No command cooldowns anywhere |
| SEC-11 | Low | Confirmed | Tests can load the production Turso credentials from `.env` |
| SEC-12 | Low | Confirmed | A substituted-out host keeps host powers and can run two lobbies |
| SEC-13 | Info | Confirmed | Command text is stored in the database (privacy) |
| SEC-S1 | Low | Suspected | Coin `transfer` debits and credits in two statements |
| SEC-S2 | Low | Suspected | `sameOrigin` accepts JSON requests with no `Origin` header |
| SEC-S3 | Info | Suspected | Website login session caches guild permissions for 7 days |
| SEC-S4 | Info | Suspected | `/api/match` shows server and channel names publicly |

No Critical or High finding was confirmed. No SQL injection, no stored XSS, no authentication bypass and
no leaked secret was found.

## 2. Confirmed findings

### SEC-01: a Unicode digit in a DM crashes the match loop (Medium)

* **File:** `core/backend/game.py:2411`, `2421`, `2433` (`_PickWaiter`).
* **Description:** a reply is accepted as a pick when `str.isdigit()` is true, then converted with `int()`.
  `isdigit()` is true for characters such as `²`, `³` and `①`, but `int("²")` raises `ValueError`.
* **Evidence:**
  * GS-07: when the reply arrives while the bot waits for it, `²` is not taken and the player gets an AFK
    strike (`superscript_digit_pick.json`: `afk_strikes 1`).
  * GS-08: when the reply arrives just before the wait starts (a fast player, the normal case on real
    Discord), the exception escapes into the match task: `early_superscript_reply.json`:
    `match_loop_crashed: true, pause_reason: "error"`.
* **Reproduction:** in a running match, the batter or bowler sends `²` in DMs right after the previous
  ball. `pytest audit/test_audit_gameplay_security.py -k superscript`.
* **Impact:** any player in a match can pause it whenever they want. The host must resume it, and the
  player can do it again. It also creates an error report each time. The match data is kept.
* **Fix:** accept only ASCII digits: `s = m.content.strip(); s.isascii() and s.isdigit()`, or
  `re.fullmatch(r"[0-6]", s)`, in one helper used by all three places.

### SEC-02: `@everyone` ping through a team name (Medium, needs a permission)

* **Files:** `core/commands/host.py:281-293` (`+ctn`); `core/init.py:64` (`commands.Bot(...)` has no
  `allowed_mentions`).
* **Description:** the host can name a team `@everyone`. `escape_markdown` does not neutralise mentions.
  The reply "Team A's name has been changed to **@everyone**." is sent with no `allowed_mentions`, and the
  bot sets no default.
* **Evidence:** GS-10, `team_name_mention.json`: `allowed_mentions_on_send: None`,
  `bot_default_allowed_mentions: None`.
* **Reproduction:** `+create`, then `+ctn A @everyone`.
* **Impact:** if the bot's role has *Mention Everyone* in that channel, a lobby host (any user who may
  create a match) can ping the whole server. The same name then appears in later match messages. Without
  that permission Discord shows the text but pings nobody. This was **not** tried on real Discord.
* **Fix:** create the bot with `allowed_mentions=discord.AllowedMentions(everyone=False, roles=False,
  users=True)`. Also refuse or neutralise `@` in team names, as `core/tournament/actions.py::_clean_name`
  already does for tournament teams.

### SEC-03: shop purchase race (Medium)

* **File:** `core/commands/economy.py:408-435` (`+buy`).
* **Description:** `buy` reads the inventory, spends coins, then writes back the inventory it read before.
  Two purchases at the same time both pass the "already owned" check, and the second write overwrites the
  first.
* **Evidence:**
  * GS-03, `shop_double_buy.json`: the same 500-coin item bought twice at once cost 1000 (100000 → 99000).
    It is in the inventory once.
  * GS-04, `shop_two_items_at_once.json`: two different items bought at once were both paid for, but the
    inventory ended as `["badge_bat"]`: `rookie` was lost.
* **Reproduction:** send `+buy rookie` twice quickly (or `+buy rookie` and `+buy badge_bat`).
* **Impact:** players lose coins and items, which damages the economy's integrity. No one can gain coins
  this way.
* **Fix:** make the purchase one atomic statement. For example, `UPDATE profiles SET coins = coins - ?,
  inventory = json_insert(inventory, '$[#]', ?) WHERE userid = ? AND coins >= ? AND NOT EXISTS (SELECT 1
  FROM json_each(inventory) WHERE value = ?)`, then check the changed row count. Or run `buy` under a
  per-user `asyncio.Lock`.
* **Checked and fine:** concurrent `+daily` claims pay once, and `+give` cannot overdraw or send a negative
  amount (GS-05, GS-06).

### SEC-04: the toss can be redone (Medium)

* **File:** `core/commands/match.py:43-60` (`run_toss`).
* **Description:** `run_toss` checks only `can_control` and `game_started`. It never checks whether a toss
  has already been decided, and it clears `toss_winner` before tossing again.
* **Evidence:**
  * GS-02, `retoss_after_decision.json`: after the toss was decided, the losing captain ran `+toss` and a
    new toss started (`toss_cleared: true`).
  * CC-09, `simultaneous_toss.json`: two `+toss` at the same moment sent 2 toss prompts.
* **Reproduction:** finish the toss, then the losing captain sends `+toss` before the match starts.
* **Impact:** a captain can keep tossing until they win, which undermines fair play in tournament matches.
* **Fix:** refuse when `mi.toss_winner` is set or a toss prompt is open, unless the host explicitly resets
  it. Set a "toss in progress" flag before the first `await`.

### SEC-05: double start (Medium)

* **Files:** `core/commands/match.py:66-97` (`run_start`), `core/backend/views/match_view.py`
  (`start_button`).
* **Description:** `run_start` awaits `channel.send("Starting match!")` before `game.start_game()` sets
  `mi.game_started`. Two starts at once (two `+start` commands, a double click on **Start**, or `+start`
  plus the button) both pass the check, and each creates a `Game`.
* **Evidence:** CC-06 `double_start_race.json` (`game_objects_created: 2`,
  `mi_game_is_the_running_game: false`); GS-01 `double_click_start_button.json` (2 "Starting match!"
  messages); CC-07 `double_start_consequence.json` (real score 12, website batting rows sum 0, saved batter
  runs 0).
* **Impact:** the website's live scorecard is wrong. After a restart the saved player figures are zeros,
  so career statistics and coin rewards are wrong. Anyone allowed to start (host or captain) can trigger
  it, and it can also happen by accident.
* **Fix:** set a "starting" flag (or `mi.game_started = True`) synchronously before the first `await` in
  `run_start`, and return early if it is already set.

### SEC-06: dependency vulnerabilities (Medium for the installed environment)

* **Evidence:** `pip_audit_installed.json`, `pip_audit_requirements.json`.
* **The installed global Python 3.12.5** (the one used to run the bot on this machine) has:

  | Package | Installed | Known advisories | First fixed |
  |---|---|---|---|
  | aiohttp | 3.10.5 | 85 | 3.14.4 |
  | Pillow | 10.1.0 | 67 | 13.0.0 |
  | h11 | 0.14.0 | 2 | 0.16.0 |
  | python-dotenv | 1.0.1 | 2 | 1.2.2 |

  aiohttp carries all of discord.py's traffic, and Pillow draws every scorecard picture from text players
  control (names). Most aiohttp advisories concern its *server* side, which the bot doesn't use, but many
  concern the client and HTTP parsing.
* **`requirements.txt`** has only `>=` floors and no lock file. A fresh install today resolves to clean
  versions (discord.py 2.7.1, aiohttp 3.14.5, Pillow 13.0.0, httpx 0.29.0, python-dotenv 1.2.4; 0 known
  advisories), but the floors themselves (for example `Pillow>=10.1.0`) still allow vulnerable versions.
* **Fix:** upgrade the bot's environment (`pip install -U -r requirements.txt`). Raise the floors to the
  fixed versions, or pin with a lock file (`pip-compile`/`uv lock`), and run `pip-audit` in CI.
* The website has no npm dependencies.

### SEC-07: public `/api/health` (Low)

* **File:** `website/.../api/health.js:10-44`.
* **Description:** the endpoint is public and uncached. It reports which environment variables are set,
  the first 4 characters of the database host (`libsql://abcd…`), the Node version and row counts per
  table. It also runs `DELETE FROM web_sessions WHERE expires_at < 1` on every request.
* **Evidence:** WS-04 (`website_audit.json`, `api.health`). It was observed locally against the fake
  database only.
* **Impact:** small information disclosure that helps fingerprint the deployment. Anyone can trigger an
  uncached database read and write, which costs Turso row reads and writes.
* **Fix:** serve the configuration detail only to logged-in owners (the status view, `?view=status`, is
  already public-safe). Move the clean-up to the bot's prune job, or rate-limit the endpoint and cache it
  briefly.

### SEC-08: no CSP or frame protection (Low)

* **File:** `website/.../vercel.json`. Only `Cache-Control`, `X-Content-Type-Options` and
  `Referrer-Policy` are set (WS-05).
* **Impact:** no second line of defence if an XSS bug is ever introduced. No XSS was found: all 18 pages
  rendered the payloads as text (WS-01). The pages can be framed (clickjacking of the owner's manage
  buttons).
* **Fix:** add `Content-Security-Policy: default-src 'self'; img-src 'self' https://cdn.discordapp.com
  data:; frame-ancestors 'none'` (adjust to the real image hosts) and `X-Frame-Options: DENY`.

### SEC-09: the dev server serves every file (Low, local only)

* **File:** `website/.../dev-server.js`.
* **Evidence:** WS-04: `GET /.git/config` → 200 with the repository config; `GET /.env.example` → 200.
* **Impact:** only when someone runs the dev server and other people can reach it (for example on a shared
  network). Vercel does not use this file. A `.env` placed in that folder would be served too.
* **Fix:** serve only `index.html`, `assets/` and `api/`. Refuse paths starting with `.` and bind to
  `127.0.0.1`.

### SEC-10: no command cooldowns (Low)

* **Evidence:** no `commands.cooldown` or custom rate limit anywhere in `core/` (grep). The audit's
  image-spam test (PF-04) shows 30 picture commands at once take 0.59 s.
* **Impact:** one user can spam expensive commands (pictures, leaderboards that query the database). The
  owner can blacklist a user (`core/backend/moderation.py`), but nothing limits a command automatically. Discord's own rate limits then slow the bot
  for everyone in that server. This was **not** tested on real Discord.
* **Fix:** add `@commands.cooldown(1, 5, commands.BucketType.user)` to picture and leaderboard commands,
  with a config value.

### SEC-11: tests can reach production credentials (Low)

* **File:** `core/backend/turso/db.py:33` (`load_dotenv()` at import).
* **Description:** `tests/conftest.py` removes `TURSO_*` from the environment, but importing `db.py`
  reloads them from `.env`. Only `DB_BACKEND=sqlite` keeps the tests on SQLite.
* **Impact:** a new test or script that forgets `DB_BACKEND=sqlite`, or calls `TursoDB()` directly, would
  write test data to the production database.
* **Fix:** call `load_dotenv()` in `main.py` only, or use `load_dotenv(override=False)` and have
  `conftest.py` set `TURSO_DATABASE_URL=""` explicitly.

### SEC-12: host substituted out keeps host powers (Low)

* **Files:** `core/backend/lobby.py:84` (`try_join_bench`), `core/backend/instance.py:511`
  (`player_busy_elsewhere`).
* **Evidence:** EC-05, `host_subbed_out.json`: after the host was substituted out of their own lobby they
  were no longer a player, still the host, and could create and host a second lobby (`lobbies_hosted: 2`).
* **Impact:** one person controls two matches. "Busy" checks look only at `mi.players`, so neither hosts
  nor bench players are counted.
* **Fix:** count hosts and bench players in `player_busy_elsewhere`. Decide (product choice) whether a
  substituted-out host keeps hosting.

### SEC-13: command text stored (Info)

* **File:** `core/backend/telemetry.py:757-760`. Every command's text (up to 200 characters), user,
  server and channel go into `bot_logs`. It can be switched off with `[log] log_commands = false`.
* **Impact:** privacy. Messages like `+ctn A <anything>` are kept until pruned. The owner sees them on the
  website console, which is owner-only (checked: `manage?console` returns 401 without login).
* **Fix:** mention this in the privacy notes in `OWNER_GUIDE.md`, and keep pruning on.

## 3. Suspected findings (not confirmed)

* **SEC-S1, coin transfer not atomic** (`core/economy/profiles.py:116`). The debit and the credit are two
  statements. If the bot stops between them, the coins disappear. The overdraft check is correct (GS-06
  passed). A crash at exactly that moment was not reproduced. Fix: use `db.batch([...])`.
* **SEC-S2, `sameOrigin` with no Origin** (`api/_lib/auth.js`). A JSON request without an `Origin` header
  is accepted. Browsers always send `Origin` on cross-site POSTs, and the cookie is `SameSite=Lax`, so no
  CSRF path was found. A cross-origin POST in WS-04 got 401. Fix: require `Origin` or `Sec-Fetch-Site:
  same-origin` on all state-changing requests.
* **SEC-S3, guild permissions cached for 7 days** in the session. A user who loses *Manage Server* still
  sees management pages. The bot re-checks permissions live before running every website task
  (`core/tournament/manager.py::_run_task`, read in the code), so no action is allowed. Fix: shorten the
  cache, or refresh on each manage page.
* **SEC-S4, server and channel names on `/api/match`.** These are public by design. Owners of private
  servers might not expect it. Fix: document it, or add an opt-out.

## 4. Areas checked with no finding

* **SQL injection:** every website query uses `?` parameters, and sort and filter keys come from
  whitelists. The 27 hostile GET requests (SQL fragments, 10 000-character IDs, huge page numbers) gave
  404 or whitelisted results, and none returned 500 (WS-04). In the bot, every f-string SQL builds only
  from constants or whitelisted names: `economy.py:285` (`LEADERBOARDS` key, fixed `WHERE` text,
  `totals_sql`), `economy.py:479` (`slot` ∈ {title, color}), `diagnostics.py:89` (two fixed strings),
  `store.py:101/198` (`_T_FIELDS` / `_TEAM_FIELDS`), and the `db.py` migrations (constants).
* **Stored XSS:** player, team, channel and server names containing `<img src=x id=xss…>` were played
  through the real bot into the database and rendered in Chrome on 18 routes. No injected element and no
  console error appeared. `esc()` is used for every database value in `assets/*.js` (WS-01, 12
  screenshots).
* **Authorisation in the bot:** 10 commands and 3 buttons from players of another match were all refused
  (GS-11). Substitution by a non-captain host is refused (GS-12). Website tasks are re-checked by the bot.
* **Website authentication:** `manage` without login gives 401; logout by GET gives 405; cross-origin POST
  gives 401; session ids are stored as SHA-256 hashes; the cookie is `HttpOnly; SameSite=Lax`, plus `Secure` when the site URL is HTTPS.
* **Secrets:** both git histories were scanned for tokens, Turso URLs and webhook URLs. The only match was
  the placeholder in `.env.example`. `.env` is ignored by git.
  * Informational: the parent `bsw` folder's repository has its `.gitignore` deleted in the working tree,
    and a compiled `.pyc` is tracked in the bot repository. Neither exposes a secret today.
* **DM answers:** out-of-range and junk answers (`7`, `-1`, `3.5`, `four`, a 20-digit number) are refused
  (GS-09).

## 5. Limitations

* Discord behaviour was simulated by `tests/fakediscord`. Mention pings, permissions, rate limits and
  interaction checks were not exercised on real Discord. SEC-02's impact depends on the bot's real
  permissions.
* The website ran on `dev-server.js` with a fake Turso server, not on Vercel. Vercel's own headers, HTTPS
  and edge caching were not tested. Discord OAuth login was not tested (no client secret was used).
* No fuzzing of Pillow with crafted images: the bot only draws text, it does not read uploaded images.
* `pip-audit` reports known advisories only. Whether each one is reachable from the bot was not analysed.
