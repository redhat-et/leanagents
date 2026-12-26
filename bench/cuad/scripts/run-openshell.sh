#!/usr/bin/env bash
# Run N copies of one agent, each in an OpenShell sandbox, and collect the results
# in the same form as run.sh.
#
#   IMAGE=... scripts/run-openshell.sh tarvik 10
#   IMAGE=... CONTRACT_LIMIT=1 scripts/run-openshell.sh opencode 1    # quick check
#
# For a model server in the cluster, set ALLOWED_IPS to the Service network.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/openshell-common.sh
. scripts/openshell-common.sh
agent=${1:?usage: run-openshell.sh AGENT [SANDBOXES]}
count=${2:-1}
: "${IMAGE:?set IMAGE to an image from openshell/Containerfile}"
: "${LLM_BASE_URL:?set LLM_BASE_URL}" "${LLM_MODEL:?set LLM_MODEL}" "${LLM_API_KEY:?set LLM_API_KEY}"

case $agent in
tarvik) memory=${MEMORY_REQUEST:-32Mi} cpu=${CPU_REQUEST:-10m} limit=${MEMORY_LIMIT:-128Mi} ;;
opencode) memory=${MEMORY_REQUEST:-240Mi} cpu=${CPU_REQUEST:-200m} limit=${MEMORY_LIMIT:-640Mi} ;;
*) echo "unknown agent: $agent" >&2 && exit 2 ;;
esac

