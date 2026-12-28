# Plan: how many agents fit on one server with office work

**Status:** written on 2026-12-27, before the first density run with office work.

## The question

With contracts, one server with 4 vCPU and 16 GiB has room for [12 OpenCode or 265 Tarvik
agents](results/2026-12-27-podman-density.md) with a real model. With [office
work](results/2026-12-27-workbench.md), OpenCode needs 31% more CPU. How many agents fit then?

The rule for "too many agents", the servers, the limits and the steps are the same as in the
[first density plan](podman-density-plan.md). This page has only the differences.

## The work

Each agent does the 69 WorkBench tasks, and each starts with another task. A mock model
answers, so that the model server isn't the limit.

**The mock model repeats real runs.** For contracts, both agents followed the same script. That
doesn't work here, because the agents use tools in different ways: OpenCode's model writes small
programs that call the tools. So each agent gets the tool calls of its own run with the real
model. We use the first run in which all tasks ended normally: run 3 for Tarvik, and run 1 for
OpenCode. `replay.json` has all calls.

| Per agent | Tarvik | OpenCode |
| --- | --- | --- |
| Answers of the model with tool calls | 300 | 374 |
| Answers without tool calls, one per task | 69 | 69 |

**The office server is real.** It runs next to the mock model on the second server, and the agents
call it over MCP. All agents repeat the same calls, so it remembers its answers. A test checks
that they are the same as without this.

## What is different in the rule

1. **All work is done** means: every agent ends all 69 tasks without an error, and the office server
   received exactly the calls of the recorded run (`replay.py check`).
2. **No memory spikes.** Tarvik has no shell in this use case, so the spike test doesn't apply.
3. **The second server** must stay below 80% CPU, as before. It has more to do now.

## From the mock model to a real one

The mock model hid more than half of Tarvik's CPU use with contracts. Here the difference should be
smaller, because the agents do the same steps as with the real model. We measure it on the Mac,
with one agent at a time, and correct the CPU per agent on the server with this factor.

We report two numbers again: the largest number that passes with the mock model, and the
calculated number for a real model.

## Predictions

| | Tarvik | OpenCode |
| --- | --- | --- |
| **Measured number** | **400** | **10** |
| What stops it | CPU, seen as longer tasks | CPU, seen as longer tasks |
| **Calculated for a real model** | **280** | **9** |

- Tarvik's measured number is much lower than the 900 with contracts, because the mock model no
  longer hides its CPU use. This doesn't mean that office work is harder for it.
- The calculated numbers matter for the comparison: about the same for Tarvik, and fewer for
  OpenCode.
- Memory limits neither agent here.
