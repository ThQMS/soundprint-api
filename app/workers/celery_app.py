from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "music-fingerprint",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    # Serialization
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],

    # Results
    result_expires=3600,                      # discard results after 1 h

    # Routing — all tasks go to the dedicated "fingerprint" queue
    task_routes={"app.workers.tasks.*": {"queue": "fingerprint"}},

    # Worker
    worker_max_tasks_per_child=100,           # recycle after 100 tasks; prevents librosa memory leaks
    worker_prefetch_multiplier=1,             # fair dispatch for long-running tasks
    task_acks_late=True,                      # ack only after the task finishes (safe retry on crash)
    task_track_started=True,                  # emit STARTED state so status polling shows "processing"

    # Default retry policy (overridable per-task via @task(max_retries=...))
    task_max_retries=3,
    task_default_retry_delay=5,
)
