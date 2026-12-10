"""Durable PostgreSQL render-queue worker.

Run with: python -m app.render_worker
The web process only enqueues PostgreSQL render jobs; this worker claims them
with SKIP LOCKED and re-establishes the verified tenant context per job.
"""
from __future__ import annotations

import logging
import time
from threading import Event, Thread

from sqlalchemy import text

from .config import settings, validate_worker_settings
from .database import (
    core_database_connection,
    reset_database_tenant,
    set_database_tenant,
    verify_postgres_runtime_role,
)

logger = logging.getLogger("uceng.render_worker")
LEASE_MINUTES = 20
MAX_ATTEMPTS = 3
IDLE_SLEEP_SECONDS = 2


def _claim_one():
    with core_database_connection() as connection:
        row = connection.execute(
            text("""SELECT id, job_id, user_id, attempt_count
            FROM render_queue
            WHERE available_at <= CURRENT_TIMESTAMP
              AND (claimed_at IS NULL OR claimed_at < CURRENT_TIMESTAMP - (:lease_minutes * INTERVAL '1 minute'))
            ORDER BY queued_at
            FOR UPDATE SKIP LOCKED
            LIMIT 1"""),
            {"lease_minutes": LEASE_MINUTES},
        ).mappings().first()
        if row is None:
            return None
        connection.execute(
            text("""UPDATE render_queue
            SET claimed_at = CURRENT_TIMESTAMP, attempt_count = attempt_count + 1
            WHERE id = :queue_id"""),
            {"queue_id": row["id"]},
        )
        return dict(row)


def _renew_claim(queue_id: int, stop_event: Event):
    while not stop_event.wait(60):
        try:
            with core_database_connection() as connection:
                result = connection.execute(
                    text("UPDATE render_queue SET claimed_at = CURRENT_TIMESTAMP WHERE id = :queue_id"),
                    {"queue_id": queue_id},
                )
                if result.rowcount == 0:
                    return
        except Exception:
            logger.exception("Could not renew render queue lease %s", queue_id)
            return


def process_next_render_job() -> bool:
    """Claim and process one job. Returns False when the queue is currently empty."""
    claimed = _claim_one()
    if claimed is None:
        return False

    queue_id = claimed["id"]
    job_id = claimed["job_id"]
    owner_id = str(claimed["user_id"])
    attempt_count = int(claimed["attempt_count"]) + 1
    stop_heartbeat = Event()
    heartbeat = Thread(target=_renew_claim, args=(queue_id, stop_heartbeat), daemon=True)
    heartbeat.start()
    tenant_token = set_database_tenant(owner_id)
    try:
        with core_database_connection() as connection:
            job = connection.execute(
                text("SELECT * FROM render_jobs WHERE id = :job_id"),
                {"job_id": job_id},
            ).mappings().first()

        if job is None or job["status"] in {"completed", "failed"}:
            with core_database_connection() as connection:
                connection.execute(
                    text("DELETE FROM render_queue WHERE id = :queue_id"),
                    {"queue_id": queue_id},
                )
            return True

        if attempt_count > MAX_ATTEMPTS:
            with core_database_connection() as connection:
                connection.execute(
                    text("""UPDATE render_jobs SET status = 'failed',
                    error_message = 'Worker lease expired too many times.',
                    updated_at = CURRENT_TIMESTAMP WHERE id = :job_id"""),
                    {"job_id": job_id},
                )
                connection.execute(
                    text("DELETE FROM render_queue WHERE id = :queue_id"),
                    {"queue_id": queue_id},
                )
            return True

        # Import lazily so the worker module does not create an app/main import cycle.
        from .main import process_render_job

        process_render_job(
            job_id=job_id,
            media_id=job["source_media_id"],
            aspect_ratio=job["aspect_ratio"],
            audio_media_id=job["audio_media_id"],
            owner_id=owner_id,
        )

        with core_database_connection() as connection:
            refreshed = connection.execute(
                text("SELECT status FROM render_jobs WHERE id = :job_id"),
                {"job_id": job_id},
            ).mappings().first()
            if refreshed is None or refreshed["status"] in {"completed", "failed"}:
                connection.execute(
                    text("DELETE FROM render_queue WHERE id = :queue_id"),
                    {"queue_id": queue_id},
                )
            else:
                connection.execute(
                    text("""UPDATE render_queue
                    SET claimed_at = NULL, available_at = CURRENT_TIMESTAMP + INTERVAL '30 seconds',
                        last_error = 'Job did not reach a terminal state.'
                    WHERE id = :queue_id"""),
                    {"queue_id": queue_id},
                )
        return True
    except Exception as exc:
        logger.exception("Render queue job %s failed in worker attempt %s", job_id, attempt_count)
        with core_database_connection() as connection:
            if attempt_count >= MAX_ATTEMPTS:
                connection.execute(
                    text("""UPDATE render_jobs SET status = 'failed',
                    error_message = :error, updated_at = CURRENT_TIMESTAMP WHERE id = :job_id"""),
                    {"error": str(exc)[:500], "job_id": job_id},
                )
                connection.execute(
                    text("DELETE FROM render_queue WHERE id = :queue_id"),
                    {"queue_id": queue_id},
                )
            else:
                connection.execute(
                    text("""UPDATE render_queue
                    SET claimed_at = NULL,
                        available_at = CURRENT_TIMESTAMP + (:delay_seconds * INTERVAL '1 second'),
                        last_error = :error
                    WHERE id = :queue_id"""),
                    {"delay_seconds": min(30 * attempt_count, 300), "error": str(exc)[:500], "queue_id": queue_id},
                )
        return True
    finally:
        stop_heartbeat.set()
        heartbeat.join(timeout=2)
        reset_database_tenant(tenant_token)


def run_forever():
    validate_worker_settings()
    if settings.app_env.strip().lower() == "production":
        verify_postgres_runtime_role()
    if not settings.database_url.strip():
        raise RuntimeError("The durable render worker requires PostgreSQL DATABASE_URL.")
    logging.basicConfig(level=logging.INFO)
    logger.info("Durable render worker started.")
    while True:
        try:
            processed = process_next_render_job()
            if not processed:
                time.sleep(IDLE_SLEEP_SECONDS)
        except KeyboardInterrupt:
            logger.info("Durable render worker stopped.")
            return
        except Exception:
            logger.exception("Render worker loop error.")
            time.sleep(IDLE_SLEEP_SECONDS)


if __name__ == "__main__":
    run_forever()
