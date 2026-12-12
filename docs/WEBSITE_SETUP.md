# Website set-up (Vercel + Discord login)

The site is static pages plus eleven small serverless functions in `website/api` (Vercel's free plan
allows twelve). It reads the same Turso database the bot writes.

## 1. Tokens

Create two Turso tokens for the bot's database:

```bash
turso db tokens create <db-name> --read-only     # → TURSO_AUTH_TOKEN  (public pages)
turso db tokens create <db-name>                 # → TURSO_WRITE_TOKEN (logins + queued actions)
```

The write token is used for two things only: storing login sessions, and adding rows to the
`web_tasks` queue that the bot reads. The website never changes matches, tournaments or coins itself.

## 2. Discord application

Discord Developer Portal → your bot's application → **OAuth2**:

1. Copy the **Client ID** and **Client Secret**.
2. Under **Redirects** add exactly: `https://<your-site>/api/auth`
   (for local testing also `http://localhost:3000/api/auth`).

The site asks for the `identify` and `guilds` scopes: who you are, and which servers you are in (to
show "my servers" and whether you have Manage Server). It never sees messages and keeps no Discord token.

## 3. Vercel

1. **Add New → Project**, import the repo, **Root Directory** = `website`, framework *Other*, no build command.
2. **Settings → Environment Variables** (Production):

| Variable | Value |
|---|---|
| `TURSO_DATABASE_URL` | `libsql://<db>-<org>.turso.io` (same as the bot) |
| `TURSO_AUTH_TOKEN` | the read-only token |
| `TURSO_WRITE_TOKEN` | the read-write token |
| `DISCORD_CLIENT_ID` | from step 2 |
| `DISCORD_CLIENT_SECRET` | from step 2 |
| `OWNER_IDS` | optional — your Discord user ID(s), comma-separated; enables `/#/admin` |
| `SITE_URL` | optional — e.g. `https://cricket.example.com` if you use a custom domain |

3. Deploy, then set `website_url` in the bot's `config.toml` (or `WEBSITE_URL` in `.env`) and restart the bot.
4. In the bot's `config.toml`, `[tournament] web_poll_seconds = 3` is how often the bot looks for website
   requests (0 switches website control off).

`website/.env.example` lists the same variables.

## 4. Check it

Open `https://<your-site>/api/health`:

| It says | Fix |
|---|---|
| `TURSO_… MISSING` | Add the variable, **redeploy** |
| `tables_missing: [...]` | Start the updated bot once with the same database — it creates the tables |
| `database_writes: FAILED` | `TURSO_WRITE_TOKEN` is missing, read-only, or for another database |
| `DISCORD_CLIENT_… MISSING` | Add them; login stays hidden until both are set |
| `bot: last seen … ago` | The bot is not running; website changes wait until it is |
| `login_ready: true`, `bot: online` | Everything works |

The page only says whether each variable is `set` or `MISSING`, never any part of its value. The write test
(`database_writes`) runs at most once a minute per server instance, so refreshing the page doesn't write to
the database each time.

Login problems: "Login didn't finish" almost always means the redirect URI in the Developer Portal
does not match `https://<your-site>/api/auth` exactly (check `SITE_URL` if you use several domains).

## 5. Pages

