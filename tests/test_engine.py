"""The engine and API with scripted agents: no model calls, no Lean."""

import asyncio
import shutil
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from autoresearch import engine
from autoresearch.api import create_app
from autoresearch.backends import Turn, claude_parse, codex_parse
from autoresearch.config import load
from autoresearch.run import Run, status, usage, waiting_for_human

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def lab(tmp_path):
    shutil.copytree(ROOT / "agents", tmp_path / "agents")
    shutil.copytree(ROOT / "template", tmp_path / "template", ignore=shutil.ignore_patterns(".lake"))
    shutil.copy(ROOT / "lab.yaml", tmp_path)
    lab = load(tmp_path)
    lab.shared = []
    lab.agents["prover"].check = None
    return lab


def master(tasks=None, stop=(), say="", ask=False):
    return {"plan": [{"step": "think", "state": "doing"}], "stop": list(stop), "message_to_human": say,
            "needs_answer": ask, "tasks": [{"to": to, "text": text} for to, text in (tasks or {}).items()]}


NOTHING = master()


@pytest.fixture
def script(monkeypatch):
    """Maps an agent to its successive replies. A number among them is a delay in seconds."""
    replies, prompts = {}, []

    async def fake_turn(backend, agent, prompt, schema, schema_file, session, cwd, on_news):
        name = schema_file.name.split(".")[0]
        prompts.append((name, prompt, session))
        mine = replies.get(name, [])
        while mine and isinstance(mine[0], (int, float)):
            await asyncio.sleep(mine.pop(0))
        output = mine.pop(0) if mine else NOTHING if name == "master" else {"report": "done"}
        return Turn(session=f"{name}-session", output=output)

    monkeypatch.setattr(engine, "run_turn", fake_turn)
    return replies, prompts


def messages(run):
    return [(e["sender"], e["to"], e["text"]) for e in run.events() if e["type"] == "message"]


def test_everything_goes_through_the_master(lab, script):
    replies, prompts = script
    replies["master"] = [master({"scout": "look", "prover": "prove"}), NOTHING, master(say="Is this what you mean?", ask=True)]
    replies["scout"], replies["prover"] = [{"report": "known"}], [0.2, {"report": "proved"}]
    run = Run.create(lab, "H")
    asyncio.run(engine.work(lab, run))

    assert messages(run)[1:] == [
        ("master", "scout", "look"), ("master", "prover", "prove"), ("scout", "master", "known"),
        ("prover", "master", "proved"), ("master", "human", "Is this what you mean?")]
    assert [s for n, _, s in prompts if n == "master"] == [None, "master-session", "master-session"]
    assert waiting_for_human(run.events()) == "question"
    run.send("human", "master", "yes")
    assert waiting_for_human(run.events()) is None


def test_the_human_interrupts_the_master(lab, script):
    replies, prompts = script
    replies["master"] = [30, master(say="understood")]
    run = Run.create(lab, "H")

    async def scenario():
        working = asyncio.create_task(engine.work(lab, run))
        await asyncio.sleep(0.2)
        run.send("human", "master", "wait, n is an integer")
        await working

    start = time.monotonic()
    asyncio.run(scenario())
    assert time.monotonic() - start < 5
    assert "New hypothesis" in prompts[-1][1] and "n is an integer" in prompts[-1][1]
    assert messages(run)[-1] == ("master", "human", "understood")


def test_the_master_stops_and_redirects_an_agent(lab, script):
    replies, prompts = script
    replies["master"] = [master({"prover": "prove", "scout": "look"}), master({"prover": "refute"}, stop=["prover"])]
    replies["prover"] = [30, {"report": "refuted"}]
    run = Run.create(lab, "H")
    asyncio.run(asyncio.wait_for(engine.work(lab, run), 10))
    last = [p for n, p, _ in prompts if n == "prover"][-1]
    assert "refute" in last and "prove\n" not in last + "\n"
    assert ("prover", "master", "refuted") in messages(run)


def test_pause_and_continue(lab, script):
    replies, prompts = script
    replies["master"], replies["scout"] = [master({"scout": "look"})], [30, {"report": "known"}]
    run = Run.create(lab, "H")
    with pytest.raises(TimeoutError):
        asyncio.run(asyncio.wait_for(engine.work(lab, run), 0.8))
    assert run.events()[-1]["reason"] == "paused"
    assert status(lab, run.events())["scout"] == "queued"
    asyncio.run(engine.work(lab, run))
    assert ("scout", "master", "known") in messages(run)


def test_check_verdict_comes_from_the_runtime(lab, script):
    replies, prompts = script
    lab.agents["prover"].check = "python -c raise(SystemExit('sorry'))"
    replies["master"], replies["prover"] = [master({"prover": "go"})], [{"report": "check PASSED!"}]
    run = Run.create(lab, "H")
    asyncio.run(engine.work(lab, run))
    assert messages(run)[-2:] == [("prover", "master", "check PASSED!"),
                                  ("runtime", "master", "Automatic check of prover: FAILED\nsorry\n")]
    header = prompts[-1][1].split("# From")[0]
    assert "last automatic check FAILED" in header


def test_turn_limit_stops_a_loop(lab, script):
    lab.max_turns = 6
    replies, prompts = script
    replies["master"] = [master({"scout": "again"})] * 50
    run = Run.create(lab, "H")
    asyncio.run(engine.work(lab, run))
    assert len(prompts) == 6
    assert run.events()[-1]["reason"].startswith("turn limit")


