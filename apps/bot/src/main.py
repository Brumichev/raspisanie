import asyncio
import os
import sys

from aiogram import Bot, Dispatcher, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BotCommand,
    KeyboardButton,
    MenuButtonWebApp,
    Message,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

router = Router()


def get_webapp_url() -> str:
    url = os.environ.get("MINIAPP_URL", "").strip()
    if not url.startswith("https://"):
        raise RuntimeError("MINIAPP_URL должен быть публичным HTTPS-адресом Mini App.")
    return url


def main_keyboard(url: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Открыть расписание", web_app=WebAppInfo(url=url))]],
        resize_keyboard=True,
        is_persistent=True,
    )


@router.message(CommandStart())
async def start(message: Message, webapp_url: str) -> None:
    if message.chat.type != ChatType.PRIVATE:
        await message.answer("Открой бота в личном чате, чтобы запустить расписание.")
        return
    await message.answer(
        "Привет! Открой расписание ИИТЭ кнопкой ниже.\n"
        "В профиле выбери группу и подгруппу, а во вкладке «Карта» найди кабинет корпуса № 2.",
        reply_markup=main_keyboard(webapp_url),
    )


@router.message(Command("schedule"))
async def schedule(message: Message, webapp_url: str) -> None:
    await start(message, webapp_url)


@router.message()
async def fallback(message: Message) -> None:
    await message.answer("Нажми «Открыть расписание» или отправь /start.")


async def run() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "Не задан TELEGRAM_BOT_TOKEN. Создай бота через @BotFather и добавь токен в .env."
        )
    webapp_url = get_webapp_url()
    bot = Bot(token=token)
    dispatcher = Dispatcher()
    dispatcher.include_router(router)
    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Начать работу"),
                BotCommand(command="schedule", description="Открыть расписание"),
            ]
        )
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="Расписание", web_app=WebAppInfo(url=webapp_url))
        )
        await dispatcher.start_polling(bot, webapp_url=webapp_url)
    finally:
        await bot.session.close()


def main() -> None:
    try:
        asyncio.run(run())
    except Exception as error:
        message = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        print("Ошибка запуска бота: " + message, file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
