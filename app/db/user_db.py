import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent.parent.parent / "data" / "bot.db"


@dataclass
class User:
    discord_user_id: str
    username: str
    rate: int
    last_joined_at: datetime | None


def get_top_users(limit: int = 20) -> list[User]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM users ORDER BY rate DESC LIMIT ?", (limit,)
        ).fetchall()
    return [
        User(
            discord_user_id=r["discord_user_id"],
            username=r["username"],
            rate=r["rate"],
            last_joined_at=datetime.fromisoformat(r["last_joined_at"]) if r["last_joined_at"] else None,
        )
        for r in rows
    ]


def get_user_with_rank(discord_user_id: str) -> tuple[User, int] | None:
    """(User, 順位) を返す。未登録なら None。"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM users WHERE discord_user_id = ?", (discord_user_id,)
        ).fetchone()
        if row is None:
            return None
        rank = conn.execute(
            "SELECT COUNT(*) + 1 FROM users WHERE rate > ?", (row["rate"],)
        ).fetchone()[0]
    return (
        User(
            discord_user_id=row["discord_user_id"],
            username=row["username"],
            rate=row["rate"],
            last_joined_at=datetime.fromisoformat(row["last_joined_at"]) if row["last_joined_at"] else None,
        ),
        rank,
    )


def get_rates(discord_user_ids: list[str]) -> dict[str, int]:
    """discord_user_id -> rate のマップを返す。"""
    with sqlite3.connect(DB_PATH) as conn:
        placeholders = ",".join("?" * len(discord_user_ids))
        rows = conn.execute(
            f"SELECT discord_user_id, rate FROM users WHERE discord_user_id IN ({placeholders})",
            discord_user_ids,
        ).fetchall()
    return {r[0]: r[1] for r in rows}


def update_rates(rate_changes: dict[str, int]) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.executemany(
            "UPDATE users SET rate = rate + ? WHERE discord_user_id = ?",
            [(change, uid) for uid, change in rate_changes.items()],
        )


K = 32

def calc_pairwise_elo(
    results: dict[str, tuple[str, int]],
    current_rates: dict[str, int],
) -> dict[str, int]:
    """
    results: {discord_user_id: (username, rank)}
    戻り値: {discord_user_id: レート変動量（整数）}
    """
    players = list(results.keys())
    changes: dict[str, float] = {uid: 0.0 for uid in players}

    for i in range(len(players)):
        for j in range(i + 1, len(players)):
            uid_a, uid_b = players[i], players[j]
            rank_a = results[uid_a][1]
            rank_b = results[uid_b][1]
            rate_a = current_rates[uid_a]
            rate_b = current_rates[uid_b]

            e_a = 1 / (1 + 10 ** ((rate_b - rate_a) / 400))
            e_b = 1 - e_a

            if rank_a < rank_b:
                s_a, s_b = 1.0, 0.0
            elif rank_a > rank_b:
                s_a, s_b = 0.0, 1.0
            else:
                s_a, s_b = 0.5, 0.5

            changes[uid_a] += K * (s_a - e_a)
            changes[uid_b] += K * (s_b - e_b)

    return {uid: round(delta) for uid, delta in changes.items()}


def register_users_if_not_exist(users: list[tuple[str, str]]) -> None:
    """users: [(discord_user_id, username), ...]
    すでに登録済みのユーザーはスキップする。
    """
    with sqlite3.connect(DB_PATH) as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO users (discord_user_id, username) VALUES (?, ?)",
            users,
        )


def get_user(discord_user_id: str) -> User | None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM users WHERE discord_user_id = ?", (discord_user_id,)
        ).fetchone()
    if row is None:
        return None
    return User(
        discord_user_id=row["discord_user_id"],
        username=row["username"],
        rate=row["rate"],
        last_joined_at=datetime.fromisoformat(row["last_joined_at"]) if row["last_joined_at"] else None,
    )


def update_last_joined_at(discord_user_id: str, iso_str: str) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "UPDATE users SET last_joined_at = ? WHERE discord_user_id = ?",
            (iso_str, discord_user_id),
        )
