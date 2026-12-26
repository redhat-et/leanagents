# OpenShift results with OpenShell, 2026-12-26

**On this cluster, you can run 18 agents with OpenCode or 156 with Tarvik, each in an
OpenShell sandbox.** Without OpenShell, the numbers are 24 and 400. The cluster has two
workers with 4 vCPU and 16 GiB each, as in the [earlier tests](2026-12-25-openshift-memory-spikes.md).

The [plan](../openshell-plan.md) has the questions, the rules and the predictions, which we
wrote down before the runs. We used OpenShell 0.1.14.

## How many agents fit

| Agents working at the same time | OpenCode | Tarvik |
| --- | --- | --- |
| Without OpenShell, with memory spikes (2026-12-25) | 24 | 400 |
| OpenShell, one shared supervisor per node | 18 | 156 |
| The same, with memory spikes | 18 | 156 |
| OpenShell, one dedicated supervisor per agent | 18 | 157 |

- **All four predictions were right.** The logs of the agents show that they really worked at
  the same time.
- **Tarvik loses about 60% of its agents, and OpenCode 25%.** Each sandbox has a similar fixed
  cost, and that matters more for a small agent. Tarvik still runs about nine times as many
  agents as OpenCode. Without OpenShell, it is about 17 times.
- **OpenShell doesn't cause all of OpenCode's loss.** We measured a higher CPU use than the
  day before. With that request, we compute 22 agents without OpenShell.
- **CPU requests are the limit,** and not memory, Pod slots or the hardware. See
  [below](#why-tarvik-loses-more).
- **A shared supervisor doesn't fit more agents.** We expected Tarvik to stay close to 400 with
  it, and that was wrong.

## What a sandbox costs

Ten agents of each kind worked on 20 contracts with the real model (Inkling-2-Small). The
table shows the mean per agent:

| | Tarvik alone | Tarvik in OpenShell | OpenCode alone | OpenCode in OpenShell |
| --- | --- | --- | --- | --- |
| Memory of the Pod | 14.6 MiB | 32.5 MiB | 233 MiB | 233 MiB |
| CPU | 9.8m | 14.1m | 209m | 232m |
| Highest memory of the container | 17 MiB | 24 MiB | 425 MiB | 264 MiB |

The supervisor comes on top:

| Per agent | Tarvik | OpenCode |
| --- | --- | --- |
| Dedicated supervisor | 22 MiB, 7.6m CPU | 21 MiB, 9.5m CPU |
| Shared supervisor, 5 agents per node | 11 MiB, 9.3m CPU | 12 MiB, 8.0m CPU |

- **About 18 MiB more in every Pod.** OpenShell copies its own program into memory in each Pod
  (12 MiB), and a small process runs next to the agent (about 6 MiB).
- **OpenCode's memory looks the same, but isn't.** At startup, it loads something from the
  internet, which needs about 150 MiB for a moment. The sandbox blocks this. A normal network
  rule has the same effect, so it is not an advantage of OpenShell.
- **An idle shared supervisor** needs 14 MiB, plus 3.5 MiB for each idle sandbox.
- **The gateway** used about 220 MiB and 100m CPU with 100 idle sandboxes. It runs once per
  cluster.
- **The answers stayed the same.** All runs had 200 of 200 valid answers, and the agents found
  97.3% to 98.2% of the labeled clauses, with and without OpenShell.

## Why Tarvik loses more

The scheduler reserves this for each agent:

| Request | OpenCode | Tarvik |
| --- | --- | --- |
| Without OpenShell (2026-12-25) | 240 MiB, 200m CPU | 32 MiB, 10m CPU |
| In a sandbox | 240 MiB, 240m CPU | 48 MiB, 20m CPU |
| Its dedicated supervisor | 32 MiB, 10m CPU | 32 MiB, 10m CPU |

For Tarvik, the reserved CPU grows from 10m to 30m, and it replaces the Pod slots as the limit.

**Part of this is rounding.** Our rule rounds 14.1m up to 20m. With the exact numbers, we
compute about 200 agents and not 156. We keep the rule, because we used it for all other
results. But even without rounding, OpenShell halves the number of Tarvik agents.

## The density tests

All tests used the mock model and 20 contracts per agent, with more agents than fit, except
for the tests with spikes:

| | Shared | Shared, spikes | Dedicated |
| --- | --- | --- | --- |
| **Tarvik:** started | 187 | 156 | 188 |
| Working at the same time | 156 | 156 | 157 |
| Valid answers | 3,740 of 3,740 | 3,120 of 3,120 | 3,760 of 3,760 |
| Forced spikes | 0 | 372 | 0 |
| Highest memory of an agent | 22 MiB | 102 MiB | 24 MiB |
| **OpenCode:** started | 22 | 18 | 22 |
| Working at the same time | 18 | 18 | 18 |
| Valid answers | 440 of 440 | 360 of 360 | 440 of 440 |
| Forced spikes | 0 | 40 | 0 |
| Highest memory of an agent | 266 MiB | 316 MiB | 272 MiB |

No agent was killed for lack of memory, and no container restarted.

## Shared or dedicated supervisor

**On this cluster, we would use dedicated supervisors.** They fit the same number of agents,
and they are the default. A shared supervisor is experimental in this release, and a problem
in it affects every agent on the node. It can help when Pod slots are the limit, because a
dedicated supervisor needs its own Pod.

## What each level of control stops

We repeated the [comparison from the plan](../openshell-plan.md#step-5-what-each-level-of-control-can-stop)
on OpenShift, with both kinds of supervisor. The result is the same as on the laptop.

## What went wrong

1. **One sandbox of about 850 never started.** OpenShell failed while it installed its system
   call filter (`Seccomp filter synchronization failed`), and showed the sandbox as
   "Provisioning" without an end. It was one of the 156 Tarvik agents in the test with spikes.
   We deleted it by hand, and the second attempt worked. `run-openshell.sh` now does this
   itself.
2. **The first two tests with spikes had no spikes.** Our policy blocked `/dev/zero`, so the
   command for the spike failed without a visible error. We allowed it and repeated both tests.
   The first ones count only as normal runs.
3. **The first density run stopped at the start,** and 155 of 187 sandboxes were not created. A
   supervisor was not ready, although Kubernetes said so, and the connection to the gateway
   ended.
4. **We repeated the dedicated runs of the cost test.** The model server was slow during the
   first one, so Tarvik's CPU looked too low (8.8m and not 13.6m). OpenCode had 251m in the
   first run and 246m in the second. The tables use the second runs.

## Caveats

- **The mock model needs less CPU than a real one.** The density tests show that the agents fit
  and work, but not how busy the nodes are with a real model.
- **The cost per agent comes from ten agents** and one or two runs. The CPU numbers change
  between runs: 13.6m and 14.5m for Tarvik.
- **We didn't test spikes with dedicated supervisors.** The agents have the same requests and
  limits in both setups.
- **The predictions depend on where the mock server and the gateway run.** They need 500m and
  110m CPU, which other agents could use.
- **We raised OpenShell's time limits** for waiting sandboxes to two hours. With the defaults, it
  deletes a sandbox that waits longer than five minutes for a place.
- **The numbers belong to this cluster, model and task,** and to OpenShell 0.1.14.
- **This is not a result about speed or reliability,** and not a security review of OpenShell.
