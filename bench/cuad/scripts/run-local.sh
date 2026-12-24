#!/usr/bin/env bash
# Run one agent container with Podman, with the same files as on OpenShift.
# Needs cgroup v2 (RHEL 9 and 10, Fedora, or a Podman machine on macOS).
#
#   export LLM_BASE_URL=https://.../v1 LLM_MODEL=... LLM_API_KEY=...
#   CONTRACT_LIMIT=1 scripts/run-local.sh tarvik
#   MOCK=1 scripts/run-local.sh opencode          # no model needed
set -euo pipefail
cd "$(dirname "$0")/.."
agent=${1:?usage: run-local.sh AGENT}

case $agent in
tarvik) image=${IMAGE:-quay.io/panni/tarvik:bench} ;;
opencode) image=${IMAGE:-ghcr.io/anomalyco/opencode:2.6.7} ;;
*) echo "unknown agent: $agent" >&2 && exit 2 ;;
esac

network=()
if [[ -n ${MOCK:-} ]]; then
  podman network exists lean-bench || podman network create lean-bench >/dev/null
  podman run -d --rm --replace --name mock-llm --network lean-bench \
    -v ./scripts/mock_llm.py:/mock_llm.py:ro,z \
    registry.access.redhat.com/ubi10/python-312-minimal:latest \
    python3 /mock_llm.py >/dev/null
  trap 'podman stop -t 1 mock-llm >/dev/null' EXIT
  network=(--network lean-bench)
  export LLM_BASE_URL=http://mock-llm:8080/v1 LLM_MODEL=mock LLM_API_KEY=mock
fi
: "${LLM_BASE_URL:?set LLM_BASE_URL}" "${LLM_MODEL:?set LLM_MODEL}" "${LLM_API_KEY:?set LLM_API_KEY}"
export LLM_BASE_URL LLM_MODEL LLM_API_KEY LLM_PROVIDER=openai

# The container runs as another user, which must be able to read these files.
chmod -R a+rX contracts agents prompt.md scripts

out=results/$agent-local-$(date +%m%d-%H%M%S)
mkdir -p "$out"
podman run --rm --cgroupns=private --user 1000 ${network[@]+"${network[@]}"} \
  --memory "${MEMORY_LIMIT:-2g}" --entrypoint /bin/sh \
  --tmpfs /workspace:rw,mode=1777 \
  -v ./contracts:/workspace/contracts:ro,z \
  -v "./agents/$agent:/config/agent:ro,z" \
  -v ./prompt.md:/config/bench/prompt.md:ro,z \
  -v ./scripts/run-agent.sh:/config/bench/run-agent.sh:ro,z \
  -e AGENT="$agent" -e CONTRACT_LIMIT="${CONTRACT_LIMIT:-0}" \
  -e LLM_PROVIDER -e LLM_BASE_URL -e LLM_MODEL -e LLM_API_KEY \
  "$image" /config/bench/run-agent.sh | tee "$out/pod.log" | grep -v '^@sample\|^@file'
if command -v uv >/dev/null; then
  uv run scripts/report.py "$out"
else
  python3 scripts/report.py "$out"
fi
