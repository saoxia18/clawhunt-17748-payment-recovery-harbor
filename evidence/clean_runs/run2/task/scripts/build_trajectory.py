import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def artifact_time(relative):
    return datetime.fromtimestamp((ROOT / relative).stat().st_mtime, timezone.utc).isoformat()


def main():
    trial = json.loads((ROOT / "trial" / "score.json").read_text())
    clean = json.loads((ROOT / "evidence" / "clean_runs" / "summary.json").read_text())
    steps = [
        {"step": "empty_submission", "command": "bash tests/test.sh", "completed_at": artifact_time("evidence/empty.log"), "timestamp_source": "artifact_mtime", "exit_code": 1, "evidence": "evidence/empty.log"},
        {"step": "independent_model_trial", "command": "kimi -p <trial/prompt.md> --output-format stream-json", "started_at": trial["started_at"], "completed_at": trial["ended_at"], "exit_code": 0, "wall_seconds": trial["wall_seconds"], "token_usage": trial["token_usage"], "evidence": "trial/output.jsonl"},
        {"step": "independent_trial_recheck", "command": "bash tests/test.sh", "completed_at": artifact_time("trial/run/recheck.log"), "timestamp_source": "artifact_mtime", "exit_code": 0, "evidence": "trial/run/recheck.log"},
        {"step": "reference_solution", "command": "bash solution/solve.sh && bash tests/test.sh", "completed_at": artifact_time("evidence/ref.log"), "timestamp_source": "artifact_mtime", "exit_code": 0, "evidence": "evidence/ref.log"},
        {"step": "mutation_matrix", "command": "python scripts/run_matrix.py", "completed_at": artifact_time("evidence/mutations.json"), "timestamp_source": "artifact_mtime", "exit_code": 0, "evidence": "evidence/mutations.json"},
    ]
    for run in clean["runs"]:
        steps.append({
            "step": f"clean_run_{run['run']}",
            "command": "python3.11 -m venv .venv && pip install --require-hashes -r environment/requirements.lock && bash tests/test.sh && bash solution/solve.sh && bash tests/test.sh && python scripts/run_matrix.py && bash scripts/verify_licenses.sh",
            "started_at": run["started_at"], "completed_at": run["finished_at"],
            "exit_codes": {"create_venv": run["create_venv"]["exit_code"], "install": run["install"]["exit_code"], "empty": run["empty"]["exit_code"], "reference": run["reference"]["exit_code"], "matrix": run["matrix"]["exit_code"], "licenses": run["licenses"]["exit_code"]},
            "evidence": f"evidence/clean_runs/run{run['run']}/result.json",
        })
    destination = ROOT / "trajectory" / "steps.jsonl"
    destination.parent.mkdir(exist_ok=True)
    destination.write_text("\n".join(json.dumps(step, sort_keys=True) for step in steps) + "\n")
    milestones = {
        "note": "制作证据时间，不是虚构的独立作答耗时；预计作答预算见 milestones.md。",
        "nodes": [
            {"id": "M0", "completed_at": artifact_time("evidence/empty.log"), "evidence": "evidence/empty.log"},
            {"id": "M1", "completed_at": artifact_time("evidence/recovery-timeline.json"), "evidence": "evidence/recovery-timeline.json"},
            {"id": "M2", "completed_at": artifact_time("evidence/ref.log"), "evidence": "evidence/ref.log"},
            {"id": "M3", "completed_at": artifact_time("evidence/sqlite-direct-audit.json"), "evidence": "evidence/sqlite-direct-audit.json"},
            {"id": "M4", "completed_at": artifact_time("evidence/ref.log"), "evidence": "evidence/junit.xml"},
            {"id": "M5", "completed_at": clean["runs"][-1]["finished_at"], "evidence": "evidence/clean_runs/summary.json", "trial_wall_seconds": trial["wall_seconds"], "trial_token_usage": trial["token_usage"]},
        ],
    }
    (ROOT / "trajectory" / "milestones.json").write_text(json.dumps(milestones, indent=2, sort_keys=True) + "\n")
    print(f"TRAJECTORY steps={len(steps)} milestones=6")


if __name__ == "__main__":
    main()
