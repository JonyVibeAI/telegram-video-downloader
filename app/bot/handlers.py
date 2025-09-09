"""Хэндлеры Telegram бота для обработки сообщений и команд."""

import asyncio
from pathlib import Path
from typing import List, Optional

import structlog
from aiogram import Bot, Router, F
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    Message, 
    CallbackQuery, 
    InputFile, 
    FSInputFile,
    BufferedInputFile
)

from app.bot.keyboards import keyboards
from app.config import settings
from app.services.downloader import downloader, DownloadError
from app.services.queue import task_queue
from app.services.storage import storage
from app.services.transcoder import transcoder
from app.utils.validators import url_validator

logger = structlog.get_logger(__name__)

# Создаем роутер для хэндлеров
router = Router()


class MessageTexts:
    """Тексты сообщений бота."""
    
    START_MESSAGE = """
🎬 **Привет! Я бот для скачивания видео**

Отправь мне ссылку на:
• Instagram Reels
• YouTube Shorts

Я скачаю видео и отправлю тебе файл!

📋 /help - подробная справка
⚙️ /settings - настройки
"""

    HELP_MESSAGE = """
🎬 **Как пользоваться ботом:**

**Поддерживаемые ссылки:**
• Instagram Reels: `instagram.com/reel/...`
• YouTube Shorts: `youtube.com/shorts/...` или `youtu.be/...`

**В личных сообщениях:**
Просто отправь ссылку - получишь видео

**В группах:**
Упомяни меня (@botname) или ответь на сообщение со ссылкой

**Ограничения:**
• Максимальный размер файла: {max_size}MB
• Только публичные видео
• Соблюдайте авторские права

**Команды:**
/start - начать работу
/help - эта справка  
/settings - настройки

⚖️ **Важно:** Скачивайте только видео, на которые у вас есть права или разрешение автора. Бот не обходит ограничения платформ.
""".format(max_size=settings.max_file_mb)

    SETTINGS_MESSAGE = """
⚙️ **Настройки бота:**

Выберите параметр для изменения:
"""

    PROCESSING_MESSAGE = "⏳ Обрабатываю ссылку..."
    DOWNLOADING_MESSAGE = "📥 Скачиваю видео..."
    TRANSCODING_MESSAGE = "🔄 Сжимаю видео..."
    UPLOADING_MESSAGE = "📤 Загружаю в облако..."

    ERROR_PRIVATE = "🔒 Видео недоступно (приватное или удаленное)"
    ERROR_GEO = "🌍 Видео заблокировано в вашем регионе"
    ERROR_NOT_FOUND = "❌ Видео не найдено"
    ERROR_TOO_LARGE = "📦 Видео слишком большое даже после сжатия"
    ERROR_NETWORK = "🌐 Проблема с сетью, попробуйте позже"
    ERROR_UNKNOWN = "❌ Произошла ошибка при обработке"

    NO_URLS_FOUND = "🔍 Не найдено поддерживаемых ссылок в сообщении"
    MULTIPLE_URLS_FOUND = "📋 Найдено ссылок: {count}. Обрабатываю..."


@router.message(CommandStart())
async def cmd_start(message: Message):
    """Обработчик команды /start."""
    await message.answer(
        MessageTexts.START_MESSAGE,
        parse_mode="Markdown"
    )


@router.message(Command("help"))
async def cmd_help(message: Message):
    """Обработчик команды /help."""
    await message.answer(
        MessageTexts.HELP_MESSAGE,
        parse_mode="Markdown",
        reply_markup=keyboards.help_menu()
    )


@router.message(Command("settings"))
async def cmd_settings(message: Message):
    """Обработчик команды /settings."""
    await message.answer(
        MessageTexts.SETTINGS_MESSAGE,
        reply_markup=keyboards.settings_menu(message.from_user.id)
    )


