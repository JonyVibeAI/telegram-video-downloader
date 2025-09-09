#!/usr/bin/env bash

# Скрипт установки Telegram Video Downloader Bot для systemd
# Создает пользователя, устанавливает зависимости, настраивает systemd service

set -e

# Цвета для вывода
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Настройки
BOT_USER="ttsavebot"
BOT_GROUP="ttsavebot"
BOT_HOME="/opt/ttsavebot"
CONFIG_DIR="/etc/ttsavebot"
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

# Проверка системных требований
check_requirements() {
    info "Проверка системных требований..."
    
    # Проверяем Python 3.11+
    if ! command -v python3.11 &> /dev/null; then
        if ! command -v python3 &> /dev/null; then
            error "Python 3.11+ не найден. Установите: sudo apt-get install python3.11 python3.11-venv"
        else
            PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
            if [[ $(echo "$PYTHON_VERSION < 3.11" | bc -l) -eq 1 ]]; then
                error "Требуется Python 3.11+, найден $PYTHON_VERSION"
            fi
        fi
    fi
    
    # Проверяем ffmpeg
    if ! command -v ffmpeg &> /dev/null; then
        error "FFmpeg не найден. Установите: sudo apt-get install ffmpeg"
    fi
    
    # Проверяем наличие systemd
    if ! command -v systemctl &> /dev/null; then
        error "systemd не найден. Этот скрипт работает только с systemd"
    fi
    
    success "Системные требования выполнены"
}

# Создание пользователя и группы
create_user() {
    info "Создание пользователя и группы $BOT_USER..."
    
    if ! id "$BOT_USER" &>/dev/null; then
        groupadd -r "$BOT_GROUP"
        useradd -r -g "$BOT_GROUP" -d "$BOT_HOME" -s /bin/false -c "Telegram Bot Service" "$BOT_USER"
        success "Пользователь $BOT_USER создан"
    else
        warning "Пользователь $BOT_USER уже существует"
    fi
}

# Создание директорий
create_directories() {
    info "Создание директорий..."
    
    mkdir -p "$BOT_HOME"
    mkdir -p "$CONFIG_DIR"
    mkdir -p "/var/lib/ttsavebot/downloads"
    mkdir -p "/var/log/ttsavebot"
    
    # Устанавливаем права
    chown -R "$BOT_USER:$BOT_GROUP" "$BOT_HOME"
    chown -R "$BOT_USER:$BOT_GROUP" "/var/lib/ttsavebot"
    chown -R "$BOT_USER:$BOT_GROUP" "/var/log/ttsavebot"
    chmod 750 "$CONFIG_DIR"
    
    success "Директории созданы"
}

# Копирование файлов проекта
copy_project_files() {
    info "Копирование файлов проекта..."
    
    # Определяем директорию скрипта
    SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )"
    PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
    
    # Копируем файлы
    cp -r "$PROJECT_DIR/app" "$BOT_HOME/"
    cp "$PROJECT_DIR/requirements.txt" "$BOT_HOME/"
    
    # Копируем .env.example если .env не существует
    if [[ ! -f "$CONFIG_DIR/.env" ]]; then
        if [[ -f "$PROJECT_DIR/.env.example" ]]; then
            cp "$PROJECT_DIR/.env.example" "$CONFIG_DIR/.env"
            warning "Скопирован .env.example в $CONFIG_DIR/.env"
            warning "ОБЯЗАТЕЛЬНО отредактируйте файл $CONFIG_DIR/.env перед запуском!"
        else
            warning "Файл .env.example не найден, создайте $CONFIG_DIR/.env вручную"
        fi
    fi
    
    # Устанавливаем права
    chown -R "$BOT_USER:$BOT_GROUP" "$BOT_HOME"
    chmod 600 "$CONFIG_DIR/.env"
    
    success "Файлы проекта скопированы"
}

# Создание виртуального окружения и установка зависимостей
setup_python_env() {
    info "Создание виртуального окружения..."
    
    # Определяем путь к Python
    if command -v python3.11 &> /dev/null; then
        PYTHON_CMD="python3.11"
    else
        PYTHON_CMD="python3"
    fi
    
    # Создаем venv
    sudo -u "$BOT_USER" "$PYTHON_CMD" -m venv "$BOT_HOME/venv"
    
    info "Установка зависимостей..."
    sudo -u "$BOT_USER" "$BOT_HOME/venv/bin/pip" install --upgrade pip
    sudo -u "$BOT_USER" "$BOT_HOME/venv/bin/pip" install -r "$BOT_HOME/requirements.txt"
    
    success "Python окружение настроено"
}

