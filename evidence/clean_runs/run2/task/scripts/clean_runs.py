import json
import os
import platform
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "evidence" / "clean_runs"
DOC_FILES = ["instruction.md", "task.toml", "README.md", "LICENSE", "LICENSE_SOURCES.md"]


def execute(command, cwd, log_path, env=None):
    started = time.monotonic()
    result = subprocess.run(command, cwd=cwd, env=env, text=True, capture_output=True)
    elapsed = time.monotonic() - started
    log_path.write_text(result.stdout + result.stderr)
    return {"exit_code": result.returncode, "elapsed_seconds": round(elapsed, 3), "log": str(log_path.relative_to(ROOT))}


def prepare_task(task):
    task.mkdir(parents=True)
    for name in ["environment", "tests", "solution", "scripts", "licenses"]:
        shutil.copytree(ROOT / name, task / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", "report.json"))
    for name in DOC_FILES:
        shutil.copy2(ROOT / name, task / name)


def clean_caches(task):
    shutil.rmtree(task / ".venv", ignore_errors=True)
    for path in sorted(task.rglob("__pycache__"), reverse=True):
        shutil.rmtree(path, ignore_errors=True)
    for path in sorted(task.rglob(".pytest_cache"), reverse=True):
        shutil.rmtree(path, ignore_errors=True)
    for path in task.rglob("*.pyc"):
        path.unlink()


def main():
    RUNS.mkdir(parents=True, exist_ok=True)
    python_version = subprocess.run(["python3.11", "--version"], text=True, capture_output=True, check=True).stdout.strip()
    runs = []
    for index in range(1, 4):
        run_dir = RUNS / f"run{index}"
        if run_dir.exists():
            shutil.rmtree(run_dir)
        run_dir.mkdir(parents=True)
        task = run_dir / "task"
        prepare_task(task)
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        record = {"run": index, "started_at": datetime.now(timezone.utc).isoformat(), "python": python_version}
        record["create_venv"] = execute(["python3.11", "-m", "venv", ".venv"], task, run_dir / "create-venv.log", env)
        venv_python = task / ".venv" / "bin" / "python"
        env["PYTHON"] = str(venv_python)
        record["install"] = execute([str(venv_python), "-m", "pip", "install", "--disable-pip-version-check", "--require-hashes", "-r", "environment/requirements.lock"], task, run_dir / "install.log", env)
        if record["install"]["exit_code"] == 0:
            record["empty"] = execute(["bash", "tests/test.sh"], task, run_dir / "empty.log", env)
            record["matrix"] = execute([str(venv_python), "scripts/run_matrix.py"], task, run_dir / "matrix.log", env)
            record["apply_reference"] = execute(["bash", "solution/solve.sh"], task, run_dir / "solve.log", env)
            record["reference"] = execute(["bash", "tests/test.sh"], task, run_dir / "ref.log", env)
            record["licenses"] = execute(["bash", "scripts/verify_licenses.sh"], task, run_dir / "licenses.log", env)
        record["finished_at"] = datetime.now(timezone.utc).isoformat()
        record["status"] = "passed" if (
            record["create_venv"]["exit_code"] == 0 and record["install"]["exit_code"] == 0
            and record["empty"]["exit_code"] != 0 and record["apply_reference"]["exit_code"] == 0
            and record["reference"]["exit_code"] == 0 and record["matrix"]["exit_code"] == 0
            and record["licenses"]["exit_code"] == 0
        ) else "failed"
        runs.append(record)
        (run_dir / "result.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
        clean_caches(task)
        print(f"CLEAN_RUN {index}: {record['status']}", flush=True)
    summary = {
        "status": "passed" if len(runs) == 3 and all(run["status"] == "passed" for run in runs) else "failed",
        "python": python_version,
        "platform": platform.platform(),
        "runs": runs,
    }
    (RUNS / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": summary["status"], "runs": [run["status"] for run in runs]}))
    raise SystemExit(0 if summary["status"] == "passed" else 1)


if __name__ == "__main__":
    main()
