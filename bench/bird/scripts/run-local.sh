#!/usr/bin/env bash
# Run one agent with Podman on the chosen questions. Several runs can work at the same time.
#
#   export LLM_BASE_URL=https://.../v1 LLM_MODEL=... LLM_API_KEY=...
#   TASK_LIMIT=3 scripts/run-local.sh tarvik
set -euo pipefail
cd "$(dirname "$0")/.."
agent=${1:?usage: run-local.sh AGENT}

case $agent in
tarvik) version=${VERSION:-0.23.1} ;;
opencode) version=${VERSION:-2.6.7} ;;
*) echo "unknown agent: $agent" >&2 && exit 2 ;;
esac
: "${LLM_BASE_URL:?set LLM_BASE_URL}" "${LLM_MODEL:?set LLM_MODEL}" "${LLM_API_KEY:?set LLM_API_KEY}"
export LLM_BASE_URL LLM_MODEL LLM_API_KEY LLM_PROVIDER=openai

[[ -d data/db ]] || uv run scripts/fetch.py
[[ -d tasks ]] || uv run scripts/tasks.py
image=localhost/bird-$agent:$version
podman image exists "$image" ||
  podman build -q --pull=newer --platform "linux/$(podman info --format '{{.Host.Arch}}')" \
    --build-arg VERSION="$version" -t "$image" -f "images/$agent.Containerfile" images

# The databases go into a volume. On a Mac, a mounted folder is so slow that queries mostly
# wait, and then the CPU numbers are too low.
if ! podman volume exists bird-db; then
  podman volume rm -f bird-db-new >/dev/null
  podman run --rm --user 0 --entrypoint /bin/sh -v ./data/db:/from:ro,z -v bird-db-new:/to \
    "$image" -c 'cp /from/*.sqlite /to/ && chmod -R a+rX /to'
  podman volume rename bird-db-new bird-db
fi

run=$agent-$(date +%m%d-%H%M%S)-$$
out=results/$run
mkdir -p "$out/logs"
# The container runs as another user, which must be able to use these files.
chmod 777 "$out/logs"
chmod -R a+rX tasks agents scripts

podman run --rm --cgroupns=private --user 1000 \
  --memory "${MEMORY_LIMIT:-2g}" --entrypoint /bin/sh \
  --tmpfs /workspace:rw,mode=1777 \
  -v bird-db:/workspace/db:ro \
  -v ./tasks:/workspace/tasks:ro,z \
  -v "./$out/logs:/workspace/logs:z" \
  -v "./agents/$agent:/config/agent:ro,z" \
  -v ./scripts/run-agent.sh:/config/bench/run-agent.sh:ro,z \
  -e AGENT="$agent" -e TASK_LIMIT="${TASK_LIMIT:-0}" \
  -e LLM_PROVIDER -e LLM_BASE_URL -e LLM_MODEL -e LLM_API_KEY \
  "$image" /config/bench/run-agent.sh >"$out/pod.log"

uv run scripts/grade.py "$out"
