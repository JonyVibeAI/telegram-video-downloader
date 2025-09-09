#!/usr/bin/env bash

# Скрипт развертывания Telegram Video Downloader Bot через Docker
# Автоматически настраивает и запускает весь стек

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

# Проверка Docker
check_docker() {
    if ! command -v docker &> /dev/null; then
        error "Docker не установлен. Установите: curl -fsSL https://get.docker.com | sh"
    fi
    
    if ! command -v docker-compose &> /dev/null; then
        error "Docker Compose не установлен"
    fi
    
    if ! docker info &> /dev/null; then
        error "Docker daemon не запущен или нет прав. Добавьте пользователя в группу docker: sudo usermod -aG docker \$USER"
    fi
}

# Проверка конфигурации
check_config() {
    if [[ ! -f ".env.docker" ]]; then
        warning "Файл .env.docker не найден, копирую из примера"
        cp .env.docker .env
    fi
    
    source .env.docker
    
    if [[ -z "$BOT_TOKEN" ]] || [[ "$BOT_TOKEN" == "123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ123456789" ]]; then
        error "Настройте BOT_TOKEN в .env.docker"
    fi
    
    if [[ -z "$WEBHOOK_URL" ]] || [[ "$WEBHOOK_URL" == "https://yourdomain.com/bot/webhook" ]]; then
        error "Настройте WEBHOOK_URL в .env.docker"
    fi
    
    if [[ -z "$DOMAIN" ]] || [[ "$DOMAIN" == "yourdomain.com" ]]; then
        error "Настройте DOMAIN в .env.docker"
    fi
}

# Настройка Nginx конфигурации под домен
setup_nginx_config() {
    source .env.docker
    
    info "Настройка Nginx для домена $DOMAIN..."
    
    # Обновляем конфигурацию с реальным доменом
    sed "s/DOMAIN/$DOMAIN/g" nginx/conf.d/bot.conf > nginx/conf.d/bot.conf.tmp
    mv nginx/conf.d/bot.conf.tmp nginx/conf.d/bot.conf
    
    success "Nginx настроен для домена $DOMAIN"
}

# Сборка и запуск контейнеров
deploy() {
    info "Сборка Docker образов..."
    docker-compose --env-file .env.docker build --no-cache
    
    info "Запуск сервисов..."
    docker-compose --env-file .env.docker up -d bot redis nginx
    
    # Ждем запуска
    sleep 10
    
    info "Проверка статуса сервисов..."
    docker-compose --env-file .env.docker ps
}

# Получение SSL сертификата
setup_ssl() {
    source .env.docker
    
    info "Получение SSL сертификата для $DOMAIN..."
    
    # Проверяем что домен указывает на сервер
    DOMAIN_IP=$(dig +short $DOMAIN | tail -n1)
    SERVER_IP=$(curl -s ifconfig.me)
    
    if [[ "$DOMAIN_IP" != "$SERVER_IP" ]]; then
        warning "Домен $DOMAIN не указывает на этот сервер ($SERVER_IP)"
        warning "Настройте A-запись в DNS: $DOMAIN -> $SERVER_IP"
        read -p "Продолжить получение сертификата? (y/N): " -n 1 -r
        echo
        if [[ ! $REPLY =~ ^[Yy]$ ]]; then
            return 0
        fi
    fi
    
    # Запускаем certbot
    docker-compose --env-file .env.docker run --rm certbot
    
    if [[ $? -eq 0 ]]; then
        success "SSL сертификат получен"
        info "Перезапуск Nginx..."
        docker-compose --env-file .env.docker restart nginx
    else
        warning "Не удалось получить SSL сертификат"
        warning "Проверьте DNS настройки и повторите позже"
    fi
}

# Проверка работоспособности
health_check() {
    source .env.docker
    
    info "Проверка работоспособности..."
    
    # Проверяем контейнеры
    if ! docker-compose --env-file .env.docker ps | grep -q "Up"; then
        error "Контейнеры не запущены"
    fi
    
    # Проверяем health endpoint
    if curl -f -s http://localhost/healthz > /dev/null; then
        success "Health check прошел успешно"
    else
        warning "Health check не прошел, проверьте логи"
    fi
    
    # Показываем информацию
    echo
    info "Информация о развертывании:"
    echo "- Домен: https://$DOMAIN"
    echo "- Webhook: https://$DOMAIN/bot/webhook"
    echo "- Health check: https://$DOMAIN/healthz"
    echo "- Логи бота: docker-compose logs -f bot"
    echo "- Статус: docker-compose ps"
}

# Основная функция
main() {
    echo -e "${BLUE}=== Docker развертывание Telegram Video Downloader Bot ===${NC}"
    echo
    
    check_docker
    check_config
    setup_nginx_config
    deploy
    
    echo
    success "Базовое развертывание завершено!"
    echo
    echo -e "${YELLOW}Следующие шаги:${NC}"
    echo "1. Проверьте что домен указывает на сервер"
    echo "2. Получите SSL сертификат: ./scripts/docker-deploy.sh ssl"
    echo "3. Проверьте работу: ./scripts/docker-deploy.sh check"
    echo
}

# Обработка аргументов
case "${1:-}" in
    ssl)
        check_config
        setup_ssl
        ;;
    check|health)
        health_check
        ;;
    logs)
        docker-compose --env-file .env.docker logs -f bot
        ;;
    restart)
        info "Перезапуск сервисов..."
        docker-compose --env-file .env.docker restart
        success "Сервисы перезапущены"
        ;;
    stop)
        info "Остановка сервисов..."
        docker-compose --env-file .env.docker down
        success "Сервисы остановлены"
        ;;
    update)
        info "Обновление бота..."
        docker-compose --env-file .env.docker down
        docker-compose --env-file .env.docker build --no-cache bot
        docker-compose --env-file .env.docker up -d
        success "Бот обновлен"
        ;;
    --help|-h)
        echo "Использование: $0 [КОМАНДА]"
        echo
        echo "Команды:"
        echo "  (без аргументов)  Развернуть бота"
        echo "  ssl              Получить SSL сертификат"
        echo "  check            Проверить работоспособность"
        echo "  logs             Показать логи бота"
        echo "  restart          Перезапустить сервисы"
        echo "  stop             Остановить сервисы"
        echo "  update           Обновить и перезапустить бота"
        echo "  --help, -h       Показать эту справку"
        ;;
    "")
        main
        ;;
    *)
        error "Неизвестная команда: $1. Используйте --help для справки."
        ;;
esac
