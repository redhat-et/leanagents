"""Record what the agents did with a real model, so that mock_office.py can repeat it.

Usage: uv run scripts/replay.py record results/<Tarvik run> results/<OpenCode run>
       uv run scripts/replay.py check FOLDER      (the calls that the office server logged)

"record" writes replay.json. Both agents repeat their own steps, because they use tools in
different ways. "check" compares the calls in a density test with the recorded ones.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "replay.json"
MARKER = "Complete this task with the office tools:"  # from prompt.md
COLOR = re.compile(r"\x1b\[[0-9;]*m")
REQUEST = {"tarvik": re.compile(r"LLM response received"), "opencode": re.compile(r"^> build")}
CALL = {"tarvik": re.compile(r"→ (office_\w+) (?=\{)"), "opencode": re.compile(r"⚙ (\w+) (?=\{)")}


def read_steps(agent: str, log: str) -> list[list]:
    """Return the tool calls after each answer of the model. The last answer is a text."""
    steps: list[list] = []
    for line in COLOR.sub("", log).split("\n"):
        if REQUEST[agent].search(line):
            steps.append([])
            continue
        position = 0
        while match := CALL[agent].search(line, position):
            arguments, position = json.JSONDecoder().raw_decode(line, match.end())
            steps[-1].append([match[1], arguments])
    if not steps or steps.pop() or not all(steps):
        raise ValueError("the log doesn't show the calls of every answer")
    return steps


def digest(calls: list[str]) -> str:
    """Return a short name for a set of calls, in any order."""
    return hashlib.sha256("\n".join(sorted(calls)).encode()).hexdigest()[:16]


def logged(path: Path) -> list[str]:
    return [json.loads(line)["call"] for line in path.read_text().splitlines()]


def task_text(prompt: str) -> str:
    return prompt.split(MARKER, 1)[1].split("If a tool returns a file name")[0].strip()


def record(runs: dict[str, Path]) -> dict:
    recording: dict = {"tasks": {}, "steps": {}, "calls": {}}
    for path in sorted((ROOT / "tasks").glob("*.txt")):
        recording["tasks"][path.stem] = task_text(path.read_text())
    for agent, run in runs.items():
        steps, calls = {}, {}
        for name in recording["tasks"]:
            try:
                steps[name] = read_steps(agent, (run / "logs" / f"{name}.err").read_text())
            except ValueError as err:
                sys.exit(f"{run.name}, {name}: {err}")
            calls[name] = digest(logged(run / "calls" / run.name / f"{name}.jsonl"))
        recording["steps"][agent], recording["calls"][agent] = steps, calls
    return recording


def check(folder: Path, recording: dict) -> tuple[int, list[str]]:
    """Return the number of tasks, and those with other calls than in the recording."""
    count, wrong = 0, []
    for path in sorted(folder.glob("*/*.jsonl")):
        count += 1
        agent = path.parent.name.split("-")[0]
        if digest(logged(path)) != recording["calls"][agent][path.stem]:
            wrong.append(f"{path.parent.name}/{path.stem}")
    return count, wrong


def main() -> None:
    match sys.argv[1:]:
        case ["record", tarvik, opencode]:
            recording = record({"tarvik": Path(tarvik), "opencode": Path(opencode)})
            FILE.write_text(json.dumps(recording, indent=1, ensure_ascii=False) + "\n")
            for agent, tasks in recording["steps"].items():
                print(f"{agent}: {len(tasks)} tasks, {sum(map(len, tasks.values()))} steps")
        case ["check", folder]:
            count, wrong = check(Path(folder), json.loads(FILE.read_text()))
            print(f"{count} tasks, {len(wrong)} with other calls than in the recording")
            print("\n".join(f"- {name}" for name in wrong[:20]))
            sys.exit(bool(wrong) or not count)
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
