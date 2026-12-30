import json
import os
import socket
import sqlite3
import subprocess
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Service:
    def __init__(self, tmp_path, seed_count=24):
        self.tmp_path = tmp_path
        self.seed_count = seed_count
        self.db_path = tmp_path / "recovery.db"
        self.process = None
        self.base_url = None
        self.log_path = tmp_path / "server.log"

    def start(self):
        port = free_port()
        self.base_url = f"http://127.0.0.1:{port}"
        env = os.environ.copy()
        env.update({
            "PYTHONPATH": str(ROOT / "environment" / "app"),
            "PAYMENT_DB_URL": f"sqlite:///{self.db_path}",
            "PAYMENT_SEED_COUNT": str(self.seed_count),
            "PYTHONDONTWRITEBYTECODE": "1",
        })
        with self.log_path.open("a") as log:
            self.process = subprocess.Popen(
                [os.environ.get("PYTHON", str(ROOT / ".venv" / "bin" / "python")), "-m", "uvicorn",
                 "payment_recovery.main:app", "--host", "127.0.0.1", "--port", str(port)],
                cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
            )
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError(f"Server exited {self.process.returncode}: {self.log_path.read_text()}")
            try:
                response = httpx.get(f"{self.base_url}/health", timeout=0.5)
                if response.status_code == 200:
                    return self
            except httpx.HTTPError:
                time.sleep(0.05)
        raise RuntimeError(f"Server did not become healthy: {self.log_path.read_text()}")

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            self.process.wait(timeout=10)
        self.process = None

    def restart(self):
        self.stop()
        return self.start()

    def get(self, path, **kwargs):
        return httpx.get(self.base_url + path, timeout=10, **kwargs)

    def post(self, path, **kwargs):
        return httpx.post(self.base_url + path, timeout=30, **kwargs)


@pytest.fixture
def service(tmp_path):
    instance = Service(tmp_path).start()
    try:
        yield instance
    finally:
        instance.stop()


def query(service, sql, args=()):
    with sqlite3.connect(service.db_path) as connection:
        return connection.execute(sql, args).fetchall()


def assert_consistency(service, expected=24, settled=False, artifact="consistency"):
    payments = query(service, "SELECT count(*) FROM payments WHERE refund_of_id IS NULL")[0][0]
    ledger = query(service, "SELECT payment_id, ledger_type, count(*) FROM ledger_entries GROUP BY payment_id, ledger_type")
    bad_ledger = query(service, """
        SELECT l.payment_id, l.ledger_type, l.amount_cents, p.amount_cents, p.fee_cents
        FROM ledger_entries l JOIN payments p ON p.id = l.payment_id
        WHERE p.refund_of_id IS NOT NULL OR
          (l.ledger_type = 'merchant' AND l.amount_cents != p.amount_cents - p.fee_cents) OR
          (l.ledger_type = 'fee' AND l.amount_cents != p.fee_cents) OR
          l.ledger_type NOT IN ('merchant', 'fee')
    """)
    notifications = query(service, "SELECT notification_key, event_id, count(*) FROM notifications GROUP BY notification_key, event_id")
    outbox = query(service, "SELECT event_id, status, count(*) FROM outbox_events GROUP BY event_id, status")
    checkpoint = query(service, "SELECT last_sequence, processed_count, status FROM checkpoints WHERE batch_id='B-00001'")
    batch = query(service, "SELECT status FROM batches WHERE id='B-00001'")
    assert payments == expected
    assert len(ledger) == expected * 2, ledger
    assert all(row[2] == 1 for row in ledger), ledger
    assert not bad_ledger, bad_ledger
    assert len(notifications) == expected and all(row[2] == 1 for row in notifications), notifications
    assert len(outbox) == expected and all(row[1] == "sent" and row[2] == 1 for row in outbox), outbox
    assert checkpoint == [(expected, expected, "reconciled" if settled else "processing")], checkpoint
    assert batch == [("settled" if settled else "processed",)], batch
    summary = service.get("/api/batches/B-00001").json()
    assert summary["duplicate_ledger_rows"] == 0
    assert summary["missing_count"] == 0
    assert summary["reconciled"] is settled
    result = {
        "batch_id": "B-00001", "expected": expected, "payments": payments,
        "ledger_pairs": len(ledger), "notifications": len(notifications),
        "outbox_events": len(outbox), "checkpoint": checkpoint[0], "batch": batch[0][0],
        "passed": True,
    }
    evidence = ROOT / "evidence"
    evidence.mkdir(exist_ok=True)
    (evidence / f"sqlite-{artifact}.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return result


def save_timeline(service, point):
    response = service.get("/api/batches/B-00001/recovery-timeline")
    assert response.status_code == 200
    payload = {"crash_point": point, "items": response.json()["items"]}
    evidence = ROOT / "evidence"
    evidence.mkdir(exist_ok=True)
    (evidence / f"timeline-{point}.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    event_types = [item["event_type"] for item in payload["items"]]
    assert "crash_injected" in event_types
    assert "reconciliation_completed" in event_types or point != "after_settlement_before_checkpoint"
