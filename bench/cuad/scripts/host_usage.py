"""Record memory and CPU of a Linux server as CSV until stopped.

Usage: python3 host_usage.py [--every 2] [--probe http://localhost:8080/v1] > host.csv

With --probe, it also asks the mock model a question again and again and records
the time of the last answer. This shows whether the mock server keeps up.
"""

import argparse
import json
import threading
import time
import urllib.request
from pathlib import Path


def memory(meminfo: str) -> tuple[float, float]:
    """Return total and available memory in MiB."""
    values = dict(line.split(":", 1) for line in meminfo.splitlines())
    return tuple(int(values[k].split()[0]) / 1024 for k in ("MemTotal", "MemAvailable"))


def cpu_times(stat: str) -> tuple[int, int]:
    """Return busy and total time. Guest time is already part of user time."""
    fields = [int(f) for f in stat.splitlines()[0].split()[1:9]]
    return sum(fields) - fields[3] - fields[4], sum(fields)


def busy_percent(before: tuple[int, int], after: tuple[int, int]) -> float:
    return 100 * (after[0] - before[0]) / max(1, after[1] - before[1])


def probe(url: str, last: list) -> None:
    body = json.dumps({"model": "mock", "messages": [{"role": "user", "content": "hi"}]})
    while True:
        request = urllib.request.Request(
            f"{url}/chat/completions", body.encode(), {"Content-Type": "application/json"})
        start = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                response.read()
            last[0] = f"{time.monotonic() - start:.3f}"
        except OSError:
            last[0] = "error"
            time.sleep(1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--every", type=float, default=2.0, help="seconds between samples")
    parser.add_argument("--probe", help="base URL of the mock model")
    args = parser.parse_args()
    last = [""]
    if args.probe:
        threading.Thread(target=probe, args=(args.probe, last), daemon=True).start()

    print("time,total_mib,available_mib,cpu_percent,load1,processes,probe_seconds", flush=True)
    before = cpu_times(Path("/proc/stat").read_text())
    while True:
        time.sleep(args.every)
        after = cpu_times(Path("/proc/stat").read_text())
        total, available = memory(Path("/proc/meminfo").read_text())
        load = Path("/proc/loadavg").read_text().split()
        uptime = Path("/proc/uptime").read_text().split()[0]
        print(f"{uptime},{total:.0f},{available:.0f},{busy_percent(before, after):.1f},"
              f"{load[0]},{load[3].split('/')[1]},{last[0]}", flush=True)
        before = after


if __name__ == "__main__":
    main()
