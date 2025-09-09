"""Валидаторы и парсеры URL для Instagram и YouTube."""

import re
from enum import Enum
from typing import List, Optional, Tuple
from urllib.parse import urlparse


class Platform(Enum):
    """Поддерживаемые платформы."""
    INSTAGRAM = "instagram"
    YOUTUBE = "youtube"


class ParsedURL:
    """Распознанный и нормализованный URL."""
    
    def __init__(self, original_url: str, platform: Platform, video_id: str, normalized_url: str):
        self.original_url = original_url
        self.platform = platform
        self.video_id = video_id
        self.normalized_url = normalized_url

    def __str__(self) -> str:
        return f"{self.platform.value}:{self.video_id}"


class URLValidator:
    """Валидатор и парсер URL для поддерживаемых платформ."""

    # Instagram Reels patterns
    INSTAGRAM_PATTERNS = [
        # https://www.instagram.com/reel/ABC123/ or /reels/ABC123/
        r'(?:https?://)?(?:www\.)?instagram\.com/reels?/([A-Za-z0-9_-]+)/?',
        # https://instagram.com/reel/ABC123/ or /reels/ABC123/
        r'(?:https?://)?instagram\.com/reels?/([A-Za-z0-9_-]+)/?',
        # https://www.instagram.com/p/ABC123/ (posts that might be reels)
        r'(?:https?://)?(?:www\.)?instagram\.com/p/([A-Za-z0-9_-]+)/?',
        # https://instagram.com/p/ABC123/
        r'(?:https?://)?instagram\.com/p/([A-Za-z0-9_-]+)/?',
    ]

    # YouTube Shorts patterns
    YOUTUBE_PATTERNS = [
        # https://youtube.com/shorts/ABC123
        r'(?:https?://)?(?:www\.)?youtube\.com/shorts/([A-Za-z0-9_-]+)',
        # https://youtu.be/ABC123
        r'(?:https?://)?youtu\.be/([A-Za-z0-9_-]+)',
        # https://www.youtube.com/watch?v=ABC123 (might be shorts)
        r'(?:https?://)?(?:www\.)?youtube\.com/watch\?v=([A-Za-z0-9_-]+)',
        # https://m.youtube.com/watch?v=ABC123
        r'(?:https?://)?m\.youtube\.com/watch\?v=([A-Za-z0-9_-]+)',
    ]

    def __init__(self):
        # Компилируем паттерны для производительности
        self.instagram_regexes = [re.compile(pattern, re.IGNORECASE) for pattern in self.INSTAGRAM_PATTERNS]
        self.youtube_regexes = [re.compile(pattern, re.IGNORECASE) for pattern in self.YOUTUBE_PATTERNS]

    def extract_urls_from_text(self, text: str) -> List[str]:
        """Извлекает все URL из текста."""
        # Простой паттерн для поиска URL
        url_pattern = r'https?://[^\s<>"{}|\\^`\[\]]+|(?:www\.)?[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z]{2,})+/\S*'
        urls = re.findall(url_pattern, text, re.IGNORECASE)
        
        # Также ищем URL без протокола для Instagram и YouTube
        domain_pattern = r'(?:instagram\.com|youtube\.com|youtu\.be)/[^\s<>"{}|\\^`\[\]]+'
        domain_urls = re.findall(domain_pattern, text, re.IGNORECASE)
        
        # Добавляем протокол к URL без него
        for url in domain_urls:
            if not url.startswith(('http://', 'https://')):
                urls.append(f'https://{url}')
        
        return list(set(urls))  # Убираем дубликаты

    def parse_url(self, url: str) -> Optional[ParsedURL]:
        """Парсит URL и возвращает ParsedURL если поддерживается."""
        # Нормализуем URL
        if not url.startswith(('http://', 'https://')):
            url = f'https://{url}'

        # Проверяем Instagram
        for regex in self.instagram_regexes:
            match = regex.search(url)
            if match:
                video_id = match.group(1)
                # Нормализуем к /reel/ (единственное число)
                normalized_url = f'https://www.instagram.com/reel/{video_id}/'
                return ParsedURL(url, Platform.INSTAGRAM, video_id, normalized_url)

        # Проверяем YouTube
        for regex in self.youtube_regexes:
            match = regex.search(url)
            if match:
                video_id = match.group(1)
                # Для YouTube Shorts используем shorts URL
                normalized_url = f'https://www.youtube.com/shorts/{video_id}'
                return ParsedURL(url, Platform.YOUTUBE, video_id, normalized_url)

        return None

    def parse_urls_from_text(self, text: str) -> List[ParsedURL]:
        """Извлекает и парсит все поддерживаемые URL из текста."""
        urls = self.extract_urls_from_text(text)
        parsed_urls = []
        
        for url in urls:
            parsed = self.parse_url(url)
            if parsed:
                parsed_urls.append(parsed)
        
        return parsed_urls

    def is_supported_url(self, url: str) -> bool:
        """Проверяет, поддерживается ли URL."""
        return self.parse_url(url) is not None


# Глобальный экземпляр валидатора
url_validator = URLValidator()
