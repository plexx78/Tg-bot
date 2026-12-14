from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from services.formatting import format_event_datetime


def admin_menu_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить мероприятие ➕", callback_data="admin:add")],
        [InlineKeyboardButton(text="✏️ Редактировать мероприятие ✏️", callback_data="admin:edit")],
        [InlineKeyboardButton(text="❌ Удалить мероприятие из БД ❌", callback_data="admin:purge")],
        [InlineKeyboardButton(text="📊 Посещаемость 📊", callback_data="admin:stats")],
        [InlineKeyboardButton(text="📚 Все мероприятия 📚", callback_data="admin:all")],
        [InlineKeyboardButton(text="📣 Уведомить о мероприятии 📣", callback_data="admin:notify")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="admin:users")],
    ])


def event_picker_keyboard(events, action):
    rows = []
    for event in events:
        date = format_event_datetime(event["event_date"])
        label = f"{event['title']} · {date}"[:60]
        rows.append([InlineKeyboardButton(
            text=label,
            callback_data=f"admin:{action}:{event['id']}"
        )])
    rows.append([InlineKeyboardButton(text="⬅️ В меню", callback_data="admin:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def edit_fields_keyboard(event_id):
    fields = [
        ("Название", "title"),
        ("Описание", "description"),
        ("Дата и время", "event_date"),
        ("Место проведения", "location"),
        ("Спикер", "speaker"),
        ("Вместимость", "capacity"),
        ("Фото", "photo_file_id"),
    ]
    rows = [[InlineKeyboardButton(
        text=label,
        callback_data=f"admin:edit_field:{event_id}:{field}"
    )] for label, field in fields]
    rows.append([InlineKeyboardButton(text="⬅️ В меню", callback_data="admin:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def attendance_keyboard(participants):
    rows = []
    for person in participants:
        is_present = bool(person["attended"])
        prefix = "✅" if is_present else "Отметить"
        action = "unattend" if is_present else "attend"
        rows.append([InlineKeyboardButton(
            text=f"{prefix} {person['full_name'][:42]}",
            callback_data=f"admin:{action}:{person['registration_id']}"
        )])
    rows.append([InlineKeyboardButton(text="⬅️ В меню", callback_data="admin:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)



def confirm_purge_keyboard(event_id):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="Да, удалить навсегда",
            callback_data=f"admin:purge_yes:{event_id}"
        ),
        InlineKeyboardButton(text="Нет", callback_data="admin:purge_no"),
    ]])


def notify_confirm_keyboard(event_id):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="📣 Разослать всем",
            callback_data=f"admin:notify_yes:{event_id}"
        ),
        InlineKeyboardButton(text="Отмена", callback_data="admin:notify_no"),
    ]])


def users_page_keyboard(users, page, total, page_size=8):
    rows = []
    for user in users:
        prefix = "🚫 " if user["is_banned"] else ""
        label = f"{prefix}{user['full_name']} · {user['course']} курс"[:60]
        rows.append([InlineKeyboardButton(
            text=label,
            callback_data=f"admin:user_info:{user['id']}:{page}"
        )])

    navigation = []
    if page > 0:
        navigation.append(InlineKeyboardButton(
            text="⬅️ Назад", callback_data=f"admin:users_page:{page - 1}"
        ))
    if (page + 1) * page_size < total:
        navigation.append(InlineKeyboardButton(
            text="Дальше ➡️", callback_data=f"admin:users_page:{page + 1}"
        ))
    if navigation:
        rows.append(navigation)
    rows.append([InlineKeyboardButton(text="⬅️ В меню", callback_data="admin:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def user_details_keyboard(user_id, page, is_banned, can_manage=True):
    rows = []
    if can_manage:
        action = "user_unban" if is_banned else "user_ban"
        label = "Разблокировать пользователя ✅" if is_banned else "Заблокировать пользователя 🚫"
        rows.append([InlineKeyboardButton(
            text=label,
            callback_data=f"admin:{action}:{user_id}:{page}"
        )])
    rows.append([InlineKeyboardButton(
        text="⬅️ К списку пользователей",
        callback_data=f"admin:users_page:{page}"
    )])
    rows.append([InlineKeyboardButton(text="⬅️ В меню", callback_data="admin:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
