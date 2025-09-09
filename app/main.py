"""Основное FastAPI приложение с Telegram webhook."""

import asyncio
import logging
import sys
from contextlib import asynccontextmanager

import structlog
import uvicorn
from aiogram import Bot, Dispatcher
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web
from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import JSONResponse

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


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Управление жизненным циклом приложения."""
    global bot, dp
    
    # Startup
    logger.info("Starting application", 
                bot_token_set=bool(settings.bot_token),
                webhook_url=settings.webhook_url)
    
    # Инициализация бота и диспетчера
    bot = Bot(token=settings.bot_token)
    dp = Dispatcher()
    
    # Регистрируем роутер
    dp.include_router(router)
    
    # Устанавливаем webhook
    await setup_webhook()
    
    # Запускаем фоновые задачи
    cleanup_task = asyncio.create_task(cleanup_worker())
    
    try:
        yield
    finally:
        # Shutdown
        logger.info("Shutting down application")
        
        # Отменяем фоновые задачи
        cleanup_task.cancel()
        try:
            await cleanup_task
        except asyncio.CancelledError:
            pass
        
        # Удаляем webhook
        await bot.delete_webhook(drop_pending_updates=True)
        await bot.session.close()


async def setup_webhook():
    """Устанавливает webhook для бота."""
    try:
        webhook_info = await bot.get_webhook_info()
        
        if webhook_info.url != settings.webhook_url:
            logger.info("Setting up webhook", url=settings.webhook_url)
            await bot.set_webhook(
                url=settings.webhook_url,
                secret_token=settings.webhook_secret,
                drop_pending_updates=True
            )
            logger.info("Webhook set successfully")
        else:
            logger.info("Webhook already configured")
            
    except Exception as e:
        logger.error("Failed to setup webhook", error=str(e))
        raise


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


# Создание FastAPI приложения
app = FastAPI(
    title="Telegram Video Downloader Bot",
    description="Bot for downloading Instagram Reels and YouTube Shorts",
    version="1.0.0",
    lifespan=lifespan
)


@app.get("/")
async def root():
    """Корневой эндпоинт."""
    return {"message": "Telegram Video Downloader Bot is running"}


@app.get("/healthz")
async def health_check():
    """Проверка здоровья приложения."""
    try:
        # Проверяем доступность бота
        if bot:
            me = await bot.get_me()
            bot_status = {"username": me.username, "id": me.id}
        else:
            bot_status = {"error": "Bot not initialized"}
        
        # Проверяем очередь задач
        try:
            # Простая проверка - получаем задачи пользователя 0 (не существует)
            await task_queue.get_user_tasks(0)
            queue_status = "ok"
        except Exception as e:
            queue_status = f"error: {str(e)}"
        
        # Проверяем хранилище
        storage_status = {
            "download_dir_exists": settings.download_dir.exists(),
            "s3_enabled": storage.s3_enabled if hasattr(storage, 's3_enabled') else False
        }
        
        return {
            "status": "healthy",
            "bot": bot_status,
            "queue": queue_status,
            "storage": storage_status,
            "settings": {
                "max_file_mb": settings.max_file_mb,
                "auto_transcode": settings.auto_transcode,
                "has_redis": settings.has_redis,
                "has_s3": settings.has_s3
            }
        }
        
    except Exception as e:
        logger.error("Health check failed", error=str(e))
        return JSONResponse(
            status_code=500,
            content={"status": "unhealthy", "error": str(e)}
        )


@app.post("/bot/webhook")
async def webhook_handler(request: Request):
    """Обработчик webhook от Telegram."""
    try:
        # Проверяем секретный токен
        secret_token = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
        if secret_token != settings.webhook_secret:
            logger.warning("Invalid webhook secret token", 
                          received=secret_token, 
                          expected=settings.webhook_secret)
            raise HTTPException(status_code=401, detail="Unauthorized")
        
        # Получаем данные
        body = await request.body()
        
        # Обрабатываем обновление
        update = await dp.feed_raw_update(bot, body.decode('utf-8'))
        
        return {"status": "ok"}
        
    except Exception as e:
        logger.error("Webhook handler error", error=str(e), exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/stats")
async def get_stats():
    """Получить статистику бота."""
    try:
        # Здесь можно добавить сбор статистики
        # Например, количество обработанных задач, активных пользователей и т.д.
        
        return {
            "status": "ok",
            "message": "Statistics endpoint - implement as needed"
        }
        
    except Exception as e:
        logger.error("Stats endpoint error", error=str(e))
        return JSONResponse(
            status_code=500,
            content={"error": str(e)}
        )


# Обработчик ошибок
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Глобальный обработчик исключений."""
    logger.error("Unhandled exception", 
                error=str(exc), 
                path=request.url.path,
                method=request.method,
                exc_info=True)
    
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error"}
    )


def main():
    """Точка входа в приложение."""
    # Настраиваем логирование
    setup_logging()
    
    logger.info("Starting Telegram Video Downloader Bot",
                host=settings.app_host,
                port=settings.app_port,
                log_level=settings.log_level)
    
    # Запускаем сервер
    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        log_level=settings.log_level.lower(),
        access_log=True,
        reload=False  # В продакшне не используем reload
    )


if __name__ == "__main__":
    main()
