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
| `docs/reference-architecture.md` | Which components to choose, and which combinations we tested |
| `docs/openshell-plan.md` | The plan for the OpenShell measurement, done |
| `docs/podman-density-plan.md` | The plan for the density test on one server, done |
| `docs/office-density-plan.md` | The plan for the density test with office work, done |
| `docs/waiting-agents-plan.md` | The plan for agents that mostly wait, done |
| `docs/results/` | One file per finished set of runs |
| `bench/cuad/` | The benchmark kit; its `README.md` has all commands |
| `bench/workbench/` | The second use case: office work through an API (MCP) |
| `bench/bird/` | The third use case: questions about databases through a shell |
| `bench/*/results/` | Raw output, not in Git |
| `patches/` | Tarvik patches, already merged as PRs 151, 152 and 153 |

## Status on 2026-12-29

- The homelab runs and the OpenShift runs are done. Results are in
  `docs/results/`.
- The claim: 24 OpenCode or 400 Tarvik agents on two workers, with room for memory
  spikes. 423 Tarvik agents is the measured maximum, and 144 the number if the peak
  is reserved for every agent. For OpenCode, the full spike test ran 23 agents; 24 is
  from a short repeat without a spike count.
- With each agent in an OpenShell sandbox: 18 OpenCode or 156 Tarvik agents. CPU requests are
  the limit. See `docs/results/2026-12-26-openshift-openshell.md`.
- On one server with Podman and a mock model, with memory spikes: 18 OpenCode or 900 Tarvik
  agents, and 18 or 270 with OpenShell. For a real model we calculate 12 or 265, and 11 or 123
  with OpenShell. Always say which of these numbers you use. See
  `docs/results/2026-12-27-podman-density.md`.
- Office work through an API (WorkBench), single agents on a Mac: Tarvik needs the same CPU and
  memory as with contracts, OpenCode 31% more CPU. See
  `docs/results/2026-12-27-workbench.md`.
- Office work on one server with Podman: 7 OpenCode or 150 Tarvik agents for a real model. With a
  mock model over HTTPS, 7 or 300. Runs over plain HTTP (500 Tarvik) hide half of Tarvik's CPU use.
  So 12 or 265 are valid only for work like contracts. See `docs/results/2026-12-28-office-density.md`.
- Agents that mostly wait, one office task every 2 minutes: 42 OpenCode or 800 Tarvik agents on
  one server. Memory is the limit. More than 40 OpenCode agents need a higher inotify limit.
  See `docs/results/2026-12-29-waiting-agents.md`.
- Questions about databases through a shell (BIRD), single agents on a Mac: same memory as with
  contracts, but about 60% more CPU for Tarvik and 26% more for OpenCode, without one very slow
  query per OpenCode run. See `docs/results/2026-12-27-bird.md`.
- Requests are the average use, and limits are higher. The rule is in the plan.
- The number of agents depends on the model. Four models are compared in
  `docs/results/2026-12-24-openshift-models.md`.
- New runs use Tarvik's release image, 0.23.1 or later. It is hardened.

## Next steps

1. Decide whether the density test also needs the questions about databases.
2. Confirm the numbers for one server with a real model.

For OpenShell runs, use the public images `quay.io/panni/clerk-tarvik:0.23.0` and
`quay.io/panni/clerk-opencode:2.6.7`. Build them again when the prompt, the contracts or
`run-agent.sh` change.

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
