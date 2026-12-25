# Homelab results with GLM-5.3, 2026-12-23

RHEL 10 server, Podman, one agent at a time, 20 contracts, three runs per agent.
Model: GLM-5.3 on a shared server. Output limit: 8,192 tokens.

| Agent | Run | Complete | Peak MiB | Mean MiB | CPU, whole run | Average CPU | Wall per contract (median) | Quotes found |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Tarvik | 1 | 20/20 | 16 | 14 | 3.8 s | 3.8m | 34 s | 147/156 |
| Tarvik | 2 | 20/20 | 17 | 14 | 4.8 s | 1.9m | 65 s | 146/160 |
| Tarvik | 3 | 20/20 | 18 | 14 | 3.6 s | 3.6m | 34 s | 148/158 |
| OpenCode | 1 | 20/20 | 396 | 210 | 93.7 s | 32m | 93 s | 143/153 |
| OpenCode | 2 | 18/20 | 399 | 215 | 88.4 s | 54m | 62 s | 128/142 |
| OpenCode | 3 | 18/20 | 380 | 217 | 88.1 s | 54m | 68 s | 127/142 |

## Findings

- **Memory:** OpenCode's median peak is 23 times Tarvik's (396 and 17 MiB). The
  peaks are close to those with the mock model.
- **CPU:** OpenCode uses about 22 times more CPU time for a run.
- **Requests** by the rule in the [plan](../cuad-benchmark-plan.md): 32 MiB and
  10m for Tarvik, 480 MiB and 60m for OpenCode.
- **The agents did the work:** 93% of Tarvik's quotes and 91% of OpenCode's
  appear in the contracts. The [later runs](2026-12-24-openshift-models.md#quality)
  also check the quotes against CUAD's labels.

## Caveats

- **Four OpenCode tasks failed** (contracts 02 twice, 11 and 15). The model
  reached the output limit three times in a row, and OpenCode stopped. Tarvik
  had no failed task with the same limit. We don't know the reason, so this is
  not a result about reliability. The kit now allows 16,384 tokens.
- **Don't compare wall times.** The model server was slow from the end of
  OpenCode's first run to the start of Tarvik's second run. Single contracts
  took up to 702 s there.
- Several short runs were stopped by hand and are not included.
