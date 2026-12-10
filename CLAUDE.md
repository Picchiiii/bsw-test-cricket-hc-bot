# CLAUDE.md

Instructions for Claude Code (and other AI assistants) working in this repository.

@MAINTAINING.md

Quick reference:

- Tests: `cd tests && python -m pytest -q`. They must all pass before you finish. The website tests need `node`.
- Two git repositories: the bot (here) and the website (`website/BSW Test Cricket Bot Website/`). Check `git status` in both before editing; the website often has the user's own uncommitted work.
- Commands take `*args`; discord UI classes never define `_private` methods; errors go through `bot.report_error(...)`.
- Vercel already uses 11 of its 12 serverless functions: extend an existing `api/*.js`, never add a new one.
- Secrets live in `.env` only. Settings live in `config.toml`, with defaults in `core/config.py`.
- Update `docs/CHANGELOG.md`, `docs/COMMANDS.md` and `core/version.py` for anything users notice.
