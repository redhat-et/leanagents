# /// script
# requires-python = ">=3.12"
# dependencies = ["pandas==2.3.3", "numpy<2"]
# ///
"""Choose the tasks and write one prompt file for each.

The rule was fixed before the first run: every tenth task of each file, 69 of 690.
WorkBench writes ten tasks from each template, so this takes every template once.

Usage: uv run scripts/tasks.py [FOLDER]     (default: tasks/)
"""

import ast
import csv
import sys
from pathlib import Path

from workbench import NOW, ROOT, UPSTREAM

STEP = 10
FILES = {
    "analytics": "analytics", "calendar": "calendar", "email": "email",
    "crm": "customer_relationship_manager", "projects": "project_management",
    "multi": "multi_domain",
}


def select() -> list[dict]:
    chosen = []
    for domain, name in FILES.items():
        path = UPSTREAM / f"data/processed/tasks_and_outcomes/{name}_tasks_and_outcomes.csv"
        with path.open(newline="") as file:
            for number, row in enumerate(csv.DictReader(file)):
                if number % STEP == 0:
                    chosen.append({
                        "id": f"{domain}-{number:03d}", "domain": domain, "task": row["task"],
                        "template": row["base_template"],
                        "outcome": ast.literal_eval(row["outcome"])})
    return chosen


def prompt(task: dict) -> str:
    text = (ROOT / "prompt.md").read_text()
    return (text.replace("@DAY@", NOW.strftime("%A")).replace("@DATE@", str(NOW.date()))
            .replace("@TIME@", str(NOW.time())).replace("@TASK@", task["task"]))


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "tasks"
    folder.mkdir(exist_ok=True)
    chosen = select()
    for task in chosen:
        (folder / f"{task['id']}.txt").write_text(prompt(task))
    print(f"{len(chosen)} tasks in {folder}")


if __name__ == "__main__":
    main()
