"""Load lab.yaml and the agents/<name>.yaml + agents/<name>.md pairs."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

Backend = Literal["claude", "codex"]
MASTER, HUMAN = "master", "human"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a typo in the YAML is an error


class Agent(Strict):
    role: str
    instructions: str
    backend: Backend | None = None
    model: dict[Backend, str] = {}
    tools: list[str] = []
    owns: list[str] = []
    check: str | None = None  # command run after each turn; the master gets its verdict
    character: str = "robot"  # drawn by web/characters.js
    color: str = "#7f8fc9"


class Lab(Strict):
    root: Path
    backend: Backend
    max_turns: int
    turn_timeout: float
    shared: list[str] = []
    agents: dict[str, Agent]

    @property
    def team(self) -> list[str]:
        """Everyone the master can give tasks to."""
        return [name for name in self.agents if name != MASTER]


def load(root: Path) -> Lab:
    rules = (root / "agents/RULES.md").read_text()
    agents = {}
    for path in sorted((root / "agents").glob("*.yaml")):
        text = path.with_suffix(".md").read_text()
        agents[path.stem] = {**yaml.safe_load(path.read_text()), "instructions": f"{text}\n\n{rules}"}
    if MASTER not in agents:
        raise ValueError(f"agents/{MASTER}.yaml is missing")
    return Lab(root=root, agents=agents, **yaml.safe_load((root / "lab.yaml").read_text()))
