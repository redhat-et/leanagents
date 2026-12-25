"""Compare the agents' answers with the passages that people marked in CUAD.

Usage: uv run scripts/quality.py results/<run> [results/<run> ...]

Prints one row per run, then how often the runs agree with each other. Only
valid answer files count, so check with report.py that the runs are complete.
"""

import collections
import itertools
import json
import re
import statistics
import sys
from pathlib import Path
from typing import NamedTuple

import report

# CUAD marks each name or date alone. The agents quote the sentence around it,
# so comparing the words would say nothing.
NO_QUOTE_CHECK = {"parties", "agreement_date"}
MIN_OVERLAP = 0.5  # the threshold of the CUAD paper


class Score(NamedTuple):
    labeled: int   # questions where CUAD has a clause
    found: int     # ... and the agent gave an answer
    quotable: int  # the same without NO_QUOTE_CHECK
    matching: int  # ... and the quote matches a marked passage
    unlabeled: int          # questions where CUAD marks nothing
    unlabeled_answers: int  # ... and the agent gave an answer, often "no such clause"


def words(text: str) -> set[str]:
    return set(re.sub(r"[^\w\s]", "", text.lower()).split())


def quote_matches(quote: str | None, passages: list[str]) -> bool:
    """Shared words divided by all words (Jaccard), for the best passage."""
    mine = words(str(quote or ""))
    return any(len(mine & words(p)) >= MIN_OVERLAP * len(mine | words(p)) for p in passages)


def score(pairs: list[tuple[dict, dict]]) -> Score:
    """Score (labels, answers) pairs, one for each contract an agent read."""
    counts = collections.Counter()
    for labels, answers in pairs:
        for key, passages in labels.items():
            answered = answers[key]["answer"] is not None
            if not passages:
                counts["unlabeled"] += 1
                counts["unlabeled_answers"] += answered
                continue
            counts["labeled"] += 1
            counts["found"] += answered
            if key not in NO_QUOTE_CHECK:
                counts["quotable"] += 1
                counts["matching"] += quote_matches(answers[key]["quote"], passages)
    return Score(*(counts[field] for field in Score._fields))


def agreement(mine: dict, other: dict | None = None) -> float | None:
    """Share of questions where two agents both found something, or both didn't.

    Compares every pair of agents that read the same contract: within one run,
    or between two runs. Returns None if there is no pair.
    """
    same = []
    for doc_id, answers in mine.items():
        if other is None:
            pairs = itertools.combinations(answers, 2)
        else:
            pairs = itertools.product(answers, other.get(doc_id, []))
        same += [(a[k]["answer"] is None) == (b[k]["answer"] is None)
                 for a, b in pairs for k in a]
    return statistics.fmean(same) if same else None


def load(run: Path) -> dict[str, list[dict]]:
    """Valid answers of all agents in a run, by contract."""
    answers = collections.defaultdict(list)
    for log in sorted(run.glob("*.log")):
        for doc_id, raw in report.read_pod(log)["files"].items():
            if report.check_answer(doc_id, raw)[0] is None:
                answers[doc_id].append(json.loads(raw))
    return answers


def percent(part: float | None, whole: float = 1) -> str:
    return "-" if part is None or not whole else f"{part / whole:.1%}"


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    runs = {Path(arg).name: load(Path(arg)) for arg in sys.argv[1:]}
    print("| Run | Valid answers | Labeled clauses found | Quotes that match | "
          "Answers where CUAD marks nothing | Agents of this run agree whether there is a clause |\n"
          "| --- | --- | --- | --- | --- | --- |")
    for name, answers in runs.items():
        got = score([(report.LABELS[i], a) for i, given in answers.items() for a in given])
        print(f"| {name} | {sum(map(len, answers.values()))} "
              f"| {percent(got.found, got.labeled)} ({got.found}/{got.labeled}) "
              f"| {percent(got.matching, got.quotable)} ({got.matching}/{got.quotable}) "
              f"| {percent(got.unlabeled_answers, got.unlabeled)} "
              f"({got.unlabeled_answers}/{got.unlabeled}) "
              f"| {percent(agreement(answers))} |")
    if len(runs) > 1:
        print("\n| Run | Other run | Agree whether there is a clause |\n| --- | --- | --- |")
        for (a, mine), (b, other) in itertools.combinations(runs.items(), 2):
            print(f"| {a} | {b} | {percent(agreement(mine, other))} |")


if __name__ == "__main__":
    main()
