"""Run one agent turn through the Claude Code or Codex CLI.

A backend is a function that builds the command and one that parses its JSON lines.
To support another CLI, add a pair to BACKENDS and its name to config.Backend.
"""

import asyncio
import json
import os
import signal
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .config import Agent


@dataclass
class Turn:
    session: str | None = None
    output: dict | None = None
    cost: float | None = None  # of the whole session so far, None if the CLI does not tell
    error: str = ""
    tokens: dict[str, int] | None = None  # of this turn: input, cached, output
    news: list[dict] = field(default_factory=list)  # log events found in the last line
    seen: set[str] = field(default_factory=set)  # ids already handled


def claude_command(agent: Agent, schema: dict, schema_file: Path, cwd: Path,
                   session: str | None) -> list[str]:
    allowed = [t for t in agent.tools if t.startswith("Web")]
    allowed += [f"Edit(/{cwd}/{path})" for path in agent.owns]  # "//..." is an absolute path
    template = str(cwd.parents[2] / "template")  # holds Mathlib: readable, never writable
    sandbox = {"enabled": True, "autoAllowBashIfSandboxed": True, "allowUnsandboxedCommands": False,
               "filesystem": {"denyWrite": [template]}}
    command = ["claude", "-p", "--verbose", "--output-format", "stream-json"]
    command += ["--json-schema", json.dumps(schema), "--append-system-prompt", agent.instructions]
    command += ["--setting-sources", "project", "--strict-mcp-config"]
    command += ["--settings", json.dumps({"sandbox": sandbox}), "--add-dir", template]
    command += ["--tools", ",".join(["Read", "Glob", "Grep", "Edit", "Write", *agent.tools])]
    command += ["--allowedTools", ",".join(allowed)] if allowed else []
    command += ["--model", agent.model["claude"]] if "claude" in agent.model else []
    return command + (["--resume", session] if session else [])


def claude_tokens(usage: dict) -> dict[str, int]:
    cached = usage.get("cache_read_input_tokens", 0)
    fresh = usage["input_tokens"] + usage.get("cache_creation_input_tokens", 0)
    return {"input": fresh + cached, "cached": cached, "output": usage["output_tokens"]}


def claude_parse(event: dict, turn: Turn) -> None:
    if event["type"] == "assistant":
        message = event["message"]
        if message["id"] not in turn.seen:  # one model call arrives as several events
            turn.seen.add(message["id"])
            turn.news.append({"type": "call", "tokens": claude_tokens(message["usage"])})
        for block in message["content"]:
            if block["type"] == "text":
                turn.news.append({"type": "note", "text": block["text"]})
            elif block["type"] == "tool_use" and block["name"] != "StructuredOutput":
                args = block["input"]
                detail = next((args[k] for k in ("command", "file_path", "pattern", "query", "url") if k in args), "")
                turn.news.append({"type": "tool", "tool": block["name"], "text": detail})
                if block["name"] == "Bash":
                    turn.seen.add(block["id"])
    elif event["type"] == "user" and isinstance(event["message"]["content"], list):
        for block in event["message"]["content"]:
            if block.get("tool_use_id") in turn.seen:
                content = block.get("content") or ""
                if isinstance(content, list):
                    content = "\n".join(part.get("text", "") for part in content)
                turn.news.append({"type": "output", "text": content})
    elif event["type"] == "result":
        turn.session, turn.cost = event["session_id"], event.get("total_cost_usd")
        turn.tokens = claude_tokens(event["usage"])
        turn.output = event.get("structured_output")
        if event["is_error"] or not turn.output:
            turn.error = str(event.get("result") or event["subtype"])


def codex_command(agent: Agent, schema: dict, schema_file: Path, cwd: Path,
                  session: str | None) -> list[str]:
    schema_file.write_text(json.dumps(schema))
    search = "live" if "WebSearch" in agent.tools else "disabled"
    command = ["codex", "exec", "--json", "--skip-git-repo-check", "--sandbox", "workspace-write"]
    command += ["--output-schema", str(schema_file), "--web-search", search]
    command += ["-c", 'approval_policy="never"']
    command += ["-c", f"developer_instructions={json.dumps(agent.instructions)}"]
    command += ["--model", agent.model["codex"]] if "codex" in agent.model else []
    return command + (["resume", session, "-"] if session else ["-"])


def codex_parse(event: dict, turn: Turn) -> None:
    item = event.get("item", {})
    if event["type"] == "thread.started":
        turn.session = event["thread_id"]
    elif event["type"] == "turn.failed":
        turn.error = event["error"]["message"]
    elif event["type"] == "turn.completed":  # Codex reports tokens once per turn, and no cost
        usage = event["usage"]
        turn.tokens = {"input": usage["input_tokens"], "cached": usage.get("cached_input_tokens", 0),
                       "output": usage["output_tokens"]}
        turn.news.append({"type": "call", "tokens": turn.tokens})
    elif event["type"] == "item.completed":
        if item["type"] == "agent_message":
            try:
                turn.output = json.loads(item["text"])
            except json.JSONDecodeError:  # commentary before the final, structured message
                turn.news.append({"type": "note", "text": item["text"]})
        elif item["type"] == "command_execution":
            turn.news.append({"type": "tool", "tool": "Bash", "text": item["command"]})
            turn.news.append({"type": "output", "text": item.get("aggregated_output", "")})
        elif item["type"] == "file_change":
            paths = ", ".join(c["path"] for c in item["changes"])
            turn.news.append({"type": "tool", "tool": "Edit", "text": paths})
        elif item["type"] == "web_search":
            turn.news.append({"type": "tool", "tool": "WebSearch", "text": item.get("query", "")})


BACKENDS = {"claude": (claude_command, claude_parse), "codex": (codex_command, codex_parse)}


async def run_turn(backend: str, agent: Agent, prompt: str, schema: dict, schema_file: Path,
                   session: str | None, cwd: Path, on_news: Callable[[dict], None]) -> Turn:
    build, parse = BACKENDS[backend]
    turn, stderr = Turn(session=session), schema_file.with_suffix(".stderr")
    with stderr.open("wb") as err:
        process = await asyncio.create_subprocess_exec(
            *build(agent, schema, schema_file, cwd, session), cwd=cwd, stderr=err, start_new_session=True,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, limit=2**26)
    try:
        process.stdin.write(prompt.encode())
        process.stdin.close()
        async for line in process.stdout:
            if line.startswith(b"{"):
                parse(json.loads(line), turn)
                for news in turn.news:
                    on_news(news)
                turn.news.clear()
        await process.wait()
    finally:
        if process.returncode is None:  # timeout or Ctrl-C: stop the CLI and its children
            os.killpg(process.pid, signal.SIGKILL)
            await process.wait()
    if not turn.output and not turn.error:
        turn.error = stderr.read_text()[-2000:] or f"{backend} exited with code {process.returncode}"
    return turn
