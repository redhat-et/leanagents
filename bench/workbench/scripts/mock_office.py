"""A fake model server that repeats what a real model did in the office tasks.

It finds the task in the prompt, and the step in the number of earlier answers. Each agent
gets the tool calls of its own recorded run, see replay.py. The agents send these calls to
a real office server.

Usage: python3 scripts/mock_office.py [--port 8080] [--delay 1.2] [--rate 350]
"""

import argparse
import json
import signal
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT.parent / "cuad/scripts"))
import mock_llm
import replay


class Replay:
    def __init__(self, recording: dict) -> None:
        self.steps = recording["steps"]
        self.names = {text: name for name, text in recording["tasks"].items()}

    def decide(self, request: dict) -> list:
        """Return the tool calls of the next step, or none if the task is complete."""
        messages = request["messages"]
        prompt = next((text for m in messages if m["role"] == "user"
                       and replay.MARKER in (text := mock_llm.text_of(m))), None)
        if prompt is None:
            return []
        tools = {t["function"]["name"] for t in request.get("tools") or []}
        agent = "opencode" if "execute" in tools else "tarvik"
        steps = self.steps[agent][self.names[self.find(prompt)]]
        done = sum(m["role"] == "assistant" and bool(m.get("tool_calls")) for m in messages)
        return steps[done] if done < len(steps) else []

    def find(self, prompt: str) -> str:
        # A task can be the beginning of another one, so the longest match is right.
        rest = prompt.split(replay.MARKER, 1)[1].strip()
        return max((t for t in self.names if rest.startswith(t)), key=len, default=rest)


def make_server(port: int, recording: dict, delay: float, rate: float) -> mock_llm.Server:
    office = Replay(recording)

    class Handler(mock_llm.Handler):
        def choose(self, request: dict) -> tuple[str | None, list]:
            calls = office.decide(request)
            return (None, calls) if calls else ("DONE", [])

    Handler.delay, Handler.rate = delay, rate
    return mock_llm.Server(("", port), Handler)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--delay", type=float, default=1.2, help="seconds before each answer")
    parser.add_argument("--rate", type=float, default=350.0, help="output tokens per second")
    parser.add_argument("--https", nargs=2, metavar=("CERT", "KEY"), help="files for HTTPS")
    args = parser.parse_args()
    # As process 1 in a container, Python ignores SIGTERM without a handler.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    recording = json.loads(replay.FILE.read_text())
    server = make_server(args.port, recording, args.delay, args.rate)
    if args.https:
        server.use_https(*args.https)
    server.serve_forever()


if __name__ == "__main__":
    main()
