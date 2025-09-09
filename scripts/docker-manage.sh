#!/usr/bin/env bash

# Скрипт управления Docker-контейнерами бота
# Упрощенные команды для повседневного использования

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

# Проверка наличия docker-compose
check_compose() {
    if [[ ! -f "docker-compose.yml" ]]; then
        error "docker-compose.yml не найден. Запустите из корня проекта."
    fi
    
    if [[ ! -f ".env.docker" ]]; then
        error ".env.docker не найден. Настройте конфигурацию."
    fi
}

# Статус сервисов
status() {
    info "Статус сервисов:"
    docker-compose --env-file .env.docker ps
    echo
    
    # Использование ресурсов
    info "Использование ресурсов:"
    docker stats --no-stream --format "table {{.Container}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.NetIO}}" $(docker-compose --env-file .env.docker ps -q)
}

# Логи
logs() {
    local service=${1:-bot}
    local lines=${2:-50}
    
    info "Логи сервиса $service (последние $lines строк):"
    docker-compose --env-file .env.docker logs --tail=$lines -f $service
}

# Перезапуск
restart() {
    local service=${1:-}
    
    if [[ -n "$service" ]]; then
        info "Перезапуск сервиса $service..."
        docker-compose --env-file .env.docker restart $service
        success "Сервис $service перезапущен"
    else
        info "Перезапуск всех сервисов..."
        docker-compose --env-file .env.docker restart
        success "Все сервисы перезапущены"
    fi
}

# Обновление
update() {
    info "Обновление бота..."
    
    # Останавливаем бота
    docker-compose --env-file .env.docker stop bot
    
    # Пересобираем образ
    docker-compose --env-file .env.docker build --no-cache bot
    
    # Запускаем
    docker-compose --env-file .env.docker up -d bot
    
    success "Бот обновлен"
}

# Обновление yt-dlp
update_ytdlp() {
    info "Обновление yt-dlp в контейнере..."
    
    docker-compose --env-file .env.docker exec bot pip install --upgrade yt-dlp
    docker-compose --env-file .env.docker restart bot
    
    success "yt-dlp обновлен"
}

# Бэкап
backup() {
    local backup_dir="/opt/backups/ttsavebot"
    local date=$(date +%Y%m%d_%H%M%S)
    
    info "Создание бэкапа..."
    
    mkdir -p "$backup_dir"
    
    # Бэкап конфигурации
    tar -czf "$backup_dir/config_$date.tar.gz" .env.docker nginx/
    
    # Бэкап volumes (если нужно)
    if [[ "${1:-}" == "--with-data" ]]; then
        docker run --rm -v ttsavebot_downloads:/data -v "$backup_dir":/backup alpine tar -czf /backup/downloads_$date.tar.gz -C /data .
        docker run --rm -v ttsavebot_redis-data:/data -v "$backup_dir":/backup alpine tar -czf /backup/redis_$date.tar.gz -C /data .
    fi
    
    success "Бэкап создан в $backup_dir/"
    ls -la "$backup_dir/"
}

# Очистка
cleanup() {
    info "Очистка системы..."
    
    # Удаляем неиспользуемые образы
    docker image prune -f
    
    # Удаляем неиспользуемые volumes
    docker volume prune -f
    
    # Удаляем старые логи
    find /var/lib/docker/containers/ -name "*.log" -exec truncate -s 0 {} \; 2>/dev/null || true
    
    success "Очистка завершена"
}

# Мониторинг
monitor() {
    info "Мониторинг сервисов (Ctrl+C для выхода):"
    watch -n 2 'docker-compose --env-file .env.docker ps && echo && docker stats --no-stream --format "table {{.Container}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.NetIO}}" $(docker-compose --env-file .env.docker ps -q)'
}

# Shell в контейнер
shell() {
    local service=${1:-bot}
    info "Подключение к контейнеру $service..."
    docker-compose --env-file .env.docker exec $service /bin/bash
}

# Показать справку
show_help() {
    echo "Управление Telegram Video Downloader Bot (Docker)"
    echo
    echo "Использование: $0 КОМАНДА [АРГУМЕНТЫ]"
    echo
    echo "Команды:"
    echo "  status                    Показать статус сервисов"
    echo "  logs [SERVICE] [LINES]    Показать логи (по умолчанию bot, 50 строк)"
    echo "  restart [SERVICE]         Перезапустить сервис или все сервисы"
    echo "  update                    Обновить бота (пересборка образа)"
    echo "  update-ytdlp              Обновить только yt-dlp"
    echo "  backup [--with-data]      Создать бэкап конфигурации и данных"
    echo "  cleanup                   Очистить неиспользуемые Docker ресурсы"
    echo "  monitor                   Мониторинг в реальном времени"
    echo "  shell [SERVICE]           Подключиться к контейнеру"
    echo "  help                      Показать эту справку"
    echo
    echo "Примеры:"
    echo "  $0 status                 # Статус всех сервисов"
    echo "  $0 logs bot 100           # Последние 100 строк логов бота"
    echo "  $0 restart nginx          # Перезапуск только nginx"
    echo "  $0 backup --with-data     # Полный бэкап с данными"
    echo
}

# Основная функция
main() {
    check_compose
    
    case "${1:-}" in
        status|ps)
            status
            ;;
        logs|log)
            logs "${2:-bot}" "${3:-50}"
            ;;
        restart)
            restart "${2:-}"
            ;;
        update)
            update
            ;;
        update-ytdlp|update-yt-dlp)
            update_ytdlp
            ;;
        backup)
            backup "${2:-}"
            ;;
        cleanup|clean)
            cleanup
            ;;
        monitor|mon)
            monitor
            ;;
        shell|exec)
            shell "${2:-bot}"
            ;;
        help|--help|-h)
            show_help
            ;;
        "")
            show_help
            ;;
        *)
            error "Неизвестная команда: $1. Используйте 'help' для справки."
            ;;
    esac
}

# Запуск
main "$@"
