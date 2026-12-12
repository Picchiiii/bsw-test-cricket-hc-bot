# Maintaining BSW Test Cricket

The rules for anyone who changes this code: you, a helper, or an AI assistant (Claude, Copilot, ChatGPT…).
Read it before your first change. If a rule here and the code disagree, the code wins: fix this file in the
same change.

> **AI assistants:** follow every rule below and read **§9** (your checklist) before you finish. Make the
> smallest change that does the job, run the tests, and say plainly what you didn't test.

---

## 1. What lives where

There are **two git repositories**:

| Repository | Folder | Deployed to |
|---|---|---|
| The bot (Python) | this folder | wherever `python main.py` runs |
| The website (Node, no build step) | `website/BSW Test Cricket Bot Website/`, with its own `.git` | Vercel |

They share one database (Turso / libSQL). **The bot owns the database.** It creates every table
(`core/backend/turso/schemas.sql` + `MIGRATIONS` in `db.py`), and the website only reads, except for
logins, website requests (`web_tasks`) and resolving error reports.

```
main.py                     logging set-up, then the bot
config.toml                 every tunable number and switch (no secrets)
.env                        secrets: BOT_TOKEN, Turso, webhook URLs, OWNER_IDS (never commit)
core/init.py                creates the bot, installs whitelist / moderation / telemetry / tournaments
core/load.py                registers every command module (add new modules here)
core/backend/               match engine (game.py, instance.py), persistence, permissions, telemetry …
core/commands/              one file per command group
core/tournament/            tournament rules (logic, actions), SQL (store), Discord side (manager), pictures, rankings
core/economy/               profiles, match recording, shop, owner-editable amounts
core/ui/                    embeds, views, pictures (theme.py has colours, emojis, URLs)
tests/                      the test suite, with a fake Discord (tests/fakediscord) and a fake Turso
docs/                       guides, CHANGELOG.md, COMMANDS.md, IMPLEMENTATION.md
```

Where to start reading: `docs/IMPLEMENTATION.md` explains how each part works; `docs/COMMANDS.md` lists
every command.

---

## 2. The golden rules

1. **Run the tests before and after every change.** All of them must pass. See §3.
2. **Never put a secret in code, `config.toml`, docs, tests or a commit.** That includes tokens, webhook URLs,
   database URLs and `.env`. A leaked webhook URL lets anyone post in that channel: delete it in Discord
   and make a new one.
3. **Numbers and switches go in `config.toml`**, each with a default in `core/config.py` and a comment
   saying what it does. Don't hard-code timeouts, limits or amounts.
4. **Never lose a running match.** A save is scheduled after every ball (`core/backend/persistence.py` writes at most once a second per
   match, the newest state wins) and
   restored on start-up. A new field on `MatchInstance` that must survive a restart has to be added to the
   saved state, and old saved states without it must still load.
5. **Database changes are additive.** Add new tables with `CREATE TABLE IF NOT EXISTS` in `schemas.sql`.
   Add new columns to `MIGRATIONS` in `db.py`, never by editing an existing `CREATE TABLE`. Never rename or
   drop a column the website reads. Both SQLite (tests) and Turso (production) must work.
6. **One rule in one place.**
   * Permissions: `core/backend/permissions.py` and `core/tournament/manager.py`.
   * Tournament rules: `core/tournament/actions.py`, used by both the commands and the website.
   * Ratings: `core/tournament/rankings.py` (the website only reads the table).

   Don't copy a check into a second file. Call the existing one.
7. **The website never decides permissions.** It queues a request (`web_tasks`), and the bot checks it
   again and runs it. Owner-only data on the website is checked against `OWNER_IDS`.
8. **Errors go through `bot.report_error(error, where, ctx=None, mi=None, **extra)`.** Pass `ctx` or `mi`
   when you have them: that is what makes the report useful. Never swallow an exception silently. At least
   `logger.exception(...)`, which is also reported automatically.
9. **Update the docs in the same change** (§7), and bump the version for anything users notice.
10. **Keep it small.** No new dependency, framework or build step without a real need. The website has
    no npm packages on purpose.

---

## 3. Running the tests

The tests need no Discord and no internet: `tests/fakediscord` replaces discord.py, and a fake Turso
server stands in for the database.

```bash
pip install pytest python-dotenv Pillow httpx
cd tests
python -m pytest -q                        # everything (about 2 minutes)
python -m pytest -q test_rankings.py -x    # one file, stop at the first failure
```

