"""Сервис загрузки видео через yt-dlp."""

import json
import os
import tempfile
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Dict, Optional

import structlog
import yt_dlp

from app.config import settings
from app.utils.validators import ParsedURL, Platform

logger = structlog.get_logger(__name__)


class DownloadError(Enum):
    """Типы ошибок загрузки."""
    PRIVATE = "private"
    GEO_BLOCKED = "geo_blocked"
    DRM_PROTECTED = "drm_protected"
    NOT_FOUND = "not_found"
    TOO_LARGE = "too_large"
    NETWORK_ERROR = "network_error"
    UNKNOWN = "unknown"


@dataclass
class DownloadResult:
    """Результат загрузки видео."""
    success: bool
    file_path: Optional[Path] = None
    title: Optional[str] = None
    duration: Optional[int] = None  # в секундах
    file_size: Optional[int] = None  # в байтах
    source_url: Optional[str] = None
    original_url: Optional[str] = None
    error: Optional[DownloadError] = None
    error_message: Optional[str] = None


class VideoDownloader:
    """Загрузчик видео с поддержкой Instagram и YouTube."""

    def __init__(self):
        self.download_dir = Path(settings.download_dir)
        self.download_dir.mkdir(parents=True, exist_ok=True)
        
        # Базовые опции yt-dlp
        self.base_opts = {
            'format': 'best[ext=mp4]/best',
            'outtmpl': str(self.download_dir / '%(extractor)s_%(id)s_%(timestamp)s.%(ext)s'),
            'writeinfojson': False,
            'writesubtitles': False,
            'writeautomaticsub': False,
            'ignoreerrors': False,
            'no_warnings': True,
            'extractaudio': False,
            'audioformat': 'aac',
            'embed_subs': False,
        }

    def _get_instagram_opts(self) -> Dict:
        """Опции для Instagram."""
        opts = self.base_opts.copy()
        
        # Добавляем cookies если доступны
        if settings.has_ig_cookies:
            opts['cookiefile'] = str(settings.ig_cookies_file)
            
        # Специфичные для Instagram опции
        opts.update({
            'format': 'best[ext=mp4]/best',
            'http_headers': {
                'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.0 Mobile/15E148 Safari/604.1'
            }
        })
        
        return opts

    def _get_youtube_opts(self) -> Dict:
        """Опции для YouTube."""
        opts = self.base_opts.copy()
        
        # Специфичные для YouTube опции - используем самый гибкий формат
        opts.update({
            'format': 'best[height<=1080]/best',
        })
        
        return opts

    def _classify_error(self, error_msg: str) -> DownloadError:
        """Классифицирует ошибку yt-dlp."""
        error_lower = error_msg.lower()
        
        if any(keyword in error_lower for keyword in ['private', 'not available', 'blocked']):
            return DownloadError.PRIVATE
        elif any(keyword in error_lower for keyword in ['geo', 'location', 'country']):
            return DownloadError.GEO_BLOCKED
        elif any(keyword in error_lower for keyword in ['drm', 'protected', 'copyright']):
            return DownloadError.DRM_PROTECTED
        elif any(keyword in error_lower for keyword in ['not found', '404', 'does not exist']):
            return DownloadError.NOT_FOUND
        elif any(keyword in error_lower for keyword in ['too large', 'file size', 'exceeded']):
            return DownloadError.TOO_LARGE
        elif any(keyword in error_lower for keyword in ['network', 'connection', 'timeout']):
            return DownloadError.NETWORK_ERROR
        elif any(keyword in error_lower for keyword in ['format is not available', 'requested format', 'no video formats']):
            return DownloadError.NOT_FOUND
        else:
            return DownloadError.UNKNOWN

    async def download_video(self, parsed_url: ParsedURL) -> DownloadResult:
        """Загружает видео по распознанному URL."""
        logger.info("Starting download", url=parsed_url.original_url, platform=parsed_url.platform.value)
        
        try:
            # Выбираем опции в зависимости от платформы
            if parsed_url.platform == Platform.INSTAGRAM:
                ydl_opts = self._get_instagram_opts()
            elif parsed_url.platform == Platform.YOUTUBE:
                ydl_opts = self._get_youtube_opts()
            else:
                return DownloadResult(
                    success=False,
                    error=DownloadError.UNKNOWN,
                    error_message=f"Unsupported platform: {parsed_url.platform}"
                )

            # Проверяем размер файла перед загрузкой
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                try:
                    # Получаем информацию о видео
                    info = ydl.extract_info(parsed_url.normalized_url, download=False)
                    
                    # Проверяем размер файла
                    filesize = info.get('filesize') or info.get('filesize_approx')
                    if filesize and filesize > settings.max_file_bytes:
                        logger.warning("File too large", size=filesize, max_size=settings.max_file_bytes)
                        return DownloadResult(
                            success=False,
                            error=DownloadError.TOO_LARGE,
                            error_message=f"File size {filesize // (1024*1024)}MB exceeds limit {settings.max_file_mb}MB"
                        )

                    # Загружаем видео
                    info = ydl.extract_info(parsed_url.normalized_url, download=True)
                    
                    # Получаем путь к загруженному файлу
                    filename = ydl.prepare_filename(info)
                    file_path = Path(filename)
                    
                    # Проверяем, что файл действительно загружен
                    if not file_path.exists():
                        # Иногда yt-dlp меняет расширение
                        possible_files = list(self.download_dir.glob(f"*{parsed_url.video_id}*"))
                        if possible_files:
                            file_path = possible_files[0]
                        else:
                            return DownloadResult(
                                success=False,
                                error=DownloadError.UNKNOWN,
                                error_message="Downloaded file not found"
                            )

                    # Получаем размер файла
                    file_size = file_path.stat().st_size
                    
                    # Проверяем размер после загрузки
                    if file_size > settings.max_file_bytes:
                        logger.warning("Downloaded file too large", size=file_size, path=file_path)
                        # Не удаляем файл, возможно понадобится для транскодирования
                        
                    logger.info("Download successful", 
                              path=file_path, 
                              size=file_size, 
                              title=info.get('title', 'Unknown'))

                    return DownloadResult(
                        success=True,
                        file_path=file_path,
                        title=info.get('title'),
                        duration=info.get('duration'),
                        file_size=file_size,
                        source_url=parsed_url.normalized_url,
                        original_url=parsed_url.original_url
                    )

                except yt_dlp.DownloadError as e:
                    error_type = self._classify_error(str(e))
                    logger.error("yt-dlp download error", error=str(e), error_type=error_type.value)
                    
                    return DownloadResult(
                        success=False,
                        error=error_type,
                        error_message=str(e),
                        original_url=parsed_url.original_url
                    )

        except Exception as e:
            logger.error("Unexpected download error", error=str(e), exc_info=True)
            return DownloadResult(
                success=False,
                error=DownloadError.UNKNOWN,
                error_message=str(e),
                original_url=parsed_url.original_url
            )

    def cleanup_file(self, file_path: Path) -> None:
        """Удаляет загруженный файл."""
        try:
            if file_path.exists():
                file_path.unlink()
                logger.info("File cleaned up", path=file_path)
        except Exception as e:
            logger.warning("Failed to cleanup file", path=file_path, error=str(e))


# Глобальный экземпляр загрузчика
downloader = VideoDownloader()
