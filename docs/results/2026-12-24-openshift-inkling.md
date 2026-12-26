# OpenShift results with Inkling-2-Small, 2026-12-24

**Newer results:** the [tests of 2026-12-25](2026-12-25-openshift-memory-spikes.md) use the
hardened image and leave room for memory spikes. They recommend 400 Tarvik agents and not 423.

**On this cluster, you can run 24 agents with OpenCode and 423 agents with
Tarvik.** Both numbers were computed from the requests first and then measured.
The cluster has two workers with 4 vCPU and 16 GiB each. The numbers count the
agents that ran at the same time. One Tarvik agent was stopped by OpenShift later,
so that run is not complete.

| Agent | Request per agent | Computed | Measured | Started | What limits it |
| --- | --- | --- | --- | --- | --- |
| Tarvik | 32 MiB, 10m CPU | 423 | 423 | 510 | 250 Pods per node, a setting |
| OpenCode | 448 MiB, 200m CPU | 24 | 24 | 30 | CPU requests |

The numbers belong to this model. With other models, 26 to 37 OpenCode agents and
258 to 424 Tarvik agents fit, see the
[comparison of four models](2026-12-24-openshift-models.md).

## Setup

- **Cluster:** temporary OpenShift 4.22 on AWS with two m7i.xlarge workers
  (4 vCPU and 16 GiB each). On each one, Pods can use 3.5 CPU, 14.2 GiB and 250
  Pod slots. OpenShift's own Pods
  leave about 8 GiB, 2.6 CPU and 207 to 217 slots free.
- **Requests** come from runs with the real model, by the rule in the
  [plan](../cuad-benchmark-plan.md).
- **The density test uses the mock model**, so that the model server is not the
  limit. The mock server takes one Pod slot and 500m CPU on one worker. Without
  it, the computed numbers are 424 and 26.

## Density with the mock model

Each agent worked on 20 contracts. We ran one kind of agent at a time.

| | Tarvik | OpenCode |
| --- | --- | --- |
| Most agents at the same time | 423 (207 + 216) | 24 (13 + 11) |
| Reason the others waited | Too many Pods | Insufficient CPU |
| Agents that finished | 509 of 510 | 30 of 30 |
| Contracts with a valid answer | 10,180 of 10,200 | 600 of 600 |
| Out-of-memory kills and restarts | 0 | 0 |
| Peak memory per agent (median) | 11 MiB | 325 MiB |
| Node memory added per agent | about 15 MiB | about 230 MiB |
| Lowest free memory on a node | 7.2 GiB | 6.0 GiB |

- **Each Pod costs memory outside its container.** For Tarvik, the containers
  use about 9 MiB and the node about 15 MiB per agent. With a request of 32 MiB,
  this still fits. The node numbers are estimates, because the memory of an empty
  node also changed between the runs.
- **A full node has no room for the cluster's own jobs.** OpenShift preempted one
  Tarvik agent after five minutes to start a Pod with a higher priority. The
  agent did not fail by itself, but its work was lost. In production, keep some
  Pod slots free.
- **The weaker request rule changes nothing here.** It lowers only the memory
  request, and neither agent is limited by memory. We didn't run it.

## Real model

Both agents used the same model, prompt and contracts. "Ended with an error"
counts contracts where the agent stopped with an error, also if it had already
written a valid answer. All answer files were valid.

| Agent | Agents | Valid answers | Ended with an error | Peak MiB | CPU s per contract | Median s per contract |
| --- | --- | --- | --- | --- | --- | --- |
| OpenCode | 1 | 20/20 | 0 | 352 | 4.33 | 19.0 |
| OpenCode | 5 | 100/100 | 0 | 332 | 4.48 | 21.3 |
| OpenCode | 10 | 200/200 | 0 | 350 | 4.48 | 21.4 |
| Tarvik, before the fixes | 1 | 20/20 | 1 | 15 | 0.32 | 49.4 |
| Tarvik, before the fixes | 5 | 100/100 | 9 | 15 | 0.38 | 57.7 |
| Tarvik, before the fixes | 10 | 200/200 | 16 | 17 | 0.35 | 53.0 |
| Tarvik, timeout fix | 10 | 200/200 | 9 | 16 | 0.36 | 41.7 |
| Tarvik, both fixes | 1 | 20/20 | 0 | 16 | 0.19 | 21.1 |
| Tarvik, both fixes | 5 | 100/100 | 0 | 16 | 0.16 | 22.9 |
| Tarvik, both fixes | 10 | 200/200 | 0 | 15 | 0.17 | 27.3 |

