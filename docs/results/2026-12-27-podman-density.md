# Results on one server with Podman, 2026-12-27

**On this server, 18 agents with OpenCode or 900 with Tarvik worked at the same time, with room
for memory spikes. With each agent in an OpenShell sandbox, it was 18 or 270.** These numbers use
a mock model, which hides part of the CPU use. For a real model, we calculate 12 or 265 agents,
and 11 or 123 with OpenShell. The work is reading contracts. For office work, see the
[later test](2026-12-28-office-density.md).

The server is an AWS m7i.xlarge with 4 vCPU and 16 GiB, like one worker of our
[OpenShift cluster](2026-12-26-openshift-openshell.md). It runs RHEL 10.3 and rootless Podman
6.1.4, without swap. The [plan](../podman-density-plan.md) has the rule and the predictions.

## How many agents fit

| Agents at the same time | OpenCode | Tarvik | How we know |
| --- | --- | --- | --- |
| Highest number that passes twice | 18 | 1,000 | Measured, mock model |
| **With room for spikes** | **18** | **900** | Measured, mock model |
| **For a real model** | **12** | **265** | Calculated from CPU use |
| **In OpenShell:** highest number that passes twice | 18 | 300 | Measured, mock model |
| **With room for spikes** | **18** | **270** | Measured, mock model |
| **For a real model** | **11** | **123** | Calculated from CPU use |

- **Time stops OpenCode, and memory stops Tarvik.** With more than 18 OpenCode agents, contracts
  take clearly longer, although more than 7 GiB of memory is free.
- **OpenShell costs Tarvik about 70% of its agents, and OpenCode none that we can measure.** A
  sandbox adds a similar amount of memory to each agent. That is a lot for Tarvik and little for
  OpenCode.
- **For a real model, CPU is the limit for both.** Tarvik then runs about 22 times as many agents
  as OpenCode, and about 11 times with OpenShell.

## The rule

A run passes when all agents complete their 20 contracts and none is killed, when contracts don't
take clearly longer than with one agent alone (median at most 1.10 times, 95th percentile at most
1.25 times), and when at least 10% of the memory (1,544 MiB) stays available. We chose these
limits before the first run and didn't change them.

## Runs without OpenShell

| Run | Result | Median | 95th percentile | Least memory available | CPU |
| --- | --- | --- | --- | --- | --- |
| OpenCode 15 | passes | 1.02 | 1.11 | 9,575 MiB | 54% |
| OpenCode 16 | passes | 1.02 | 1.08 | 9,155 MiB | 58% |
| **OpenCode 18** | passes | 1.03 | 1.11 | 8,214 MiB | 65% |
| OpenCode 18, repeat | passes | 1.04 | 1.24 | 8,187 MiB | 65% |
| OpenCode 20 | fails on time | 1.07 | 1.30 | 7,454 MiB | 71% |
| OpenCode 18, spikes | passes | 1.04 | 1.04 | 7,333 MiB | 66% |
| Tarvik 800 | passes | 1.00 | 1.02 | 4,327 MiB | 93% |
| Tarvik 900 | passes | 1.01 | 1.03 | 3,145 MiB | 99% |
| **Tarvik 1,000** | passes | 1.04 | 1.11 | 2,548 MiB | 100% |
| Tarvik 1,000, repeat | passes | 1.05 | 1.12 | 2,019 MiB | 100% |
| Tarvik 1,100 | fails on memory | 1.06 | 1.17 | 1,451 MiB | 100% |
| Tarvik 1,000, spikes | fails on memory | 1.08 | 1.17 | 1,230 MiB | 99% |
| **Tarvik 900, spikes** | passes | 1.05 | 1.12 | 2,475 MiB | 100% |

## Runs with OpenShell

| Run | Result | Median | 95th percentile | Least memory available | CPU |
| --- | --- | --- | --- | --- | --- |
| OpenCode 16 | passes | 1.03 | 1.23 | 9,516 MiB | 59% |
| **OpenCode 18** | passes | 1.04 | 1.15 | 9,051 MiB | 67% |
| OpenCode 18, repeat | passes | 1.04 | 1.14 | 8,599 MiB | 67% |
| OpenCode 20 | passes | 1.05 | 1.16 | 8,170 MiB | 75% |
| OpenCode 20, repeat | fails on time | 1.09 | 1.27 | 8,352 MiB | 74% |
| OpenCode 22 | fails on time | 1.11 | 1.25 | 8,210 MiB | 81% |
| OpenCode 24 | fails on time | 1.22 | 1.52 | 7,865 MiB | 83% |
| OpenCode 18, spikes | passes | 1.06 | 1.05 | 8,563 MiB | 67% |
| Tarvik 200 | passes | 1.00 | 1.00 | 5,507 MiB | 47% |
| Tarvik 220 | passes | 1.00 | 1.00 | 4,670 MiB | 52% |
| Tarvik 290 | passes | 1.00 | 1.01 | 2,359 MiB | 68% |
| **Tarvik 300** | passes | 1.00 | 1.01 | 1,706 MiB | 71% |
| Tarvik 300, repeat | passes | 1.00 | 1.01 | 1,734 MiB | 71% |
| Tarvik 310 | fails on memory | 1.00 | 1.01 | 1,465 MiB | 72% |
| Tarvik 300, spikes | fails on memory | 1.00 | 1.01 | 1,429 MiB | 75% |
| **Tarvik 270, spikes** | passes | 1.00 | 1.00 | 2,588 MiB | 68% |

