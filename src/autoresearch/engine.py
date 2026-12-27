"""The scheduler: wake every agent that has mail and deliver what it says.

The human talks to the master, the master talks to the team, the team reports to the master.
"""

import asyncio
import os
import signal
import sys
from pathlib import Path

from .backends import run_turn
from .config import HUMAN, MASTER, Lab
from .run import Run, inbox, last_index, session, status, waiting_for_human

STRING = {"type": "string"}


def reply_schema(lab: Lab, name: str) -> dict:
    """What an agent must return at the end of its turn."""

    def obj(**properties):
        return {"type": "object", "properties": properties, "required": list(properties),
                "additionalProperties": False}

    def array(items):
        return {"type": "array", "items": items}

    if name != MASTER:
        return obj(report=STRING)
    member = {"type": "string", "enum": lab.team}
    state = {"type": "string", "enum": ["todo", "doing", "done"]}
    return obj(plan=array(obj(step=STRING, state=state)), tasks=array(obj(to=member, text=STRING)),
               stop=array(member), message_to_human=STRING, needs_answer={"type": "boolean"})


async def work(lab: Lab, run: Run) -> None:
    """Run agents until nobody has mail. Cancel this coroutine to pause the run."""
    with run.lock():
        tasks: dict[str, asyncio.Task] = {}
        reason = "waiting for the human"
        try:
            while True:
                events = run.events()
                for name in [n for n, task in tasks.items() if not task.done() and interrupted(events, n)]:
                    tasks[name].cancel()
                    await asyncio.wait([tasks.pop(name)])
                budget = lab.max_turns - turns_since_human(events)
                for name in lab.agents:
                    if name not in tasks and budget > 0 and inbox(events, name):
                        tasks[name] = asyncio.create_task(take_turn(lab, run, name, events))
                        budget -= 1
                if not tasks:
                    if budget <= 0 and any(inbox(events, name) for name in lab.agents):
                        reason = "turn limit reached, send a message to go on"
                    break
                await asyncio.wait(tasks.values(), timeout=0.5, return_when=asyncio.FIRST_COMPLETED)
                for name in [n for n, task in tasks.items() if task.done()]:
                    tasks.pop(name).result()
        except asyncio.CancelledError:
            reason = "paused"
            raise
        finally:
            for task in tasks.values():
                task.cancel()
            await asyncio.gather(*tasks.values(), return_exceptions=True)
            run.log("idle", reason=reason)


def interrupted(events: list[dict], name: str) -> bool:
    """The human spoke while the master was thinking, or the master stopped an agent."""
    order = {"sender": HUMAN, "to": MASTER} if name == MASTER else {"type": "stop", "agent": name}
    return last_index(events, **order) > last_index(events, type="start", agent=name)


def turns_since_human(events: list[dict]) -> int:
    return sum(e["type"] == "start" for e in events[last_index(events, sender=HUMAN):])


async def take_turn(lab: Lab, run: Run, name: str, events: list[dict]) -> None:
    agent, previous = lab.agents[name], session(events, name)
    prompt = "\n\n".join(f"# From {m['sender']}\n{m['text']}" for m in inbox(events, name))
    if name == MASTER:
        team = "\n".join(f"- {n} ({lab.agents[n].role}, writes {', '.join(lab.agents[n].owns)}): "
                         f"{state}{last_verdict(events, n)}"
                         for n, state in status(lab, events).items() if n != name)
        asked = "\nYour last question to the human is still open." * (waiting_for_human(events) == "question")
        prompt = f"# Team\n{team}{asked}\n\n{prompt}"

    def on_news(news: dict) -> None:
        if "text" in news:
            text = news["text"].replace(str(run.workspace), ".").strip()
            news = {**news, "text": text if len(text) < 3000 else text[:1500] + "\n…\n" + text[-1500:]}
        run.log(agent=name, **news)

    if hypothesis := events[0].get("hypothesis"):  # undo edits: only the human may change it
        (run.workspace / "HYPOTHESIS.md").write_text(hypothesis)
    run.log("start", agent=name)
    try:
        turn = await asyncio.wait_for(
            run_turn(agent.backend or events[0]["backend"], agent, prompt, reply_schema(lab, name),
                     run.path / f"{name}.schema.json", previous, run.workspace, on_news),
            lab.turn_timeout * 60)
        output, latest, error = turn.output, turn.session, turn.error
        spent = {"tokens": turn.tokens, "cost": turn.cost}
    except (TimeoutError, OSError) as e:  # OSError: the CLI is not installed
        output, latest, spent, error = None, previous, {}, str(e) or "turn timed out"

    if error or not output:
        run.send("system", HUMAN if name == MASTER else MASTER, f"{name} failed: {error}")
    elif name == MASTER:
        deliver(run, output)
    else:
        verdict = await check(lab, run, name) if agent.check else None
        run.send(name, MASTER, output["report"])
        if verdict:  # a separate message, so that no agent can write its own verdict
            run.send("runtime", MASTER, verdict)
    run.log("end", agent=name, seen=len(events), session=latest, **spent)


def deliver(run: Run, output: dict) -> None:
    """Carry out what the master decided."""
    run.log("plan", steps=output["plan"])
    for name in output["stop"]:  # before the tasks, so that an agent can be redirected
        run.log("stop", agent=name)
    for task in output["tasks"]:
        run.send(MASTER, task["to"], task["text"])
    if output["message_to_human"]:
        run.send(MASTER, HUMAN, output["message_to_human"], needs_answer=output["needs_answer"])


async def check(lab: Lab, run: Run, name: str) -> str:
    """Run the agent's `check` command on the workspace. Agents cannot influence the verdict."""
    command = lab.agents[name].check
    run.log("tool", agent=name, tool="Check", text=command)
    env = {**os.environ, "PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}"}
    process = await asyncio.create_subprocess_exec(
        *command.split(), str(run.workspace), cwd=lab.root, env=env, start_new_session=True,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    try:
        output = (await process.communicate())[0].decode()[-4000:]
    finally:
        if process.returncode is None:
            os.killpg(process.pid, signal.SIGKILL)
    ok = process.returncode == 0
    run.log("check", agent=name, ok=ok, text=output)
    return f"Automatic check of {name}: {'PASSED' if ok else 'FAILED'}\n{output}"


def last_verdict(events: list[dict], name: str) -> str:
    index = last_index(events, type="check", agent=name)
    return "" if index < 0 else f", last automatic check {'PASSED' if events[index]['ok'] else 'FAILED'}"
