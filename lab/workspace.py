"""Building, patching and diffing the workspace copy of the service."""
import os
import re
import shutil
import subprocess
from pathlib import Path

from lab.paths import APP_SOURCE

_IGNORE = shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc")


class PatchError(Exception):
    pass


def clear(directory: Path) -> None:
    """Empty a directory but keep the directory itself (it may be bind-mounted)."""
    directory.mkdir(parents=True, exist_ok=True)
    for child in directory.iterdir():
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()


def copy_tree(source: Path, target: Path) -> None:
    clear(target)
    shutil.copytree(source, target, ignore=_IGNORE, dirs_exist_ok=True)


def apply_patch(patch: Path, directory: Path) -> None:
    """Apply a unified diff (paths relative to the service root, -p1) strictly: no fuzz, no rejects."""
    # The ceiling stops git from treating an enclosing repository as the patch target's repo.
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(directory.resolve().parent)}
    result = subprocess.run(
        ["git", "apply", "--whitespace=nowarn", str(patch.resolve())],
        cwd=directory,
        env=env,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise PatchError(f"{patch.name} does not apply to {directory.name}/: {result.stderr.strip()}")


def insert_changelog_entry(directory: Path, entry: str) -> None:
    """Put a release entry above the newest one in CHANGELOG.md."""
    changelog = directory / "CHANGELOG.md"
    text = changelog.read_text()
    first_release = re.search(r"^## ", text, flags=re.MULTILINE)
    position = first_release.start() if first_release else len(text)
    changelog.write_text(text[:position] + entry.strip() + "\n\n" + text[position:])


def build(target: Path, break_patch: Path | None, changelog_entry: str | None) -> None:
    """Fresh copy of the pristine service with a scenario's code changes applied."""
    copy_tree(APP_SOURCE, target)
    if break_patch:
        apply_patch(break_patch, target)
    if changelog_entry:
        insert_changelog_entry(target, changelog_entry)


def make_patch(old: Path, new: Path) -> str:
    """Unified diff from old to new as a -p1 patch (a/..., b/... paths, no timestamps)."""
    result = subprocess.run(
        ["diff", "-ruN", "-x", "__pycache__", "-x", ".pytest_cache", "-x", "*.pyc", str(old), str(new)],
        capture_output=True,
        text=True,
    )
    lines = []
    for line in result.stdout.splitlines():
        if line.startswith("diff -ruN "):
            relative = os.path.relpath(line.rsplit(" ", 1)[1], new)
            line = f"diff -ruN a/{relative} b/{relative}"
        elif line.startswith(("--- ", "+++ ")):
            marker, path = line[:4], line[4:].split("\t")[0]
            root, prefix = (old, "a") if marker == "--- " else (new, "b")
            line = f"{marker}{prefix}/{os.path.relpath(path, root)}"
        lines.append(line)
    return "\n".join(lines) + "\n" if lines else ""


def patch_stats(patch: str) -> dict[str, int]:
    lines = patch.splitlines()
    return {
        "files": sum(line.startswith("diff -ruN") for line in lines),
        "added": sum(line.startswith("+") and not line.startswith("+++") for line in lines),
        "removed": sum(line.startswith("-") and not line.startswith("---") for line in lines),
    }
