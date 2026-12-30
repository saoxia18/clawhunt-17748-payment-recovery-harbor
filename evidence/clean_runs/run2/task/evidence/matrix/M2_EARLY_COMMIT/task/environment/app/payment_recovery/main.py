import json
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .db import SessionLocal, init_db
from .models import LedgerEntry, Notification, RecoveryEvent
from .recovery import InjectedCrash, process_batch, recover_batch, settle_batch
from .repository import batch_summary, create_refund, list_payments
from .seed import BATCH_ID, fee_for, seed_database


class CrashRequest(BaseModel):
    crash_point: str | None = None


class RefundRequest(BaseModel):
    reason: str = "customer_request"


def get_db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@asynccontextmanager
async def lifespan(app):
    init_db()
    session = SessionLocal()
    try:
        seed_database(session, int(os.getenv("PAYMENT_SEED_COUNT", "50000")))
    finally:
        session.close()
    yield


app = FastAPI(title="Payment Recovery Harbor", version="1.0.0", lifespan=lifespan)


@app.exception_handler(InjectedCrash)
async def crash_handler(request, exc):
    return JSONResponse(status_code=500, content={"detail": str(exc), "crash_point": exc.point})


@app.get("/health")
def health():
    return {"status": "ok", "seed_count": int(os.getenv("PAYMENT_SEED_COUNT", "50000"))}


@app.get("/api/fees/quote")
def fee_quote(amount_cents: int):
    if amount_cents < 0:
        raise HTTPException(status_code=422, detail="amount_cents must be non-negative")
    fee = fee_for(amount_cents)
    return {"amount_cents": amount_cents, "fee_cents": fee, "net_cents": amount_cents - fee}


@app.get("/api/payments")
def payments(batch_id: str | None = None, offset: int = 0, limit: int = 50, session=Depends(get_db)):
    return list_payments(session, batch_id, offset, limit)


@app.post("/api/payments/{payment_id}/refunds")
def refund(payment_id: int, body: RefundRequest, session=Depends(get_db)):
    result = create_refund(session, payment_id, body.reason)
    if not result:
        raise HTTPException(status_code=404, detail="Payment not found")
    return result


@app.get("/api/batches/{batch_id}")
def batch(batch_id: str, session=Depends(get_db)):
    result = batch_summary(session, batch_id)
    if not result:
        raise HTTPException(status_code=404, detail="Batch not found")
    return result


@app.post("/api/batches/{batch_id}/process")
def process(batch_id: str, body: CrashRequest | None = None, session=Depends(get_db)):
    result = process_batch(session, batch_id, body.crash_point if body else None)
    if not result:
        raise HTTPException(status_code=404, detail="Batch not found")
    return result


@app.post("/api/batches/{batch_id}/settle")
def settle(batch_id: str, body: CrashRequest | None = None, session=Depends(get_db)):
    result = settle_batch(session, batch_id, body.crash_point if body else None)
    if not result:
        raise HTTPException(status_code=404, detail="Batch not found")
    return result


@app.post("/api/batches/{batch_id}/recover")
def recover(batch_id: str, session=Depends(get_db)):
    result = recover_batch(session, batch_id)
    if not result:
        raise HTTPException(status_code=404, detail="Batch not found")
    return result


@app.get("/api/batches/{batch_id}/ledger")
def ledger(batch_id: str, session=Depends(get_db)):
    rows = session.query(LedgerEntry).filter(LedgerEntry.batch_id == batch_id).order_by(LedgerEntry.id).all()
    return {"items": [{"payment_id": row.payment_id, "ledger_type": row.ledger_type, "amount_cents": row.amount_cents} for row in rows]}


@app.get("/api/batches/{batch_id}/notifications")
def notifications(batch_id: str, session=Depends(get_db)):
    rows = session.query(Notification).filter(Notification.batch_id == batch_id).order_by(Notification.id).all()
    return {"items": [{"notification_key": row.notification_key, "event_id": row.event_id, "payload": json.loads(row.payload_json)} for row in rows]}


@app.get("/api/batches/{batch_id}/recovery-timeline")
def timeline(batch_id: str, session=Depends(get_db)):
    rows = session.query(RecoveryEvent).filter(RecoveryEvent.batch_id == batch_id).order_by(RecoveryEvent.id).all()
    return {"items": [{"event_type": row.event_type, "payload": json.loads(row.payload_json), "created_at": row.created_at} for row in rows]}
