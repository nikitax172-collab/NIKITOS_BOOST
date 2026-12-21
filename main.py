import asyncio
import logging
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton
)
from dotenv import load_dotenv

from db import Database

load_dotenv()
logging.basicConfig(level=logging.INFO)

TOKEN = os.getenv("BOT_TOKEN", "").strip()
CHANNEL_ID = os.getenv("CHANNEL_ID", "@Nikitos_Design").strip()
CHANNEL_URL = os.getenv("CHANNEL_URL", "https://t.me/Nikitos_Design").strip()
ADMIN_IDS = {
    int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
}
TIMEZONE = ZoneInfo(os.getenv("TIMEZONE", "Europe/Moscow"))

if not TOKEN:
    raise RuntimeError("Укажи BOT_TOKEN в файле .env")
if not ADMIN_IDS:
    logging.warning("ADMIN_IDS не задан: административные команды будут недоступны.")

bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
db = Database(os.getenv("DATABASE_PATH", "nikitos_boost.db"))


class PublishFlow(StatesGroup):
    waiting_post = State()


class ScheduleFlow(StatesGroup):
    waiting_datetime = State()
    waiting_post = State()


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def main_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📢 Открыть канал"), KeyboardButton(text="ℹ️ Помощь")],
            [KeyboardButton(text="🛠 Админ-панель")],
        ],
        resize_keyboard=True
    )


def admin_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📨 Опубликовать пост", callback_data="admin:publish")],
        [InlineKeyboardButton(text="🕒 Запланировать пост", callback_data="admin:schedule")],
        [InlineKeyboardButton(text="📊 Статистика канала", callback_data="admin:stats")],
        [InlineKeyboardButton(text="📋 Запланированные посты", callback_data="admin:queue")],
    ])


@dp.message(CommandStart())
async def start(message: Message):
    await db.add_user(message.from_user.id, message.from_user.username or "")
    payload = (message.text or "").partition(" ")[2].strip()
    if payload.startswith("ref_") and payload[4:].isdigit():
        await db.add_referral(int(payload[4:]), message.from_user.id)

    text = (
        "🚀 <b>Добро пожаловать в NIKITOS BOOST!</b>\n\n"
        "Здесь будут новости, обновления и полезные материалы проекта.\n"
        "Подписывайся на канал, чтобы ничего не пропустить."
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔥 Перейти в канал", url=CHANNEL_URL)]
    ])
    await message.answer(text, reply_markup=main_menu())
    await message.answer("Твой быстрый доступ:", reply_markup=kb)


@dp.message(Command("help"))
@dp.message(F.text == "ℹ️ Помощь")
async def help_cmd(message: Message):
    await message.answer(
        "🤖 <b>NIKITOS BOOST</b>\n\n"
        "• /start — главное меню\n"
        "• /help — помощь\n"
        "• /panel — панель администратора (только для владельца)\n\n"
        "Для связи с администратором используй канал."
    )


