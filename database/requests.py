import sqlite3
from datetime import datetime, timedelta

from database.database import DB_PATH


def _set_telegram_id(connection, user_id, telegram_id):
    """Сохраняет Telegram ID в анкете пользователя."""
    connection.execute(
        "UPDATE users SET telegram_id = NULL WHERE telegram_id = ? AND id != ?",
        (telegram_id, user_id)
    )
    connection.execute(
        "UPDATE users SET telegram_id = ? WHERE id = ?",
        (telegram_id, user_id)
    )


def save_user(username, phone, full_name, course, faculty, telegram_id=None):
    """Сохраняет анкету или обновляет её по username/телефону."""
    if not username and not phone:
        raise ValueError("Для пользователя нужен username или номер телефона")

    username = username or None
    phone = phone or None

    with sqlite3.connect(DB_PATH) as connection:
        if username:
            row = connection.execute(
                "SELECT id FROM users WHERE username = ?", (username,)
            ).fetchone()
        else:
            row = connection.execute(
                "SELECT id FROM users WHERE phone = ?", (phone,)
            ).fetchone()

        values = (telegram_id, username, phone, full_name.upper(), course, faculty)
        if row:
            user_id = row[0]
            if telegram_id is not None:
                _set_telegram_id(connection, user_id, telegram_id)
            connection.execute("""
                UPDATE users
                SET telegram_id = COALESCE(?, telegram_id), username = ?, phone = ?,
                    full_name = ?, course = ?, faculty = ?
                WHERE id = ?
            """, (*values, user_id))
        else:
            if telegram_id is not None:
                connection.execute(
                    "UPDATE users SET telegram_id = NULL WHERE telegram_id = ?",
                    (telegram_id,)
                )
            cursor = connection.execute("""
                INSERT INTO users
                    (telegram_id, username, phone, full_name, course, faculty)
                VALUES (?, ?, ?, ?, ?, ?)
            """, values)
            user_id = cursor.lastrowid


def save_user_telegram_id(username=None, phone=None, telegram_id=None):
    """Сохраняет Telegram ID в найденной по username или телефону анкете."""
    if telegram_id is None or (not username and not phone):
        return False
    with sqlite3.connect(DB_PATH) as connection:
        if username:
            user = connection.execute(
                "SELECT id FROM users WHERE username = ?", (username,)
            ).fetchone()
        else:
            user = connection.execute(
                "SELECT id FROM users WHERE phone = ?", (phone,)
            ).fetchone()
        if user is None:
            return False
        _set_telegram_id(connection, user[0], telegram_id)
        return True


def get_telegram_ids():
    """Возвращает Telegram ID пользователей для личной рассылки."""
    with sqlite3.connect(DB_PATH) as connection:
        return [row[0] for row in connection.execute(
            "SELECT telegram_id FROM users WHERE telegram_id IS NOT NULL ORDER BY id"
        ).fetchall()]


def get_user_event_registrations(telegram_id):
    """Возвращает все активные записи пользователя на мероприятия."""
    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute("""
            SELECT events.id,
                   events.title,
                   events.description,
                   events.event_date,
                   events.location,
                   events.speaker,
                   events.status AS event_status,
                   events.photo_file_id,
                   registrations.registered_at
            FROM users
            JOIN registrations ON registrations.user_id = users.id
            JOIN events ON events.id = registrations.event_id
            WHERE users.telegram_id = ?
              AND registrations.status = 'active'
            ORDER BY datetime(events.event_date)
        """, (telegram_id,)).fetchall()


def count_users_for_admin():
    with sqlite3.connect(DB_PATH) as connection:
        return connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]


def get_users_page(page, page_size=8):
    offset = page * page_size
    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute("""
            SELECT id, telegram_id, username, full_name, course, faculty, is_banned
            FROM users
            ORDER BY full_name COLLATE NOCASE, id
            LIMIT ? OFFSET ?
        """, (page_size, offset)).fetchall()


