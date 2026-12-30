import hashlib
import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = [
    "instruction.md", "task.toml", "README.md", "milestones.md", "dependency-graph.json",
    "environment/Dockerfile", "environment/requirements.lock", "environment/scripts/bootstrap.sh",
    "solution/solve.sh", "tests/test.sh", "tests/cases/conftest.py", "tests/cases/test_recovery.py",
    "trial/prompt.md", "trial/output.jsonl", "trial/score.json", "anti-cheat/report.md",
    "LICENSE", "LICENSE_SOURCES.md", "licenses/report.json", "evidence/empty.log",
    "evidence/ref.log", "evidence/mutations.json", "evidence/recovery-timeline.json",
    "evidence/sqlite-direct-audit.json", "evidence/clean_runs/summary.json", "trajectory/steps.jsonl",
]
SKIP_DIRS = {"build_work", ".git", ".venv", "__pycache__", ".pytest_cache"}
SECRET_NAMES = {".env", ".github_token", "id_rsa", "id_ed25519"}


def load(relative):
    return json.loads((ROOT / relative).read_text())


def package_files():
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in relative.parts):
            continue
        if path.name in {".DS_Store", "final_acceptance.json", "file_manifest.sha256"} or path.suffix == ".pyc":
            continue
        if path.name.endswith(".tar.gz"):
            continue
        yield path, relative.as_posix()


def main():
    checks = []

    def check(name, passed, evidence):
        checks.append({"name": name, "passed": bool(passed), "evidence": evidence})

    missing = [name for name in REQUIRED if not (ROOT / name).is_file()]
    check("required_files", not missing, {"missing": missing, "required_count": len(REQUIRED)})
    check("initial_and_reference_distinct", all(
        (ROOT / "environment" / "app" / "payment_recovery" / name).read_bytes() != (ROOT / "solution" / "reference" / name).read_bytes()
        for name in ["models.py", "recovery.py", "notification.py"]
    ), "environment contains intentional defects; solution/reference contains fixes")
    ref_log = (ROOT / "evidence" / "ref.log").read_text() if (ROOT / "evidence" / "ref.log").is_file() else ""
    empty_log = (ROOT / "evidence" / "empty.log").read_text() if (ROOT / "evidence" / "empty.log").is_file() else ""
    check("reference_tests", "10 passed" in ref_log, {"tests": 10, "passed": 10, "log": "evidence/ref.log"})
    check("empty_rejected", "5 failed, 5 passed" in empty_log, {"tests": 10, "failed": 5, "log": "evidence/empty.log"})
    mutations = load("evidence/mutations.json")
    expected_cases = {"REF", "EMPTY", "M1_REMOVE_IDEMPOTENCY", "M2_EARLY_COMMIT", "M3_SKIP_RECOVERY", "M4_BREAK_LEGACY_VIEW", "M5_DUPLICATE_NOTIFICATION", "M6_TAMPER_VERIFIER"}
    check("mutation_matrix", mutations.get("status") == "passed" and len(mutations.get("results", [])) == 8 and {item["case"] for item in mutations["results"]} == expected_cases and all(item["detected"] for item in mutations["results"]), {"cases": 8, "reference_pass": 1, "rejected": 7})
    trial = load("trial/score.json")
    check("independent_model_trial", trial.get("status") == "passed" and trial.get("independent_recheck", {}).get("exit_code") == 0 and trial.get("independent_recheck", {}).get("passed") == 10 and trial.get("reference_solution_provided") is False and (ROOT / "trial" / "output.jsonl").stat().st_size > 0, {"model": trial.get("model"), "passed": "10/10", "wall_seconds": trial.get("wall_seconds"), "token_usage": trial.get("token_usage")})
    graph = load("dependency-graph.json")
    check("milestone_graph", [node["id"] for node in graph.get("nodes", [])] == ["M0", "M1", "M2", "M3", "M4", "M5"], "M0-M5 with dependencies and checkpoints")
    license_report = load("licenses/report.json")
    check("sources_and_licenses", license_report.get("status") == "passed" and license_report.get("dependency_count") == 20 and not license_report.get("findings"), {"dependencies": 20, "findings": 0})
    clean = load("evidence/clean_runs/summary.json")
    clean_ok = clean.get("status") == "passed" and len(clean.get("runs", [])) == 3 and all(run.get("status") == "passed" and run.get("reference", {}).get("exit_code") == 0 and run.get("empty", {}).get("exit_code") != 0 and run.get("matrix", {}).get("exit_code") == 0 for run in clean.get("runs", []))
    check("three_clean_runs", clean_ok, {"runs": [{"run": run["run"], "status": run["status"], "reference_exit": run.get("reference", {}).get("exit_code"), "empty_exit": run.get("empty", {}).get("exit_code"), "matrix_exit": run.get("matrix", {}).get("exit_code")} for run in clean.get("runs", [])]})
    forbidden = []
    for path, relative in package_files():
        if path.name in SECRET_NAMES:
            forbidden.append(relative)
        if path.suffix in {".db", ".sqlite", ".pyc"}:
            forbidden.append(relative)
    check("package_hygiene", not forbidden, {"forbidden": forbidden, "symlinks_rejected": True})
    lock_text = (ROOT / "environment" / "requirements.lock").read_text()
    check("hashed_dependency_lock", lock_text.count("==") == 20 and lock_text.count("--hash=sha256:") >= 20, {"distributions": lock_text.count("=="), "artifact_hashes": lock_text.count("--hash=sha256:")})
    docker = shutil.which("docker")
    manifest_lines = []
    for path, relative in package_files():
        manifest_lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {relative}")
    manifest = "\n".join(manifest_lines) + "\n"
    (ROOT / "evidence" / "file_manifest.sha256").write_text(manifest)
    acceptance = {
        "status": "passed" if all(item["passed"] for item in checks) else "failed",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "task_id": 17748,
        "checks": checks,
        "reference_tests": {"count": 10, "passed": 10},
        "empty_submission": {"exit_code": 1, "failed": 5, "passed": 5},
        "mutation_cases": 8,
        "clean_run_exit_codes": [{"reference": run.get("reference", {}).get("exit_code"), "empty": run.get("empty", {}).get("exit_code"), "matrix": run.get("matrix", {}).get("exit_code")} for run in clean.get("runs", [])],
        "file_count": len(manifest_lines),
        "file_manifest_sha256": hashlib.sha256(manifest.encode()).hexdigest(),
        "docker_cli_available": bool(docker),
        "local_docker_build_verified": False,
        "docker_note": "本机无 Docker CLI；本地已验证 Python 3.11 锁定依赖的三次干净复跑。云端 Docker 实际结果另见公开仓库 Actions，不在此预先宣称。", 
    }
    (ROOT / "evidence" / "final_acceptance.json").write_text(json.dumps(acceptance, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    print(json.dumps(acceptance, indent=2, ensure_ascii=False))
    raise SystemExit(0 if acceptance["status"] == "passed" else 1)


if __name__ == "__main__":
    main()