# Создание systemd service
create_systemd_service() {
    info "Создание systemd service..."
    
    cat > "/etc/systemd/system/${SERVICE_NAME}.service" << EOF
[Unit]
Description=Telegram Reels/Shorts downloader bot
After=network.target
Wants=network.target

[Service]
Type=simple
User=$BOT_USER
Group=$BOT_GROUP
WorkingDirectory=$BOT_HOME
EnvironmentFile=$CONFIG_DIR/.env
ExecStart=$BOT_HOME/venv/bin/python -m uvicorn app.main:app --host \${APP_HOST:-0.0.0.0} --port \${APP_PORT:-8080}
Restart=on-failure
RestartSec=5
LimitNOFILE=65535

# Безопасность
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/ttsavebot /var/log/ttsavebot
PrivateTmp=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true

# Логирование
StandardOutput=journal
StandardError=journal
SyslogIdentifier=$SERVICE_NAME

[Install]
WantedBy=multi-user.target
EOF
    
    # Перезагружаем systemd и включаем сервис
    systemctl daemon-reload
    systemctl enable "$SERVICE_NAME"
    
    success "Systemd service создан и включен"
}

# Проверка конфигурации
check_configuration() {
    info "Проверка конфигурации..."
    
    if [[ ! -f "$CONFIG_DIR/.env" ]]; then
        error "Файл конфигурации $CONFIG_DIR/.env не найден!"
    fi
    
    # Проверяем обязательные переменные
    source "$CONFIG_DIR/.env"
    
    if [[ -z "$BOT_TOKEN" ]] || [[ "$BOT_TOKEN" == "123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ123456789" ]]; then
        error "BOT_TOKEN не настроен в $CONFIG_DIR/.env"
    fi
    
    if [[ -z "$WEBHOOK_URL" ]] || [[ "$WEBHOOK_URL" == "https://your.domain/bot/webhook" ]]; then
        error "WEBHOOK_URL не настроен в $CONFIG_DIR/.env"
    fi
    
    if [[ -z "$WEBHOOK_SECRET" ]] || [[ "$WEBHOOK_SECRET" == "your_webhook_secret_here" ]]; then
        error "WEBHOOK_SECRET не настроен в $CONFIG_DIR/.env"
    fi
    
    success "Базовая конфигурация проверена"
}

# Проверка опциональных зависимостей
check_optional_deps() {
    info "Проверка опциональных зависимостей..."
    
    # Redis
    if command -v redis-server &> /dev/null; then
        success "Redis найден"
        if systemctl is-active --quiet redis-server; then
            success "Redis запущен"
        else
            warning "Redis установлен, но не запущен. Запустите: sudo systemctl enable --now redis-server"
        fi
    else
        warning "Redis не найден. Будет использована in-memory очередь. Установите: sudo apt-get install redis-server"
    fi
}

# Основная функция
main() {
    echo -e "${BLUE}=== Установка Telegram Video Downloader Bot ===${NC}"
    echo
    
    check_root
    check_requirements
    create_user
    create_directories
    copy_project_files
    setup_python_env
    create_systemd_service
    check_optional_deps
    
    echo
    success "Установка завершена!"
    echo
    echo -e "${YELLOW}ВАЖНЫЕ СЛЕДУЮЩИЕ ШАГИ:${NC}"
    echo "1. Отредактируйте файл конфигурации: $CONFIG_DIR/.env"
    echo "2. Настройте домен и HTTPS для webhook"
    echo "3. Запустите бот: sudo systemctl start $SERVICE_NAME"
    echo "4. Проверьте статус: sudo systemctl status $SERVICE_NAME"
    echo "5. Просмотр логов: sudo journalctl -u $SERVICE_NAME -f"
    echo
    echo -e "${BLUE}Файлы конфигурации:${NC}"
    echo "- Основная конфигурация: $CONFIG_DIR/.env"
    echo "- Systemd service: /etc/systemd/system/${SERVICE_NAME}.service"
    echo "- Рабочая директория: $BOT_HOME"
    echo "- Директория загрузок: /var/lib/ttsavebot/downloads"
    echo
}

# Запуск
main "$@"
