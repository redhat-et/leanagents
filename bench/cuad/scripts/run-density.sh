#!/usr/bin/env bash
# Start N agents at the same time with Podman on this Linux server, and record
# the server's memory and CPU. The mock model must run on another server.
#
#   export LLM_BASE_URL=http://MOCK_SERVER:8080/v1
#   scripts/run-density.sh tarvik 200
#
# For the office tasks of ../workbench, start its office server on the other server too:
#   WORK=office OFFICE_URL=http://MOCK_SERVER:8090/mcp scripts/run-density.sh tarvik 200
#
# For a real model, set MODEL to its name, LLM_BASE_URL to its address and LLM_API_KEY to its
# key. Podman saves the key with each container until the container is removed.
#
# For a mock model with HTTPS, set CA_DIR to a full path with two files: ca.pem is its CA, and
# bundle.pem is the list of CAs from the Tarvik image together with ca.pem. Tarvik must read a
# list of the normal size, because that needs CPU time in each new process. OpenCode has its
# own list and gets only the additional CA.
#
# Use nohup for long runs, and "sudo loginctl enable-linger" once. Without it,
# RHEL stops the containers when you log out. density.py checks the result.
set -euo pipefail
cd "$(dirname "$0")/.."
agent=${1:?usage: run-density.sh AGENT NUMBER}
number=${2:?usage: run-density.sh AGENT NUMBER}
: "${LLM_BASE_URL:?set LLM_BASE_URL}"

# Only MODEL selects a real model, so that a key in the environment is never used by accident.
MODEL=${MODEL:-mock}
[[ $MODEL == mock ]] && LLM_API_KEY=mock
: "${LLM_API_KEY:?set LLM_API_KEY for a real model}"
export LLM_API_KEY

case $agent in
tarvik) image=ghcr.io/redhat-et/tarvik:0.23.1 limit=128m ;;
opencode) image=ghcr.io/anomalyco/opencode:2.6.7 limit=640m ;;
*) echo "unknown agent: $agent" >&2 && exit 2 ;;
esac
image=${IMAGE:-$image} limit=${MEMORY_LIMIT:-$limit}

case ${WORK:=contracts} in
contracts)
  kit=. count=${CONTRACT_LIMIT:-20}
  work=(-v "./contracts:/workspace/contracts:ro,z" -v "./prompt.md:/config/bench/prompt.md:ro,z"
    -e CONTRACT_LIMIT="$count")
  ;;
office)
  : "${OFFICE_URL:?set OFFICE_URL}"
  kit=../workbench count=${TASK_LIMIT:-69}
  work=(-v "../workbench/tasks:/workspace/tasks:ro,z" -e TASK_LIMIT="$count")
  ;;
*) echo "unknown work: $WORK" >&2 && exit 2 ;;
esac

if [[ -n ${CA_DIR:-} ]]; then
  work+=(-v "$CA_DIR:/config/ca:ro,z")
  case $agent in
  tarvik) work+=(-e SSL_CERT_FILE=/config/ca/bundle.pem) ;;
  opencode) work+=(-e NODE_EXTRA_CA_CERTS=/config/ca/ca.pem) ;;
  esac
fi

# A separate assignment, so that the script stops when the list cannot be read.
old=$(podman ps -aq --filter label=lean-density)
if [[ -n $old ]]; then
  echo "containers of an earlier run are still here" >&2
  exit 1
fi
podman image exists "$image" || podman pull -q "$image"
# Shared networks: the default starts a 24 MiB process for each container. The
# default address range has room for only 253 containers, and a Linux bridge has
# 1,024 ports.
per_network=${AGENTS_PER_NETWORK:-1000}
for ((n = 0; n <= (number - 1) / per_network; n++)); do
  podman network exists "lean-density-$n" ||
    podman network create --subnet "10.$((90 + n)).0.0/16" "lean-density-$n" >/dev/null
done
chmod -R a+rX contracts prompt.md scripts "$kit/agents" "$kit/scripts"
[[ $WORK == contracts ]] || chmod -R a+rX "$kit/tasks"

run=density-$agent-$number-$(date +%m%d-%H%M%S)
out=$kit/results/$run
mkdir -p "$out/gate"
printf '{"agent": "%s", "agents": %d, "work": "%s", "contracts": %d, "image": "%s", "limit": "%s"}\n' \
  "$agent" "$number" "$WORK" "$count" "$image" "$limit" >"$out/run.json"
echo "$out"
python3 scripts/host_usage.py >"$out/host.csv" &
recorder=$!
trap 'kill $recorder 2>/dev/null || true' EXIT

# Agents wait for the file gate/go, so that starting containers is not measured.
# Then they begin within 20 seconds, about the time of one contract. Podman runs
# a cleanup process for each container that stops, so only four stop per second.
# shellcheck disable=SC2016
wait_and_run='until [ -e /config/gate/go ]; do sleep 5; done
sleep "$START_DELAY"
/bin/sh /config/bench/run-agent.sh
code=$?
sleep "$STOP_DELAY"
exit "$code"'

start() {
  podman run -d --name "$agent-$1" --label lean-density \
    --cgroupns=private --user 1000 --network "lean-density-$(($1 / per_network))" --memory "$limit" \
    --log-driver k8s-file --entrypoint /bin/sh --tmpfs /workspace:rw,mode=1777 \
    "${work[@]}" -e OFFICE_URL="${OFFICE_URL:-}/$agent-$1-$run" \
    -v "$kit/agents/$agent:/config/agent:ro,z" \
    -v "$kit/scripts/run-agent.sh:/config/bench/run-agent.sh:ro,z" \
    -v "./$out/gate:/config/gate:ro,z" -e START_DELAY=$(($1 * 20 / number)) \
    -e STOP_DELAY=$(($1 / 4)) \
    -e AGENT="$agent" -e JOB_COMPLETION_INDEX="$1" \
    -e LLM_PROVIDER=openai -e LLM_BASE_URL="$LLM_BASE_URL" -e LLM_MODEL="$MODEL" -e LLM_API_KEY \
    "$image" -c "$wait_and_run" >/dev/null
}
for ((i = 0; i < number; i++)); do
  { start "$i" 2>>"$out/start-errors.txt" || echo "agent $i did not start" | tee -a "$out/start-errors.txt"; } &
  if (((i + 1) % 4 == 0 || i + 1 == number)); then
    # Wait for these containers only, not for the recorder.
    # shellcheck disable=SC2046
    wait $(jobs -p | grep -vx "$recorder") || true
  fi
done
running=$(podman ps -aq --filter label=lean-density --filter status=running --filter status=exited | wc -l)
echo "started: $running of $number"
if ((running < number)); then
  echo "stopping: not all agents could start, see $out/start-errors.txt" >&2
  podman rm -f -t 0 --filter label=lean-density >/dev/null
  exit 1
fi
sleep 10
touch "$out/gate/go"

# A list that cannot be read does not mean that the agents are done.
while ! working=$(podman ps -q --filter label=lean-density) || [[ -n $working ]]; do sleep 5; done
podman ps -aq --filter label=lean-density |
  xargs podman inspect --format '{{.Name}},{{.State.ExitCode}},{{.State.OOMKilled}}' >"$out/exits.csv"
for ((i = 0; i < number; i++)); do
  podman logs "$agent-$i" >"$out/$i.log" 2>&1 || true
done
podman rm -f --filter label=lean-density >/dev/null
echo "finished: $out"
