"""Версия приложения с polling для демонстрации."""

import asyncio
import logging
import sys
from contextlib import asynccontextmanager

import structlog
from aiogram import Bot, Dispatcher

from app.bot.handlers import router
from app.config import settings
from app.services.queue import task_queue
from app.services.storage import storage

# Настройка логирования
def setup_logging():
    """Настраивает структурированное логирование."""
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
    )
    
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.JSONRenderer()
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


# Глобальные переменные
bot: Bot
dp: Dispatcher
logger = structlog.get_logger(__name__)


async def queue_worker():
    """Фоновая задача для обработки очереди загрузок."""
    from app.bot.handlers import process_download_task
    
    while True:
        try:
            # Получаем задачу из очереди
            task = await task_queue.get_next_task()
            if task:
                logger.info("Processing task from queue", task_id=task.id, url=task.url)
                # Запускаем обработку задачи
                asyncio.create_task(process_download_task(task.id, bot))
            else:
                # Если задач нет, ждем немного
                await asyncio.sleep(1)
                
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error("Error in queue worker", error=str(e))
            await asyncio.sleep(5)


async def cleanup_worker():
    """Фоновая задача для очистки старых файлов и задач."""
    while True:
        try:
            # Очищаем старые задачи (каждые 6 часов)
            await asyncio.sleep(6 * 3600)
            
            logger.info("Running cleanup tasks")
            
            # Очищаем старые задачи из очереди
            removed_tasks = await task_queue.cleanup_old_tasks()
            
            # Очищаем старые файлы
            removed_files = await storage.cleanup_old_files()
            
            logger.info("Cleanup completed", 
                       removed_tasks=removed_tasks, 
                       removed_files=removed_files)
            
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error("Error in cleanup worker", error=str(e))
            await asyncio.sleep(3600)  # Подождать час перед повтором


async def main():
    """Основная функция приложения."""
    global bot, dp
    
    # Настраиваем логирование
    setup_logging()
    
    logger.info("Starting Telegram Video Downloader Bot (Polling Mode)", 
                bot_token_set=bool(settings.bot_token))
    
    # Инициализация бота и диспетчера
    bot = Bot(token=settings.bot_token)
    dp = Dispatcher()
    
    # Регистрируем роутер
    dp.include_router(router)
    
    # Запускаем фоновые задачи
    queue_task = asyncio.create_task(queue_worker())
    cleanup_task = asyncio.create_task(cleanup_worker())
    
    try:
        logger.info("Bot started successfully, polling for updates...")
        await dp.start_polling(bot, skip_updates=True)
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
    except Exception as e:
        logger.error("Bot error", error=str(e), exc_info=True)
    finally:
        # Shutdown
        logger.info("Shutting down application")
        
        # Отменяем фоновые задачи
        queue_task.cancel()
        cleanup_task.cancel()
        try:
            await queue_task
        except asyncio.CancelledError:
            pass
        try:
            await cleanup_task
        except asyncio.CancelledError:
            pass
        
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
