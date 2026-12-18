"""Drop the unused ``transcription_job_leases`` table.

The durable ``background_jobs`` queue owns job claims and heartbeats. Nothing
has read or written ``transcription_job_leases`` since then, and fresh
databases no longer create it.
"""

from __future__ import annotations


def upgrade(db) -> None:
    cursor = db.cursor()
    try:
        cursor.execute("DROP TABLE IF EXISTS transcription_job_leases")
        db.commit()
    finally:
        cursor.close()
