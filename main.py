import asyncio

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import BOT_TOKEN
from database.database import create_database
from handlers.admin import router as admin_router
from handlers.ban_middleware import UserBanMiddleware
from handlers.events import router as events_router
from handlers.registration import router as registration_router
from handlers.user import router as user_router


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("Укажи токен бота в переменной окружения BOT_TOKEN")

    create_database()
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    dp.update.outer_middleware(UserBanMiddleware())
    dp.include_router(user_router)
    dp.include_router(registration_router)
    dp.include_router(events_router)
    dp.include_router(admin_router)

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())


