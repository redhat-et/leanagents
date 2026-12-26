# OpenShift results with memory spikes, 2026-12-25

**On this cluster, you can run 24 agents with OpenCode or 400 with Tarvik, with room
for memory spikes.** The cluster has two workers with 4 vCPU and 16 GiB each. The
numbers count the agents that ran at the same time. For OpenCode, the full test with
counted spikes had 23 agents, and a short repeat had 24.

This page continues the [results of 2026-12-24](2026-12-24-openshift-inkling.md). New are
the hardened release image of Tarvik, a memory limit above the request, and forced memory
spikes.

## Which number to use

| Agents at the same time | OpenCode | Tarvik | How we know |
| --- | --- | --- | --- |
| **With room for spikes** | **24** | **400** | Tarvik: measured with 1,029 spikes. OpenCode: 23 agents with 84 spikes, and 24 in a short repeat without a spike count |
| Highest number that fits | 24 | 423 | Measured without spikes |
| Peak reserved for every agent (strict rule) | 24 | 144 | Computed |

- **CPU limits OpenCode**, so the memory rule doesn't change its number.
- **Pod slots limit Tarvik.** The 250 Pods per node are a default setting of OpenShift
  and not a limit of the hardware. We stay below the maximum to keep some slots free.
- **The strict rule gives 144**, because one of 40 agents once needed 89.5 MiB. The rule
  then reserves 112 MiB for every agent all the time.

## Why the memory needs room

With the real model (Inkling-2-Small), 40 Tarvik agents in the hardened image worked on 800
contracts. All answers were valid, without errors.

- **Normal use:** 14 MiB on average, and a median peak of 17 MiB.
- **One contract of 800 went over 32 MiB**, to 89.5 MiB for about two seconds. We have no
  trace of that contract. A `grep` written by the model is the likely cause: we could
  reproduce such a peak with a [search with a wide pattern](../methodology.md#example-a-search-that-needs-more-memory-than-the-agent).
- **The memory came back** when the command ended.

So we now use the average as the request and leave room in the limit. The rule is in the
[plan](../cuad-benchmark-plan.md#how-many-agents-fit).

| | OpenCode | Tarvik |
| --- | --- | --- |
| Average memory with the real model | 221 to 225 MiB | 14 MiB |
| Request | 240 MiB, 200m CPU | 32 MiB, 10m CPU |
| Memory limit | 640 MiB | 128 MiB |

## Density tests

All tests use the mock model and 20 contracts per agent. The spikes add about 76 MiB for a
second, in about one of eight contracts. That is about 100 times more often than we saw with
the real model.

| | Tarvik | Tarvik with spikes | OpenCode with spikes |
| --- | --- | --- | --- |
| Started | 400 | 400 | 30 |
| Most agents at the same time | 400 | 400 | 23, see below |
| Valid answers | 8,000 of 8,000 | 8,000 of 8,000 | 600 of 600 |
| Forced spikes | 0 | 1,029 | 84 |
| Out-of-memory kills and restarts | 0 | 0 | 0 |
| Peak per agent, median | 12 MiB | 89 MiB | 395 MiB |
| Peak per agent, highest | 14 MiB | 97 MiB | 428 MiB |
| Lowest free memory on a worker | 6.3 GiB | 5.9 GiB | 4.8 GiB |

**Why 23 and not 24:** the mock server requests 500m CPU. It takes two OpenCode places on one
worker and three on the other, because of rounding. In this test it was on the other worker.
`capacity.py` computes 23 for that case. We moved only the mock server and repeated the test
with one contract per agent: 24 agents ran at the same time, as computed. The repeat used the
same spike setting for its 30 contracts, but we didn't save how many spikes it had. Without the
mock server, 26 fit.

An earlier test on the same day used the hardened image and the old rule, with 32 MiB as request
and limit: 423 of 510 Tarvik agents ran at the same time, and all 10,200 contracts had a valid
answer. With 448 MiB, 24 OpenCode agents ran, and all 600 contracts had one.

## Quality with the hardened image

Tarvik's quality score didn't change in a relevant way with the new image. The columns are
three runs with 10, 10 and 20 agents.

| | Run 1 | Run 2 | Run 3 |
| --- | --- | --- | --- |
| Labeled clauses found | 97.8% | 97.7% | 97.8% |
| Quotes that match the marked passage | 95.2% | 94.5% | 94.9% |
| Answers where CUAD marks nothing | 50.9% | 52.0% | 51.9% |

## Caveats

- **Few spikes happened at the same moment.** In the Tarvik test, one agent per worker had a
  spike on average, and six at most. If many agents run a large search together, a worker can
  still run out of memory: the limits add up to more than the memory of the node.
- **The forced spikes are a simple copy** of what we saw once. Other models and tasks can need
  more. Tarvik's agent is killed if a command goes over the limit, see
  [Tarvik issue 157](https://github.com/redhat-et/tarvik/issues/157).
- **The first Pod on a worker needs more memory.** It is charged for reading the image files, up
  to 28.5 MiB in our test. The system can take this memory back.
- **A fast start needs the image on every worker.** Once, 206 Pods asked for the same image and hit
  the pull limit of the node. All agents started after about two minutes.
- **The numbers belong to this cluster, model and task.** The mock model also needs less CPU than a
  real one.
- **This is not a result about speed or reliability.**
