"""Send office tasks to agents that run as services and mostly wait.

Every agent gets its own random times. They depend only on the number of the agent, so they
are the same for both kinds of agents. An agent never works on two tasks at the same time:
the pause begins when a task ends.

Usage: python3 scripts/service_load.py RUN     send the tasks, called by run-service.sh
       python3 scripts/service_load.py report ALONE RUN [RUN ...]
"""

import base64
import csv
import http.client
import json
import random
import statistics
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIELDS = ["agent", "phase", "task", "start", "seconds", "ok", "error"]
MOMENTS = ["fresh", "warm", "end"]


def pauses(agent: int, mean: float, duration: float) -> list[float]:
    """Return random pauses for one agent, in seconds, that fill the whole test."""
    source, result = random.Random(agent), []
    while sum(result) < duration:
        result.append(source.expovariate(1 / mean))
    return result


def order(agent: int, tasks: list[str]) -> list[str]:
    """Each agent starts with another task."""
    first = agent % len(tasks)
    return tasks[first:] + tasks[:first]


def send(host: str, port: int, path: str, body: dict | None, timeout: float,
         method: str = "POST") -> bytes:
    headers = {"Content-Type": "application/json",
               "Authorization": "Basic " + base64.b64encode(b"opencode:bench").decode()}
    connection = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        connection.request(method, path, None if body is None else json.dumps(body), headers)
        answer = connection.getresponse()
        data = answer.read()
        if answer.status >= 300:
            raise RuntimeError(f"HTTP {answer.status}: {data[:100]!r}")
        return data
    finally:
        connection.close()


def ask(kind: str, host: str, prompt: str, timeout: float) -> None:
    """Give an agent one task in a new session, and wait until it is complete."""
    if kind == "tarvik":
        data = json.loads(send(host, 8000, "/v1/chat/completions", {
            "model": "tarvik", "messages": [{"role": "user", "content": prompt}]}, timeout))
        if "DONE" not in (data["choices"][0]["message"]["content"] or ""):
            raise RuntimeError("the answer is not DONE")
        return
    # With a title, because OpenCode would ask the model for one.
    allow = [{"action": "*", "resource": "*", "effect": "allow"}]
    data = json.loads(send(host, 4096, "/api/session",
                           {"title": "office task", "permissions": allow}, timeout))
    session = f"session/{data['data']['id']}"
    send(host, 4096, f"/api/{session}/prompt", {"text": prompt}, timeout)
    send(host, 4096, f"/api/experimental/{session}/wait", None, timeout)
    state = json.loads(send(host, 4096, f"/api/{session}", None, timeout, "GET"))["data"]
    if state.get("outcome") != "succeeded":
        raise RuntimeError(f"the session ended as {state.get('outcome')}")


class Load:
    def __init__(self, run: Path) -> None:
        self.run, self.plan = run, json.loads((run / "run.json").read_text())
        self.tasks = {p.stem: p.read_text() for p in sorted((ROOT / "tasks").glob("*.txt"))}
        self.lock = threading.Lock()

    def one(self, agent: int, phase: str, name: str) -> None:
        plan, error = self.plan, ""
        host, port = plan["office"].split(":")
        start, clock = time.time(), time.monotonic()
        try:
            send(host, int(port), f"/open/{plan['agent']}-{agent}-{self.run.name}/{name}", {}, 30)
            clock = time.monotonic()
            ask(plan["agent"], plan["addresses"][agent], self.tasks[name], 300)
        except (OSError, RuntimeError, ValueError, KeyError, http.client.HTTPException) as err:
            error = f"{type(err).__name__}: {err}"[:200]
        row = [agent, phase, name, round(start, 2), round(time.monotonic() - clock, 3),
               int(not error), error]
        with self.lock, (self.run / "tasks.csv").open("a", newline="") as file:
            csv.writer(file).writerow(row)

    def warm_up(self, agent: int, turns: threading.Semaphore) -> None:
        with turns:
            for name in order(agent, list(self.tasks))[:self.plan["warm_up"]]:
                self.one(agent, "warm-up", name)

    def work(self, agent: int, begin: float) -> None:
        plan = self.plan
        names = order(agent, list(self.tasks))[plan["warm_up"]:]
        waits = pauses(agent, plan["pause"], plan["duration"]) if plan["pause"] else [0] * len(names)
        for name, pause in zip(names, waits):
            left = begin + plan["duration"] - time.monotonic()
            if plan["pause"] and pause > left:
                time.sleep(max(0, left))
                return
            time.sleep(pause)
            self.one(agent, "work", name)

    def everyone(self, target, *extra) -> None:
        threads = [threading.Thread(target=target, args=(n, *extra))
                   for n in range(self.plan["agents"])]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

    def memory(self, moment: str) -> None:
        """Save the memory and CPU time of all containers."""
        groups = {p.name: p for p in Path("/sys/fs/cgroup/user.slice").glob("**/libpod-*.scope")}
        with (self.run / "memory.csv").open("a") as file:
            for name in self.plan["containers"]:
                group = groups[f"libpod-{name}.scope"]
                stat = dict(x.split() for x in (group / "memory.stat").read_text().splitlines())
                cpu = dict(x.split() for x in (group / "cpu.stat").read_text().splitlines())
                used = int((group / "memory.current").read_text()) - int(stat["inactive_file"])
                file.write(f"{moment},{time.time():.1f},{used},{cpu['usage_usec']}\n")


