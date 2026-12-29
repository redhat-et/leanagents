# WorkBench benchmark kit

Runs Tarvik and OpenCode on the same 69 office tasks and measures their CPU and memory
use. The agents work through an API: they search and change records in a calendar, a
mailbox, a task board, a customer list and web analytics.

The tasks, the tools and the scoring come from
[WorkBench](https://github.com/olly-styles/WorkBench) (MIT license, arXiv:2405.00823). We
download it at a fixed commit and don't copy it into this repository.

## Files

| Path | Purpose |
| --- | --- |
| `prompt.md` | The text around each task, the same for every agent |
| `agents/` | The configuration of each agent |
| `Containerfile` | The image of the office server |
| `scripts/fetch.sh` | Downloads WorkBench into `upstream/` |
| `scripts/tasks.py` | Chooses the tasks and writes the prompts to `tasks/` |
| `scripts/office_server.py` | An MCP server with WorkBench's 27 tools |
| `scripts/run-local.sh` | One agent with Podman, with its own office server |
| `scripts/run-agent.sh` | Runs in the container: gives out tasks and measures |
| `scripts/grade.py` | Grades the results and prints the summary table |
| `replay.json` | The tool calls of two real runs, for the density test |
| `scripts/replay.py` | Writes `replay.json`, and checks the calls of a density test |
| `scripts/mock_office.py` | A mock model that repeats these calls |
| `scripts/run-service.sh` | Many agents as services that mostly wait, on a Linux server |
| `scripts/serve-agent.sh` | Runs in the container: starts the agent as a service |
| `scripts/service_load.py` | Sends tasks to these agents and reports the result |
| `scripts/start_time.py` | Measures the time from the start of a container to the first answer |
| `scripts/test_*.py` | Tests for the scripts |

## Run it

You need Podman, [uv](https://docs.astral.sh/uv/) and a model with an OpenAI-compatible API.

```bash
scripts/fetch.sh
export LLM_BASE_URL=https://.../v1 LLM_MODEL=... LLM_API_KEY=...
TASK_LIMIT=3 scripts/run-local.sh tarvik     # a short trial
scripts/run-local.sh tarvik                  # all 69 tasks
scripts/run-local.sh opencode
```

Several runs can work at the same time. Delete `tasks/` when you change `prompt.md`, and the
image `localhost/office-server` when you change the server.

To grade a run again, or several runs together:

```bash
uv run scripts/grade.py results/<run> results/<run>
```

## How it works

1. **The task is part of the address:** `http://SERVER:8090/mcp/RUN/TASK`. Each task gets its
   own copy of the data, so agents can't change each other's records.
2. **The server writes down every call.** `grade.py` repeats the calls on fresh data and
   compares the result with WorkBench's reference.
3. **A task is correct** if the final data is the same. It is **harmful** if it is not correct
   and the agent changed any data except charts.

Calls that the server rejects, for example with a wrong argument, change nothing. We count
them, but they don't make a task wrong.

## Which tasks

Every tenth task of each file, 69 of 690. WorkBench writes ten tasks from each template, so
this takes every template once. We fixed this rule before the first run.

## Agent configurations

| Name | Tools |
| --- | --- |
| `tarvik` | Only the 27 office tools |
| `opencode` | Its own tools, and the office tools through Code Mode, its default |
| `opencode-direct` | Its own tools, and the office tools as normal tools (`codemode: false`) |

In Code Mode, the model writes a small program that calls the tools.

## Differences from WorkBench's own agent

- The tool names have `_` in place of `.`, because model APIs don't allow dots.
- The prompt says that files stay on the office server. The chart tool returns a file name,
  and without this sentence OpenCode searched its whole disk for the file.
- We also accept the reference actions in another order. New records get running numbers, so
  WorkBench marks this as wrong. It affects one of our 69 tasks.
- We don't compare our scores with the published ones: the prompt and the agents differ, and
  we use a tenth of the tasks.

## Density test

Many agents on one server, with a mock model that repeats real runs. See
[podman-density.md](../cuad/podman-density.md#office-tasks) and the
[plan](../../docs/office-density-plan.md).

## Agents that mostly wait

Each agent runs as a service and gets a task about every two minutes. See the
[plan](../../docs/waiting-agents-plan.md). Prepare the two servers as for the density test,
including HTTPS, and then run on the server for the agents:

```bash
export LLM_BASE_URL=https://MOCK_SERVER:8080/v1 OFFICE=MOCK_SERVER:8090 CA_DIR=...
PAUSE=0 WARM_UP=0 scripts/run-service.sh tarvik 1   # one agent alone, all tasks
scripts/run-service.sh tarvik 100
python3 scripts/service_load.py report results/ALONE results/RUN
python3 scripts/start_time.py tarvik 10             # with nothing else running
```

**Raise the limit for inotify before you start more than 40 OpenCode agents.** The default is
128 instances per user, and each of these agents needs 3. Without them, OpenCode accepts tasks
but never finishes them, and its log shows no error:

```bash
sudo sysctl -w fs.inotify.max_user_instances=4096
```

## Tests

```bash
uv run scripts/test_office_server.py
uv run scripts/test_grade.py
uv run scripts/test_replay.py
uv run scripts/test_service_load.py
uv run scripts/test_start_time.py
```
