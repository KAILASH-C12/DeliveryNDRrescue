"""Ingest REAL NDR events from the Dellivery TMS sandbox (or supplied ndr_events.jsonl)
into the application database — zero fabricated KPIs or mock shipments."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api"))

from app.core.config import get_settings
from app.core.database import SessionLocal, init_db
from app.integrations.tms_client import DelliveryTMSClient
from app.services.ingestion_service import sync_ndrs_from_tms, upsert_ndr_event


def seed_from_live_tms(max_pages: int = 4) -> None:
    settings = get_settings()
    if not settings.tms_api_key:
        raise RuntimeError("TMS_API_KEY is not set. Create a tenant via POST /v1/sandbox/tenants first.")
    init_db()
    db = SessionLocal()
    try:
        client = DelliveryTMSClient(api_key=settings.tms_api_key)
        res = sync_ndrs_from_tms(db, client, status="open", max_pages=max_pages, per_page=50)
        print("LIVE TMS SYNC RESULT:", res)
    finally:
        db.close()


def seed_from_pilot_pack(limit: int = 200) -> None:
    pack_path = ROOT / "1797841775583-dellivery_pack_v1.1" / "ndr_events.jsonl"
    if not pack_path.exists():
        raise FileNotFoundError(f"Pilot pack file not found: {pack_path}")
    init_db()
    db = SessionLocal()
    inserted = 0
    deduped = 0
    try:
        with open(pack_path, encoding="utf-8") as f:
            for idx, line in enumerate(f):
                if limit and idx >= limit:
                    break
                if not line.strip():
                    continue
                ev = json.loads(line)
                _, _, is_new = upsert_ndr_event(db, ev)
                if is_new:
                    inserted += 1
                else:
                    deduped += 1
        db.commit()
        print(f"PILOT PACK INGEST RESULT: inserted={inserted}, deduplicated={deduped}")
    finally:
        db.close()


if __name__ == "__main__":
    mode = os.environ.get("SEED_MODE", "pilot_pack")
    if mode == "live_tms":
        seed_from_live_tms(max_pages=int(os.environ.get("SEED_MAX_PAGES", "4")))
    else:
        seed_from_pilot_pack(limit=int(os.environ.get("SEED_LIMIT", "250")))
