"""
Enter Group — Дебиторка Bot
Telegram Bot на aiogram 3
Запуск: python bot.py
"""

import asyncio
import logging
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, F
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
    MenuButtonWebApp,
)
from aiogram.filters import Command
from aiogram.fsm.storage.memory import MemoryStorage

from db import Database, LogRepository, PaymentsRepository, get_dsn_from_env

# ============================================================
# КОНФИГУРАЦИЯ — загружается из .env файла
# ============================================================
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
WEBAPP_URL = os.getenv("WEBAPP_URL")

# Chat ID по ролям
ADMIN_CHAT_IDS = list(map(int, os.getenv("ADMIN_CHAT_IDS", "").split(",")))
MANAGER_CHAT_IDS = list(map(int, os.getenv("MANAGER_CHAT_IDS", "").split(",")))
ACCOUNTANT_CHAT_IDS = list(map(int, os.getenv("ACCOUNTANT_CHAT_IDS", "").split(",")))

POSTGRES_DSN = get_dsn_from_env()

# Проверка конфигурации
if not BOT_TOKEN or BOT_TOKEN == "ВСТАВЬТЕ_ТОКЕН":
    raise ValueError("❌ BOT_TOKEN не установлен в .env файле!")
# ============================================================

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

database = Database(POSTGRES_DSN)
log_repo = LogRepository(database)
payments_repo = PaymentsRepository(database, log_repo=log_repo)


# ──────────────────────────────────────────────
# KEYBOARDS
# ──────────────────────────────────────────────

def kb_open_app() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="📊 Открыть дашборд",
            web_app=WebAppInfo(url=WEBAPP_URL)
        )
    ]])


def kb_payment_actions(payment_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Оплачено",     callback_data=f"paid:{payment_id}"),
            InlineKeyboardButton(text="⏰ Напомнить...", callback_data=f"snooze_menu:{payment_id}"),
        ],
        [
            InlineKeyboardButton(text="📋 Открыть приложение", web_app=WebAppInfo(url=WEBAPP_URL)),
        ]
    ])


def kb_snooze(payment_id: int) -> InlineKeyboardMarkup:
    days = [1, 2, 3, 5, 7]
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{d} дн.", callback_data=f"snooze:{payment_id}:{d}") for d in days],
        [InlineKeyboardButton(text="← Назад", callback_data=f"back:{payment_id}")]
    ])


# ──────────────────────────────────────────────
# КОМАНДЫ
# ──────────────────────────────────────────────

@dp.message(Command("start"))
async def cmd_start(message: Message):
    chat_id = message.chat.id
    role = get_role(chat_id)

    role_emoji = {"admin": "👑", "manager": "📊", "accountant": "🧾"}.get(role, "👤")
    role_name  = {"admin": "Администратор", "manager": "Менеджер", "accountant": "Бухгалтерия"}.get(role, "Читатель")

    text = (
        f"👋 Привет, <b>{message.from_user.first_name}</b>!\n\n"
        f"Это бот контроля дебиторской задолженности <b>Enter Group</b>.\n\n"
        f"Ваша роль: {role_emoji} <b>{role_name}</b>\n\n"
        f"Нажмите кнопку ниже чтобы открыть дашборд:"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=kb_open_app())

    # Устанавливаем кнопку меню для быстрого открытия
    await bot.set_chat_menu_button(
        chat_id=chat_id,
        menu_button=MenuButtonWebApp(text="📊 Дашборд", web_app=WebAppInfo(url=WEBAPP_URL))
    )


@dp.message(Command("status"))
async def cmd_status(message: Message):
    """Сводка по всем платежам"""
    try:
        data = await payments_repo.get_payments()
        overdue = [p for p in data if p["status"] == "Просрочено"]
        pending = [p for p in data if p["status"] == "Ожидается"]
        paid    = [p for p in data if p["status"] == "Оплачено"]

        total_overdue = sum(p.get("amount", 0) for p in overdue)
        total_pending = sum(p.get("amount", 0) for p in pending)

        text = (
            "📊 <b>Сводка на сегодня</b>\n\n"
            f"🔴 Просрочено:   <b>{len(overdue)}</b> платежей  ({total_overdue:,.0f} UZS)\n"
            f"⏰ Ожидается:    <b>{len(pending)}</b> платежей  ({total_pending:,.0f} UZS)\n"
            f"✅ Оплачено:     <b>{len(paid)}</b> платежей\n\n"
            f"🗓 Обновлено: {datetime.now().strftime('%d.%m.%Y %H:%M')}"
        )
    except Exception as e:
        log.error(f"DB error: {e}")
        text = "⚠️ Не удалось загрузить данные из базы данных."

    await message.answer(text, parse_mode="HTML", reply_markup=kb_open_app())


