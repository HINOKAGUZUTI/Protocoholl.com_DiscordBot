import os
import time
import asyncio
from datetime import datetime, timezone

import aiohttp

_token: str | None = None
_expires_at: float = 0
_lock: asyncio.Lock | None = None


def _get_lock() -> asyncio.Lock:
    global _lock
    if _lock is None:
        _lock = asyncio.Lock()
    return _lock


async def _get_token() -> str:
    global _token, _expires_at
    async with _get_lock():
        if _token and time.time() < _expires_at - 60:
            return _token
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://api.intra.42.fr/oauth/token",
                data={
                    "grant_type": "client_credentials",
                    "client_id": os.environ["FORTYTWO_CLIENT_ID"],
                    "client_secret": os.environ["FORTYTWO_CLIENT_SECRET"],
                },
            ) as resp:
                resp.raise_for_status()
                data = await resp.json()
        _token = data["access_token"]
        _expires_at = time.time() + data["expires_in"]
        return _token


def _parse_dt(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


async def get_latest_pool_point_after(username: str, after_iso: str | None) -> str | None:
    """
    "Provided points to the pool." の最新 created_at を返す。
    after_iso より新しいものがなければ None を返す。
    after_iso が None のときは最新レコードがあればそれを返す。
    """
    token = await _get_token()
    async with aiohttp.ClientSession() as session:
        async with session.get(
            f"https://api.intra.42.fr/v2/users/{username}/correction_point_historics",
            headers={"Authorization": f"Bearer {token}"},
            params={
                "filter[reason]": "Provided points to the pool.",
                "sort": "-created_at",
            },
        ) as resp:
            resp.raise_for_status()
            records = await resp.json()

    if not records:
        return None

    latest = records[0]["created_at"]

    if after_iso is None:
        return latest

    if _parse_dt(latest) > _parse_dt(after_iso):
        return latest

    return None
