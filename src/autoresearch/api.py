"""HTTP API for the web page. It only reads and appends to the run logs, like the CLI."""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import engine
from .config import HUMAN, MASTER, Backend, Lab
from .run import Run, all_runs, status, summary, usage, waiting_for_human


class NewRun(BaseModel):
    hypothesis: str
    backend: Backend | None = None


class Message(BaseModel):
    text: str


def create_app(lab: Lab) -> FastAPI:
    tasks: dict[str, asyncio.Task] = {}

    @asynccontextmanager
    async def lifespan(_):
        yield
        for task in tasks.values():
            task.cancel()
        await asyncio.gather(*tasks.values(), return_exceptions=True)

    app = FastAPI(title="auto-research", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    async def drive(run: Run) -> None:
        try:
            await engine.work(lab, run)
        except BlockingIOError:
            pass  # a terminal is driving this run and will see the new events

    def wake(run: Run) -> None:
        if run.id not in tasks or tasks[run.id].done():
            tasks[run.id] = asyncio.create_task(drive(run))

    async def halt(run: Run) -> None:
        if task := tasks.get(run.id):
            task.cancel()
            await asyncio.wait([task])

    def find(run_id: str) -> Run:
        for run in all_runs(lab):
            if run.id == run_id:
                return run
        raise HTTPException(404, "no such run")

    @app.get("/api/lab")
    def describe():
        hidden = {"instructions"}
        return {"backend": lab.backend, "agents": {n: a.model_dump(exclude=hidden) for n, a in lab.agents.items()}}

    @app.get("/api/runs")
    def list_runs():
        return [summary(run) for run in all_runs(lab)]

    @app.post("/api/runs")
    async def create_run(new: NewRun):
        run = Run.create(lab, new.hypothesis, new.backend)
        wake(run)
        return {"id": run.id}

    @app.get("/api/runs/{run_id}")
    def read_run(run_id: str, after: int = 0):
        run = find(run_id)
        events = run.events()
        return {"events": events[after:], "status": status(lab, events), "usage": usage(events),
                "waiting": waiting_for_human(events), "papers": papers(run)}

    def papers(run: Run) -> dict[str, float]:
        """The PDFs in the workspace and when they last changed."""
        files = run.workspace.glob("paper/**/*.pdf")
        return {str(f.relative_to(run.workspace)): f.stat().st_mtime for f in sorted(files)}

    @app.get("/api/runs/{run_id}/papers/{path:path}")
    def read_paper(run_id: str, path: str):
        run = find(run_id)
        if path not in papers(run):  # PDFs only: pages written by agents must not run here
            raise HTTPException(404, "no such paper")
        return FileResponse(run.workspace / path, media_type="application/pdf")

    @app.post("/api/runs/{run_id}/messages")
    async def send(run_id: str, message: Message):
        """Talk to the master. If it is working, it stops and listens."""
        run = find(run_id)
        run.send(HUMAN, MASTER, message.text)
        wake(run)

    @app.post("/api/runs/{run_id}/pause")
    async def pause(run_id: str):
        """Stop everybody. The next message makes them continue."""
        await halt(find(run_id))

    @app.delete("/api/runs/{run_id}")
    async def delete(run_id: str):
        """Stop everybody and remove the run with all its files."""
        run = find(run_id)
        await halt(run)
        try:
            run.delete()
        except BlockingIOError:
            raise HTTPException(409, "A terminal is working on this run. Stop it there first.")

    app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True))
    return app
