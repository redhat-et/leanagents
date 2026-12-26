# shellcheck shell=bash disable=SC2034,SC2154
# Functions for run-openshell.sh and levels.sh. Needs a selected OpenShell gateway.
# The caller sets memory, cpu and limit.
ns=${NAMESPACE:-openshell}

# Register the model at LLM_BASE_URL for one agent. The key comes from the
# environment variable LLM_API_KEY and is never an argument.
create_provider() { # AGENT DIRECTORY
  local agent=$1 id=bench-$1 rest host port
  rest=${LLM_BASE_URL#*://}
  rest=${rest%%/*}
  host=${rest%%:*}
  case $rest in
  *:*) port=${rest##*:} ;;
  *) [[ $LLM_BASE_URL == https:* ]] && port=443 || port=80 ;;
  esac
  sed -e "s|@ID@|$id|g" -e "s|@HOST@|$host|" -e "s|@PORT@|$port|" -e "s|@AGENT@|$agent|" \
    -e "s|@ALLOWED_IPS@|${ALLOWED_IPS:+\"$ALLOWED_IPS\"}|" openshell/provider.yaml >"$2/provider.yaml"
  # Replace what an earlier run left.
  openshell provider delete "$id" >/dev/null 2>&1 || true
  openshell profile delete "$id" >/dev/null 2>&1 || true
  openshell profile import -f "$2/provider.yaml"
  openshell provider create --name "$id" --type "$id" --from-existing
}

# The gateway keeps the key until the provider is deleted.
delete_provider() { # AGENT
  openshell provider delete "bench-$1" >/dev/null 2>&1 ||
    echo "Delete the provider bench-$1 yourself: it still holds the key." >&2
}

create_sandbox() { # NAME AGENT CONFIG IMAGE MODEL EXTRA_ENV COMMAND...
  local name=$1 agent=$2 config=$3 image=$4 model=$5 extra=$6 resources
  shift 6
  resources='"requests":{"cpu":"'$cpu'","memory":"'$memory'"},"limits":{"memory":"'$limit'"}'
  openshell sandbox create --name "$name" --from "$image" --policy openshell/policy.yaml \
    --provider "bench-$agent" --no-auto-providers --detach \
    --driver-config-json '{"kubernetes":{"containers":{"agent":{"resources":{'"$resources"'}}}}}' \
    --env "AGENT=$agent" --env "AGENT_CONFIG=/config/agents/$config" --env "$extra" \
    --env "CONTRACT_LIMIT=${CONTRACT_LIMIT:-0}" --env LLM_PROVIDER=openai \
    --env "LLM_BASE_URL=$LLM_BASE_URL" --env "LLM_MODEL=$model" -- "$@"
}
