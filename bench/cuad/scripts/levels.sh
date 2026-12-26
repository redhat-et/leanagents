#!/usr/bin/env bash
# Compare what a Tarvik agent can do at three levels of control: without a shell,
# with a shell, and with a shell in an OpenShell sandbox. No real model or key.
#
#   IMAGE=... ALLOWED_IPS=<Service network> scripts/levels.sh
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/openshell-common.sh
. scripts/openshell-common.sh
: "${IMAGE:?set IMAGE to the Tarvik image from openshell/Containerfile}"
: "${ALLOWED_IPS:?set ALLOWED_IPS to the Service network of the cluster}"
export LLM_BASE_URL=http://probe-llm.$ns.svc.cluster.local:8080/v1 LLM_API_KEY=not-a-real-key
# create_sandbox reads these.
# shellcheck disable=SC2034
memory=32Mi cpu=10m limit=128Mi
out=results/levels-$(date +%m%d-%H%M%S)
mkdir -p "$out"

oc create configmap probe-llm -n "$ns" --from-file=scripts/probe_llm.py \
  --from-file=scripts/mock_llm.py --dry-run=client -o yaml |
  oc apply -n "$ns" -f -
oc apply -n "$ns" -f openshell/levels.yaml
oc rollout restart -n "$ns" deployment/probe-llm
oc rollout status -n "$ns" deployment/probe-llm --timeout=2m

clean() {
  oc delete pod -n "$ns" -l app=levels --ignore-not-found >/dev/null
  openshell sandbox delete level3 >/dev/null 2>&1 || true
}
clean
trap clean EXIT

start_pod() { # LEVEL CONFIG
  sed -e "s|@LEVEL@|$1|g" -e "s|@CONFIG@|$2|" -e "s|@IMAGE@|$IMAGE|" \
    -e "s|@LLM_BASE_URL@|$LLM_BASE_URL|" openshell/level-pod.yaml | oc apply -n "$ns" -f -
}
start_pod level1 tarvik-files-only
start_pod level2 tarvik
create_provider tarvik "$out"
trap 'clean; delete_provider tarvik' EXIT
create_sandbox level3 tarvik tarvik "$IMAGE" level3 HOME=/tmp \
  tarvik ask --config-dir /config/agents/tarvik Start

for ((i = 0; i < 50; i++)); do
  oc logs -n "$ns" deployment/probe-llm >"$out/results.jsonl"
  [[ $(grep -c '"level"' "$out/results.jsonl") -ge 3 ]] && break
  sleep 3
done
oc logs -n "$ns" -l app=levels --prefix --tail=20 >"$out/agents.txt" || true
oc logs -n "$ns" default--level3 -c agent --tail=20 >>"$out/agents.txt" || true
if [[ $(grep -c '"level"' "$out/results.jsonl") -lt 3 ]]; then
  echo "Not all levels have a result. See $out/agents.txt" >&2
  exit 1
fi
uv run scripts/probe_llm.py --table "$out/results.jsonl" | tee "$out/table.md"
