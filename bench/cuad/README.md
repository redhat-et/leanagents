# CUAD benchmark kit

Runs Tarvik and OpenCode on the same 20 commercial contracts and measures their
CPU and memory use. The plan and the reasons behind it are in
[docs/cuad-benchmark-plan.md](../../docs/cuad-benchmark-plan.md).

## Files

| Path | Purpose |
| --- | --- |
| `contracts/`, `manifest.csv`, `labels.json` | The contract set, taken from CUAD |
| `prompt.md` | The task, the same for every agent |
| `agents/` | The configuration of each agent |
| `scripts/run-agent.sh` | Runs in the container: gives out tasks and measures |
| `scripts/run-local.sh` | One agent with Podman |
| `scripts/setup.sh`, `scripts/run.sh` | OpenShift: prepare a cluster, run N agents |
| `scripts/capacity.py` | Computes how many agents fit on the current cluster |
| `scripts/report.py` | Checks completeness and prints the summary table |
| `scripts/quality.py` | Compares the answers with CUAD's labels |
| `scripts/node_usage.py` | Records the memory and CPU of each node during a run |
| `scripts/pod_usage.py` | Records the memory and CPU of each Pod during a run, including OpenShell's own Pods |
| `scripts/mock_llm.py` | A fake model server for testing and scale runs |
| `scripts/run-openshell.sh` | Like `run.sh`, with each agent in an OpenShell sandbox |
| `scripts/levels.sh`, `scripts/probe_llm.py` | Compare what an agent can do without a shell, with one, and in OpenShell |
| `scripts/run-density.sh`, `scripts/run-density-openshell.sh` | Run N agents on one server with Podman, without and with OpenShell |
| `scripts/density.py`, `scripts/host_usage.py` | Decide whether such a run passes, and record the server's memory and CPU |
| `openshell/` | Image, policy and other templates for the OpenShell scripts |
| `scripts/test_*.py` | Tests for the scripts |
| `scripts/prepare.py` | Rebuilds the contract set from `CUADv1.json` |

## Build a Tarvik image

The benchmark needs Tarvik 0.23.0 or later. Release 0.22.0 cuts files at 32 KB. For
new runs, use the release image, because it is hardened and has other tools than
the development image:

```bash
IMAGE=ghcr.io/redhat-et/tarvik:0.23.0 scripts/run.sh tarvik 10
```

The scripts use `quay.io/panni/tarvik:bench` by default, a development image. To
build it again:

```bash
cd ~/work/tarvik
git switch main
git pull
make image-push REGISTRY=quay.io/panni/tarvik DEV_TAG=bench
```

## Run on the homelab

Copy this directory to the RHEL server. Start with the mock server, because it
shows whether the setup works before the model is involved:

```bash
MOCK=1 CONTRACT_LIMIT=2 scripts/run-local.sh tarvik
MOCK=1 CONTRACT_LIMIT=2 scripts/run-local.sh opencode
```

Then use the real model, with one contract first:

```bash
export LLM_BASE_URL=https://.../v1 LLM_MODEL=glm-5.3 LLM_API_KEY=...
CONTRACT_LIMIT=1 scripts/run-local.sh tarvik
```

## Run on OpenShift

```bash
oc login ...
scripts/setup.sh                                  # or: scripts/setup.sh --mock
CONTRACT_LIMIT=1 scripts/run.sh tarvik 1
scripts/run.sh tarvik 10
scripts/run.sh opencode 10
```

Each run saves its logs, answers and Pod details in `results/<run>/`. To
compare runs:

```bash
uv run scripts/report.py results/tarvik-10-* results/opencode-10-*
```

To check the answers against CUAD's labels:

```bash
uv run scripts/quality.py results/tarvik-10-* results/opencode-10-*
```

## Find how many agents fit

Compute the numbers first, with the requests that the report suggests:

```bash
uv run scripts/capacity.py tarvik=32Mi,10m opencode=480Mi,60m
```

Then start more agents than that and compare. `run.sh` prints the largest number
of agents that ran at the same time:

```bash
scripts/run.sh opencode 60
```

The mock model only reads and writes files. A real model also writes commands that
need a lot of memory for a short time. To add such spikes of about 76 MiB to one of
eight contracts, set `SPIKE_RATE` and a memory limit above the request:

```bash
SPIKE_RATE=0.125 scripts/setup.sh --mock
export IMAGE=ghcr.io/redhat-et/tarvik:0.23.0
MEMORY_REQUEST=32Mi MEMORY_LIMIT=128Mi scripts/run.sh tarvik 400
```

## Run in OpenShell sandboxes

