import importlib.metadata
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = [
    "annotated-types", "anyio", "certifi", "click", "fastapi", "h11", "httpcore",
    "greenlet", "httpx", "idna", "iniconfig", "packaging", "pluggy", "pydantic", "pydantic-core",
    "pytest", "sqlalchemy", "starlette", "typing-extensions", "uvicorn",
]


def main():
    lines = []
    for name in PACKAGES:
        version = importlib.metadata.version(name)
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=30) as response:
            artifacts = json.load(response)["urls"]
        hashes = sorted({artifact["digests"]["sha256"] for artifact in artifacts})
        if not hashes:
            raise RuntimeError(f"No release artifacts for {name}=={version}")
        lines.append(f"{name}=={version} \\")
        lines.extend(f"    --hash=sha256:{digest} \\" for digest in hashes[:-1])
        lines.append(f"    --hash=sha256:{hashes[-1]}")
    (ROOT / "environment" / "requirements.lock").write_text("\n".join(lines) + "\n")
    print(f"PINNED {len(PACKAGES)} distributions with release-artifact hashes")


if __name__ == "__main__":
    main()
