"""Record memory and CPU of the agents and of the parts of OpenShell, per Pod.

Usage: python3 pod_usage.py record OUTPUT.csv     # until Ctrl-C or SIGTERM
       python3 pod_usage.py summary FILE.csv ...

Memory is the working set. CPU is a counter, so short bursts are not missed.
"""

import csv
import json
import os
import statistics
import subprocess
import sys
import time
from collections import defaultdict

MIB = 1024 * 1024
PARTS = ("agent", "supervisor", "gateway", "controller")
FIELDS = ("time", "node", "namespace", "pod", "containers_mib", "pod_mib", "cpu_seconds")


def part_of(namespace: str, pod: str) -> str | None:
    if namespace == "agent-sandbox-system":
        return "controller"
    if pod.startswith(("os-supervisor-", "openshell-supervisor-")):
        return "supervisor"
    if pod.startswith("openshell-") and namespace == "openshell":
        return "gateway"
    if pod.startswith("default--") or (namespace == "lean-bench" and not pod.startswith("mock-llm")):
        return "agent"
    return None


def oc(*args: str) -> dict:
    return json.loads(subprocess.run(["oc", *args], check=True, capture_output=True, timeout=60).stdout)


def record(path: str) -> None:
    nodes = [n["metadata"]["name"] for n in oc("get", "nodes", "-o", "json")["items"]]
    with open(path, "w", buffering=1, newline="") as file:
        out = csv.writer(file)
        out.writerow(FIELDS)
        while True:
            for node in nodes:
                try:
                    data = oc("get", "--raw", f"/api/v1/nodes/{node}/proxy/stats/summary")
                except (subprocess.SubprocessError, ValueError) as error:
                    print(f"{time.strftime('%T')} {node}: {error}", file=sys.stderr)
                    continue
                now = f"{time.time():.0f}"
                out.writerow([now, node, "", "node", "", f"{data['node']['memory']['workingSetBytes'] / MIB:.1f}",
                              f"{data['node']['cpu'].get('usageCoreNanoSeconds', 0) / 1e9:.3f}"])
                for pod in data["pods"]:
                    name, namespace = pod["podRef"]["name"], pod["podRef"]["namespace"]
                    used = [c.get("memory", {}).get("workingSetBytes") or 0 for c in pod.get("containers") or []]
                    total = pod.get("memory", {}).get("workingSetBytes") or 0
                    # A finished Pod has no memory use.
                    if part_of(namespace, name) is None or not sum(used) or not total:
                        continue
                    out.writerow([now, node, namespace, name, f"{sum(used) / MIB:.1f}", f"{total / MIB:.1f}",
                                  f"{pod.get('cpu', {}).get('usageCoreNanoSeconds', 0) / 1e9:.3f}"])
            time.sleep(10)


def summarize(rows: list[dict]) -> dict:
    pods = defaultdict(list)
    for item in rows:
        part = part_of(item["namespace"], item["pod"])
        if part:
            pods[part, item["pod"]].append(item)
    result = {}
    for part in PARTS:
        series = [items for (p, _), items in pods.items() if p == part]
        if not series:
            continue
        loads = []
        for items in series:
            seconds = float(items[-1]["time"]) - float(items[0]["time"])
            if seconds > 0:
                loads.append((float(items[-1]["cpu_seconds"]) - float(items[0]["cpu_seconds"])) / seconds * 1000)
        result[part] = {
            "pods": len(series),
            "mean_mib": statistics.fmean(statistics.fmean(float(i["containers_mib"]) for i in s) for s in series),
            "peak_mib": max(float(i["containers_mib"]) for s in series for i in s),
            "outside_mib": statistics.fmean(
                statistics.fmean(float(i["pod_mib"]) - float(i["containers_mib"]) for i in s) for s in series),
            "cpu_m": statistics.fmean(loads) if loads else 0.0,
        }
    return result


def summary(paths: list[str]) -> None:
    print("| File | Part | Pods | Mean MiB | Highest MiB | Outside containers MiB | Mean CPU |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for path in paths:
        with open(path, newline="") as file:
            rows = list(csv.DictReader(file))
        for part, s in summarize(rows).items():
            print(f"| {os.path.basename(path)} | {part} | {s['pods']} | {s['mean_mib']:.1f} | "
                  f"{s['peak_mib']:.1f} | {s['outside_mib']:.1f} | {s['cpu_m']:.1f}m |")


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("record", "summary"):
        sys.exit(__doc__)
    try:
        record(sys.argv[2]) if sys.argv[1] == "record" else summary(sys.argv[2:])
    except KeyboardInterrupt:
        pass
