"""Record what each worker node uses during a run, once every 15 seconds.

Compare the memory of the node with the sum of the agents: the difference shows
what each Pod costs outside its container. Stop it with Ctrl-C.

Usage: python3 node_usage.py OUTPUT.csv
"""

import json
import os
import subprocess
import sys
import time

NAMESPACE = os.environ.get("NAMESPACE") or "lean-bench"
MIB = 1024 * 1024


def oc(*args: str) -> dict:
    return json.loads(subprocess.run(["oc", *args], check=True, capture_output=True, timeout=60).stdout)


def main() -> None:
    nodes = [n["metadata"]["name"] for n in oc("get", "nodes", "-o", "json")["items"]]
    with open(sys.argv[1], "w", buffering=1) as out:
        out.write("time,node,node_used_mib,node_available_mib,node_cpu_cores,"
                  "agent_pods,agent_containers_mib,agent_pods_mib\n")
        while True:
            for name in nodes:
                try:
                    data = oc("get", "--raw", f"/api/v1/nodes/{name}/proxy/stats/summary")
                except (subprocess.SubprocessError, ValueError) as error:
                    print(f"{time.strftime('%T')} {name}: {error}", file=sys.stderr)
                    continue
                node = data["node"]
                # Finished Pods have no memory use, so they are not counted.
                pods = [p for p in data["pods"] if p["podRef"]["namespace"] == NAMESPACE
                        and not p["podRef"]["name"].startswith("mock-llm")
                        and p.get("memory", {}).get("workingSetBytes")
                        and any(c.get("memory", {}).get("workingSetBytes") for c in p.get("containers") or [])]
                containers = sum(c.get("memory", {}).get("workingSetBytes", 0)
                                 for p in pods for c in p["containers"])
                total = sum(p["memory"]["workingSetBytes"] for p in pods)
                out.write(f"{time.strftime('%T')},{name},{node['memory']['workingSetBytes'] / MIB:.0f},"
                          f"{node['memory']['availableBytes'] / MIB:.0f},"
                          f"{node['cpu'].get('usageNanoCores', 0) / 1e9:.2f},"
                          f"{len(pods)},{containers / MIB:.0f},{total / MIB:.0f}\n")
            time.sleep(15)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
