import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"


def main():
    timelines = []
    for path in sorted(EVIDENCE.glob("timeline-*.json")):
        timelines.append(json.loads(path.read_text()))
    audits = []
    for path in sorted(EVIDENCE.glob("sqlite-*.json")):
        audits.append(json.loads(path.read_text()))
    (EVIDENCE / "recovery-timeline.json").write_text(json.dumps({"runs": timelines}, indent=2, sort_keys=True) + "\n")
    (EVIDENCE / "sqlite-direct-audit.json").write_text(json.dumps({"checks": audits}, indent=2, sort_keys=True) + "\n")
    print(f"ARTIFACTS timelines={len(timelines)} sqlite_audits={len(audits)}")


if __name__ == "__main__":
    main()