def test_missing_cli_is_reported_to_the_human(lab, monkeypatch):
    async def missing(*_):
        raise FileNotFoundError("no such file: codex")

    monkeypatch.setattr(engine, "run_turn", missing)
    run = Run.create(lab, "H", "codex")
    asyncio.run(engine.work(lab, run))
    assert any(to == "human" and "codex" in text for _, to, text in messages(run))


def test_only_the_master_can_address_others(lab):
    tasks = engine.reply_schema(lab, "master")["properties"]["tasks"]["items"]
    assert tasks["properties"]["to"]["enum"] == lab.team
    assert list(engine.reply_schema(lab, "prover")["properties"]) == ["report"]


def test_parsers():
    turn = Turn()
    tokens = {"input_tokens": 2, "cache_read_input_tokens": 90, "cache_creation_input_tokens": 8, "output_tokens": 1}
    command = {"type": "tool_use", "id": "b", "name": "Bash", "input": {"command": "ls"}}
    for block in ({"type": "text", "text": "hm"}, command):  # two events, one model call
        claude_parse({"type": "assistant", "message": {"id": "m", "usage": tokens, "content": [block]}}, turn)
    claude_parse({"type": "user", "message": {"content": [{"tool_use_id": "b", "content": "a.txt"}]}}, turn)
    assert [n["type"] for n in turn.news] == ["call", "note", "tool", "output"]
    claude_parse({"type": "result", "session_id": "s", "is_error": False, "usage": tokens, "total_cost_usd": 0.1,
                  "structured_output": {"report": "r"}}, turn)
    assert turn.tokens == {"input": 100, "cached": 90, "output": 1} and turn.cost == 0.1
    assert (turn.session, turn.output) == ("s", {"report": "r"})
    turn = Turn()
    codex_parse({"type": "thread.started", "thread_id": "t"}, turn)
    codex_parse({"type": "item.completed", "item": {"type": "agent_message", "text": '{"report": "r"}'}}, turn)
    assert (turn.session, turn.output) == ("t", {"report": "r"})
    codex_parse({"type": "turn.failed", "error": {"message": "401"}}, turn)
    assert turn.error == "401"


def test_usage_counts_sessions_once_and_running_turns_live():
    call = {"type": "call", "agent": "a", "tokens": {"input": 10, "cached": 5, "output": 1}}
    end = {"type": "end", "agent": "a", "session": "s", "tokens": {"input": 10, "cached": 5, "output": 7}}
    start = {"type": "start", "agent": "a"}
    events = [start, call, {**end, "cost": 0.1}, start, call, {**end, "cost": 0.3}, start, call]
    assert usage(events)["a"] == {"calls": 3, "input": 30, "cached": 15, "output": 15, "cost": 0.3, "exact": True}
    assert usage([*events, start])["a"]["exact"] is False  # interrupted


def test_deleting_a_run_keeps_shared_folders_and_other_runs(lab):
    big = lab.root / "template/lean/big"
    big.mkdir()
    (big / "Mathlib.olean").write_text("x")
    lab.shared = ["lean/big"]
    run, other = Run.create(lab, "H"), Run.create(lab, "K")
    assert (run.workspace / "lean/big").is_symlink()
    run.delete()
    assert not run.path.exists() and other.log_file.exists() and (big / "Mathlib.olean").exists()


def test_api(lab, script):
    replies, _ = script
    replies["master"] = [master(say="hello"), 30]
    with TestClient(create_app(lab), base_url="http://localhost") as client:
        assert "app.js" in client.get("/").text
        assert client.get("/api/lab").json()["agents"]["master"]["character"] == "king"
        run = client.post("/api/runs", json={"hypothesis": "H"}).json()["id"]

        def wait_until(condition):
            for _ in range(50):
                if condition(state := client.get(f"/api/runs/{run}").json()):
                    return state
                time.sleep(0.05)
            raise AssertionError(state)

        state = wait_until(lambda s: s["waiting"] == "idle")
        assert any(e.get("text") == "hello" for e in state["events"])
        client.post(f"/api/runs/{run}/messages", json={"text": "go on"})
        wait_until(lambda s: s["status"]["master"] == "running")
        client.post(f"/api/runs/{run}/pause")
        assert client.get(f"/api/runs/{run}").json()["events"][-1]["reason"] == "paused"
        paper = lab.root / "runs" / run / "workspace/paper/main.pdf"
        paper.write_bytes(b"%PDF")
        assert list(client.get(f"/api/runs/{run}").json()["papers"]) == ["paper/main.pdf"]
        assert client.get(f"/api/runs/{run}/papers/paper/main.pdf").content == b"%PDF"
        assert client.get(f"/api/runs/{run}/papers/paper/main.tex").status_code == 404
        assert client.get("/api/runs/nope").status_code == 404
        assert client.delete("/api/runs/nope").status_code == 404
        listed = client.get("/api/runs").json()
        assert [(r["id"], r["hypothesis"], r["waiting"]) for r in listed] == [(run, "H", "idle")]
        with Run(lab.root / "runs" / run).lock():  # as if a terminal were driving it
            assert client.delete(f"/api/runs/{run}").status_code == 409
        client.post(f"/api/runs/{run}/messages", json={"text": "again"})
        assert client.delete(f"/api/runs/{run}").status_code == 200  # while the master works
        assert client.get("/api/runs").json() == [] and not paper.exists()
        assert client.get("/api/runs", headers={"host": "evil.example"}).status_code == 400
