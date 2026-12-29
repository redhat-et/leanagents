# Plan: agents that wait for work

**Status:** written on 2026-12-28 before the server runs. The runs are done, see the
[results](results/2026-12-29-waiting-agents.md).

## The question

In our density tests, every agent works all the time. Many real agents mostly wait: 300 users have
300 agents, but only a few of them send a request at the same moment. Then CPU matters less, and
the memory of a waiting agent matters more.

**How many agents can wait on one server, and do they still answer as fast as one agent alone?**

## Trial on a Mac

Both agents can run as a service with their `serve` command. We started one of each in a container,
let it do 10 office tasks with the mock model, and measured its memory:

| Memory of the container | Tarvik 0.23.1 | OpenCode 2.6.7 |
| --- | --- | --- |
| After the start, before any work | 6 MiB | 77 MiB |
| Directly after 10 tasks | 8 MiB | 298 MiB |
| 25 seconds later | 8 MiB | 292 MiB |

- **An agent that has worked once matters, not a fresh one.** A test with fresh agents would show
  less than a third of OpenCode's memory.
- This was one short trial. We don't know yet whether OpenCode gives memory back after some minutes.

## The test

1. **Start N agents as services,** each in its own container, with the images and memory limits of
   the earlier tests. Every agent has the same work, settings and rule.
2. **Warm up:** every agent does 10 office tasks.
3. **Wait and work for 20 minutes:** each agent gets one task about every 2 minutes, at random
   times. The times are the same for both agents. An office task takes 7 to 10 seconds, so 6% to 8%
   of the agents work at the same time.
4. **Every task is a new session.** The model is the mock model that repeats real runs.

One program sends the tasks. It runs on the same server as the agents, in the network of the
containers, because a public port for each container would need an extra process. The mock model and
the office server run on a second server. **The mock model uses HTTPS,** as a real one does. We
added this after the density test showed that HTTPS doubles Tarvik's CPU use.

## The rule

A run passes when all of these are true. The limits are the same as before:

- All tasks end without an error, and no agent is killed or restarted.
- Tasks take at most 1.10 times as long as with one agent (median) and 1.25 times (95th percentile).
- At least 10% of the server's memory stays available.
- The highest number must pass twice.

## Predictions

| | Tarvik | OpenCode |
| --- | --- | --- |
| Agents on one server with 4 vCPU and 16 GiB | 1,000 | 40 |
| What stops it | Memory | Memory |

These come from the trial, plus a few MiB per container for Podman. OpenCode may use CPU while it
waits. If so, CPU could stop it earlier.

## The alternative: stop agents that wait

A waiting agent doesn't have to stay in memory. There are two other ways, and a fair comparison must
name them:

| Way | What it needs | What a waiting agent costs |
| --- | --- | --- |
| Keep the agent running | A container for each agent | Its memory |
| Start the agent for each request | Something that starts it, and a place for its session | Nothing, but each request waits for the start |
| Save and restore its memory, for example with [Agent Substrate](https://github.com/agent-substrate/substrate) | Kubernetes 1.36 or later, PostgreSQL, object storage, and its own services and gateways | Storage only. The project says that an agent is back in less than 500 ms |

- **Agent Substrate** reached 1.0 in November 2026. It keeps many more agents than fit in memory, for
  any agent and without changes to it. We haven't tested it.
- **It saves the most for agents that need much memory.** With 8 MiB per waiting agent, there is less
  to save.
- **The two ways can work together.** A smaller agent should also have a smaller snapshot. We
  haven't measured this.

So we also measure **the time from starting the container to the first answer** for both agents.
It shows whether starting an agent for each request is good enough.

## What we built

1. `run-service.sh` starts the agents as services, and `service_load.py` sends the tasks at fixed
   random times and records the answer times.
2. `start_time.py` measures the time to the first answer.
3. The office server has a second kind of address. A service keeps one address for all its tasks, so
   the program first tells the office server which task comes next.

## What this won't show

- **Long conversations:** every task is a new session. An agent that keeps many sessions needs more
  memory.
- **One OpenCode service for many users:** it would save memory, but the users would share a process.
  We compare one agent per user.
- **Quality or speed of the model.**
