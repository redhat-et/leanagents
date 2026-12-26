# Plan: what OpenShell adds per agent and per node

**Status:** done on 2026-12-26. The [results](results/2026-12-26-openshift-openshell.md) have
the measured numbers. This page keeps the expectations and predictions as we wrote them
before the runs. It is based on OpenShell 0.1.14.

## The question

Complete this sentence with measured numbers: "On this cluster, you can run K agents
with OpenCode or M agents with Tarvik, each in an OpenShell sandbox."

Without OpenShell, the numbers are in the [results](results/). A sandbox controls
which files, programs and hosts an agent can use. We want to know what that control
costs, and whether lean agents stay lean with it.

## What we expect

OpenShell can place its supervisor, the process that enforces the policy, in two ways
that matter here:

| Setup | Pods per agent | Extra Pods per node |
| --- | --- | --- |
| Dedicated supervisor (default) | 2: workload and supervisor | none |
| Shared supervisor per node (`supervisor_topology: node`, experimental) | 1 | 1 |

There is also a small runtime process inside the workload container. The gateway and
the Agent Sandbox controller run once per cluster.

This leads to three expectations that the test can prove wrong:

1. **With dedicated supervisors, Tarvik drops to about half**, to about 210 agents.
   Pod slots limit Tarvik, and each agent now needs two.
2. **With a shared supervisor, Tarvik stays close to 400.** Memory or CPU may become
   the limit instead of Pod slots. The OpenShell documentation suggests 768 MiB and
   250m CPU for 128 sandboxes, which is about 1.2 GiB and 400m for 200 sandboxes on
   a node.
3. **OpenCode changes less**, because CPU limits it and not the number of Pods.

**What happened:** expectation 3 was right, and expectation 2 was wrong: only 156 Tarvik agents
fit with a shared supervisor. With dedicated supervisors, it was 157, below the 210 of
expectation 1. In both setups, the limit is the requested CPU and not the Pod slots.

## Rules for a fair comparison

1. Both agents get the same OpenShell setup, policy and tasks. The policies differ
   only in the path of the agent's program.
2. Requests and limits follow the [main plan](cuad-benchmark-plan.md). The memory of
   the runtime process in the workload container counts as part of the agent.
3. **Supervisors get requests by the same rule.** By default, OpenShell sets none for
   them, so the scheduler would treat them as free. That would make the result look
   better than it is.
4. The runs with and without OpenShell use the same images on the same cluster.
5. We report failures and settings that we had to change.

## Step 1: rehearsal on a laptop

A local cluster with `kind` is enough to find most configuration errors, and it costs
nothing. Start with the mock model, so no key is needed.

1. Install Agent Sandbox and the OpenShell chart 0.1.14, with
   `workspace_volume: empty_dir`, so that no sandbox needs its own disk.
2. Build one image per agent from the released image, plus the contracts, the prompt,
   the agent's configuration and `run-agent.sh`. A sandbox can't mount our config
   maps.
3. Write the policy and check it with `openshell policy lint`.
4. Run one contract with each agent, first with a dedicated and then with a shared
   supervisor.
5. Start several sandboxes with `run-openshell.sh`. It saves the same files as `run.sh`,
   so that `report.py` works without changes.

The rehearsal must answer these questions:

| Question | Why it matters |
| --- | --- |
| Can `run-agent.sh` read `/sys/fs/cgroup` in the sandbox? | It measures memory and CPU there. The policy has to allow it. |
| Can we set a request of 32 MiB and a limit of 128 MiB? | `--memory` sets both to the same value. The driver configuration has separate fields, but an administrator has to allow it. |
| Can a `LimitRange` give the dedicated supervisors their requests? | OpenShell 0.1.14 has no setting for them. |
| Does the runtime process fit into 32 MiB together with Tarvik? | If not, the request grows for both agents by the rule. |
| Do both agents trust the certificate that OpenShell uses to inspect HTTPS? | Without it, calls to the real model fail. |
| Where does the output of the agent go? | We need it for the report. |

**Answers from the rehearsal on 2026-12-25.** Both agents finished one contract with the
mock model in both setups:

| Question | Answer |
| --- | --- |
| Reading `/sys/fs/cgroup` | Works when the policy lists it as read-only |
| Request of 32 MiB, limit of 128 MiB | Works through the driver configuration, with `allow_driver_config: true` |
| `LimitRange` for dedicated supervisors | Works: a new supervisor got the default request |
| Runtime process and Tarvik in 32 MiB | Yes with the mock model: the highest sample was 11 MiB for the whole container |
| Certificate for HTTPS | Both agents accept it |
| Output of the agent | In the log of the workload Pod, so `report.py` can use it |

Other things that we saw, each from a single small test and not a result:

- A dedicated supervisor used about 18 MiB. A shared supervisor used about 11 MiB without
  agents and 25 MiB with two.
- A sandbox Pod keeps running after the agent ends, and holds its Pod slot and its
  requests until somebody deletes the sandbox.
