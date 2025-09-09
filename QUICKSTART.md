# 🚀 Быстрый старт с Docker

## На HostVDS сервере (3 команды):

```bash
# 1. Настройка Docker на сервере
curl -fsSL https://raw.githubusercontent.com/your-repo/telegram-video-downloader/main/scripts/docker-setup.sh | sudo bash

# 2. Загрузка и настройка проекта
git clone https://github.com/your-repo/telegram-video-downloader.git /opt/ttsavebot
cd /opt/ttsavebot
cp .env.docker .env
nano .env  # Установи BOT_TOKEN, DOMAIN, WEBHOOK_SECRET

# 3. Развертывание
./scripts/docker-deploy.sh
./scripts/docker-deploy.sh ssl  # После настройки DNS
```

## Локальная разработка:

```bash
# Клонирование
git clone https://github.com/your-repo/telegram-video-downloader.git
cd telegram-video-downloader

# Настройка
cp .env.docker .env
nano .env  # Установи BOT_TOKEN

# Запуск в dev режиме
docker-compose -f docker-compose.dev.yml up -d
```

## Управление:

```bash
# Статус
./scripts/docker-manage.sh status

# Логи
./scripts/docker-manage.sh logs

# Обновление
./scripts/docker-manage.sh update

# Остановка
docker-compose down
```

## Что получаешь:

- ✅ **Автоматическая установка** всех зависимостей
- ✅ **Nginx + SSL** из коробки  
- ✅ **Redis** для очереди и кэша
- ✅ **Автоперезапуск** при сбоях
- ✅ **Логирование** и мониторинг
- ✅ **Простые обновления** одной командой
- ✅ **Резервное копирование**
- ✅ **Масштабирование** через Docker Swarm

**Готово за 5 минут!** 🎉
