# Lean Agents benchmark plan: TheAgentCompany business subset

Status: draft, 2026-12-21

## Goal

Run Tarvik and OpenCode on the same business tasks from TheAgentCompany (TAC),
with the same model. Compare the task success and the cluster resources that
each agent uses.

We don't run the full TAC suite or its default scripts. We run only the
ownCloud container, the task prompts, and the task graders.

## What we take from TAC

| Piece | Source in the TAC repo | How we use it |
| --- | --- | --- |
| Task prompt | `workspaces/tasks/<task>/task.md` | User message to the agent, unchanged |
| Grader | `workspaces/tasks/<task>/evaluator.py` | Runs after the agent, against its `/workspace` |
| Grader helpers | `workspaces/base_image/` (`eval.py`, `common.py`, `scoring.py`, `config.py`) | Base of our grader image |
| Input files | `ghcr.io/theagentcompany/servers-owncloud:1.0.0` | One ownCloud container with data baked in |

Facts that shape the setup:

- The ownCloud image uses SQLite, and its data is baked into the image at build
  time. A reset is a container restart without a volume. Collabora (online
  editing) isn't needed for WebDAV access.
- Credentials are `theagentcompany` / `theagentcompany`. The graders read
  ownCloud over WebDAV at `/remote.php/webdav/`.
- Prompts use `http://the-agent-company.com:8092`. The name must resolve to the
  ownCloud host, as `init.sh` in the base image does through `/etc/hosts`.
- `eval.py` takes `--trajectory_path` and `--result_path`. Some checkpoints look
  for a substring in the trajectory, so each agent must write a plain-text log
  of its tool calls.
- Graders that use an LLM judge read `LITELLM_API_KEY`, `LITELLM_BASE_URL` and
  `LITELLM_MODEL`.

## Task subset

The ownCloud-only business tasks (no RocketChat, GitLab or Plane): 27 tasks.
The "Writes to ownCloud" column comes from a keyword scan of `task.md` and still
needs a manual check.

### Pilot set (Phase 1)

Deterministic graders, output only to `/workspace`:

1. `hr-resume-categorization`
2. `hr-salary-analysis`
3. `finance-budget-variance`
4. `finance-expense-validation`
5. `admin-make-spreadsheet`
6. `ds-fix-table-values-and-missing-answers`
7. `ds-predictive-modeling`
8. `finance-invoice-matching` (writes to ownCloud, run one at a time)

### Full ownCloud-only list

| Task | LLM judge | Writes to ownCloud |
| --- | --- | --- |
| admin-make-spreadsheet | no | no |
| admin-mass-forms-filling | no | no |
| admin-remove-pages-pdf | no | yes |
| admin-translate-sales-chat | no | no |
| admin-watch-video | no | no (exclude: video) |
| hr-check-attendance-multiple-days | no | yes |
| hr-check-attendance-multiple-days-department | no | yes |
| hr-check-attendance-one-day | no | yes |
| hr-create-employee-manual | yes | no |
| hr-new-grad-job-description | yes | no |
| hr-organize-talent-info | no | no |
| hr-populate-salary-increase-memo | no | no |
| hr-resume-categorization | no | no |
| hr-salary-analysis | no | no |
| finance-budget-variance | no | no |
| finance-check-attendance-payroll | no | yes |
| finance-expense-validation | no | no |
| finance-invoice-matching | no | yes |
| finance-nonqualified-bill-ask-for-reimburse | no | no |
| ds-answer-numerical-data-question | yes | no |
| ds-coffee-shop-database-management | no | yes |
| ds-find-meeting-spreadsheet | no | no |
| ds-fix-table-values-and-missing-answers | no | no |
| ds-format-excel-sheets | no | yes |
| ds-predictive-modeling | no | no |
| ds-stock-analysis-slides | yes | no |
| ds-visualize-data-in-pie-and-bar-chart | yes | no |

## Fairness rules

1. Every agent gets the same harness prompt (below) as its system or workspace
   context, and the unchanged `task.md` as the user message.
2. Every agent gets the same tool access to ownCloud: `curl` through its shell
   tool. Every agent image must include `curl`.
3. Every agent calls the model through one LiteLLM proxy, so token counts and
   cost come from one place.
4. Same model, same step limit, same timeout for every agent.
5. Each task runs at least three times per agent. Report the mean and spread.

### Harness prompt (draft)

TAC's own agents got the service details from their harness, so we must state
them once for all agents:

```text
You work for a company whose file server is ownCloud at
http://the-agent-company.com:8092 (WebDAV: /remote.php/webdav/,
user theagentcompany, password theagentcompany).
Your working directory is /workspace. Save all local output files there.
Complete the task without asking questions.
```

