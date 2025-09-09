#!/usr/bin/env bash

# Скрипт первичной настройки Docker на сервере
# Устанавливает Docker, Docker Compose и настраивает систему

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

# Проверка root
check_root() {
    if [[ $EUID -ne 0 ]]; then
        error "Этот скрипт должен запускаться с правами root (sudo)"
    fi
}

# Определение ОС
detect_os() {
    if [[ -f /etc/os-release ]]; then
        . /etc/os-release
        OS=$ID
        VERSION=$VERSION_ID
    else
        error "Не удалось определить операционную систему"
    fi
    
    info "Обнаружена ОС: $OS $VERSION"
}

# Установка Docker
install_docker() {
    info "Установка Docker..."
    
    # Удаляем старые версии
    apt-get remove -y docker docker-engine docker.io containerd runc 2>/dev/null || true
    
    # Обновляем пакеты
    apt-get update
    
    # Устанавливаем зависимости
    apt-get install -y \
        ca-certificates \
        curl \
        gnupg \
        lsb-release
    
    # Добавляем GPG ключ Docker
    mkdir -p /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    
    # Добавляем репозиторий
    echo \
        "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
        $(lsb_release -cs) stable" | tee /etc/apt/sources.list.d/docker.list > /dev/null
    
    # Устанавливаем Docker
    apt-get update
    apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
    
    # Запускаем Docker
    systemctl enable docker
    systemctl start docker
    
    success "Docker установлен"
}

# Установка Docker Compose (standalone)
install_docker_compose() {
    info "Установка Docker Compose..."
    
    # Получаем последнюю версию
    COMPOSE_VERSION=$(curl -s https://api.github.com/repos/docker/compose/releases/latest | grep -Po '"tag_name": "\K.*?(?=")')
    
    # Скачиваем и устанавливаем
    curl -L "https://github.com/docker/compose/releases/download/${COMPOSE_VERSION}/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
    chmod +x /usr/local/bin/docker-compose
    
    # Создаем симлинк
    ln -sf /usr/local/bin/docker-compose /usr/bin/docker-compose
    
    success "Docker Compose установлен (версия $COMPOSE_VERSION)"
}

# Настройка системы
configure_system() {
    info "Настройка системы..."
    
    # Настройка firewall
    if command -v ufw &> /dev/null; then
        ufw --force enable
        ufw allow 22/tcp
        ufw allow 80/tcp
        ufw allow 443/tcp
        success "UFW настроен"
    fi
    
    # Настройка логротации для Docker
    cat > /etc/logrotate.d/docker << 'EOF'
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
    
    # Настройка лимитов для Docker
    cat > /etc/docker/daemon.json << 'EOF'
{
    "log-driver": "json-file",
    "log-opts": {
        "max-size": "10m",
        "max-file": "3"
    },
    "storage-driver": "overlay2"
}
EOF
    
    systemctl restart docker
    
    success "Система настроена"
}

# Создание пользователя для деплоя
setup_deploy_user() {
    info "Настройка пользователя для деплоя..."
    
    # Создаем пользователя deploy если не существует
    if ! id "deploy" &>/dev/null; then
        adduser --disabled-password --gecos "" deploy
        usermod -aG docker deploy
        usermod -aG sudo deploy
        
        # Настраиваем SSH ключи (опционально)
        mkdir -p /home/deploy/.ssh
        chmod 700 /home/deploy/.ssh
        chown deploy:deploy /home/deploy/.ssh
        
        success "Пользователь deploy создан"
    else
        usermod -aG docker deploy
        warning "Пользователь deploy уже существует"
    fi
}

# Установка дополнительных утилит
install_utilities() {
    info "Установка дополнительных утилит..."
    
    apt-get install -y \
        htop \
        ncdu \
        tree \
        jq \
        wget \
        unzip \
        git \
        nano \
        vim
    
    success "Утилиты установлены"
}

# Тест Docker
test_docker() {
    info "Тестирование Docker..."
    
    if docker run --rm hello-world &> /dev/null; then
        success "Docker работает корректно"
    else
        error "Проблемы с Docker"
    fi
}

# Основная функция
main() {
    echo -e "${BLUE}=== Настройка сервера для Docker развертывания ===${NC}"
    echo
    
    check_root
    detect_os
    
    if [[ "$OS" != "ubuntu" ]]; then
        warning "Скрипт оптимизирован для Ubuntu. Продолжить? (y/N)"
        read -n 1 -r
        if [[ ! $REPLY =~ ^[Yy]$ ]]; then
            exit 0
        fi
    fi
    
    install_docker
    install_docker_compose
    configure_system
    setup_deploy_user
    install_utilities
    test_docker
    
    echo
    success "Сервер настроен для Docker!"
    echo
    echo -e "${YELLOW}Следующие шаги:${NC}"
    echo "1. Скопируйте проект на сервер:"
    echo "   scp -r project/ root@server:/opt/ttsavebot/"
    echo
    echo "2. Настройте конфигурацию:"
    echo "   cd /opt/ttsavebot"
    echo "   cp .env.docker .env"
    echo "   nano .env  # Установите BOT_TOKEN, DOMAIN, etc."
    echo
    echo "3. Разверните бота:"
    echo "   ./scripts/docker-deploy.sh"
    echo
    echo "4. Получите SSL:"
    echo "   ./scripts/docker-deploy.sh ssl"
    echo
    echo -e "${BLUE}Полезные команды:${NC}"
    echo "- Статус: docker-compose ps"
    echo "- Логи: docker-compose logs -f bot"
    echo "- Обновление: ./scripts/docker-deploy.sh update"
    echo
}

# Запуск
main "$@"
