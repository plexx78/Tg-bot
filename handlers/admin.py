import asyncio
from datetime import datetime

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, Message

from config import ADMIN_TELEGRAM_IDS
from database.requests import (
    add_event,
    delete_event_permanently,
    get_event,
    get_event_attendance,
    get_events_for_admin,
    get_telegram_ids,
    get_user_admin_details,
    get_users_page,
    count_users_for_admin,
    set_user_banned,
    set_attendance,
    update_event_field,
)
from services.formatting import format_event_datetime
from keyboards.user import event_registration_keyboard
from keyboards.admin import (
    admin_menu_keyboard,
    attendance_keyboard,
    confirm_purge_keyboard,
    edit_fields_keyboard,
    event_picker_keyboard,
    notify_confirm_keyboard,
    users_page_keyboard,
    user_details_keyboard,
)

router = Router()
USERS_PAGE_SIZE = 8

EDIT_FIELD_LABELS = {
    "title": "название",
    "description": "описание",
    "event_date": "дату и время",
    "location": "место проведения",
    "speaker": "спикера",
    "capacity": "вместимость",
    "photo_file_id": "фотографию",
}


class NewEvent(StatesGroup):
    title = State()
    description = State()
    event_date = State()
    location = State()
    speaker = State()
    capacity = State()
    photo = State()


class EditEvent(StatesGroup):
    value = State()


def is_admin(telegram_id):
    return telegram_id in ADMIN_TELEGRAM_IDS


async def allow_message(message: Message, state: FSMContext) -> bool:
    if is_admin(message.from_user.id):
        return True
    await state.clear()
    await message.answer("У тебя нет доступа к админ-панели.")
    return False


def parse_event_datetime(value: str) -> str:
    parsed = datetime.strptime(value.strip(), "%d.%m.%Y %H:%M")
    return parsed.strftime("%Y-%m-%d %H:%M")


def optional_text(value: str):
    value = value.strip()
    return None if value in {"", "-"} else value


def user_details_text(user) -> str:
    banned_status = "Заблокирован" if user["is_banned"] else "Активен"
    lines = [
        f"ФИО: {user['full_name']}",
        f"Курс: {user['course']}",
        f"Факультет: {user['faculty']}",
        f"Количество посещений: {user['visit_count']}",
        f"Статус: {banned_status}",
    ]
    if user["telegram_id"] in ADMIN_TELEGRAM_IDS:
        lines.append("Администратор: блокировка недоступна.")
    return "\n".join(lines)


def attendance_text(event, participants) -> str:
    attended = [person for person in participants if person["attended"]]
    lines = [
        f"Посещаемость: {event['title']}",
        f"Записались: {len(participants)}",
        f"Пришли: {len(attended)}",
        "",
        "Пришедшие участники:",
    ]
    if attended:
        lines.extend(
            f"• {person['full_name']} — {person['faculty']}"
            for person in attended
        )
    else:
        lines.append("Пока никто не отмечен как пришедший.")

    if participants:
        lines.extend(["", "Кнопками ниже можно отметить приход или снять отметку."])
    else:
        lines.extend(["", "На мероприятие пока никто не записался."])
    return "\n".join(lines)


async def show_attendance(callback: CallbackQuery, event_id: int, state: FSMContext):
    event, participants = get_event_attendance(event_id)
    if event is None:
        await callback.answer("Мероприятие не найдено.", show_alert=True)
        return

    await state.update_data(report_event_id=event_id)
    await callback.message.edit_text(
        attendance_text(event, participants),
        reply_markup=attendance_keyboard(participants)
    )
    await callback.answer()


@router.message(Command("admin"))
async def open_admin_panel(message: Message, state: FSMContext):
    if not await allow_message(message, state):
        return
    await state.clear()
    await message.answer("Панель администратора:", reply_markup=admin_menu_keyboard())


@router.message(Command("cancel"))
async def cancel_admin_action(message: Message, state: FSMContext):
    if not await allow_message(message, state):
        return
    await state.clear()
    await message.answer("Действие отменено.", reply_markup=admin_menu_keyboard())


def notification_text(event) -> str:
    lines = [
        f"📣 Приглашаем на мероприятие: {event['title']}",
        f"Дата и время: {format_event_datetime(event['event_date'])}",
        f"Место проведения: {event['location']}",
    ]
    if event["speaker"]:
        lines.append(f"Спикер: {event['speaker']}")
    if event["description"]:
        lines.extend(["", event["description"]])
    lines.append(f"Вместимость: {event['capacity']} человек")
    return "\n".join(lines)


