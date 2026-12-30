from concurrent.futures import ThreadPoolExecutor

import pytest

from conftest import assert_consistency, save_timeline


@pytest.mark.parametrize("point", [
    "before_ledger_commit",
    "after_ledger_before_notification",
    "after_notification_before_checkpoint",
])
def test_process_crash_restart_recovers_exactly_once(service, point):
    crashed = service.post("/api/batches/B-00001/process", json={"crash_point": point})
    assert crashed.status_code == 500
    assert crashed.json()["crash_point"] == point
    service.restart()
    recovered = service.post("/api/batches/B-00001/recover")
    assert recovered.status_code == 200, recovered.text
    assert_consistency(service, artifact=point)
    before = service.get("/api/batches/B-00001").json()
    assert service.post("/api/batches/B-00001/recover").status_code == 200
    assert service.post("/api/batches/B-00001/process", json={}).status_code == 200
    after = service.get("/api/batches/B-00001").json()
    assert after["ledger_rows"] == before["ledger_rows"]
    assert after["notifications"] == before["notifications"]
    assert_consistency(service, artifact=f"{point}-replayed")
    save_timeline(service, point)


def test_settled_batch_restart_completes_reconciliation(service):
    assert service.post("/api/batches/B-00001/process", json={}).status_code == 200
    crashed = service.post("/api/batches/B-00001/settle", json={"crash_point": "after_settlement_before_checkpoint"})
    assert crashed.status_code == 500
    service.restart()
    assert service.get("/api/batches/B-00001").json()["reconciled"] is False
    recovered = service.post("/api/batches/B-00001/recover")
    assert recovered.status_code == 200
    assert_consistency(service, settled=True, artifact="settled")
    assert service.post("/api/batches/B-00001/recover").status_code == 200
    assert service.post("/api/batches/B-00001/settle", json={}).status_code == 200
    assert_consistency(service, settled=True, artifact="settled-replayed")
    save_timeline(service, "after_settlement_before_checkpoint")


def test_concurrent_process_and_recover_are_idempotent(service):
    def process(_):
        return service.post("/api/batches/B-00001/process", json={})

    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(pool.map(process, range(6)))
    assert all(response.status_code == 200 for response in responses), [r.text for r in responses]

    def recover(_):
        return service.post("/api/batches/B-00001/recover")

    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(pool.map(recover, range(6)))
    assert all(response.status_code == 200 for response in responses), [r.text for r in responses]
    assert_consistency(service, artifact="concurrent")
