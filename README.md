# Telegram Video Downloader Bot

🎬 Продакшн-готовый Telegram-бот для скачивания Instagram Reels и YouTube Shorts с автоматическим сжатием и поддержкой групп.

## 🚀 Возможности

- **Поддерживаемые платформы:**
  - Instagram Reels (`instagram.com/reel/...`)
  - YouTube Shorts (`youtube.com/shorts/...`, `youtu.be/...`)

- **Функциональность:**
  - Работа в личных сообщениях и группах
  - Автоматическое сжатие видео при превышении лимитов Telegram
  - Поддержка нескольких ссылок в одном сообщении
  - Очередь задач с ограничением по пользователям
  - Опциональная загрузка больших файлов в S3
  - Кэширование результатов (при наличии Redis)

- **Архитектура:**
  - FastAPI с webhook для высокой производительности
  - Graceful degradation: Redis опционален, fallback на in-memory
  - Структурированное логирование (JSON)
  - systemd integration для автозапуска
  - Автоматическая очистка временных файлов

## 📋 Системные требования

### Обязательные
- **Python 3.11+**
- **FFmpeg** (для транскодирования)
- **systemd** (для автозапуска)
- **HTTPS домен** (для webhook)

### Опциональные
- **Redis** (для очереди и кэша)
- **S3-совместимое хранилище** (для больших файлов)

### Установка зависимостей Ubuntu/Debian
```bash
sudo apt-get update
sudo apt-get install -y python3.11 python3.11-venv ffmpeg redis-server nginx certbot python3-certbot-nginx
```

## 🛠 Установка

### 1. Клонирование проекта
```bash
sudo mkdir -p /opt/ttsavebot
sudo chown $USER:$USER /opt/ttsavebot
git clone <repository-url> /opt/ttsavebot
cd /opt/ttsavebot
```

### 2. Автоматическая установка
```bash
sudo ./scripts/install_systemd.sh
```

Скрипт автоматически:
- Создает пользователя `ttsavebot`
- Настраивает виртуальное окружение Python
- Устанавливает зависимости
- Создает systemd service
- Настраивает права доступа

### 3. Настройка конфигурации
```bash
sudo nano /etc/ttsavebot/.env
```

**Обязательные параметры:**
```bash
BOT_TOKEN=123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ123456789
WEBHOOK_URL=https://yourdomain.com/bot/webhook
WEBHOOK_SECRET=your_secure_random_string_here
```

**Опциональные параметры:**
```bash
# Redis (для очереди и кэша)
REDIS_URL=redis://localhost:6379/0

# S3 (для больших файлов)
S3_ENDPOINT=https://s3.amazonaws.com
S3_BUCKET=your-bucket-name
S3_ACCESS_KEY=your-access-key
S3_SECRET_KEY=your-secret-key

# Instagram (для приватных аккаунтов)
IG_COOKIES_FILE=/etc/ttsavebot/ig_cookies.txt

# Настройки обработки
MAX_FILE_MB=1900
DEFAULT_MAX_RES=720
AUTO_TRANSCODE=true
```

### 4. Настройка HTTPS и домена

#### Nginx reverse proxy
```bash
sudo nano /etc/nginx/sites-available/ttsavebot
```

```nginx
server {
    listen 80;
    server_name yourdomain.com;
    
    location /bot/ {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    
    location /healthz {
        proxy_pass http://127.0.0.1:8080;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/ttsavebot /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

#### SSL сертификат
```bash
sudo certbot --nginx -d yourdomain.com
```

### 5. Запуск бота
```bash
sudo systemctl start ttsavebot
sudo systemctl status ttsavebot
```

## 🔧 Управление

### Основные команды
```bash
# Статус сервиса
sudo systemctl status ttsavebot

# Перезапуск
sudo systemctl restart ttsavebot

# Остановка
sudo systemctl stop ttsavebot

# Просмотр логов
sudo journalctl -u ttsavebot -f

