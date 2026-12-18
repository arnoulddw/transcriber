"""Durable transcription queue submission.

The web process only serializes work into ``background_jobs``. The dedicated
worker in :mod:`app.tasks.worker` owns execution, concurrency and recovery of
abandoned claims.
"""

from typing import Any, Callable, Mapping

from app.tasks.background_queue import enqueue_transcription_job


def submit_transcription_job(
    app_config: Mapping[str, Any],
    target: Callable[..., Any],
    *args: Any,
    commit: bool = True,
) -> int:
    """Persist a transcription payload for the dedicated worker process."""
    return enqueue_transcription_job(app_config, target, *args, commit=commit)