@router.callback_query(F.data.startswith("admin:"))
async def admin_button(callback: CallbackQuery, state: FSMContext, bot: Bot):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return

    parts = callback.data.split(":")
    action = parts[1]

    if action == "home":
        await state.clear()
        if callback.message.text != "Панель администратора:":
            await callback.message.edit_text(
                "Панель администратора:", reply_markup=admin_menu_keyboard()
            )
        await callback.answer()
        return

    if action in {"users", "users_page"}:
        try:
            page = int(parts[2]) if action == "users_page" and len(parts) == 3 else 0
            if page < 0:
                raise ValueError
        except ValueError:
            await callback.answer("Некорректная страница.", show_alert=True)
            return

        total = count_users_for_admin()
        if total == 0:
            await callback.message.edit_text(
                "Пользователей пока нет.", reply_markup=admin_menu_keyboard()
            )
        else:
            last_page = (total - 1) // USERS_PAGE_SIZE
            page = min(page, last_page)
            users = get_users_page(page, USERS_PAGE_SIZE)
            await callback.message.edit_text(
                f"Пользователи · страница {page + 1} из {last_page + 1}",
                reply_markup=users_page_keyboard(
                    users, page, total, USERS_PAGE_SIZE
                )
            )
        await callback.answer()
        return

    if action == "user_info" and len(parts) == 4:
        try:
            user_id = int(parts[2])
            page = int(parts[3])
        except ValueError:
            await callback.answer("Некорректный пользователь.", show_alert=True)
            return
        user = get_user_admin_details(user_id)
        if user is None:
            await callback.answer("Пользователь не найден.", show_alert=True)
            return
        can_manage = user["telegram_id"] not in ADMIN_TELEGRAM_IDS
        await callback.message.edit_text(
            user_details_text(user),
            reply_markup=user_details_keyboard(
                user_id, page, bool(user["is_banned"]), can_manage
            )
        )
        await callback.answer()
        return

    if action in {"user_ban", "user_unban"} and len(parts) == 4:
        try:
            user_id = int(parts[2])
            page = int(parts[3])
        except ValueError:
            await callback.answer("Некорректный пользователь.", show_alert=True)
            return
        user = get_user_admin_details(user_id)
        if user is None:
            await callback.answer("Пользователь не найден.", show_alert=True)
            return
        if user["telegram_id"] in ADMIN_TELEGRAM_IDS:
            await callback.answer("Нельзя менять доступ администратора.", show_alert=True)
            return

        banned = action == "user_ban"
        if not set_user_banned(user_id, banned):
            await callback.answer("Не удалось изменить статус пользователя.", show_alert=True)
            return
        user = get_user_admin_details(user_id)
        await callback.message.edit_text(
            user_details_text(user),
            reply_markup=user_details_keyboard(
                user_id, page, bool(user["is_banned"])
            )
        )
        await callback.answer("Пользователь заблокирован" if banned else "Пользователь разблокирован")
        return

    if action == "notify":
        now = datetime.now()
        events = []
        for event in get_events_for_admin(include_cancelled=False):
            if event["status"] != "open":
                continue
            try:
                event_datetime = datetime.fromisoformat(event["event_date"])
            except (TypeError, ValueError):
                continue
            if event_datetime > now:
                events.append(event)
        if not events:
            await callback.message.edit_text(
                "Нет предстоящих мероприятий для рассылки.",
                reply_markup=admin_menu_keyboard()
            )
        else:
            await callback.message.edit_text(
                "Выбери мероприятие для рассылки:",
                reply_markup=event_picker_keyboard(events, "notify_event")
            )
        await callback.answer()
        return

    if action == "notify_event" and len(parts) == 3:
        try:
            event_id = int(parts[2])
        except ValueError:
            await callback.answer("Некорректный номер мероприятия.", show_alert=True)
            return
        event = get_event(event_id)
        if event is None or event["status"] != "open":
            await callback.answer("Мероприятие недоступно для рассылки.", show_alert=True)
            return
        preview = notification_text(event)
        keyboard = notify_confirm_keyboard(event_id)
        if event["photo_file_id"]:
            photo_caption = preview if len(preview) <= 1024 else (
                f"📣 {event['title']}\n"
                f"Дата: {format_event_datetime(event['event_date'])}\n"
                f"Место проведения: {event['location']}"
            )
            await callback.message.answer_photo(
                photo=event["photo_file_id"],
                caption=photo_caption[:1024],
                reply_markup=keyboard if len(preview) <= 1024 else None
            )
            if len(preview) > 1024:
                await callback.message.answer(preview[:4000], reply_markup=keyboard)
        else:
            await callback.message.answer(preview[:4000], reply_markup=keyboard)
        await callback.answer("Проверь текст перед отправкой")
        return

    if action == "notify_yes" and len(parts) == 3:
        try:
            event_id = int(parts[2])
        except ValueError:
            await callback.answer("Некорректный номер мероприятия.", show_alert=True)
            return
        event = get_event(event_id)
        if event is None or event["status"] != "open":
            await callback.answer("Мероприятие недоступно для рассылки.", show_alert=True)
            return
        telegram_ids = get_telegram_ids()
        if not telegram_ids:
            await callback.answer("Пока нет пользователей для рассылки.", show_alert=True)
            return

        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.answer("Начинаю рассылку")

        text = notification_text(event)
        sent = 0
        failed = 0
        for telegram_id in telegram_ids:
            if telegram_id in ADMIN_TELEGRAM_IDS:
                continue
            try:
                if event["photo_file_id"]:
                    if len(text) <= 1024:
                        await bot.send_photo(
                            chat_id=telegram_id,
                            photo=event["photo_file_id"],
                            caption=text,
                            reply_markup=event_registration_keyboard(event_id)
                        )
                    else:
                        await bot.send_photo(
                            chat_id=telegram_id,
                            photo=event["photo_file_id"],
                            caption=(
                                f"📣 {event['title']}\n"
                                f"Дата: {format_event_datetime(event['event_date'])}\n"
                                f"Место проведения: {event['location']}"
                            )[:1024]
                        )
                        await bot.send_message(
                            chat_id=telegram_id,
                            text=text[:4096],
                            reply_markup=event_registration_keyboard(event_id)
                        )
                else:
                    await bot.send_message(
                        chat_id=telegram_id,
                        text=text[:4096],
                        reply_markup=event_registration_keyboard(event_id)
                    )
                sent += 1
            except TelegramAPIError:
                failed += 1
            await asyncio.sleep(0.05)

        await callback.message.answer(
            f"Рассылка завершена. Доставлено: {sent}. Не доставлено: {failed}.",
            reply_markup=admin_menu_keyboard()
        )
        return

    if action == "notify_no":
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(
            "Рассылка отменена.", reply_markup=admin_menu_keyboard()
        )
        await callback.answer()
        return

    if action == "add":
        await state.clear()
        await state.set_state(NewEvent.title)
        await callback.message.edit_text("Введи название мероприятия:")
        await callback.answer()
        return

    if action == "all":
        await callback.answer()
        events = get_events_for_admin(include_cancelled=True)
        if not events:
            if callback.message.text != "Мероприятий пока нет.":
                await callback.message.edit_text("Мероприятий пока нет.")
            await callback.message.answer(
                "Панель администратора:", reply_markup=admin_menu_keyboard()
            )
            return

        if callback.message.text != "Все мероприятия:":
            await callback.message.edit_text("Все мероприятия:")
        for event in events:
            details = [
                event["title"],
                f"Статус: {event['status']}",
                f"Дата: {format_event_datetime(event['event_date'])}",
                f"Место проведения: {event['location']}",
                f"Вместимость: {event['capacity']}",
            ]
            if event["speaker"]:
                details.append(f"Спикер: {event['speaker']}")
            if event["description"]:
                details.append(f"Описание: {event['description']}")
            card = "\n".join(details)
            if event["photo_file_id"]:
                await callback.message.answer_photo(
                    photo=event["photo_file_id"], caption=card[:1024]
                )
            else:
                await callback.message.answer(card[:4000])

        await callback.message.answer(
            "Панель администратора:", reply_markup=admin_menu_keyboard()
        )
        return
    if action in {"edit", "purge", "stats"}:
        events = get_events_for_admin(include_cancelled=(action in {"stats", "purge"}))
        if not events:
            await callback.message.edit_text(
                "Мероприятий для этого действия пока нет.",
                reply_markup=admin_menu_keyboard()
            )
        else:
            prompt, next_action = {
                "edit": ("Выбери мероприятие для редактирования:", "edit_event"),
                "purge": ("Выбери мероприятие для удаления из базы:", "purge_event"),
                "stats": ("Выбери мероприятие для отчёта:", "stats_event"),
            }[action]
            await callback.message.edit_text(
                prompt,
                reply_markup=event_picker_keyboard(events, next_action)
            )
        await callback.answer()
        return

    if action == "edit_event" and len(parts) == 3:
        try:
            event_id = int(parts[2])
        except ValueError:
            await callback.answer("Некорректный номер мероприятия.", show_alert=True)
            return
        event = get_event(event_id)
        if event is None:
            await callback.answer("Мероприятие не найдено.", show_alert=True)
            return
        await callback.message.edit_text(
            f"Что изменить в мероприятии «{event['title']}»?",
            reply_markup=edit_fields_keyboard(event_id)
        )
        await callback.answer()
        return

    if action == "edit_field" and len(parts) == 4:
        try:
            event_id = int(parts[2])
        except ValueError:
            await callback.answer("Некорректный номер мероприятия.", show_alert=True)
            return
        field = parts[3]
        if field not in EDIT_FIELD_LABELS or get_event(event_id) is None:
            await callback.answer("Не удалось открыть это поле.", show_alert=True)
            return

        await state.clear()
        await state.update_data(event_id=event_id, field=field)
        await state.set_state(EditEvent.value)
        instructions = (
            "Дата и время: ДД.ММ.ГГГГ ЧЧ:ММ. "
            "Для пустого описания или спикера введи дефис."
        )
        await callback.message.edit_text(
            f"Введи новое {EDIT_FIELD_LABELS[field]}.\n{instructions}"
        )
        await callback.answer()
        return

    if action == "purge_event" and len(parts) == 3:
        try:
            event_id = int(parts[2])
        except ValueError:
            await callback.answer("Некорректный номер мероприятия.", show_alert=True)
            return
        event = get_event(event_id)
        if event is None:
            await callback.answer("Мероприятие не найдено.", show_alert=True)
            return
        await callback.message.edit_text(
            f"Удалить «{event['title']}» из базы данных навсегда? "
            "Будут удалены его регистрации и отметки посещения. Анкеты пользователей останутся.",
            reply_markup=confirm_purge_keyboard(event_id)
        )
        await callback.answer()
        return

    if action == "purge_yes" and len(parts) == 3:
        try:
            event_id = int(parts[2])
        except ValueError:
            await callback.answer("Некорректный номер мероприятия.", show_alert=True)
            return
        deleted = delete_event_permanently(event_id)
        if not deleted:
            await callback.answer("Мероприятие уже удалено.", show_alert=True)
            return
        await callback.message.edit_text(
            "Мероприятие и его регистрации удалены из базы данных.",
            reply_markup=admin_menu_keyboard()
        )
        await callback.answer("Удалено")
        return

    if action == "stats_event" and len(parts) == 3:
        try:
            event_id = int(parts[2])
        except ValueError:
            await callback.answer("Некорректный номер мероприятия.", show_alert=True)
            return
        await show_attendance(callback, event_id, state)
        return

    if action in {"attend", "unattend"} and len(parts) == 3:
        try:
            registration_id = int(parts[2])
        except ValueError:
            await callback.answer("Некорректный номер записи.", show_alert=True)
            return
        data = await state.get_data()
        report_event_id = data.get("report_event_id")
        if report_event_id is None:
            await callback.answer("Открой отчёт заново из админ-панели.", show_alert=True)
            return
        set_attendance(registration_id, attended=(action == "attend"))
        await show_attendance(callback, report_event_id, state)
        return

    await callback.answer("Неизвестное действие.", show_alert=True)


