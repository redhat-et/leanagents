# Reference architecture for lean agents

Status: first draft, 2026-12-29.

This document helps you choose the components for running many small AI agents, on one server or on
OpenShift. It describes options and not one fixed product. For each combination, it says whether we
tested it.

A lean agent does one kind of task with a small set of tools. For how to build and size one, see the
[methodology](methodology.md).

## Choose your components

Answer the questions from top to bottom. Each answer adds one component.

```mermaid
flowchart TD
    start([Many agents, each with its own prompt, skills and tools]) --> place{Do you already use OpenShift?}
    place -- Yes --> ocp[OpenShift]
    place -- Not yet --> server[One server: Podman and Quadlets]
    ocp --> code{Does the agent run code or commands that you don't trust?}
    server --> code
    code -- Yes --> sandbox[Add a sandbox: OpenShell]
    code -- No --> nosandbox[No sandbox: more agents fit]
    sandbox --> user{Does the agent act for a user, or need its own rights?}
    nosandbox --> user
    user -- Yes --> identity[Add identity: SPIRE and a token issuer]
    user -- No --> secrets[Give it keys as secrets]
    identity --> change{How do changes reach the agents?}
    secrets --> change
    change -- From Git --> gitops[A GitOps tool]
    change -- With existing automation --> ansible[Ansible]
    change -- By hand --> manual[Copy the files]
```

