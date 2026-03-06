# Развёртывание на VPS

## 1. Подключение к VPS

```bash
ssh root@89.167.119.180
```

## 2. Установка Python и зависимостей

```bash
apt update && apt install -y python3.11 python3.11-venv python3-pip git
```

## 3. Клонирование и настройка

```bash
cd /opt
git clone https://github.com/keshnya/debt_control.git
cd debt_control
```

## 4. Виртуальное окружение

```bash
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## 5. Конфигурация

Создать файл `.env`:

```bash
cp .env.example .env
nano .env
```

Заполнить:
- `BOT_TOKEN` — токен @km_finance_bot
- `WEBAPP_URL` — https://keshnya.github.io/debt_control/index.html (или свой)
- `SHEET_ID` — ID Google-таблицы
- `ADMIN_CHAT_IDS` — ваш chat_id (1333127107)
- `MANAGER_CHAT_IDS`, `ACCOUNTANT_CHAT_IDS` — через запятую

Скопировать `credentials.json` на сервер (из Google Cloud Console):

```bash
# С локальной машины:
scp credentials.json root@89.167.119.180:/opt/debt_control/
```

## 6. Systemd-сервис

Создать `/etc/systemd/system/debt_control.service`:

```ini
[Unit]
Description=Debt Control Telegram Bot
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/debt_control
ExecStart=/opt/debt_control/venv/bin/python bot.py
Restart=always
RestartSec=10
Environment=PATH=/opt/debt_control/venv/bin

[Install]
WantedBy=multi-user.target
```

Запуск:

```bash
systemctl daemon-reload
systemctl enable debt_control
systemctl start debt_control
systemctl status debt_control
```

## 7. Cron для ежедневных уведомлений (9:00 Ташкент = 4:00 UTC)

```bash
crontab -e
```

Добавить:

```
0 4 * * * cd /opt/debt_control && /opt/debt_control/venv/bin/python -c "import asyncio; from bot import check_deadlines; asyncio.run(check_deadlines())"
```

## 8. Mini App (GitHub Pages)

1. В репозитории GitHub: Settings → Pages
2. Source: Deploy from a branch
3. Branch: main, folder: / (root)
4. URL: https://keshnya.github.io/debt_control/

Убедиться, что `index.html` в корне репозитория.

## Полезные команды

```bash
# Логи бота
journalctl -u debt_control -f

# Перезапуск
systemctl restart debt_control

# Обновление кода
cd /opt/debt_control && git pull && systemctl restart debt_control
```
