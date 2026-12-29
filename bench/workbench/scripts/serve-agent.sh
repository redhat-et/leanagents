#!/bin/sh
# Runs inside the agent container. Starts the agent as a service that waits for tasks.
# Uses only shell built-ins and coreutils: the Tarvik image has no grep or awk.
set -eu
export HOME=/tmp/home
mkdir -p "$HOME" /workspace/config /workspace/work
cd /workspace/work

case $AGENT in
tarvik)
  cp /config/agent/system-prompt.txt /workspace/config/
  # The same configuration as in run-agent.sh, with the address of the office server.
  while IFS= read -r line; do
    case $line in *@MCP_URL@*) line="${line%%@MCP_URL@*}$MCP_URL${line#*@MCP_URL@}" ;; esac
    printf '%s\n' "$line"
  done </config/agent/agent-config.yaml >/workspace/config/agent-config.yaml
  exec tarvik serve --config-dir /workspace/config --port "$PORT" \
    --llm-timeout 300 --llm-max-tokens 16384
  ;;
opencode)
  mkdir -p "$HOME/.config/opencode"
  cp /config/agent/opencode.json "$HOME/.config/opencode/opencode.json"
  export OPENCODE_SERVER_PASSWORD=bench # only for the test network
  exec opencode serve --hostname 0.0.0.0 --port "$PORT"
  ;;
esac
