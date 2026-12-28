"""A fake OpenAI-compatible model server that plays the contract task.

It reads the contract with the agent's own tools, writes an answer file, and
says DONE. Use it to test the setup without a model, and to run many agents
without the model server becoming the bottleneck.

With --spike-rate, it also makes some agents run a command that needs a lot of
memory for a moment, as real models do now and then.

Usage: python3 mock_llm.py [--port 8080] [--delay 2.0] [--rate 50] [--spike-rate 0.1]
"""

import argparse
import json
import random
import re
import signal
import ssl
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEYS = [
    "parties", "agreement_date", "expiration_date", "renewal_term", "renewal_notice",
    "governing_law", "termination_for_convenience", "assignment", "liability_cap",
    "audit_rights",
]
ANSWER = json.dumps(
    {k: {"answer": "Example answer from the mock model. " * 3, "quote": None} for k in KEYS},
    indent=2,
)
# Needs 76 MiB for about a second, like the largest spike seen with a real model.
# It uses only head and tail, and sizes in bytes, so that it needs the same
# memory in every image. A wide grep does not: some versions reject the pattern.
SPIKE_BYTES = 76 * 1024 * 1024
SPIKE = f"(head -c {SPIKE_BYTES} /dev/zero; sleep 1) | tail -c {SPIKE_BYTES} >/dev/null"
NEXT_OFFSET = re.compile(r"offset\W{1,3}(\d+)")


def text_of(message: dict) -> str:
    content = message.get("content") or ""
    if isinstance(content, list):
        return "".join(part.get("text", "") for part in content)
    return content


def find_tool(tools: list, *names: str) -> tuple[str, str] | None:
    """Return the name and the path parameter of the first matching tool."""
    for tool in tools:
        fn = tool["function"]
        if fn["name"] in names:
            props = fn["parameters"].get("properties", {})
            path = next(p for p in props if p.lower().replace("_", "") in ("path", "filepath"))
            return fn["name"], path
    return None


def spike_call(tools: list) -> tuple[str, dict] | None:
    """Return the call that causes a memory spike, or None without a shell tool."""
    for tool in tools:
        fn = tool["function"]
        if fn["name"] in ("exec", "bash", "shell"):
            args = {"command": SPIKE}
            if "description" in fn["parameters"].get("properties", {}):
                args["description"] = "Use memory for a moment"
            return fn["name"], args
    return None


def decide(request: dict, spike: bool = False) -> tuple[str | None, tuple[str, dict] | None]:
    """Choose the next step from the conversation so far: a text or a tool call.

    With spike, the agent runs the memory spike once, after it read the contract.
    """
    messages, tools = request["messages"], request.get("tools") or []
    read = find_tool(tools, "read_file", "read")
    write = find_tool(tools, "write_file", "write")
    prompt = next((text_of(m) for m in messages
                   if m["role"] == "user" and "/contracts/" in text_of(m)), "")
    paths = re.findall(r"/\S+/(?:contracts/\w+\.txt|out/\w+\.json)", prompt)
    if not (read and write and len(paths) >= 2):
        return "Contract register", None  # for example, a request for a title

    results = [text_of(m) for m in messages if m["role"] == "tool"]
    calls = [c["function"]["name"] for m in messages for c in m.get("tool_calls") or []]
    if write[0] in calls:
        return "DONE", None
    if not results:
        return None, (read[0], {read[1]: paths[0]})
    more = NEXT_OFFSET.search(results[-1][-300:])
    if more:
        return None, (read[0], {read[1]: paths[0], "offset": int(more[1])})
    shell = spike_call(tools) if spike else None
    if shell and shell[0] not in calls:
        return None, shell
    return None, (write[0], {write[1]: paths[1], "content": ANSWER})


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    delay, rate, spike_rate = 0.0, 0.0, 0.0

    def do_GET(self) -> None:
        self.reply(200, "application/json", b'{"object":"list","data":[]}')

    def do_POST(self) -> None:
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        request = json.loads(raw)
        text, calls = self.choose(request)
        output = text or "".join(json.dumps(arguments) for _, arguments in calls)
        tokens = max(1, len(output) // 4)
        usage = {"prompt_tokens": len(raw) // 4, "completion_tokens": tokens,
                 "total_tokens": len(raw) // 4 + tokens}
        print(json.dumps({
            "agent": self.headers.get("User-Agent", "")[:40], "prompt_tokens": len(raw) // 4,
            "tools": len(request.get("tools") or []), "messages": len(request["messages"]),
            "step": calls[0][0] if calls else "text",
        }), flush=True)

        time.sleep(self.delay + (tokens / self.rate if self.rate else 0))
        self.answer(request, text, calls, usage)

    def choose(self, request: dict) -> tuple[str | None, list]:
        """Return a text, or tool calls with their arguments."""
        text, call = decide(request, random.random() < self.spike_rate)
        return text, [call] if call else []

    def answer(self, request: dict, text: str | None, calls: list, usage: dict) -> None:
        """Send a text or tool calls, as a stream if the agent asks for one."""
        message: dict = {"role": "assistant"}
        if calls:
            message["tool_calls"] = [{
                "index": number, "id": f"call_{uuid.uuid4().hex[:12]}", "type": "function",
                "function": {"name": name, "arguments": json.dumps(arguments)},
            } for number, (name, arguments) in enumerate(calls)]
        else:
            message["content"] = text
        finish = "tool_calls" if calls else "stop"
        base = {"id": "mock", "created": int(time.time()), "model": request.get("model", "")}

        if not request.get("stream"):
            body = base | {"object": "chat.completion", "usage": usage, "choices": [
                {"index": 0, "message": message, "finish_reason": finish}]}
            self.reply(200, "application/json", json.dumps(body).encode())
            return
        base["object"] = "chat.completion.chunk"
        chunks = [
            base | {"choices": [{"index": 0, "delta": message, "finish_reason": None}]},
            base | {"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]},
            base | {"choices": [], "usage": usage},
        ]
        stream = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
        self.reply(200, "text/event-stream", stream.encode())

    def reply(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 512

    def use_https(self, cert: str, key: str) -> None:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        # Without this, one slow client would block all others: only one thread accepts them.
        self.socket = context.wrap_socket(self.socket, server_side=True,
                                          do_handshake_on_connect=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--delay", type=float, default=2.0, help="seconds before each answer")
    parser.add_argument("--rate", type=float, default=50.0, help="output tokens per second")
    parser.add_argument("--spike-rate", type=float, default=0.0,
                        help="share of contracts with a memory spike, from 0 to 1")
    parser.add_argument("--https", nargs=2, metavar=("CERT", "KEY"), help="files for HTTPS")
    args = parser.parse_args()
    Handler.delay, Handler.rate, Handler.spike_rate = args.delay, args.rate, args.spike_rate
    # As process 1 in a container, Python ignores SIGTERM without a handler.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    server = Server(("", args.port), Handler)
    if args.https:
        server.use_https(*args.https)
    server.serve_forever()


if __name__ == "__main__":
    main()
