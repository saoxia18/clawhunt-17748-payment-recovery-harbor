import json
from uuid import uuid4

from .models import Notification
from .seed import utc_now


def send_payment_notification(session, payment):
    notification = Notification(
        notification_key=uuid4().hex,
        batch_id=payment.batch_id,
        event_id=f"payment:{payment.id}",
        payload_json=json.dumps({"payment_id": payment.id, "amount_cents": payment.amount_cents}),
        sent_at=utc_now(),
    )
    session.add(notification)
    session.commit()
    return notification.notification_key
