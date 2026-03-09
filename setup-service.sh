#!/bin/bash

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Создание systemd сервиса для бота
# Запуск на VPS: sudo bash /opt/debitorka/setup-service.sh
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

set -e

echo "🔧 Создание systemd сервиса для debitorka-bot..."

# Создать сервис файл
sudo tee /etc/systemd/system/debitorka-bot.service > /dev/null << 'EOF'
[Unit]
Description=Enter Group Debitor Control Bot
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/debitorka
Environment="PATH=/opt/debitorka/venv/bin"
ExecStart=/opt/debitorka/venv/bin/python bot.py
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

echo "✅ Создан /etc/systemd/system/debitorka-bot.service"

# Создать конфиг nginx
echo "🌐 Создание конфига nginx..."

sudo tee /etc/nginx/sites-available/debitorka > /dev/null << 'EOF'
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Nginx конфиг для Enter Group Дебиторка
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

server {
    listen 80;
    server_name _;

    # Редирект на HTTPS
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name _;

    # ВАЖНО: замени на свои сертификаты!
    # Для самоподписного сертификата:
    # openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
    #   -keyout /etc/ssl/private/debitorka.key \
    #   -out /etc/ssl/certs/debitorka.crt

    ssl_certificate /etc/ssl/certs/debitorka.crt;
    ssl_certificate_key /etc/ssl/private/debitorka.key;

    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;
    ssl_prefer_server_ciphers on;

    # Статические файлы (index.html)
    location /debitorka/ {
        root /var/www/html;
        try_files $uri $uri/ =404;
        expires 1h;
        add_header Cache-Control "public, max-age=3600";
    }

    # API бота (если нужно в будущем)
    location /api/ {
        return 404;
    }

    # Логирование
    access_log /var/log/nginx/debitorka-access.log;
    error_log /var/log/nginx/debitorka-error.log;
}
EOF

echo "✅ Создан /etc/nginx/sites-available/debitorka"

# Активировать nginx конфиг
if [ ! -L /etc/nginx/sites-enabled/debitorka ]; then
    sudo ln -s /etc/nginx/sites-available/debitorka /etc/nginx/sites-enabled/debitorka
    echo "✅ Активирован /etc/nginx/sites-enabled/debitorka"
fi

# Проверить синтаксис nginx
echo "🔍 Проверка nginx конфига..."
sudo nginx -t

# Перезагрузить systemd
echo "🔄 Перезагрузка systemd..."
sudo systemctl daemon-reload

# Перезагрузить nginx
echo "🔄 Перезагрузка nginx..."
sudo systemctl restart nginx

# Включить автозапуск
sudo systemctl enable debitorka-bot
sudo systemctl enable nginx

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ СЕРВИС ГОТОВ!"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "🚀 Запуск бота:"
echo "   sudo systemctl start debitorka-bot"
echo ""
echo "📊 Просмотр статуса:"
echo "   sudo systemctl status debitorka-bot"
echo ""
echo "📋 Логи в реальном времени:"
echo "   sudo journalctl -u debitorka-bot -f"
echo ""
echo "🛑 Остановка:"
echo "   sudo systemctl stop debitorka-bot"
echo ""