- After the first installation, the gateway's certificate didn't match its CA. The cause:
  `openshell gateway add --local` replaces the certificates in the configuration directory
  with those of an OpenShell installation on the same computer. Copy the certificates of the
  cluster after this command.
- The name of a sandbox can have at most 19 characters.
- When an agent is killed for lack of memory, OpenShell deletes its Pod and its log at once.
- A sandbox that waits longer than 30 minutes for a place becomes an error by default,
  according to the documentation. Long density runs need a higher limit.

**Both scripts work on `kind`:** `run-openshell.sh` ran 30 Tarvik agents with a shared
supervisor, and all had a valid answer. It also handled killed agents and a full node.

**Go to step 2 only when both agents finish a contract in both setups.** `kind` can't
test the OpenShift security rules, the node limit of 250 Pods, or realistic memory
use, because the laptop has another processor architecture.

## Step 2: installation on OpenShift

1. Use a cluster like the last one: two m7i.xlarge workers, OpenShift 4.22.
2. Install the Agent Sandbox operator from the Red Hat catalog (channel `stable`,
   1.0.1 on 2026-12-25). It serves the API version `v1beta1`, which OpenShell
   supports.
3. Install the chart with the values from the rehearsal and
   `ci/values-openshift-scc.yaml` from the chart's source.
4. Check that sandbox Pods run without extra privileges, and that a sandbox can't
   reach a host that the policy doesn't allow.
5. Pull all images on both workers before the first run. Otherwise the start of
   hundreds of Pods can hit the pull limit.

**What we learned on the cluster:**

- **A shared supervisor can look ready too early.** After an upgrade, Kubernetes showed it as
  ready about 90 seconds before the gateway accepted it. Wait for `gateway accepted the
  supervisor host` in its log.
- **Waiting sandboxes are deleted after five minutes by default.** For density tests, raise
  `runtime_bootstrap_grace_seconds`, `sandbox_attach_request_timeout_seconds` and
  `image_preparation_timeout_seconds` of the gateway, and
  `OPENSHELL_ATTACH_REQUEST_TIMEOUT_SECONDS` of the shared supervisors.
- **`oc port-forward` to the gateway can end at any time.** One plain HTTP request from another
  program was enough. Run it in a loop, on a port that nothing else uses.

**Stop after 45 minutes** if no agent finishes a contract. Save the logs and return to
step 1.

## Step 3: cost per agent

Run 10 agents of each kind with the real model and all 20 contracts, one run at a
time:

| Run | Tarvik | OpenCode |
| --- | --- | --- |
| Without OpenShell | 10 agents | 10 agents |
| Dedicated supervisor | 10 agents | 10 agents |
| Shared supervisor per node | 10 agents | 10 agents |

Record for each run:

- memory and CPU of the workload container, the supervisor, the gateway and the
  Agent Sandbox controller
- memory of the whole node, with `node_usage.py`
- valid answers, errors and the quality score, to see whether the policy blocks
  something that the agent needs

A shared supervisor also needs memory without any agent. Measure it with 0, 10, 50 and
100 idle sandboxes, to separate the fixed part from the part per agent.

**The key for the model** goes into an OpenShell provider and never into a file, a
command line or `--env`.

## Step 4: how many agents fit

1. Set the requests from step 3 and compute the numbers with `capacity.py`, extended
   by the Pods and the requests of the supervisors.
2. Write the predictions down before the run.
3. Delete all sandboxes of step 3 and of earlier runs, and check that their Pods are gone.
   A sandbox holds its Pod slot and its requests until somebody deletes it.
4. Start about 20% more agents than computed, with the mock model, for both agents and
   both setups.
5. Repeat the run with the shared supervisor with forced memory spikes.

The default limit of a shared supervisor is 300 sandboxes per node, above the 250 Pods
of a node.

**Predictions, written on 2026-12-26 before the first run.** The requests follow the rule and
come from the runs of step 3:

| | Tarvik | OpenCode |
| --- | --- | --- |
| Mean per agent, both setups | 32.5 MiB, 14.1m CPU | 233 MiB, 232m CPU |
| Request per agent | 48 MiB, 20m CPU | 240 MiB, 240m CPU |
| Request of a dedicated supervisor | 32 MiB, 10m CPU | 32 MiB, 10m CPU |
| Request of a shared supervisor | 720 MiB, 800m CPU | 112 MiB, 90m CPU |
| **Agents with a shared supervisor** | **156** | **18** |
| **Agents with dedicated supervisors** | **157** | **18** |
| Without OpenShell, today's requests | 421 | 22 |

- CPU requests limit every number with OpenShell, and not memory or Pod slots.
- The memory of an agent includes 12 MiB for OpenShell's own program, which it copies into
  memory in every Pod.
- The numbers include the mock server (500m CPU) and the gateway (110m CPU, 224 MiB).
- We start 20% more agents than predicted, and raised OpenShell's time limits for waiting
  sandboxes to two hours. With the default of 300 seconds, it would delete the waiting ones.

## Step 5: what each level of control can stop

OpenShell is not the only way to limit an agent, and it can be more than a task needs.
We compare three levels, all with Tarvik:

