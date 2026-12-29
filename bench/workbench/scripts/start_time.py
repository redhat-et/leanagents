"""Measure how long an agent needs from the start of its container to its first answer.

Run it on a Linux server with nothing else running, with the environment of run-service.sh:

    python3 scripts/start_time.py tarvik 10

For every container it measures the time until Podman has started it, until the agent is ready,
and until the first task is complete. Then it sends the same task again, to show how much of
the first task is the start. The images are already on the server.

An agent is ready when it gives the first HTTP answer that is not a server error. An open port
is not enough: OpenCode answers 503 "service_starting" for a while.
"""

import base64
import http.client
import json
import os
import statistics
import subprocess
import sys
import time

from service_load import ROOT, ask, send

TASK = "analytics-000"
ADDRESS = "10.90.1.2"
AGENTS = {"tarvik": ("ghcr.io/redhat-et/tarvik:0.23.1", "128m", 8000),
          "opencode": ("ghcr.io/anomalyco/opencode:2.6.7", "640m", 4096)}
LOGIN = {"Authorization": "Basic " + base64.b64encode(b"opencode:bench").decode()}
STEPS = ["container started", "ready", "first task complete", "same task again"]


def wait_until_ready(host: str, port: int, limit: float) -> None:
    end = time.monotonic() + limit
    while time.monotonic() < end:
        connection = http.client.HTTPConnection(host, port, timeout=1)
        try:
            connection.request("GET", "/api/session", headers=LOGIN)
            if connection.getresponse().status < 500:
                return
        except (OSError, http.client.HTTPException):
            pass
        finally:
            connection.close()
        time.sleep(.005)
    raise TimeoutError(f"the agent is not ready after {limit:.0f} seconds")


def probe(agent: str, run: str) -> None:
    """Runs in the network of the containers. Every input line stands for a new container."""
    host, port = os.environ["OFFICE"].split(":")
    prompt = (ROOT / "tasks" / f"{TASK}.txt").read_text()
    print("ready", flush=True)
    for _ in sys.stdin:
        wait_until_ready(ADDRESS, AGENTS[agent][2], 60)
        times = [time.monotonic()]
        for _ in range(2):
            send(host, int(port), f"/open/{run}/{TASK}", {}, 30)
            begin = time.monotonic()
            ask(agent, ADDRESS, prompt, 300)
            times += [begin, time.monotonic()]
        print(json.dumps(times), flush=True)


def start(agent: str, run: str) -> None:
    image, limit, port = AGENTS[agent]
    office, ca = os.environ["OFFICE"], os.environ.get("CA_DIR")
    settings = {"AGENT": agent, "PORT": port, "LLM_PROVIDER": "openai", "LLM_MODEL": "mock",
                "LLM_API_KEY": "mock", "LLM_BASE_URL": os.environ["LLM_BASE_URL"],
                "MCP_URL": f"http://{office}/mcp/{run}/current"}
    mounts = [f"{ROOT}/agents/{agent}:/config/agent:ro,z",
              f"{ROOT}/scripts/serve-agent.sh:/config/bench/serve-agent.sh:ro,z"]
    if ca:
        mounts.append(f"{ca}:/config/ca:ro,z")
        settings |= {"SSL_CERT_FILE": "/config/ca/bundle.pem"} if agent == "tarvik" else {
            "NODE_EXTRA_CA_CERTS": "/config/ca/ca.pem"}
    command = ["podman", "run", "-d", "--name", "start-time", "--cgroupns=private",
               "--user", "1000", "--network", "lean-density-0", "--ip", ADDRESS,
               "--memory", limit, "--log-driver", "k8s-file", "--entrypoint", "/bin/sh",
               "--tmpfs", "/workspace:rw,mode=1777"]
    command += [x for m in mounts for x in ("-v", m)]
    command += [x for k, v in settings.items() for x in ("-e", f"{k}={v}")]
    subprocess.run([*command, image, "/config/bench/serve-agent.sh"], check=True,
                   stdout=subprocess.DEVNULL)


def main() -> None:
    if sys.argv[1] == "probe":
        return probe(*sys.argv[2:])
    agent, repeats = sys.argv[1], int(sys.argv[2])
    run = f"{agent}-0-start-time-{time.strftime('%m%d-%H%M%S')}"
    helper = subprocess.Popen(
        ["podman", "unshare", "--rootless-netns", "python3", __file__, "probe", agent, run],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    helper.stdout.readline()
    rows = []
    for _ in range(repeats):
        begin = time.monotonic()
        try:
            start(agent, run)
            started = time.monotonic()
            print("go", file=helper.stdin, flush=True)
            line = helper.stdout.readline()
            if not line:
                sys.exit("the measurement failed, see the error above")
            ready, first, first_end, again, again_end = json.loads(line)
        finally:
            subprocess.run(["podman", "rm", "-f", "-t", "0", "start-time"],
                           stdout=subprocess.DEVNULL, check=False)
        rows.append([started - begin, ready - begin, first_end - begin - (first - ready),
                     again_end - again])
        print(agent, [round(x, 3) for x in rows[-1]], flush=True)
        time.sleep(2)
    helper.stdin.close()
    helper.wait()
    for name, values in zip(STEPS, zip(*rows)):
        print(f"{agent}, {name}: median {statistics.median(values):.2f} s, "
              f"from {min(values):.2f} to {max(values):.2f}")


if __name__ == "__main__":
    main()
