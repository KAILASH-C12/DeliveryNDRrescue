import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.language import normalize_language
from app.core.security import encrypt_pii
from app.core.time_utils import utcnow
from app.integrations.tms_client import DelliveryTMSClient
from app.models.entities import Brand, NDREvent, Shipment, TimelineEvent

logger = logging.getLogger(__name__)


def _parse_dt(val: Any) -> datetime:
    if isinstance(val, datetime):
        return val
    if isinstance(val, str) and val.strip():
        try:
            return datetime.fromisoformat(val.replace("Z", "+00:00"))
        except ValueError:
            pass
    return utcnow()


def get_or_create_brand(db: Session, name: str) -> Brand:
    clean = (name or "Dellivery").strip()
    brand = db.scalar(select(Brand).where(Brand.name == clean))
    if brand:
        return brand
    brand = Brand(name=clean)
    db.add(brand)
    db.flush()
    return brand


def upsert_ndr_event(
    db: Session,
    ndr_payload: Dict[str, Any],
    shipment_payload: Optional[Dict[str, Any]] = None,
) -> Tuple[Shipment, NDREvent, bool]:
    """Idempotently ingest one NDR event (deduplicated by external_event_id / ndr_id).

    Returns (shipment, ndr_event, is_new_event).
    """
    awb = str(ndr_payload.get("awb") or (shipment_payload or {}).get("awb") or "").strip()
    if not awb:
        raise ValueError("NDR payload missing required 'awb'")

    ext_id = str(
        ndr_payload.get("ndr_id")
        or ndr_payload.get("event_id")
        or ndr_payload.get("id")
        or f"{awb}:{ndr_payload.get('reason_code', 'unknown')}:{ndr_payload.get('attempted_at', '')}"
    )

    brand_name = str(
        ndr_payload.get("brand")
        or (shipment_payload or {}).get("brand")
        or "Dellivery"
    )
    brand = get_or_create_brand(db, brand_name)

    customer = ndr_payload.get("customer") or {}
    cust_name = str(customer.get("name") or ndr_payload.get("customer_name") or "Customer")
    cust_phone = customer.get("phone") or ndr_payload.get("customer_phone")
    raw_lang = customer.get("preferred_language") or ndr_payload.get("language")
    lang = normalize_language(raw_lang) if raw_lang else "en"

    address = ndr_payload.get("address") or (shipment_payload or {}).get("address") or {}
    pincode = str(address.get("pincode") or "").strip() or None
    city = str(address.get("city") or "").strip() or None

    items = ndr_payload.get("items") or []
    item_summary = ", ".join(str(i.get("name", "")) for i in items if isinstance(i, dict) and i.get("name"))[:250] or None

    reason_code = str(ndr_payload.get("reason_code") or ndr_payload.get("reason") or "CUSTOMER_NOT_REACHABLE").upper()
    payment_mode = str(ndr_payload.get("payment_mode") or (shipment_payload or {}).get("payment_mode") or "COD").lower()
    cod_amount = ndr_payload.get("cod_amount")
    if cod_amount is None and shipment_payload:
        cod_amount = shipment_payload.get("cod_amount")
    ship_status = str((shipment_payload or {}).get("status") or "ndr").lower()

    shipment = db.scalar(select(Shipment).where(Shipment.awb == awb))
    if shipment is None:
        shipment = Shipment(
            awb=awb,
            brand_id=brand.id,
            customer_name=cust_name,
            customer_phone_encrypted=encrypt_pii(str(cust_phone)) if cust_phone else None,
            address=address if isinstance(address, dict) else {},
            pincode=pincode,
            city=city,
            shipment_status=ship_status,
            payment_mode=payment_mode,
            cod_amount=float(cod_amount) if cod_amount is not None else None,
            product_summary=item_summary,
            ndr_reason=reason_code,
            language=lang,
            tms_raw_snapshot={
                "ndr_id": ext_id,
                "brand": brand_name,
                "reason_code": reason_code,
                "courier_remark": ndr_payload.get("courier_remark"),
                "attempt_no": ndr_payload.get("attempt_no"),
                "items": items,
                "has_preferred_language": bool(raw_lang),
            },
        )
        db.add(shipment)
        db.flush()
    else:
        if ship_status and ship_status != "ndr":
            shipment.shipment_status = ship_status
        if shipment.ndr_reason in ("", "unknown"):
            shipment.ndr_reason = reason_code
        if not shipment.customer_phone_encrypted and cust_phone:
            shipment.customer_phone_encrypted = encrypt_pii(str(cust_phone))

    existing_ev = db.scalar(select(NDREvent).where(NDREvent.external_event_id == ext_id))
    if existing_ev:
        return shipment, existing_ev, False

    ev = NDREvent(
        shipment_id=shipment.id,
        external_event_id=ext_id,
        reason_code=reason_code,
        event_status=str(ndr_payload.get("status") or "open").lower(),
        occurred_at=_parse_dt(ndr_payload.get("attempted_at")),
        raw_payload={
            "ndr_id": ext_id,
            "awb": awb,
            "brand": brand_name,
            "reason_code": reason_code,
            "courier_remark": ndr_payload.get("courier_remark"),
            "attempt_no": ndr_payload.get("attempt_no"),
            "payment_mode": payment_mode,
            "cod_amount": cod_amount,
            "city": city,
            "pincode": pincode,
            "preferred_language": raw_lang,
        },
        processed_at=utcnow(),
    )
    db.add(ev)
    db.add(
        TimelineEvent(
            shipment_id=shipment.id,
            event_type="ndr_received",
            description=f"Ingested NDR {ext_id} ({reason_code}) for {awb}.",
            verification_tier="tms_confirmed",
            actor="ingestion",
            event_metadata={"ndr_id": ext_id, "reason_code": reason_code, "attempt_no": ndr_payload.get("attempt_no")},
        )
    )
    db.flush()
    return shipment, ev, True


def sync_ndrs_from_tms(
    db: Session,
    client: DelliveryTMSClient,
    status: str = "open",
    max_pages: int = 2,
    per_page: int = 50,
) -> Dict[str, int]:
    """Poll paginated GET /v1/ndr from Dellivery TMS and deduplicate into PostgreSQL."""
    page: Optional[int] = 1
    fetched = 0
    inserted = 0
    deduped = 0
    pages_done = 0

    while page is not None and pages_done < max_pages:
        data = client.list_ndrs_page(status=status, page=page, per_page=per_page)
        items: List[Dict[str, Any]] = data.get("data") or data.get("items") or []
        for item in items:
            fetched += 1
            _, _, is_new = upsert_ndr_event(db, item)
            if is_new:
                inserted += 1
            else:
                deduped += 1
        db.commit()
        pages_done += 1
        next_page = data.get("next_page")
        if next_page is None or next_page == page:
            break
        page = int(next_page)

    return {"pages_fetched": pages_done, "events_fetched": fetched, "inserted": inserted, "deduplicated": deduped}
