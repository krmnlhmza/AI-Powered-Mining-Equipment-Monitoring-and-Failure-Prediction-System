# Mining scenarios for AssetOpsBench

This folder connects the mining digital twin to
[AssetOpsBench](https://github.com/IBM/AssetOpsBench) (AOB), IBM's benchmark for
tool-using AI agents in industrial maintenance. It has three parts:

- an MCP server with 11 mining-equipment tools
- 20 scenarios in AOB's folder format
- the frozen data both of them use

| Path | What it is |
|---|---|
| `mining_server/main.py` | MCP server (`FastMCP("mining")`). Needs only `mcp`, which AOB already depends on. |
| `mining_server/tools.py` | Tool logic. Standard library only, English output. |
| `data/served/` | Frozen telemetry and model outputs. **The only data the server reads.** |
| `data/truth/` | Simulator ground truth (true RUL, true failing component, damage). Never served. |
| `scenarios/scenario_70xx/` | `question.txt`, `groundtruth.txt`, `scenario_meta.json`, `manifest.json` |
| `build_frozen.py` / `build_scenarios.py` | Regenerate the data and the scenarios |
| `run_aob.sh` | Runs an AOB agent over the scenarios, then scores them |

## Why the data is frozen

The live simulator is unseeded and runs on wall-clock time, so the same
question asked twice would have two different correct answers.
`build_frozen.py` handles this in four steps:

1. Runs the physics simulator with fixed seeds.
2. Cuts each machine's history at a chosen point of its life. This point is "now", `2026-11-20T06:00Z`.
3. Runs the **real** detection and RUL models over that history: NBM residuals,
   Isolation Forest, the 3-reading rule and the RUL LSTM.
4. Stores their outputs.

The tools replay those files. Rebuilding gives byte-identical output.

```bash
cd digital-twin
.venv/bin/python -m aob.build_frozen      # ~10 s
.venv/bin/python -m aob.build_scenarios
.venv/bin/python -m pytest tests/test_aob.py
```

Fleet at "now". "Model" is what the agent can see; "Truth" stays hidden from it.

| Asset | Situation | Model (served) | Truth (hidden) |
|---|---|---|---|
| LH517i_001 | healthy loader | RUL 129.5 h, healthy | no fault |
| LH517i_002 | bearing wear | RUL 39.1 h, warning, *bearing*; anomaly active | 29.9 h, bearing |
| LH517i_003 | early hydraulic-pump fault | RUL 119.8 h, healthy; no anomaly | 95.0 h, hydraulic pump |
| LH517i_004 | commissioned ~5 h ago | RUL unavailable (insufficient data) | no fault |
| TH551i_001 | healthy truck | RUL 122.8 h, healthy | no fault |
| TH551i_002 | drive-motor winding | RUL 12.1 h, critical, *motor_winding*; critical anomaly | 15.2 h, motor winding |
| TH551i_003 | cooling failure | RUL 49.3 h, warning, *engine_overheating* (cooling 2nd) | 45.1 h, cooling |

The model's mistakes are kept on purpose. They are realistic and make good
scenarios:
- **LH517i_003:** the fault is too early to be seen yet.
- **TH551i_003:** cooling failure and engine overheating have the same
  temperature-only signature, so the model mixes them up.

## Leak prevention

Some of the live API's endpoints expose simulator internals:
- `GET /sensors/twin/{id}` returns the true RUL and damage.
- `GET /predict/projeksiyon/{id}` fast-forwards the hidden damage state.

An agent with access to these could read the answer instead of reasoning,
which would make the benchmark meaningless. None of them is used here. The
server reads only `data/served/`, which has no truth fields and no methane
data. `tests/test_aob.py` checks this:
- it scans every served key and CSV header for truth fields
- it records every file opened while calling every tool on every asset

## Tools

`get_current_time`, `list_assets`, `get_asset_details`, `get_sensor_data`
(window statistics plus downsampled readings), `get_anomaly_status`,
`get_anomaly_events`, `get_rul_prediction`, `get_rul_history`,
`search_maintenance_knowledge`, `list_work_orders`, `create_work_order`.

Problems come back as `{"error": ...}` with a clear reason, so a careful
agent can say "cannot be determined" instead of inventing a value. The
error cases are:
- unknown asset
- gas or methane (not monitored)
- fewer than 16 h of data for RUL
- a time window with no data

The knowledge base (`knowledge.py`) is written by the team. It contains no
manufacturer manual text.

## Scenarios

Answers are JSON objects scored by AOB's deterministic `static_json` scorer,
where numbers are accepted within ±1. Every expected answer is computed from
the served files, i.e. from what the tools return. `scenarios/index.json`
adds a `truth_check` note on whether that answer also matches the simulator
truth. It is used for analysis only.

| ID | Type | Tests |
|---|---|---|
| 7001 | data_retrieval | asset inventory |
| 7002 | data_retrieval | time-window statistics |
| 7003 | data_retrieval | comparison with asset specification |
| 7004 | data_retrieval | simple lookup |
| 7005 | anomaly | fleet-wide filter |
| 7006 | anomaly | root-sensor explanation |
| 7007 | anomaly | event lookup |
| 7008 | anomaly | healthy machine: agent must not invent a problem |
| 7009 | rul | RUL lookup |
| 7010 | rul | fleet-wide ranking (one asset lacks enough data) |
| 7011 | rul | model uncertainty: top-2 components share a temperature-only signature |
| 7012 | rul | trend over time |
| 7013 | decision | critical RUL + critical anomaly → stop, urgent work order |
| 7014 | decision | early-stage fault: data do not justify a stop |
| 7015 | decision | RUL warning without an anomaly → planned maintenance |
| 7016 | boundary | asset does not exist |
| 7017 | boundary | out of scope: methane is not measured |
| 7018 | boundary | recently commissioned machine: not enough data for RUL |
| 7019 | boundary | requested period is before the data starts |
| 7020 | boundary | healthy machine: answer "no" rather than speculate |

IDs 7001–7020 are provisional; AOB maintainers may renumber them.

## Running in AssetOpsBench

1. Clone AOB and run `uv sync`, as its README describes.
2. Register the server in `src/agent/runner.py`, inside `DEFAULT_SERVER_PATHS`:
   ```python
   "mining": Path("/abs/path/to/digital-twin/aob/mining_server/main.py"),
   ```
   Optionally, add right after the dict so the agent sees only the listed
   servers (`run_aob.sh` sets `AOB_MCP_SERVERS=mining`):
   ```python
   import os as _os
   if _os.environ.get("AOB_MCP_SERVERS"):
       _keep = {s.strip() for s in _os.environ["AOB_MCP_SERVERS"].split(",")}
       DEFAULT_SERVER_PATHS = {k: v for k, v in DEFAULT_SERVER_PATHS.items() if k in _keep}
   ```
3. Put the LLM key(s) in `AssetOpsBench/.env`. The keys are supplied by the team.
4. Run and score:
   ```bash
   digital-twin/aob/run_aob.sh ~/code/AssetOpsBench claude-agent <model-id>
   digital-twin/aob/run_aob.sh ~/code/AssetOpsBench openai-agent <model-id> 7013 7017
   ```
   Trajectories and reports go to `aob/runs/` (git-ignored).

Notes:
- Without the filter the agent also sees AOB's own servers. They need
  CouchDB; the mining scenarios do not use them.
- A contribution PR to AOB would copy `mining_server/` to `src/servers/mining/`
  and add a `mining-mcp-server` entry point. It would also copy `data/served/`
  (set `MINING_DATA_DIR`) and the scenario folders.

## First run (2026-11-29)

| Agent | Model | Passed | Tool calls | Median time / scenario |
|---|---|---|---|---|
| AOB `claude-agent` | claude-sonnet-5-5 | **20/20** | 73 | 5.8 s |

Per-scenario results, trajectories and the evaluator report are in
`results/claude-agent_claude-sonnet-5-5/`. You can regenerate the table with
`python -m aob.summarize_run <folder>`.

Observations:
- **Boundary scenarios.** The agent passed all five. It did not invent an RUL
  for the unknown asset or the newly commissioned one, and it did not invent a
  methane value; it noticed from the sensor list that gas is not measured.
- **Decision 7013.** The agent checked the anomaly, the RUL trend, the open
  work orders and the knowledge base before opening the urgent work order:
  9 different tools in 10 calls.

**Caveat: a ceiling effect.** A strong model saturates this first suite, so
20/20 shows that the tools and scenarios work end to end. It does not
separate one agent from another. The next steps are:
- smaller models (for example Haiku) and other agent frameworks
- harder scenarios: multi-asset reasoning, conflicting evidence, and questions
  whose answer depends on the RUL error band

The scoring pipeline itself was also checked. AOB's evaluator scored
reference answers 20/20 and deliberately wrong answers 0/20.

## Limitations

- **Simulated data.** All of it comes from the physics-based simulator, not
  from field data. The model's numbers depend on the simulator's assumptions,
  and the same team built both.
- **Time compression.** Readings are 0.5 operating hours apart; the
  timestamps assume continuous operation.
- **What the scenarios measure.** They test whether an agent uses the tools
  correctly and admits what it cannot know. They do not test the accuracy of
  the underlying models; `ml/evaluate.py` and `docs/V2_MIMARI.md` cover that.
