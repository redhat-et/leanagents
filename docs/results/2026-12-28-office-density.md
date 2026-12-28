# Office work on one server with Podman, 2026-12-28

**For office work with a real model, we plan with 7 agents with OpenCode or 150 with Tarvik on one
server.** With a mock model that repeats real runs, 7 or 300 agents worked at the same time over
HTTPS, and 7 or 500 over plain HTTP. CPU is the limit for both agents, and memory for neither.

**Correction:** the first version of this document said 300 instead of 150 for a real model, and
that the mock model doesn't hide CPU use. Both were wrong, because the mock model used plain HTTP.
See [why HTTPS matters](#why-https-matters-for-tarvik).

The server is an AWS m7i.xlarge with 4 vCPU and 16 GiB, the same type as in the [test with
contracts](2026-12-27-podman-density.md), with RHEL 10.3 and rootless Podman 6.1.4. The
[plan](../office-density-plan.md) describes the work, the rule and the predictions.

## How many agents fit

| Agents at the same time | OpenCode | Tarvik | How we know |
| --- | --- | --- | --- |
| Highest number that passes, HTTP | 7 | 500 | Measured twice, mock model |
| Highest number that passes, HTTPS | 7 | 300 | Measured, mock model, Tarvik twice and OpenCode once |
| **For a real model** | **7** | **150** | Calculated, see below |
| For comparison: contracts, real model | 12 | 265 | Calculated earlier |

- **OpenCode gets fewer agents than with contracts, 7 instead of 12.** Each agent needs about 310m
  of CPU, compared with 209m for contracts with a real model.
- **Tarvik also gets fewer agents, 150 instead of 265.** Its tasks are shorter, so it starts new
  processes and opens new connections more often. The two numbers also differ a little in how we
  counted the CPU, see below.
- **OpenCode's tasks slow each other down early.** With 8 agents, the server is only 64% busy, but
  the slowest tasks already take 25% longer. A likely reason: a task needs about 3 seconds of CPU,
  so agents often want it at the same moment. A Tarvik task needs less than 0.1 seconds.

## All runs

A run passes when all agents end all tasks without an error, when tasks take at most 1.10 times
as long as with one agent (median) and 1.25 times (95th percentile), and when at least 10% of the
memory (1,544 MiB) stays available.

With HTTP:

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

With HTTPS:

| Run | Result | Median | 95th percentile | Least memory available | CPU |
| --- | --- | --- | --- | --- | --- |
| **OpenCode 7** | passes | 1.04 | 1.19 | 11,895 MiB | 57% |
| Tarvik 150 | passes | 1.00 | 1.01 | 11,868 MiB | 39% |
| **Tarvik 300** | passes | 1.05 | 1.18 | 9,309 MiB | 94% |
| Tarvik 300, repeat | passes | 1.06 | 1.19 | 9,271 MiB | 94% |
| Tarvik 330 | fails on time | 1.25 | 1.57 | 8,623 MiB | 99% |

- **All work was done, without errors.** With HTTP, together with one run per agent alone, the agents
  completed 160,839 tasks, and the office server received exactly the recorded calls. This doesn't mean that
  every result is right: in the [recorded runs](2026-12-27-workbench.md), 7 of 69 tasks were wrong
  with Tarvik and 6 with OpenCode, and the test repeats these mistakes.
- **8 OpenCode agents are right at the limit.** One run passed and one failed, with a difference of
  1%. Our rule needs two passes, so we count 7.
- **Memory:** each agent takes about 14 MiB of the server with Tarvik and about 310 MiB with
  OpenCode.
- **The second server was not the limit.** With HTTP, its highest CPU use was 44%, and we allow 80%.

## The numbers for a real model

We also ran both agents with a real model on this server: 7 OpenCode and 10 Tarvik agents. All
1,173 tasks ended without an error, and [about nine of ten results are right](#quality-with-a-real-model).

As with contracts, we give both agents the same CPU: the highest use at which OpenCode still
passes twice. That is 56% of 4 vCPU, or about 2,240m.

| | OpenCode | Tarvik |
| --- | --- | --- |
| CPU of the server per agent, real model | 280m | 14.7m |
| Agents that this CPU allows | 8 | 152 |
| **Agents that we plan with** | **7** | **150** |

- **For OpenCode, we stay at 7,** because 8 agents failed our rule on time.
- **150 is a careful number.** With the mock model over HTTPS, 150 agents used only 39% of the CPU,
  and tasks took as long as with one agent. By the same calculation, those runs would allow about
  180 agents. We use the lower number.
- **300 needs almost the whole CPU.** Nothing is left for a model that behaves differently.
- **150 agents with a real model are not measured.** They would send more than 100 requests per
  second, and our model server can't answer that many.
- **CPU of the server per agent** also includes work outside the container, for example for the
  network. We subtracted what the server uses without agents, about 37m. For contracts, we counted
  only the container, so 265 and 150 aren't calculated in exactly the same way.

## Why HTTPS matters for Tarvik

| CPU | Tarvik, HTTP | Tarvik, HTTPS | Tarvik, real model | OpenCode, HTTP | OpenCode, HTTPS | OpenCode, real model |
| --- | --- | --- | --- | --- | --- | --- |
| Agents | 300 | 300 | 10 | 7 | 7 | 7 |
| Per task | 0.038 s | 0.081 s | 0.084 s | 3.29 s | 3.34 s | 3.63 s |
| Per container | 5.6m | 11.0m | 10.8m | 315m | 318m | 277m |

- **HTTPS doubles the CPU of a Tarvik task,** and then the mock model is close to the real one. Each
  task starts a new process, which reads the list of trusted certificates and opens new connections.
- **For OpenCode, HTTPS changes little,** because its tasks need about 40 times as much CPU.
- **A mock model must use the same protocol as the real one.** For a lean agent, a cost that looks
  small can be half of all its work.

## Quality with a real model

We graded the runs with a real model in the same way as the [earlier runs](2026-12-27-workbench.md).
A task is correct only if the final data is exactly right.

| | Tarvik | OpenCode |
| --- | --- | --- |
| Agents, with 69 tasks each | 10 | 7 |
| **Correct** | **92.8%** of 690 | **90.9%** of 483 |
| Correct per agent, lowest and highest | 62 to 67 | 61 to 66 |
| Harmful: a wrong result, and data changed | 4.8% | 7.9% |
| Two agents of the same kind have the same outcome | 93.6% | 93.4% |

- **We saw no loss of quality with Tarvik.** In the earlier runs, OpenCode was slightly ahead, and
  here Tarvik is. The differences are too small to call one agent better.
- **Tarvik and OpenCode have the same outcome in 91.4% of the tasks,** slightly less than two agents
  of the same kind. OpenCode never solved two tasks that Tarvik solved in 8 and 4 of 10 attempts.
- **Both agents make mistakes that change data.** So changes to real records need a check or an
  approval.
- **This is one model and 69 tasks.** The runs with the mock model say nothing about quality,
  because they repeat recorded steps.

## Predictions

We wrote them down before the runs.

| Prediction | Result |
| --- | --- |
| 10 OpenCode agents with the mock model | **Wrong:** 7. One agent needs more CPU than we expected |
| 400 Tarvik agents with the mock model | **Wrong:** 500 |
| 9 and 280 agents for a real model | **Wrong:** 7 and 150 |
| CPU stops both agents, seen as longer tasks | Right |
| Memory limits neither agent | Right |

## What this doesn't show

- **Other work:** agents that start many programs need more CPU, see the
  [test with databases](2026-12-27-bird.md).
- **Sandboxes:** we didn't repeat this test with OpenShell.
- **Memory spikes:** Tarvik has no shell in this use case, so we didn't force any.
- **Speed:** the mock model answers equally fast for both agents and repeats fixed steps.
