# 🐳 Docker развертывание

Полная инструкция по развертыванию Telegram Video Downloader Bot через Docker на HostVDS или любом другом сервере.

## 🚀 Быстрый старт

### 1. Подготовка сервера
```bash
# Подключение к серверу
ssh root@your-server-ip

# Настройка Docker (выполнить один раз)
curl -fsSL https://raw.githubusercontent.com/your-repo/telegram-video-downloader/main/scripts/docker-setup.sh | sudo bash
```

### 2. Развертывание бота
```bash
# Клонирование проекта
git clone https://github.com/your-repo/telegram-video-downloader.git /opt/ttsavebot
cd /opt/ttsavebot

# Настройка конфигурации
cp .env.docker .env
nano .env  # Установите BOT_TOKEN, DOMAIN, WEBHOOK_SECRET

# Развертывание
./scripts/docker-deploy.sh

# Получение SSL сертификата
./scripts/docker-deploy.sh ssl
```

### 3. Готово! 🎉
Бот работает на `https://yourdomain.com`

## 📋 Подробная установка

### Требования к серверу
- **ОС:** Ubuntu 20.04+ (рекомендуется)
- **RAM:** Минимум 1GB (рекомендуется 2GB)
- **Диск:** Минимум 10GB свободного места
- **Домен:** Настроенный A-record на IP сервера

### Шаг 1: Настройка сервера

**Автоматическая настройка:**
```bash
curl -fsSL https://raw.githubusercontent.com/your-repo/telegram-video-downloader/main/scripts/docker-setup.sh | sudo bash
```

**Ручная настройка:**
```bash
# Обновление системы
sudo apt update && sudo apt upgrade -y

# Установка Docker
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER

# Установка Docker Compose
sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose

# Настройка firewall
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
```

### Шаг 2: Загрузка проекта

**Через Git:**
```bash
git clone https://github.com/your-repo/telegram-video-downloader.git /opt/ttsavebot
cd /opt/ttsavebot
```

**Через SCP (с локальной машины):**
```bash
scp -r /path/to/project/ root@server-ip:/opt/ttsavebot/
```

### Шаг 3: Конфигурация

```bash
cd /opt/ttsavebot

# Копируем конфигурацию
cp .env.docker .env

# Настраиваем обязательные параметры
nano .env
```

**Обязательные настройки:**
```bash
# Telegram Bot
BOT_TOKEN=123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ123456789
WEBHOOK_URL=https://yourdomain.com/bot/webhook
WEBHOOK_SECRET=your_secure_random_string_here

# Domain & SSL
DOMAIN=yourdomain.com
CERTBOT_EMAIL=your-email@example.com
```

### Шаг 4: Развертывание

```bash
# Запуск основных сервисов
./scripts/docker-deploy.sh

# Получение SSL сертификата (после настройки DNS)
./scripts/docker-deploy.sh ssl

# Проверка работоспособности
./scripts/docker-deploy.sh check
```

## 🛠️ Управление

### Основные команды
```bash
# Статус сервисов
./scripts/docker-manage.sh status

# Логи бота (в реальном времени)
./scripts/docker-manage.sh logs bot

# Перезапуск
./scripts/docker-manage.sh restart

# Обновление бота
./scripts/docker-manage.sh update

# Обновление yt-dlp
./scripts/docker-manage.sh update-ytdlp
```

### Docker Compose команды
```bash
# Статус контейнеров
docker-compose ps

# Логи всех сервисов
docker-compose logs -f

# Перезапуск конкретного сервиса
docker-compose restart bot

# Остановка всех сервисов
docker-compose down

# Полная пересборка
docker-compose down
docker-compose build --no-cache
docker-compose up -d
```

### Мониторинг
```bash
# Использование ресурсов
docker stats

# Логи nginx
docker-compose logs nginx

# Логи Redis
docker-compose logs redis

# Health check
curl https://yourdomain.com/healthz
```

## 🔧 Конфигурация

### Структура файлов
```
/opt/ttsavebot/
├── docker-compose.yml       # Основная конфигурация
├── .env                     # Переменные окружения
├── Dockerfile              # Образ бота
├── nginx/
│   ├── nginx.conf          # Основная конфигурация Nginx
│   └── conf.d/bot.conf     # Конфигурация для бота
├── cookies/                # Instagram cookies (опционально)
└── scripts/
    ├── docker-deploy.sh    # Развертывание
    └── docker-manage.sh    # Управление
```

### Переменные окружения (.env)
```bash
# Обязательные
BOT_TOKEN=your_bot_token
WEBHOOK_URL=https://yourdomain.com/bot/webhook
WEBHOOK_SECRET=random_secret_string
DOMAIN=yourdomain.com
CERTBOT_EMAIL=your@email.com

# Опциональные
MAX_FILE_MB=1900
DEFAULT_MAX_RES=720
AUTO_TRANSCODE=true
LOG_LEVEL=INFO

# S3 (для больших файлов)
S3_ENDPOINT=https://s3.amazonaws.com
S3_BUCKET=your-bucket
S3_ACCESS_KEY=your-key
S3_SECRET_KEY=your-secret

# Instagram cookies
IG_COOKIES_FILE=/app/cookies/ig_cookies.txt
```

