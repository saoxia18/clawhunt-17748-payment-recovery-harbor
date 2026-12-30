def test_legacy_payment_refund_and_fee_contract(service):
    health = service.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "seed_count": 24}

    quote = service.get("/api/fees/quote", params={"amount_cents": 1000})
    assert quote.status_code == 200
    assert quote.json() == {"amount_cents": 1000, "fee_cents": 59, "net_cents": 941}
    assert service.get("/api/fees/quote", params={"amount_cents": 0}).json()["fee_cents"] == 30

    page = service.get("/api/payments", params={"batch_id": "B-00001", "offset": 0, "limit": 2})
    assert page.status_code == 200
    body = page.json()
    assert body["total"] == 24 and body["offset"] == 0 and body["limit"] == 2
    assert len(body["items"]) == 2
    first = body["items"][0]
    assert set(first) == {"id", "batch_id", "external_id", "sequence", "amount_cents", "fee_cents", "net_cents", "status", "refund_of_id"}
    assert first["external_id"] == "PAY-0000001"
    assert first["net_cents"] == first["amount_cents"] - first["fee_cents"]

    refund = service.post(f"/api/payments/{first['id']}/refunds", json={"reason": "duplicate_check"})
    assert refund.status_code == 200
    refund_body = refund.json()
    assert refund_body["refund_of_id"] == first["id"]
    assert refund_body["amount_cents"] == -first["amount_cents"]
    assert refund_body["fee_cents"] == -first["fee_cents"]
    assert refund_body["external_id"] == "REFUND-PAY-0000001"
    assert service.post(f"/api/payments/{first['id']}/refunds", json={"reason": "repeat"}).json() == refund_body
    assert service.get("/api/payments", params={"limit": 1}).json()["total"] == 25


def test_http_validation_and_unknown_resources(service):
    assert service.get("/api/fees/quote", params={"amount_cents": -1}).status_code == 422
    assert service.post("/api/payments/999999/refunds", json={}).status_code == 404
    assert service.get("/api/batches/DOES-NOT-EXIST").status_code == 404
    assert service.post("/api/batches/DOES-NOT-EXIST/recover").status_code == 404
