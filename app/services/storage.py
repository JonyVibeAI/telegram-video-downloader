"""Сервис управления файлами и S3 хранилищем."""

import hashlib
import mimetypes
from pathlib import Path
from typing import Optional, Tuple
from urllib.parse import urljoin

import structlog

from app.config import settings

logger = structlog.get_logger(__name__)

# Попытка импорта boto3
try:
    import boto3
    from botocore.exceptions import ClientError, NoCredentialsError
    BOTO3_AVAILABLE = True
except ImportError:
    BOTO3_AVAILABLE = False
    logger.warning("boto3 not available, S3 storage disabled")


class StorageService:
    """Сервис управления файлами с поддержкой S3."""
    
    def __init__(self):
        self.local_dir = Path(settings.download_dir)
        self.local_dir.mkdir(parents=True, exist_ok=True)
        
        # S3 клиент
        self.s3_client = None
        self.s3_enabled = False
        
        if settings.has_s3 and BOTO3_AVAILABLE:
            self._init_s3_client()
    
    def _init_s3_client(self):
        """Инициализирует S3 клиент."""
        try:
            self.s3_client = boto3.client(
                's3',
                endpoint_url=settings.s3_endpoint,
                aws_access_key_id=settings.s3_access_key,
                aws_secret_access_key=settings.s3_secret_key
            )
            
            # Проверяем подключение
            self.s3_client.head_bucket(Bucket=settings.s3_bucket)
            self.s3_enabled = True
            logger.info("S3 storage initialized", bucket=settings.s3_bucket)
            
        except Exception as e:
            logger.error("Failed to initialize S3", error=str(e))
            self.s3_enabled = False
    
    def _generate_file_key(self, file_path: Path, prefix: str = "videos") -> str:
        """Генерирует ключ для файла в S3."""
        # Используем хеш файла для уникальности
        file_hash = hashlib.md5(file_path.name.encode()).hexdigest()[:8]
        extension = file_path.suffix
        return f"{prefix}/{file_hash}_{file_path.stem}{extension}"
    
    async def upload_to_s3(self, file_path: Path, key: Optional[str] = None) -> Optional[str]:
        """
        Загружает файл в S3 и возвращает публичный URL.
        
        Args:
            file_path: Путь к файлу для загрузки
            key: Ключ в S3 (если не указан, генерируется автоматически)
            
        Returns:
            Публичный URL файла или None если загрузка не удалась
        """
        if not self.s3_enabled:
            logger.warning("S3 not enabled, cannot upload file")
            return None
        
        if not file_path.exists():
            logger.error("File does not exist", path=file_path)
            return None
        
        try:
            if not key:
                key = self._generate_file_key(file_path)
            
            # Определяем MIME тип
            mime_type, _ = mimetypes.guess_type(str(file_path))
            if not mime_type:
                mime_type = 'application/octet-stream'
            
            # Загружаем файл
            extra_args = {
                'ContentType': mime_type,
                'ACL': 'public-read'  # Делаем файл публично доступным
            }
            
            self.s3_client.upload_file(
                str(file_path),
                settings.s3_bucket,
                key,
                ExtraArgs=extra_args
            )
            
            # Формируем публичный URL
            if settings.s3_endpoint:
                # Для кастомных S3 endpoints
                public_url = f"{settings.s3_endpoint.rstrip('/')}/{settings.s3_bucket}/{key}"
            else:
                # Для AWS S3
                public_url = f"https://{settings.s3_bucket}.s3.amazonaws.com/{key}"
            
            logger.info("File uploaded to S3", path=file_path, key=key, url=public_url)
            return public_url
            
        except Exception as e:
            logger.error("Failed to upload file to S3", path=file_path, error=str(e))
            return None
    
    async def delete_from_s3(self, key: str) -> bool:
        """
        Удаляет файл из S3.
        
        Args:
            key: Ключ файла в S3
            
        Returns:
            True если удаление успешно
        """
        if not self.s3_enabled:
            return False
        
        try:
            self.s3_client.delete_object(Bucket=settings.s3_bucket, Key=key)
            logger.info("File deleted from S3", key=key)
            return True
        except Exception as e:
            logger.error("Failed to delete file from S3", key=key, error=str(e))
            return False
    
    def cleanup_local_file(self, file_path: Path) -> bool:
        """
        Удаляет локальный файл.
        
        Args:
            file_path: Путь к файлу
            
        Returns:
            True если удаление успешно
        """
        try:
            if file_path.exists():
                file_path.unlink()
                logger.info("Local file cleaned up", path=file_path)
                return True
            return False
        except Exception as e:
            logger.error("Failed to cleanup local file", path=file_path, error=str(e))
            return False
    
    def get_file_size(self, file_path: Path) -> int:
        """Возвращает размер файла в байтах."""
        try:
            return file_path.stat().st_size
        except Exception:
            return 0
    
    def is_file_too_large(self, file_path: Path) -> bool:
        """Проверяет, превышает ли файл лимит Telegram."""
        file_size = self.get_file_size(file_path)
        return file_size > settings.max_file_bytes
    
    async def handle_large_file(self, file_path: Path) -> Tuple[bool, Optional[str]]:
        """
        Обрабатывает файл, который слишком большой для Telegram.
        
        Args:
            file_path: Путь к файлу
            
        Returns:
            Tuple (success, url_or_error_message)
        """
        if not self.is_file_too_large(file_path):
            return True, None  # Файл не слишком большой
        
        if self.s3_enabled:
            # Загружаем в S3 и возвращаем ссылку
            public_url = await self.upload_to_s3(file_path)
            if public_url:
                return True, public_url
            else:
                return False, "Не удалось загрузить файл в облачное хранилище"
        else:
            # S3 не настроен
            file_size_mb = self.get_file_size(file_path) // (1024 * 1024)
            return False, f"Файл слишком большой ({file_size_mb}MB), а облачное хранилище не настроено"
    
    def get_temp_file_path(self, prefix: str = "temp", suffix: str = ".mp4") -> Path:
        """Создает путь для временного файла."""
        import tempfile
        import uuid
        
        filename = f"{prefix}_{uuid.uuid4().hex[:8]}{suffix}"
        return self.local_dir / filename
    
    async def cleanup_old_files(self, max_age_hours: int = 24) -> int:
        """
        Удаляет старые локальные файлы.
        
        Args:
            max_age_hours: Максимальный возраст файлов в часах
            
        Returns:
            Количество удаленных файлов
        """
        import time
        
        cutoff_time = time.time() - (max_age_hours * 3600)
        removed_count = 0
        
        try:
            for file_path in self.local_dir.iterdir():
                if file_path.is_file():
                    # Проверяем время модификации файла
                    if file_path.stat().st_mtime < cutoff_time:
                        if self.cleanup_local_file(file_path):
                            removed_count += 1
        except Exception as e:
            logger.error("Failed to cleanup old files", error=str(e))
        
        if removed_count > 0:
            logger.info("Cleaned up old files", count=removed_count)
        
        return removed_count


# Глобальный экземпляр сервиса хранения
storage = StorageService()
