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


def is_already_registered(event_id: int, discord_user_id: str) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT 1 FROM event_participants WHERE event_id = ? AND discord_user_id = ?",
            (event_id, discord_user_id),
        ).fetchone()
    return row is not None


def count_participants(event_id: int) -> int:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM event_participants WHERE event_id = ?",
            (event_id,),
        ).fetchone()
    return row[0]


def delete_event(event_id: int) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM event_participants WHERE event_id = ?", (event_id,))
        conn.execute("DELETE FROM events WHERE id = ?", (event_id,))


def add_participant(event_id: int, discord_user_id: str, username: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO event_participants (event_id, discord_user_id, username)
            VALUES (?, ?, ?)
            """,
            (event_id, discord_user_id, username),
        )


@dataclass
class Participant:
    id: int
    event_id: int
    discord_user_id: str
    username: str
    joined_at: datetime


def get_events_by_organizer(organizer: str) -> list[Event]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM events WHERE organizer = ? ORDER BY scheduled_start",
            (organizer,),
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


def get_participants_by_event(event_id: int) -> list[Participant]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM event_participants WHERE event_id = ? ORDER BY joined_at",
            (event_id,),
        ).fetchall()
    return [
        Participant(
            id=r["id"],
            event_id=r["event_id"],
            discord_user_id=r["discord_user_id"],
            username=r["username"],
            joined_at=datetime.fromisoformat(r["joined_at"]),
        )
        for r in rows
    ]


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
