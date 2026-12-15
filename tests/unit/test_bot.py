import importlib.util
import os
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from aiogram.enums import ChatType

path = Path(__file__).resolve().parents[2] / "apps" / "bot" / "src" / "main.py"
spec = importlib.util.spec_from_file_location("schedule_bot", path)
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)


def complete(coroutine):
    # All I/O is mocked; these coroutines must finish without suspension.
    try:
        coroutine.send(None)
    except StopIteration as result:
        return result.value
    finally:
        coroutine.close()
    raise AssertionError("Unexpected asynchronous I/O")


class BotTests(unittest.TestCase):
    def test_https_url_trimmed(self):
        with patch.dict(os.environ, {"MINIAPP_URL": " https://example.org "}):
            self.assertEqual(bot.get_webapp_url(), "https://example.org")

    def test_insecure_or_missing_url_rejected(self):
        for value in ("", "http://example.org"):
            with self.subTest(value=value), patch.dict(os.environ, {"MINIAPP_URL": value}):
                with self.assertRaises(RuntimeError):
                    bot.get_webapp_url()

    def test_keyboard_opens_miniapp(self):
        keyboard = bot.main_keyboard("https://example.org")
        self.assertEqual(keyboard.keyboard[0][0].web_app.url, "https://example.org")

    def test_start_private_chat(self):
        message = MagicMock()
        message.chat.type = ChatType.PRIVATE
        message.answer = AsyncMock()
        complete(bot.start(message, "https://example.org"))
        self.assertEqual(
            message.answer.call_args.kwargs["reply_markup"].keyboard[0][0].web_app.url,
            "https://example.org",
        )

    def test_start_group_chat_no_webapp(self):
        message = MagicMock()
        message.chat.type = ChatType.GROUP
        message.answer = AsyncMock()
        complete(bot.start(message, "https://example.org"))
        message.answer.assert_awaited_once()
        self.assertNotIn("reply_markup", message.answer.call_args.kwargs)

    def test_schedule_delegates_to_start(self):
        message = MagicMock()
        with patch.object(bot, "start", new_callable=AsyncMock) as start:
            complete(bot.schedule(message, "https://example.org"))
            start.assert_awaited_once_with(message, "https://example.org")

    def test_fallback_replies(self):
        message = MagicMock()
        message.answer = AsyncMock()
        complete(bot.fallback(message))
        message.answer.assert_awaited_once()

    def test_missing_token_rejected_without_network(self):
        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": ""}), patch.object(bot, "Bot") as client:
            with self.assertRaises(RuntimeError):
                complete(bot.run())
            client.assert_not_called()