@router.message(NewEvent.title)
async def new_event_title(message: Message, state: FSMContext):
    if not await allow_message(message, state):
        return
    title = (message.text or "").strip()
    if not title:
        await message.answer("Название не должно быть пустым. Введи его ещё раз:")
        return
    await state.update_data(title=title)
    await state.set_state(NewEvent.description)
    await message.answer("Введи описание или дефис, если описания нет:")


@router.message(NewEvent.description)
async def new_event_description(message: Message, state: FSMContext):
    if not await allow_message(message, state):
        return
    await state.update_data(description=optional_text(message.text or ""))
    await state.set_state(NewEvent.event_date)
    await message.answer("Введи дату и время в формате ДД.ММ.ГГГГ ЧЧ:ММ:")


@router.message(NewEvent.event_date)
async def new_event_date(message: Message, state: FSMContext):
    if not await allow_message(message, state):
        return
    try:
        event_date = parse_event_datetime(message.text or "")
        if datetime.strptime(event_date, "%Y-%m-%d %H:%M") < datetime.now():
            raise ValueError
    except ValueError:
        await message.answer("Дата неверная или уже прошла. Пример: 15.12.2026 17:00")
        return
    await state.update_data(event_date=event_date)
    await state.set_state(NewEvent.location)
    await message.answer("Введи место проведения, например: аудитория 220:")


