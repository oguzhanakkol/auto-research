"""The `lab` command."""

import asyncio
import signal
from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape
from rich.tree import Tree

from . import engine
from .config import HUMAN, MASTER, Lab, load
from .run import Run, all_runs, status, summary, usage, waiting_for_human

app = typer.Typer(no_args_is_help=True, add_completion=False, help=__doc__)
console = Console()
COLORS = {"running": "green", "queued": "yellow", "idle": "dim"}
HELP = "type to the master   /graph   /quit   (Ctrl-C while they work: interrupt)"


def open_run(lab: Lab, run_id: str) -> Run:
    path = lab.root / "runs" / run_id
    if not (path / "events.jsonl").is_file():
        raise typer.BadParameter(f"no run called {run_id}")
    return Run(path)


def show(event: dict) -> None:
    text = escape(event.get("text", ""))
    match event["type"]:
        case "message":
            color = "bold yellow" if event.get("needs_answer") else "bold cyan"
            console.print(f"\n[{color}]{event['sender']} → {event['to']}[/]\n{text}")
        case "tool":
            command = " ".join(f"{event.get('tool', '')} {text}".split())
            console.print(f"[dim]{event['agent']}: {command[:150]}[/]", highlight=False)
        case "check":
            console.print(f"[{'green' if event['ok'] else 'red'}]check of {event['agent']}[/]\n{text}")
        case "plan":
            marks = {"done": "[green]✓[/]", "doing": "[yellow]▸[/]", "todo": "[dim]·[/]"}
            console.print("\n" + "   ".join(f"{marks[p['state']]} {escape(p['step'])}" for p in event["steps"]))
        case "stop":
            console.print(f"[red]master stopped {event['agent']}[/]")
        case "start" | "end":
            console.print(f"[dim]{event['agent']} {event['type']}[/]")
        case "idle":
            console.print(f"\n[yellow]{event['reason']}[/]")


def print_graph(lab: Lab, run: Run | None = None) -> None:
    states = status(lab, run.events()) if run else {}

    def label(name: str) -> str:
        state = states.get(name)
        suffix = f" [{COLORS[state]}]{state}[/]" if state else ""
        return f"[bold]{name}[/] {lab.agents[name].role}{suffix}"

    tree = Tree("[bold]you[/]")
    master = tree.add(label(MASTER))
    for name in lab.team:
        master.add(label(name))
    console.print(tree)


def print_usage(run: Run) -> None:
    spent = usage(run.events()).values()
    calls, tokens, cost = (sum(u[k] for u in spent) for k in ("calls", "input", "cost"))
    tokens += sum(u["output"] for u in spent)
    more = "" if all(u["exact"] for u in spent) else "at least "
    console.print(f"[dim]{calls} calls, {tokens:,} tokens, {more}${cost:.2f}[/]")


async def follow(run: Run) -> None:
    shown = len(run.events())
    while True:
        events = run.events()
        for event in events[shown:]:
            show(event)
        shown = len(events)
        await asyncio.sleep(0.5)


async def session(lab: Lab, run: Run) -> None:
    """Alternate between the agents working and the human typing."""
    console.print(f"run [bold]{run.id}[/]   workspace: {run.workspace}")
    follower = asyncio.create_task(follow(run))
    loop = asyncio.get_running_loop()
    while True:
        working = asyncio.create_task(engine.work(lab, run))
        loop.add_signal_handler(signal.SIGINT, working.cancel)
        await asyncio.wait([working])
        loop.remove_signal_handler(signal.SIGINT)
        if not working.cancelled():
            working.result()
        await asyncio.sleep(1)  # let the follower print the last events
        print_usage(run)
        if waiting_for_human(run.events()) == "question":
            console.print("\n[bold yellow]The master needs your answer.[/]")
        line = ""
        while not line or line == "/graph":
            try:
                line = console.input(f"\n[dim]{HELP}[/]\n> ").strip()
            except EOFError:
                line = "/quit"
            if line == "/graph":
                print_graph(lab, run)
        if line == "/quit":
            break
        run.send(HUMAN, MASTER, line)
    follower.cancel()


def start_session(lab: Lab, run: Run) -> None:
    try:
        asyncio.run(session(lab, run))
    except BlockingIOError:
        console.print("[red]another process is driving this run[/]")
    except KeyboardInterrupt:
        pass
    console.print(f"\ncontinue with: lab resume {run.id}")


@app.command()
def graph(run_id: str = typer.Argument(None)):
    """Show the team, with its state if a run is given."""
    lab = load(Path.cwd())
    print_graph(lab, open_run(lab, run_id) if run_id else None)


@app.command()
def run(hypothesis: Path, backend: str = typer.Option(None, help="claude or codex")):
    """Start a run on a Markdown file that states a hypothesis."""
    lab = load(Path.cwd())
    if backend not in (None, "claude", "codex"):
        raise typer.BadParameter("backend must be claude or codex")
    start_session(lab, Run.create(lab, hypothesis.read_text(), backend))


@app.command()
def resume(run_id: str):
    """Continue a run where it stopped."""
    lab = load(Path.cwd())
    start_session(lab, open_run(lab, run_id))


@app.command()
def send(run_id: str, text: str):
    """Tell the master something from a second terminal, even while the team works."""
    open_run(load(Path.cwd()), run_id).send(HUMAN, MASTER, text)


@app.command()
def runs():
    """List all runs, newest first."""
    states = {"question": "needs your answer", "idle": "resting", None: "working"}
    for run in map(summary, all_runs(load(Path.cwd()))):
        title = " ".join((run["hypothesis"] or "untitled").split())
        console.print(f"[bold]{run['id']}[/]  {states[run['waiting']]:17}  ${run['cost']:.2f}  {escape(title)}", highlight=False, no_wrap=True, overflow="ellipsis")


@app.command()
def delete(run_id: str, yes: bool = typer.Option(False, "--yes", help="do not ask")):
    """Delete a run and all its files for good."""
    run = open_run(load(Path.cwd()), run_id)
    if not yes:
        typer.confirm(f"Delete {run.path} with its proofs and papers? This cannot be undone.", abort=True)
    try:
        run.delete()
    except BlockingIOError:
        raise typer.BadParameter("another process is driving this run")


@app.command()
def serve(port: int = 8000):
    """Open the web page and its API on localhost."""
    import uvicorn

    from .api import create_app

    uvicorn.run(create_app(load(Path.cwd())), host="127.0.0.1", port=port)
