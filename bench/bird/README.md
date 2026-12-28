# BIRD benchmark kit

Runs Tarvik and OpenCode on the same 72 questions about business databases and measures
their CPU and memory use. The agents work through a shell: they explore a database with
`sqlite3`, then write one SQL query that answers the question.

The questions and databases come from
[BIRD Mini-Dev](https://huggingface.co/datasets/birdsql/bird_mini_dev) (CC BY-SA 4.0,
arXiv:2305.03111). We download the update from October 2026 at a fixed commit and don't copy
it into this repository.

## Files

| Path | Purpose |
| --- | --- |
| `prompt.md` | The text around each question, the same for every agent |
| `agents/` | The configuration of each agent |
| `images/` | Each agent's release image with `sqlite3` added |
| `scripts/fetch.py` | Downloads the questions and databases into `data/` |
| `scripts/tasks.py` | Chooses the questions and writes the prompts to `tasks/` |
| `scripts/run-local.sh` | One agent with Podman |
| `scripts/run-agent.sh` | Runs in the container: gives out questions and measures |
| `scripts/grade.py` | Grades the results and prints the summary table |
| `scripts/test_grade.py` | Tests for the scripts |

## Run it

You need Podman, [uv](https://docs.astral.sh/uv/), a model with an OpenAI-compatible API and
5 GB of disk space. The download is 801 MB.

```bash
export LLM_BASE_URL=https://.../v1 LLM_MODEL=... LLM_API_KEY=...
TASK_LIMIT=3 scripts/run-local.sh tarvik     # a short trial
scripts/run-local.sh tarvik                  # all 72 questions
scripts/run-local.sh opencode
```

The first run downloads the data, copies the databases to the Podman volume `bird-db` and
builds the images. Set `VERSION` to use another release
of an agent. Several runs can work at the same time. Delete `tasks/` when you change
`prompt.md`.

To grade a run again, or several runs together:

```bash
uv run scripts/grade.py results/<run> results/<run>
```

## How it works

1. **Each question starts with empty folders** and a new agent session. The databases are
   read-only, and the reference answers are never in the container.
2. **The agent writes its query** to `out/answer.sql`.
3. **An answer is correct** if the query returns the same set of rows as the reference. The
   order of the rows doesn't matter, the order of the columns does. This is BIRD's "execution
   accuracy".

`grade.py` runs the agents' queries itself. A query can only read its own database and stops
after 60 seconds. It needs SQLite 3.54 or later, like the agents: SQLite 3.47 needed minutes
for a query that takes them less than a second. Python 3.14 from `uv` has it.

A `sqlite3` process that still runs after a question is stopped, so that it doesn't use CPU
in the next one. The log then has a line that starts with `@leftover`.

The databases are on a volume and not in a mounted folder. On a Mac, `sqlite3` mostly waits
for a mounted folder, and then the CPU numbers are too low.

## Which questions

Every seventh question, 72 of 500. The questions are sorted by database, so each of the 11
databases gets its share. We fixed this rule before the first run.

## Reading the memory numbers

`sqlite3` runs inside the agent's container, so its CPU and memory count for the agent. The
table has two kinds of memory:

- **Mean and peak MiB** include pages of the database files that Linux keeps in memory.
  Kubernetes counts them too, and our requests use this number.
- **Programs** leaves these pages out. It's the memory of the agent and `sqlite3` alone.

## Differences between the agents

- `sqlite3` comes from each image's own distribution, so the versions differ slightly.
- Tarvik has three tools: a shell, reading files and writing files. OpenCode keeps all of its
  own tools, as in the other use cases.
- Both agents wait 120 seconds for a shell command. For Tarvik this is a setting, its default
  is 30 seconds. After that, Tarvik stops the command, and OpenCode moves it to the
  background. OpenCode ends only when its background commands have ended.
- Tarvik may take 200 steps for one question, and OpenCode has no limit. Both are stopped
  after 10 minutes.

We don't compare our scores with the published ones. Those come from one model request with
the whole schema, and our agents explore the database.

## Tests

```bash
uv run scripts/test_grade.py
```
