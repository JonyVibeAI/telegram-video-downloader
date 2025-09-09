# Быстрая установка

## Продакшн (Ubuntu/Debian)

```bash
# 1. Установка системных пакетов
sudo apt-get update
sudo apt-get install -y python3.11 python3.11-venv ffmpeg redis-server nginx certbot

# 2. Клонирование и установка
sudo mkdir -p /opt/ttsavebot
sudo chown $USER:$USER /opt/ttsavebot
git clone <repository-url> /opt/ttsavebot
cd /opt/ttsavebot

# 3. Автоматическая установка
sudo ./scripts/install_systemd.sh

# 4. Настройка конфигурации
sudo nano /etc/ttsavebot/.env
# Установите BOT_TOKEN, WEBHOOK_URL, WEBHOOK_SECRET

# 5. Настройка Nginx и SSL
sudo nano /etc/nginx/sites-available/ttsavebot
# Добавьте конфигурацию из README.md
sudo ln -s /etc/nginx/sites-available/ttsavebot /etc/nginx/sites-enabled/
sudo certbot --nginx -d yourdomain.com

# 6. Запуск
sudo systemctl start ttsavebot
sudo systemctl status ttsavebot
```

## Разработка

```bash
# 1. Клонирование
git clone <repository-url>
cd telegram-video-downloader

# 2. Настройка
cp .env.example .env
nano .env  # Установите BOT_TOKEN

# 3. Запуск
./scripts/dev_run.sh
```

## Обновление

```bash
# Код
cd /opt/ttsavebot
sudo git pull
sudo /opt/ttsavebot/venv/bin/pip install -r requirements.txt
sudo systemctl restart ttsavebot

# yt-dlp
sudo ./scripts/update_yt_dlp.sh
```

## Мониторинг

```bash
# Статус
sudo systemctl status ttsavebot

# Логи
sudo journalctl -u ttsavebot -f

# Health check
curl https://yourdomain.com/healthz
```
