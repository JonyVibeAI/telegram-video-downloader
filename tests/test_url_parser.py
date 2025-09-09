"""Тесты для парсера URL."""

import pytest

from app.utils.validators import URLValidator, Platform


class TestURLValidator:
    """Тесты для валидатора URL."""
    
    def setup_method(self):
        """Настройка перед каждым тестом."""
        self.validator = URLValidator()
    
    def test_instagram_reel_urls(self):
        """Тест парсинга Instagram Reels URL."""
        test_urls = [
            "https://www.instagram.com/reel/ABC123/",
            "https://instagram.com/reel/ABC123/",
            "http://www.instagram.com/reel/ABC123",
            "instagram.com/reel/ABC123",
            "www.instagram.com/reel/ABC123/",
        ]
        
        for url in test_urls:
            parsed = self.validator.parse_url(url)
            assert parsed is not None, f"Failed to parse: {url}"
            assert parsed.platform == Platform.INSTAGRAM
            assert parsed.video_id == "ABC123"
            assert "instagram.com/reel/ABC123" in parsed.normalized_url
    
    def test_instagram_post_urls(self):
        """Тест парсинга Instagram Post URL (могут быть reels)."""
        test_urls = [
            "https://www.instagram.com/p/XYZ789/",
            "https://instagram.com/p/XYZ789/",
            "instagram.com/p/XYZ789",
        ]
        
        for url in test_urls:
            parsed = self.validator.parse_url(url)
            assert parsed is not None, f"Failed to parse: {url}"
            assert parsed.platform == Platform.INSTAGRAM
            assert parsed.video_id == "XYZ789"
    
    def test_youtube_shorts_urls(self):
        """Тест парсинга YouTube Shorts URL."""
        test_urls = [
            "https://www.youtube.com/shorts/dQw4w9WgXcQ",
            "https://youtube.com/shorts/dQw4w9WgXcQ",
            "http://www.youtube.com/shorts/dQw4w9WgXcQ",
            "youtube.com/shorts/dQw4w9WgXcQ",
        ]
        
        for url in test_urls:
            parsed = self.validator.parse_url(url)
            assert parsed is not None, f"Failed to parse: {url}"
            assert parsed.platform == Platform.YOUTUBE
            assert parsed.video_id == "dQw4w9WgXcQ"
            assert "youtube.com/shorts/dQw4w9WgXcQ" in parsed.normalized_url
    
    def test_youtube_watch_urls(self):
        """Тест парсинга обычных YouTube URL (могут быть shorts)."""
        test_urls = [
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtube.com/watch?v=dQw4w9WgXcQ",
            "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
        ]
        
        for url in test_urls:
            parsed = self.validator.parse_url(url)
            assert parsed is not None, f"Failed to parse: {url}"
            assert parsed.platform == Platform.YOUTUBE
            assert parsed.video_id == "dQw4w9WgXcQ"
    
    def test_youtu_be_urls(self):
        """Тест парсинга youtu.be URL."""
        test_urls = [
            "https://youtu.be/dQw4w9WgXcQ",
            "http://youtu.be/dQw4w9WgXcQ",
            "youtu.be/dQw4w9WgXcQ",
        ]
        
        for url in test_urls:
            parsed = self.validator.parse_url(url)
            assert parsed is not None, f"Failed to parse: {url}"
            assert parsed.platform == Platform.YOUTUBE
            assert parsed.video_id == "dQw4w9WgXcQ"
    
    def test_unsupported_urls(self):
        """Тест неподдерживаемых URL."""
        unsupported_urls = [
            "https://www.tiktok.com/@user/video/123",
            "https://vk.com/video123",
            "https://www.facebook.com/watch/123",
            "https://twitter.com/status/123",
            "https://example.com/video.mp4",
            "not_a_url",
            "",
        ]
        
        for url in unsupported_urls:
            parsed = self.validator.parse_url(url)
            assert parsed is None, f"Should not parse: {url}"
    
    def test_extract_urls_from_text(self):
        """Тест извлечения URL из текста."""
        text = """
        Посмотрите эти видео:
        https://www.instagram.com/reel/ABC123/
        А также это: youtube.com/shorts/XYZ789
        И еще: https://youtu.be/dQw4w9WgXcQ
        """
        
        urls = self.validator.extract_urls_from_text(text)
        assert len(urls) >= 3  # Должно найти минимум 3 URL
        
        # Проверяем что все найденные URL можно распарсить
        parsed_urls = []
        for url in urls:
            parsed = self.validator.parse_url(url)
            if parsed:
                parsed_urls.append(parsed)
        
        assert len(parsed_urls) >= 2  # Минимум 2 поддерживаемых URL
    
    def test_parse_urls_from_text(self):
        """Тест парсинга всех URL из текста."""
        text = """
        Классные видео:
        1. https://www.instagram.com/reel/ABC123/ - смешное
        2. youtube.com/shorts/XYZ789 - познавательное
        3. https://example.com/not-supported - не поддерживается
        """
        
        parsed_urls = self.validator.parse_urls_from_text(text)
        
        # Должно найти минимум 2 поддерживаемых URL
        assert len(parsed_urls) >= 2
        
        # Проверяем платформы
        platforms = {url.platform for url in parsed_urls}
        assert Platform.INSTAGRAM in platforms
        assert Platform.YOUTUBE in platforms
    
    def test_is_supported_url(self):
        """Тест проверки поддержки URL."""
        supported_urls = [
            "https://www.instagram.com/reel/ABC123/",
            "https://youtube.com/shorts/XYZ789",
            "https://youtu.be/dQw4w9WgXcQ",
        ]
        
        unsupported_urls = [
            "https://www.tiktok.com/@user/video/123",
            "https://example.com/video.mp4",
            "not_a_url",
        ]
        
        for url in supported_urls:
            assert self.validator.is_supported_url(url), f"Should support: {url}"
        
        for url in unsupported_urls:
            assert not self.validator.is_supported_url(url), f"Should not support: {url}"
    
    def test_video_id_extraction(self):
        """Тест извлечения ID видео."""
        test_cases = [
            ("https://www.instagram.com/reel/ABC_123-xyz/", "ABC_123-xyz"),
            ("https://youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
            ("https://youtu.be/dQw4w9WgXcQ?t=10", "dQw4w9WgXcQ"),
        ]
        
        for url, expected_id in test_cases:
            parsed = self.validator.parse_url(url)
            assert parsed is not None, f"Failed to parse: {url}"
            assert parsed.video_id == expected_id, f"Wrong ID for {url}: got {parsed.video_id}, expected {expected_id}"
    
    def test_normalization(self):
        """Тест нормализации URL."""
        test_cases = [
            # Instagram
            ("instagram.com/reel/ABC123", "https://www.instagram.com/reel/ABC123/"),
            ("http://instagram.com/reel/ABC123/", "https://www.instagram.com/reel/ABC123/"),
            
            # YouTube
            ("youtube.com/shorts/XYZ789", "https://www.youtube.com/shorts/XYZ789"),
            ("youtu.be/XYZ789", "https://www.youtube.com/shorts/XYZ789"),
        ]
        
        for original_url, expected_normalized in test_cases:
            parsed = self.validator.parse_url(original_url)
            assert parsed is not None, f"Failed to parse: {original_url}"
            assert parsed.normalized_url == expected_normalized, \
                f"Wrong normalization for {original_url}: got {parsed.normalized_url}, expected {expected_normalized}"
