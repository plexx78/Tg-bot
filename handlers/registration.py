from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import re

from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove

from database.requests import save_user, save_user_telegram_id
from keyboards.user import COURSES, FACULTIES, course_keyboard, event_menu_keyboard, faculty_keyboard, phone_request_keyboard

router = Router()


class Registration(StatesGroup):
    waiting_for_contact = State()
    full_name = State()
    course = State()
    faculty = State()


async def ask_full_name(message: Message, state: FSMContext):
    await state.set_state(Registration.full_name)
    await message.answer("Напиши своё ФИО:", reply_markup=ReplyKeyboardRemove())


@router.message(CommandStart())
async def start_registration(message: Message, state: FSMContext):
    await state.clear()
    username = message.from_user.username
    await state.update_data(username=username, telegram_id=message.from_user.id)
    if username:
        save_user_telegram_id(username=username, telegram_id=message.from_user.id)

    if username is None:
        await state.set_state(Registration.waiting_for_contact)
        await message.answer(
            "У тебя не указан username в Telegram. "
            "Отправь свой номер кнопкой ниже, затем заполни анкету.",
            reply_markup=phone_request_keyboard()
        )
        return

    await ask_full_name(message, state)


@router.message(Registration.waiting_for_contact, F.contact)
async def receive_contact(message: Message, state: FSMContext):
    contact = message.contact
    if contact.user_id != message.from_user.id:
        await message.answer("Отправь свой номер кнопкой под сообщением.")
        return

    await state.update_data(phone=contact.phone_number)
    save_user_telegram_id(phone=contact.phone_number, telegram_id=message.from_user.id)
    await ask_full_name(message, state)


@router.message(Registration.waiting_for_contact)
async def remind_to_share_contact(message: Message):
    await message.answer("Нажми кнопку «Отправить номер телефона» под сообщением.")


@router.message(Registration.full_name)
async def receive_full_name(message: Message, state: FSMContext):
    full_name = " ".join((message.text or "").split())
    fio_pattern = r"^[А-Яа-яЁё]{2,}(?: [А-Яа-яЁё]{2,}){2}$"
    if not re.fullmatch(fio_pattern, full_name):
        await message.answer(
            "Введи ФИО полностью: фамилию, имя и отчество. "
            "Используй только кириллицу и пробелы.\n"
            "Например: Иванов Иван Иванович."
        )
        return

    await state.update_data(full_name=full_name)
    await state.set_state(Registration.course)
    await message.answer("Выбери свой курс:", reply_markup=course_keyboard())


@router.callback_query(Registration.course, F.data.startswith("course:"))
async def receive_course(callback: CallbackQuery, state: FSMContext):
    try:
        course = int(callback.data.split(":", maxsplit=1)[1])
        if course not in COURSES:
            raise ValueError
    except (ValueError, IndexError):
        await callback.answer("Не удалось определить курс.", show_alert=True)
        return

    await state.update_data(course=course)
    await state.set_state(Registration.faculty)
    await callback.answer(f"Выбран {course}-й курс")
    await callback.message.edit_text(
        "Выбери свой факультет:",
        reply_markup=faculty_keyboard()
    )


@router.callback_query(Registration.faculty, F.data.startswith("faculty:"))
async def receive_faculty(callback: CallbackQuery, state: FSMContext):
    try:
        faculty_index = int(callback.data.split(":", maxsplit=1)[1])
        faculty = FACULTIES[faculty_index]
    except (ValueError, IndexError):
        await callback.answer("Не удалось определить факультет.", show_alert=True)
        return

    data = await state.get_data()
    save_user(
        username=data.get("username"),
        phone=data.get("phone"),
        full_name=data["full_name"],
        course=data["course"],
        faculty=faculty,
        telegram_id=data.get("telegram_id"),
    )
    await state.clear()
    answer = "\n".join([
        "Анкета сохранена!",
        f"ФИО: {data['full_name']}",
        f"Курс: {data['course']}",
        f"Факультет: {faculty}",
    ])
    await callback.answer("Факультет выбран")
    await callback.message.edit_text(f"Факультет выбран: {faculty}")
    await callback.message.answer(answer, reply_markup=event_menu_keyboard())


@router.message(Registration.faculty)
async def remind_to_choose_faculty(message: Message):
    await message.answer("Выбери факультет кнопкой прямо под сообщением с вопросом.")




