"""Тесты для пайплайна обработки видео с мок-объектами."""

import pytest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.downloader import DownloadResult, DownloadError
from app.services.transcoder import TranscodeResult
from app.services.queue import QueueTask, TaskStatus
from app.utils.validators import ParsedURL, Platform


class TestDownloadPipeline:
    """Тесты для пайплайна загрузки и обработки видео."""
    
    @pytest.fixture
    def sample_parsed_url(self):
        """Тестовый ParsedURL."""
        return ParsedURL(
            original_url="https://instagram.com/reel/ABC123/",
            platform=Platform.INSTAGRAM,
            video_id="ABC123",
            normalized_url="https://www.instagram.com/reel/ABC123/"
        )
    
    @pytest.fixture
    def sample_task(self):
        """Тестовая задача."""
        return QueueTask(
            id="test-task-123",
            chat_id=-1001234567890,
            user_id=123456789,
            message_id=42,
            url="https://instagram.com/reel/ABC123/",
            platform="instagram",
            video_id="ABC123"
        )
    
    @pytest.fixture
    def mock_file_path(self, tmp_path):
        """Мок файла."""
        file_path = tmp_path / "test_video.mp4"
        file_path.write_bytes(b"fake video content")
        return file_path
    
    @pytest.mark.asyncio
    async def test_successful_download_small_file(self, sample_parsed_url, mock_file_path):
        """Тест успешной загрузки маленького файла."""
        from app.services.downloader import VideoDownloader
        
        # Мокаем yt-dlp
        with patch('yt_dlp.YoutubeDL') as mock_ydl_class:
            mock_ydl = MagicMock()
            mock_ydl_class.return_value.__enter__.return_value = mock_ydl
            
            # Настраиваем мок для extract_info
            mock_info = {
                'title': 'Test Video',
                'duration': 30,
                'filesize': 1024 * 1024,  # 1MB
            }
            mock_ydl.extract_info.return_value = mock_info
            mock_ydl.prepare_filename.return_value = str(mock_file_path)
            
            downloader = VideoDownloader()
            result = await downloader.download_video(sample_parsed_url)
            
            assert result.success is True
            assert result.file_path == mock_file_path
            assert result.title == 'Test Video'
            assert result.duration == 30
            assert result.error is None
    
    @pytest.mark.asyncio
    async def test_download_file_too_large(self, sample_parsed_url):
        """Тест загрузки слишком большого файла."""
        from app.services.downloader import VideoDownloader
        
        with patch('yt_dlp.YoutubeDL') as mock_ydl_class:
            mock_ydl = MagicMock()
            mock_ydl_class.return_value.__enter__.return_value = mock_ydl
            
            # Файл слишком большой
            mock_info = {
                'title': 'Large Video',
                'duration': 300,
                'filesize': 2000 * 1024 * 1024,  # 2GB
            }
            mock_ydl.extract_info.return_value = mock_info
            
            downloader = VideoDownloader()
            result = await downloader.download_video(sample_parsed_url)
            
            assert result.success is False
            assert result.error == DownloadError.TOO_LARGE
    
    @pytest.mark.asyncio
    async def test_download_private_video(self, sample_parsed_url):
        """Тест загрузки приватного видео."""
        from app.services.downloader import VideoDownloader
        import yt_dlp
        
        with patch('yt_dlp.YoutubeDL') as mock_ydl_class:
            mock_ydl = MagicMock()
            mock_ydl_class.return_value.__enter__.return_value = mock_ydl
            
            # Симулируем ошибку приватного видео
            mock_ydl.extract_info.side_effect = yt_dlp.DownloadError("Video is private")
            
            downloader = VideoDownloader()
            result = await downloader.download_video(sample_parsed_url)
            
            assert result.success is False
            assert result.error == DownloadError.PRIVATE
    
    @pytest.mark.asyncio
    async def test_successful_transcoding(self, mock_file_path, tmp_path):
        """Тест успешного транскодирования."""
        from app.services.transcoder import VideoTranscoder
        
        output_path = tmp_path / "transcoded_video.mp4"
        output_path.write_bytes(b"transcoded video content")
        
        with patch('shutil.which', return_value='/usr/bin/ffmpeg'), \
             patch('subprocess.run') as mock_run, \
             patch('asyncio.create_subprocess_exec') as mock_subprocess:
            
            # Мок для ffprobe (получение информации о видео)
            mock_run.return_value.returncode = 0
            mock_run.return_value.stdout = '''
            {
                "streams": [
                    {
                        "codec_type": "video",
                        "width": 1920,
                        "height": 1080
                    }
                ],
                "format": {
                    "duration": "60.0"
                }
            }
            '''
            
            # Мок для ffmpeg процесса
            mock_process = AsyncMock()
            mock_process.returncode = 0
            mock_process.communicate.return_value = (b"", b"")
            mock_subprocess.return_value = mock_process
            
            transcoder = VideoTranscoder()
            result = await transcoder.transcode_video(mock_file_path, max_resolution=720)
            
            assert result.success is True
            assert result.original_size == len(b"fake video content")
    
    @pytest.mark.asyncio
    async def test_transcoding_ffmpeg_not_found(self, mock_file_path):
        """Тест транскодирования без FFmpeg."""
        from app.services.transcoder import VideoTranscoder
        
        with patch('shutil.which', return_value=None):
            transcoder = VideoTranscoder()
            result = await transcoder.transcode_video(mock_file_path)
            
            assert result.success is False
            assert "FFmpeg not found" in result.error_message
    
    @pytest.mark.asyncio
    async def test_queue_task_lifecycle(self):
        """Тест жизненного цикла задачи в очереди."""
        from app.services.queue import InMemoryQueue
        
        queue = InMemoryQueue()
        
        # Создаем задачу
        task = QueueTask(
            id="test-task",
            chat_id=123,
            user_id=456,
            message_id=789,
            url="https://instagram.com/reel/ABC123/",
            platform="instagram",
            video_id="ABC123"
        )
        
        # Добавляем в очередь
        success = await queue.add_task(task)
        assert success is True
        
        # Получаем задачу
        retrieved_task = await queue.get_task()
        assert retrieved_task is not None
        assert retrieved_task.id == task.id
        assert retrieved_task.status == TaskStatus.PROCESSING
        
        # Завершаем задачу
        retrieved_task.status = TaskStatus.COMPLETED
        success = await queue.update_task(retrieved_task)
        assert success is True
        
        # Проверяем статус
        final_task = await queue.get_task_by_id(task.id)
        assert final_task.status == TaskStatus.COMPLETED
    
    @pytest.mark.asyncio
    async def test_storage_large_file_handling(self, mock_file_path):
        """Тест обработки больших файлов через хранилище."""
        from app.services.storage import StorageService
        
        with patch.object(StorageService, 'is_file_too_large', return_value=True), \
             patch.object(StorageService, 'upload_to_s3', return_value="https://s3.example.com/video.mp4") as mock_upload:
            
            storage = StorageService()
            storage.s3_enabled = True
            
            success, result = await storage.handle_large_file(mock_file_path)
            
            assert success is True
            assert result == "https://s3.example.com/video.mp4"
            mock_upload.assert_called_once_with(mock_file_path)
    
    @pytest.mark.asyncio
    async def test_storage_large_file_no_s3(self, mock_file_path):
        """Тест обработки больших файлов без S3."""
        from app.services.storage import StorageService
        
        with patch.object(StorageService, 'is_file_too_large', return_value=True):
            storage = StorageService()
            storage.s3_enabled = False
            
            success, result = await storage.handle_large_file(mock_file_path)
            
            assert success is False
            assert "облачное хранилище не настроено" in result
    
    def test_url_validation_edge_cases(self):
        """Тест валидации URL в граничных случаях."""
        from app.utils.validators import URLValidator
        
        validator = URLValidator()
        
        # Тест с параметрами URL
        url_with_params = "https://youtube.com/shorts/ABC123?feature=share"
        parsed = validator.parse_url(url_with_params)
        assert parsed is not None
        assert parsed.video_id == "ABC123"
        
        # Тест с якорем
        url_with_anchor = "https://instagram.com/reel/XYZ789/#anchor"
        parsed = validator.parse_url(url_with_anchor)
        assert parsed is not None
        assert parsed.video_id == "XYZ789"
        
        # Тест с очень длинным ID
        long_id = "A" * 50
        long_url = f"https://instagram.com/reel/{long_id}/"
        parsed = validator.parse_url(long_url)
        assert parsed is not None
        assert parsed.video_id == long_id
    
    @pytest.mark.asyncio
    async def test_cleanup_operations(self, tmp_path):
        """Тест операций очистки."""
        from app.services.queue import InMemoryQueue
        from app.services.storage import StorageService
        import time
        
        # Тест очистки очереди
        queue = InMemoryQueue()
        
        # Создаем старую завершенную задачу
        old_task = QueueTask(
            id="old-task",
            chat_id=123,
            user_id=456,
            message_id=789,
            url="https://test.com",
            platform="test",
            video_id="test",
            status=TaskStatus.COMPLETED,
            created_at=time.time() - 48 * 3600  # 48 часов назад
        )
        
        await queue.add_task(old_task)
        removed_count = await queue.cleanup_old_tasks(max_age_hours=24)
        assert removed_count == 1
        
        # Тест очистки файлов
        storage = StorageService()
        storage.local_dir = tmp_path
        
        # Создаем старый файл
        old_file = tmp_path / "old_video.mp4"
        old_file.write_bytes(b"old content")
        
        # Устанавливаем старое время модификации
        old_time = time.time() - 48 * 3600
        old_file.touch(times=(old_time, old_time))
        
        removed_files = await storage.cleanup_old_files(max_age_hours=24)
        assert removed_files == 1
        assert not old_file.exists()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
