import ast
from pathlib import Path

from conftest import ROOT


def test_public_verifier_does_not_import_reference_solution():
    offenders = []
    for path in (ROOT / "tests").rglob("*.py"):
        tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                offenders.extend((str(path), alias.name) for alias in node.names if alias.name.split(".")[0] == "solution")
            elif isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == "solution":
                offenders.append((str(path), node.module))
    assert not offenders, offenders


def test_reference_package_contains_only_source_and_no_runtime_artifacts():
    solve_path = ROOT / "solution" / "solve.sh"
    if not solve_path.is_file():
        return
    forbidden = []
    for path in (ROOT / "solution").rglob("*"):
        if path.is_file() and path.suffix in {".db", ".sqlite", ".pyc", ".xml", ".jsonl"}:
            forbidden.append(str(path.relative_to(ROOT)))
        if path.is_file() and "__pycache__" in path.parts:
            forbidden.append(str(path.relative_to(ROOT)))
    assert not forbidden, forbidden
    solve = (ROOT / "solution" / "solve.sh").read_text()
    assert "tests/cases" not in solve
    assert "pytest" not in solve
