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
    status: str  # 'open' | 'closed'


@dataclass
class Participant:
    id: int
    event_id: int
    discord_user_id: str
    username: str
    joined_at: datetime


def _row_to_event(r: sqlite3.Row) -> Event:
    return Event(
        id=r["id"],
        name=r["name"],
        organizer=r["organizer"],
        min_participants=r["min_participants"],
        max_participants=r["max_participants"],
        scheduled_start=datetime.fromisoformat(r["scheduled_start"]),
        scheduled_end=datetime.fromisoformat(r["scheduled_end"]),
        status=r["status"],
    )


# ── イベント ────────────────────────────────────────────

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


def delete_event(event_id: int) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM event_participants WHERE event_id = ?", (event_id,))
        conn.execute("DELETE FROM events WHERE id = ?", (event_id,))


def close_event(event_id: int) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("UPDATE events SET status = 'closed' WHERE id = ?", (event_id,))


def get_closed_events_by_organizer(organizer: str) -> list[Event]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM events WHERE organizer = ? AND status = 'closed' ORDER BY scheduled_start",
            (organizer,),
        ).fetchall()
    return [_row_to_event(r) for r in rows]


def has_results(event_id: int) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT 1 FROM event_results WHERE event_id = ?", (event_id,)
        ).fetchone()
    return row is not None


def save_event_results(event_id: int, results: dict[str, tuple[str, int]]) -> None:
    """results: {discord_user_id: (username, rank)}"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.executemany(
            "INSERT INTO event_results (event_id, discord_user_id, username, rank) VALUES (?, ?, ?, ?)",
            [(event_id, uid, username, rank) for uid, (username, rank) in results.items()],
        )
        conn.execute("UPDATE events SET status = 'finished' WHERE id = ?", (event_id,))


def get_finished_events() -> list[Event]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM events WHERE status = 'finished' ORDER BY scheduled_start"
        ).fetchall()
    return [_row_to_event(r) for r in rows]


def get_event_results(event_id: int) -> list[tuple[str, int]]:
    """(username, rank) を rank 昇順で返す。"""
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT username, rank FROM event_results WHERE event_id = ? ORDER BY rank, username",
            (event_id,),
        ).fetchall()
    return [(r[0], r[1]) for r in rows]


def get_all_events() -> list[Event]:
    """受付中（open）のイベントのみ返す。"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM events WHERE status = 'open' ORDER BY scheduled_start"
        ).fetchall()
    return [_row_to_event(r) for r in rows]


def get_all_events_including_closed() -> list[Event]:
    """受付終了を含む全イベントを返す。"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM events ORDER BY scheduled_start"
        ).fetchall()
    return [_row_to_event(r) for r in rows]


def get_events_by_organizer(organizer: str) -> list[Event]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM events WHERE organizer = ? ORDER BY scheduled_start",
            (organizer,),
        ).fetchall()
    return [_row_to_event(r) for r in rows]


def get_closeable_events(organizer: str) -> list[Event]:
    """主催者が自分 かつ open かつ 下限人数を満たしているイベントを返す。"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT e.* FROM events e
            WHERE e.organizer = ?
              AND e.status = 'open'
              AND (
                SELECT COUNT(*) FROM event_participants
                WHERE event_id = e.id
              ) >= e.min_participants
            ORDER BY e.scheduled_start
            """,
            (organizer,),
        ).fetchall()
    return [_row_to_event(r) for r in rows]


# ── 参加者 ────────────────────────────────────────────

def add_participant(event_id: int, discord_user_id: str, username: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO event_participants (event_id, discord_user_id, username)
            VALUES (?, ?, ?)
            """,
            (event_id, discord_user_id, username),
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