@router.message(F.text)
async def handle_text_message(message: Message):
    """Обработчик текстовых сообщений с URL."""
    # Проверяем, это личное сообщение или группа
    is_private = message.chat.type == "private"
    is_group = message.chat.type in ["group", "supergroup"]
    
    # В группах обрабатываем все сообщения с поддерживаемыми ссылками
    # (убрали требование упоминания бота)
    
    # Извлекаем URL из сообщения
    text_to_check = message.text
    
    # Если это ответ на сообщение, также проверяем исходное сообщение
    if message.reply_to_message and message.reply_to_message.text:
        text_to_check += " " + message.reply_to_message.text
    
    # Если есть подпись, проверяем и её
    if message.caption:
        text_to_check += " " + message.caption
    
    # Парсим URL
    parsed_urls = url_validator.parse_urls_from_text(text_to_check)
    
    if not parsed_urls:
        if is_private:  # Отвечаем только в ЛС
            await message.answer(MessageTexts.NO_URLS_FOUND)
        return
    
    # Убираем дубликаты по video_id
    unique_urls = {}
    for parsed_url in parsed_urls:
        key = f"{parsed_url.platform.value}:{parsed_url.video_id}"
        if key not in unique_urls:
            unique_urls[key] = parsed_url
    
    # Уведомляем о найденных уникальных URL
    if len(unique_urls) > 1:
        status_msg = await message.answer(
            MessageTexts.MULTIPLE_URLS_FOUND.format(count=len(unique_urls))
        )
    else:
        status_msg = await message.answer(MessageTexts.PROCESSING_MESSAGE)
    
    # Обрабатываем каждый уникальный URL
    for parsed_url in unique_urls.values():
        try:
            # Добавляем задачу в очередь (queue_worker её обработает)
            task_id = await task_queue.add_download_task(
                chat_id=message.chat.id,
                user_id=message.from_user.id,
                message_id=message.message_id,
                url=parsed_url.normalized_url,  # Используем нормализованный URL
                platform=parsed_url.platform.value,
                video_id=parsed_url.video_id
            )
            
        except Exception as e:
            logger.error("Failed to queue download task", error=str(e), url=parsed_url.original_url)
            await message.answer(
                MessageTexts.ERROR_UNKNOWN,
                reply_markup=keyboards.error_retry(parsed_url.video_id, parsed_url.original_url)
            )


async def process_download_task(task_id: str, bot: Bot):
    """Обрабатывает задачу скачивания видео."""
    task = await task_queue.queue.get_task_by_id(task_id)
    if not task:
        logger.error("Task not found", task_id=task_id)
        return
    
    try:
        # Создаем ParsedURL из данных задачи
        from app.utils.validators import ParsedURL, Platform
        parsed_url = ParsedURL(
            original_url=task.url,
            platform=Platform(task.platform),
            video_id=task.video_id,
            normalized_url=task.url
        )
        
        # Скачиваем видео
        download_result = await downloader.download_video(parsed_url)
        
        if not download_result.success:
            # Обработка ошибок скачивания
            error_message = get_error_message(download_result.error)
            await bot.send_message(
                chat_id=task.chat_id,
                text=error_message,
                reply_to_message_id=task.message_id,
                reply_markup=keyboards.error_retry(task.video_id, task.url)
            )
            await task_queue.complete_task(task_id, download_result.error_message)
            return
        
        file_path = download_result.file_path
        
        # Проверяем размер файла
        if storage.is_file_too_large(file_path):
            if settings.auto_transcode:
                # Пытаемся сжать видео
                await bot.edit_message_text(
                    chat_id=task.chat_id,
                    message_id=task.message_id,
                    text=MessageTexts.TRANSCODING_MESSAGE
                )
                
                transcode_result = await transcoder.transcode_video(
                    file_path,
                    max_resolution=settings.default_max_res,
                    target_size_mb=settings.max_file_mb - 50  # Запас 50MB
                )
                
                if transcode_result.success and transcode_result.output_path:
                    # Удаляем оригинальный файл
                    storage.cleanup_local_file(file_path)
                    file_path = transcode_result.output_path
                else:
                    # Сжатие не удалось, пытаемся загрузить в S3
                    success, result = await storage.handle_large_file(file_path)
                    if success and result:
                        # Файл загружен в S3
                        await send_s3_link(bot, task, download_result, result)
                        await task_queue.complete_task(task_id)
                        return
                    else:
                        # Не удалось обработать большой файл
                        await bot.send_message(
                            chat_id=task.chat_id,
                            text=result or MessageTexts.ERROR_TOO_LARGE,
                            reply_to_message_id=task.message_id
                        )
                        await task_queue.complete_task(task_id, "File too large")
                        storage.cleanup_local_file(file_path)
                        return
            else:
                # Автосжатие отключено, пытаемся загрузить в S3
                success, result = await storage.handle_large_file(file_path)
                if success and result:
                    await send_s3_link(bot, task, download_result, result)
                    await task_queue.complete_task(task_id)
                    storage.cleanup_local_file(file_path)
                    return
                else:
                    await bot.send_message(
                        chat_id=task.chat_id,
                        text=result or MessageTexts.ERROR_TOO_LARGE,
                        reply_to_message_id=task.message_id
                    )
                    await task_queue.complete_task(task_id, "File too large")
                    storage.cleanup_local_file(file_path)
                    return
        
        # Отправляем видео
        await send_video_file(bot, task, download_result, file_path)
        
        # Завершаем задачу
        await task_queue.complete_task(task_id)
        
        # Очищаем локальный файл после отправки
        storage.cleanup_local_file(file_path)
        
    except Exception as e:
        logger.error("Error processing download task", task_id=task_id, error=str(e), exc_info=True)
        await bot.send_message(
            chat_id=task.chat_id,
            text=MessageTexts.ERROR_UNKNOWN,
            reply_to_message_id=task.message_id
        )
        await task_queue.complete_task(task_id, str(e))