You need a cluster with OpenShell 0.1.14, `allow_driver_config: true` in its driver
settings, and a selected gateway (`openshell status`). A sandbox can't mount config maps,
so build an image that contains the contracts and the configuration:

```bash
podman build -f openshell/Containerfile -t $REGISTRY/clerk-tarvik \
  --build-arg BASE=ghcr.io/redhat-et/tarvik:0.23.0-openshell .
podman build -f openshell/Containerfile -t $REGISTRY/clerk-opencode \
  --build-arg BASE=ghcr.io/anomalyco/opencode:2.6.7 .
podman push $REGISTRY/clerk-tarvik
podman push $REGISTRY/clerk-opencode
```

Build for the cluster's architecture, for example with `--platform linux/amd64`, and use
a registry that the cluster can pull from. Then run agents, and compare the three levels
of control:

```bash
IMAGE=$REGISTRY/clerk-tarvik scripts/run-openshell.sh tarvik 10
IMAGE=$REGISTRY/clerk-tarvik ALLOWED_IPS=172.30.0.0/16 scripts/levels.sh
```

- Set `ALLOWED_IPS` to the Service network of the cluster when the model server runs in
  the cluster, such as the mock server. Install it with
  `NAMESPACE=openshell scripts/setup.sh --mock`, and use its full Service name in
  `LLM_BASE_URL`.
- The model key goes from `LLM_API_KEY` into an OpenShell provider, which the script
  deletes at the end. The agent sees only a placeholder.
- OpenShell deletes the Pod of a killed agent together with its log. So the script saves
  the logs all the time, and lists such agents in `stopped.txt`.
- If a sandbox never starts because its Pod failed, the script deletes it, tries again, and
  lists it in `stuck.txt`.
- Copy the cluster's certificates into the configuration directory after `openshell gateway
  add --local`, because this command replaces them.
- To see what OpenShell itself needs, run `python3 scripts/pod_usage.py record usage.csv` during
  the run, and `python3 scripts/pod_usage.py summary usage.csv` after it.
- After `MAX_SECONDS` (two hours by default), the script stops creating sandboxes and
  lists those that still exist in `remaining.txt`. Delete them yourself.
- If an agent needs two Pods, tell `capacity.py`: `tarvik=64Mi,20m,2`.

## Run on one server with Podman

See [podman-density.md](podman-density.md).

## Settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `IMAGE` | `quay.io/panni/tarvik:bench` or OpenCode 2.6.7 | Agent image |
| `CONTRACT_LIMIT` | `0` (all 20) | Contracts per agent; controls the run time |
| `MEMORY_REQUEST` | Tarvik `32Mi`, OpenCode `480Mi` | Memory request, OpenShift only |
| `CPU_REQUEST` | Tarvik `10m`, OpenCode `60m` | CPU request, OpenShift only |
| `MEMORY_LIMIT` | the request; `2g` with Podman | Memory limit |
| `SPIKE_RATE` | `0` | Share of contracts with a memory spike; `setup.sh --mock` only |
| `CONFIG` | the agent's name | Directory in `agents/`, for example `tarvik-files-only`; OpenShift only |
| `NAMESPACE` | `lean-bench` | Namespace on OpenShift |

## Reading the report

- **Complete**: contracts with a valid answer file. Compare two runs only if
  both are complete.
- **Peak MiB** and **Mean MiB**: working set, the number Kubernetes uses for
  eviction. Each is measured per Pod, and the table shows the median Pod.
- **Peak anon MiB**: memory that cannot be shared or reclaimed.
- **CPU s/contract**: CPU time, without the time spent waiting for the model.
- **Suggested request**: the highest peak of any Pod plus 20%, rounded up to
  16 MiB, and the average CPU, rounded up to 10m. This is the strict rule in the
  plan. The main rule uses the mean as the request and a higher limit.
- **Retries**: counted for Tarvik only, from its log. A high number means the
  model server is overloaded, so ignore the wall time of that run.
- **Quotes found**: a rough check that the agent did read the contracts. This is
  not a quality score.

## Reading the quality table

- **Labeled clauses found**: CUAD marks a clause, and the agent gave an answer. An
  agent that always answers gets 100%, so read it together with the next two.
- **Quotes that match**: the quote and a marked passage share at least half of
  their words. Parties and agreement dates are left out, because CUAD marks only
  the name or the date there.
- **Answers where CUAD marks nothing**: not always errors. Many of them say that
  there is no such clause.
- **Agree whether there is a clause**: two agents both gave an answer, or both
  gave none. The content of the answers is not compared. Compare the number between
  two runs with the number inside one run.
