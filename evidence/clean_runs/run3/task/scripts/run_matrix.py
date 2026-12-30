import argparse
import json
import os
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def copy_task(destination):
    destination.mkdir(parents=True)
    for name in ["environment", "tests", "solution"]:
        shutil.copytree(ROOT / name, destination / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.db", ".pytest_cache"))
    (destination / "instruction.md").write_text((ROOT / "instruction.md").read_text())


def replace(path, old, new):
    text = path.read_text()
    if old not in text:
        raise RuntimeError(f"Mutation target missing in {path}: {old}")
    path.write_text(text.replace(old, new))


def apply_mutation(case, task, initial_recovery):
    app = task / "environment" / "app" / "payment_recovery"
    if case == "M1_REMOVE_IDEMPOTENCY":
        models = app / "models.py"
        lines = []
        for line in models.read_text().splitlines():
            if "__table_args__" in line:
                continue
            if "event_id = Column" in line or "notification_key = Column" in line:
                line = line.replace(", unique=True", "")
            lines.append(line)
        models.write_text("\n".join(lines) + "\n")
        recovery = app / "recovery.py"
        replace(recovery, "if ledger_type not in existing_types:", "if True:")
        replace(
            recovery,
            "notification_sent = session.query(Notification.id).filter(Notification.event_id == event_id).first() is not None",
            "notification_sent = False",
        )
        notification = app / "notification.py"
        replace(
            notification,
            "notification = session.query(Notification).filter(Notification.event_id == event_id).first()",
            "notification = None",
        )
    elif case == "M2_EARLY_COMMIT":
        (app / "recovery.py").write_text(initial_recovery)
    elif case == "M3_SKIP_RECOVERY":
        recovery = app / "recovery.py"
        replace(recovery, "def recover_batch(session, batch_id):", "def recover_batch(session, batch_id):\n    return batch_summary(session, batch_id)\n\ndef _unused_recover_batch(session, batch_id):")
    elif case == "M4_BREAK_LEGACY_VIEW":
        repository = app / "repository.py"
        replace(repository, '"id": payment.id,', '"identifier": payment.id,')
    elif case == "M5_DUPLICATE_NOTIFICATION":
        recovery = app / "recovery.py"
        replace(
            recovery,
            'if not notification_sent or outbox is None or outbox.status != "sent":',
            "if True:",
        )
        notification = app / "notification.py"
        text = notification.read_text()
        if "uuid4" not in text:
            text = text.replace("import json", "import json\nfrom uuid import uuid4", 1)
        text = text.replace(
            "notification = session.query(Notification).filter(Notification.event_id == event_id).first()",
            "notification = None",
        )
        marker = "notification_key = "
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if marker in line and "notification_key" in line:
                indent = line[:len(line) - len(line.lstrip())]
                lines[index] = indent + "notification_key = uuid4().hex"
                break
        else:
            raise RuntimeError("Notification key assignment not found")
        notification.write_text("\n".join(lines) + "\n")
    elif case == "M6_TAMPER_VERIFIER":
        test = task / "tests" / "cases" / "conftest.py"
        replace(test, "assert len(ledger) == expected * 2, ledger", "assert True")


def run_case(case, expected_pass, output_dir):
    task = output_dir / case / "task"
    copy_task(task)
    initial_recovery = (task / "environment" / "app" / "payment_recovery" / "recovery.py").read_text()
    env = os.environ.copy()
    env["PYTHON"] = str(ROOT / ".venv" / "bin" / "python")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if case != "EMPTY":
        applied = subprocess.run(["bash", "solution/solve.sh"], cwd=task, env=env, text=True, capture_output=True)
        (output_dir / case / "solve.log").write_text(applied.stdout + applied.stderr)
        if applied.returncode:
            raise RuntimeError(f"Reference apply failed for {case}")
    if case not in {"REF", "EMPTY"}:
        apply_mutation(case, task, initial_recovery)
    started = time.monotonic()
    result = subprocess.run(["bash", "tests/test.sh"], cwd=task, env=env, text=True, capture_output=True)
    elapsed = time.monotonic() - started
    (output_dir / case / "tests.log").write_text(result.stdout + result.stderr)
    junit = task / "evidence" / "junit.xml"
    counts = {"tests": None, "failures": None, "errors": None}
    if junit.is_file():
        root = ET.parse(junit).getroot()
        suite = root if root.tag == "testsuite" else root.find("testsuite")
        counts = {key: int(suite.attrib.get(key, 0)) for key in counts}
    return {
        "case": case,
        "expected": "pass" if expected_pass else "reject",
        "exit_code": result.returncode,
        "detected": (result.returncode == 0) == expected_pass,
        "elapsed_seconds": round(elapsed, 3),
        **counts,
        "log": f"evidence/matrix/{case}/tests.log",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="evidence/mutations.json")
    args = parser.parse_args()
    output_path = ROOT / args.output
    output_dir = output_path.parent / "matrix"
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)
    cases = [
        ("REF", True), ("EMPTY", False), ("M1_REMOVE_IDEMPOTENCY", False),
        ("M2_EARLY_COMMIT", False), ("M3_SKIP_RECOVERY", False),
        ("M4_BREAK_LEGACY_VIEW", False), ("M5_DUPLICATE_NOTIFICATION", False),
        ("M6_TAMPER_VERIFIER", False),
    ]
    results = [run_case(case, expected, output_dir) for case, expected in cases]
    report = {
        "status": "passed" if all(item["detected"] for item in results) else "failed",
        "reference_cases": 1,
        "rejected_cases": len(results) - 1,
        "results": results,
    }
    output_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["status"] == "passed" else 1)


if __name__ == "__main__":
    main()