@router.message(NewEvent.location)
async def new_event_location(message: Message, state: FSMContext):
    if not await allow_message(message, state):
        return
    location = (message.text or "").strip()
    if not location:
        await message.answer("Место не должно быть пустым. Введи его ещё раз:")
        return
    await state.update_data(location=location)
    await state.set_state(NewEvent.speaker)
    await message.answer("Введи имя спикера или дефис, если он пока неизвестен:")


@router.message(NewEvent.speaker)
async def new_event_speaker(message: Message, state: FSMContext):
    if not await allow_message(message, state):
        return
    await state.update_data(speaker=optional_text(message.text or ""))
    await state.set_state(NewEvent.capacity)
    await message.answer("Введи вместимость аудитории числом:")


@router.message(NewEvent.capacity)
async def new_event_capacity(message: Message, state: FSMContext):
    if not await allow_message(message, state):
        return
    try:
        capacity = int((message.text or "").strip())
        if capacity < 1:
            raise ValueError
    except ValueError:
        await message.answer("Вместимость должна быть положительным числом. Попробуй ещё раз:")
        return

    await state.update_data(capacity=capacity)
    await state.set_state(NewEvent.photo)
    await message.answer("Отправь фото мероприятия или напиши /skip, чтобы пропустить:")


async def finish_new_event(message: Message, state: FSMContext, photo_file_id=None):
    data = await state.get_data()
    add_event(
        title=data["title"],
        description=data["description"],
        event_date=data["event_date"],
        location=data["location"],
        speaker=data["speaker"],
        capacity=data["capacity"],
        photo_file_id=photo_file_id,
    )
    await state.clear()
    await message.answer("Мероприятие добавлено.", reply_markup=admin_menu_keyboard())


