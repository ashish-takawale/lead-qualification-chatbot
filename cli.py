"""Chat with the bot in the command line.

Run: python cli.py
"""

import logging
import sys

from bot.config import ConfigError
from bot.graph import Chatbot
from bot.llm import get_chat_model


def main() -> int:
    logging.basicConfig(filename="bot.log", level=logging.WARNING)
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        get_chat_model()  # fail now with a clear message, not in the middle of a chat
    except ConfigError as error:
        print(error)
        return 1

    bot = Chatbot()
    print("(Type 'quit' to stop.)\n")
    print(f"Bot: {bot.start('cli')}\n")
    while True:
        try:
            message = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            return 0
        if message.lower() == "quit":
            return 0
        if message:
            print(f"\nBot: {bot.reply('cli', message)}\n")


if __name__ == "__main__":
    sys.exit(main())
