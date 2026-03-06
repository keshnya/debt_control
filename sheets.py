"""
Google Sheets клиент для Enter Group Дебиторка
Использует gspread + google-auth

Установка:
    pip install gspread google-auth

Настройка:
    1. Google Cloud Console → создать проект
    2. Включить Google Sheets API и Google Drive API
    3. Создать Service Account → скачать credentials.json
    4. Открыть вашу таблицу → поделиться с email из credentials.json
"""

import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime
from typing import Optional


SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

# Имена листов в таблице
SHEET_PAYMENTS  = "Платежи"
SHEET_PARTNERS  = "Партнёры"
SHEET_USERS     = "Пользователи"
SHEET_LOG       = "Лог"


class SheetsClient:
    def __init__(self, sheet_id: str, creds_file: str = "credentials.json"):
        self.sheet_id = sheet_id
        creds = Credentials.from_service_account_file(creds_file, scopes=SCOPES)
        gc = gspread.authorize(creds)
        self.spreadsheet = gc.open_by_key(sheet_id)

    def _sheet(self, name: str):
        return self.spreadsheet.worksheet(name)

    # ──────────────────────────────────────
    # ПЛАТЕЖИ
    # ──────────────────────────────────────

    async def get_payments(self) -> list[dict]:
        """Возвращает все платежи из листа"""
        ws = self._sheet(SHEET_PAYMENTS)
        rows = ws.get_all_records()
        return rows

    async def get_payment_by_row(self, row_num: int) -> dict:
        ws = self._sheet(SHEET_PAYMENTS)
        row = ws.row_values(row_num)
        headers = ws.row_values(1)
        return dict(zip(headers, row))

    async def mark_paid(self, row_num: int, confirmed_by: str) -> dict:
        """Отмечает платёж как оплаченный"""
        ws = self._sheet(SHEET_PAYMENTS)
        payment = await self.get_payment_by_row(row_num)

        # Колонки (1-based):
        # 1=ID, 2=ID партнёра, 3=Название, 4=Тип, 5=Описание, 6=Сумма,
        # 7=День платежа, 8=Дата дедлайна, 9=Напомнить за, 10=Статус,
        # 11=Дата оплаты, 12=Кто подтвердил, 13=Отложено до, 14=Менеджер ChatID

        ws.update_cell(row_num, 10, "Оплачено")
        ws.update_cell(row_num, 11, datetime.now().strftime("%Y-%m-%d"))
        ws.update_cell(row_num, 12, confirmed_by)

        # Для регулярных — создаём следующую запись
        pay_type = payment.get("Тип платежа", "")
        if pay_type == "Регулярный":
            await self._create_next_regular(payment)

        await self._log(
            payment.get("ID", ""),
            f"Оплачено ({confirmed_by})",
            "Оплата подтверждена"
        )

        return payment

    async def snooze_payment(self, row_num: int, until_date: str):
        """Откладывает напоминание до указанной даты"""
        ws = self._sheet(SHEET_PAYMENTS)
        ws.update_cell(row_num, 10, "Отложено")
        ws.update_cell(row_num, 13, until_date)

    async def update_status(self, row_num: int, status: str):
        ws = self._sheet(SHEET_PAYMENTS)
        ws.update_cell(row_num, 10, status)

    async def add_payment(self, data: dict) -> int:
        """Добавляет новый платёж"""
        ws = self._sheet(SHEET_PAYMENTS)
        # Генерируем ID
        all_rows = ws.get_all_values()
        new_id = len(all_rows)  # rows count as ID

        row = [
            new_id,
            data.get("partner_id", ""),
            data.get("partner", ""),
            data.get("type", ""),
            data.get("service", ""),
            data.get("amount", 0),
            data.get("pay_day", ""),
            data.get("deadline", ""),
            data.get("remind_days", 3),
            "Ожидается",
            "",  # paid date
            "",  # confirmed by
            "",  # snoozed until
            data.get("manager_chat_id", ""),
        ]
        ws.append_row(row)
        return new_id

    async def _create_next_regular(self, payment: dict):
        """Создаёт следующий месячный платёж для регулярного"""
        from calendar import monthrange

        deadline_str = payment.get("Дата дедлайна", "")
        if not deadline_str:
            return

        try:
            deadline = datetime.strptime(deadline_str, "%Y-%m-%d")
        except ValueError:
            return

        # Следующий месяц
        month = deadline.month + 1
        year  = deadline.year
        if month > 12:
            month = 1
            year += 1

        day = int(payment.get("День платежа", deadline.day) or deadline.day)
        max_day = monthrange(year, month)[1]
        day = min(day, max_day)

        next_date = datetime(year, month, day).strftime("%Y-%m-%d")

        ws = self._sheet(SHEET_PAYMENTS)
        all_rows = ws.get_all_values()
        new_id = len(all_rows)

        row = [
            new_id,
            payment.get("ID партнёра", ""),
            payment.get("Название партнёра", ""),
            payment.get("Тип платежа", ""),
            payment.get("Описание", ""),
            payment.get("Сумма", 0),
            payment.get("День платежа", ""),
            next_date,
            payment.get("Напомнить за", 3),
            "Ожидается",
            "", "", "",
            payment.get("Менеджер ChatID", ""),
        ]
        ws.append_row(row)

    # ──────────────────────────────────────
    # ПАРТНЁРЫ
    # ──────────────────────────────────────

    async def get_partners(self) -> list[dict]:
        ws = self._sheet(SHEET_PARTNERS)
        return ws.get_all_records()

    async def add_partner(self, data: dict) -> int:
        ws = self._sheet(SHEET_PARTNERS)
        all_rows = ws.get_all_values()
        new_id = len(all_rows)

        row = [
            new_id,
            data.get("name", ""),
            data.get("contact", ""),
            data.get("phone", ""),
            data.get("type", ""),
            data.get("manager", ""),
            "Активный",
            data.get("comment", ""),
        ]
        ws.append_row(row)
        return new_id

    # ──────────────────────────────────────
    # ПОЛЬЗОВАТЕЛИ
    # ──────────────────────────────────────

    async def get_users(self) -> list[dict]:
        ws = self._sheet(SHEET_USERS)
        return ws.get_all_records()

    async def get_manager_chat_id(self, manager_name: str) -> Optional[int]:
        users = await self.get_users()
        for u in users:
            if u.get("Имя") == manager_name and u.get("Активен") == "Да":
                try:
                    return int(u.get("Telegram Chat ID", 0))
                except (ValueError, TypeError):
                    return None
        return None

    # ──────────────────────────────────────
    # ЛОГ
    # ──────────────────────────────────────

    async def _log(self, payment_id, recipient: str, message: str, status: str = "✅"):
        try:
            ws = self._sheet(SHEET_LOG)
            ws.append_row([
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                payment_id,
                recipient,
                message,
                status,
            ])
        except Exception:
            pass  # лог не должен ломать основную логику