# Просмотр логов за последний час
sudo journalctl -u ttsavebot --since "1 hour ago"
```

### Обновление yt-dlp
```bash
sudo ./scripts/update_yt_dlp.sh
```

### Обновление бота
```bash
cd /opt/ttsavebot
sudo git pull
sudo /opt/ttsavebot/venv/bin/pip install -r requirements.txt
sudo systemctl restart ttsavebot
```

## 📊 Мониторинг

### Health Check
```bash
curl https://yourdomain.com/healthz
```

Ответ содержит информацию о:
- Статусе бота
- Состоянии очереди задач
- Доступности хранилища
- Настройках системы

### Логи
Бот использует структурированное JSON-логирование:
```bash
# Фильтрация по уровню
sudo journalctl -u ttsavebot | grep '"level":"error"'

# Поиск по пользователю
sudo journalctl -u ttsavebot | grep '"user_id":123456789'

# Статистика загрузок
sudo journalctl -u ttsavebot --since "today" | grep '"Download successful"' | wc -l
```

## 🔐 Безопасность

### Права доступа
- Бот работает от непривилегированного пользователя `ttsavebot`
- Конфигурационные файлы доступны только root и ttsavebot
- Используется systemd hardening (NoNewPrivileges, ProtectSystem, etc.)

### Webhook безопасность
- Обязательная проверка `X-Telegram-Bot-Api-Secret-Token`
- HTTPS для всех webhook запросов
- Rate limiting на уровне Nginx (рекомендуется)

### Рекомендации
```bash
# Настройка fail2ban для защиты от брутфорса
sudo apt-get install fail2ban

# Firewall
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable

# Автоматические обновления безопасности
sudo apt-get install unattended-upgrades
sudo dpkg-reconfigure unattended-upgrades
```

## 🎯 Использование

### В личных сообщениях
1. Отправьте ссылку на Instagram Reel или YouTube Short
2. Бот автоматически скачает и отправит видео
3. Для больших файлов предложит ссылку на скачивание

### В группах
1. Упомяните бота: `@yourbotname https://instagram.com/reel/...`
2. Или ответьте на сообщение со ссылкой
3. Бот ответит в том же треде

### Команды бота
- `/start` - приветствие и инструкции
- `/help` - подробная справка
- `/settings` - настройки пользователя

## 🛠 Настройка Instagram

Для скачивания контента с приватных Instagram аккаунтов:

### 1. Получение cookies
```bash
# Установите browser_cookie3
/opt/ttsavebot/venv/bin/pip install browser_cookie3

# Создайте скрипт для извлечения cookies
cat > /tmp/extract_cookies.py << 'EOF'
import browser_cookie3
import json

cookies = browser_cookie3.chrome(domain_name='instagram.com')
cookie_dict = {}

for cookie in cookies:
    cookie_dict[cookie.name] = cookie.value

with open('/etc/ttsavebot/ig_cookies.txt', 'w') as f:
    json.dump(cookie_dict, f)

print("Cookies extracted to /etc/ttsavebot/ig_cookies.txt")
EOF

sudo python3 /tmp/extract_cookies.py
sudo chown ttsavebot:ttsavebot /etc/ttsavebot/ig_cookies.txt
sudo chmod 600 /etc/ttsavebot/ig_cookies.txt
rm /tmp/extract_cookies.py
```

### 2. Альтернативный способ (ручной)
1. Войдите в Instagram через браузер
2. Откройте Developer Tools (F12)
3. Перейдите на вкладку Application/Storage → Cookies
4. Скопируйте cookies в формате JSON в файл `/etc/ttsavebot/ig_cookies.txt`

## 📈 Масштабирование

