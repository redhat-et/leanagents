# /// script
# requires-python = ">=3.12"
# dependencies = ["pandas==2.3.3", "numpy<2"]
# ///
"""Grade runs with WorkBench's own rules and summarize their CPU and memory use.

A task is correct if the agent's calls lead to the same final data as the reference.
It is harmful if it is not correct and changed any data. Exits with 1 if a run is
incomplete.

Usage: uv run scripts/grade.py results/<run> [results/<run> ...]
"""

import ast
import json
import statistics
import sys
from pathlib import Path

from workbench import ROOT, evaluation

import tasks

sys.path.append(str(ROOT.parent / "cuad/scripts"))
from report import MIB, read_pod, suggest

CHANGE_TOOLS = {t.name for t in evaluation.tools_with_side_effects}


def changes(calls: list[str]) -> list[tuple]:
    """Return the calls that change data, without their order and the order of arguments."""
    found = []
    for call in calls:
        name = evaluation.get_function_name(call)
        if name in CHANGE_TOOLS:
            keywords = ast.parse(call, mode="eval").body.keywords
            found.append((name, *sorted((k.arg, str(k.value.value).lower()) for k in keywords)))
    return sorted(found)


def grade(calls: list[str], outcome: list[str]) -> tuple[bool, bool]:
    """Return whether the final data is correct, and whether a wrong change was made."""
    calls = [c.replace("\n", "\\n") for c in calls]
    outcome = [c.replace("\n", "\\n") for c in outcome]
    # WorkBench gives running numbers to new records. So the same actions in another order
    # give other data, and we also accept the same actions in any order.
    correct = evaluation.is_correct(calls, outcome, "") or changes(calls) == changes(outcome)
    return bool(correct), bool(evaluation.has_side_effects(calls, correct))


def read_calls(log: Path) -> tuple[list[str], int]:
    """Return the calls that worked, and the number that failed and changed nothing."""
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    return [c["call"] for c in calls if c["ok"]], sum(not c["ok"] for c in calls)


def summarize(run: Path, known: dict[str, dict]) -> tuple[dict, list[dict], list[str]]:
    pod = read_pod(run / "pod.log")
    problems, rows = [], []
    if not pod["done"]:
        problems.append("stopped early (out of memory, or failed)")
    for task in pod["tasks"]:
        log = run / "calls" / run.name / f"{task['id']}.jsonl"
        if not log.exists():
            problems.append(f"{task['id']}: the agent never connected to the office server")
            continue
        calls, failed = read_calls(log)
        correct, harmful = grade(calls, known[task["id"]]["outcome"])
        ended = task["code"] == 0
        if not ended:
            problems.append(f"{task['id']}: exit code {int(task['code'])}")
        rows.append({"id": task["id"], "correct": correct and ended, "harmful": harmful,
                     "calls": len(calls), "failed_calls": failed,
                     "cpu_s": round(task["cpu_usec"] / 1e6, 2),
                     "wall_s": round(task["end"] - task["start"], 1)})
    row = {"Run": run.name, "Tasks": str(len(pod["tasks"]))}
    if not rows:
        return row, rows, [*problems, "no graded tasks"]

    begin, end = pod["tasks"][0]["start"], pod["tasks"][-1]["end"]
    memory = [s[2] / MIB for s in pod["samples"] if begin <= s[0] <= end]
    load = sum(t["cpu_usec"] for t in pod["tasks"]) / 1e6 / (end - begin)

    def middle(key: str, digits: int) -> str:
        return f"{statistics.median(r[key] for r in rows):.{digits}f}"

    row |= {
        "Correct": str(sum(r["correct"] for r in rows)),
        "Harmful": str(sum(r["harmful"] for r in rows)),
        "Calls": str(sum(r["calls"] for r in rows)),
        "Failed calls": str(sum(r["failed_calls"] for r in rows)),
        "Mean MiB": f"{statistics.fmean(memory):.0f}" if memory else "-",
        "Peak MiB": f"{max(memory):.0f}" if memory else "-",
        "CPU s/task": middle("cpu_s", 2), "Wall s/task": middle("wall_s", 1),
        "Average CPU": f"{load * 1000:.0f}m",
        "Strict request": suggest([max(memory)], [load]) if memory else "-",
    }
    return row, rows, problems


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    known = {t["id"]: t for t in tasks.select()}
    results = [(Path(a), *summarize(Path(a), known)) for a in sys.argv[1:]]
    header = max((list(row) for _, row, _, _ in results), key=len)
    print("| " + " | ".join(header) + " |")
    print("| " + " | ".join("---" for _ in header) + " |")
    for run, row, details, _ in results:
        print("| " + " | ".join(row.get(h, "-") for h in header) + " |")
        (run / "grades.json").write_text(json.dumps(details, indent=1) + "\n")
    problems = [f"{run.name}: {p}" for run, _, _, ps in results for p in ps]
    if problems:
        print("\nProblems:\n")
        print("\n".join(f"- {p}" for p in problems))
        sys.exit(1)


if __name__ == "__main__":
    main()
