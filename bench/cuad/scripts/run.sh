#!/usr/bin/env bash
# Run N copies of one agent on OpenShift, wait, and collect the results.
#
#   scripts/run.sh tarvik 10
#   CONTRACT_LIMIT=1 scripts/run.sh opencode 1    # quick check
#   CONFIG=tarvik-files-only scripts/run.sh tarvik 10    # another agent config
set -euo pipefail
cd "$(dirname "$0")/.."
ns=${NAMESPACE:-lean-bench}
agent=${1:?usage: run.sh AGENT [PODS]}
pods=${2:-1}

case $agent in
tarvik)
  image=${IMAGE:-quay.io/panni/tarvik:bench}
  memory=${MEMORY_REQUEST:-32Mi} cpu=${CPU_REQUEST:-10m}
  ;;
opencode)
  image=${IMAGE:-ghcr.io/anomalyco/opencode:2.6.7}
  memory=${MEMORY_REQUEST:-480Mi} cpu=${CPU_REQUEST:-60m}
  ;;
*) echo "unknown agent: $agent" >&2 && exit 2 ;;
esac

run=$agent-$pods-$(date +%m%d-%H%M%S)
out=results/$run
mkdir -p "$out"
echo "Run $run: $pods x $image, requests $memory and $cpu CPU"

sed -e "s|@RUN@|$run|g" -e "s|@AGENT@|$agent|g" -e "s|@IMAGE@|$image|g" \
  -e "s|@CONFIG@|${CONFIG:-$agent}|g" \
  -e "s|@PODS@|$pods|g" -e "s|@CONTRACT_LIMIT@|${CONTRACT_LIMIT:-0}|g" \
  -e "s|@CPU_REQUEST@|$cpu|g" -e "s|@MEMORY_REQUEST@|$memory|g" \
  -e "s|@MEMORY_LIMIT@|${MEMORY_LIMIT:-$memory}|g" \
  openshift/job.yaml | tee "$out/job.yaml" | oc create -n "$ns" -f -

# Pods that run at the same time show how many agents fit on the cluster.
most=0 lost=0
echo "time,running,pending" >"$out/timeline.csv"
while :; do
  running=0 pending=0
  for phase in $(oc get pods -n "$ns" -l "job-name=$run" -o jsonpath='{.items[*].status.phase}'); do
    case $phase in
    Running) running=$((running + 1)) ;;
    Pending) pending=$((pending + 1)) ;;
    esac
  done
  ((running > most)) && most=$running
  echo "$(date +%T),$running,$pending" >>"$out/timeline.csv"
  status=$(oc get job "$run" -n "$ns" \
    -o jsonpath='{.status.succeeded},{.status.failed},{.status.conditions[?(@.status=="True")].type}') || {
    # The API server can be away for a moment. The agents continue to work.
    lost=$((lost + 1))
    if ((lost >= ${MAX_LOST:-60})); then
      echo "Job $run can't be read after $lost attempts. If it still exists, save its logs with oc logs." >&2
      exit 1
    fi
    sleep 5
    continue
  }
  lost=0
  IFS=, read -r succeeded failed conditions <<<"$status"
  printf '%s  running %s, pending %s, finished %s, failed %s of %s\n' \
    "$(date +%T)" "$running" "$pending" "${succeeded:-0}" "${failed:-0}" "$pods"
  [[ $conditions == *Complete* || $conditions == *Failed* ]] && break
  sleep 5
done
echo "Most agents running at the same time: $most" | tee "$out/most-running.txt"

# Pod details show the node, restarts, and out-of-memory kills.
oc get pods -n "$ns" -l "job-name=$run" -o json >"$out/pods.json"
# Ten at a time, because a run can have hundreds of Pods.
oc get pods -n "$ns" -l "job-name=$run" -o name |
  xargs -P 10 -n 1 bash -c 'oc logs -n "$0" "$2" >"$1/${2##*/}.log" || true' "$ns" "$out"
if command -v uv >/dev/null; then
  uv run scripts/report.py "$out"
else
  python3 scripts/report.py "$out"
fi
