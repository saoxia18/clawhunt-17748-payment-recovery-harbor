from datetime import datetime, timezone

from .models import Batch, Checkpoint, Payment

BATCH_ID = "B-00001"


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def fee_for(amount_cents):
    return (amount_cents * 29 + 999) // 1000 + 30


def seed_database(session, count=50000):
    if session.query(Payment).count() or session.query(Batch).count():
        return session.query(Payment).count()
    now = utc_now()
    session.add(Batch(id=BATCH_ID, expected_count=count, status="new", created_at=now))
    session.add(Checkpoint(batch_id=BATCH_ID, updated_at=now))
    objects = []
    for index in range(1, count + 1):
        amount = 1000 + (index % 500) * 37
        objects.append(Payment(
            batch_id=BATCH_ID,
            external_id=f"PAY-{index:07d}",
            sequence=index,
            amount_cents=amount,
            fee_cents=fee_for(amount),
            created_at=now,
        ))
        if len(objects) == 2000:
            session.bulk_save_objects(objects)
            session.commit()
            objects.clear()
    if objects:
        session.bulk_save_objects(objects)
        session.commit()
    return count
