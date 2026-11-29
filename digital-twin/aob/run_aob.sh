#!/usr/bin/env bash
# Run the mining scenarios with an AssetOpsBench agent and score them.
#
#   aob/run_aob.sh <path-to-AssetOpsBench> <agent-cli> <model-id> [scenario-id ...]
#
#   agent-cli: claude-agent | openai-agent | deep-agent  (AOB SDK agents that
#              read MCP servers from DEFAULT_SERVER_PATHS)
#   example:   aob/run_aob.sh ~/code/AssetOpsBench claude-agent claude-sonnet-4-5
#
# Prerequisites (once, in the AssetOpsBench checkout; see aob/README.md):
#   1. uv sync
#   2. register the mining server in src/agent/runner.py → DEFAULT_SERVER_PATHS:
#        "mining": Path("<this repo>/digital-twin/aob/mining_server/main.py"),
#   3. LLM API key(s) in AssetOpsBench/.env (e.g. ANTHROPIC_API_KEY / OPENAI_API_KEY)
#      for the agent, and for the LLM judge if you also run it.
#
# Only the mining server is needed; it reads frozen files and does not use CouchDB.
set -euo pipefail

if [ $# -lt 3 ]; then
    sed -n 2,17p "$0"
    exit 1
fi

AOB="$(cd "$1" && pwd)"
AGENT="$2"
MODEL="$3"
shift 3

HERE="$(cd "$(dirname "$0")" && pwd)"
SCEN="$HERE/scenarios"
SLUG="$(echo "$MODEL" | tr '/:' '--')"
OUT="$HERE/runs/$AGENT/$SLUG"
mkdir -p "$OUT/trajectories" "$OUT/reports"

if ! grep -q '"mining"' "$AOB/src/agent/runner.py"; then
    echo "The mining server is not registered in $AOB/src/agent/runner.py." >&2
    echo "Add this line to DEFAULT_SERVER_PATHS:" >&2
    echo "    \"mining\": Path(\"$HERE/mining_server/main.py\")," >&2
    exit 1
fi

if [ $# -gt 0 ]; then
    IDS=("$@")
else
    IDS=()
    while read -r id; do
        [[ -z "$id" || "$id" == \#* ]] || IDS+=("$id")
    done < "$SCEN/mining.txt"
fi

cd "$AOB"
# Expose only the mining server, if the AOB checkout supports the filter
# (see aob/README.md); otherwise the agent also sees AOB's CouchDB servers.
export AOB_MCP_SERVERS="${AOB_MCP_SERVERS:-mining}"
for id in "${IDS[@]}"; do
    q="$(cat "$SCEN/scenario_$id/question.txt")"
    echo "=== scenario $id ($AGENT, $MODEL)"
    AGENT_TRAJECTORY_DIR="$OUT/trajectories" \
        uv run "$AGENT" --model-id "$MODEL" --scenario-id "$id" \
        --run-id "${AGENT}_$id" "$q" || echo "!!! scenario $id failed" >&2
done

echo "=== scoring (static_json)"
uv run evaluate --trajectories "$OUT/trajectories" --scenarios "$SCEN" \
    --scorer-default static_json --reports-dir "$OUT/reports"
echo "Trajectories: $OUT/trajectories"
echo "Reports:      $OUT/reports"