def get_user_admin_details(user_id):
    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute("""
            SELECT users.id, users.telegram_id, users.username, users.full_name,
                   users.course, users.faculty, users.is_banned,
                   COALESCE(SUM(CASE WHEN registrations.attended = 1 THEN 1 ELSE 0 END), 0)
                       AS visit_count
            FROM users
            LEFT JOIN registrations ON registrations.user_id = users.id
            WHERE users.id = ?
            GROUP BY users.id
        """, (user_id,)).fetchone()


def set_user_banned(user_id, is_banned):
    with sqlite3.connect(DB_PATH) as connection:
        cursor = connection.execute(
            "UPDATE users SET is_banned = ? WHERE id = ?",
            (int(bool(is_banned)), user_id)
        )
        return cursor.rowcount > 0


def is_user_banned(telegram_id, username=None, phone=None):
    """Проверяет блокировку и привязывает найденный профиль к текущему ID."""
    with sqlite3.connect(DB_PATH) as connection:
        user = connection.execute(
            "SELECT id, is_banned FROM users WHERE telegram_id = ?", (telegram_id,)
        ).fetchone()
        if user is None and username:
            user = connection.execute(
                "SELECT id, is_banned FROM users WHERE username = ?", (username,)
            ).fetchone()
        if user is None and phone:
            user = connection.execute(
                "SELECT id, is_banned FROM users WHERE phone = ?", (phone,)
            ).fetchone()
        if user is None:
            return False
        _set_telegram_id(connection, user[0], telegram_id)
        return bool(user[1])


def get_events_next_month():
    """Возвращает неотменённые мероприятия в следующие 30 дней."""
    now = datetime.now()
    end = now + timedelta(days=30)

    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute("""
            SELECT
                events.id,
                events.title,
                events.description,
                events.event_date,
                events.location,
                events.speaker,
                events.capacity,
                events.photo_file_id,
                (
                    SELECT COUNT(*)
                    FROM registrations
                    WHERE registrations.event_id = events.id
                      AND registrations.status = 'active'
                ) AS booked
            FROM events
            WHERE datetime(events.event_date) >= datetime(?)
              AND datetime(events.event_date) <= datetime(?)
              AND events.status NOT IN ('cancelled', 'canceled')
            ORDER BY datetime(events.event_date)
        """, (now.isoformat(sep=" "), end.isoformat(sep=" "))).fetchall()

EDITABLE_EVENT_FIELDS = {
    "title", "description", "event_date", "location", "speaker", "capacity", "photo_file_id"
}


