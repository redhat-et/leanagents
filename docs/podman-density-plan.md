# Plan: how many agents fit on one server with Podman

**Status:** predictions written on 2026-12-26, before the first density run.

## The question

Complete this sentence with measured numbers: "On this server, you can run K agents with
OpenCode or M agents with Tarvik." Then answer it again with each agent in an OpenShell
sandbox.

On OpenShift, the scheduler answers this question: it stops placing Pods when the requests
are used up. Podman has no scheduler and no requests. It starts every container that we ask
for, so we need our own rule for "too many".

## The rule for "too many agents"

A run with N agents passes only if all of these are true:

1. **All work is done.** Every agent finishes all 20 contracts with a valid answer. No agent
   is killed or restarted.
2. **Contracts don't take clearly longer.** We divide the time of each contract by the time of
   the same contract with one agent on the server. The median must be at most 1.10, and the
   95th percentile at most 1.25.
3. **Memory stays in reserve.** `MemAvailable` never falls below 10% of the server's memory.
   The server has no swap.

Checks 2 and 3 use only the time when all N agents work. The result is the largest N that
passes when a larger N fails, with steps of about 10% at the end. We repeat the last passing
run once. If the repeat fails, the next smaller number must pass twice.

The limits 1.10, 1.25 and 10% are our choice. We save the raw data, so that others can apply
different limits.

## The mock model hides CPU use

As in the OpenShift tests, a mock model answers, so that the model server isn't the limit.
But agents need less CPU with it than with a real model: about 4m and not 10m for Tarvik, and
about 125m and not 209m for OpenCode. The scheduler used requests from the real model, so this
didn't matter there. Here it would make the number too high, and more so for Tarvik.

We therefore report two numbers:

1. **Measured:** the largest N that passes with the mock model.
2. **Claim:** the smaller of the measured number and a CPU limit for the real model. The CPU
   limit is the server's CPU, times the highest CPU use at which OpenCode still passes, divided
   by the average CPU of the agent with the real model (9.8m and 209m on the same processor
   type). We use the same highest CPU use for both agents.

## Setup

| Part | Value |
| --- | --- |
| Server | AWS m7i.xlarge: 4 vCPU, 16 GiB, like one worker of the cluster |
| System | RHEL 10.3, Podman 6.1.4 rootless, cgroup v2 |
| Mock model | On a second server (m7i.large), 6.5 s delay, 350 tokens per second |
| Work | 20 contracts per agent, each agent starts with another contract |
| Limits | 128 MiB for Tarvik, 640 MiB for OpenCode, as on OpenShift |
| Images | Tarvik 0.23.0, OpenCode 2.6.7 |

**One network for all agents.** By default, rootless Podman starts one `pasta` process for each
container. It needs about 24 MiB, more than Tarvik itself. All agents share a bridge network
instead, which needs one `pasta` process in total. OpenCode uses the same setup.

**Settings that may stop us before the hardware does.** If we reach one, we report it, raise it
for both agents and continue:

- 200 kernel keys per user (`kernel.keys.maxkeys`)
- 1,024 ports on a Linux bridge
- open files, processes and `inotify` instances per user

## Steps

1. Run one agent alone, for the time of each contract.
2. Raise N until a run fails, then narrow it down. Start with 200 for Tarvik and 8 for OpenCode.
3. Repeat the last passing run with forced memory spikes in one of eight contracts. Count the
   spikes in the log of the mock model, and check that the peak memory shows them.
4. Install OpenShell 0.1.14 with its Podman driver, and repeat steps 1 to 3 with sandboxes. We
   write its details here before those runs.

In every run, we also check the second server. If its CPU use is above 80% or its answers take
longer than planned, the run doesn't count.

## Predictions

| | Tarvik | OpenCode |
| --- | --- | --- |
| Memory per agent with the mock model, with Podman's share | 16 MiB | 243 MiB |
| **Measured number** | **800** | **22** |
| What stops it | Memory reserve | CPU, seen as longer contracts |
| Highest CPU use that still passes | below 85% | 85% |
| **Claim for the real model** | **340** | **16** |
| With OpenShell, measured | 240 | 20 |

- The claim for Tarvik is limited by CPU, although the measured number is limited by memory.
- The spikes don't change the numbers by more than one step: with 800 agents, about five spikes
  run at the same time, or about 400 MiB.
- With OpenShell, each sandbox needs about 40 MiB more, for the runtime program in the sandbox
  and for its own supervisor container. That matters for Tarvik and hardly for OpenCode.
- For comparison, one worker of the cluster had room for about 200 Tarvik or 12 OpenCode agents
  by requests. OpenShift itself and the 250 Pod slots take their part there.
