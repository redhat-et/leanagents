# /// script
# requires-python = ">=3.12"
# ///
"""Choose the questions and write one prompt file for each.

The rule was fixed before the first run: every seventh question, 72 of 500. The questions
are sorted by database, so each database gets its share.

Usage: uv run scripts/tasks.py [FOLDER]     (default: tasks/)
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STEP = 7


def load() -> list[dict]:
    return [json.loads(line) for line in (ROOT / "data/questions.jsonl").open()]


def select(questions: list[dict]) -> list[dict]:
    return [q for q in questions if q["question_id"] % STEP == 0]


def task_id(question: dict) -> str:
    return f"{question['question_id']:03d}"


def prompt(question: dict) -> str:
    hint = f"Hint: {question['evidence']}\n" if question["evidence"].strip() else ""
    return ((ROOT / "prompt.md").read_text().replace("@DB@", question["db_id"])
            .replace("@EVIDENCE@\n", hint + "\n").replace("@QUESTION@", question["question"]))


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "tasks"
    folder.mkdir(exist_ok=True)
    chosen = select(load())
    for question in chosen:
        (folder / f"{task_id(question)}.txt").write_text(prompt(question))
    print(f"{len(chosen)} tasks in {folder}")


if __name__ == "__main__":
    main()
