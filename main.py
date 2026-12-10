import os
from dotenv import load_dotenv

load_dotenv()

from core.config import config
from core.init import create_bot, load_commands

from core.backend.telemetry import setup_logging

# terminal output (chatty libraries like httpx are muted: see [logging] in config.toml) + owner-console buffer
setup_logging()


def main():
    TOKEN = os.getenv("BOT_TOKEN")
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is not set")

    bot = create_bot(TOKEN, config.prefix)
    load_commands(bot)
    bot.run(TOKEN, log_handler=None)


if __name__ == "__main__":
    main()
