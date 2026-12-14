from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

FACULTIES = (
    "ПММ", "Физ. Фак.", "Юр. Фак.", "Эконом. Фак.",
    "ФКН", "МБФ", "Фарм. Фак.", "Фил. Фак", "Ист. Фак",
    "Жур. Фак", "ФМО", "ФГГТ", "Геол. Фак", "Хим. Фак",
    "ФИПСИ", "Мат. Фак", "РГФ"
)

COURSES = (1, 2, 3, 4, 5, 6)
EVENTS_BUTTON_TEXT = "Мероприятия на ближайший месяц 📅"
MY_SIGNUPS_BUTTON_TEXT = "Мои записи 📝"


def phone_request_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(
            text="Отправить номер телефона",
            request_contact=True
        )]],
        resize_keyboard=True,
        one_time_keyboard=True
    )


def course_keyboard():
    rows = []
    for index in range(0, len(COURSES), 2):
        row = [InlineKeyboardButton(
            text=f"{COURSES[index]}-й курс",
            callback_data=f"course:{COURSES[index]}"
        )]
        if index + 1 < len(COURSES):
            row.append(InlineKeyboardButton(
                text=f"{COURSES[index + 1]}-й курс",
                callback_data=f"course:{COURSES[index + 1]}"
            ))
        rows.append(row)

    return InlineKeyboardMarkup(inline_keyboard=rows)

def faculty_keyboard():
    rows = []
    for index in range(0, len(FACULTIES), 2):
        row = [InlineKeyboardButton(
            text=FACULTIES[index], callback_data=f"faculty:{index}"
        )]
        if index + 1 < len(FACULTIES):
            row.append(InlineKeyboardButton(
                text=FACULTIES[index + 1], callback_data=f"faculty:{index + 1}"
            ))
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def event_menu_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=EVENTS_BUTTON_TEXT)],
            [KeyboardButton(text=MY_SIGNUPS_BUTTON_TEXT)],
        ],
        resize_keyboard=True
    )



def event_registration_keyboard(event_id):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="Записаться✅",
            callback_data=f"event:register:{event_id}"
        )
    ]])


def signup_cancel_keyboard(event_id):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="Отмена записи ❌",
            callback_data=f"event:cancel:{event_id}"
        )
    ]])
