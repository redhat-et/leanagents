# Agents that mostly wait on one server, 2026-12-29

**When agents mostly wait for work, 800 agents with Tarvik fit on one server, and at least 40 with
OpenCode.** We tested no higher valid number with OpenCode, because a Linux setting stopped it first.
From its memory use, we expect about 43. Memory is the limit for both, not CPU.

The agents run as services, each in its own container. Each gets an office task about every two
minutes, so 5% to 7% of them work at the same time. The [plan](../waiting-agents-plan.md) describes the
test, the rule and the predictions. The two servers are the same as in the
[test with office work](2026-12-28-office-density.md), and the agents' server has 4 vCPU and 16 GiB.
The model is a mock model that repeats real runs over HTTPS.

## All runs

A run passes when all tasks end without an error, when tasks take at most 1.10 times as long as with
one agent (median) and 1.25 times (95th percentile), and when at least 10% of the memory (1,544 MiB)
stays available. The highest number must pass twice.

| Run | Result | Tasks | Errors | Median | 95th percentile | Least memory available | CPU |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Tarvik 800** | passes | 7,473 | 0 | 0.99 | 1.00 | 1,584 MiB | 4% |
| Tarvik 800, repeat | passes | 7,473 | 0 | 0.99 | 1.00 | 1,670 MiB | 3% |
| Tarvik 850 | fails on memory | 7,920 | 0 | 0.99 | 1.00 | 1,072 MiB | 3% |
| Tarvik 900 | fails on memory | 8,379 | 0 | 0.99 | 1.00 | 819 MiB | 4% |
| Tarvik 900, repeat | fails on memory | 8,379 | 0 | 0.99 | 1.00 | 800 MiB | 3% |
| Tarvik 950 | fails on memory | 8,804 | 0 | 0.99 | 1.00 | 917 MiB | 4% |
| **OpenCode 40** | passes | 372 | 0 | 1.00 | 1.00 | 2,628 MiB | 7% |
| OpenCode 40, repeat | passes | 372 | 0 | 1.00 | 1.00 | 2,551 MiB | 6% |
| OpenCode 42 | not valid, see below | 378 | 26 | 1.00 | 1.03 | 2,064 MiB | 8% |

- **Tarvik fails only on the memory reserve.** Also with 950 agents, all tasks ended without an error
  and without a delay. The server was far from busy.
- **Agents made the same calls as in the recorded runs,** in all tasks that ended.
- **950 agents left more memory than 900.** We can't explain this difference of about 100 MiB. It
  doesn't change the result, because both are far below the limit.
- We tested in steps of 50 for Tarvik, so the real limit is between 800 and 850.

Two earlier runs used plain HTTP: 1,000 Tarvik agents failed on memory (364 MiB left, no errors), and
40 OpenCode agents passed once.

## A setting stopped OpenCode

With 42 agents, the last two never finished a task. The other 40 had no errors. Linux allows 128
inotify instances for each user by default. Programs use them to watch files. OpenCode needs two for
each agent, and Podman's `conmon` one.

We checked this on the empty server: when another program held the remaining instances, a single
OpenCode agent hung in the same way.

- **This limit is a setting and not the hardware.** One command raises it, see the
  [benchmark kit](../../bench/workbench/README.md#agents-that-mostly-wait).
- **It is hard to notice.** OpenCode still accepts connections and tasks, and its log shows no error.
- **Tarvik's large numbers also needed higher limits** for kernel keys and for the neighbor table. We
  raised those before the test.

## Memory of a waiting agent

Average for each container, with 800 and 40 agents:

| | Tarvik | OpenCode |
| --- | --- | --- |
| After the start, before any work | 10 MiB | 73 MiB |
| After 10 tasks | 13 MiB | 279 MiB |
| At the end of the test | 14 MiB | 296 MiB |
| Memory that the server loses for each agent | about 15 MiB | about 275 MiB |

An agent that has worked once needs much more than a fresh one, above all with OpenCode. A test with
fresh agents would show too many.

## A service avoids the cost of HTTPS

In the density test, every task started a new Tarvik process, which loads its certificates and opens
new connections. HTTPS then doubled its CPU use. A service does this only once:

| CPU for one Tarvik task | HTTP | HTTPS |
| --- | --- | --- |
| A new process for each task | 0.038 s | 0.081 s |
| A service, 800 to 1,000 agents | 0.010 s | 0.010 to 0.011 s |

So the 150 agents for office work are valid for agents that start a new process for each task. As
services, more agents could work at the same time. We haven't measured how many.

An OpenCode service with 40 agents needed about 0.8 seconds for each task. This includes the CPU
that it uses while it waits.

## Start an agent only when it is needed

The alternative to a waiting agent is one that starts for each request. We started each agent 10
times on the empty server, with the image already there:

| Median | Tarvik | OpenCode |
| --- | --- | --- |
| Podman has started the container | 0.17 s | 0.16 s |
| The agent is ready | 0.22 s | 0.50 s |
| Extra time for the first task, start included | 0.20 s | 1.83 s |

- An agent is ready when its first HTTP answer is not a server error. The extra time is the time from
  the start of the container to the end of the first task, minus the time for the same task again.
- **For tasks that need no earlier session, both can start on demand.** With Tarvik, the user would
  hardly notice it.
- **A new agent knows nothing about earlier conversations.** Tools like
  [Agent Substrate](https://github.com/agent-substrate/substrate) save and restore the whole memory of
  an agent. The project says that this takes less than 500 ms. We haven't tested it, and the two
  numbers don't measure the same thing.

## Predictions

| | Predicted | Measured |
| --- | --- | --- |
| Tarvik | 1,000 | 800 |
| OpenCode | 40 | At least 40 |

We predicted too many Tarvik agents. In the first trial, a container used 8 MiB after 10 tasks. On the
server it was 13 MiB, and still growing a little during the test.

## What this doesn't show

- **Long conversations:** every task is a new session. An agent that keeps many sessions needs more
  memory.
- **More frequent requests:** with one task every two minutes, CPU hardly matters. If all agents get
  work at the same moment, the numbers of the density test apply.
- **A real model.** The mock model has the same delays as the recorded runs.
- **A longer time than 20 minutes.** We don't know how much memory the agents use after a day.