def add_event(title, description, event_date, location: str, speaker, capacity, photo_file_id=None):
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("""
            INSERT INTO events (title, description, event_date, location, speaker, capacity, photo_file_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (title, description, event_date, location, speaker, capacity, photo_file_id))


def get_events_for_admin(include_cancelled=False):
    query = "SELECT id, title, description, event_date, location, speaker, capacity, status, photo_file_id FROM events"
    if not include_cancelled:
        query += " WHERE status NOT IN ('cancelled', 'canceled')"
    query += " ORDER BY datetime(event_date) DESC"
    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(query).fetchall()


def get_event(event_id):
    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()


def update_event_field(event_id, field, value):
    if field not in EDITABLE_EVENT_FIELDS:
        raise ValueError("Недопустимое поле мероприятия")
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            f"UPDATE events SET {field} = ? WHERE id = ?",
            (value, event_id)
        )


def cancel_event(event_id):
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute(
            "UPDATE events SET status = 'cancelled' WHERE id = ?", (event_id,)
        )


def get_event_attendance(event_id):
    with sqlite3.connect(DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        event = connection.execute(
            "SELECT * FROM events WHERE id = ?", (event_id,)
        ).fetchone()
        if event is None:
            return None, []
        participants = connection.execute("""
            SELECT registrations.id AS registration_id,
                   users.full_name, users.faculty, registrations.attended
            FROM registrations
            JOIN users ON users.id = registrations.user_id
            WHERE registrations.event_id = ?
              AND registrations.status = 'active'
            ORDER BY users.full_name
        """, (event_id,)).fetchall()
        return event, participants


def set_attendance(registration_id, attended):
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("""
            UPDATE registrations
            SET attended = ?
            WHERE id = ? AND status = 'active'
        """, (int(attended), registration_id))



import sqlite3
from database.database import DB_PATH

def delete_event_permanently(event_id):
    """Удаляет мероприятие и его регистрации, но сохраняет анкеты пользователей."""
    with sqlite3.connect(DB_PATH) as connection:
        exists = connection.execute(
            "SELECT 1 FROM events WHERE id = ?", (event_id,)
        ).fetchone()
        if exists is None:
            return False
        connection.execute(
            "DELETE FROM registrations WHERE event_id = ?", (event_id,)
        )
        connection.execute(
            "DELETE FROM events WHERE id = ?", (event_id,)
        )
        return True


def cancel_user_event_registration(telegram_id, event_id):
    """Отменяет активную запись пользователя на ещё не начавшееся мероприятие."""
    with sqlite3.connect(DB_PATH, timeout=10) as connection:
        connection.execute("BEGIN IMMEDIATE")
        registration = connection.execute("""
            SELECT registrations.id, events.event_date
            FROM users
            JOIN registrations ON registrations.user_id = users.id
            JOIN events ON events.id = registrations.event_id
            WHERE users.telegram_id = ?
              AND events.id = ?
              AND registrations.status = 'active'
        """, (telegram_id, event_id)).fetchone()
        if registration is None:
            return "not_registered"

        is_past = connection.execute(
            "SELECT datetime(?) <= datetime('now', 'localtime')",
            (registration[1],)
        ).fetchone()[0]
        if is_past:
            return "closed"

        connection.execute("""
            UPDATE registrations
            SET status = 'cancelled', attended = 0
            WHERE id = ? AND status = 'active'
        """, (registration[0],))
        return "cancelled"


def register_user_for_event(event_id, username=None, phone=None, telegram_id=None):
    """Записывает пользователя, атомарно проверяя мероприятие и свободные места."""
    if not username and not phone:
        return "profile_not_found"

    with sqlite3.connect(DB_PATH, timeout=10) as connection:
        connection.execute("BEGIN IMMEDIATE")
        if username:
            user = connection.execute(
                "SELECT id FROM users WHERE username = ?", (username,)
            ).fetchone()
        else:
            user = connection.execute(
                "SELECT id FROM users WHERE phone = ?", (phone,)
            ).fetchone()
        if user is None:
            return "profile_not_found"

        if telegram_id is not None:
            _set_telegram_id(connection, user[0], telegram_id)

        event = connection.execute(
            "SELECT status, event_date, capacity FROM events WHERE id = ?",
            (event_id,)
        ).fetchone()
        if event is None or event[0] != "open":
            return "closed"
        if connection.execute(
            "SELECT datetime(?) <= datetime('now', 'localtime')", (event[1],)
        ).fetchone()[0]:
            return "closed"

        registration = connection.execute(
            "SELECT id, status FROM registrations WHERE user_id = ? AND event_id = ?",
            (user[0], event_id)
        ).fetchone()
        if registration and registration[1] == "active":
            return "already_registered"

        booked = connection.execute(
            "SELECT COUNT(*) FROM registrations WHERE event_id = ? AND status = 'active'",
            (event_id,)
        ).fetchone()[0]
        if booked >= event[2]:
            return "full"

        if registration:
            connection.execute("""
                UPDATE registrations
                SET status = 'active', attended = 0, registered_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (registration[0],))
        else:
            connection.execute("""
                INSERT INTO registrations (user_id, event_id, status, attended)
                VALUES (?, ?, 'active', 0)
            """, (user[0], event_id))
        return "registered"
