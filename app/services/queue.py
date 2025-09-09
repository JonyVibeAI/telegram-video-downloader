"""Сервис очереди задач с поддержкой Redis и fallback на in-memory."""

import asyncio
import json
import time
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Dict, List, Optional, Set
from uuid import uuid4

import structlog

from app.config import settings

logger = structlog.get_logger(__name__)

# Попытка импорта Redis
try:
    import redis.asyncio as redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    logger.warning("Redis not available, using in-memory queue")


class TaskStatus(Enum):
    """Статусы задач."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class QueueTask:
    """Задача в очереди."""
    id: str
    chat_id: int
    user_id: int
    message_id: int
    url: str
    platform: str
    video_id: str
    status: TaskStatus = TaskStatus.PENDING
    created_at: float = 0
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    error_message: Optional[str] = None
    retry_count: int = 0
    max_retries: int = 3

    def __post_init__(self):
        if self.created_at == 0:
            self.created_at = time.time()


class BaseQueue:
    """Базовый класс для очереди."""
    
    async def add_task(self, task: QueueTask) -> bool:
        """Добавляет задачу в очередь."""
        raise NotImplementedError
    
    async def get_task(self) -> Optional[QueueTask]:
        """Получает задачу из очереди."""
        raise NotImplementedError
    
    async def update_task(self, task: QueueTask) -> bool:
        """Обновляет статус задачи."""
        raise NotImplementedError
    
    async def get_task_by_id(self, task_id: str) -> Optional[QueueTask]:
        """Получает задачу по ID."""
        raise NotImplementedError
    
    async def get_user_tasks(self, user_id: int) -> List[QueueTask]:
        """Получает все задачи пользователя."""
        raise NotImplementedError
    
    async def cleanup_old_tasks(self, max_age_hours: int = 24) -> int:
        """Удаляет старые задачи."""
        raise NotImplementedError


class InMemoryQueue(BaseQueue):
    """In-memory очередь как fallback."""
    
    def __init__(self):
        self.tasks: Dict[str, QueueTask] = {}
        self.pending_queue: List[str] = []
        self.processing: Set[str] = set()
        self.user_semaphores: Dict[int, asyncio.Semaphore] = {}
        self._lock = asyncio.Lock()
    
    def _get_user_semaphore(self, user_id: int) -> asyncio.Semaphore:
        """Получает семафор для пользователя (ограничение параллельных задач)."""
        if user_id not in self.user_semaphores:
            self.user_semaphores[user_id] = asyncio.Semaphore(2)  # Максимум 2 задачи на пользователя
        return self.user_semaphores[user_id]
    
    async def add_task(self, task: QueueTask) -> bool:
        async with self._lock:
            self.tasks[task.id] = task
            self.pending_queue.append(task.id)
            logger.info("Task added to in-memory queue", task_id=task.id, user_id=task.user_id)
            return True
    
    async def get_task(self) -> Optional[QueueTask]:
        async with self._lock:
            if not self.pending_queue:
                return None
            
            # Ищем задачу, которую можем обработать (с учетом семафоров)
            for i, task_id in enumerate(self.pending_queue):
                task = self.tasks.get(task_id)
                if not task:
                    continue
                
                semaphore = self._get_user_semaphore(task.user_id)
                if semaphore.locked():
                    continue  # Пользователь уже обрабатывает максимум задач
                
                # Удаляем из очереди и помечаем как обрабатываемую
                del self.pending_queue[i]
                self.processing.add(task_id)
                task.status = TaskStatus.PROCESSING
                task.started_at = time.time()
                
                logger.info("Task retrieved from in-memory queue", task_id=task.id)
                return task
            
            return None
    
    async def update_task(self, task: QueueTask) -> bool:
        async with self._lock:
            self.tasks[task.id] = task
            
            if task.status in [TaskStatus.COMPLETED, TaskStatus.FAILED]:
                self.processing.discard(task.id)
                task.completed_at = time.time()
            
            logger.info("Task updated in in-memory queue", task_id=task.id, status=task.status.value)
            return True
    
    async def get_task_by_id(self, task_id: str) -> Optional[QueueTask]:
        return self.tasks.get(task_id)
    
    async def get_user_tasks(self, user_id: int) -> List[QueueTask]:
        return [task for task in self.tasks.values() if task.user_id == user_id]
    
    async def cleanup_old_tasks(self, max_age_hours: int = 24) -> int:
        cutoff_time = time.time() - (max_age_hours * 3600)
        removed_count = 0
        
        async with self._lock:
            to_remove = []
            for task_id, task in self.tasks.items():
                if task.created_at < cutoff_time and task.status in [TaskStatus.COMPLETED, TaskStatus.FAILED]:
                    to_remove.append(task_id)
            
            for task_id in to_remove:
                del self.tasks[task_id]
                self.processing.discard(task_id)
                if task_id in self.pending_queue:
                    self.pending_queue.remove(task_id)
                removed_count += 1
        
        if removed_count > 0:
            logger.info("Cleaned up old tasks from in-memory queue", count=removed_count)
        
        return removed_count


class RedisQueue(BaseQueue):
    """Redis-based очередь."""
    
    def __init__(self, redis_url: str):
        self.redis_url = redis_url
        self.redis_client: Optional[redis.Redis] = None
        self.connected = False
        
        # Ключи Redis
        self.tasks_key = "ttsavebot:tasks"
        self.pending_key = "ttsavebot:pending"
        self.processing_key = "ttsavebot:processing"
        self.user_semaphore_key = "ttsavebot:user_semaphore"
    
    async def _ensure_connected(self) -> bool:
        """Обеспечивает подключение к Redis."""
        if self.connected and self.redis_client:
            return True
        
        try:
            self.redis_client = redis.from_url(self.redis_url, decode_responses=True)
            await self.redis_client.ping()
            self.connected = True
            logger.info("Connected to Redis", url=self.redis_url)
            return True
        except Exception as e:
            logger.error("Failed to connect to Redis", error=str(e))
            self.connected = False
            return False
    
    async def add_task(self, task: QueueTask) -> bool:
        if not await self._ensure_connected():
            return False
        
        try:
            # Сохраняем задачу
            task_data = json.dumps(asdict(task))
            await self.redis_client.hset(self.tasks_key, task.id, task_data)
            
            # Добавляем в очередь
            await self.redis_client.lpush(self.pending_key, task.id)
            
            logger.info("Task added to Redis queue", task_id=task.id, user_id=task.user_id)
            return True
        except Exception as e:
            logger.error("Failed to add task to Redis", error=str(e))
            return False
    
    async def get_task(self) -> Optional[QueueTask]:
        if not await self._ensure_connected():
            return None
        
        try:
            # Получаем задачу из очереди
            task_id = await self.redis_client.brpop(self.pending_key, timeout=1)
            if not task_id:
                return None
            
            task_id = task_id[1]  # brpop возвращает (key, value)
            
            # Получаем данные задачи
            task_data = await self.redis_client.hget(self.tasks_key, task_id)
            if not task_data:
                return None
            
            task_dict = json.loads(task_data)
            task = QueueTask(**task_dict)
            
            # Проверяем семафор пользователя
            user_key = f"{self.user_semaphore_key}:{task.user_id}"
            current_count = await self.redis_client.get(user_key) or 0
            if int(current_count) >= 2:  # Максимум 2 задачи на пользователя
                # Возвращаем задачу в очередь
                await self.redis_client.lpush(self.pending_key, task_id)
                return None
            
            # Увеличиваем счетчик пользователя
            await self.redis_client.incr(user_key)
            await self.redis_client.expire(user_key, 3600)  # Истекает через час
            
            # Перемещаем в обработку
            await self.redis_client.sadd(self.processing_key, task_id)
            task.status = TaskStatus.PROCESSING
            task.started_at = time.time()
            
            # Обновляем задачу
            await self.update_task(task)
            
            logger.info("Task retrieved from Redis queue", task_id=task.id)
            return task
            
        except Exception as e:
            logger.error("Failed to get task from Redis", error=str(e))
            return None
    
    async def update_task(self, task: QueueTask) -> bool:
        if not await self._ensure_connected():
            return False
        
        try:
            task_data = json.dumps(asdict(task))
            await self.redis_client.hset(self.tasks_key, task.id, task_data)
            
            if task.status in [TaskStatus.COMPLETED, TaskStatus.FAILED]:
                await self.redis_client.srem(self.processing_key, task.id)
                task.completed_at = time.time()
                
                # Уменьшаем счетчик пользователя
                user_key = f"{self.user_semaphore_key}:{task.user_id}"
                await self.redis_client.decr(user_key)
            
            logger.info("Task updated in Redis queue", task_id=task.id, status=task.status.value)
            return True
        except Exception as e:
            logger.error("Failed to update task in Redis", error=str(e))
            return False
    
    async def get_task_by_id(self, task_id: str) -> Optional[QueueTask]:
        if not await self._ensure_connected():
            return None
        
        try:
            task_data = await self.redis_client.hget(self.tasks_key, task_id)
            if not task_data:
                return None
            
            task_dict = json.loads(task_data)
            return QueueTask(**task_dict)
        except Exception as e:
            logger.error("Failed to get task by ID from Redis", error=str(e))
            return None
    
    async def get_user_tasks(self, user_id: int) -> List[QueueTask]:
        if not await self._ensure_connected():
            return []
        
        try:
            all_tasks = await self.redis_client.hgetall(self.tasks_key)
            user_tasks = []
            
            for task_data in all_tasks.values():
                task_dict = json.loads(task_data)
                if task_dict.get('user_id') == user_id:
                    user_tasks.append(QueueTask(**task_dict))
            
            return user_tasks
        except Exception as e:
            logger.error("Failed to get user tasks from Redis", error=str(e))
            return []
    
    async def cleanup_old_tasks(self, max_age_hours: int = 24) -> int:
        if not await self._ensure_connected():
            return 0
        
        try:
            cutoff_time = time.time() - (max_age_hours * 3600)
            all_tasks = await self.redis_client.hgetall(self.tasks_key)
            removed_count = 0
            
            for task_id, task_data in all_tasks.items():
                task_dict = json.loads(task_data)
                if (task_dict.get('created_at', 0) < cutoff_time and 
                    task_dict.get('status') in ['completed', 'failed']):
                    
                    await self.redis_client.hdel(self.tasks_key, task_id)
                    await self.redis_client.srem(self.processing_key, task_id)
                    removed_count += 1
            
            if removed_count > 0:
                logger.info("Cleaned up old tasks from Redis queue", count=removed_count)
            
            return removed_count
        except Exception as e:
            logger.error("Failed to cleanup old tasks from Redis", error=str(e))
            return 0


class TaskQueue:
    """Менеджер очереди задач с автоматическим fallback."""
    
    def __init__(self):
        self.queue: BaseQueue
        
        # Пытаемся использовать Redis, иначе fallback на in-memory
        if settings.has_redis and REDIS_AVAILABLE:
            try:
                # Проверяем доступность Redis
                import redis
                r = redis.from_url(settings.redis_url, decode_responses=True)
                r.ping()  # Проверяем подключение
                self.queue = RedisQueue(settings.redis_url)
                logger.info("Using Redis queue")
            except Exception as e:
                logger.warning("Redis not available, using in-memory queue", error=str(e))
                self.queue = InMemoryQueue()
        else:
            self.queue = InMemoryQueue()
            logger.info("Using in-memory queue")
    
    async def add_download_task(
        self, 
        chat_id: int, 
        user_id: int, 
        message_id: int, 
        url: str, 
        platform: str, 
        video_id: str
    ) -> str:
        """Добавляет задачу загрузки в очередь."""
        task = QueueTask(
            id=str(uuid4()),
            chat_id=chat_id,
            user_id=user_id,
            message_id=message_id,
            url=url,
            platform=platform,
            video_id=video_id
        )
        
        success = await self.queue.add_task(task)
        if success:
            logger.info("Download task queued", task_id=task.id, url=url)
            return task.id
        else:
            # Если Redis недоступен, переключаемся на in-memory очередь
            if isinstance(self.queue, RedisQueue):
                logger.warning("Redis failed, switching to in-memory queue")
                self.queue = InMemoryQueue()
                success = await self.queue.add_task(task)
                if success:
                    logger.info("Download task queued in memory", task_id=task.id, url=url)
                    return task.id
            
            logger.error("Failed to queue download task", url=url)
            raise Exception("Failed to queue task")
    
    async def get_next_task(self) -> Optional[QueueTask]:
        """Получает следующую задачу для обработки."""
        return await self.queue.get_task()
    
    async def complete_task(self, task_id: str, error_message: Optional[str] = None) -> bool:
        """Помечает задачу как завершенную."""
        task = await self.queue.get_task_by_id(task_id)
        if not task:
            return False
        
        if error_message:
            task.status = TaskStatus.FAILED
            task.error_message = error_message
        else:
            task.status = TaskStatus.COMPLETED
        
        return await self.queue.update_task(task)
    
    async def get_user_tasks(self, user_id: int) -> List[QueueTask]:
        """Получает все задачи пользователя."""
        return await self.queue.get_user_tasks(user_id)
    
    async def cleanup_old_tasks(self) -> int:
        """Очищает старые задачи."""
        return await self.queue.cleanup_old_tasks()


# Глобальный экземпляр очереди
task_queue = TaskQueue()
