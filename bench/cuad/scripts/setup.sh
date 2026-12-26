#!/usr/bin/env bash
# Prepare a fresh OpenShift cluster. Safe to run again.
#
#   export LLM_BASE_URL=https://.../v1 LLM_MODEL=... LLM_API_KEY=...
#   scripts/setup.sh           # use the real model
#   scripts/setup.sh --mock    # use the mock model server
#   SPIKE_RATE=0.125 scripts/setup.sh --mock    # with memory spikes in 1 of 8 contracts
set -euo pipefail
cd "$(dirname "$0")/.."
ns=${NAMESPACE:-lean-bench}

if [[ ${1:-} == --mock ]]; then
  export LLM_BASE_URL=http://mock-llm:8080/v1 LLM_MODEL=mock LLM_API_KEY=mock
fi
: "${LLM_BASE_URL:?set LLM_BASE_URL}" "${LLM_MODEL:?set LLM_MODEL}" "${LLM_API_KEY:?set LLM_API_KEY}"

apply() { oc apply -n "$ns" --server-side --force-conflicts -f -; }
configmap() { oc create configmap "$@" --dry-run=client -o yaml | apply; }

oc get namespace "$ns" >/dev/null 2>&1 || oc create namespace "$ns"

# Pass the key through a pipe, so that it does not appear in the process list.
oc create secret generic llm-secret --dry-run=client -o yaml --from-env-file=<(
  printf 'LLM_PROVIDER=openai\nLLM_BASE_URL=%s\nLLM_MODEL=%s\nLLM_API_KEY=%s\n' \
    "$LLM_BASE_URL" "$LLM_MODEL" "$LLM_API_KEY"
) | apply

configmap contracts --from-file=contracts
configmap bench --from-file=prompt.md --from-file=scripts/run-agent.sh
configmap tarvik-config --from-file=agents/tarvik
configmap tarvik-files-only-config --from-file=agents/tarvik-files-only
configmap tarvik-jq-config --from-file=agents/tarvik-jq
configmap tarvik-tool-list-config --from-file=agents/tarvik-tool-list
configmap opencode-config --from-file=agents/opencode

if [[ ${1:-} == --mock ]]; then
  configmap mock-llm --from-file=scripts/mock_llm.py
  sed "s|@SPIKE_RATE@|${SPIKE_RATE:-0}|" openshift/mock-llm.yaml | apply
  oc rollout restart -n "$ns" deployment/mock-llm
  oc rollout status -n "$ns" deployment/mock-llm --timeout=5m
fi
echo "Ready: namespace $ns, model $LLM_MODEL"
