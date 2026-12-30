import json
import time

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError, OperationalError

from .models import Batch, Checkpoint, LedgerEntry, Notification, Payment, RecoveryEvent
from .seed import fee_for, utc_now


def payment_dict(payment):
    return {
        "id": payment.id,
        "batch_id": payment.batch_id,
        "external_id": payment.external_id,
        "sequence": payment.sequence,
        "amount_cents": payment.amount_cents,
        "fee_cents": payment.fee_cents,
        "net_cents": payment.amount_cents - payment.fee_cents,
        "status": payment.status,
        "refund_of_id": payment.refund_of_id,
    }


def list_payments(session, batch_id=None, offset=0, limit=50):
    query = session.query(Payment)
    if batch_id:
        query = query.filter(Payment.batch_id == batch_id)
    total = query.count()
    items = query.order_by(Payment.id).offset(offset).limit(min(limit, 200)).all()
    return {"items": [payment_dict(item) for item in items], "total": total, "offset": offset, "limit": limit}


def create_refund(session, payment_id, reason):
    original = None
    for attempt in range(8):
        try:
            original = session.get(Payment, payment_id)
            if not original:
                return None
            existing = session.query(Payment).filter(Payment.refund_of_id == payment_id).first()
            if existing:
                return payment_dict(existing)
            external_id = f"REFUND-{original.external_id}"
            refund = Payment(
                batch_id=original.batch_id,
                external_id=external_id,
                sequence=original.sequence,
                amount_cents=-original.amount_cents,
                fee_cents=-original.fee_cents,
                status="refunded",
                refund_of_id=original.id,
                created_at=utc_now(),
            )
            session.add(refund)
            original.status = "refunded"
            session.add(RecoveryEvent(
                batch_id=original.batch_id,
                event_type="refund_recorded",
                payload_json=json.dumps({"payment_id": payment_id, "reason": reason}),
                created_at=utc_now(),
            ))
            session.commit()
            return payment_dict(refund)
        except (IntegrityError, OperationalError):
            session.rollback()
            external_id = f"REFUND-{original.external_id}" if original else f"REFUND-PAYMENT-{payment_id}"
            existing = session.query(Payment).filter(or_(
                Payment.refund_of_id == payment_id,
                Payment.external_id == external_id,
            )).first()
            if existing:
                return payment_dict(existing)
            if attempt == 7:
                raise
            time.sleep(0.02 * (attempt + 1))


def batch_summary(session, batch_id):
    batch = session.get(Batch, batch_id)
    if not batch:
        return None
    checkpoint = session.get(Checkpoint, batch_id)
    distinct_payments = session.query(func.count(func.distinct(LedgerEntry.payment_id))).filter(LedgerEntry.batch_id == batch_id).scalar()
    ledger_rows = session.query(LedgerEntry).filter(LedgerEntry.batch_id == batch_id).count()
    notifications = session.query(Notification).filter(Notification.batch_id == batch_id).count()
    return {
        "id": batch.id,
        "expected_count": batch.expected_count,
        "status": batch.status,
        "checkpoint": {
            "last_sequence": checkpoint.last_sequence,
            "processed_count": checkpoint.processed_count,
            "status": checkpoint.status,
            "updated_at": checkpoint.updated_at,
        },
        "ledger_rows": ledger_rows,
        "distinct_payments": distinct_payments,
        "duplicate_ledger_rows": ledger_rows - distinct_payments * 2,
        "notifications": notifications,
        "missing_count": max(0, batch.expected_count - distinct_payments),
        "reconciled": checkpoint.status == "reconciled" and distinct_payments == batch.expected_count and ledger_rows == batch.expected_count * 2,
    }
