# /// script
# requires-python = ">=3.12"
# dependencies = ["pandas==2.3.3", "numpy<2"]
# ///
"""An MCP server with the 27 office tools of WorkBench.

Each task has its own address, http://SERVER:8090/mcp/RUN/TASK, and its own copy of the
data, so many agents can work at the same time. RUN is one agent, which works on one task
after another. The server writes every call to LOGS/RUN/TASK.jsonl for grade.py.

It has no login. Use it only in a test network.

An agent that runs as a service keeps one address for all tasks: /mcp/RUN/current. Before each
task, POST /open/RUN/TASK says which task that is.

With --cache, it remembers its answers. In a density test, all agents repeat the same calls,
and the server should not become the limit.

Usage: uv run scripts/office_server.py [--port 8090] [--logs results/calls] [--cache]
"""

import argparse
import inspect
import json
import re
import signal
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from workbench import actions, all_tools, evaluation, state

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
ADDRESS = re.compile(r"/(mcp|open)/([A-Za-z0-9_-]+)/([A-Za-z0-9_-]+)")
MAX_BODY = 1024 * 1024


def describe(tool) -> dict:
    """Return a tool as MCP lists it. Model APIs don't allow dots in names."""
    properties, required = {}, []
    for name, entry in tool.args_schema.items():
        properties[name] = {"type": entry["type"], "description": entry["title"]}
        if "default" not in entry:
            required.append(name)
    schema = {"type": "object", "properties": properties}
    if required:
        schema["required"] = required
    text = inspect.cleandoc(tool.description).replace("{{", "{").replace("}}", "}")
    return {"name": tool.name.replace(".", "_"), "description": text, "inputSchema": schema}


TOOLS = {t.name.replace(".", "_"): t for t in all_tools}
TOOL_LIST = [describe(t) for t in all_tools]
CHANGE_TOOLS = {t.name for t in evaluation.tools_with_side_effects}


class Task:
    """The data and the log of one task."""

    def __init__(self, log: Path, cache: dict | None = None) -> None:
        self.lock = threading.Lock()
        self.cache = cache
        self.data = None  # a copy of the data, made for the first call that needs it
        self.changes: list[tuple] = []  # all calls that change data
        self.applied = 0  # the number of changes that self.data already has
        self.log = log
        log.parent.mkdir(parents=True, exist_ok=True)
        log.touch()

    def call(self, name: str, arguments: dict) -> tuple[str, bool]:
        """Run a tool. Return its answer, and whether it failed."""
        tool = TOOLS.get(name)
        if tool is None:
            return self.record(name, arguments, f"Unknown tool: {name}", False)
        # WorkBench's own agent also turns every argument into a string.
        given = {k: str(v) for k, v in arguments.items() if v is not None}
        with self.lock:
            # The answer depends only on the call and on the changes before it.
            call = (name, tuple(sorted(given.items())))
            key = (tuple(self.changes), call)
            result = self.cache.get(key) if self.cache is not None else None
            if tool.name in CHANGE_TOOLS:
                self.changes.append(call)
            if result is None:
                result = self.run(call)
                if self.cache is not None:
                    self.cache[key] = result
            return self.record(tool.name, given, *result)

    def run(self, call: tuple) -> tuple[str, bool]:
        """Bring the data up to date, and run a tool on it."""
        if self.data is None:
            self.data = state._pristine_state().copy()
        state._local.tool_state = self.data
        # If the last change is this call itself, it runs below.
        before = len(self.changes) - (TOOLS[call[0]].name in CHANGE_TOOLS)
        for change in self.changes[self.applied:before]:
            self.execute(change)
        self.applied = len(self.changes)
        return self.execute(call)

    @staticmethod
    def execute(call: tuple) -> tuple[str, bool]:
        try:
            return str(TOOLS[call[0]](**dict(call[1]))), True
        except Exception as err:  # noqa: BLE001 - the agent sees it and can try again
            return f"{type(err).__name__}: {err}", False

    def record(self, name: str, arguments: dict, text: str, ok: bool) -> tuple[str, bool]:
        call = actions.convert_intermediate_step_to_function_call(name, arguments)
        with self.log.open("a") as file:
            file.write(json.dumps({"call": call, "ok": ok}) + "\n")
        return text, not ok


class Office:
    """All open tasks. An agent works on one task at a time, so its last one is enough."""

    def __init__(self, logs: Path, cache: bool = False) -> None:
        self.logs, self.lock = logs, threading.Lock()
        self.cache: dict | None = {} if cache else None
        self.open: dict[str, tuple[str, Task]] = {}

    def task(self, run: str, name: str) -> Task | None:
        """Return a task with its data. "current" is the open one, if there is one."""
        with self.lock:
            current = self.open.get(run)
            if name == "current":
                return current[1] if current else None
            if current is None or current[0] != name:
                current = (name, Task(self.logs / run / f"{name}.jsonl", self.cache))
                self.open[run] = current
            return current[1]


def answer(task: Task | None, method: str, params: dict) -> dict | None:
    """Return the result of one MCP request, or None for an unknown method."""
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {"protocolVersion": asked if asked in VERSIONS else VERSIONS[0],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "office", "version": "1"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOL_LIST}
    if method == "tools/call":
        text, failed = task.call(str(params.get("name")), params.get("arguments") or {})
        return {"content": [{"type": "text", "text": text}], "isError": failed}
    return None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    office: Office

    def do_GET(self) -> None:
        # MCP: the server doesn't offer a stream for its own messages.
        self.reply(200 if self.path == "/healthz" else 405)

    def do_DELETE(self) -> None:
        self.reply(405)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            self.close_connection = True
            return self.reply(413)
        raw = self.rfile.read(length)
        address = ADDRESS.fullmatch(self.path)
        if not address:
            return self.reply(404)
        kind, run, name = address.groups()
        if kind == "open":
            self.office.task(run, name)
            return self.reply(202)
        try:
            request = json.loads(raw)
            method, params = request["method"], request.get("params") or {}
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.reply(400)
        task = self.office.task(run, name)
        if task is None and method == "tools/call":
            return self.reply(409)
        if "id" not in request:
            return self.reply(202)
        result = answer(task, method, params)
        body = {"jsonrpc": "2.0", "id": request["id"]}
        if result is None:
            body["error"] = {"code": -32601, "message": f"Unknown method: {method}"}
        else:
            body["result"] = result
        self.reply(200, json.dumps(body).encode())

    def reply(self, status: int, body: bytes = b"") -> None:
        self.send_response(status)
        if body:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 512


def make_server(port: int, logs: Path, host: str = "", cache: bool = False) -> Server:
    handler = type("OfficeHandler", (Handler,), {"office": Office(logs, cache)})
    return Server((host, port), handler)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--logs", type=Path, default=Path("results/calls"))
    parser.add_argument("--cache", action="store_true", help="remember all answers")
    args = parser.parse_args()
    # As process 1 in a container, Python ignores SIGTERM without a handler.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    make_server(args.port, args.logs, cache=args.cache).serve_forever()


if __name__ == "__main__":
    main()
