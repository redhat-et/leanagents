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

## Status on 2026-12-23

- Phase 1 (homelab, `ssh rhel01`, kit in `~/cuad`) is done, with the mock model
  and with GLM-5.3.
- Peak memory: Tarvik 17 MiB, OpenCode 396 MiB. Requests by our rule: 32Mi and
  10m for Tarvik, 480Mi and 60m for OpenCode.
- The OpenShift scripts (`setup.sh`, `run.sh`, `capacity.py`) were tested only
  with a fake `oc`. Expect small problems on the first real cluster.

## Next steps

The cluster is a temporary ClusterBot cluster on AWS that lives up to 8 hours.
Run everything from `bench/cuad`.

1. Check that `oc whoami --show-server` shows the temporary cluster.
1. Test whether the cluster can reach the GLM-5.3 server. If it can't, skip
   phase 2; the mock model is enough to find K and M.
1. Run `scripts/setup.sh --mock`.
1. Run `CONTRACT_LIMIT=1 scripts/run.sh tarvik 1`, then the same for `opencode`.
1. Run `uv run scripts/capacity.py tarvik=32Mi,10m opencode=480Mi,60m`.
1. Start about 20% more agents than computed, one kind of agent at a time.
   Compare the count that `run.sh` prints with the computed one.
1. Look for killed Pods (`OOMKilled`) and compare the node's memory use with the
   sum of the agents. Each Pod also costs memory outside its container.
1. Write the findings to `docs/results/` before the cluster expires.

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
  `1.` for every item of a numbered list.
