"""Check whether one server had room for all agents of a run.

Usage: python3 density.py [--spikes RUN SHARE] results/<run with one agent> results/<run> [...]

Works for contracts and for the office tasks of ../workbench (WORK=office). For office tasks,
also compare the calls that the office server logged, with replay.py check.

For runs with forced memory spikes, RUN is one agent alone with a spike in every
contract, and SHARE is the part of contracts with a spike, for example 0.125.

Applies the rule in docs/podman-density-plan.md. Exits with 1 if a run fails.
"""

import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

from report import check_answer, read_pod

MAX_MEDIAN, MAX_P95, MIN_AVAILABLE = 1.10, 1.25, 0.10


def window(pods: list[dict]) -> tuple[float, float] | None:
    """Return the time in which all agents work on contracts."""
    if not all(p["tasks"] for p in pods):
        return None
    begin = max(p["tasks"][0]["start"] for p in pods)
    end = min(p["tasks"][-1]["end"] for p in pods)
    return (begin, end) if begin < end else None


def slowdowns(pods: list[dict], alone: dict[str, float], period: tuple[float, float]) -> list[float]:
    """Compare each contract inside the period with the same contract alone."""
    tasks = [t for p in pods for t in p["tasks"]
             if period[0] <= t["start"] and t["end"] <= period[1]]
    if missing := sorted({t["id"] for t in tasks} - alone.keys()):
        sys.exit(f"the run with one agent doesn't have these tasks: {', '.join(missing)}")
    return [(t["end"] - t["start"]) / alone[t["id"]] for t in tasks]


def expected(alone: dict[str, float], spiked: dict[str, float], share: float) -> tuple[float, float]:
    """Return the median and 95th percentile that an empty server shows with spikes.

    A spike adds a request to the model, so its contract takes longer on any server.
    """
    mix = sorted([(1.0, (1 - share) / len(alone)) for _ in alone]
                 + [(spiked[k] / alone[k], share / len(alone)) for k in alone])

    def quantile(q: float) -> float:
        total = 0.0
        for ratio, weight in mix:
            total += weight
            if total >= q - 1e-9:
                return ratio
        return mix[-1][0]

    return quantile(0.5), quantile(0.95)


def evaluate(pods: list[dict], alone: dict[str, float], host: list[dict],
             invalid: int, normal: tuple[float, float] = (1.0, 1.0)) -> tuple[dict, list[str]]:
    """Return the measured values and the reasons why the run fails."""
    result, failures = {"agents": len(pods)}, []
    stopped = sum(not p["done"] for p in pods)
    if stopped:
        failures.append(f"{stopped} agents stopped early")
    if invalid:
        failures.append(f"{invalid} contracts without a valid answer")

    period = window(pods)
    if period is None:
        return result, failures + ["the agents never worked all at the same time"]
    result["minutes"] = (period[1] - period[0]) / 60

    ratios = slowdowns(pods, alone, period)
    if len(ratios) < 2:
        failures.append("no contracts to compare")
    else:
        median = statistics.median(ratios) / normal[0]
        p95 = statistics.quantiles(ratios, n=20)[-1] / normal[1]
        result |= {"slowdown_median": median, "slowdown_p95": p95}
        if median > MAX_MEDIAN:
            failures.append(f"median contract takes {median:.2f} times as long as alone")
        if p95 > MAX_P95:
            failures.append(f"95th percentile is {p95:.2f} times as long as alone")

    samples = [s for s in host if period[0] <= s["time"] <= period[1]]
    if not samples:
        return result, failures + ["no samples of the server"]
    lowest = min(samples, key=lambda s: s["available_mib"])
    result["available_mib"] = lowest["available_mib"]
    result["cpu_percent"] = statistics.fmean(s["cpu_percent"] for s in samples)
    if lowest["available_mib"] < MIN_AVAILABLE * lowest["total_mib"]:
        failures.append(f"only {lowest['available_mib']:.0f} MiB of memory available")
    return result, failures


def read_run(run: Path) -> tuple[list[dict], int]:
    """Return the agents of a run and the number of missing or invalid answers."""
    pods = [read_pod(log) for log in sorted(run.glob("*.log"))]
    expected = json.loads((run / "run.json").read_text())
    if len(pods) != expected["agents"]:
        sys.exit(f"{run}: {len(pods)} logs for {expected['agents']} agents")
    if expected.get("work") == "office":
        valid = sum(t["code"] == 0 for p in pods for t in p["tasks"])
    else:
        valid = sum(check_answer(doc, raw)[0] is None
                    for p in pods for doc, raw in p["files"].items())
    return pods, expected["agents"] * expected["contracts"] - valid


def times_alone(run: Path) -> dict[str, float]:
    """Return the seconds for each contract in a run with one agent."""
    pods, _ = read_run(run)
    if len(pods) != 1:
        sys.exit(f"{run}: this run has more than one agent")
    return {t["id"]: t["end"] - t["start"] for t in pods[0]["tasks"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--spikes", nargs=2, metavar=("RUN", "SHARE"))
    parser.add_argument("baseline", type=Path)
    parser.add_argument("runs", type=Path, nargs="+")
    args = parser.parse_args()
    alone, normal = times_alone(args.baseline), (1.0, 1.0)
    if args.spikes:
        normal = expected(alone, times_alone(Path(args.spikes[0])), float(args.spikes[1]))
        print(f"Expected with spikes: median {normal[0]:.2f}, 95th percentile {normal[1]:.2f}\n")
    failed = False
    print("| Run | Agents | Result | Minutes | Slowdown, median | Slowdown, p95 "
          "| Least memory available | CPU |\n" + "| --- " * 8 + "|")
    reasons = []
    for run in args.runs:
        pods, invalid = read_run(run)
        with (run / "host.csv").open() as file:
            host = [{k: float(row[k]) for k in ("time", "total_mib", "available_mib", "cpu_percent")}
                    for row in csv.DictReader(file)]
        r, failures = evaluate(pods, alone, host, invalid, normal)
        failed |= bool(failures)
        reasons += [f"- {run.name}: {f}" for f in failures]
        print(f"| {run.name} | {r['agents']} | {'fails' if failures else 'passes'} "
              f"| {r.get('minutes', 0):.1f} | {r.get('slowdown_median', 0):.2f} "
              f"| {r.get('slowdown_p95', 0):.2f} | {r.get('available_mib', 0):.0f} MiB "
              f"| {r.get('cpu_percent', 0):.0f}% |")
    if reasons:
        print("\n" + "\n".join(reasons))
    sys.exit(failed)


if __name__ == "__main__":
    main()
