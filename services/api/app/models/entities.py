import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.time_utils import utcnow


def _uuid() -> str:
    return str(uuid.uuid4())


class Brand(Base):
    __tablename__ = "brands"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    configuration: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    supported_languages: Mapped[List[str]] = mapped_column(
        JSON, default=lambda: ["en", "hi", "hinglish", "ta"], nullable=False
    )
    allowed_actions: Mapped[List[str]] = mapped_column(
        JSON,
        default=lambda: ["reattempt", "address", "payment_mode", "rto", "opt_out"],
        nullable=False,
    )
    communication_tone: Mapped[str] = mapped_column(String(50), default="warm_professional", nullable=False)
    reminder_delay_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    escalation_rules: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    rto_cost_inr: Mapped[float] = mapped_column(Float, default=175.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    shipments: Mapped[List["Shipment"]] = relationship(back_populates="brand")


class Shipment(Base):
    __tablename__ = "shipments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    awb: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    brand_id: Mapped[Optional[str]] = mapped_column(ForeignKey("brands.id"), nullable=True, index=True)
    customer_name: Mapped[str] = mapped_column(String(200), default="Customer", nullable=False)
    customer_phone_encrypted: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    address: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    pincode: Mapped[Optional[str]] = mapped_column(String(16), nullable=True, index=True)
    city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    shipment_status: Mapped[str] = mapped_column(String(64), default="ndr", nullable=False, index=True)
    payment_mode: Mapped[str] = mapped_column(String(32), default="cod", nullable=False)
    cod_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    order_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    product_summary: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    ndr_reason: Mapped[str] = mapped_column(String(64), default="unknown", nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(24), default="en", nullable=False, index=True)
    tms_raw_snapshot: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    brand: Mapped[Optional["Brand"]] = relationship(back_populates="shipments")
    ndr_events: Mapped[List["NDREvent"]] = relationship(back_populates="shipment")
    conversations: Mapped[List["Conversation"]] = relationship(back_populates="shipment")
    outcomes: Mapped[List["Outcome"]] = relationship(back_populates="shipment")
    tms_operations: Mapped[List["TMSOperation"]] = relationship(back_populates="shipment")
    timeline_events: Mapped[List["TimelineEvent"]] = relationship(back_populates="shipment")


class NDREvent(Base):
    __tablename__ = "ndr_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id"), nullable=False, index=True)
    external_event_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    event_status: Mapped[str] = mapped_column(String(32), default="open", nullable=False, index=True)
    raw_payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    shipment: Mapped["Shipment"] = relationship(back_populates="ndr_events")


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(24), default="en", nullable=False, index=True)
    current_state: Mapped[str] = mapped_column(String(48), default="INITIATED", nullable=False, index=True)
    assigned_agent_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    human_takeover: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    opt_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    unread_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    context: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    reminder_scheduled_for: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    reminder_sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_message_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    shipment: Mapped["Shipment"] = relationship(back_populates="conversations")
    messages: Mapped[List["Message"]] = relationship(
        back_populates="conversation", order_by="Message.created_at"
    )
    outcomes: Mapped[List["Outcome"]] = relationship(back_populates="conversation")
    assignments: Mapped[List["AgentAssignment"]] = relationship(back_populates="conversation")


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), nullable=False, index=True)
    sender_type: Mapped[str] = mapped_column(String(24), nullable=False)  # customer | ai | human | system
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    detected_language: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    intent: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    delivery_status: Mapped[str] = mapped_column(String(24), default="delivered", nullable=False)
    client_message_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    msg_metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")


class Outcome(Base):
    __tablename__ = "outcomes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), nullable=False, index=True)
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id"), nullable=False, index=True)
    outcome_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    structured_payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    customer_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    validation_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    tms_sync_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    conversation: Mapped["Conversation"] = relationship(back_populates="outcomes")
    shipment: Mapped["Shipment"] = relationship(back_populates="outcomes")


class TMSOperation(Base):
    """Persistent outbox and idempotency ledger for every TMS write operation."""

    __tablename__ = "tms_operations"
    __table_args__ = (
        UniqueConstraint("awb", "operation_type", "payload_hash", name="uq_tms_op_logical"),
        Index("ix_tms_ops_status_retry", "status", "next_retry_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id"), nullable=False, index=True)
    conversation_id: Mapped[Optional[str]] = mapped_column(ForeignKey("conversations.id"), nullable=True, index=True)
    awb: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    operation_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    request_payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    response_payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False, index=True
    )  # pending | in_progress | reconciling | completed | reconciled | failed
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    shipment: Mapped["Shipment"] = relationship(back_populates="tms_operations")


class TimelineEvent(Base):
    __tablename__ = "timeline_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    shipment_id: Mapped[str] = mapped_column(ForeignKey("shipments.id"), nullable=False, index=True)
    conversation_id: Mapped[Optional[str]] = mapped_column(ForeignKey("conversations.id"), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    verification_tier: Mapped[str] = mapped_column(
        String(32), default="system", nullable=False
    )  # customer_confirmed | agent_proposed | backend_validated | tms_confirmed | system
    event_metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    actor: Mapped[str] = mapped_column(String(64), default="system", nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    shipment: Mapped["Shipment"] = relationship(back_populates="timeline_events")


class AgentAssignment(Base):
    __tablename__ = "agent_assignments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), nullable=False, index=True)
    agent_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(120), default="Operator", nullable=False)
    assignment_status: Mapped[str] = mapped_column(String(32), default="assigned", nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    conversation: Mapped["Conversation"] = relationship(back_populates="assignments")


class AgentExecution(Base):
    __tablename__ = "agent_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    conversation_id: Mapped[Optional[str]] = mapped_column(ForeignKey("conversations.id"), nullable=True, index=True)
    provider: Mapped[str] = mapped_column(String(32), default="deterministic", nullable=False, index=True)
    model: Mapped[str] = mapped_column(String(64), default="rule-engine-v1", nullable=False)
    detected_language: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    intent: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="ok", nullable=False, index=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class OperatorUser(Base):
    __tablename__ = "operator_users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    username: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), default="Ops Lead", nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="operator", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    actor: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[str] = mapped_column(String(128), nullable=False)
    details: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