def drive(run: Path) -> None:
    threading.stack_size(256 * 1024)
    load = Load(run)
    load.memory("fresh")
    load.everyone(load.warm_up, threading.Semaphore(load.plan["warm_up_parallel"]))
    time.sleep(30 if load.plan["warm_up"] else 0)
    load.memory("warm")
    (run / "begin").write_text(str(time.monotonic()))
    load.everyone(load.work, time.monotonic())
    (run / "end").write_text(str(time.monotonic()))
    load.memory("end")
    print(f"this program used {time.process_time():.0f} s of CPU")


def table(path: Path, fields: list[str] | None = None) -> list[dict]:
    with path.open(newline="") as file:
        return list(csv.DictReader(file, fields))


def quantile(values: list[float], q: float) -> float:
    return sorted(values)[min(len(values) - 1, int(q * len(values)))]


def period(run: Path) -> tuple[float, float]:
    """Return the begin and end of the test, on the clock of host_usage.py."""
    plan = json.loads((run / "run.json").read_text())
    begin, end = (float((run / x).read_text()) for x in ("begin", "end"))
    return begin, min(end, begin + plan["duration"]) if plan["pause"] else end


def evaluate(alone: list[dict], rows: list[dict], host: list[dict], exits: list[str],
             times: tuple[float, float]) -> dict:
    """Compare a run with one agent alone, task by task."""
    normal = {r["task"]: float(r["seconds"]) for r in alone if r["ok"] == "1"}
    work = [r for r in rows if r["phase"] == "work"]
    ratios = [float(r["seconds"]) / normal[r["task"]] for r in work if r["ok"] == "1"] or [99.0]
    during = [float(h["cpu_percent"]) for h in host if times[0] <= float(h["time"]) <= times[1]]
    result = {
        "tasks": len(work),
        "errors": sum(r["ok"] != "1" for r in rows),
        "stopped": sum(not x.endswith(",running,false") for x in exits),
        "median": statistics.median(ratios), "p95": quantile(ratios, .95),
        "available": min(float(h["available_mib"]) for h in host),
        "cpu": statistics.mean(during),
        "working": sum(float(r["seconds"]) for r in work) / (times[1] - times[0])}
    result["passes"] = (not result["errors"] and not result["stopped"]
                        and result["median"] <= 1.10 and result["p95"] <= 1.25
                        and result["available"] >= float(host[0]["total_mib"]) / 10)
    return result


def report(folders: list[Path]) -> None:
    alone = table(folders[0] / "tasks.csv", FIELDS)
    print("| Run | Result | Tasks | Errors | Median | 95th percentile | Working at a time | "
          "Least memory available | CPU | Memory per agent: fresh, warm, end |")
    print("| " + " | ".join(["---"] * 10) + " |")
    for run in folders[1:]:
        r = evaluate(alone, table(run / "tasks.csv", FIELDS), table(run / "host.csv"),
                     (run / "exits.csv").read_text().split(), period(run))
        memory = [x.split(",") for x in (run / "memory.csv").read_text().split()]
        sizes = [f"{statistics.mean(int(m[2]) for m in memory if m[0] == x) / 2**20:.0f}"
                 for x in MOMENTS]
        print(f"| {run.name} | {'passes' if r['passes'] else 'fails'} | {r['tasks']} | "
              f"{r['errors'] + r['stopped']} | {r['median']:.3f} | {r['p95']:.3f} | "
              f"{r['working']:.1f} | {r['available']:.0f} MiB | {r['cpu']:.0f}% | "
              f"{', '.join(sizes)} MiB |")


def main() -> None:
    match sys.argv[1:]:
        case ["report", alone, *runs] if runs:
            report([Path(alone), *map(Path, runs)])
        case [run] if run != "report":
            drive(Path(run))
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
