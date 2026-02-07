import asyncio
import json
import os
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import pytz
from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command
from aiogram.types import Message
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from dotenv import load_dotenv

# -------------------- ФАЙЛЫ --------------------

BIRTHDAYS_FILE = "birthdays.json"
CHAT_ID_FILE = "/data/chat_id.txt" if "AMVERA" in os.environ else "chat_id.txt"


# -------------------- НАСТРОЙКИ --------------------

@dataclass
class Settings:
    token: str
    timezone: str
    remind_days_1: int
    remind_days_2: int
    remind_hour: int
    remind_minute: int


def load_settings() -> Settings:
    load_dotenv()

    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Не найден BOT_TOKEN в .env")

    # Москва по умолчанию
    timezone = os.getenv("TIMEZONE", "Europe/Moscow").strip()

    # 2 напоминания: за 14 и за 3 дня (второе можно отключить, если поставить 0)
    remind_days_1 = int(os.getenv("REMIND_DAYS", "14"))
    remind_days_2 = int(os.getenv("REMIND_DAYS_2", "3"))

    # Время отправки (по TIMEZONE)
    remind_hour = int(os.getenv("REMIND_HOUR", "10"))
    remind_minute = int(os.getenv("REMIND_MINUTE", "0"))

    return Settings(
        token=token,
        timezone=timezone,
        remind_days_1=remind_days_1,
        remind_days_2=remind_days_2,
        remind_hour=remind_hour,
        remind_minute=remind_minute,
    )


# -------------------- ДАННЫЕ --------------------

def load_birthdays() -> list[dict]:
    if not os.path.exists(BIRTHDAYS_FILE):
        return []
    with open(BIRTHDAYS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_chat_id(chat_id: int) -> None:
    with open(CHAT_ID_FILE, "w", encoding="utf-8") as f:
        f.write(str(chat_id))


def load_chat_id() -> int | None:
    if not os.path.exists(CHAT_ID_FILE):
        return None
    try:
        return int(open(CHAT_ID_FILE, "r", encoding="utf-8").read().strip())
    except Exception:
        return None


def next_birthday(today: date, month: int, day: int) -> date:
    y = today.year
    candidate = date(y, month, day)
    if candidate < today:
        candidate = date(y + 1, month, day)
    return candidate


# -------------------- ЛОГИКА НАПОМИНАНИЙ --------------------

async def send_reminders(bot: Bot, settings: Settings) -> None:
    chat_id = load_chat_id()
    if not chat_id:
        # чат ещё не настроен командой /setup
        return

    tz = pytz.timezone(settings.timezone)
    today = datetime.now(tz).date()

    birthdays = load_birthdays()
    remind_list = [settings.remind_days_1, settings.remind_days_2]
    # убираем нули/дубли, сортируем (чтобы 14 пришло раньше 3 — чисто эстетика)
    remind_list = sorted({d for d in remind_list if isinstance(d, int) and d > 0}, reverse=True)

    for p in birthdays:
        name = p["name"]
        month = int(p["month"])
        day = int(p["day"])

        bday = next_birthday(today, month, day)

        for days_left in remind_list:
            remind_on = bday - timedelta(days=days_left)
            if remind_on == today:
                text = f"Наш брат *{name}* празднует др через {days_left} дней, пора скидывать на подарок"
                await bot.send_message(chat_id, text, parse_mode="Markdown")


# -------------------- БОТ --------------------

router = Router()


@router.message(Command("ping"))
async def ping(message: Message):
    await message.answer("pong ✅")


@router.message(Command("setup"))
async def setup(message: Message):
    save_chat_id(message.chat.id)
    await message.answer("Ок ✅ Я запомнил этот чат. Напоминания будут приходить сюда.")


@router.message(Command("check"))
async def check(message: Message):
    settings = load_settings()
    tz = pytz.timezone(settings.timezone)
    today = datetime.now(tz).date()

    birthdays = load_birthdays()
    remind_list = sorted({d for d in [settings.remind_days_1, settings.remind_days_2] if d > 0}, reverse=True)

    lines = []
    for p in birthdays:
        name = p["name"]
        bday = next_birthday(today, int(p["month"]), int(p["day"]))
        reminders = [bday - timedelta(days=d) for d in remind_list]
        rem_str = ", ".join([f"{d}д: {dt.strftime('%d.%m')}" for d, dt in zip(remind_list, reminders)])
        lines.append(f"• {name}: ДР {bday.strftime('%d.%m')}, напоминания: {rem_str}")

    if not lines:
        await message.answer("В birthdays.json пока пусто.")
    else:
        await message.answer("Ближайшие дни рождения:\n" + "\n".join(lines))


async def main():
    settings = load_settings()
    bot = Bot(token=settings.token)
    dp = Dispatcher()
    dp.include_router(router)

    tz = pytz.timezone(settings.timezone)
    scheduler = AsyncIOScheduler(timezone=tz)
    scheduler.add_job(
        send_reminders,
        "cron",
        hour=settings.remind_hour,
        minute=settings.remind_minute,
        args=[bot, settings],
    )
    scheduler.start()

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
