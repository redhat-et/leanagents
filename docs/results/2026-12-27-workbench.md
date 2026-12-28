# Office work through an API (WorkBench), 2026-12-27

Our second use case: the agents change records in a calendar, a mailbox, a task board and a
customer list. **Tarvik needs as little as before, about 10 MiB and 14m of CPU. OpenCode needs
the same memory as with contracts, but 31% more CPU.** Both complete about the same share of
the tasks.

These runs measure single agents on a laptop. They don't show how many agents fit on a
server or a cluster.

## Setup

- **Tasks:** 69 of the 690 tasks of [WorkBench](https://github.com/olly-styles/WorkBench),
  one from each template. We chose the rule before the first run.
- **Tools:** 27 functions, for example "search emails" or "update task". Both agents call them
  over MCP on a separate office server.
- **Agents:** Tarvik 0.23.0 has only these tools. OpenCode 2.6.7 also keeps its own tools.
- **Model:** Inkling-2-Small, the same for all runs.
- **Runs:** three per setup, nine agents at the same time, with Podman on a Mac (6 virtual
  CPUs). The [kit](../../bench/workbench/README.md) has all details.

By default, OpenCode uses Code Mode for MCP: the model writes a small program that calls the
tools. We also ran it with Code Mode off.

## Results

Each cell shows the three runs, or the highest value for the peak.

| | Tarvik | OpenCode | OpenCode, Code Mode off |
| --- | --- | --- | --- |
| Correct, of 69 | 61, 63, 62 | 63, 64, 64 | 62, 64, 65 |
| Harmful, of 69 | 6, 3, 5 | 6, 4, 4 | 3, 4, 3 |
| Mean memory | 10, 10, 10 MiB | 237, 237, 238 MiB | 236, 237, 237 MiB |
| Highest peak | 13 MiB | 432 MiB | 469 MiB |
| Average CPU | 14m, 14m, 14m | 227m, 218m, 230m | 232m, 274m, 238m |
| CPU seconds per task (median) | 0.06, 0.07, 0.07 | 1.91, 1.94, 1.92 | 1.81, 1.81, 1.80 |
| First request | 27 KB | 26 KB | 53 KB |

- **The quality is similar.** The differences are too small to call one agent better, and both
  mostly fail in the same tasks. [Later runs on a
  server](2026-12-28-office-density.md#quality-with-a-real-model) gave the same picture.
- **"Harmful" is a strict word here.** It means that the final data is wrong and something
  changed. An additional polite email to a colleague counts.
- **Tarvik's requests are not smaller here.** With contracts, OpenCode's first request was
  about ten times larger. Here, 27 tool descriptions make up most of Tarvik's request, and Code
  Mode keeps them out of OpenCode's.
- **Two Tarvik tasks failed because of one connection timeout each.** Tarvik 0.23.0 doesn't
  retry them. We count both as wrong.

## Compared with contracts

We ran the contract task on the same machine, three times per agent, six agents at the same
time. All 120 contracts were completed.

| Average of three runs | Contracts | Office work | Change |
| --- | --- | --- | --- |
| Tarvik, CPU | 15.7m | 13.9m | -11% |
| OpenCode, CPU | 172m | 225m | +31% |
| Tarvik, mean memory | 11 MiB | 10 MiB | about the same |
| OpenCode, mean memory | 245 MiB | 237 MiB | about the same |

A likely reason for OpenCode's higher CPU is the start of a new process for every task: an
office task takes about 6 seconds and a contract about 14. We didn't measure the start alone.

**The office server does a part of the work.** It uses about 3m of CPU for each agent and 60 MiB
of memory. With it, Tarvik needs about 17m and OpenCode about 228m.

So the numbers of agents that we calculated for a real model on one server, [12 OpenCode or 265
Tarvik](2026-12-27-podman-density.md), are valid for work like the contracts. With office work,
it is [7 OpenCode or 150 Tarvik agents](2026-12-28-office-density.md).

## Predictions

We wrote them down before the runs.

| Prediction | Result |
| --- | --- |
| Tarvik's memory stays near the value for contracts | Right |
| Both agents need more CPU per minute | Right for OpenCode, wrong for Tarvik |
| The share of correct tasks is similar | Right |

## What we changed after the first look

1. **One sentence in the prompt.** The chart tool returns a file name, but the file isn't in the
   agent's container. OpenCode searched its whole disk for it, which cost CPU. The prompt now
   says that files stay on the office server. We changed this before the runs that count.
2. **The grading of one task.** WorkBench rejects the right actions in another order, because
   new records get running numbers. We changed this after we saw the results. Without the
   change, the correct tasks are 60, 62, 61 for Tarvik, the same for OpenCode, and 62, 64, 64
   with Code Mode off.

## Limits

- One model, one machine, and three runs per setup.
- WorkBench is public, so the model may know the tasks. This affects both agents.
- The tasks are short and made from templates. Real office work is less regular.
- The CPU values depend on the processor. Don't compare them with the values from OpenShift
  or from the RHEL server.