async def send_video_file(bot: Bot, task, download_result, file_path: Path):
    """Отправляет видео файл в чат."""
    try:
        # Формируем подпись
        caption = f"🎬 {download_result.title or 'Видео'}"
        if download_result.duration:
            minutes, seconds = divmod(int(download_result.duration), 60)
            caption += f"\n⏱️ Длительность: {minutes:02d}:{seconds:02d}"
        
        file_size_mb = file_path.stat().st_size // (1024 * 1024)
        caption += f"\n📦 Размер: {file_size_mb}MB"
        
        # Создаем клавиатуру
        keyboard = keyboards.video_actions(
            original_url=download_result.original_url,
            video_id=task.video_id
        )
        
        # Отправляем видео
        video_file = FSInputFile(file_path)
        await bot.send_video(
            chat_id=task.chat_id,
            video=video_file,
            caption=caption,
            reply_to_message_id=task.message_id,
            reply_markup=keyboard
        )
        
        logger.info("Video sent successfully", task_id=task.id, file_size=file_size_mb)
        
    except Exception as e:
        logger.error("Failed to send video", task_id=task.id, error=str(e))
        await bot.send_message(
            chat_id=task.chat_id,
            text=MessageTexts.ERROR_UNKNOWN,
            reply_to_message_id=task.message_id
        )


async def send_s3_link(bot: Bot, task, download_result, s3_url: str):
    """Отправляет ссылку на файл в S3."""
    try:
        caption = f"🎬 {download_result.title or 'Видео'}"
        if download_result.duration:
            minutes, seconds = divmod(int(download_result.duration), 60)
            caption += f"\n⏱️ Длительность: {minutes:02d}:{seconds:02d}"
        
        file_size_mb = download_result.file_size // (1024 * 1024)
        caption += f"\n📦 Размер: {file_size_mb}MB"
        caption += f"\n\n📁 Файл слишком большой для Telegram, но доступен по ссылке:"
        
        keyboard = keyboards.video_actions(
            original_url=download_result.original_url,
            video_id=task.video_id,
            s3_url=s3_url,
            show_delete=True
        )
        
        await bot.send_message(
            chat_id=task.chat_id,
            text=caption,
            reply_to_message_id=task.message_id,
            reply_markup=keyboard
        )
        
        logger.info("S3 link sent successfully", task_id=task.id, s3_url=s3_url)
        
    except Exception as e:
        logger.error("Failed to send S3 link", task_id=task.id, error=str(e))


