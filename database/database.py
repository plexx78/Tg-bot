from pathlib import Path
import sqlite3

from database.models import EVENTS_TABLE, REGISTRATIONS_TABLE, USERS_TABLE

DB_PATH = Path(__file__).resolve().parent.parent / "club.db"


def create_database():
    """Создаёт таблицы и обновляет старую таблицу users при необходимости."""
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'"
        ).fetchone()

        if not exists:
            connection.execute(USERS_TABLE)
        else:
            columns = connection.execute("PRAGMA table_info(users)").fetchall()
            names = {column[1] for column in columns}
            username_required = any(
                column[1] == "username" and column[3] for column in columns
            )
            if "phone" not in names or username_required:
                phone_value = "phone" if "phone" in names else "NULL"
                telegram_id_value = "telegram_id" if "telegram_id" in names else "NULL"
                is_banned_value = "is_banned" if "is_banned" in names else "0"
                connection.execute(USERS_TABLE.replace("CREATE TABLE users", "CREATE TABLE users_new"))
                connection.execute(f"""
                    INSERT INTO users_new
                        (id, telegram_id, is_banned, username, phone, full_name,
                         course, faculty, registered_at)
                    SELECT id, {telegram_id_value}, {is_banned_value}, username,
                           {phone_value}, full_name, course, faculty, registered_at
                    FROM users
                """)
                connection.execute("DROP TABLE users")
                connection.execute("ALTER TABLE users_new RENAME TO users")

        user_columns = {
            column[1] for column in connection.execute("PRAGMA table_info(users)")
        }
        if "telegram_id" not in user_columns:
            connection.execute("ALTER TABLE users ADD COLUMN telegram_id INTEGER")
        if "is_banned" not in user_columns:
            connection.execute(
                "ALTER TABLE users ADD COLUMN is_banned INTEGER NOT NULL DEFAULT 0"
            )

        old_chat_table = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='user_chats'"
        ).fetchone()
        if old_chat_table:
            connection.execute("""
                UPDATE users
                SET telegram_id = (
                    SELECT user_chats.chat_id
                    FROM user_chats
                    WHERE user_chats.user_id = users.id
                )
                WHERE telegram_id IS NULL
                  AND EXISTS (
                    SELECT 1 FROM user_chats WHERE user_chats.user_id = users.id
                  )
            """)
            connection.execute("DROP TABLE user_chats")

        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_users_telegram_id
            ON users(telegram_id) WHERE telegram_id IS NOT NULL
        """)
        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username
            ON users(username) WHERE username IS NOT NULL
        """)
        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_users_phone
            ON users(phone) WHERE phone IS NOT NULL
        """)
        connection.execute(EVENTS_TABLE)
        event_columns = {
            column[1] for column in connection.execute("PRAGMA table_info(events)")
        }
        if "photo_file_id" not in event_columns:
            connection.execute("ALTER TABLE events ADD COLUMN photo_file_id TEXT")
        connection.execute(REGISTRATIONS_TABLE)
        registration_columns = {
            column[1] for column in connection.execute("PRAGMA table_info(registrations)")
        }
        if "attended" not in registration_columns:
            connection.execute(
                "ALTER TABLE registrations ADD COLUMN attended INTEGER NOT NULL DEFAULT 0"
            )
        connection.execute("PRAGMA foreign_keys = ON")


