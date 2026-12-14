from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove

from database.requests import (
    get_events_next_month,
    cancel_user_event_registration,
    get_user_event_registrations,
    register_user_for_event,
    save_user_telegram_id,
)
from keyboards.user import (
    EVENTS_BUTTON_TEXT,
    MY_SIGNUPS_BUTTON_TEXT,
    event_menu_keyboard,
    event_registration_keyboard,
    phone_request_keyboard,
    signup_cancel_keyboard,
)
from services.formatting import format_event_datetime

router = Router()


class EventSignup(StatesGroup):
    waiting_for_phone = State()


def format_event(event):
    event_date = format_event_datetime(event["event_date"])
    free_places = max(event["capacity"] - event["booked"], 0)
    lines = [
        event["title"],
        f"Дата: {event_date}",
        f"Место проведения: {event['location']}",
    ]
    if event["speaker"]:
        lines.append(f"Спикер: {event['speaker']}")
    if event["description"]:
        lines.append(f"О мероприятии: {event['description']}")
    lines.append(f"Свободных мест: {free_places} из {event['capacity']}")
    return "\n".join(lines)


def result_message(result):
    return {
        "registered": "Ты записан на мероприятие!",
        "already_registered": "Ты уже записан на это мероприятие.",
        "full": "Свободных мест больше нет.",
        "closed": "Регистрация на это мероприятие закрыта.",
        "profile_not_found": "Анкета не найдена. Сначала пройди регистрацию командой /start.",
    }.get(result, "Не удалось записать на мероприятие. Попробуй позже.")


@router.message(F.text == EVENTS_BUTTON_TEXT)
async def show_events(message: Message):
    if message.from_user.username:
        save_user_telegram_id(username=message.from_user.username, telegram_id=message.from_user.id)
    events = get_events_next_month()
    if not events:
        await message.answer(
            "На ближайшие 30 дней мероприятий пока нет.",
            reply_markup=event_menu_keyboard()
        )
        return

    for event in events:
        text = format_event(event)
        reply_markup = event_registration_keyboard(event["id"])
        if event["photo_file_id"]:
            await message.answer_photo(
                photo=event["photo_file_id"],
                caption=text[:1024],
                reply_markup=reply_markup
            )
        else:
            await message.answer(text[:4000], reply_markup=reply_markup)


@router.message(F.text == MY_SIGNUPS_BUTTON_TEXT)
async def show_my_signups(message: Message):
    telegram_id = message.from_user.id
    if message.from_user.username:
        save_user_telegram_id(
            username=message.from_user.username,
            telegram_id=telegram_id
        )

    registrations = get_user_event_registrations(telegram_id)
    if not registrations:
        await message.answer(
            "У тебя пока нет записей на мероприятия.",
            reply_markup=event_menu_keyboard()
        )
        return

    await message.answer(
        f"Твои записи на мероприятия ({len(registrations)}):",
        reply_markup=event_menu_keyboard()
    )
    for event in registrations:
        lines = [
            event["title"],
            f"Дата: {format_event_datetime(event['event_date'])}",
            f"Место проведения: {event['location']}",
            f"Запись оформлена: {format_event_datetime(event['registered_at'])}",
        ]
        if event["speaker"]:
            lines.append(f"Спикер: {event['speaker']}")
        if event["description"]:
            lines.extend(["", event["description"]])
        if event["event_status"] in {"cancelled", "canceled"}:
            lines.append("⚠️ Мероприятие отменено")
        card = "\n".join(lines)

        if event["photo_file_id"]:
            await message.answer_photo(
                photo=event["photo_file_id"],
                caption=card[:1024],
                reply_markup=signup_cancel_keyboard(event["id"])
            )
            if len(card) > 1024:
                await message.answer(card[:4000])
        else:
            await message.answer(
                card[:4000],
                reply_markup=signup_cancel_keyboard(event["id"])
            )



@router.callback_query(F.data.startswith("event:cancel:"))
async def cancel_event_signup(callback: CallbackQuery):
    try:
        event_id = int(callback.data.rsplit(":", maxsplit=1)[1])
    except (ValueError, AttributeError):
        await callback.answer("Не удалось определить мероприятие.", show_alert=True)
        return

    result = cancel_user_event_registration(callback.from_user.id, event_id)
    if result == "cancelled":
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.answer("Запись отменена")
        await callback.message.answer("Твоя запись отменена.")
    elif result == "closed":
        await callback.answer(
            "Отменить запись на уже начавшееся мероприятие нельзя.",
            show_alert=True
        )
    else:
        await callback.answer(
            "Активная запись не найдена: возможно, она уже отменена.",
            show_alert=True
        )


@router.callback_query(F.data.startswith("event:register:"))
async def signup_for_event(callback: CallbackQuery, state: FSMContext):
    try:
        event_id = int(callback.data.rsplit(":", maxsplit=1)[1])
    except (ValueError, AttributeError):
        await callback.answer("Не удалось определить мероприятие.", show_alert=True)
        return

    username = callback.from_user.username
    result = register_user_for_event(event_id, username=username, telegram_id=callback.from_user.id)
    if result == "profile_not_found":
        await state.clear()
        await state.update_data(signup_event_id=event_id)
        await state.set_state(EventSignup.waiting_for_phone)
        await callback.answer()
        await callback.message.answer(
            "Не удалось найти твою анкету по username. Отправь свой номер телефона кнопкой ниже.",
            reply_markup=phone_request_keyboard()
        )
        return

    if result == "registered":
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer("Вы успешно записались на мероприятие✅")
    await callback.answer(result_message(result), show_alert=(result != "registered"))
    


@router.message(EventSignup.waiting_for_phone, F.contact)
async def signup_with_phone(message: Message, state: FSMContext):
    contact = message.contact
    if contact.user_id != message.from_user.id:
        await message.answer("Отправь свой номер кнопкой под сообщением.")
        return

    data = await state.get_data()
    result = register_user_for_event(
        data["signup_event_id"],
        phone=contact.phone_number,
        telegram_id=message.from_user.id
    )
    await state.clear()
    await message.answer(
        result_message(result),
        reply_markup=ReplyKeyboardRemove()
    )


@router.message(EventSignup.waiting_for_phone)
async def remind_to_share_phone(message: Message):
    await message.answer("Нажми кнопку «Отправить номер телефона» под сообщением.")
