"""Persistent per-tenant request budgets for expensive API operations."""
from __future__ import annotations

import time

from sqlalchemy import text

from .database import core_database_connection


def _consume_window(user_id: str, bucket_key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
    now = int(time.time())
    window_id = now - (now % window_seconds)
    with core_database_connection() as connection:
        # Keep only the current and previous day for this tenant.
        connection.execute(
            text("DELETE FROM api_rate_limits WHERE window_id < :cutoff"),
            {"cutoff": now - (2 * 86400)},
        )
        count = connection.execute(
            text("""
                INSERT INTO api_rate_limits (user_id, bucket_key, window_id, request_count)
                VALUES (:user_id, :bucket_key, :window_id, 1)
                ON CONFLICT (user_id, bucket_key, window_id)
                DO UPDATE SET request_count = api_rate_limits.request_count + 1
                RETURNING request_count
            """),
            {
                "user_id": user_id,
                "bucket_key": bucket_key,
                "window_id": window_id,
            },
        ).scalar_one()
    retry_after = window_seconds - (now % window_seconds)
    return int(count) <= int(limit), retry_after


def enforce_usage_limit(
    user_id: str,
    bucket_key: str,
    per_minute: int,
    per_day: int,
) -> tuple[bool, int]:
    """Atomically consume minute and UTC-day budgets for one verified tenant."""
    allowed, retry_after = _consume_window(
        user_id, f"{bucket_key}:minute", per_minute, 60
    )
    if not allowed:
        return False, retry_after
    allowed, retry_after = _consume_window(
        user_id, f"{bucket_key}:day", per_day, 86400
    )
    return allowed, retry_after
