"""Scenario definitions loaded from scenarios/<id>/."""
import json
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from lab.paths import SCENARIOS

ID_RE = re.compile(r"^(easy|inc)-\d{2}$")  # easy-NN: starter track, listed first


class ScenarioError(Exception):
    pass


@dataclass(frozen=True)
class Tier:
    id: str
    name: str
    weight: int
    check: Path


@dataclass(frozen=True)
class Scenario:
    id: str
    path: Path
    title: str
    severity: str
    alert: str
    guide: str  # optional "where to look first" steps, shown with the alert (starter track)
    timebox_minutes: int  # 0: never timed
    tiers: tuple[Tier, ...]
    load_before_s: float
    load_after_s: float
    eval_after: bool

    @property
    def max_score(self) -> int:
        return sum(tier.weight for tier in self.tiers)

    @property
    def break_patch(self) -> Path | None:
        return self._optional("break.patch")

    @property
    def break_script(self) -> Path | None:
        return self._optional("break.sh")

    @property
    def solve_patch(self) -> Path:
        return self.path / "solve.patch"

    @property
    def postmortem(self) -> str:
        return (self.path / "postmortem.md").read_text()

    @property
    def changelog_entry(self) -> str | None:
        path = self._optional("signals/changelog.md")
        return path.read_text().strip() if path else None

    @property
    def seeded_logs(self) -> list[dict]:
        path = self._optional("signals/logs.jsonl")
        if not path:
            return []
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

    @property
    def hints(self) -> list[str]:
        """Hints in order, split on '## ' headings in hints.md."""
        parts = re.split(r"^## .*$", (self.path / "hints.md").read_text(), flags=re.MULTILINE)
        return [part.strip() for part in parts[1:] if part.strip()]

    def _optional(self, name: str) -> Path | None:
        path = self.path / name
        return path if path.exists() else None


def load(scenario_id: str, root: Path = SCENARIOS) -> Scenario:
    path = root / scenario_id
    config_file = path / "scenario.yaml"
    if not config_file.exists():
        raise ScenarioError(f"unknown scenario '{scenario_id}' (see `lab list`)")
    config = yaml.safe_load(config_file.read_text())
    try:
        tiers = tuple(
            Tier(id=tier["id"], name=tier["name"], weight=int(tier["weight"]), check=path / tier["check"])
            for tier in config["tiers"]
        )
        load_config = config.get("load") or {}
        scenario = Scenario(
            id=scenario_id,
            path=path,
            title=config["title"].strip(),
            severity=config.get("severity", "SEV2"),
            alert=config["alert"].strip(),
            guide=(config.get("guide") or "").strip(),
            timebox_minutes=int(config.get("timebox_minutes", 8)),
            tiers=tiers,
            load_before_s=float(load_config.get("before_s", 8)),
            load_after_s=float(load_config.get("after_s", 12)),
            eval_after=bool(load_config.get("eval_after", True)),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ScenarioError(f"{config_file}: invalid scenario definition ({exc!r})") from exc
    for required in ("solve.patch", "hints.md", "postmortem.md", *(str(t.check.relative_to(path)) for t in tiers)):
        if not (path / required).exists():
            raise ScenarioError(f"{path.name}: missing {required}")
    if not scenario.break_patch and not scenario.break_script:
        raise ScenarioError(f"{path.name}: needs break.patch and/or break.sh")
    return scenario


def list_ids(root: Path = SCENARIOS) -> list[str]:
    """Scenario ids in order. Folders starting with '_' (template, shared data) are skipped."""
    return sorted(p.name for p in root.iterdir() if p.is_dir() and ID_RE.match(p.name))
