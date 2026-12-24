# Homelab results with the mock model, 2026-12-23

First complete run of the CUAD kit. RHEL 10 server, Podman, one agent at a time,
20 contracts, mock model (2 s delay, 50 tokens per second).

| | Tarvik (`bench`) | OpenCode 2.6.7 | Ratio |
| --- | --- | --- | --- |
| Complete | 20/20 | 20/20 | |
| Peak working set | 14 MiB | 386 MiB | 28x |
| Mean working set | 11 MiB | 215 MiB | 20x |
| CPU, all 20 contracts | 0.56 s | 54.0 s | 96x |
| Average CPU | 2m | 154m | |
| Wall time per contract (median) | 15.7 s | 16.7 s | |

The short runs with two contracts gave a peak of 12 MiB and 402 MiB.

## What we can say

- The memory gap is large and repeats between the runs.
- Requests follow from it: 32 MiB for Tarvik and 496 MiB for OpenCode, before the GLM-5.3 runs (the rule
  is in the [plan](../cuad-benchmark-plan.md)).

## What we cannot say yet

- One run per agent, on one machine, with a mock model.
- OpenCode's CPU is almost the same for short and long contracts, so most of it
  is probably startup. A long-running server would pay this only once.
- Average CPU depends on how long the agents wait. A slower model lowers it.
