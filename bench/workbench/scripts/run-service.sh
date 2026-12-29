#!/usr/bin/env bash
# Start N agents as services with Podman on this Linux server, and send each of them an
# office task from time to time. Most of them wait at any moment.
#
#   export LLM_BASE_URL=http://MOCK_SERVER:8080/v1 OFFICE=MOCK_SERVER:8090
#   PAUSE=0 WARM_UP=0 scripts/run-service.sh tarvik 1    # one agent alone, all tasks
#   scripts/run-service.sh tarvik 300
#   python3 scripts/service_load.py report results/ALONE results/RUN
#
# PAUSE is the mean time between two tasks of an agent in seconds, DURATION the length of the
# test in seconds, and WARM_UP the number of tasks that each agent does before it.
# For a mock model with HTTPS, set CA_DIR as described in ../cuad/scripts/run-density.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
agent=${1:?usage: run-service.sh AGENT NUMBER}
number=${2:?usage: run-service.sh AGENT NUMBER}
: "${LLM_BASE_URL:?set LLM_BASE_URL}" "${OFFICE:?set OFFICE to HOST:PORT of the office server}"

# The images and memory limits of run-density.sh. The warm-up runs in parallel, but with
# fewer agents than the server can carry when all of them work.
case $agent in
tarvik) image=ghcr.io/redhat-et/tarvik:0.23.1 limit=128m port=8000 parallel=200 ;;
opencode) image=ghcr.io/anomalyco/opencode:2.6.7 limit=640m port=4096 parallel=5 ;;
*) echo "unknown agent: $agent" >&2 && exit 2 ;;
esac

settings=(-e LLM_MODEL=mock -e LLM_API_KEY=mock)
if [[ -n ${CA_DIR:-} ]]; then
  settings+=(-v "$CA_DIR:/config/ca:ro,z")
  case $agent in
  tarvik) settings+=(-e SSL_CERT_FILE=/config/ca/bundle.pem) ;;
  opencode) settings+=(-e NODE_EXTRA_CA_CERTS=/config/ca/ca.pem) ;;
  esac
fi

old=$(podman ps -aq --filter label=lean-density)
if [[ -n $old ]]; then
  echo "containers of an earlier run are still here" >&2
  exit 1
fi
podman image exists "$image" || podman pull -q "$image"
for ((n = 0; n <= (number - 1) / 1000; n++)); do
  podman network exists "lean-density-$n" ||
    podman network create --subnet "10.$((90 + n)).0.0/16" "lean-density-$n" >/dev/null
done
chmod -R a+rX agents scripts tasks

run=service-$agent-$number-$(date +%m%d-%H%M%S)
out=results/$run
mkdir -p "$out/ids"
echo "$out"
python3 ../cuad/scripts/host_usage.py >"$out/host.csv" &
recorder=$!

# Not all at once: a server without swap ran out of memory when hundreds stopped together.
stop_all() {
  podman ps -aq --filter label=lean-density | xargs -r -n 4 podman rm -f -t 0 >/dev/null || true
  kill "$recorder" 2>/dev/null || true
}
trap stop_all EXIT

address() { echo "10.$((90 + $1 / 1000)).$(($1 % 1000 / 250 + 1)).$(($1 % 250 + 2))"; }
start() {
  podman run -d --name "$agent-$1" --label lean-density --cgroupns=private --user 1000 \
    --network "lean-density-$(($1 / 1000))" --ip "$(address "$1")" --memory "$limit" \
    --log-driver k8s-file --entrypoint /bin/sh --tmpfs /workspace:rw,mode=1777 \
    -v "./agents/$agent:/config/agent:ro,z" \
    -v "./scripts/serve-agent.sh:/config/bench/serve-agent.sh:ro,z" \
    -e AGENT="$agent" -e PORT="$port" -e MCP_URL="http://$OFFICE/mcp/$agent-$1-$run/current" \
    -e LLM_PROVIDER=openai -e LLM_BASE_URL="$LLM_BASE_URL" "${settings[@]}" \
    "$image" /config/bench/serve-agent.sh >"$out/ids/$1"
}
for ((i = 0; i < number; i++)); do
  start "$i" &
  if (((i + 1) % 4 == 0 || i + 1 == number)); then
    # Wait for these containers only, not for the recorder.
    # shellcheck disable=SC2046
    wait $(jobs -p | grep -vx "$recorder") || true
  fi
done
sleep 20
running=$(podman ps -q --filter label=lean-density | wc -l)
echo "running: $running of $number"
((running == number)) || exit 1

ids=() addresses=()
for ((i = 0; i < number; i++)); do
  ids+=("\"$(<"$out/ids/$i")\"")
  addresses+=("\"$(address "$i")\"")
done
join() { local IFS=, && echo "$*"; }
cat >"$out/run.json" <<END
{"agent": "$agent", "agents": $number, "image": "$image", "limit": "$limit", "office": "$OFFICE", "model": "$LLM_BASE_URL",
 "pause": ${PAUSE:-120}, "duration": ${DURATION:-1200}, "warm_up": ${WARM_UP:-10},
 "warm_up_parallel": $parallel,
 "containers": [$(join "${ids[@]}")], "addresses": [$(join "${addresses[@]}")]}
END

# The containers have no ports on the server, because each port needs a process of its own.
# So the program runs in their network.
podman unshare --rootless-netns python3 scripts/service_load.py "$out"

podman ps -aq --filter label=lean-density |
  xargs podman inspect --format '{{.Name}},{{.State.Status}},{{.State.OOMKilled}}' >"$out/exits.csv"
for ((i = 0; i < number; i += (number + 9) / 10)); do
  podman logs --tail 200 "$agent-$i" >"$out/$i.log" 2>&1 || true
done
echo "finished: $out"
