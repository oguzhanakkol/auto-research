"""One run: a directory with an append-only event log.

The log is the mailbox, the history and the only state, so a run can be replayed,
resumed, or driven from the terminal and the web page at the same time.

runs/<id>/events.jsonl   everything that happened
runs/<id>/workspace/     the shared blackboard, the agents' working directory
"""

import fcntl
import json
import shutil
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .config import HUMAN, MASTER, Lab


class Run:
    def __init__(self, path: Path):
        self.path, self.id = path, path.name
        self.workspace, self.log_file = path / "workspace", path / "events.jsonl"

    @classmethod
    def create(cls, lab: Lab, hypothesis: str, backend: str | None = None) -> "Run":
        run = cls(lab.root / "runs" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3])
        template = lab.root / "template"
        shared = [template / path for path in lab.shared]
        shutil.copytree(template, run.workspace, ignore=lambda folder, names: [
            name for name in names if Path(folder) / name in shared])
        for path in shared:
            (run.workspace / path.relative_to(template)).symlink_to(path)
        run.log("created", backend=backend or lab.backend, hypothesis=hypothesis)
        run.send(HUMAN, MASTER, f"New hypothesis:\n\n{hypothesis}")
        return run

    def log(self, type: str, **data) -> None:
        event = {"time": datetime.now().isoformat(timespec="seconds"), "type": type, **data}
        with self.log_file.open("a") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")

    def events(self) -> list[dict]:
        return [json.loads(line) for line in self.log_file.read_text().splitlines()]

    def send(self, sender: str, to: str, text: str, **data) -> None:
        self.log("message", sender=sender, to=to, text=text, **data)

    @contextmanager
    def lock(self):
        """Only one engine may drive a run. Raises BlockingIOError if one already does."""
        with (self.path / ".lock").open("w") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield

    def delete(self) -> None:
        """Remove the run for good. Links to shared folders go, the folders stay."""
        with self.lock():
            shutil.rmtree(self.path)


def all_runs(lab: Lab) -> list[Run]:
    """Newest first."""
    return [Run(log.parent) for log in sorted(lab.root.glob("runs/*/events.jsonl"), reverse=True)]


# --- state derived from the log ---


def last_index(events: list[dict], **match) -> int:
    """Index of the last event with these fields, or -1."""
    return next((i for i in range(len(events) - 1, -1, -1) if match.items() <= events[i].items()), -1)


def session(events: list[dict], agent: str) -> str | None:
    end = last_index(events, type="end", agent=agent)
    return events[end]["session"] if end >= 0 else None


def inbox(events: list[dict], agent: str) -> list[dict]:
    """Messages the agent has not handled. A stop order also clears its mail."""
    end = last_index(events, type="end", agent=agent)
    seen = max(events[end]["seen"] if end >= 0 else 0, last_index(events, type="stop", agent=agent) + 1)
    return [e for e in events[seen:] if e["type"] == "message" and e["to"] == agent]


def status(lab: Lab, events: list[dict]) -> dict[str, str]:
    result = {}
    for name in lab.agents:
        over = max(last_index(events, type="idle"), last_index(events, type="end", agent=name),
                   last_index(events, type="stop", agent=name))
        running = last_index(events, type="start", agent=name) > over
        result[name] = "running" if running else "queued" if inbox(events, name) else "idle"
    return result


def waiting_for_human(events: list[dict]) -> str | None:
    """'question' if the master asked something, 'idle' if everybody rests, None if work goes on."""
    answered = last_index(events, sender=HUMAN)
    if last_index(events, sender=MASTER, to=HUMAN, needs_answer=True) > answered:
        return "question"
    return "idle" if events[-1]["type"] == "idle" else None


def usage(events: list[dict]) -> dict[str, dict]:
    """Model calls, tokens and cost of each agent, up to date in the middle of a turn."""
    result, turn = {}, {}
    costs: dict[tuple, float] = {}
    for e in events:
        if e["type"] not in ("start", "call", "end"):
            continue
        agent = e["agent"]
        mine = result.setdefault(agent, {"calls": 0, "input": 0, "cached": 0, "output": 0, "cost": 0, "exact": True})
        if e["type"] == "start":
            if agent in turn:  # the previous turn was interrupted: its cost is unknown
                mine["exact"] = False
            turn[agent] = {"input": 0, "cached": 0, "output": 0}
        elif e["type"] == "call":
            mine["calls"] += 1
            for key, value in e["tokens"].items():
                mine[key] += value
                turn[agent][key] += value
        else:
            counted = turn.pop(agent, {})
            for key, value in (e.get("tokens") or {}).items():  # the final count replaces the running one
                mine[key] += value - counted.get(key, 0)
            if e.get("cost") is None:
                mine["exact"] = False
            else:  # the CLI reports the total of the session, not of the turn
                costs[agent, e["session"]] = e["cost"]
    for (agent, _), cost in costs.items():
        result[agent]["cost"] += cost
    return result


def summary(run: Run) -> dict:
    """What a list of runs shows."""
    events = run.events()
    spent = usage(events).values()
    return {"id": run.id, "created": events[0]["time"], "hypothesis": events[0].get("hypothesis"),
            "waiting": waiting_for_human(events), "cost": sum(u["cost"] for u in spent),
            "exact": all(u["exact"] for u in spent)}
