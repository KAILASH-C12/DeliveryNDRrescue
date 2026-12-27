import logging

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.integrations.tms_client import DelliveryTMSClient
from app.services.ingestion_service import sync_ndrs_from_tms
from app.services.outbox_service import process_pending_outbox
from app.services.reminder_service import dispatch_due_reminders
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.workers.tasks.poll_tms_ndrs_task")
def poll_tms_ndrs_task(max_pages: int = 2) -> dict:
    settings = get_settings()
    if not settings.tms_api_key:
        return {"skipped": True, "reason": "TMS_API_KEY not set"}
    db = SessionLocal()
    try:
        client = DelliveryTMSClient(api_key=settings.tms_api_key)
        res = sync_ndrs_from_tms(db, client, status="open", max_pages=max_pages)
        logger.info("Polled TMS NDRs", extra={"extra_fields": res})
        return res
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.process_outbox_task")
def process_outbox_task(limit: int = 20) -> dict:
    settings = get_settings()
    if not settings.tms_api_key:
        return {"skipped": True, "reason": "TMS_API_KEY not set"}
    db = SessionLocal()
    try:
        client = DelliveryTMSClient(api_key=settings.tms_api_key)
        res = process_pending_outbox(db, client, limit=limit)
        logger.info("Processed TMS outbox", extra={"extra_fields": res})
        return res
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.dispatch_reminders_task")
def dispatch_reminders_task() -> dict:
    db = SessionLocal()
    try:
        res = dispatch_due_reminders(db)
        logger.info("Dispatched reminders", extra={"extra_fields": res})
        return res
    finally:
        db.close()
