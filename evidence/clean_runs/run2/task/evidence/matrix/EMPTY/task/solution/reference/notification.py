import json
import time
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy.exc import IntegrityError, OperationalError

from .models import Notification, OutboxEvent
from .seed import utc_now


def payment_event_id(payment):
    return f"payment:{payment.id}"


def ensure_outbox_event(session, payment):
    event_id = payment_event_id(payment)
    outbox = session.query(OutboxEvent).filter(OutboxEvent.event_id == event_id).first()
    if outbox is None:
        outbox = OutboxEvent(
            event_id=event_id,
            batch_id=payment.batch_id,
            payment_id=payment.id,
            event_type="payment_notification",
            payload_json=json.dumps({"payment_id": payment.id, "amount_cents": payment.amount_cents}, sort_keys=True),
            status="pending",
            attempts=0,
        )
        session.add(outbox)
        session.flush()
    return outbox


def send_payment_notification(session, payment):
    event_id = payment_event_id(payment)
    notification_key = uuid5(NAMESPACE_URL, f"payment-notification:{event_id}").hex
    for attempt in range(8):
        try:
            outbox = ensure_outbox_event(session, payment)
            notification = session.query(Notification).filter(Notification.event_id == event_id).first()
            if notification is None:
                notification = Notification(
                    notification_key=notification_key,
                    batch_id=payment.batch_id,
                    event_id=event_id,
                    payload_json=json.dumps({"payment_id": payment.id, "amount_cents": payment.amount_cents}),
                    sent_at=utc_now(),
                )
                session.add(notification)
            if outbox.status != "sent":
                outbox.status = "sent"
                outbox.attempts = (outbox.attempts or 0) + 1
                outbox.sent_at = utc_now()
            elif not outbox.sent_at:
                outbox.sent_at = utc_now()
            session.commit()
            return notification.notification_key
        except (IntegrityError, OperationalError):
            session.rollback()
            if attempt == 7:
                raise
            time.sleep(0.02 * (attempt + 1))
