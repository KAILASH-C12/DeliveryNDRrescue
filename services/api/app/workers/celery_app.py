from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "dellivery_ndr_rescue",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Kolkata",
    enable_utc=True,
    beat_schedule={
        "poll-tms-ndrs-every-2m": {
            "task": "app.workers.tasks.poll_tms_ndrs_task",
            "schedule": 120.0,
        },
        "process-outbox-every-30s": {
            "task": "app.workers.tasks.process_outbox_task",
            "schedule": 30.0,
        },
        "dispatch-reminders-every-60s": {
            "task": "app.workers.tasks.dispatch_reminders_task",
            "schedule": 60.0,
        },
    },
)
