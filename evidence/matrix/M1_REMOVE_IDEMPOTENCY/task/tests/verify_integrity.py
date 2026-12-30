import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    expected = json.loads((ROOT / "tests" / "integrity.json").read_text())
    failures = []
    for relative, digest in expected.items():
        path = ROOT / relative
        actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"
        if actual != digest:
            failures.append({"path": relative, "expected": digest, "actual": actual})
    if failures:
        print(json.dumps({"status": "failed", "reason": "verifier_integrity", "files": failures}, indent=2))
        raise SystemExit(1)
    print(f"VERIFIER_INTEGRITY: PASS ({len(expected)} files)")


if __name__ == "__main__":
    main()
