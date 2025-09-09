"""Конфигурация приложения через Pydantic Settings."""

from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Настройки приложения из переменных окружения."""

    # Telegram Bot
    bot_token: str = Field(..., description="Токен Telegram бота")
    webhook_url: str = Field(..., description="URL для webhook")
    webhook_secret: str = Field(..., description="Секрет для webhook")

    # FastAPI
    app_host: str = Field(default="0.0.0.0", description="Хост для FastAPI")
    app_port: int = Field(default=8080, description="Порт для FastAPI")

    # Redis (опционально)
    redis_url: Optional[str] = Field(default=None, description="URL Redis для очереди")

    # Файловое хранилище
    download_dir: Path = Field(
        default="/var/lib/ttsavebot/downloads", description="Директория для загрузок"
    )
    max_file_mb: int = Field(default=1900, description="Максимальный размер файла в МБ")
    default_max_res: int = Field(
        default=720, description="Разрешение по умолчанию для сжатия"
    )
    auto_transcode: bool = Field(
        default=True, description="Автоматическое транскодирование больших файлов"
    )

    # Instagram
    ig_cookies_file: Optional[Path] = Field(
        default=None, description="Путь к файлу cookies для Instagram"
    )

    # S3 (опционально)
    s3_endpoint: Optional[str] = Field(default=None, description="S3 endpoint")
    s3_bucket: Optional[str] = Field(default=None, description="S3 bucket")
    s3_access_key: Optional[str] = Field(default=None, description="S3 access key")
    s3_secret_key: Optional[str] = Field(default=None, description="S3 secret key")

    # Логирование
    log_level: str = Field(default="INFO", description="Уровень логирования")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False

    @property
    def max_file_bytes(self) -> int:
        """Максимальный размер файла в байтах."""
        return self.max_file_mb * 1024 * 1024

    @property
    def has_redis(self) -> bool:
        """Проверка доступности Redis."""
        return self.redis_url is not None

    @property
    def has_s3(self) -> bool:
        """Проверка настроенности S3."""
        return all([self.s3_endpoint, self.s3_bucket, self.s3_access_key, self.s3_secret_key])

    @property
    def has_ig_cookies(self) -> bool:
        """Проверка наличия cookies для Instagram."""
        return self.ig_cookies_file is not None and self.ig_cookies_file.exists()


# Глобальная конфигурация
settings = Settings()