* The website tests (`test_website.py`) run only if `node` is installed. They start the bot against the
  fake Turso and run `website/…/test/api_check.js` and `tournament_check.js`.
* The tests set `ERROR_WEBHOOK_URL` etc. to empty (`tests/conftest.py`), so they never post to your real
  channels.
* A flaky test is a bug. Don't add `sleep`s until it passes: wait for the actual condition
  (`harness.wait_until`).

For every change:

* Add or update a test that **fails without your change** and passes with it.
* New command: test that it replies, that people without permission are refused, and any edge cases.
* New website API field: add it to `test/api_check.js` or `test/tournament_check.js`.

---

## 4. Writing bot code

### Commands

* Register commands in a function `def <group>(bot)` in `core/commands/<group>.py`, and add it to `PACKS` in
  `core/load.py`. The pack name is what the owner switches off with `+disable <pack>` (`core/backend/packs.py`);
  owner-only modules go in `LOCKED` there.
* Match modes (classic, multiplayer) are defined once in `core/backend/modes.py`. In the engine, `curr_batsman`
  is always the batter on strike; `mi.is_multi`, `mi.non_striker` and `mi.at_crease()` cover the second batter.
* **Take `*args` and parse them yourself**, like the existing commands. The fake Discord in the tests has no
  type converters, and keyword-only parameters break there. Keep `Member` objects if a test passes them
  in, and use `core.backend.resolve.find_user` to turn mentions or IDs into users.
* **Aliases must be unique across the whole bot.** The fake bot raises on a duplicate, so the tests catch it.
  `+t` is the toss and `+tour` is tournaments. Check `docs/COMMANDS.md` before choosing a name.
* Owner commands use `@commands.is_owner()` and `hidden=True`, and are listed in `+owner`
  (`core/commands/owner.py`).
* Every user-facing text uses `config.prefix`, never a literal `+`.

### Discord UI (views, buttons, selects)

* **Never define a method starting with one underscore on a `discord.ui.View` or `Item` subclass.**
  discord.py uses private names like `_refresh` internally, and overriding one once crashed the gateway.
  `tests/test_discord_safety.py` enforces this.
* Check who pressed a button (`interaction.user.id`) before acting, and answer within 3 seconds. Use
  `await interaction.response.defer()` before slow work such as drawing a picture.
* Disable the buttons in `on_timeout`.

### Async

* Never block the event loop. Draw pictures with `await asyncio.to_thread(render, …)`. Do no file or
  network I/O without `await`.
* Background loops must survive their own errors: catch, log, continue (see `TournamentManager.start`).
* Don't start a task without keeping a reference or handling its exception.

### Pictures (Pillow)

* Renderers take plain data and return PNG bytes (`core/tournament/images.py`, `core/ui/stats_image.py`,
  `core/ui/scorecard_image.py`). They never touch Discord or the database.
* Reuse the colours and fonts from `scorecard_image.py` and the helpers in `images.py` (`load_font`, `fit`,
  `to_png`). Long names must be cut with `fit`, never drawn past their box.
* If drawing fails, send the text version. A missing picture must never lose the message.
* After changing a picture, render it with sample data (long names, zeros, many rows) and **look at it**.

### Logging

* `logger = logging.getLogger(__name__)` at the top of each module.
* `INFO` for things the owner wants to see, `WARNING` for problems the bot recovered from, and
  `logger.exception` inside `except` for real errors.
* Don't log tokens, webhook URLs or whole DMs.
* Chatty libraries are muted in `[logging] quiet_loggers`. Don't lower their level to debug something;
  use `+logs` or the website console instead.

---

## 5. Writing website code

* Plain JavaScript, no build step. `assets/app.js` (core pages and helpers on `window.BSW`),
  `assets/tournaments.js` and `assets/status.js` add pages with `BSW.routes[name] = async (parts) => …`.
* **Escape everything** that came from the database or a user with `esc()` before putting it in HTML.
* **Vercel allows 12 serverless functions and 11 are used** (`api/*.js`, not `api/_lib`). Don't add a
  file to `api/`. Extend an existing function with a query parameter (as `health.js?view=status` and
  `manage.js?console=…` do), and put shared code in `api/_lib/`.
* SQL: always use `?` parameters. Sort keys and filters come from a whitelist object, never from the
  request directly.
* Anything private (log lines, error reports, user lists, server names) is only served after
  `auth.getSession()` and a check for `s.owner`. Public endpoints (like the status page) must not
  include them: there is a test for this.
