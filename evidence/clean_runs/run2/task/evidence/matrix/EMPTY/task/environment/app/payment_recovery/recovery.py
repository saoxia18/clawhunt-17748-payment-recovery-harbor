import json

from .models import Batch, Checkpoint, LedgerEntry, Payment, RecoveryEvent
from .notification import send_payment_notification
from .repository import batch_summary
from .seed import utc_now

CRASH_POINTS = {
    "before_ledger_commit",
    "after_ledger_before_notification",
    "after_notification_before_checkpoint",
    "after_settlement_before_checkpoint",
}


class InjectedCrash(RuntimeError):
    def __init__(self, point):
        super().__init__(f"Injected crash at {point}")
        self.point = point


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


def process_batch(session, batch_id, crash_point=None):
    batch = session.get(Batch, batch_id)
    if not batch:
        return None
    if batch.status in {"processed", "settled"}:
        return batch_summary(session, batch_id)
    checkpoint = session.get(Checkpoint, batch_id)
    payments = session.query(Payment).filter(
        Payment.batch_id == batch_id,
        Payment.sequence > checkpoint.last_sequence,
        Payment.refund_of_id.is_(None),
    ).order_by(Payment.sequence).all()
    batch.status = "processing"
    session.commit()
    for payment in payments:
        if crash_point == "before_ledger_commit":
            record_event(session, batch_id, "crash_injected", point=crash_point)
            session.commit()
            inject(crash_point)
        for ledger_type, amount in (("merchant", payment.amount_cents - payment.fee_cents), ("fee", payment.fee_cents)):
            session.add(LedgerEntry(
                batch_id=batch_id,
                payment_id=payment.id,
                ledger_type=ledger_type,
                amount_cents=amount,
                created_at=utc_now(),
            ))
        record_event(session, batch_id, "ledger_committed", payment_id=payment.id)
        session.commit()
        if crash_point == "after_ledger_before_notification":
            record_event(session, batch_id, "crash_injected", point=crash_point)
            session.commit()
            inject(crash_point)
        send_payment_notification(session, payment)
        if crash_point == "after_notification_before_checkpoint":
            record_event(session, batch_id, "crash_injected", point=crash_point)
            session.commit()
            inject(crash_point)
        checkpoint.last_sequence = payment.sequence
        checkpoint.processed_count += 1
        checkpoint.updated_at = utc_now()
        record_event(session, batch_id, "checkpoint_advanced", payment_id=payment.id)
        session.commit()
    batch.status = "processed"
    session.commit()
    return batch_summary(session, batch_id)


def settle_batch(session, batch_id, crash_point=None):
    batch = session.get(Batch, batch_id)
    if not batch:
        return None
    batch.status = "settled"
    record_event(session, batch_id, "batch_settled")
    session.commit()
    if crash_point == "after_settlement_before_checkpoint":
        record_event(session, batch_id, "crash_injected", point=crash_point)
        session.commit()
        inject(crash_point)
    checkpoint = session.get(Checkpoint, batch_id)
    checkpoint.status = "reconciled"
    checkpoint.updated_at = utc_now()
    record_event(session, batch_id, "reconciliation_completed")
    session.commit()
    return batch_summary(session, batch_id)


def recover_batch(session, batch_id):
    batch = session.get(Batch, batch_id)
    if not batch:
        return None
    if batch.status == "settled":
        return batch_summary(session, batch_id)
    return process_batch(session, batch_id)
