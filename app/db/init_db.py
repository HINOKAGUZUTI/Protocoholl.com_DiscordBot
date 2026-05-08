import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent.parent / "data" / "bot.db"


def init_db() -> None:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            name            TEXT    NOT NULL,
            organizer       TEXT    NOT NULL,
            min_participants INTEGER NOT NULL,
            max_participants INTEGER,
            scheduled_start TEXT    NOT NULL,
            scheduled_end   TEXT    NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS event_participants (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id        INTEGER NOT NULL REFERENCES events(id),
            discord_user_id TEXT    NOT NULL,
            username        TEXT    NOT NULL,
            joined_at       TEXT    NOT NULL DEFAULT (datetime('now'))
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS event_results (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id        INTEGER NOT NULL REFERENCES events(id),
            discord_user_id TEXT    NOT NULL,
            username        TEXT    NOT NULL,
            rank            INTEGER NOT NULL,
            recorded_at     TEXT    NOT NULL DEFAULT (datetime('now'))
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            discord_user_id TEXT    PRIMARY KEY,
            username        TEXT    NOT NULL,
            rate            INTEGER NOT NULL DEFAULT 1000,
            last_joined_at  TEXT
        )
    """)

    # マイグレーション
    event_cols = [row[1] for row in cur.execute("PRAGMA table_info(events)").fetchall()]
    if "status" not in event_cols:
        cur.execute("ALTER TABLE events ADD COLUMN status TEXT NOT NULL DEFAULT 'open'")

    user_cols = [row[1] for row in cur.execute("PRAGMA table_info(users)").fetchall()]
    if "rate" not in user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN rate INTEGER NOT NULL DEFAULT 1000")

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print(f"DB initialized at {DB_PATH}")