run=$agent-os-$count-$(date +%m%d-%H%M%S)
prefix=${agent:0:1}${run##*-} # OpenShell allows 19 characters for a name
out=results/$run
state=$out/state
mkdir -p "$state"
echo "Run $run: $count x $IMAGE, requests $memory and $cpu CPU, limit $limit"
create_provider "$agent" "$out"
launcher=
trap 'stop_launcher; delete_provider "$agent"' EXIT
# The settings, in the form that report.py reads.
cat >"$out/job.yaml" <<YAML
completions: $count
image: $IMAGE
requests: {memory: $memory, cpu: $cpu}
limits: {memory: $limit}
env:
  - name: CONTRACT_LIMIT
    value: "${CONTRACT_LIMIT:-0}"
YAML

# The connection to the gateway can be lost for a moment. Then the sandbox may exist
# although the command failed.
start_one() { # INDEX
  local try phase
  for try in 1 2 3 4 5; do
    create_sandbox "$prefix-$1" "$agent" "${CONFIG:-$agent}" "$IMAGE" "$LLM_MODEL" \
      "JOB_COMPLETION_INDEX=$1" /bin/sh /config/bench/run-agent.sh \
      >"$state/create-$1.txt" 2>&1 && return
    sleep "${RETRY_SECONDS:-5}"
    phase=$(openshell sandbox get "$prefix-$1" 2>/dev/null | awk '$1 == "Phase:" {print $2; exit}') || true
    [[ -n $phase && $phase != Deleting ]] && return
    echo "Sandbox $1: attempt $try failed" >>"$out/create-retries.txt"
  done
  echo "$1" >>"$out/create-failed.txt"
}

# Save the log in every round: when an agent is killed, OpenShell deletes the Pod
# with its log. After a normal end, a sandbox keeps its Pod, so save the Pod's details
# and delete the sandbox to make room for the next one.
check_one() { # INDEX
  local pod=default--$prefix-$1 new=$state/log-$1
  oc logs -n "$ns" "$pod" -c agent >"$new" 2>/dev/null || return 0
  [[ -s $new ]] || return 0
  mv "$new" "$out/$pod.log"
  [[ $(tail -n 1 "$out/$pod.log") == @done,* ]] || return 0
  oc get pod -n "$ns" "$pod" -o json >"$state/pod-$1.json" || return 0
  openshell sandbox delete "$prefix-$1" >/dev/null 2>&1 || return 0
  touch "$state/finished-$1"
}
# Sandboxes that OpenShell gave up, for example because the agent was killed.
# Also sandboxes that never start: if the Pod fails too early, OpenShell shows
# Provisioning for ever. Delete those, so that start_one tries again.
check_errors() { # FAILED_PODS
  local name phase
  openshell sandbox list --page-size 1000 2>/dev/null | while read -r name _ _ phase; do
    [[ $name == "$prefix-"* ]] || continue
    if [[ $phase == Provisioning && " $1 " == *" ${name##*-} "* ]]; then
      oc logs -n "$ns" "default--$name" -c agent >"$state/stuck-${name##*-}.txt" 2>&1 || true
      openshell sandbox delete "$name" >/dev/null 2>&1 && echo "$name" >>"$out/stuck.txt"
      continue
    fi
    [[ $phase == Error ]] || continue
    openshell sandbox get "$name" >"$state/error-${name##*-}.txt" 2>&1 || true
    openshell sandbox delete "$name" >/dev/null 2>&1 || continue
    echo "$name" >>"$out/stopped.txt"
    touch "$state/finished-${name##*-}"
  done || true # the next round tries again
}
# Stop the launcher and the creations that it started: they share a process group.
stop_launcher() {
  [[ -n $launcher ]] || return 0
  kill -- "-$launcher" 2>/dev/null || true
  wait "$launcher" 2>/dev/null || true
  launcher=
}
finished() { find "$state" -name 'finished-*' | wc -l | tr -d ' '; }

# Start ten at a time, while the loop below already collects results. With "set -m",
# the launcher gets its own process group.
set -m
(
  for ((i = 0; i < count; i++)); do
    start_one "$i" &
    (((i + 1) % 10 == 0)) && wait
  done
  wait
  touch "$state/started"
) &
launcher=$!
set +m

most=0 last_check=0
echo "time,running,pending" >"$out/timeline.csv"
while :; do
  running=0 pending=0 names='' failed_pods=''
  # During an outage of the API server, the agents continue to work.
  pods=$(oc get pods -n "$ns" --no-headers \
    -o custom-columns=NAME:.metadata.name,PHASE:.status.phase,DELETED:.metadata.deletionTimestamp) || pods=
  while read -r name phase deleted; do
    [[ $name == "default--$prefix-"* && $deleted == "<none>" ]] || continue
    case $phase in
    Running) running=$((running + 1)) names="$names ${name##*-}" ;;
    Pending) pending=$((pending + 1)) ;;
    Failed) failed_pods="$failed_pods ${name##*-}" ;;
    esac
  done <<<"$pods"
  ((running > most)) && most=$running
  echo "$(date +%T),$running,$pending" >>"$out/timeline.csv"
  if ((SECONDS - last_check >= 5)); then
    last_check=$SECONDS pids=()
    for i in $names; do
      check_one "$i" &
      pids+=($!)
      ((${#pids[@]} == 10)) && wait "${pids[@]}" && pids=()
    done
    ((${#pids[@]})) && wait "${pids[@]}"
    check_errors "$failed_pods"
  fi
  failed=0
  [[ -f $out/create-failed.txt ]] && failed=$(wc -l <"$out/create-failed.txt" | tr -d ' ')
  done_count=$(finished)
  printf '%s  running %s, pending %s, finished %s, not started %s of %s\n' \
    "$(date +%T)" "$running" "$pending" "$done_count" "$failed" "$count"
  [[ -f $state/started ]] && ((done_count + failed >= count)) && break
  if ((SECONDS > ${MAX_SECONDS:-7200})); then
    stop_launcher
    openshell sandbox list --page-size 1000 2>/dev/null |
      awk -v p="$prefix-" 'index($1, p) == 1 {print $1}' >"$out/remaining.txt" || true
    echo "Stopped after $SECONDS seconds. Delete the sandboxes in $out/remaining.txt yourself." >&2
    break
  fi
  sleep 3
done
[[ -n $launcher ]] && wait "$launcher"
launcher=
[[ -f $out/stuck.txt ]] && echo "Never started, tried again: $(wc -l <"$out/stuck.txt" | tr -d ' ')"
[[ -f $out/stopped.txt ]] && echo "Stopped by an error: $(wc -l <"$out/stopped.txt" | tr -d ' ')"
echo "Most agents running at the same time: $most" | tee "$out/most-running.txt"
uv run scripts/report.py "$out"
