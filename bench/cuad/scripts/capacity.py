"""Compute how many agents the scheduler can place on the current cluster.

Usage: uv run scripts/capacity.py tarvik=32Mi,10m opencode=480Mi,60m

Give each agent's memory and CPU request. If an agent needs more than one Pod, for
example with a dedicated OpenShell supervisor, give the sum of the requests and the
number of Pods: tarvik=64Mi,20m,2. The script reads the nodes and Pods
with `oc`, subtracts what other Pods already request, and prints the number of
agents per node and the resource that limits it. Nodes that do not accept
normal Pods are left out.
"""

import json
import subprocess
import sys

UNITS = {"Ki": 2**10, "Mi": 2**20, "Gi": 2**30, "Ti": 2**40,
         "k": 1e3, "M": 1e6, "G": 1e9, "T": 1e12, "m": 1e-3}


def parse(quantity: str) -> float:
    for suffix, factor in UNITS.items():
        if quantity.endswith(suffix):
            return float(quantity.removesuffix(suffix)) * factor
    return float(quantity)


def get(*args: str) -> list[dict]:
    out = subprocess.run(["oc", "get", *args, "-o", "json"], check=True, capture_output=True)
    return json.loads(out.stdout)["items"]


def pod_request(spec: dict, resource: str) -> float:
    def of(container: dict) -> float:
        return parse(container.get("resources", {}).get("requests", {}).get(resource, "0"))

    init = spec.get("initContainers", [])
    sidecars = sum(of(c) for c in init if c.get("restartPolicy") == "Always")
    steps = max((of(c) for c in init if c.get("restartPolicy") != "Always"), default=0)
    total = max(sum(of(c) for c in spec["containers"]) + sidecars, steps)
    return total + parse(spec.get("overhead", {}).get(resource, "0"))


def parse_agent(arg: str) -> tuple[str, dict]:
    """Read NAME=MEMORY,CPU[,PODS]."""
    name, _, request = arg.partition("=")
    memory, cpu, *pods = request.split(",")
    return name, {"memory": parse(memory), "cpu": parse(cpu), "pods": int(pods[0]) if pods else 1}


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    agents = {}
    for arg in sys.argv[1:]:
        name, request = parse_agent(arg)
        agents[name] = request

    free = {}
    for node in get("nodes"):
        spec = node["spec"]
        blocked = any(t["effect"] != "PreferNoSchedule" for t in spec.get("taints", []))
        if not blocked and not spec.get("unschedulable"):
            allocatable = node["status"]["allocatable"]
            free[node["metadata"]["name"]] = {
                r: parse(allocatable[r]) for r in ("memory", "cpu", "pods")}
    for pod in get("pods", "-A"):
        node = free.get(pod["spec"].get("nodeName", ""))
        if node and pod["status"]["phase"] not in ("Succeeded", "Failed"):
            node["pods"] -= 1
            for resource in ("memory", "cpu"):
                node[resource] -= pod_request(pod["spec"], resource)

    print("| Node | Free memory | Free CPU | Free Pods | " + " | ".join(agents) + " |")
    print("| " + " | ".join(["---"] * (4 + len(agents))) + " |")
    totals = dict.fromkeys(agents, 0)
    for name, node in free.items():
        cells = []
        for agent, request in agents.items():
            fits = {r: max(0, int(node[r] / request[r])) for r in request if request[r]}
            limit = min(fits, key=fits.get)
            totals[agent] += fits[limit]
            cells.append(f"{fits[limit]} ({limit})")
        print(f"| {name} | {node['memory'] / 2**30:.1f} GiB | {node['cpu']:.1f} | "
              f"{node['pods']:.0f} | " + " | ".join(cells) + " |")
    print("| **Total** | | | | " + " | ".join(f"**{n}**" for n in totals.values()) + " |")


if __name__ == "__main__":
    main()
