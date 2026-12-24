"""Summarize benchmark runs and check that the agents finished the work.

Usage: uv run scripts/report.py results/<run> [results/<run> ...]

Reads the *.log files (one per Pod), saves the agents' answer files next to
them, and prints one row per run. Exits with 1 if any contract is incomplete.
"""

import base64
import json
import math
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABELS = json.loads((ROOT / "labels.json").read_text())
MIB = 1024 * 1024


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def check_answer(doc_id: str, raw: bytes) -> tuple[str | None, int, int, int]:
    """Return (problem, quotes found, quotes given, answers agreeing with CUAD)."""
    try:
        data = json.loads(raw)
    except ValueError as err:
        return f"invalid JSON: {err}", 0, 0, 0
    labels = LABELS[doc_id]
    if not isinstance(data, dict) or set(data) != set(labels):
        return "wrong keys", 0, 0, 0
    if not all(isinstance(v, dict) and {"answer", "quote"} <= set(v) for v in data.values()):
        return "a value is not an answer/quote object", 0, 0, 0
    contract = squash((ROOT / "contracts" / f"{doc_id}.txt").read_text())
    quotes = [str(v["quote"]) for v in data.values() if v["quote"]]
    found = sum(squash(q).strip(' ."\'') in contract for q in quotes)
    agree = sum((data[k]["answer"] is not None) == present for k, present in labels.items())
    return None, found, len(quotes), agree


def read_pod(log: Path) -> dict:
    pod = {"info": {}, "samples": [], "tasks": [], "files": {}, "done": False}
    for line in log.read_text(errors="replace").splitlines():
        kind, _, rest = line.partition(",")
        fields = rest.split(",")
        if kind == "@sample" and len(fields) == 4:
            pod["samples"].append([float(f) for f in fields])
        elif kind == "@task" and len(fields) == 6:
            pod["tasks"].append(dict(zip(
                ("id", "start", "end", "cpu_usec", "code", "retries"),
                [fields[0], *map(float, fields[1:])])))
        elif kind == "@file":
            pod["files"][fields[0]] = base64.b64decode(fields[1])
        elif kind == "@info":
            pod["info"][fields[0]] = ",".join(fields[1:])
        elif kind == "@done":
            pod["done"] = True
    return pod


def suggest(peaks: list[float], loads: list[float]) -> str:
    """Requests from the highest Pod peak plus 20%, and from the average CPU."""
    if not peaks:
        return "-"
    memory = max(32, math.ceil(max(peaks) * 1.2 / 16) * 16)
    cpu = max(10, math.ceil(statistics.fmean(loads) * 1000 / 10) * 10)
    return f"{memory}Mi, {cpu}m"


def expected_contracts(run: Path) -> int:
    """Contracts that all Pods together should process, or 0 if unknown."""
    job = run / "job.yaml"
    if not job.exists():
        return 0
    text = job.read_text()
    pods = re.search(r"completions: (\d+)", text)
    limit = re.search(r'CONTRACT_LIMIT\s+value: "(\d+)"', text)
    if not (pods and limit):
        return 0
    return int(pods[1]) * min(int(limit[1]) or len(LABELS), len(LABELS))


def summarize(run: Path) -> tuple[dict, list[str]]:
    problems = []
    rows = {k: [] for k in ("peak", "mean", "anon", "cpu", "wall", "agree", "load")}
    contracts = complete = errors = retries = quotes_ok = quotes = 0
    agent = version = ""
    logs = sorted(run.glob("*.log"))
    for log in logs:
        pod = read_pod(log)
        agent = pod["info"].get("agent", agent)
        version = pod["info"].get("version", version)
        if not pod["done"]:
            problems.append(f"{log.name}: stopped early (out of memory, evicted, or failed)")
        if not pod["tasks"]:
            continue
        begin, end = pod["tasks"][0]["start"], pod["tasks"][-1]["end"]
        # A killed Pod reaches its peak in the task that never ended.
        busy = [s for s in pod["samples"] if begin <= s[0] and (s[0] <= end or not pod["done"])]
        if busy:
            rows["peak"].append(max(s[2] for s in busy) / MIB)
            rows["mean"].append(statistics.fmean(s[2] for s in busy) / MIB)
            rows["anon"].append(max(s[1] for s in busy) / MIB)
        busy_cpu = sum(t["cpu_usec"] for t in pod["tasks"]) / 1e6
        rows["load"].append(busy_cpu / (end - begin))
        out = run / log.stem
        for task in pod["tasks"]:
            contracts += 1
            retries += int(task["retries"])
            errors += task["code"] != 0
            rows["cpu"].append(task["cpu_usec"] / 1e6)
            rows["wall"].append(task["end"] - task["start"])
            raw = pod["files"].get(task["id"])
            if raw is None:
                problems.append(f"{log.name}: contract {task['id']}: no answer file "
                                f"(exit code {int(task['code'])})")
                continue
            out.mkdir(exist_ok=True)
            (out / f"{task['id']}.json").write_bytes(raw)
            problem, found, given, agree = check_answer(task["id"], raw)
            if problem:
                problems.append(f"{log.name}: contract {task['id']}: {problem}")
                continue
            complete += 1
            quotes_ok, quotes = quotes_ok + found, quotes + given
            rows["agree"].append(agree / len(LABELS[task["id"]]))

    expected = expected_contracts(run)
    if contracts < expected:
        problems.append(f"{expected - contracts} of {expected} contracts were not finished")

    def median(key: str, digits: int) -> str:
        return f"{statistics.median(rows[key]):.{digits}f}" if rows[key] else "-"

    return {
        "Run": run.name,
        "Agent": version or agent,
        "Pods": str(len(logs)),
        "Complete": f"{complete}/{max(contracts, expected)}",
        "Ended with an error": str(errors),
        "Peak MiB": median("peak", 0),
        "Mean MiB": median("mean", 0),
        "Peak anon MiB": median("anon", 0),
        "CPU s/contract": median("cpu", 2),
        "Wall s/contract": median("wall", 1),
        "Suggested request": suggest(rows["peak"], rows["load"]),
        "Retries": str(retries),
        "Quotes found": f"{quotes_ok}/{quotes}",
        "Agrees with CUAD": f"{statistics.fmean(rows['agree']):.0%}" if quotes else "-",
    }, problems


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    results = [summarize(Path(arg)) for arg in sys.argv[1:]]
    header = list(results[0][0])
    print("| " + " | ".join(header) + " |")
    print("| " + " | ".join("---" for _ in header) + " |")
    for row, _ in results:
        print("| " + " | ".join(row.values()) + " |")
    problems = [f"{row['Run']}: {p}" for row, ps in results for p in ps]
    if problems:
        print("\nProblems:\n")
        print("\n".join(f"- {p}" for p in problems))
        sys.exit(1)


if __name__ == "__main__":
    main()
