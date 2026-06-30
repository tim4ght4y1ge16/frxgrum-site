import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "frxgrum.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            display_name TEXT NOT NULL,
            avatar_color TEXT DEFAULT '#5B8DEF',
            bio TEXT DEFAULT '',
            is_banned INTEGER DEFAULT 0,
            premium_until TEXT,
            premium_forever INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL,
            name TEXT,
            created_by INTEGER,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS chat_members (
            chat_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            role TEXT DEFAULT 'member',
            joined_at TEXT NOT NULL,
            PRIMARY KEY (chat_id, user_id)
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            sender_id INTEGER NOT NULL,
            msg_type TEXT NOT NULL,
            content TEXT,
            file_path TEXT,
            created_at TEXT NOT NULL,
            is_deleted INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS gifts_catalog (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            emoji TEXT NOT NULL,
            description TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS user_gifts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            gift_id INTEGER NOT NULL,
            given_by TEXT DEFAULT 'admin',
            comment TEXT DEFAULT '',
            given_at TEXT NOT NULL
        );
        """
    )
    conn.commit()

    cur.execute("SELECT COUNT(*) AS c FROM gifts_catalog")
    if cur.fetchone()["c"] == 0:
        gifts = [
            ("Тортик", "🎂", "Праздничный подарок"),
            ("Роза", "🌹", "Романтичный подарок"),
            ("Мишка", "🧸", "Милый плюшевый мишка"),
            ("Сердце", "💝", "Подарок с сердцем"),
            ("Звезда", "⭐", "Звёздный подарок"),
            ("Ракета", "🚀", "Космический подарок"),
            ("Кольцо", "💍", "Кольцо"),
            ("Корона", "👑", "Королевский подарок"),
            ("Бриллиант", "💎", "Драгоценный подарок"),
            ("Шампанское", "🍾", "Праздничное шампанское"),
            ("Фейерверк", "🎆", "Яркий салют"),
            ("Подарочная коробка", "🎁", "Универсальный подарок"),
            ("Кубок", "🏆", "Кубок победителя"),
            ("Цветы", "💐", "Букет цветов"),
            ("Часы", "⌚", "Стильные часы"),
        ]
        cur.executemany(
            "INSERT INTO gifts_catalog (name, emoji, description) VALUES (?,?,?)",
            gifts,
        )
        conn.commit()
    conn.close()
