#!/bin/sh
# Runs inside the agent container. Gives the agent one task at a time, each in a
# new session, and prints measurements to stdout as lines starting with @.
# The measurements are the same as in bench/cuad/scripts/run-agent.sh.
# Uses only shell built-ins and coreutils: the Tarvik image has no grep or awk.
set -u

AGENT=${AGENT:?set AGENT to tarvik or opencode}
WORKSPACE=${WORKSPACE:-/workspace}
AGENT_CONFIG=${AGENT_CONFIG:-/config/agent}
CGROUP=${CGROUP:-/sys/fs/cgroup}
TASK_TIMEOUT=${TASK_TIMEOUT:-600}
TASK_LIMIT=${TASK_LIMIT:-0} # 0 = all

export HOME="${BENCH_HOME:-/tmp/home}"
mkdir -p "$HOME" "$WORKSPACE/logs"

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
      --title "data question" "$1"
    ;;
  *)
    echo "unknown agent: $AGENT" >&2
    return 2
    ;;
  esac
}

# A query that an agent left running would use CPU during the next question.
stop_leftovers() {
  for process in /proc/[0-9]*; do
    read -r name 2>/dev/null <"$process/comm" || continue
    [ "$name" = sqlite3 ] && kill "${process#/proc/}" && echo "@leftover,$1"
  done
}

if [ "$AGENT" = opencode ]; then
  mkdir -p "$HOME/.config/opencode"
  cp "$AGENT_CONFIG/opencode.json" "$HOME/.config/opencode/opencode.json"
fi

if [ ! -r "$CGROUP/memory.current" ]; then
  echo "cgroup v2 is required: $CGROUP/memory.current not found" >&2
  exit 1
fi

echo "@info,agent,$AGENT"
echo "@info,version,$($AGENT --version 2>/dev/null)"
sampler &
sampler_pid=$!
trap 'kill $sampler_pid 2>/dev/null' EXIT
sleep 5 # baseline before the first task

done_count=0
for file in "$WORKSPACE"/tasks/*.txt; do
  id=${file##*/}
  id=${id%.txt}
  # Each task starts with empty folders, so that no agent finds an earlier answer.
  cd "$WORKSPACE" && rm -rf work out && mkdir work out && cd work || exit 1

  now && cpu
  start=$uptime cpu_start=$cpu_usec
  run_task "$(cat "$file")" >"$WORKSPACE/logs/$id.out" 2>"$WORKSPACE/logs/$id.err" </dev/null
  code=$?
  now && cpu
  [ -f "$WORKSPACE/out/answer.sql" ] && cp "$WORKSPACE/out/answer.sql" "$WORKSPACE/logs/$id.sql"

  stop_leftovers "$id"

  retries=0
  while IFS= read -r line; do
    case $line in *"LLM request failed, retrying"*) retries=$((retries + 1)) ;; esac
  done <"$WORKSPACE/logs/$id.err"
  echo "@task,$id,$start,$uptime,$((cpu_usec - cpu_start)),$code,$retries"
  if [ "$code" -ne 0 ]; then
    echo "@log,$id"
    tail -n 5 "$WORKSPACE/logs/$id.err"
  fi

  done_count=$((done_count + 1))
  [ "$done_count" -eq "$TASK_LIMIT" ] && break
done
echo "@done,$done_count"