1. **No shell:** the agent gets only `read_file` and `write_file`, and no `exec`.
2. **Shell, limited by the platform:** `exec`, the hardened image, and the security
   settings and network rules of OpenShift.
3. **Shell in OpenShell:** the same image with an OpenShell policy.

The test ran on `kind` on 2026-12-25, with the same result three times in a row, and on
OpenShift on 2026-12-26, with the same result again. At level 2, a network rule allows only the
model and DNS:

| The agent tries to | 1. No shell | 2. Shell and platform | 3. Shell and OpenShell |
| --- | --- | --- | --- |
| Run a program from the image | No | Yes | Yes, but see below |
| Run a program that it copied to `/tmp` | No | Yes | Yes |
| Read `/etc/passwd` with `read_file` | No | No | No |
| Read `/etc/passwd` with a command | No | Yes | Yes, `/etc` is always open |
| List the root directory | No | Yes | No |
| See the key for the model | No | Yes | No, only a placeholder |
| Send data to the model's address with `curl` | No | Yes | Yes |
| Reach another host on the internet | No | No | No |
| Reach the Kubernetes API | No | No | No |

Two rows are missing. Tarvik's image for OpenShell contains `microdnf`, unlike the normal
release image, but it can't install anything without root. A command that uses too much memory
stops the whole agent at levels 2 and 3.

### Is it enough to control the network?

**For many tasks, yes.** A program that only breaks its own container does little harm: the
container is replaced, and the agent starts again. What matters is what leaves the container.
But three things need care:

1. **The permission covers the children of a program.** The policy allows the network only for
   `tarvik`, but `curl` also reached the model, because Tarvik had started it. So the list of
   hosts protects us, and not the list of programs.
2. **An allowed host can receive data.** Every program that the agent starts can send contracts
   to the allowed address, and use the key without seeing it.
3. **Wrong results leave the container too.** A broken or misled agent can write a wrong answer,
   and no sandbox can see that. Such answers need a check or a person.

A container also shares the kernel and the node with others, so it still needs memory limits,
no root rights, and updates.

### Can OpenShell limit which programs run?

**Yes, but not for programs in `/usr` when the agent needs a network.** OpenShell uses
Landlock, a feature of the Linux kernel that also controls which files a process can
execute. A policy has no separate setting for it: each path in `read_only` can be read and
executed. The `binaries` field is something else. It says which programs may use the
network.

We tested this on 2026-12-25 with the Tarvik image and a policy that lists single
programs, but not `grep`:

| Policy | Does `grep` run? |
| --- | --- |
| No network rule | No, "Permission denied" |
| With a network rule, `grep` in `/usr/bin` | Yes |
| Network access through an OpenShell provider, `grep` in `/usr/bin` | Yes |
| Network rule added while the sandbox runs | No, but yes after a stop and start |
| With a network rule, `grep` in `/opt/other` | No, "Permission denied" |

The reason is that OpenShell adds some paths to every policy with network access,
including all of `/usr`, `/lib` and `/etc`. Every agent needs its model, so this always
applies to us. There are two ways to handle it:

1. **Put only the needed programs into the image.** This works without OpenShell too.
2. **Put optional programs outside `/usr`,** for example in `/opt/tools`, and list only the
   allowed ones in the policy. Then one image can serve agents with different rights.

Both have a gap: `/tmp` stays writable, and programs in it can run. A copy of `bash` in
`/tmp` started in our test. A shell or an interpreter that is allowed can also do much of
the work of a blocked program.

Tarvik's own list of blocked commands is not a level in this table. It stops common
mistakes, but shell syntax can work around it.

**The test:** a script runs one command for each row at each level and records whether it
worked. It calls the tools directly, so the result doesn't depend on a model. It can run in
the rehearsal, except for the rules that only OpenShift has.

### When OpenShell may be too much

This is a proposal to discuss, not a result:

| Situation | Start with |
| --- | --- |
| Fixed task, files in and files out, such as our contract register | Level 1 |
| The agent needs a few known tools, your own prompts and data, and one or two hosts | Level 2 |
| Input from people you don't trust, code that the model writes, valuable keys, or many teams on one cluster | Level 3 |

**Choose the lowest level that does the job.** Each level adds something to operate, and
steps 3 and 4 show what level 3 costs.

## Time on the cluster

The run times come from similar runs without OpenShell.

| Part | Time |
| --- | --- |
| Installation and checks | 45 min |
| Step 3: six runs of about 15 min, and the idle sandboxes | 1 h 45 min |
| Step 4: six runs of about 10 to 20 min | 1 h 30 min |
| Step 5: the script at three levels | 15 min |
| Saving data and reserve | 30 min |
| **Total** | **about 4 h 45 min** |

If time runs out, keep this order: step 3, then step 4 with the shared supervisor, then
step 4 with dedicated supervisors.

## Not part of this test

- **A security review of OpenShell.** Step 5 tests a few typical actions and not a
  skilled attacker.
- **Starting times and warm pools.** Warm pools don't work with a shared supervisor per
  node.
- **OpenShell with Podman on one server.**
