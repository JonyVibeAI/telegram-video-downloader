"""Инлайн-клавиатуры для Telegram бота."""

from typing import Optional

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


class Keyboards:
    """Класс для создания инлайн-клавиатур."""
    
    @staticmethod
    def video_actions(
        original_url: str,
        video_id: str,
        s3_url: Optional[str] = None,
        show_delete: bool = False
    ) -> InlineKeyboardMarkup:
        """
        Создает клавиатуру с действиями для видео.
        
        Args:
            original_url: Оригинальная ссылка на видео
            video_id: ID видео для callback данных
            s3_url: Ссылка на S3 если файл загружен в облако
            show_delete: Показать кнопку удаления
        """
        buttons = []
        
        # Кнопка "Открыть оригинал"
        buttons.append([
            InlineKeyboardButton(
                text="🔗 Открыть оригинал",
                url=original_url
            )
        ])
        
        # Кнопка "Переслать себе"
        buttons.append([
            InlineKeyboardButton(
                text="📤 Переслать себе",
                callback_data=f"forward:{video_id}"
            )
        ])
        
        # Если есть S3 ссылка, добавляем кнопку скачивания
        if s3_url:
            buttons.append([
                InlineKeyboardButton(
                    text="⬇️ Скачать с облака",
                    url=s3_url
                )
            ])
        
        # Кнопка удаления (только если разрешено)
        if show_delete:
            buttons.append([
                InlineKeyboardButton(
                    text="🗑️ Удалить файл",
                    callback_data=f"delete:{video_id}"
                )
            ])
        
        return InlineKeyboardMarkup(inline_keyboard=buttons)
    
    @staticmethod
    def settings_menu(user_id: int) -> InlineKeyboardMarkup:
        """Создает меню настроек пользователя."""
        buttons = [
            [
                InlineKeyboardButton(
                    text="⚙️ Автосжатие",
                    callback_data=f"setting:auto_transcode:{user_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="📏 Максимальное разрешение",
                    callback_data=f"setting:max_resolution:{user_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🌐 Язык интерфейса",
                    callback_data=f"setting:language:{user_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="✅ Готово",
                    callback_data="settings:close"
                )
            ]
        ]
        
        return InlineKeyboardMarkup(inline_keyboard=buttons)
    
    @staticmethod
    def resolution_menu(user_id: int) -> InlineKeyboardMarkup:
        """Создает меню выбора разрешения."""
        resolutions = [
            ("360p", 360),
            ("480p", 480),
            ("720p", 720),
            ("1080p", 1080)
        ]
        
        buttons = []
        for label, value in resolutions:
            buttons.append([
                InlineKeyboardButton(
                    text=label,
                    callback_data=f"resolution:{value}:{user_id}"
                )
            ])
        
        buttons.append([
            InlineKeyboardButton(
                text="⬅️ Назад",
                callback_data=f"settings:menu:{user_id}"
            )
        ])
        
        return InlineKeyboardMarkup(inline_keyboard=buttons)
    
    @staticmethod
    def language_menu(user_id: int) -> InlineKeyboardMarkup:
        """Создает меню выбора языка."""
        languages = [
            ("🇷🇺 Русский", "ru"),
            ("🇺🇸 English", "en")
        ]
        
        buttons = []
        for label, code in languages:
            buttons.append([
                InlineKeyboardButton(
                    text=label,
                    callback_data=f"language:{code}:{user_id}"
                )
            ])
        
        buttons.append([
            InlineKeyboardButton(
                text="⬅️ Назад",
                callback_data=f"settings:menu:{user_id}"
            )
        ])
        
        return InlineKeyboardMarkup(inline_keyboard=buttons)
    
    @staticmethod
    def confirm_delete(video_id: str) -> InlineKeyboardMarkup:
        """Создает клавиатуру подтверждения удаления."""
        buttons = [
            [
                InlineKeyboardButton(
                    text="❌ Да, удалить",
                    callback_data=f"confirm_delete:{video_id}"
                ),
                InlineKeyboardButton(
                    text="✅ Отмена",
                    callback_data="cancel_delete"
                )
            ]
        ]
        
        return InlineKeyboardMarkup(inline_keyboard=buttons)
    
    @staticmethod
    def error_retry(video_id: str, original_url: str) -> InlineKeyboardMarkup:
        """Создает клавиатуру для повторной попытки после ошибки."""
        buttons = [
            [
                InlineKeyboardButton(
                    text="🔄 Попробовать снова",
                    callback_data=f"retry:{video_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🔗 Открыть оригинал",
                    url=original_url
                )
            ]
        ]
        
        return InlineKeyboardMarkup(inline_keyboard=buttons)
    
    @staticmethod
    def processing_status() -> InlineKeyboardMarkup:
        """Создает клавиатуру для статуса обработки."""
        buttons = [
            [
                InlineKeyboardButton(
                    text="⏳ Обрабатывается...",
                    callback_data="processing"
                )
            ]
        ]
        
        return InlineKeyboardMarkup(inline_keyboard=buttons)
    
    @staticmethod
    def help_menu() -> InlineKeyboardMarkup:
        """Создает меню помощи."""
        buttons = [
            [
                InlineKeyboardButton(
                    text="📋 Поддерживаемые сайты",
                    callback_data="help:supported_sites"
                )
            ],
            [
                InlineKeyboardButton(
                    text="❓ Часто задаваемые вопросы",
                    callback_data="help:faq"
                )
            ],
            [
                InlineKeyboardButton(
                    text="⚖️ Условия использования",
                    callback_data="help:terms"
                )
            ],
            [
                InlineKeyboardButton(
                    text="📞 Поддержка",
                    url="https://t.me/your_support_bot"  # Замените на реальную ссылку
                )
            ]
        ]
        
        return InlineKeyboardMarkup(inline_keyboard=buttons)


# Глобальный экземпляр клавиатур
keyboards = Keyboards()
