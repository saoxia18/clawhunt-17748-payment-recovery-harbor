import hashlib
import importlib.metadata
import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRET_NAMES = {".env", ".github_token", "id_rsa", "id_ed25519", "credentials.json"}
SECRET_PATTERNS = {
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    "github_token": re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    "api_key": re.compile(r"sk-[A-Za-z0-9]{20,}"),
    "bearer_token": re.compile(r"Bearer\s+[A-Za-z0-9._-]{24,}"),
}
SKIP_DIRS = {"build_work", ".git", ".venv", "__pycache__", ".pytest_cache", "clean_runs"}
SCAN_SUFFIXES = {".py", ".sh", ".md", ".toml", ".json", ".jsonl", ".lock", ".txt"}


def installed_license(name):
    distribution = importlib.metadata.distribution(name)
    expression = distribution.metadata.get("License-Expression")
    if expression:
        return distribution.version, expression
    legacy = distribution.metadata.get("License")
    if legacy in {"MIT", "MPL-2.0", "BSD-3-Clause"}:
        return distribution.version, legacy
    classifiers = distribution.metadata.get_all("Classifier", [])
    if any("Mozilla Public License 2.0" in item for item in classifiers):
        return distribution.version, "MPL-2.0"
    if any("BSD License" in item for item in classifiers):
        return distribution.version, "BSD-3-Clause"
    if any("MIT License" in item for item in classifiers):
        return distribution.version, "MIT"
    return distribution.version, "UNKNOWN"


def main():
    dependencies = json.loads((ROOT / "licenses" / "dependencies.json").read_text())
    findings = []
    verified = []
    for item in dependencies:
        try:
            version, spdx = installed_license(item["name"])
        except importlib.metadata.PackageNotFoundError:
            findings.append({"type": "missing_dependency", "name": item["name"]})
            continue
        record = {**item, "source": f"https://pypi.org/project/{item['name']}/{item['version']}/", "installed_version": version, "installed_spdx": spdx}
        verified.append(record)
        if version != item["version"] or spdx != item["spdx"] or spdx == "UNKNOWN":
            findings.append({"type": "license_or_version_mismatch", "name": item["name"], "expected": item, "actual": record})
    lock_versions = {}
    for line in (ROOT / "environment" / "requirements.lock").read_text().splitlines():
        if line and not line.startswith((" ", "\t", "#")) and "==" in line:
            name, version = line.strip().rstrip("\\").strip().split("==", 1)
            lock_versions[name.lower()] = version
    expected_versions = {item["name"].lower(): item["version"] for item in dependencies}
    if lock_versions != expected_versions:
        findings.append({"type": "lock_manifest_mismatch", "lock": lock_versions, "manifest": expected_versions})
    scanned = 0
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        relative = path.relative_to(ROOT).as_posix()
        if path.name in SECRET_NAMES:
            findings.append({"type": "forbidden_secret_file", "path": relative})
        if path.suffix in {".db", ".sqlite", ".pyc"}:
            findings.append({"type": "runtime_or_data_artifact", "path": relative})
        if path.suffix in SCAN_SUFFIXES or path.name == "Dockerfile":
            try:
                text = path.read_text()
            except UnicodeDecodeError:
                continue
            scanned += 1
            for category, pattern in SECRET_PATTERNS.items():
                if pattern.search(text):
                    findings.append({"type": category, "path": relative})
    report = {
        "status": "passed" if not findings else "failed",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dependency_count": len(dependencies),
        "verified_dependencies": verified,
        "requirements_sha256": hashlib.sha256((ROOT / "environment" / "requirements.lock").read_bytes()).hexdigest(),
        "files_scanned": scanned,
        "synthetic_data_only": True,
        "external_assets": [],
        "original_license": "MIT",
        "ai_training_evaluation_modification_allowed": True,
        "findings": findings,
    }
    destination = ROOT / "licenses" / "report.json"
    destination.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "dependencies": len(dependencies), "files_scanned": scanned, "findings": len(findings)}))
    raise SystemExit(0 if not findings else 1)


if __name__ == "__main__":
    main()
