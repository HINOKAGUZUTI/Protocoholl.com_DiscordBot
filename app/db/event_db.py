import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent.parent.parent / "data" / "bot.db"


@dataclass
class Event:
    id: int
    name: str
    organizer: str
    min_participants: int
    max_participants: int | None
    scheduled_start: datetime
    scheduled_end: datetime


def insert_event(
    name: str,
    organizer: str,
    min_participants: int,
    max_participants: int | None,
    scheduled_start: datetime,
    scheduled_end: datetime,
) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO events
                (name, organizer, min_participants, max_participants, scheduled_start, scheduled_end)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                organizer,
                min_participants,
                max_participants,
                scheduled_start.isoformat(),
                scheduled_end.isoformat(),
            ),
        )


def add_participant(event_id: int, discord_user_id: str, username: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO event_participants (event_id, discord_user_id, username)
            VALUES (?, ?, ?)
            """,
            (event_id, discord_user_id, username),
        )


def get_all_events() -> list[Event]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM events ORDER BY scheduled_start"
        ).fetchall()
    return [
        Event(
            id=r["id"],
            name=r["name"],
            organizer=r["organizer"],
            min_participants=r["min_participants"],
            max_participants=r["max_participants"],
            scheduled_start=datetime.fromisoformat(r["scheduled_start"]),
            scheduled_end=datetime.fromisoformat(r["scheduled_end"]),
        )
        for r in rows
    ]
