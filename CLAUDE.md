# Lean Agents benchmark

## Goal

Complete this sentence with measured numbers: "On this cluster, you can run K
agents with OpenCode and M agents with Tarvik." Tarvik
(<https://github.com/redhat-et/tarvik>, local copy in `~/work/tarvik`) is our
lean agent runtime in Go.

Kubernetes places Pods by their requests, so we measure what each agent needs
and request that. We compare runtimes, not models.

## Where things are

| Path | Content |
| --- | --- |
| `docs/cuad-benchmark-plan.md` | The plan, fairness rules and phases. Read it first. |
| `docs/results/` | One file per finished set of runs |
| `bench/cuad/` | The benchmark kit; its `README.md` has all commands |
| `bench/cuad/results/` | Raw output, not in Git |
| `patches/` | Tarvik patches, already merged as PRs 151, 152 and 153 |

## Status on 2026-12-24

- The homelab runs and the OpenShift runs are done. Results are in
  `docs/results/`.
- Density with Inkling's requests: 24 OpenCode and 423 Tarvik agents on two
  workers. Computed and measured counts match.
- The number of agents depends on the model. Four models are compared in
  `docs/results/2026-12-24-openshift-models.md`.
- Tarvik's runs used its Alpine development image. The release image is hardened.
  Use an image that is built like the release in new runs.

## Next steps

1. Repeat the density test with the hardened image of Tarvik.
2. Measure what OpenShell adds per agent and per node, for both agents.
3. Add a second use case that needs a shell or an API.

Don't edit `scripts/` while a run is using them: bash reads a script while it
runs. Traces are lost when a Pod ends, so save them during the run.

## Rules

- Change the workload, limits or requests for all agents or for none.
- Requests follow the rule in the plan. Don't tune them for a better result.
- Compare only complete runs. Report failures, also when they affect Tarvik.
- Don't claim that Tarvik is faster or more reliable. The data doesn't show it.
- Say when a limit is a setting and not the hardware, for example the default of
  250 Pods per node, which Tarvik probably reaches first.
- Never write the model API key to a file, a log or a command line. It comes from
  the environment variable `LLM_API_KEY`.
- `run-agent.sh` runs in images without `grep`, `sed` or `awk`. Use only shell
  built-ins and coreutils there.
- Scripts must also work with bash 3.2 on macOS. Use `uv` for Python.
- Markdown: sentence case headings, blank lines around lists and code blocks,
  numbered lists as `1.`, `2.`, `3.`.