In runs with spikes, one of eight contracts needs about 76 MiB more for a moment. The mock model
counted 41 and 2,263 spikes in the passing runs without OpenShell. In the three runs with
OpenShell, 12.8% of OpenCode's contracts and 12.7% of Tarvik's had one. Such a contract takes
longer on any server, so these rows compare with the same mix of contracts on an empty server.

## What a sandbox costs

| Memory of the server per agent, mock model | OpenCode | Tarvik |
| --- | --- | --- |
| Without OpenShell | 336 MiB | 12 MiB |
| With OpenShell | 242 MiB | 39 MiB |

- **Each sandbox has two containers:** one for the agent, and its own supervisor, which makes the
  network connections.
- **OpenCode needs less memory in the sandbox, but this isn't an advantage of OpenShell.** OpenCode
  loads something from the internet when it starts, and the sandbox blocks it. A normal network
  rule has the [same effect](2026-12-26-openshift-openshell.md#what-a-sandbox-costs).

## The numbers for a real model

Agents need less CPU with the mock model than with a real one. So we use the highest CPU use at
which OpenCode still passes twice, for both agents, and divide it by the CPU that each agent
needed on OpenShift with a real model (Inkling-2-Small), on the same type of processor:

| | OpenCode | Tarvik |
| --- | --- | --- |
| CPU use that still passes | 65% of 4 vCPU | 65% of 4 vCPU |
| CPU per agent with a real model | 209m | 9.8m |
| **Agents** | **12** | **265** |
| With OpenShell: CPU use that still passes | 67% of 4 vCPU | 67% of 4 vCPU |
| CPU per agent, with its supervisor | 241.5m | 21.7m |
| **Agents** | **11** | **123** |

**We calculated these numbers and didn't measure them.** Tarvik's contracts hardly got longer at
100% CPU, so 265 is probably careful. For OpenShell, the CPU of the supervisor comes from
Kubernetes and can be different with Podman.

## Settings that stopped us first

None of these is a limit of the hardware. We hit them with RHEL's and Podman's defaults:

| Default | What happens | What we did |
| --- | --- | --- |
| 200 kernel keys per user | Containers don't start | `kernel.keys.maxkeys` 5,000, `maxbytes` 500,000 |
| Podman networks with 253 addresses | No address for the next container | A `/16` network |
| 1,024 entries in the table of network neighbors | Connections fail from about 500 agents. In one run, 3,465 of 20,400 contracts failed | `net.ipv4.neigh.default.gc_thresh1` to `3`: 4,096, 8,192 and 16,384 |
| 1,024 ports on a Linux bridge | No more containers on the network | A second network above 1,000 agents |
| One `pasta` process per container | About 24 MiB for each, more than Tarvik | One shared network |
| journald limits the lines per service | Log lines are lost, without an error for the agent | Logs in files (`log_driver = "k8s-file"`) |
| Containers stop when the user logs out | All agents end | `loginctl enable-linger` |

## What went wrong

1. **The server hung when 800 agents ended together.** Available memory fell from 4,400 to about
   50 MiB within 30 seconds, and the server needed a reboot. The measured time was over by then.
   Probably Podman's cleanup process for each container caused it, but the log of that moment is
   lost. Swap might have helped; we didn't test it. We now stop four containers per second.
2. **Lost log lines looked like failed work.** In the first runs with 290 and 300 Tarvik agents in
   OpenShell, 33 and 48 contracts seemed to be missing. All agents had completed all contracts,
   but journald had dropped lines. We repeated both runs with logs in files. The first run with 300
   also missed the memory limit by 39 MiB.
3. **Starting took longer than working.** With 1,020 agents, the first were done before the last
   began. Now all agents wait for a common start. We don't use runs with the old start.
4. **OpenShell 0.1.14 has no Podman driver.** It moved to another repository, and we built it from
   source. See the [details](../podman-density-plan.md#details-for-openshell).

## Predictions

| | OpenCode, predicted | OpenCode, result | Tarvik, predicted | Tarvik, result |
| --- | --- | --- | --- | --- |
| Measured, without spikes | 22 | 18 | 800 | 1,000 |
| For a real model | 16 | 12 | 340 | 265 |
| With OpenShell, first prediction | 20 | 18 | 240 | 300 |
| With OpenShell, before its runs | 17 | 18 | 215 | 300 |

We expected OpenCode to pass up to 85% CPU, but its limit is near 65%. For Tarvik, each agent
needed less memory than we thought.

## Caveats

- **This test says nothing about the quality of the answers.** A mock model gives the same answer
  every time. That all contracts were completed only shows that the agents worked under load.
- **18 is at the edge for OpenCode.** Its 95th percentile changes between equal runs, from 1.11 to
  1.24. With OpenShell, 20 agents passed once and failed once.
- **We ran the final tests with spikes once,** and not twice.
- **The first OpenShell runs used journald.** Those with 16, 18 and 20 OpenCode agents and with 200
  and 220 Tarvik agents lost no lines. They may have had a little less memory available.
- **The numbers belong to this server, model and task.** The model runs elsewhere.
- **This is not a result about speed or reliability,** and not a security review of OpenShell.
