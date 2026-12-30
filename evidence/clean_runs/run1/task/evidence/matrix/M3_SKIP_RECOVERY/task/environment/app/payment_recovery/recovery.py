import json
import threading
import time

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, OperationalError

from .models import Batch, Checkpoint, LedgerEntry, Notification, OutboxEvent, Payment, RecoveryEvent
from .notification import ensure_outbox_event, payment_event_id, send_payment_notification
from .repository import batch_summary
from .seed import utc_now

CRASH_POINTS = {
    "before_ledger_commit",
    "after_ledger_before_notification",
    "after_notification_before_checkpoint",
    "after_settlement_before_checkpoint",
}

_LOCKS_GUARD = threading.Lock()
_BATCH_LOCKS = {}


class InjectedCrash(RuntimeError):
    def __init__(self, point):
        super().__init__(f"Injected crash at {point}")
        self.point = point


def _batch_lock(batch_id):
    with _LOCKS_GUARD:
        lock = _BATCH_LOCKS.get(batch_id)
        if lock is None:
            lock = threading.RLock()
            _BATCH_LOCKS[batch_id] = lock
        return lock


def record_event(session, batch_id, event_type, **payload):
    session.add(RecoveryEvent(
        batch_id=batch_id,
        event_type=event_type,
        payload_json=json.dumps(payload, sort_keys=True),
        created_at=utc_now(),
    ))


def inject(point):
    if point:
        if point not in CRASH_POINTS:
            raise ValueError(f"Unknown crash point: {point}")
        raise InjectedCrash(point)


def _validate_crash_point(crash_point):
    if crash_point and crash_point not in CRASH_POINTS:
        raise ValueError(f"Unknown crash point: {crash_point}")


def _crash(session, batch_id, point):
    session.rollback()
    record_event(session, batch_id, "crash_injected", point=point)
    session.commit()
    inject(point)


def _get_checkpoint(session, batch_id):
    checkpoint = session.get(Checkpoint, batch_id)
    if checkpoint is None:
        checkpoint = Checkpoint(
            batch_id=batch_id,
            last_sequence=0,
            processed_count=0,
            status="processing",
            updated_at=utc_now(),
        )
        session.add(checkpoint)
        session.commit()
    return checkpoint


def _ensure_ledger_and_outbox(session, payment):
    for attempt in range(8):
        try:
            existing_types = {
                row[0]
                for row in session.query(LedgerEntry.ledger_type).filter(
                    LedgerEntry.payment_id == payment.id,
                    LedgerEntry.ledger_type.in_(("merchant", "fee")),
                ).all()
            }
            added = False
            for ledger_type, amount in (("merchant", payment.amount_cents - payment.fee_cents), ("fee", payment.fee_cents)):
                if ledger_type not in existing_types:
                    session.add(LedgerEntry(
                        batch_id=payment.batch_id,
                        payment_id=payment.id,
                        ledger_type=ledger_type,
                        amount_cents=amount,
                        created_at=utc_now(),
                    ))
                    added = True
            ensure_outbox_event(session, payment)
            if added:
                record_event(session, payment.batch_id, "ledger_committed", payment_id=payment.id)
            session.commit()
            return added
        except (IntegrityError, OperationalError):
            session.rollback()
            if attempt == 7:
                raise
            time.sleep(0.02 * (attempt + 1))


def _advance_checkpoint(session, batch_id, payment):
    for attempt in range(8):
        try:
            checkpoint = _get_checkpoint(session, batch_id)
            session.refresh(checkpoint)
            if payment.sequence > checkpoint.last_sequence:
                checkpoint.last_sequence = payment.sequence
                checkpoint.processed_count = session.query(func.count(Payment.id)).filter(
                    Payment.batch_id == batch_id,
                    Payment.refund_of_id.is_(None),
                    Payment.sequence <= checkpoint.last_sequence,
                ).scalar()
                checkpoint.updated_at = utc_now()
                record_event(session, batch_id, "checkpoint_advanced", payment_id=payment.id)
            session.commit()
            return
        except (IntegrityError, OperationalError):
            session.rollback()
            if attempt == 7:
                raise
            time.sleep(0.02 * (attempt + 1))


def _process_payments(session, batch_id, crash_point=None):
    checkpoint = _get_checkpoint(session, batch_id)
    batch = session.get(Batch, batch_id)
    if batch.status != "settled" and batch.status != "processing":
        batch.status = "processing"
        session.commit()

    payments = session.query(Payment).filter(
        Payment.batch_id == batch_id,
        Payment.sequence > checkpoint.last_sequence,
        Payment.refund_of_id.is_(None),
    ).order_by(Payment.sequence).all()

    for payment in payments:
        if crash_point == "before_ledger_commit":
            _crash(session, batch_id, crash_point)

        _ensure_ledger_and_outbox(session, payment)
        if crash_point == "after_ledger_before_notification":
            _crash(session, batch_id, crash_point)

        event_id = payment_event_id(payment)
        notification_sent = session.query(Notification.id).filter(Notification.event_id == event_id).first() is not None
        outbox = session.query(OutboxEvent).filter(OutboxEvent.event_id == event_id).first()
        if not notification_sent or outbox is None or outbox.status != "sent":
            send_payment_notification(session, payment)
        if crash_point == "after_notification_before_checkpoint":
            _crash(session, batch_id, crash_point)

        _advance_checkpoint(session, batch_id, payment)

    batch = session.get(Batch, batch_id)
    session.refresh(batch)
    if batch.status != "settled":
        batch.status = "processed"
    session.commit()


def _reconcile(session, batch_id):
    for attempt in range(8):
        try:
            checkpoint = _get_checkpoint(session, batch_id)
            changed = checkpoint.status != "reconciled"
            checkpoint.status = "reconciled"
            checkpoint.updated_at = utc_now()
            if changed:
                record_event(session, batch_id, "reconciliation_completed")
            session.commit()
            return
        except (IntegrityError, OperationalError):
            session.rollback()
            if attempt == 7:
                raise
            time.sleep(0.02 * (attempt + 1))


def process_batch(session, batch_id, crash_point=None):
    _validate_crash_point(crash_point)
    with _batch_lock(batch_id):
        batch = session.get(Batch, batch_id)
        if not batch:
            return None
        if batch.status == "processed" and not crash_point:
            checkpoint = _get_checkpoint(session, batch_id)
            if checkpoint.processed_count == batch.expected_count:
                return batch_summary(session, batch_id)
        _process_payments(session, batch_id, crash_point)
        return batch_summary(session, batch_id)


def settle_batch(session, batch_id, crash_point=None):
    _validate_crash_point(crash_point)
    with _batch_lock(batch_id):
        batch = session.get(Batch, batch_id)
        if not batch:
            return None
        _process_payments(session, batch_id)
        batch = session.get(Batch, batch_id)
        batch.status = "settled"
        record_event(session, batch_id, "batch_settled")
        session.commit()
        if crash_point == "after_settlement_before_checkpoint":
            _crash(session, batch_id, crash_point)
        _reconcile(session, batch_id)
        return batch_summary(session, batch_id)


def recover_batch(session, batch_id):
    return batch_summary(session, batch_id)

def _unused_recover_batch(session, batch_id):
    with _batch_lock(batch_id):
        batch = session.get(Batch, batch_id)
        if not batch:
            return None
        _process_payments(session, batch_id)
        batch = session.get(Batch, batch_id)
        checkpoint = _get_checkpoint(session, batch_id)
        if batch.status == "settled" or checkpoint.status == "reconciled":
            batch.status = "settled"
            session.commit()
            _reconcile(session, batch_id)
        return batch_summary(session, batch_id)