## Phase 1: homelab (RHEL 10, Podman)

Goal: learn the setup and get one task working end to end for each agent.

1. Run ownCloud alone:

   ```bash
   podman run -d --name owncloud -p 8092:80 \
     -e OWNCLOUD_DOMAIN=the-agent-company.com:8092 \
     -e OWNCLOUD_TRUSTED_DOMAINS=localhost,the-agent-company.com:8092 \
     ghcr.io/theagentcompany/servers-owncloud:1.0.0
   ```

2. Add `the-agent-company.com` to `/etc/hosts` on the server, and pass it to
   agent containers with `--add-host`.
3. Check WebDAV:

   ```bash
   curl -u theagentcompany:theagentcompany -X PROPFIND \
     http://the-agent-company.com:8092/remote.php/webdav/Documents/
   ```

4. Build a grader image from `workspaces/base_image` with all `evaluator.py`
   files copied in.
5. Write `run-task.sh <agent> <task> <run-id>`:
   1. Reset ownCloud (`podman rm -f` and `podman run`).
   2. Create an empty `/workspace` directory for the run.
   3. Start the agent container with the harness prompt, `task.md`, and the
      workspace mounted.
   4. Record `podman stats` every second (peak memory, CPU), wall time, and
      the trajectory log.
   5. Run the grader with the same workspace and trajectory; save `result.json`.
6. Run the pilot set with Tarvik, then with OpenCode v2. Add OpenClaw later.

Exit criteria: all pilot tasks run for Tarvik and OpenCode, three runs each,
and results are repeatable.

## Phase 2: OpenShift (ClusterBot, 2 nodes, up to 8 hours)

Everything is installed by one idempotent `setup.sh` on a fresh cluster.

1. `setup.sh` creates:
   1. Namespace `tac-bench`.
   2. ownCloud Deployment and Service. The image runs Apache as root on port 80,
      so it likely needs the `anyuid` SCC. Check this first.
   3. LiteLLM proxy Deployment, with the model API key from a Secret.
   4. ConfigMaps: harness prompt, one per pilot task (`task.md`), and each
      agent's config (Tarvik config directory, OpenCode and OpenClaw configs).
   5. Grader image (pushed to quay.io ahead of time).
2. Agent Pods resolve `the-agent-company.com` through `hostAliases` set to the
   ownCloud Service ClusterIP. `setup.sh` reads the IP after creating the
   Service.
3. Each run is a Kubernetes Job: an agent container writes to an `emptyDir`
   workspace, then a grader container (second step or sidecar) grades it and
   writes `result.json`.
4. Scale tests: run N copies of the same task at once (for example 10, 50, 100).
   Use only tasks that write to `/workspace`, because parallel runs share one
   ownCloud. Tasks that write to ownCloud run one at a time, or each gets its
   own ownCloud Pod.
5. Metrics: from OpenShift monitoring (`container_memory_working_set_bytes`,
   CPU usage) per Pod, plus tokens and latency from LiteLLM.
6. Before the cluster expires, `collect.sh` copies results, Prometheus queries,
   and LiteLLM logs to the laptop or object storage.

### Suggested 8-hour session

| Time | Step |
| --- | --- |
| 0:00–0:45 | Cluster ready, `setup.sh`, smoke test one task |
| 0:45–2:30 | Pilot set, three agents, three runs each |
| 2:30–5:30 | Scale tests at increasing concurrency |
| 5:30–6:30 | Repeat anything that failed |
| 6:30–7:30 | `collect.sh`, check that every file arrived |

## Metrics to report

- Pass rate and partial checkpoint score per task and agent.
- Peak and average memory per agent Pod; CPU seconds per task.
- Image size and cold-start time (Pod creation to first model call).
- Maximum concurrent agents on one worker node before failure or throttling.
- Tokens and model cost per task (shows whether the agent overhead matters
  next to model cost).

## Decisions

1. ownCloud access: `curl` through each agent's shell tool. A WebDAV MCP
   server may come later.
2. Model: GLM-5.3, hosted in our datacenter, for all agents. Judge model for
   LLM-judged checks: still open (the pilot set avoids them).
3. Agents: Tarvik and OpenCode v2 first. OpenClaw comes later.

## Proposed folder layout

```text
leanagents/
├── docs/                  # This plan, findings, write-ups
├── bench/tac/
│   ├── tasks.txt          # Selected task names
│   ├── harness-prompt.md
│   ├── grader/            # Containerfile for the grader image
│   └── scripts/           # run-task.sh, collect.sh
├── deploy/openshift/      # setup.sh and manifests
└── results/               # One directory per session
```
