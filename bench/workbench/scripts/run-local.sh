#!/usr/bin/env bash
# Run one agent with Podman on the chosen tasks, with its own office server.
# Several runs can work at the same time.
#
#   export LLM_BASE_URL=https://.../v1 LLM_MODEL=... LLM_API_KEY=...
#   TASK_LIMIT=3 scripts/run-local.sh tarvik
#
# AGENT is a folder in agents/: tarvik, opencode or opencode-direct.
set -euo pipefail
cd "$(dirname "$0")/.."
config=${1:?usage: run-local.sh AGENT}

case $config in
tarvik*) agent=tarvik image=${IMAGE:-ghcr.io/redhat-et/tarvik:0.23.0} ;;
opencode*) agent=opencode image=${IMAGE:-ghcr.io/anomalyco/opencode:2.6.7} ;;
*) echo "unknown agent: $config" >&2 && exit 2 ;;
esac
: "${LLM_BASE_URL:?set LLM_BASE_URL}" "${LLM_MODEL:?set LLM_MODEL}" "${LLM_API_KEY:?set LLM_API_KEY}"
export LLM_BASE_URL LLM_MODEL LLM_API_KEY LLM_PROVIDER=openai

[[ -d tasks ]] || uv run scripts/tasks.py
podman image exists localhost/office-server ||
  podman build -q -t localhost/office-server -f Containerfile .
podman network exists lean-bench || podman network create lean-bench >/dev/null

run=$config-$(date +%m%d-%H%M%S)-$$
out=results/$run
mkdir -p "$out/calls" "$out/logs"
# The containers run as other users, which must be able to use these files.
chmod 777 "$out/calls" "$out/logs"
chmod -R a+rX tasks agents scripts

podman run -d --rm --name "office-$run" --network lean-bench \
  -v "./$out/calls:/calls:z" localhost/office-server >/dev/null
trap 'podman stop -t 2 "office-$run" >/dev/null' EXIT
for _ in {1..60}; do
  podman exec "office-$run" python3 -c \
    'import urllib.request as u; u.urlopen("http://localhost:8090/healthz")' 2>/dev/null && break
  sleep 0.5
done

podman run --rm --cgroupns=private --user 1000 --network lean-bench \
  --memory "${MEMORY_LIMIT:-2g}" --entrypoint /bin/sh \
  --tmpfs /workspace:rw,mode=1777 \
  -v ./tasks:/workspace/tasks:ro,z \
  -v "./$out/logs:/workspace/logs:z" \
  -v "./agents/$config:/config/agent:ro,z" \
  -v ./scripts/run-agent.sh:/config/bench/run-agent.sh:ro,z \
  -e AGENT="$agent" -e TASK_LIMIT="${TASK_LIMIT:-0}" \
  -e OFFICE_URL="http://office-$run:8090/mcp/$run" \
  -e LLM_PROVIDER -e LLM_BASE_URL -e LLM_MODEL -e LLM_API_KEY \
  "$image" /config/bench/run-agent.sh >"$out/pod.log"

# What the office server needed, to see whether it could slow down the agents.
podman exec "office-$run" sh -c \
  'cat /sys/fs/cgroup/memory.peak; head -1 /sys/fs/cgroup/cpu.stat' >"$out/office.txt" || true
uv run scripts/grade.py "$out"