| Address | Who | What |
|---|---|---|
| `/#/` | everyone | Live matches, **tournaments being played** (progress, MVP), **coming-up fixtures**, latest results, leaders, totals |
| `/#/results` `/#/match/<id>` | everyone | All results; full scorecards and commentary |
| `/#/leaderboard/<sort>` | everyone | The **overall leaderboard** (career, every match): runs, wickets, wins, average, **strikerate**, highest, **fifties**, sixes, **fours**, **economy**, **fivefors**, hattricks, potm, coins. API: `/api/leaderboard?sort=runs`. Add `/classic` or `/multi` to the address (`/#/leaderboard/runs/multi`) for one match mode (`&mode=multi`); the page has **All matches / Classic / Multiplayer** tabs |
| `/#/tournament-leaderboard/<sort>` | everyone | The **tournament leaderboard**: every tournament match in history, all tournaments combined; the same boards except coins. API: `/api/leaderboard?sort=runs&scope=tournament`. Also takes `/classic` or `/multi` |
| `/#/player/<id>` | everyone | Career figures, **ranking cards**, **friendly v tournament split**, **one line per tournament**, form, recent matches (tagged friendly/tournament) |
| `/#/guide` | everyone | **Guide**: How to play (step by step), Features, Commands (every public command, searchable; `/#/guide/commands/<name>` opens one) and Rules. Commands and features come from `assets/guide.json` |
| `/#/rules` (`/#/guide/rules`) | everyone | **Rules**: game rules, AFK, results, reps/subs, tournament rules |
| `/#/tournaments` | everyone | Running tournaments, honours board |
| `/#/tournament/<id>` | everyone (members only if `public` is off) | Overview, table (points bar, NRR, for/against, Q badges, **Download as image**), fixtures, **bracket line diagram**, teams, stats |
| `/#/tournament/<id>/manage` | organisers | Run the tournament |
| `/#/dashboard` | logged in | My tournaments, my servers, create (servers where you have **Administrator**) |
| `/#/rankings/<kind>` | everyone | The **overall** ICC-style **batting / bowling / all-rounder rankings** (every match), with movement and best rating. API: `/api/leaderboard?rankings=batting` |
| `/#/tournament-rankings/<kind>` | everyone | The **tournament rankings**: every tournament match in history, all tournaments combined. The player page shows both. API: `/api/leaderboard?rankings=batting&scope=tournament`. The four pages are in the **Leaderboards** menu; old links ending in `/tournament` still work |
| `/#/status` | everyone | **Status page**: bot online/offline, uptime, version, latency, every system, 90-day uptime bars, recent restarts |
| `/#/status/console` `/errors` `/events` | bot owner (`OWNER_IDS`) | **Owner console**: live log tail, error reports with traceback and context (Resolve/Reopen), events, bot process details |
| `/#/admin` | bot owner (`OWNER_IDS`) | Server whitelist, wallets, economy settings |

The tournament section uses a dark-wood header and its own colours so it is never mistaken for the
live-match pages.

Match pages mark representatives **(R)** and substitutes **(sub for …)**, list the substitutions under each
innings and the players substituted out under the squads, and show CPU players without a profile link.
The tournament **Manage → Settings** form shows the new "Reps & substitutes" settings automatically (the
bot publishes its settings schema). Redeploy the `website` folder to get the new tags; no new environment variable is needed.

**After the 2.0.0 update:** redeploy the website folder (no new environment variables, still 11 serverless
functions). The *Create* button now needs the Administrator permission, which the login session records;
people who were already logged in should log out and in once to see it. The bot checks the permission
again either way.

**After the 2.1.0 update:** start the updated bot once (it creates the new tables), then redeploy the
website folder. There are no new environment variables and still 11 serverless functions: the status page
reads `/api/health?view=status` and the owner console `/api/manage?console=…`. The status page shows
"Bot offline" until the updated bot has written its first heartbeat (within a minute of starting). The owner
console uses the same `OWNER_IDS` as the owner panel.

## 6. Security notes

* The session cookie is `HttpOnly`, `SameSite=Lax`, `Secure`; only a SHA-256 hash of it is stored. Sessions last 7 days.
* Changes are accepted only from the site's own origin, and every one is re-authorised by the bot
  against the member's real Discord roles and permissions. The owner panel is checked twice: `OWNER_IDS`
  on the site and the bot's own owner list.
* Requests older than 15 minutes are discarded instead of run.
* The public status page never shows server names, hosts, process IDs or error text. Log lines and error
  reports (which can contain user names, server names and message text) are only served to `OWNER_IDS`.

## 7. Local preview

```bash
cd website
TURSO_DATABASE_URL=... TURSO_AUTH_TOKEN=... TURSO_WRITE_TOKEN=... \
DISCORD_CLIENT_ID=... DISCORD_CLIENT_SECRET=... node dev-server.js
```
