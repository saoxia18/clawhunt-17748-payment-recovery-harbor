from sqlalchemy import Column, Integer, String, UniqueConstraint

from .db import Base


class Batch(Base):
    __tablename__ = "batches"

    id = Column(String, primary_key=True)
    expected_count = Column(Integer, nullable=False)
    status = Column(String, nullable=False, default="new")
    created_at = Column(String, nullable=False)


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (UniqueConstraint("refund_of_id", name="uq_payments_refund_of_id"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    batch_id = Column(String, nullable=False, index=True)
    external_id = Column(String, nullable=False, unique=True)
    sequence = Column(Integer, nullable=False)
    amount_cents = Column(Integer, nullable=False)
    fee_cents = Column(Integer, nullable=False)
    status = Column(String, nullable=False, default="authorized")
    refund_of_id = Column(Integer, nullable=True)
    created_at = Column(String, nullable=False)


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    __table_args__ = (UniqueConstraint("payment_id", "ledger_type", name="uq_ledger_payment_type"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    batch_id = Column(String, nullable=False, index=True)
    payment_id = Column(Integer, nullable=False, index=True)
    ledger_type = Column(String, nullable=False)
    amount_cents = Column(Integer, nullable=False)
    created_at = Column(String, nullable=False)


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (UniqueConstraint("event_id", name="uq_outbox_event_id"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_id = Column(String, nullable=False)
    batch_id = Column(String, nullable=False, index=True)
    payment_id = Column(Integer, nullable=False, index=True)
    event_type = Column(String, nullable=False)
    payload_json = Column(String, nullable=False)
    status = Column(String, nullable=False, default="pending")
    attempts = Column(Integer, nullable=False, default=0)
    sent_at = Column(String, nullable=True)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("event_id", name="uq_notification_event_id"),
        UniqueConstraint("notification_key", name="uq_notification_key"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    notification_key = Column(String, nullable=False)
    batch_id = Column(String, nullable=False, index=True)
    event_id = Column(String, nullable=False)
    payload_json = Column(String, nullable=False)
    sent_at = Column(String, nullable=False)


class Checkpoint(Base):
    __tablename__ = "checkpoints"

    batch_id = Column(String, primary_key=True)
    last_sequence = Column(Integer, nullable=False, default=0)
    processed_count = Column(Integer, nullable=False, default=0)
    status = Column(String, nullable=False, default="processing")
    updated_at = Column(String, nullable=False)


class RecoveryEvent(Base):
    __tablename__ = "recovery_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    batch_id = Column(String, nullable=False, index=True)
    event_type = Column(String, nullable=False)
    payload_json = Column(String, nullable=False)
    created_at = Column(String, nullable=False)
