# Building lean agents: a methodology

Status: first draft, 2026-12-24. We add recommendations as we find them.

A lean agent does one specific task with the smallest set of tools and resources
that the task needs. This document describes how to define, build, test, size and
run such agents on Kubernetes or OpenShift.

Each recommendation shows how well we know it:

- **Measured:** we compared runs with and without it, or measured the numbers.
- **Observed:** we saw the problem in a run, but didn't test the solution.
- **Idea:** we expect it to work, and have no data yet.

Most data comes from one kind of task: reading contracts and writing answers as
JSON. See the [benchmark plan](cuad-benchmark-plan.md) and the
[results](results/).

## Define the task

1. **Give one agent one kind of task.** Write down its input, its output, and how
   to check the output. *(Idea)*
2. **Start a new session for every item.** The context stays small, and one bad
   item doesn't affect the next one. *(Idea; all our runs work this way)*
3. **Collect examples with known answers before you build.** You need them to
   compare models, prompts and runtimes. We use 20 contracts from CUAD, with
   passages marked by trained law students and checked by others. *(Observed)*

## Choose the tools

1. **Give the agent only the tools that the task needs.** If it only reads and
   writes files, don't enable the tool that runs shell commands. In our test, the
   agent did the same job without it. The highest memory peak was 15 MiB instead
   of 44 MiB, so the memory request was half as large. *(Measured, one model)*
2. **Tell the agent what it has.** Models expect an ordinary Linux machine. One
   model tried Python in 15% of its shell calls, and the image had no Python. List
   the available and the missing tools in the prompt. In our test, this reduced
   the failed shell calls from 16% to 7%. It didn't save model calls or tokens,
   because the model found another way. *(Measured, 40 contracts)*
3. **Generate this list from the image.** A list written by hand becomes wrong
   when the image changes. *(Idea)*
4. **Read the traces.** Failed commands show which tools are missing, and unused
   tools can go. *(Observed)*

## Build the image

1. **Start from a hardened or minimal base image**, and leave out the package
   manager. In one run, a model tried to install Python. The package manager
   needed more memory than the agent, and 4 of 10 agents were killed. *(Observed)*
2. **Include the few common tools that models use often**, such as `jq`,
   `grep` and `sed`. Without `grep` and `sed`, 19% of the shell calls used a missing
   command. *(Observed)*
3. **Test the image that you release.** Our development image had other tools than
   the release image, so our tests showed problems that users wouldn't have.
   *(Observed)*

## Handle the model's context

1. **Send the model's reasoning back between tool calls**, if the model supports
   it. Without it, the model thinks again after every tool call. In our test, the
   median contract took 24 s instead of 71 s and a third of the output tokens.
   *(Measured, 8 contracts)*
2. **Limit the steps, the time and the output of every task.** Stop a command
   together with all programs that it started. One endless command blocked an agent
   for 35 minutes. *(Observed)*

## Check the output

1. **Don't trust "done".** With one model, 101 of 400 answer files were invalid
   JSON, and the agents reported success. *(Measured)*
2. **Check the format in code and return the error to the model**, so that it can
   correct the file. *(Idea)*
3. **Repeat the test when you change the model.** The same agent had no invalid
   file with one model and many with another. *(Measured)*

## Size the agent

1. **Measure before you set requests.** Run about 10 agents with the real model.
   Use the highest peak plus 20% as the memory request and limit, and the average
   CPU as the CPU request. *(Measured: two predictions matched the count on the
   cluster exactly)*
2. **Measure without a tight memory limit.** If the limit is too low, you measure
   the limit and not the need. *(Observed)*
3. **Include what the model starts.** The runtime is only a part of the memory. A
   command in the shell can need more than the agent. *(Observed)*
4. **Name the model together with the numbers.** With a slower model, an agent
   waits longer and needs less CPU, so more agents fit. *(Measured)*
5. **Find out which limit you reach first:** memory, CPU or Pods per node. Small
   agents often reach the number of Pods per node first, which is a setting. The
   default is 250 on OpenShift and 110 on plain Kubernetes. *(Measured on
   OpenShift)*
6. **Keep some Pod slots free.** On a full node, OpenShift stopped an agent to
   start one of its own Pods. *(Observed)*
7. **Test the runtime and the model server separately.** Use a mock model to find
   out how many agents fit, and the real model to find out how many the server can
   handle. *(Measured)*

## Secure the agent

1. **Enforce the limits from outside the agent.** A prompt is a hint, and a list of
   blocked words in the runtime can be bypassed with shell syntax. *(Idea; we
   didn't test it)*
2. **Control which programs may start and where they may connect**, for example
   with OpenShell. *(Idea)*
3. **Run as a non-root user without extra privileges.** All our agents ran under
   the `restricted` rules of OpenShift. *(Observed)*

## Run and improve

1. **Count three kinds of failure:** the agent was killed, the agent stopped with
   an error, and the agent finished with a wrong result. Our own report first
   missed the killed agents in its main number. *(Observed)*
2. **Give the agent more freedom step by step.** Start with a person who checks
   every result, and reduce the checks when the numbers allow it. *(Idea)*
3. **Add every new failure to the examples.** *(Idea)*

## Open questions

- Does this hold for tasks other than reading documents?
- How much memory and CPU does OpenShell add per agent and per node?
- How do agents that wait for work compare with agents that run once?
- Which of these recommendations can a tool check automatically?
- When is an image without a shell, or built from scratch, worth the effort? For
  most agents, this is probably more protection than they need.
