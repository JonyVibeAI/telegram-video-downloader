# Telegram Video Downloader Bot - Multi-stage Docker Image

# Базовый образ для всех стадий
FROM python:3.11-slim as base

# Метаданные образа
LABEL maintainer="telegram-video-downloader"
LABEL description="Production-ready Telegram bot for downloading Instagram Reels and YouTube Shorts"
LABEL version="1.0.0"

# Аргументы сборки
ARG DEBIAN_FRONTEND=noninteractive

# Установка системных зависимостей
RUN apt-get update && apt-get install -y \
    # FFmpeg для транскодирования
    ffmpeg \
    # Утилиты для загрузки
    curl \
    wget \
    # Для компиляции некоторых Python пакетов
    gcc \
    g++ \
    # Очистка кэша
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Создание пользователя для безопасности
RUN groupadd -r botuser && \
    useradd -r -g botuser -d /app -s /bin/bash botuser

# Рабочая директория
WORKDIR /app

# Копирование requirements.txt и установка зависимостей Python
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Копирование исходного кода
COPY app/ ./app/
COPY .env.example .

# Создание директорий для данных
RUN mkdir -p /app/downloads /app/logs && \
    chown -R botuser:botuser /app

# Переключение на непривилегированного пользователя
USER botuser

# Переменные окружения по умолчанию
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1
ENV APP_HOST=0.0.0.0
ENV APP_PORT=8080
ENV DOWNLOAD_DIR=/app/downloads
ENV LOG_LEVEL=INFO

# Порт приложения
EXPOSE 8080

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:8080/healthz || exit 1

# Стадия разработки
FROM base as development
USER root
RUN pip install --no-cache-dir pytest pytest-asyncio mypy ruff
USER botuser
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--reload"]

# Продакшн стадия (по умолчанию)
FROM base as production
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