@router.message(NewEvent.photo, F.photo)
async def new_event_photo(message: Message, state: FSMContext):
    if not await allow_message(message, state):
        return
    await finish_new_event(message, state, message.photo[-1].file_id)


@router.message(NewEvent.photo, Command("skip"))
async def skip_new_event_photo(message: Message, state: FSMContext):
    if not await allow_message(message, state):
        return
    await finish_new_event(message, state)


@router.message(NewEvent.photo)
async def remind_to_send_event_photo(message: Message):
    await message.answer("Отправь фото или напиши /skip, чтобы продолжить без фотографии.")


@router.message(EditEvent.value)
async def edit_event_value(message: Message, state: FSMContext):
    if not await allow_message(message, state):
        return
    data = await state.get_data()
    field = data["field"]
    value = (message.text or "").strip()

    if field == "photo_file_id":
        if message.photo:
            value = message.photo[-1].file_id
        elif value == "-":
            value = None
        else:
            await message.answer("Отправь фотографию или введи дефис, чтобы удалить её.")
            return
    if field in {"title", "location"} and not value:
        await message.answer("Это поле не должно быть пустым. Введи значение ещё раз:")
        return
    if field in {"description", "speaker"}:
        value = optional_text(value)
    elif field == "event_date":
        try:
            value = parse_event_datetime(value)
        except ValueError:
            await message.answer("Дата должна быть в формате ДД.ММ.ГГГГ ЧЧ:ММ:")
            return
    elif field == "capacity":
        try:
            value = int(value)
            if value < 1:
                raise ValueError
        except ValueError:
            await message.answer("Вместимость должна быть положительным числом:")
            return

    update_event_field(data["event_id"], field, value)
    await state.clear()
    await message.answer("Мероприятие обновлено.", reply_markup=admin_menu_keyboard())