Not all paths work today. The [table of combinations](#what-we-tested) shows the gaps.

## The building blocks

| Component | What it does | When you need it |
| --- | --- | --- |
| [Tarvik](https://github.com/redhat-et/tarvik) | Runs one agent. Turns an agent manifest into Quadlets or Kubernetes files | For small agents with a fixed set of tools |
| Podman and systemd | Start the agents at boot and after a crash | On one server |
| [SPIRE](https://spiffe.io/docs/latest/spire-about/) | Gives each agent a short-lived identity | When agents have different rights |
| [Praxis](https://github.com/praxis-proxy/praxis) | Gateway to the services. Exchanges the agent's identity for a token | For identity without a sandbox |
| [Token issuer](https://github.com/redhat-et/zero-trust-agents-v2) | Gives out only the rights that both the user and the agent have | When agents act for users |
| [OpenShell](https://github.com/NVIDIA/OpenShell) | Sandbox: controls files, programs and network access | For untrusted code |
| [orches](https://github.com/orches-team/orches) or Ansible | Bring changes to the server | When you keep the setup in Git |

Three projects hold the parts:

- **Lean Agents** (this repository): measurements, the methodology and this document.
- **Tarvik:** the agent runtime and the deployment.
- **Zero Trust for Agents:** identity, delegation and the token issuer.

## The tested solution: one server without a sandbox

```text
Git ──▶ GitOps tool ──▶ Quadlets ──▶ systemd + Podman
                                          │
             ┌────────────────────────────┴─┐
             ▼                              ▼
      agent of Anna  ─┐              SPIRE (identity)
      agent of Bob   ─┼─▶ Praxis ──▶ MCP servers ──▶ S3, GitHub, Jira …
      …              ─┘      │
                             └─────▶ token issuer (rights)
```

1. **One manifest per agent** holds its prompt, skills, MCP servers and limits. `tarvik deploy` turns the
   manifests into Quadlets.
2. **systemd runs the agents.** They all stay on, because a waiting agent needs little memory.
3. **An agent proves who it is** with a token from SPIRE that is valid for a short time. It needs no
   password for the services and never sees the user's token.
4. **Praxis exchanges this token at the token issuer.** The new token holds only the rights that both the
   user and the agent have. For example, Alice's HR agent can't read HR documents if Alice isn't in HR.
5. **Services are MCP servers.** So an agent needs no special code for S3 or Jira. The first version uses one
   right per MCP server.

If you take a right away, the next calls are refused without a restart of the agent.

To build it, follow the
[Quadlet guide](https://github.com/redhat-et/tarvik/blob/main/docs/quadlet-guide.md) and the
[identity setup](https://github.com/redhat-et/zero-trust-agents-v2/blob/main/deploy/quadlets/README.md). The
[demo](https://github.com/redhat-et/zero-trust-agents-v2/blob/main/docs/DEMO_WALKTHROUGH_QUADLETS.md) shows
who may read what.

## The options

### One server or OpenShift

| | One server | OpenShift |
| --- | --- | --- |
| Good for | A department, a first project, a place without a cluster | Many teams, agents that must survive the loss of a node |
| If the machine fails | All agents stop until it is back | Agents start on another node |
| Separation of teams | Use one server per group | Namespaces, quotas and network policies |

You don't have to start again when you move to OpenShift: `tarvik deploy` creates Kubernetes files from the
same manifests. The identity settings are the exception, see [the gaps](#what-we-tested).

### With or without a sandbox

- **Use a sandbox** when the agent runs code that a model wrote or that comes from outside, or when it reads
  untrusted content and has a shell.
- **You can go without** when the agent has only fixed tools, such as MCP servers, and no shell. The
  container still runs without root and with a read-only file system.
- **A sandbox costs density.** With a real model, we calculate about half as many Tarvik agents on our
  server, and 11 instead of 12 OpenCode agents. The cost per agent is similar for both, so it matters more for a
  small one.

Without a sandbox, an attacker who controls the agent can read its token and use the agent's rights until the
token expires. The token issuer limits the damage to the rights of this agent.
[This comparison](openshell-plan.md#step-5-what-each-level-of-control-can-stop) shows what each level can stop.

### A lean runtime or a full coding agent

Use a full coding agent such as OpenCode when the task needs one, for example for changes in a code base. Use
a lean runtime for repeated tasks with known tools. Both can run side by side on the same server.

### How changes reach the server

| Option | Good for | Keep in mind |
| --- | --- | --- |
| By hand | A test, a few agents | Nothing removes old agents for you |
| orches | GitOps: the server pulls from Git | Small project. Reads units only from the top folder |
| Ansible | You already use it for your servers | We haven't tested it with these Quadlets |

## How many agents fit

All numbers are for one server or worker type with 4 vCPU and 16 GiB. They depend on the work and the model, so
measure your own agents before you buy hardware.

| Where and what | OpenCode | Tarvik | How we know |
| --- | --- | --- | --- |
| One server, contracts, real model | 12 | 265 | Calculated |
| The same, in OpenShell | 11 | 123 | Calculated |
| One server, office work, real model | 7 | 150 | Calculated |
| One server, agents that mostly wait | 42 | 800 | Measured, mock model |
| OpenShift, two workers, contracts | 24 | 400 | Measured, with memory spikes |
| The same, in OpenShell | 18 | 156 | Measured, with memory spikes |

- **CPU is the limit when agents work, and memory when they wait.** On OpenShift, the 250 Pods per node are a
  limit for Tarvik. This is a default setting and not the hardware.
- **These tests ran without the identity part.** Its services need about 185 MB of memory in total. We haven't
  measured how much CPU the token exchange needs under load.

The details are in the results for [contracts](results/2026-12-27-podman-density.md),
[office work](results/2026-12-28-office-density.md), [waiting agents](results/2026-12-29-waiting-agents.md),
[OpenShift](results/2026-12-25-openshift-memory-spikes.md) and
[OpenShell](results/2026-12-26-openshift-openshell.md).

## What we tested

| Combination | State |
| --- | --- |
| One server, Quadlets, no sandbox | Tested with 10 agents |
| The same with identity | Tested with 50 agents: 30 allowed and 20 refused, as expected |
| Changes from Git with orches | Tested with 4 agents |
| Changes with Ansible | Not tested, we expect it to work |
| One server or OpenShift, identity in OpenShell | Demo with a few agents in Zero Trust for Agents |
| OpenShift, identity without a sandbox | Not built yet. Tarvik writes the identity files only for Quadlets |
| OpenCode with identity, no sandbox | Not tested. The agent must send its short-lived token itself |
| 300 different agents on one server | Not tested. We ran up to 1,000 with the same configuration |

The tests with Quadlets and identity ran on Rocky Linux 10.3 in a virtual machine with a mock model, and not on
RHEL. The density tests on one server ran on RHEL 10.3.

## Limits that you should know

- **The owner of the containers has all the power.** The Linux user that runs the agents can take the identity
  of each of them. Protect this account like root.
- **Agents still hold the key for the model.** It is a Podman secret, and the agent can read it. OpenShell can
  hide it.
- **The services talk over HTTP inside the server.** For more than one server, you need TLS.
- **The identity part is a demo and not a product.** It has no support, and users and groups come from a file
  and not from your identity provider.
- **Agents on one server share a network** and can call each other. Use separate servers for groups that must
  not meet.

## Open questions

- Does the setup work with 300 different agents at the same time?
- How much CPU does the token exchange need under load?
- What should an MCP server for S3 look like, with one right per folder?
- How should identity without a sandbox work on OpenShift?
