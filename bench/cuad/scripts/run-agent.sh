#!/bin/sh
# Runs inside the agent container. Gives the agent one contract at a time, each
# in a new session, and prints measurements to stdout as lines starting with @.
# Uses only shell built-ins and coreutils: the Tarvik image has no
# grep, sed or awk.
set -u

AGENT=${AGENT:?set AGENT to tarvik or opencode}
WORKSPACE=${WORKSPACE:-/workspace}
AGENT_CONFIG=${AGENT_CONFIG:-/config/agent}
PROMPT_FILE=${PROMPT_FILE:-/config/bench/prompt.md}
CGROUP=${CGROUP:-/sys/fs/cgroup}
TASK_TIMEOUT=${TASK_TIMEOUT:-1800}
CONTRACT_LIMIT=${CONTRACT_LIMIT:-0} # 0 = all
SHIFT=${JOB_COMPLETION_INDEX:-0}    # each Pod starts with another contract

export HOME="${BENCH_HOME:-/tmp/home}"
PATH=$PATH:/app # the image built from Tarvik's Dockerfile keeps it there
mkdir -p "$HOME" "$WORKSPACE/out" "$WORKSPACE/logs"
cd "$WORKSPACE" || exit 1

now() { read -r uptime _ </proc/uptime; }

cpu_usec=0 anon=0 working_set=0
cpu() {
  while read -r key value; do
    [ "$key" = usage_usec ] && cpu_usec=$value && return
  done <"$CGROUP/cpu.stat"
}
memory() {
  read -r current <"$CGROUP/memory.current"
  inactive=0
  while read -r key value; do
    case $key in
    anon) anon=$value ;;
    inactive_file) inactive=$value && break ;;
    esac
  done <"$CGROUP/memory.stat"
  working_set=$((current - inactive))
}

# One sample a second. working_set is what Kubernetes uses for eviction.
sampler() {
  while :; do
    now && cpu && memory
    echo "@sample,$uptime,$anon,$working_set,$cpu_usec"
    sleep 1
  done
}

run_task() {
  case $AGENT in
  tarvik)
    timeout "$TASK_TIMEOUT" tarvik ask --config-dir "$AGENT_CONFIG" \
      --llm-timeout "${LLM_TIMEOUT:-300}" --llm-max-tokens "${LLM_MAX_TOKENS:-16384}" \
      --trace "$1"
    ;;
  opencode)
    # --standalone: without it, the work happens in a background service that
    # stays alive between tasks.
    timeout "$TASK_TIMEOUT" opencode run --standalone --auto --archived \
      --title "contract register" "$1"
    ;;
  *)
    echo "unknown agent: $AGENT" >&2
    return 2
    ;;
  esac
}

if [ "$AGENT" = opencode ]; then
  mkdir -p "$HOME/.config/opencode"
  cp "$AGENT_CONFIG/opencode.json" "$HOME/.config/opencode/opencode.json"
fi

if [ ! -r "$CGROUP/memory.current" ]; then
  echo "cgroup v2 is required: $CGROUP/memory.current not found" >&2
  exit 1
fi

prompt=$(cat "$PROMPT_FILE")
set -- "$WORKSPACE"/contracts/*.txt
i=0
while [ "$i" -lt $((SHIFT % $#)) ]; do
  first=$1
  shift
  set -- "$@" "$first"
  i=$((i + 1))
done

echo "@info,agent,$AGENT"
echo "@info,version,$($AGENT --version 2>/dev/null)"
sampler &
sampler_pid=$!
trap 'kill $sampler_pid 2>/dev/null' EXIT
sleep 5 # baseline before the first task

done_count=0
for contract in "$@"; do
  id=${contract##*/}
  id=${id%.txt}
  # Replace every @ID@ in the prompt.
  rest=$prompt task=
  while [ "${rest#*@ID@}" != "$rest" ]; do
    task=$task${rest%%@ID@*}$id
    rest=${rest#*@ID@}
  done
  task=$task$rest

  now && cpu
  start=$uptime cpu_start=$cpu_usec
  run_task "$task" >"logs/$id.out" 2>"logs/$id.err" </dev/null
  code=$?
  now && cpu

  retries=0
  while IFS= read -r line; do
    case $line in *"LLM request failed, retrying"*) retries=$((retries + 1)) ;; esac
  done <"logs/$id.err"
  echo "@task,$id,$start,$uptime,$((cpu_usec - cpu_start)),$code,$retries"

  if [ -s "out/$id.json" ]; then
    echo "@file,$id,$(base64 <"out/$id.json" | tr -d '\n')"
  fi
  if [ "$code" -ne 0 ] || [ ! -s "out/$id.json" ]; then
    echo "@log,$id"
    tail -n 5 "logs/$id.err"
    tail -n 5 "logs/$id.out"
  fi

  done_count=$((done_count + 1))
  [ "$done_count" -eq "$CONTRACT_LIMIT" ] && break
done
echo "@done,$done_count"