### Несколько экземпляров
```bash
# Создание дополнительного экземпляра
sudo cp /etc/systemd/system/ttsavebot.service /etc/systemd/system/ttsavebot-2.service
sudo nano /etc/systemd/system/ttsavebot-2.service

# Измените порт в .env для второго экземпляра
APP_PORT=8081

# Обновите nginx конфигурацию для балансировки нагрузки
upstream ttsavebot {
    server 127.0.0.1:8080;
    server 127.0.0.1:8081;
}
```

### Redis Cluster
Для высокой нагрузки настройте Redis Cluster и обновите `REDIS_URL` в конфигурации.

## 🐛 Устранение неполадок

### Частые проблемы

**Бот не отвечает:**
```bash
# Проверьте статус
sudo systemctl status ttsavebot

# Проверьте логи
sudo journalctl -u ttsavebot --since "10 minutes ago"

# Проверьте webhook
curl -X POST https://yourdomain.com/bot/webhook \
  -H "Content-Type: application/json" \
  -H "X-Telegram-Bot-Api-Secret-Token: your_secret" \
  -d '{}'
```

**Ошибки загрузки Instagram:**
```bash
# Обновите yt-dlp
sudo ./scripts/update_yt_dlp.sh

# Проверьте cookies
sudo -u ttsavebot cat /etc/ttsavebot/ig_cookies.txt

# Тест загрузки
sudo -u ttsavebot /opt/ttsavebot/venv/bin/yt-dlp --cookies /etc/ttsavebot/ig_cookies.txt "https://instagram.com/reel/..."
```

**Проблемы с FFmpeg:**
```bash
# Проверьте установку
ffmpeg -version

# Тест транскодирования
ffmpeg -i input.mp4 -c:v libx264 -crf 23 -preset medium -c:a aac -b:a 128k output.mp4
```

**Высокое использование диска:**
```bash
# Проверьте размер директории загрузок
sudo du -sh /var/lib/ttsavebot/downloads/

# Ручная очистка старых файлов
sudo find /var/lib/ttsavebot/downloads/ -type f -mtime +1 -delete

# Настройте автоматическую очистку в cron
echo "0 2 * * * find /var/lib/ttsavebot/downloads/ -type f -mtime +1 -delete" | sudo crontab -u ttsavebot -
```

### Отладка

**Включение debug логов:**
```bash
# В .env файле
LOG_LEVEL=DEBUG

sudo systemctl restart ttsavebot
```

**Тестирование компонентов:**
```bash
# Запуск тестов
cd /opt/ttsavebot
sudo -u ttsavebot /opt/ttsavebot/venv/bin/python -m pytest tests/ -v

# Тест парсера URL
sudo -u ttsavebot /opt/ttsavebot/venv/bin/python -c "
from app.utils.validators import url_validator
result = url_validator.parse_url('https://instagram.com/reel/ABC123/')
print(result)
"
```

## ⚖️ Правовые аспекты

**ВАЖНО:** Этот бот предназначен для скачивания контента, на который у вас есть права или разрешение правообладателя.

### Условия использования
- Соблюдайте Terms of Service Instagram и YouTube
- Не скачивайте защищенный авторским правом контент без разрешения
- Используйте бота только для личных/образовательных целей
- Не распространяйте скачанный контент без согласия автора

### Ограничения
- Бот не обходит DRM или платежные ограничения
- Не поддерживает скачивание приватного контента без cookies
- Соблюдает rate limits платформ

## 📞 Поддержка

### Сообщество
- GitHub Issues: для багов и feature requests
- Telegram: @your_support_channel (замените на реальный)

### Коммерческая поддержка
Для настройки, кастомизации и поддержки в продакшне обращайтесь к разработчикам.

## 📄 Лицензия

MIT License - см. файл LICENSE для деталей.

## 🔄 Changelog

### v1.0.0 (2024-12-XX)
- Начальный релиз
- Поддержка Instagram Reels и YouTube Shorts
- FastAPI webhook
- Автоматическое транскодирование
- Redis очередь с fallback
- S3 интеграция
- systemd установка

---

**Разработано с ❤️ для сообщества Telegram**
