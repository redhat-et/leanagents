# Lean Agents benchmark plan: CUAD contracts

Status: draft, 2026-12-23. Replaces the TheAgentCompany plan, now in
`docs/archive/`.

## Goal

Complete this sentence with measured numbers: "On this cluster, you can run K
agents with OpenCode and M agents with Tarvik."

We run both agents on the same documents with the same model, and measure the
runtimes, not the model. We don't claim that Tarvik finishes faster, because
both agents mostly wait for the model.

## How many agents fit

The scheduler places Pods by their **requests**, not by their use. A request
stays reserved while the agent waits for the model. So the number of agents on a
node is the smallest of three values:

- free memory / memory request
- free CPU / CPU request
- free Pod slots (OpenShift allows 250 Pods per node by default, including its
  own)

Requests follow one rule for every agent, so that nobody can say we chose them:

- **Memory request = memory limit** = highest peak of any Pod + 20%, rounded up
  to 16 MiB, at least 32 MiB. Agents cannot take memory from each other.
- **CPU request** = average CPU during the run, rounded up to 10m. No CPU limit.

With the [homelab numbers](results/2026-12-23-homelab-glm.md), this gives 32 MiB
and 10m for Tarvik, and 480 MiB and 60m for OpenCode. For every 10 GiB of free
memory, that is room for 320 or 21 agents. Tarvik would reach the Pod limit first, so its real limit may be the Pod
slots and not the memory.

We also test one weaker rule, because administrators often use it: memory
request = mean use, limit = peak + 20%. More agents fit, but the node can run
out of memory.

## Workload

Each agent builds a contract register. For every contract, it reads the whole
document, answers ten fixed questions with a supporting quote, and writes a JSON
file.

- **Data:** 20 of the 510 contracts in CUAD, 9 to 117 KB, 859 KB in total. They
  are spread evenly over the size range. License: CC BY 4.0.
- **Images:** `quay.io/panni/tarvik:bench` and `ghcr.io/anomalyco/opencode:2.6.7`.
- **Why fixed questions:** a request like "review this contract" lets one agent
  stop early and another one continue. Then we would compare model behavior.
- **Why one session per contract:** in one long session, the context would grow
  and we would measure how each agent shortens it.
- **Name the task "clause extraction"**, not "legal review". We don't claim that
  agents replace lawyers.

## Fairness rules

1. Same model, prompt, contracts, output limit (16,384 tokens) and rule for
   requests.
1. Same page size for reading files, 50 KiB. OpenCode uses it by default; Tarvik
   needs `main` after pull request 152.
1. Contract lines are at most 500 characters long, because OpenCode shortens
   lines over 2,000 characters and would lose text.
1. OpenCode runs with `--standalone`, so that all its work happens inside the
   measured process and not in a background service.
1. OpenCode gets a fixed session title. Otherwise it makes one more model call
   per contract to create one.
1. Both agents keep their own system prompt and tools, because these are part of
   the product. The report must say so: OpenCode's first request is about ten
   times larger than Tarvik's.
1. Compare only complete runs.

## Metrics

| Metric | Why it matters |
| --- | --- |
| Most agents running at the same time | The answer to the goal: K and M |
| Peak and mean working set per Pod | Decide the memory request |
| CPU seconds per contract | Cost of the runtime without the model's time |
| Failed or killed Pods | Shows the limit of a node |
| Image size | Affects the start on a new node |

The runner samples the container's own cgroup files once a second. This is more
precise than cluster monitoring, which samples less often and can miss short
peaks. The runner itself is a small shell script and adds the same small amount
to every agent.

## Phases

### Phase 1: homelab (done)

1. Run both agents with the mock server.
1. Run one contract with GLM-5.3 and note the time.
1. Run all 20 contracts, three times per agent.

Memory agrees between the runs. Two of the three OpenCode runs were incomplete,
so phase 2 uses a higher output limit. We don't repeat phase 1, because memory
was the same in the complete and the incomplete runs.

### Phase 2: OpenShift, real model

1. `setup.sh` on a fresh ClusterBot cluster.
1. 1, 5 and 10 agents of each kind.
1. Find the number of agents at which the model server slows down or returns
   errors. Real-model runs above that number say nothing about the runtimes.

### Phase 3: OpenShift, scale

1. `setup.sh --mock`, with `--delay` and `--rate` set to the values measured in
   phase 2.
1. Set the requests from the phase 2 reports, and compute K and M with
   `scripts/capacity.py`.
1. Start about 20% more agents than computed. `run.sh` prints how many ran at
   the same time. Killed Pods mean that the request was too small.
1. Compare the memory of the whole node with the sum of the agents. Each Pod
   also costs the node some memory outside its container, and for a 14 MiB agent
   this can be a large part.
1. Repeat with the weaker rule for requests.

Copy `results/` away before the cluster expires. `run.sh` already saves it on
the machine where it runs.

## Known limits

- The agents run one task per process. This does not show the memory of agents
  that wait for work, which matters for personal assistants. It needs a separate
  test with `tarvik serve` and `opencode serve`.
- The working set can include shared files, such as the program itself.
  "Peak anon" excludes them.
- One kind of task, one model, and text only.

## Open questions

1. How many parallel requests can the GLM-5.3 server handle?
1. When do we add OpenClaw?