# ──────────────────────────────────────────────────────────
# СТРУКТУРА GOOGLE ТАБЛИЦЫ
# ──────────────────────────────────────────────────────────
"""
Создайте Google Таблицу со следующими листами и заголовками:

=== Лист "Платежи" ===
Колонка A: ID
Колонка B: ID партнёра
Колонка C: Название партнёра
Колонка D: Тип платежа        (Регулярный / Окончание услуги / Разовый счёт)
Колонка E: Описание
Колонка F: Сумма (UZS)
Колонка G: День платежа       (5, 10, 15...)
Колонка H: Дата дедлайна      (YYYY-MM-DD)
Колонка I: Напомнить за (дн)  (1-7)
Колонка J: Статус             (Ожидается / Оплачено / Просрочено / Отложено)
Колонка K: Дата оплаты
Колонка L: Кто подтвердил
Колонка M: Отложено до        (YYYY-MM-DD)
Колонка N: Менеджер ChatID    (Telegram chat_id менеджера)

=== Лист "Партнёры" ===
Колонка A: ID
Колонка B: Название компании
Колонка C: Контактное лицо
Колонка D: Телефон
Колонка E: Тип               (Регулярный / Сервисный / Разовый)
Колонка F: Менеджер
Колонка G: Статус            (Активный / Приостановлен / Архив)
Колонка H: Комментарий

=== Лист "Пользователи" ===
Колонка A: Имя
Колонка B: Роль              (Администратор / Менеджер / Бухгалтерия)
Колонка C: Telegram Chat ID
Колонка D: Активен           (Да / Нет)

=== Лист "Лог" ===
Колонка A: Дата и время
Колонка B: ID платежа
Колонка C: Получатель
Колонка D: Сообщение
Колонка E: Статус
"""
