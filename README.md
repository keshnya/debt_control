# Enter Group — Контроль дебиторки
## Telegram Mini App + Bot

---

## Файлы проекта

```
/
├── index.html      ← Telegram Mini App (фронтенд)
├── bot.py          ← Telegram бот (aiogram 3)
├── sheets.py       ← Клиент Google Sheets
├── credentials.json← Ключи Google (скачать отдельно)
└── README.md
```

---

## Шаг 1 — Создать Telegram бота

1. Открыть **@BotFather** в Telegram
2. Отправить `/newbot`
3. Придумать имя: `Enter Group Debtor Bot`
4. Придумать username: `entergroup_debtor_bot`
5. Скопировать TOKEN
6. Вставить в `bot.py`:
   ```python
   BOT_TOKEN = "1234567890:ABCdef..."
   ```

---

## Шаг 2 — Google Sheets

### 2а. Создать таблицу
1. Открыть [sheets.google.com](https://sheets.google.com)
2. Создать новую таблицу "Enter Group — Дебиторка"
3. Скопировать ID из URL:
   ```
   https://docs.google.com/spreadsheets/d/[ЭТО_ID]/edit
   ```
4. Вставить в `bot.py`: `SHEET_ID = "ЭТО_ID"`

### 2б. Создать листы со структурой из `sheets.py`
Создать 4 листа: **Платежи**, **Партнёры**, **Пользователи**, **Лог**

### 2в. Google Service Account
1. Открыть [console.cloud.google.com](https://console.cloud.google.com)
2. Создать проект (или использовать существующий)
3. Включить APIs: `Google Sheets API` + `Google Drive API`
4. IAM → Service Accounts → Create Service Account
5. Скачать JSON ключ → переименовать в `credentials.json`
6. Скопировать email из файла
7. В Google Таблице → Поделиться → вставить этот email → Редактор

---

## Шаг 3 — Хостинг index.html

Файл `index.html` должен быть доступен по HTTPS (Telegram требует HTTPS).

### Вариант А — GitHub Pages (бесплатно, быстро)
```bash
# Репозиторий уже на GitHub: https://github.com/keshnya/debt_control
# Settings → Pages → Source: Deploy from a branch → main → / (root)
# URL: https://keshnya.github.io/debt_control/
# WEBAPP_URL: https://keshnya.github.io/debt_control/index.html
```

### Вариант Б — Ваш VPS (Hetzner)
```bash
# Скопировать index.html в папку nginx
cp index.html /var/www/html/debitorka/
# Настроить nginx + SSL (certbot)
```

### Вариант В — Netlify (drag & drop)
1. [netlify.com](https://netlify.com) → Drop file
2. Перетащить `index.html`
3. Получить URL вида `https://random.netlify.app`

После деплоя вставить URL в `bot.py`:
```python
WEBAPP_URL = "https://ВАШ_URL/index.html"
```

---

## Шаг 4 — Установка зависимостей

```bash
pip install aiogram==3.4.1 gspread google-auth
```

---

## Шаг 5 — Узнать Chat ID пользователей

Каждый пользователь системы должен:
1. Написать боту `/start`
2. Узнать свой chat_id через **@userinfobot**

Внести chat_id в:
- `bot.py` → `ADMIN_CHAT_IDS`, `MANAGER_CHAT_IDS`, `ACCOUNTANT_CHAT_IDS`
- Лист "Пользователи" в таблице → колонка C

---

## Шаг 6 — Запуск

```bash
python bot.py
```

---

## Шаг 7 — Настройка ежедневных уведомлений

### Вариант А — Cron (на сервере)
```bash
crontab -e
# Добавить строку (каждый день в 9:00 Ташкент = 4:00 UTC):
0 4 * * * cd /path/to/project && python -c "import asyncio; from bot import check_deadlines; asyncio.run(check_deadlines())"
```

### Вариант Б — APScheduler (в боте)
Раскомментировать в `bot.py`:
```python
from apscheduler.schedulers.asyncio import AsyncIOScheduler
scheduler = AsyncIOScheduler(timezone="Asia/Tashkent")
scheduler.add_job(check_deadlines, "cron", hour=9, minute=0)
scheduler.start()
```
Установить: `pip install apscheduler`

---

## Тестирование

1. Запустить бота: `python bot.py`
2. Написать боту в Telegram: `/start`
3. Нажать кнопку "📊 Открыть дашборд"
4. Приложение откроется внутри Telegram

### Проверить уведомления вручную:
```bash
python -c "import asyncio; from bot import check_deadlines; asyncio.run(check_deadlines())"
```

---

## Роли

| Роль | Что видит | Что может |
|---|---|---|
| Администратор | Всё | Всё |
| Менеджер | Свои партнёры | Добавлять, редактировать, подтверждать |
| Бухгалтерия | Только сигналы счёт-фактур | Только просмотр |
