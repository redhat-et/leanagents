#!/usr/bin/env bash
# Like run-density.sh, but each agent works in an OpenShell sandbox. Needs a gateway
# with the Podman driver on this server, and the images from openshell/Containerfile.
#
#   export LLM_BASE_URL=http://MOCK_SERVER:8080/v1
#   scripts/run-density-openshell.sh tarvik 100
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/openshell-common.sh
. scripts/openshell-common.sh
agent=${1:?usage: run-density-openshell.sh AGENT NUMBER}
number=${2:?usage: run-density-openshell.sh AGENT NUMBER}
: "${LLM_BASE_URL:?set LLM_BASE_URL}"
export LLM_API_KEY=mock

case $agent in
tarvik) image=quay.io/panni/clerk-tarvik:0.23.0 limit=128Mi ;;
opencode) image=quay.io/panni/clerk-opencode:2.6.7 limit=640Mi ;;
*) echo "unknown agent: $agent" >&2 && exit 2 ;;
esac
image=${IMAGE:-$image} limit=${MEMORY_LIMIT:-$limit}
contracts=${CONTRACT_LIMIT:-20}
containers=(--filter "name=^openshell-default--$agent-")

# The phase of each sandbox, one per line. Fails when the list cannot be read, which does
# not mean that there are no sandboxes.
phases() { openshell sandbox list --page-size 1000 | awk '$1 ~ /^(tarvik|opencode)-/ {print $NF}'; }
old=$(phases)
if [[ -n $old ]]; then
  echo "sandboxes of an earlier run are still here" >&2
  exit 1
fi
# OpenShell uses Podman's default log driver. With journald, RHEL drops lines when many
# agents write at once, and the results are in the log.
if [[ $(podman info --format '{{.Host.LogDriver}}') != k8s-file ]]; then
  echo 'set log_driver = "k8s-file" in ~/.config/containers/containers.conf' >&2
  exit 1
fi
out=results/openshell-$agent-$number-$(date +%m%d-%H%M%S)
mkdir -p "$out/state"
printf '{"agent": "%s", "agents": %d, "contracts": %d, "image": "%s", "limit": "%s", "openshell": true}\n' \
  "$agent" "$number" "$contracts" "$image" "$limit" >"$out/run.json"
echo "$out"
create_provider "$agent" "$out/state" >"$out/state/provider.txt" 2>&1
python3 scripts/host_usage.py >"$out/host.csv" &
recorder=$!
trap 'kill $recorder 2>/dev/null || true; delete_provider "$agent"' EXIT

# A sandbox can't see a file on the server, so the agents wait for a time: seconds
# since the server started. They begin within 20 seconds, as in run-density.sh.
uptime_now() { cut -d. -f1 /proc/uptime; }
begin=$(($(uptime_now) + ${START_SECONDS:-$((60 + number))}))
# shellcheck disable=SC2016
wait_and_run='while read -r now _ </proc/uptime && [ "${now%%.*}" -lt "$START_AT" ]; do sleep 5; done
exec /bin/sh /config/bench/run-agent.sh'

start() { # INDEX
  openshell sandbox create --name "$agent-$1" --from "$image" --policy openshell/policy.yaml \
    --provider "bench-$agent" --no-auto-providers --detach --memory "$limit" \
    --env "AGENT=$agent" --env "AGENT_CONFIG=/config/agents/$agent" \
    --env "JOB_COMPLETION_INDEX=$1" --env "CONTRACT_LIMIT=$contracts" \
    --env "START_AT=$((begin + $1 * 20 / number))" \
    --env LLM_PROVIDER=openai --env "LLM_BASE_URL=$LLM_BASE_URL" --env LLM_MODEL=mock \
    -- /bin/sh -c "$wait_and_run" >"$out/state/create-$1.txt" 2>&1 ||
    echo "agent $1 did not start" >>"$out/start-errors.txt"
}
touch "$out/start-errors.txt"
# Run a function for every agent, four at a time.
for_all() { # FUNCTION
  local i pids=()
  for ((i = 0; i < number; i++)); do
    "$1" "$i" &
    pids+=($!)
    ((${#pids[@]} < 4 && i + 1 < number)) || { wait "${pids[@]}" || true; pids=(); }
  done
}
remove() { openshell sandbox delete "$agent-$1" >/dev/null 2>&1 || true; }
# OpenShell deletes in the background, so wait until all sandboxes are gone.
remove_all() {
  local left
  for_all remove
  while ! left=$(phases) || [[ -n $left ]]; do sleep 5; done
}

for_all start
# An agent that is created after the common start begins at once, and maybe too late.
if (($(uptime_now) > begin)); then
  echo "not all sandboxes were created before the common start" >>"$out/start-errors.txt"
fi
echo "created after $(($(uptime_now) + ${START_SECONDS:-$((60 + number))} - begin)) seconds"
while (($(uptime_now) < begin - 5)); do sleep 1; done
running=$(podman ps -q "${containers[@]}" | wc -l)
echo "started: $running of $number"
if ((running < number)) || [[ -s $out/start-errors.txt ]]; then
  echo "stopping: not all agents could start in time, see $out" >&2
  remove_all
  exit 1
fi

# The containers stay after the agents end, until we delete the sandboxes.
# Stop also when a sandbox fails: density.py reports it as an agent that stopped early.
sleep 30
still_working() {
  local now
  now=$(phases) || return 0
  [[ -n $now ]] && grep -qvxE 'Completed|Error|Failed' <<<"$now"
}
while still_working; do sleep 10; done
openshell sandbox list --page-size 1000 >"$out/sandboxes.txt"
for ((i = 0; i < number; i++)); do
  id=$(podman ps -aq --filter "name=^openshell-default--$agent-$i-")
  [[ -n $id ]] || { echo "$agent-$i,missing,false" >>"$out/exits.csv" && : >"$out/$i.log" && continue; }
  podman inspect --format "$agent-$i,{{.State.ExitCode}},{{.State.OOMKilled}}" "$id" >>"$out/exits.csv"
  podman logs "$id" >"$out/$i.log" 2>/dev/null
done
remove_all
echo "finished: $out"