- **Memory:** OpenCode's peak is about 22 times Tarvik's.
- **CPU:** OpenCode uses about 26 times more CPU per contract than Tarvik with
  both fixes.

## Quality

CUAD contains the passages that people marked in each contract, so we can check
the answers. Our 20 contracts have a marked passage for 130 of the 200 questions.
The table compares the two runs with 10 agents (Tarvik with both fixes).

| | Tarvik | OpenCode |
| --- | --- | --- |
| Labeled clauses found | 97.8% | 97.8% |
| Quotes that match the marked passage | 95.3% | 94.9% |
| Answers where CUAD marks nothing | 52.0% | 51.3% |
| Two agents of the same run agree whether there is a clause | 96.4% | 96.1% |

- **We saw no difference in quality.** In 96.3% of the questions, Tarvik and
  OpenCode agree whether there is a clause, as often as two agents of the same
  kind. This number doesn't compare the content of the answers.
- **The quotes are the stronger check.** An agent that always answers would find
  100% of the clauses. A quote counts only if it shares at least half of its words
  with a marked passage (Jaccard, the threshold of the
  [CUAD paper](https://arxiv.org/abs/2103.06268)). We leave out parties and
  agreement dates, because CUAD marks only the name or the date there.
- **Many answers without a label are correct.** In about 80% of them, the agent
  says that there is no such clause, for example "No, there is no liability cap".
- **This is not a proof that the agents are equal in general.** We tested 20
  contracts and one kind of task, and nobody checked the wording of the answers.

An earlier version of this page said that both agents agree with CUAD in about 80%
of the questions. That score counted every "there is no such clause" as an error.

## What we fixed in Tarvik

The benchmark found two problems. Both fixes are in Tarvik's `main`.

- **Commands could run forever**
  ([pull request 154](https://github.com/redhat-et/tarvik/pull/154)). The time
  limit stopped the shell but not the programs it had started. One agent waited
  about 35 minutes for an endless `awk`, until we stopped it by hand. The CPU and
  time of that Pod are not valid.
- **The model's reasoning was lost between tool calls**
  ([pull request 155](https://github.com/redhat-et/tarvik/pull/155)). The model
  had to repeat its thinking, and some contracts reached the step limit.
  OpenCode sends the reasoning back, and now Tarvik does too.

In a small test with eight contracts and one run each, we changed one thing at a
time:

| Variant | Median s | Median model calls | Median output tokens |
| --- | --- | --- | --- |
| Tarvik | 71 | 19.5 | 18,984 |
| Tarvik with OpenCode's system prompt | 64 | 18.5 | 17,096 |
| Tarvik with reasoning sent back | 24 | 10 | 6,136 |
| OpenCode | 16 | 8 | 4,044 |
| OpenCode without reasoning | 76 | 16.5 | 20,898 |

The runtime decides how many agents fit. How it handles the context decides how
many tokens you pay for.

## Caveats

- **This is not a result about speed or reliability.** OpenCode had no errors in
  any run and was slightly faster. Tarvik matched it only after we fixed the two
  problems.
- **Don't compare the times of all rows.** The OpenCode runs and the Tarvik runs
  before the fixes shared the cluster and the model server. The later Tarvik runs
  had both alone.
- **The density test checks placement and memory, not CPU load.** The mock model
  needs about three calls per contract, the real model eight to ten. Tarvik used
  0.03 s of CPU per contract with the mock and 0.17 s with the real model.
- **Six contracts stalled** for 194 to 365 s in the runs with both fixes, always
  three Pods in the same period. They finished correctly. The model server or
  the network is the likely cause, but we didn't confirm it.
- **The Pod limit can be raised**, and larger nodes change the ratio between CPU,
  memory and Pod slots. Don't apply the ratio of 423 to 24 to other clusters.
- **32 MiB is not enough for every model.** It held for Inkling in
  these runs, but not in one contract of 800 on the next day. With Muse Spark,
  the model started other programs in the container, and agents were killed.
- We tested Tarvik's Alpine development image. The release image is hardened and
  has other tools. The [next tests](2026-12-25-openshift-memory-spikes.md) use the hardened
  image.
- The tested image has both fixes, but not a small follow-up from the review of
  pull request 154. It only changes how leftover child processes are stopped.
