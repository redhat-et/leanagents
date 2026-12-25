# Four models with 10 agents each, 2026-12-24

The number of agents that fit on a cluster depends on the model, and not only on
the agent runtime. We ran Tarvik and OpenCode with four models on the cluster of
the [density test](2026-12-24-openshift-inkling.md): 10 agents of each kind, side
by side, 20 contracts per agent.

## How many agents fit

The requests follow the rule in the [plan](../cuad-benchmark-plan.md). All numbers
in this table are computed, not measured, for the cluster without the mock server.
We tested the calculation once, with the requests for Inkling and with the mock
server on the cluster: it gave 24 and 423 agents, and so did the measurement.

Rows marked with * come from an incomplete run. They are estimates, so don't
compare them with the other rows.

| Model | OpenCode request | OpenCode agents | Limit | Tarvik request | Tarvik agents | Limit |
| --- | --- | --- | --- | --- | --- | --- |
| Inkling-2-Small | 448 MiB, 200m | 26 | CPU | 32 MiB, 10m | 424 | Pods per node |
| Ergo * | 432 MiB, 170m | 30 | CPU | 32 MiB, 10m | 424 | Pods per node |
| Muse Spark | 448 MiB, 70m | 36 | Memory | 64 MiB, 10m | 258 | Memory |
| GLM-5.3 (OpenCode *) | 432 MiB, 80m | 37 | Memory | 32 MiB, 10m | 424 | Pods per node |

- **A slower model lets more OpenCode agents fit.** With Muse Spark, the agents
  waited longer than with Inkling, so their average CPU was lower: 36 agents fit
  instead of 26. Both runs are complete.
- **A model can also change the memory.** Muse Spark started a package manager in
  Tarvik's container, see below.

## Results

| Model | Agent | Valid answers | Ended with an error | Peak MiB | CPU s per contract | Median s per contract |
| --- | --- | --- | --- | --- | --- | --- |
| Inkling-2-Small | Tarvik | 200/200 | 0 | 15 | 0.17 | 27 |
| Inkling-2-Small | OpenCode | 200/200 | 0 | 350 | 4.48 | 21 |
| Ergo | Tarvik | 176/200 | 1 | 15 | 0.17 | 25 |
| Ergo | OpenCode | 123/200 | 0 | 343 | 4.30 | 25 |
| GLM-5.3 | Tarvik | 200/200 | 1 | 15 | 0.19 | 35 |
| GLM-5.3 | OpenCode | 197/200 | 3 | 342 | 5.20 | 61 |
| Muse Spark | Tarvik, 32 MiB limit | 142/200 | 4 agents killed | 17 | 0.33 | 91 |
| Muse Spark | Tarvik, 256 MiB limit | 200/200 | 0 | 30 | 0.34 | 103 |
| Muse Spark | OpenCode | 200/200 | 0 | 342 | 6.05 | 98 |

Peak MiB is the median of the 10 agents. The requests use the highest one.

- **Ergo: 101 of 400 answer files are not valid JSON.** The model often doesn't
  escape quotation marks inside an answer. It happens with both runtimes, and the
  agents reported success. After escaping these marks, all 101 files are valid. We
  did this only as a check and count the files as failures.
- **GLM-5.3: all four errors are in contract 02.** With OpenCode, the model reached
  the output limit three times in a row. With Tarvik, one agent used all 40 steps,
  but had already written a valid answer.
- **Muse Spark: 4 of 10 Tarvik agents were killed for lack of memory.** Tarvik used
  about 10 MiB. The model also ran `apk`, the package manager of the image, to
  install Python, and `apk` needed 17 to 20 MiB. We repeated the run with a limit
  of 256 MiB: the highest peak was 44 MiB, which gives a request of 64 MiB.

## Quality

The columns are explained in the [results with
Inkling](2026-12-24-openshift-inkling.md#quality). Only valid answers count, so the
rows marked with * leave out the contracts that failed.

| Model | Agent | Labeled clauses found | Quotes that match | Answers where CUAD marks nothing | Tarvik and OpenCode agree whether there is a clause |
| --- | --- | --- | --- | --- | --- |
| Inkling-2-Small | Tarvik | 97.8% | 95.3% | 52.0% | 96.3% |
| Inkling-2-Small | OpenCode | 97.8% | 94.9% | 51.3% | |
| Ergo | Tarvik * | 97.8% | 93.3% | 47.5% | 94.9% |
| Ergo | OpenCode * | 97.6% | 92.8% | 48.1% | |
| GLM-5.3 | Tarvik | 98.2% | 95.5% | 43.1% | 97.1% |
| GLM-5.3 | OpenCode * | 98.4% | 95.5% | 42.5% | |
| Muse Spark | Tarvik, 256 MiB limit | 96.0% | 93.2% | 38.6% | 96.7% |
| Muse Spark | OpenCode | 95.8% | 92.8% | 37.0% | |

With the same model, both agents have almost the same scores. The differences
between the models are small too, and we didn't test whether they are more than
chance.

## Which tools the agent needs

These extra runs change Tarvik's tools, image or prompt, so don't compare them with
OpenCode. All use Muse Spark, 10 agents and a limit of 256 MiB. The Alpine image is
our old development image. The hardened image is built like the release: it has
`jq`, but no package manager and no `grep`, `sed` or `awk`.

| Run | Contracts per agent | Valid answers | Highest peak | Request | Agents that fit |
| --- | --- | --- | --- | --- | --- |
| Alpine, with shell tool | 20 | 200/200 | 44 MiB | 64 MiB | 258 |
| Alpine, file tools only | 20 | 200/200 | 15 MiB | 32 MiB | 424 |
| Hardened, with shell tool, short hint | 20 | 200/200 | 28 MiB | 48 MiB | 344 |
| Hardened, with shell tool, full tool list | 8 | 80/80 | 20 MiB | 32 MiB | 424 |

"File tools only" means that Tarvik's config doesn't enable the `exec` tool. The
image still has a shell.

- **The agent did the same job without the shell tool**: 93% of its quotes match
  in both runs, with a third of the peak memory.
- **Without a package manager, the peak was lower, but the shell still adds memory.**
  Two agents reached 26 and 28 MiB, probably because the model searched whole
  contracts with `jq`, as `grep` was missing. The other eight stayed below 22 MiB.
  The run with the full tool list was shorter, so it may have missed such a peak.
- **A tool list in the prompt reduced the failed calls, but saved no work.** On the
  same 40 contracts, 16% of the shell calls used a missing command with the short
  hint, and 7% with the full list. The number of model calls per contract stayed
  the same (13.6 and 14.1), and the output tokens did too (8,964 and 10,040).
- **The missing commands were mostly `sed` and `grep`.** Both will be part of the
  release image.

## Caveats

- One run per model and agent, and one kind of task.
- **Don't compare the times between models or runs.** The model servers are shared,
  and their speed changed during the day. The runs on the hardened image took about
  60% longer than those on Alpine, but produced only about 10% more output tokens,
  so the server is the likely cause.
- The runs of OpenCode with GLM-5.3, and of both agents with Ergo, are incomplete.
  The numbers of agents that fit are less certain there.
- All runs except the ones marked "Hardened" use the Alpine image of Tarvik.
