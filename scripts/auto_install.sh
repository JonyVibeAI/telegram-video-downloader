#!/usr/bin/env bash

# Полностью автоматический скрипт установки для HostVDS/Ubuntu
# Устанавливает все зависимости, настраивает бота и запускает его

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

info() { echo -e "${BLUE}[INFO]${NC} $1"; }
success() { echo -e "${GREEN}[SUCCESS]${NC} $1"; }
warning() { echo -e "${YELLOW}[WARNING]${NC} $1"; }
error() { echo -e "${RED}[ERROR]${NC} $1"; exit 1; }

echo -e "${BLUE}=== Автоматическая установка Telegram Video Downloader Bot ===${NC}"
echo

# Проверка root
if [[ $EUID -ne 0 ]]; then
    error "Запустите с sudo: sudo bash auto_install.sh"
fi

# 1. Обновление системы
info "Обновление системы..."
apt update && apt upgrade -y

# 2. Установка Python 3.11
info "Установка Python 3.11..."
if ! command -v python3.11 &> /dev/null; then
    apt install -y software-properties-common
    add-apt-repository ppa:deadsnakes/ppa -y
    apt update
    apt install -y python3.11 python3.11-venv python3.11-dev
fi

# 3. Установка системных зависимостей
info "Установка системных пакетов..."
apt install -y ffmpeg redis-server nginx certbot python3-certbot-nginx git curl htop bc

# 4. Настройка Redis
info "Настройка Redis..."
systemctl enable redis-server
systemctl start redis-server

# 5. Создание пользователя бота
info "Создание пользователя ttsavebot..."
if ! id "ttsavebot" &>/dev/null; then
    groupadd -r ttsavebot
    useradd -r -g ttsavebot -d /opt/ttsavebot -s /bin/false -c "Telegram Bot Service" ttsavebot
fi

# 6. Создание директорий
info "Создание директорий..."
mkdir -p /opt/ttsavebot
mkdir -p /etc/ttsavebot
mkdir -p /var/lib/ttsavebot/downloads
mkdir -p /var/log/ttsavebot

# 7. Копирование файлов (предполагаем что мы в директории проекта)
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

info "Копирование файлов проекта..."
cp -r "$PROJECT_DIR/app" /opt/ttsavebot/
cp "$PROJECT_DIR/requirements.txt" /opt/ttsavebot/
cp "$PROJECT_DIR/.env.example" /etc/ttsavebot/.env

# 8. Настройка прав
chown -R ttsavebot:ttsavebot /opt/ttsavebot
chown -R ttsavebot:ttsavebot /var/lib/ttsavebot
chown -R ttsavebot:ttsavebot /var/log/ttsavebot
chmod 750 /etc/ttsavebot
chmod 600 /etc/ttsavebot/.env

# 9. Создание venv и установка зависимостей
info "Создание Python окружения..."
cd /opt/ttsavebot
sudo -u ttsavebot python3.11 -m venv venv
sudo -u ttsavebot ./venv/bin/pip install --upgrade pip
sudo -u ttsavebot ./venv/bin/pip install -r requirements.txt

# 10. Создание systemd service
info "Создание systemd service..."
cat > /etc/systemd/system/ttsavebot.service << 'EOF'
[Unit]
Description=Telegram Reels/Shorts downloader bot
After=network.target redis.service
Wants=network.target

[Service]
Type=simple
User=ttsavebot
Group=ttsavebot
WorkingDirectory=/opt/ttsavebot
EnvironmentFile=/etc/ttsavebot/.env
ExecStart=/opt/ttsavebot/venv/bin/python -m uvicorn app.main:app --host ${APP_HOST:-127.0.0.1} --port ${APP_PORT:-8080}
Restart=on-failure
RestartSec=5
LimitNOFILE=65535

# Безопасность
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/ttsavebot /var/log/ttsavebot
PrivateTmp=true

# Логирование
StandardOutput=journal
StandardError=journal
SyslogIdentifier=ttsavebot

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable ttsavebot

# 11. Базовая конфигурация Nginx
info "Настройка Nginx..."
cat > /etc/nginx/sites-available/ttsavebot << 'EOF'
server {
    listen 80;
    server_name _;
    
    location /bot/ {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300;
        proxy_connect_timeout 300;
    }
    
    location /healthz {
        proxy_pass http://127.0.0.1:8080;
        access_log off;
    }
    
    location / {
        return 200 "Telegram Video Downloader Bot";
        add_header Content-Type text/plain;
    }
}
EOF

ln -sf /etc/nginx/sites-available/ttsavebot /etc/nginx/sites-enabled/
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx

echo
success "Установка завершена!"
echo
echo -e "${YELLOW}ОБЯЗАТЕЛЬНЫЕ СЛЕДУЮЩИЕ ШАГИ:${NC}"
echo "1. Настройте домен и получите SSL:"
echo "   - Укажите A-запись домена на IP сервера"
echo "   - Обновите server_name в /etc/nginx/sites-available/ttsavebot"
echo "   - Получите SSL: certbot --nginx -d yourdomain.com"
echo
echo "2. Настройте бота в /etc/ttsavebot/.env:"
echo "   - BOT_TOKEN=ваш_токен"
echo "   - WEBHOOK_URL=https://yourdomain.com/bot/webhook"
echo "   - WEBHOOK_SECRET=случайная_строка"
echo
echo "3. Запустите бота:"
echo "   sudo systemctl start ttsavebot"
echo
echo -e "${BLUE}Полезные команды:${NC}"
echo "- Статус: sudo systemctl status ttsavebot"
echo "- Логи: sudo journalctl -u ttsavebot -f"
echo "- Health: curl http://$(hostname -I | awk '{print $1}')/healthz"
echo "- Конфиг: sudo nano /etc/ttsavebot/.env"
echo
