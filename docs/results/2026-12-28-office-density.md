# Office work on one server with Podman, 2026-12-28

**With office work, 7 agents with OpenCode or 500 with Tarvik worked at the same time on one
server.** These are the highest numbers that passed twice, with a mock model that repeats real
runs. For a real model, we use the more careful numbers **7 and 300**. CPU is the limit for both
agents, and memory for neither.

The server is an AWS m7i.xlarge with 4 vCPU and 16 GiB, the same type as in the [test with
contracts](2026-12-27-podman-density.md), with RHEL 10.3 and rootless Podman 6.1.4. The
[plan](../office-density-plan.md) describes the work, the rule and the predictions.

## How many agents fit

| Agents at the same time | OpenCode | Tarvik | How we know |
| --- | --- | --- | --- |
| Highest number that passes twice | 7 | 500 | Measured, mock model |
| **For a real model** | **7** | **300** | Calculated, see below |
| For comparison: contracts, real model | 12 | 265 | Calculated earlier |

- **OpenCode gets fewer agents than with contracts, 7 instead of 12.** Each agent needs about 310m
  of CPU, compared with 209m for contracts with a real model.
- **For Tarvik, the kind of work changes little,** 300 and 265.
- **OpenCode's tasks slow each other down early.** With 8 agents, the server is only 64% busy, but
  the slowest tasks already take 25% longer. A likely reason: a task needs about 3 seconds of CPU,
  so agents often want it at the same moment. A Tarvik task needs about 0.04 seconds.

## All runs

A run passes when all agents end all tasks without an error, when tasks take at most 1.10 times
as long as with one agent (median) and 1.25 times (95th percentile), and when at least 10% of the
memory (1,544 MiB) stays available.

| Run | Result | Median | 95th percentile | Least memory available | CPU |
| --- | --- | --- | --- | --- | --- |
| **OpenCode 7** | passes | 1.05 | 1.16 | 12,440 MiB | 56% |
| OpenCode 7, repeat | passes | 1.05 | 1.16 | 12,565 MiB | 56% |
| OpenCode 8 | passes | 1.08 | 1.246 | 12,297 MiB | 63% |
| OpenCode 8, repeat | fails on time | 1.08 | 1.260 | 12,208 MiB | 64% |
| OpenCode 9 | fails on time | 1.10 | 1.33 | 12,023 MiB | 71% |
| OpenCode 10 | fails on time | 1.16 | 1.42 | 11,583 MiB | 76% |
| Tarvik 300 | passes | 1.00 | 1.01 | 10,425 MiB | 53% |
| Tarvik 450 | passes | 1.01 | 1.05 | 7,886 MiB | 86% |
| **Tarvik 500** | passes | 1.05 | 1.15 | 7,133 MiB | 94% |
| Tarvik 500, repeat | passes | 1.06 | 1.17 | 7,396 MiB | 94% |
| Tarvik 530 | fails on time | 1.13 | 1.29 | 6,803 MiB | 97% |

- **All work was done, without errors.** Together with one run per agent alone, the agents completed
  160,839 tasks, and the office server received exactly the recorded calls. This doesn't mean that
  every result is right: in the [recorded runs](2026-12-27-workbench.md), 7 of 69 tasks were wrong
  with Tarvik and 6 with OpenCode, and the test repeats these mistakes.
- **8 OpenCode agents are right at the limit.** One run passed and one failed, with a difference of
  1%. Our rule needs two passes, so we count 7.
- **Memory:** each agent takes about 14 MiB of the server with Tarvik and about 310 MiB with
  OpenCode.
- **The second server was not the limit.** Its highest CPU use was 44%, and we allow 80%.

## The numbers for a real model

As with contracts, we give both agents the same CPU: the highest use at which OpenCode still
passes twice. That is 56% of 4 vCPU, or about 2,240m.

| | OpenCode | Tarvik |
| --- | --- | --- |
| CPU of the server per agent | 320m | 7.5m |
| **Agents** (rounded) | **7** | **300** |

- **300 is also measured.** That run used 53% of the CPU, and tasks took as long as with one agent.
- **500 needs almost the whole CPU.** Nothing is left for a model that behaves differently.
- **Here, the mock model doesn't hide CPU use.** In a trial on a Mac, the agents needed 8% to 14%
  more CPU with it than in the real runs. We didn't run a real model on this server.
- **CPU of the server per agent** also includes work outside the container, for example for the
  network. For Tarvik, this is more than the 5.6m to 6.4m inside it. For contracts, we counted only
  the container, so 265 and 300 aren't calculated in exactly the same way.

## Predictions

We wrote them down before the runs.

| Prediction | Result |
| --- | --- |
| 10 OpenCode agents with the mock model | **Wrong:** 7. One agent needs more CPU than we expected |
| 400 Tarvik agents with the mock model | **Wrong:** 500 |
| 9 and 280 agents for a real model | **Partly wrong:** 7 and 300 |
| CPU stops both agents, seen as longer tasks | Right |
| Memory limits neither agent | Right |

## What this doesn't show

- **Other work:** agents that start many programs need more CPU, see the
  [test with databases](2026-12-27-bird.md).
- **Sandboxes:** we didn't repeat this test with OpenShell.
- **Memory spikes:** Tarvik has no shell in this use case, so we didn't force any.
- **Speed or quality:** the mock model answers equally fast for both agents and repeats fixed
  steps.