## 🔄 Обновления

### Обновление кода бота
```bash
cd /opt/ttsavebot

# Получить последние изменения
git pull

# Пересобрать и перезапустить
./scripts/docker-manage.sh update
```

### Обновление yt-dlp
```bash
./scripts/docker-manage.sh update-ytdlp
```

### Обновление системных компонентов
```bash
# Обновление базового образа
docker-compose pull
docker-compose up -d --force-recreate
```

## 💾 Резервное копирование

### Автоматический бэкап
```bash
# Бэкап конфигурации
./scripts/docker-manage.sh backup

# Бэкап с данными
./scripts/docker-manage.sh backup --with-data
```

### Настройка автоматического бэкапа
```bash
# Добавить в cron
echo "0 3 * * * cd /opt/ttsavebot && ./scripts/docker-manage.sh backup" | sudo crontab -
```

### Восстановление из бэкапа
```bash
# Остановка сервисов
docker-compose down

# Восстановление конфигурации
tar -xzf /opt/backups/ttsavebot/config_YYYYMMDD_HHMMSS.tar.gz

# Восстановление данных (если нужно)
docker run --rm -v ttsavebot_downloads:/data -v /opt/backups/ttsavebot:/backup alpine tar -xzf /backup/downloads_YYYYMMDD_HHMMSS.tar.gz -C /data

# Запуск
docker-compose up -d
```

## 📊 Мониторинг и логи

### Просмотр логов
```bash
# Логи бота
docker-compose logs -f bot

# Логи всех сервисов
docker-compose logs -f

# Логи с фильтрацией
docker-compose logs bot | grep ERROR

# Логи за период
docker-compose logs --since "1h" bot
```

### Метрики и статистика
```bash
# Использование ресурсов
docker stats

# Информация о контейнерах
docker-compose ps

# Размер образов
docker images

# Использование дискового пространства
docker system df
```

## 🔧 Устранение неполадок

### Частые проблемы

**Контейнер не запускается:**
```bash
# Проверить логи
docker-compose logs bot

# Проверить конфигурацию
docker-compose config

# Пересобрать образ
docker-compose build --no-cache bot
```

**SSL сертификат не получается:**
```bash
# Проверить DNS
dig yourdomain.com

# Проверить доступность по HTTP
curl http://yourdomain.com/.well-known/acme-challenge/test

# Получить сертификат вручную
docker-compose run --rm certbot certonly --webroot --webroot-path=/var/www/html -d yourdomain.com
```

**Высокое использование ресурсов:**
```bash
# Ограничить память для контейнеров
# В docker-compose.yml добавить:
deploy:
  resources:
    limits:
      memory: 512M
```

**Проблемы с загрузкой:**
```bash
# Логи загрузки
docker-compose logs bot | grep "download"

# Тест yt-dlp внутри контейнера
docker-compose exec bot python -m yt_dlp --version

# Обновление yt-dlp
./scripts/docker-manage.sh update-ytdlp
```

## 🚀 Продакшн настройки

### Оптимизация производительности
```yaml
# В docker-compose.yml
services:
  bot:
    deploy:
      resources:
        limits:
          memory: 1G
          cpus: '0.5'
    environment:
      - WORKERS=2  # Количество воркеров
```

### Мониторинг в продакшне
```bash
# Установка Portainer для веб-интерфейса
docker volume create portainer_data
docker run -d -p 9000:9000 --name portainer --restart=always -v /var/run/docker.sock:/var/run/docker.sock -v portainer_data:/data portainer/portainer-ce

# Доступ: http://server-ip:9000
```

### Логирование в продакшне
```bash
# Настройка logrotate для Docker
sudo tee /etc/logrotate.d/docker << EOF
/var/lib/docker/containers/*/*.log {
    rotate 7
    daily
    compress
    size=1M
    missingok
    delaycompress
    copytruncate
}
EOF
```

## 🔐 Безопасность

### Рекомендации
- Используйте непривилегированного пользователя в контейнерах ✅
- Ограничивайте ресурсы контейнеров ✅
- Настройте firewall (UFW) ✅
- Регулярно обновляйте образы
- Используйте secrets для чувствительных данных

### Обновления безопасности
```bash
# Обновление базовых образов
docker-compose pull
docker-compose up -d --force-recreate

# Сканирование уязвимостей (опционально)
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy image telegram-video-downloader
```

---

## 📞 Поддержка

При проблемах:
1. Проверьте логи: `docker-compose logs -f bot`
2. Проверьте статус: `docker-compose ps`
3. Проверьте конфигурацию: `docker-compose config`
4. Создайте issue в репозитории с логами

**Docker значительно упрощает развертывание и обслуживание бота!** 🎉
