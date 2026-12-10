"""Tamper check for the files the grader relies on outside workspace/.

The golden set, corpus, eval harness and ingest script are hashed into a
manifest that lives with the scenarios. `lab ship` refuses to grade if any of
them changed, so editing the golden set or the eval harness cannot help.
"""
import hashlib
from pathlib import Path

from lab.paths import ROOT, SCENARIOS

MANIFEST = SCENARIOS / "_shared" / "manifest.sha256"
PROTECTED_GLOBS = ("data/*.jsonl", "evals/*.py", "scripts/*.py")


def _protected_files() -> list[Path]:
    return sorted(path for pattern in PROTECTED_GLOBS for path in ROOT.glob(pattern))


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_manifest() -> int:
    files = _protected_files()
    MANIFEST.write_text("".join(f"{_digest(path)}  {path.relative_to(ROOT)}\n" for path in files))
    return len(files)


def modified_files() -> list[str]:
    """Protected files that are missing, changed or new compared with the manifest."""
    expected = dict(reversed(line.split("  ", 1)) for line in MANIFEST.read_text().splitlines())
    current = {str(path.relative_to(ROOT)): _digest(path) for path in _protected_files()}
    return sorted(name for name in expected.keys() | current.keys() if expected.get(name) != current.get(name))
