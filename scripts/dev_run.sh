#!/usr/bin/env bash

# Скрипт для запуска бота в режиме разработки
# Создает временное окружение и запускает бота с polling вместо webhook

set -e

# Цвета для вывода
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Функции для вывода
info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1"
    exit 1
}

# Определяем директорию проекта
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_DIR"

# Проверяем наличие .env файла
if [[ ! -f ".env" ]]; then
    if [[ -f ".env.example" ]]; then
        warning "Файл .env не найден, копирую .env.example"
        cp .env.example .env
        warning "ОБЯЗАТЕЛЬНО отредактируйте файл .env перед запуском!"
        echo
    else
        error "Файл .env не найден. Создайте его на основе .env.example"
    fi
fi

# Проверяем Python
if command -v python3.11 &> /dev/null; then
    PYTHON_CMD="python3.11"
elif command -v python3 &> /dev/null; then
    PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
    if [[ $(echo "$PYTHON_VERSION < 3.11" | bc -l 2>/dev/null || echo "1") -eq 1 ]]; then
        error "Требуется Python 3.11+, найден $PYTHON_VERSION"
    fi
    PYTHON_CMD="python3"
else
    error "Python не найден"
fi

# Создаем или активируем виртуальное окружение
if [[ ! -d "venv" ]]; then
    info "Создание виртуального окружения..."
    $PYTHON_CMD -m venv venv
fi

info "Активация виртуального окружения..."
source venv/bin/activate

# Обновляем pip и устанавливаем зависимости
info "Установка зависимостей..."
pip install --upgrade pip
pip install -r requirements.txt

# Проверяем FFmpeg
if ! command -v ffmpeg &> /dev/null; then
    warning "FFmpeg не найден. Транскодирование будет недоступно."
    warning "Установите: sudo apt-get install ffmpeg (Ubuntu/Debian)"
fi

# Проверяем основные настройки в .env
info "Проверка конфигурации..."
source .env

if [[ -z "$BOT_TOKEN" ]] || [[ "$BOT_TOKEN" == "123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ123456789" ]]; then
    error "BOT_TOKEN не настроен в .env файле"
fi

# В dev режиме не требуем webhook настройки
if [[ -z "$WEBHOOK_URL" ]] || [[ "$WEBHOOK_URL" == "https://your.domain/bot/webhook" ]]; then
    warning "WEBHOOK_URL не настроен - будет использован polling режим"
    export USE_POLLING=true
fi

# Создаем директорию для загрузок
DOWNLOAD_DIR=${DOWNLOAD_DIR:-"./downloads"}
mkdir -p "$DOWNLOAD_DIR"
info "Директория загрузок: $DOWNLOAD_DIR"

# Проверяем Redis (опционально)
if [[ -n "$REDIS_URL" ]] && [[ "$REDIS_URL" != "redis://localhost:6379/0" ]]; then
    if command -v redis-cli &> /dev/null; then
        if redis-cli ping &>/dev/null; then
            success "Redis доступен"
        else
            warning "Redis настроен, но недоступен. Будет использована in-memory очередь."
        fi
    else
        warning "Redis не установлен. Будет использована in-memory очередь."
    fi
fi

echo
success "Настройка завершена!"
echo
echo -e "${YELLOW}Запуск бота в режиме разработки...${NC}"
echo -e "${BLUE}Для остановки нажмите Ctrl+C${NC}"
echo

# Запускаем бота
if [[ "$USE_POLLING" == "true" ]]; then
    info "Запуск в polling режиме (без webhook)"
    # Здесь нужно будет добавить polling версию, пока запускаем обычную
    python -m app.main
else
    info "Запуск с webhook на порту ${APP_PORT:-8080}"
    python -m app.main
fi
