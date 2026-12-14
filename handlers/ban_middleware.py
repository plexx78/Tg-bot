from aiogram import BaseMiddleware
from aiogram.types import Update

from config import ADMIN_TELEGRAM_IDS
from database.requests import is_user_banned


class UserBanMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: Update, data: dict):
        message = event.message
        callback = event.callback_query
        user = message.from_user if message else (
            callback.from_user if callback else None
        )

        if user is None or user.id in ADMIN_TELEGRAM_IDS:
            return await handler(event, data)

        phone = None
        if (
            message
            and message.contact
            and message.contact.user_id == user.id
        ):
            phone = message.contact.phone_number

        if is_user_banned(user.id, username=user.username, phone=phone):
            if message:
                await message.answer("Доступ к боту ограничен администратором.")
            elif callback:
                await callback.answer(
                    "Доступ к боту ограничен администратором.",
                    show_alert=True
                )
            return None

        return await handler(event, data)