@dp.message(Command("overdue"))
async def cmd_overdue(message: Message):
    """Список просроченных платежей"""
    try:
        data = await payments_repo.get_payments()
        overdue = [p for p in data if p["status"] == "Просрочено"]

        if not overdue:
            await message.answer("✅ Просроченных платежей нет!")
            return

        text = f"🔴 <b>Просрочено ({len(overdue)})</b>\n\n"
        for p in overdue[:10]:  # max 10
            text += (
                f"• <b>{p['partner']}</b>\n"
                f"  {p['service']} — {p['amount']:,.0f} UZS\n"
                f"  Дедлайн: {p['deadline']}\n\n"
            )
    except Exception as e:
        text = "⚠️ Ошибка загрузки данных."

    await message.answer(text, parse_mode="HTML", reply_markup=kb_open_app())


@dp.message(Command("app"))
async def cmd_app(message: Message):
    await message.answer(
        "📱 Откройте приложение:",
        reply_markup=kb_open_app()
    )


# ──────────────────────────────────────────────
# CALLBACKS (кнопки в уведомлениях)
# ──────────────────────────────────────────────

@dp.callback_query(F.data.startswith("paid:"))
async def cb_paid(call: CallbackQuery):
    _, payment_id_str = call.data.split(":")
    payment_id = int(payment_id_str)
    chat_id = call.message.chat.id

    # Проверка прав
    if not can_confirm(chat_id):
        await call.answer("❌ Нет прав для подтверждения оплаты", show_alert=True)
        return

    try:
        payment = await payments_repo.mark_paid(payment_id, call.from_user.full_name)
        await call.message.edit_text(
            call.message.text + f"\n\n✅ <b>Оплачено</b> — подтвердил {call.from_user.first_name}",
            parse_mode="HTML"
        )
        await call.answer("✅ Оплата подтверждена!")

        # Уведомить бухгалтерию
        await notify_accountants(payment)

    except Exception as e:
        log.error(f"Error marking paid: {e}")
        await call.answer("⚠️ Ошибка обновления", show_alert=True)


@dp.callback_query(F.data.startswith("snooze_menu:"))
async def cb_snooze_menu(call: CallbackQuery):
    _, payment_id_str = call.data.split(":")
    payment_id = int(payment_id_str)
    await call.message.edit_reply_markup(reply_markup=kb_snooze(payment_id))
    await call.answer()


@dp.callback_query(F.data.startswith("snooze:"))
async def cb_snooze(call: CallbackQuery):
    _, payment_id_str, days_str = call.data.split(":")
    payment_id = int(payment_id_str)
    days = int(days_str)

    try:
        remind_date_date = (datetime.now() + timedelta(days=days)).date()
        remind_date_str = remind_date_date.strftime("%Y-%m-%d")
        await payments_repo.snooze_payment(payment_id, remind_date_date)
        await call.message.edit_text(
            call.message.text + f"\n\n⏰ <b>Отложено на {days} дн.</b> — напомним {remind_date_str}",
            parse_mode="HTML"
        )
        await call.answer(f"⏰ Напомним через {days} дн.")
    except Exception as e:
        await call.answer("⚠️ Ошибка", show_alert=True)


@dp.callback_query(F.data.startswith("back:"))
async def cb_back(call: CallbackQuery):
    _, payment_id_str = call.data.split(":")
    payment_id = int(payment_id_str)
    await call.message.edit_reply_markup(
        reply_markup=kb_payment_actions(payment_id)
    )
    await call.answer()


# ──────────────────────────────────────────────
# УВЕДОМЛЕНИЯ (вызываются из check_deadlines)
# ──────────────────────────────────────────────

async def send_payment_reminder(payment: dict):
    """Отправляет напоминание об оплате менеджеру и администраторам"""
    days_left = payment.get("days_left", 0)

    if days_left < 0:
        urgency = f"🔴 ПРОСРОЧЕНО на {abs(days_left)} дн."
    elif days_left == 0:
        urgency = "🔴 Срок истекает СЕГОДНЯ!"
    elif days_left <= 3:
        urgency = f"🟡 До оплаты <b>{days_left} дн.</b>"
    else:
        urgency = f"⏰ До оплаты <b>{days_left} дн.</b>"

    text = (
        f"📌 <b>Напоминание об оплате</b>\n\n"
        f"🏢 <b>Партнёр:</b> {payment['partner']}\n"
        f"📋 <b>Услуга:</b> {payment['service']}\n"
        f"💰 <b>Сумма:</b> {payment['amount']:,.0f} UZS\n"
        f"📅 <b>Дедлайн:</b> {payment['deadline']}\n"
        f"{urgency}"
    )

    kb = kb_payment_actions(payment.get("id", 0))

    # Менеджер
    manager_id = payment.get("manager_chat_id")
    if manager_id:
        try:
            await bot.send_message(manager_id, text, parse_mode="HTML", reply_markup=kb)
        except Exception as e:
            log.error(f"Can't send to manager {manager_id}: {e}")

    # Администраторы — получают всё
    for admin_id in ADMIN_CHAT_IDS:
        if admin_id != manager_id:
            try:
                await bot.send_message(admin_id, text, parse_mode="HTML", reply_markup=kb)
            except Exception as e:
                log.error(f"Can't send to admin {admin_id}: {e}")


