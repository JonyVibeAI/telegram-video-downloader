"""Сервис транскодирования видео через FFmpeg."""

import asyncio
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import structlog

from app.config import settings

logger = structlog.get_logger(__name__)


@dataclass
class TranscodeResult:
    """Результат транскодирования."""
    success: bool
    output_path: Optional[Path] = None
    original_size: Optional[int] = None
    new_size: Optional[int] = None
    error_message: Optional[str] = None


class VideoTranscoder:
    """Транскодер видео с использованием FFmpeg."""

    def __init__(self):
        self.download_dir = Path(settings.download_dir)
        self.download_dir.mkdir(parents=True, exist_ok=True)

    def _check_ffmpeg(self) -> bool:
        """Проверяет доступность FFmpeg."""
        return shutil.which('ffmpeg') is not None

    def _get_video_info(self, input_path: Path) -> Optional[dict]:
        """Получает информацию о видео через ffprobe."""
        try:
            cmd = [
                'ffprobe',
                '-v', 'quiet',
                '-print_format', 'json',
                '-show_format',
                '-show_streams',
                str(input_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            
            if result.returncode == 0:
                import json
                return json.loads(result.stdout)
            else:
                logger.error("ffprobe failed", error=result.stderr)
                return None
                
        except Exception as e:
            logger.error("Failed to get video info", error=str(e))
            return None

    def _calculate_target_bitrate(self, duration: int, target_size_mb: int) -> int:
        """Вычисляет целевой битрейт для достижения нужного размера файла."""
        if duration <= 0:
            return 1000  # Минимальный битрейт
            
        # Оставляем 10% на аудио
        target_video_bitrate = int((target_size_mb * 8 * 1024 * 1024 * 0.9) / duration)
        
        # Минимальный и максимальный битрейт
        min_bitrate = 100
        max_bitrate = 5000
        
        return max(min_bitrate, min(max_bitrate, target_video_bitrate))

    async def transcode_video(
        self, 
        input_path: Path, 
        max_resolution: Optional[int] = None,
        target_size_mb: Optional[int] = None
    ) -> TranscodeResult:
        """
        Транскодирует видео для соответствия ограничениям Telegram.
        
        Args:
            input_path: Путь к исходному файлу
            max_resolution: Максимальное разрешение по высоте (например, 720)
            target_size_mb: Целевой размер файла в МБ
        """
        if not self._check_ffmpeg():
            return TranscodeResult(
                success=False,
                error_message="FFmpeg not found. Please install FFmpeg."
            )

        logger.info("Starting transcoding", input_path=input_path)
        
        try:
            # Получаем информацию о видео
            video_info = self._get_video_info(input_path)
            if not video_info:
                return TranscodeResult(
                    success=False,
                    error_message="Failed to get video information"
                )

            # Находим видеопоток
            video_stream = None
            for stream in video_info.get('streams', []):
                if stream.get('codec_type') == 'video':
                    video_stream = stream
                    break

            if not video_stream:
                return TranscodeResult(
                    success=False,
                    error_message="No video stream found"
                )

            # Получаем параметры видео
            width = int(video_stream.get('width', 0))
            height = int(video_stream.get('height', 0))
            duration = float(video_info.get('format', {}).get('duration', 0))
            
            original_size = input_path.stat().st_size
            
            # Определяем нужно ли транскодирование
            max_res = max_resolution or settings.default_max_res
            target_mb = target_size_mb or settings.max_file_mb
            
            needs_resize = height > max_res
            needs_size_reduction = original_size > (target_mb * 1024 * 1024)
            
            if not needs_resize and not needs_size_reduction:
                logger.info("No transcoding needed", original_size=original_size)
                return TranscodeResult(
                    success=True,
                    output_path=input_path,
                    original_size=original_size,
                    new_size=original_size
                )

            # Создаем выходной файл
            output_path = input_path.parent / f"transcoded_{input_path.name}"
            
            # Строим команду ffmpeg
            cmd = ['ffmpeg', '-i', str(input_path), '-y']
            
            # Видео кодек
            cmd.extend(['-c:v', 'libx264'])
            
            # Аудио кодек
            cmd.extend(['-c:a', 'aac', '-b:a', '128k'])
            
            # Изменение разрешения если нужно
            if needs_resize:
                # Сохраняем пропорции
                new_height = max_res
                new_width = int(width * new_height / height)
                # Убеждаемся что ширина четная
                new_width = new_width - (new_width % 2)
                cmd.extend(['-vf', f'scale={new_width}:{new_height}'])
                logger.info("Resizing video", original=f"{width}x{height}", new=f"{new_width}x{new_height}")
            
            # Настройки битрейта
            if needs_size_reduction and duration > 0:
                target_bitrate = self._calculate_target_bitrate(int(duration), target_mb - 1)  # -1MB для запаса
                cmd.extend(['-b:v', f'{target_bitrate}k', '-maxrate', f'{target_bitrate * 2}k', '-bufsize', f'{target_bitrate}k'])
                logger.info("Setting target bitrate", bitrate=f"{target_bitrate}k")
            else:
                # Используем CRF для качества
                cmd.extend(['-crf', '23'])
            
            # Дополнительные параметры для совместимости
            cmd.extend([
                '-preset', 'medium',
                '-profile:v', 'high',
                '-level', '4.0',
                '-pix_fmt', 'yuv420p',
                '-movflags', '+faststart',
                str(output_path)
            ])
            
            logger.info("Running ffmpeg", cmd=' '.join(cmd))
            
            # Запускаем ffmpeg
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            stdout, stderr = await process.communicate()
            
            if process.returncode != 0:
                error_msg = stderr.decode('utf-8', errors='ignore')
                logger.error("FFmpeg failed", error=error_msg, return_code=process.returncode)
                return TranscodeResult(
                    success=False,
                    error_message=f"FFmpeg failed: {error_msg}"
                )
            
            # Проверяем результат
            if not output_path.exists():
                return TranscodeResult(
                    success=False,
                    error_message="Output file was not created"
                )
            
            new_size = output_path.stat().st_size
            
            # Проверяем что размер уменьшился или остался в пределах лимита
            if new_size > (target_mb * 1024 * 1024):
                logger.warning("Transcoded file still too large", 
                             new_size=new_size, 
                             target_size=target_mb * 1024 * 1024)
            
            logger.info("Transcoding successful", 
                       original_size=original_size,
                       new_size=new_size,
                       compression_ratio=f"{(1 - new_size/original_size)*100:.1f}%")
            
            return TranscodeResult(
                success=True,
                output_path=output_path,
                original_size=original_size,
                new_size=new_size
            )
            
        except Exception as e:
            logger.error("Transcoding failed", error=str(e), exc_info=True)
            return TranscodeResult(
                success=False,
                error_message=str(e)
            )

    def cleanup_file(self, file_path: Path) -> None:
        """Удаляет файл."""
        try:
            if file_path.exists():
                file_path.unlink()
                logger.info("File cleaned up", path=file_path)
        except Exception as e:
            logger.warning("Failed to cleanup file", path=file_path, error=str(e))


# Глобальный экземпляр транскодера
transcoder = VideoTranscoder()
