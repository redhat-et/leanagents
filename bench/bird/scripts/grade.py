# /// script
# requires-python = ">=3.14"
# ///
"""Grade runs with BIRD's rule and summarize their CPU and memory use.

An answer is correct if the agent's query returns the same set of rows as the reference.
The order of the rows doesn't matter, the order of the columns does. This is BIRD's
"execution accuracy" (EX). Exits with 1 if a run is incomplete.

Usage: uv run scripts/grade.py results/<run> [results/<run> ...]
"""

import json
import sqlite3
import statistics
import sys
import time
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import tasks

ROOT = tasks.ROOT
sys.path.append(str(ROOT.parent / "cuad/scripts"))
from report import MIB, read_pod, suggest

TIMEOUT = 60
# The agents' images have 3.54 and 3.55. SQLite 3.47 needs minutes for some of their queries.
OLDEST_SQLITE = (3, 54)


def check_sqlite(version: tuple[int, ...]) -> None:
    if version < OLDEST_SQLITE:
        sys.exit(f"Python's SQLite is too old to grade: {version}, needs {OLDEST_SQLITE}")


def rows(db: Path, sql: str, timeout: float) -> Iterator[tuple]:
    """Run one query that can only read this database, and stop it after the timeout."""
    con = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True)
    try:
        con.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
        con.text_factory = lambda raw: raw.decode(errors="replace")
        end = time.monotonic() + timeout
        con.set_progress_handler(lambda: time.monotonic() > end, 10_000)
        yield from con.execute(sql)
    finally:
        con.close()


def grade(db: Path, answer: str | None, reference: str,
          timeout: float = TIMEOUT) -> tuple[bool, str]:
    """Return whether the answer is correct, and the reason if it isn't."""
    expected = set(rows(db, reference, TIMEOUT))
    if not answer or not answer.strip():
        return False, "no answer"
    try:
        found = set()
        for row in rows(db, answer, timeout):
            # Stop here, because a wrong query can return millions of rows.
            if row not in expected:
                return False, "other rows"
            found.add(row)
    except (sqlite3.Error, sqlite3.Warning, ValueError) as err:
        return False, f"error: {err}"
    return (True, "") if found == expected else (False, "other rows")


def grade_task(run: Path, question: dict) -> tuple[bool, str]:
    path = run / "logs" / f"{tasks.task_id(question)}.sql"
    answer = path.read_text(errors="replace") if path.exists() else None
    return grade(ROOT / "data/db" / f"{question['db_id']}.sqlite", answer, question["SQL"])


def summarize(run: Path, known: dict[str, dict],
              pool: ProcessPoolExecutor) -> tuple[dict, list[dict], list[str]]:
    pod = read_pod(run / "pod.log")
    problems = [] if pod["done"] else ["stopped early (out of memory, or failed)"]
    row = {"Run": run.name, "Tasks": str(len(pod["tasks"]))}
    if not pod["tasks"]:
        return row, [], [*problems, "no graded tasks"]

    grades = [pool.submit(grade_task, run, known[t["id"]]) for t in pod["tasks"]]
    details = []
    for task, result in zip(pod["tasks"], grades):
        correct, reason = result.result()
        ended = task["code"] == 0
        if not ended:
            problems.append(f"{task['id']}: exit code {int(task['code'])}")
        details.append({"id": task["id"], "db": known[task["id"]]["db_id"],
                        "correct": correct and ended, "reason": reason,
                        "cpu_s": round(task["cpu_usec"] / 1e6, 2),
                        "wall_s": round(task["end"] - task["start"], 1)})

    begin, end = pod["tasks"][0]["start"], pod["tasks"][-1]["end"]
    samples = [s for s in pod["samples"] if begin <= s[0] <= end]
    programs = [s[1] / MIB for s in samples]
    memory = [s[2] / MIB for s in samples]
    load = sum(t["cpu_usec"] for t in pod["tasks"]) / 1e6 / (end - begin)

    def middle(key: str, digits: int) -> str:
        return f"{statistics.median(d[key] for d in details):.{digits}f}"

    row |= {
        "Correct": str(sum(d["correct"] for d in details)),
        "No answer": str(sum(d["reason"] == "no answer" for d in details)),
        "Mean MiB": f"{statistics.fmean(memory):.0f}" if memory else "-",
        "Peak MiB": f"{max(memory):.0f}" if memory else "-",
        # Without the cached pages of the database files, which Linux can drop at any time.
        "Mean MiB, programs": f"{statistics.fmean(programs):.0f}" if memory else "-",
        "Peak MiB, programs": f"{max(programs):.0f}" if memory else "-",
        "CPU s/task": middle("cpu_s", 2), "Wall s/task": middle("wall_s", 1),
        "Average CPU": f"{load * 1000:.0f}m",
        "Strict request": suggest([max(memory)], [load]) if memory else "-",
    }
    return row, details, problems


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    check_sqlite(sqlite3.sqlite_version_info)
    known = {tasks.task_id(q): q for q in tasks.load()}
    with ProcessPoolExecutor() as pool:
        results = [(Path(a), *summarize(Path(a), known, pool)) for a in sys.argv[1:]]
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
