#!/usr/bin/env bash
# Download WorkBench (MIT license) at a fixed commit into upstream/.
set -euo pipefail
cd "$(dirname "$0")/.."
commit=49c7dfd00c03d384ec59ea57374f50b766aa5613
if [[ ! -d upstream/.git ]]; then
  git clone -q --filter=blob:none --no-checkout \
    https://github.com/olly-styles/WorkBench.git upstream
fi
git -C upstream sparse-checkout set --no-cone \
  /src/ /data/processed/ /data/raw/ /LICENSE /pyproject.toml
git -C upstream checkout -q "$commit"
echo "WorkBench ${commit:0:7} is in upstream/"
