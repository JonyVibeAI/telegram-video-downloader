#!/usr/bin/env bash

# Скрипт обновления yt-dlp для Telegram Video Downloader Bot
# Обновляет yt-dlp до последней версии и перезапускает сервис

set -e

# Цвета для вывода
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Настройки
BOT_HOME="/opt/ttsavebot"
SERVICE_NAME="ttsavebot"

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

# Проверка прав root
check_root() {
    if [[ $EUID -ne 0 ]]; then
        error "Этот скрипт должен запускаться с правами root (sudo)"
    fi
}

# Проверка существования установки
check_installation() {
    if [[ ! -d "$BOT_HOME" ]]; then
        error "Установка не найдена в $BOT_HOME"
    fi
    
    if [[ ! -f "$BOT_HOME/venv/bin/python" ]]; then
        error "Виртуальное окружение не найдено в $BOT_HOME/venv"
    fi
    
    if ! systemctl list-unit-files | grep -q "$SERVICE_NAME.service"; then
        error "Systemd service $SERVICE_NAME не найден"
    fi
}

# Получение текущей версии yt-dlp
get_current_version() {
    local current_version
    if current_version=$("$BOT_HOME/venv/bin/python" -m yt_dlp --version 2>/dev/null); then
        echo "$current_version"
    else
        echo "unknown"
    fi
}

# Обновление yt-dlp
update_yt_dlp() {
    info "Получение текущей версии yt-dlp..."
    local current_version
    current_version=$(get_current_version)
    info "Текущая версия: $current_version"
    
    info "Обновление yt-dlp до последней версии..."
    
    # Останавливаем сервис
    if systemctl is-active --quiet "$SERVICE_NAME"; then
        info "Остановка сервиса $SERVICE_NAME..."
        systemctl stop "$SERVICE_NAME"
        local service_was_running=true
    else
        local service_was_running=false
    fi
    
    # Обновляем yt-dlp
    if sudo -u ttsavebot "$BOT_HOME/venv/bin/python" -m pip install --upgrade yt-dlp; then
        local new_version
        new_version=$(get_current_version)
        success "yt-dlp обновлен с $current_version до $new_version"
        
        # Перезапускаем сервис если он был запущен
        if [[ "$service_was_running" == true ]]; then
            info "Запуск сервиса $SERVICE_NAME..."
            systemctl start "$SERVICE_NAME"
            
            # Ждем немного и проверяем статус
            sleep 3
            if systemctl is-active --quiet "$SERVICE_NAME"; then
                success "Сервис $SERVICE_NAME успешно перезапущен"
            else
                error "Не удалось запустить сервис $SERVICE_NAME"
            fi
        fi
        
    else
        error "Не удалось обновить yt-dlp"
    fi
}

# Проверка работоспособности
test_yt_dlp() {
    info "Проверка работоспособности yt-dlp..."
    
    # Тестируем на простом YouTube видео
    local test_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ"  # Rick Roll для теста
    
    if sudo -u ttsavebot "$BOT_HOME/venv/bin/python" -m yt_dlp --no-download --quiet "$test_url"; then
        success "yt-dlp работает корректно"
    else
        warning "yt-dlp может работать некорректно. Проверьте логи сервиса."
    fi
}

# Показать информацию о версиях
show_version_info() {
    info "Информация о версиях:"
    
    echo -e "${BLUE}yt-dlp:${NC} $(get_current_version)"
    
    local python_version
    python_version=$("$BOT_HOME/venv/bin/python" --version 2>&1)
    echo -e "${BLUE}Python:${NC} $python_version"
    
    local ffmpeg_version
    if command -v ffmpeg &> /dev/null; then
        ffmpeg_version=$(ffmpeg -version 2>&1 | head -n1 | cut -d' ' -f3)
        echo -e "${BLUE}FFmpeg:${NC} $ffmpeg_version"
    else
        echo -e "${BLUE}FFmpeg:${NC} не найден"
    fi
}

# Показать статус сервиса
show_service_status() {
    info "Статус сервиса:"
    systemctl status "$SERVICE_NAME" --no-pager --lines=5
}

# Основная функция
main() {
    echo -e "${BLUE}=== Обновление yt-dlp для Telegram Video Downloader Bot ===${NC}"
    echo
    
    check_root
    check_installation
    update_yt_dlp
    test_yt_dlp
    
    echo
    show_version_info
    echo
    show_service_status
    
    echo
    success "Обновление завершено!"
    echo
    echo -e "${YELLOW}Полезные команды:${NC}"
    echo "- Просмотр логов: sudo journalctl -u $SERVICE_NAME -f"
    echo "- Перезапуск сервиса: sudo systemctl restart $SERVICE_NAME"
    echo "- Проверка статуса: sudo systemctl status $SERVICE_NAME"
    echo
}

# Обработка аргументов командной строки
case "${1:-}" in
    --version|-v)
        check_installation
        show_version_info
        ;;
    --status|-s)
        check_installation
        show_service_status
        ;;
    --test|-t)
        check_root
        check_installation
        test_yt_dlp
        ;;
    --help|-h)
        echo "Использование: $0 [ОПЦИЯ]"
        echo
        echo "Опции:"
        echo "  --version, -v    Показать версии компонентов"
        echo "  --status, -s     Показать статус сервиса"
        echo "  --test, -t       Тестировать yt-dlp"
        echo "  --help, -h       Показать эту справку"
        echo
        echo "Без аргументов: обновить yt-dlp и перезапустить сервис"
        ;;
    "")
        main
        ;;
    *)
        error "Неизвестная опция: $1. Используйте --help для справки."
        ;;
esac