async def notify_accountants(payment: dict):
    """Уведомляет бухгалтерию о необходимости выставить счёт-фактуру"""
    text = (
        f"🧾 <b>Выставить счёт-фактуру</b>\n\n"
        f"🏢 <b>Контрагент:</b> {payment.get('partner', '—')}\n"
        f"💰 <b>Сумма:</b> {payment.get('amount', 0):,.0f} UZS\n"
        f"📋 <b>Основание:</b> {payment.get('service', '—')}\n"
        f"👤 <b>Менеджер:</b> {payment.get('manager_name', '—')}\n"
        f"📅 <b>Дата:</b> {datetime.now().strftime('%d.%m.%Y')}"
    )

    for acc_id in ACCOUNTANT_CHAT_IDS:
        try:
            await bot.send_message(acc_id, text, parse_mode="HTML")
        except Exception as e:
            log.error(f"Can't notify accountant {acc_id}: {e}")

    # Администраторы тоже видят
    for admin_id in ADMIN_CHAT_IDS:
        try:
            await bot.send_message(admin_id, text, parse_mode="HTML")
        except Exception as e:
            log.error(f"Can't notify admin {admin_id}: {e}")


# ──────────────────────────────────────────────
# ЕЖЕДНЕВНАЯ ПРОВЕРКА (запускать через cron или scheduler)
# ──────────────────────────────────────────────

async def check_deadlines():
    """
    Запускать каждый день в 9:00
    Через cron: 0 9 * * * cd /path/to/bot && python -c "
        import asyncio
        from bot import check_deadlines
        asyncio.run(check_deadlines())
    "
    Или через APScheduler (см. ниже)
    """
    log.info("🔍 Проверяем дедлайны...")
    today = datetime.now().date()

    try:
        await database.connect()
        payments_data = await payments_repo.get_payments()
    except Exception as e:
        log.error(f"DB read error: {e}")
        return

    for payment in payments_data:
        status = payment.get("status", "")
        if status in ("Оплачено",):
            continue

        # Вычисляем дни до дедлайна
        deadline_str = payment.get("deadline", "")
        if not deadline_str:
            continue

        try:
            deadline = datetime.strptime(deadline_str, "%Y-%m-%d").date()
        except ValueError:
            continue

        days_left = (deadline - today).days
        remind_days = int(payment.get("remind_days", 3))

        # Проверяем "отложено до"
        snoozed_until = payment.get("snoozed_until", "")
        if snoozed_until:
            try:
                snooze_date = datetime.strptime(snoozed_until, "%Y-%m-%d").date()
                if today < snooze_date:
                    continue  # ещё не время напоминать
            except ValueError:
                pass

        payment["days_left"] = days_left

        if days_left <= remind_days:
            # Обновляем статус если просрочено
            if days_left < 0 and status != "Просрочено":
                await payments_repo.update_status(payment["id"], "Просрочено")
                payment["status"] = "Просрочено"

            await send_payment_reminder(payment)
            log.info(f"Sent reminder: {payment['partner']} — {days_left} days left")


# ──────────────────────────────────────────────
# HELPERS
# ──────────────────────────────────────────────

def get_role(chat_id: int) -> str:
    if chat_id in ADMIN_CHAT_IDS:
        return "admin"
    if chat_id in MANAGER_CHAT_IDS:
        return "manager"
    if chat_id in ACCOUNTANT_CHAT_IDS:
        return "accountant"
    return "reader"


def can_confirm(chat_id: int) -> bool:
    return get_role(chat_id) in ("admin", "manager")


# ──────────────────────────────────────────────
# ЗАПУСК
# ──────────────────────────────────────────────

async def main():
    log.info("🤖 Бот запускается...")

    # Опционально: запуск планировщика вместе с ботом
    # from apscheduler.schedulers.asyncio import AsyncIOScheduler
    # scheduler = AsyncIOScheduler(timezone="Asia/Tashkent")
    # scheduler.add_job(check_deadlines, "cron", hour=9, minute=0)
    # scheduler.start()

    await database.connect()
    try:
        await dp.start_polling(bot)
    finally:
        await database.close()


if __name__ == "__main__":
    asyncio.run(main())