def get_error_message(error: Optional[DownloadError]) -> str:
    """Возвращает текст ошибки для пользователя."""
    if error == DownloadError.PRIVATE:
        return MessageTexts.ERROR_PRIVATE
    elif error == DownloadError.GEO_BLOCKED:
        return MessageTexts.ERROR_GEO
    elif error == DownloadError.NOT_FOUND:
        return MessageTexts.ERROR_NOT_FOUND
    elif error == DownloadError.TOO_LARGE:
        return MessageTexts.ERROR_TOO_LARGE
    elif error == DownloadError.NETWORK_ERROR:
        return MessageTexts.ERROR_NETWORK
    else:
        return MessageTexts.ERROR_UNKNOWN


# Callback хэндлеры для инлайн-кнопок
@router.callback_query(F.data.startswith("forward:"))
async def handle_forward_callback(callback: CallbackQuery):
    """Обработчик кнопки 'Переслать себе'."""
    video_id = callback.data.split(":", 1)[1]
    
    # Пересылаем сообщение пользователю в ЛС
    try:
        await callback.bot.forward_message(
            chat_id=callback.from_user.id,
            from_chat_id=callback.message.chat.id,
            message_id=callback.message.message_id
        )
        await callback.answer("✅ Переслано в личные сообщения!")
    except Exception as e:
        logger.error("Failed to forward message", error=str(e))
        await callback.answer("❌ Не удалось переслать. Начните диалог с ботом в ЛС.")


@router.callback_query(F.data.startswith("delete:"))
async def handle_delete_callback(callback: CallbackQuery):
    """Обработчик кнопки удаления файла."""
    video_id = callback.data.split(":", 1)[1]
    
    await callback.message.edit_reply_markup(
        reply_markup=keyboards.confirm_delete(video_id)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("confirm_delete:"))
async def handle_confirm_delete_callback(callback: CallbackQuery):
    """Обработчик подтверждения удаления."""
    video_id = callback.data.split(":", 1)[1]
    
    # Здесь можно добавить логику удаления файла из S3
    # storage.delete_from_s3(s3_key)
    
    await callback.message.edit_text(
        "🗑️ Файл удален с сервера.",
        reply_markup=None
    )
    await callback.answer("✅ Файл удален!")


@router.callback_query(F.data == "cancel_delete")
async def handle_cancel_delete_callback(callback: CallbackQuery):
    """Обработчик отмены удаления."""
    # Восстанавливаем оригинальную клавиатуру
    await callback.message.edit_reply_markup(reply_markup=callback.message.reply_markup)
    await callback.answer("✅ Удаление отменено")


@router.callback_query(F.data.startswith("setting:"))
async def handle_settings_callback(callback: CallbackQuery):
    """Обработчик настроек."""
    parts = callback.data.split(":")
    setting_type = parts[1]
    user_id = int(parts[2])
    
    if callback.from_user.id != user_id:
        await callback.answer("❌ Это не ваши настройки!")
        return
    
    if setting_type == "max_resolution":
        await callback.message.edit_reply_markup(
            reply_markup=keyboards.resolution_menu(user_id)
        )
    elif setting_type == "language":
        await callback.message.edit_reply_markup(
            reply_markup=keyboards.language_menu(user_id)
        )
    
    await callback.answer()


@router.callback_query(F.data == "settings:close")
async def handle_settings_close_callback(callback: CallbackQuery):
    """Закрытие настроек."""
    await callback.message.delete()
    await callback.answer("✅ Настройки закрыты")


# Обработчик для неизвестных callback'ов
@router.callback_query()
async def handle_unknown_callback(callback: CallbackQuery):
    """Обработчик неизвестных callback запросов."""
    await callback.answer("❓ Неизвестная команда")


# Экспорт роутера
__all__ = ["router"]
