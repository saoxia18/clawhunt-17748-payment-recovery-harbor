import os
import sqlite3
import subprocess
import sys

from conftest import ROOT


def test_default_seed_has_50000_deterministic_synthetic_rows(tmp_path):
    db_path = tmp_path / "full-seed.db"
    env = os.environ.copy()
    env.update({
        "PYTHONPATH": str(ROOT / "environment" / "app"),
        "PAYMENT_DB_URL": f"sqlite:///{db_path}",
        "PAYMENT_SEED_COUNT": "50000",
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    result = subprocess.run(
        [sys.executable, str(ROOT / "environment" / "app" / "seed_data.py")],
        cwd=ROOT, env=env, text=True, capture_output=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "SEEDED_PAYMENTS=50000" in result.stdout
    with sqlite3.connect(db_path) as connection:
        assert connection.execute("SELECT count(*) FROM payments").fetchone()[0] == 50000
        assert connection.execute("SELECT expected_count FROM batches WHERE id='B-00001'").fetchone()[0] == 50000
        assert connection.execute("SELECT min(external_id), max(external_id), count(DISTINCT external_id) FROM payments").fetchone() == ("PAY-0000001", "PAY-0050000", 50000)
        assert connection.execute("SELECT count(*) FROM payments WHERE amount_cents != 1000 + (sequence % 500) * 37").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM payments WHERE fee_cents != (amount_cents * 29 + 999) / 1000 + 30").fetchone()[0] == 0
        actual_sum = connection.execute("SELECT sum(amount_cents) FROM payments").fetchone()[0]
    expected_sum = sum(1000 + (index % 500) * 37 for index in range(1, 50001))
    assert actual_sum == expected_sum