@dp.message(Command("panel"))
@dp.message(F.text == "🛠 Админ-панель")
async def panel(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Эта панель доступна только администратору.")
        return
    await message.answer("🛠 <b>NIKITOS BOOST · Панель управления</b>", reply_markup=admin_menu())


@dp.callback_query(F.data == "admin:publish")
async def publish_start(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    await state.set_state(PublishFlow.waiting_post)
    await call.message.answer(
        "Отправь пост одним сообщением. Поддерживаются текст и фото с подписью.\n"
        "Для отмены напиши /cancel."
    )
    await call.answer()


@dp.message(PublishFlow.waiting_post)
async def publish_receive(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if message.text == "/cancel":
        await state.clear()
        await message.answer("Публикация отменена.")
        return
    try:
        if message.photo:
            sent = await bot.send_photo(
                CHANNEL_ID, message.photo[-1].file_id,
                caption=message.caption or None,
                reply_markup=channel_post_keyboard()
            )
        elif message.text:
            sent = await bot.send_message(
                CHANNEL_ID, message.text,
                reply_markup=channel_post_keyboard(),
                disable_web_page_preview=False
            )
        else:
            await message.answer("Пока поддерживаются текстовые посты и фото с подписью.")
            return
        await db.log_post(message.from_user.id, sent.message_id, "published")
        await message.answer("✅ Пост опубликован в канале.")
    except Exception as e:
        logging.exception("Publish failed")
        await message.answer(f"❌ Не удалось опубликовать пост: <code>{str(e)[:300]}</code>")
    finally:
        await state.clear()


def channel_post_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📲 Наш канал", url=CHANNEL_URL)]
    ])


@dp.callback_query(F.data == "admin:schedule")
async def schedule_start(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    await state.set_state(ScheduleFlow.waiting_datetime)
    await call.message.answer(
        "Введи дату и время публикации в формате:\n"
        "<code>2026-12-25 18:30</code>\n"
        f"Часовой пояс: <b>{os.getenv('TIMEZONE', 'Europe/Moscow')}</b>\n"
        "Для отмены: /cancel"
    )
    await call.answer()


@dp.message(ScheduleFlow.waiting_datetime)
async def schedule_datetime(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if message.text == "/cancel":
        await state.clear()
        await message.answer("Планирование отменено.")
        return
    try:
        run_at = datetime.strptime(message.text.strip(), "%Y-%m-%d %H:%M").replace(tzinfo=TIMEZONE)
        if run_at <= datetime.now(TIMEZONE):
            raise ValueError("Укажи время в будущем.")
        await state.update_data(run_at=run_at.isoformat())
        await state.set_state(ScheduleFlow.waiting_post)
        await message.answer("Теперь отправь текст будущего поста.")
    except ValueError as e:
        await message.answer(f"Не понял дату: {e}\nФормат: <code>ГГГГ-ММ-ДД ЧЧ:ММ</code>")


@dp.message(ScheduleFlow.waiting_post)
async def schedule_post(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if message.text == "/cancel":
        await state.clear()
        await message.answer("Планирование отменено.")
        return
    if not message.text:
        await message.answer("Для отложенной публикации пока нужен текстовый пост.")
        return
    data = await state.get_data()
    post_id = await db.add_scheduled(message.from_user.id, data["run_at"], message.text)
    await state.clear()
    local_time = datetime.fromisoformat(data["run_at"]).strftime("%d.%m.%Y в %H:%M")
    await message.answer(f"🕒 Пост поставлен в очередь на {local_time}. ID: <code>{post_id}</code>")


@dp.callback_query(F.data == "admin:stats")
async def stats(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    try:
        count = await bot.get_chat_member_count(CHANNEL_ID)
    except Exception as e:
        count = f"недоступно ({str(e)[:100]})"
    users, referrals, posts = await db.get_stats()
    await call.message.answer(
        "📊 <b>Статистика NIKITOS BOOST</b>\n\n"
        f"👥 Подписчики канала: <b>{count}</b>\n"
        f"🤖 Пользователи бота: <b>{users}</b>\n"
        f"🔗 Приглашённые: <b>{referrals}</b>\n"
        f"📨 Опубликовано через бота: <b>{posts}</b>"
    )
    await call.answer()


@dp.callback_query(F.data == "admin:queue")
async def queue(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    items = await db.list_scheduled()
    if not items:
        text = "📋 Очередь пуста."
    else:
        text = "📋 <b>Запланированные посты</b>\n\n" + "\n\n".join(
            f"#{row['id']} · {datetime.fromisoformat(row['run_at']).strftime('%d.%m.%Y %H:%M')}\n"
            f"{row['body'][:180]}"
            for row in items
        )
    await call.message.answer(text)
    await call.answer()


@dp.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Текущее действие отменено.")


async def scheduler_loop():
    while True:
        try:
            due = await db.get_due_scheduled(datetime.now(TIMEZONE).isoformat())
            for item in due:
                try:
                    await bot.send_message(
                        CHANNEL_ID, item["body"],
                        reply_markup=channel_post_keyboard()
                    )
                    await db.mark_scheduled(item["id"], "published")
                except Exception:
                    logging.exception("Scheduled post failed: %s", item["id"])
                    await db.mark_scheduled(item["id"], "failed")
        except Exception:
            logging.exception("Scheduler loop failed")
        await asyncio.sleep(15)


async def main():
    await db.init()
    asyncio.create_task(scheduler_loop())
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