* Use `{ cache: 0 }` for anything that depends on who is logged in.
* Reading a table an older bot might not have yet: use `status.soft()` (an empty result instead of an
  error page).
* Try it locally with `node dev-server.js` (see the top of that file) and check it in a narrow
  (mobile) window too.

---

## 6. Database

* All SQL for tournaments is in `core/tournament/store.py`. Other modules may query directly, but keep
  queries simple and parameterised.
* Atomic multi-step writes use `db.batch([(sql, args), …])`: all statements succeed, or none do.
* Big tables are trimmed by the bot: `bot_logs`, `bot_errors`, `bot_events` and `bot_uptime`
  (`Telemetry.prune`). If you add a table that grows forever, add it there.
* IDs from Discord are stored as **TEXT**. JavaScript can't hold them as numbers, and the website keeps
  them as strings.

---

## 7. Docs and versions

Update these in the same change:

| You changed | Update |
|---|---|
| Any command, alias or who may use it | `docs/COMMANDS.md`, the `+help` page (`core/commands/help.py`), and `+owner` for owner commands. Public commands also go in the website's `assets/guide.json` (`tests/test_guide.py` checks it) |
| Anything in the two guides in `docs/reads/` | Rebuild the Word and PDF guides (`docs/reads/build/README.md`) |
| Something a player notices | `docs/PLAYER_GUIDE.md` |
| An owner feature or config key | `docs/OWNER_GUIDE.md` and the comment in `config.toml` |
| Tournaments | `docs/TOURNAMENTS.md` and `core/tournament/render.py` (`+tour help`) |
| The website or its environment | `docs/WEBSITE_SETUP.md` |
| How something works inside | `docs/IMPLEMENTATION.md` |
| Anything users notice | `docs/CHANGELOG.md` and `core/version.py` |

**Versions** (`core/version.py`, shown by `+botstats` and the status page):
* **patch** (2.1.**1**): bug fixes only;
* **minor** (2.**2**.0): new features or commands;
* **major** (**3**.0.0): something that breaks existing setups, such as a removed command, a renamed
  config key or a database change that needs a manual step.

The CHANGELOG entry is for players and server owners: say what changed and how to use it, not which
function was edited.

**Writing style for docs and bot messages:** short sentences and plain words. Use the same name for a
thing everywhere (one command name, one button label). Give an example for anything with options.

---

## 8. Releasing

1. All tests pass.
2. Version bumped, CHANGELOG written. Change the `?v=` on the stylesheet and script links in the website's
   `index.html` to the same version (browsers keep `/assets/` files for an hour; `tests/test_guide.py` checks it).
3. If the update has new tables or columns, **start the bot first**, so it creates them. Then redeploy the
   website.
4. Restart the bot. Running matches are saved and continue by themselves.
5. Check: the `🟢 Bot online` post (status webhook), `/#/status` on the website, `+botstats`, and
   `+webhooks test` if the webhooks changed.
6. Commit each repository separately. Never commit `.env`, `*.sqlite3` or `env_web.txt`.

When something breaks in production:

* Look at the error report (webhook post or website **Status → Errors**). It has the command, the
  message, the match and the full traceback.
* Reproduce it in a test, fix it, then mark the report **Resolved**.

---

## 9. Checklist for AI assistants

Before you change code:

- [ ] Read this file and the parts of `docs/IMPLEMENTATION.md` that concern your change.
- [ ] Read the code you will change and the code that calls it. Don't guess names, columns or
      config keys: search for them.
- [ ] Ask the user when the request is ambiguous and the answer changes what you build, for example
      who may use a command or what happens to existing data.

While changing code:

- [ ] Follow the existing patterns (command registration, `*args` parsing, `bot.report_error`, renderers
      returning PNG bytes, `soft()` on the website).
- [ ] Keep the change focused. Don't reformat, rename or "tidy" unrelated code.
- [ ] Never edit the user's uncommitted work you weren't asked to touch. The website repository often
      has the user's own changes: check `git status` in both repositories first.
- [ ] No secrets anywhere. Use `config.toml` for settings and `.env` for secrets.

Before you finish:

- [ ] Run the whole test suite and report the real result (number passed or failed, with the error).
- [ ] Add tests for the new behaviour, and check new pictures by rendering and looking at them.
- [ ] Update the docs and the version (§7).
- [ ] Tell the user what you did not test, for example real Discord, a browser or the real Turso
      database, and anything they must do: restart the bot, redeploy the website, fill in a new
      `.env` value or log in again.
- [ ] Don't commit, push or deploy unless the user asked.
