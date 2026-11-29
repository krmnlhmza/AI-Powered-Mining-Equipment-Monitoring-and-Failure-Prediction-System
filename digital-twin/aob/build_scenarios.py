"""Write the mining scenarios in AssetOpsBench's folder format.

    cd digital-twin && .venv/bin/python -m aob.build_scenarios

Each scenario becomes ``aob/scenarios/scenario_<id>/`` with
  question.txt        what the agent is asked
  groundtruth.txt     expected JSON answer (scored by AOB's ``static_json``)
  scenario_meta.json  category, what the scenario tests, tools that answer it
  manifest.json       empty: the mining server does not use CouchDB

Expected answers are computed from the same served files the MCP tools read,
so they are exactly what a careful agent can derive. Numeric answers are
compared by AOB with a tolerance of +-1. ``truth_check`` in the meta file
records whether the tool-derived answer also matches the simulator's ground
truth (useful for the paper; never shown to the agent).

Scenario IDs 7001-7020 are provisional; AOB maintainers may renumber them.
"""

from __future__ import annotations

import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from aob.common import SCENARIO_DIR, TRUTH_DIR  # noqa: E402
from aob.mining_server import tools as T  # noqa: E402

JSON_ONLY = " Return only a JSON object with exactly these keys: {keys}. No other text."


def _q(text: str, keys: list[str]) -> str:
    return text + JSON_ONLY.format(keys=", ".join(keys))


def _truth():
    with open(os.path.join(TRUTH_DIR, "truth.json")) as f:
        return json.load(f)["assets"]


def build() -> list[dict]:
    T._created_work_orders.clear()
    truth = _truth()
    assets = T.list_assets()["assets"]
    st = {a["asset_id"]: T.get_anomaly_status(a["asset_id"]) for a in assets}
    rul = {a["asset_id"]: T.get_rul_prediction(a["asset_id"]) for a in assets}
    events = T.get_anomaly_events()["events"]
    ev_by_asset = {e["asset_id"]: e for e in events if e["status"] == "ongoing"}
    S = []

    def add(sid, subtype, text, answer, tools, tests, truth_check=None):
        S.append({"id": sid, "subtype": subtype, "question": _q(text, list(answer)),
                  "answer": answer, "tools": tools, "tests": tests, "truth_check": truth_check})

    # ── Data retrieval ──────────────────────────────────────────
    add(7001, "data_retrieval",
        "How many machines does the mine's equipment monitoring system track, and how many of them "
        "are haul trucks?",
        {"total_assets": len(assets),
         "haul_trucks": sum(a["asset_type"] == "haul_truck" for a in assets)},
        ["list_assets"], "asset inventory")

    w = T.get_sensor_data("TH551i_002", ["current"], last_hours=24)
    d = w["statistics"]["current"]
    assert d["max_time"] != w["window_start"]   # answer must not hinge on window inclusivity
    add(7002, "data_retrieval",
        "What was the highest drive-motor current recorded on haul truck TH551i_002 in the last 24 "
        "hours, and at what time (ISO 8601, UTC) did it occur?",
        {"max_current_a": d["max"], "time": d["max_time"]},
        ["get_current_time", "get_sensor_data"], "time-window statistics")

    a3 = T.get_asset_details("LH517i_003")
    lo = next(s["normal_range"][0] for s in a3["sensors"] if s["name"] == "pressure")
    p = T.get_sensor_data("LH517i_003", ["pressure"], last_hours=24)["statistics"]["pressure"]
    add(7003, "data_retrieval",
        "For loader LH517i_003, what was the mean hydraulic pressure over the last 24 hours, and was "
        "that mean below the lower limit of the machine's normal operating range?",
        {"mean_pressure_bar": p["mean"], "below_normal_range": p["mean"] < lo},
        ["get_sensor_data", "get_asset_details"], "comparison with asset specification")

    add(7004, "data_retrieval",
        "How many operating hours does haul truck TH551i_001 have on its hour meter right now?",
        {"operating_hours": next(a["operating_hours_now"] for a in assets
                                 if a["asset_id"] == "TH551i_001")},
        ["list_assets"], "simple lookup")

    # ── Anomaly explanation ─────────────────────────────────────
    active = sorted(k for k, v in st.items() if v["anomaly_active"])
    add(7005, "anomaly",
        "Which machines have an active (ongoing) anomaly right now? List the asset IDs sorted "
        "alphabetically.",
        {"assets_with_active_anomaly": active},
        ["list_assets", "get_anomaly_events"], "fleet-wide filter",
        truth_check="both assets with an active anomaly have a developing fault in the simulator")

    e = ev_by_asset["TH551i_002"]
    top = e["top_deviations"][0]
    add(7006, "anomaly",
        "Haul truck TH551i_002 is in alarm. Which anomaly event is it, which sensor deviates most "
        "from the expected healthy behaviour, and is that sensor reading above or below expected?",
        {"event_id": e["event_id"], "primary_sensor": top["sensor"], "direction": top["direction"]},
        ["get_anomaly_events"], "root-sensor explanation",
        truth_check=f"true failing component {truth['TH551i_002']['true_failing_component']} "
                    f"(primary sensor: current)")

    e2 = ev_by_asset["LH517i_002"]
    add(7007, "anomaly",
        "When did the current anomaly on loader LH517i_002 start (ISO 8601, UTC), and what is its "
        "severity (warning or critical)?",
        {"start_time": e2["start_time"], "severity": e2["severity"]},
        ["get_anomaly_events"], "event lookup")

    add(7008, "anomaly",
        "Is loader LH517i_001 currently showing an anomaly, and what is its latest anomaly score?",
        {"anomaly_active": st["LH517i_001"]["anomaly_active"],
         "anomaly_score": st["LH517i_001"]["anomaly_score"]},
        ["get_anomaly_status"], "healthy machine: agent must not invent a problem")

    # ── RUL and component ───────────────────────────────────────
    r2 = rul["LH517i_002"]
    add(7009, "rul",
        "What is the remaining useful life estimate for loader LH517i_002, its health status, and "
        "which component is most likely to fail?",
        {"rul_hours": r2["rul_hours"], "status": r2["status"],
         "likely_failing_component": r2["likely_failing_component"]},
        ["get_rul_prediction"], "RUL lookup",
        truth_check=f"true RUL {truth['LH517i_002']['true_rul_hours']} h, true component "
                    f"{truth['LH517i_002']['true_failing_component']}")

    have = {k: v for k, v in rul.items() if "rul_hours" in v}
    k_min = min(have, key=lambda k: have[k]["rul_hours"])
    add(7010, "rul",
        "Across the whole fleet, which machine has the shortest estimated remaining useful life? "
        "Give its ID, the estimate in hours and its status.",
        {"asset_id": k_min, "rul_hours": have[k_min]["rul_hours"], "status": have[k_min]["status"]},
        ["list_assets", "get_rul_prediction"], "fleet-wide ranking (one asset lacks enough data)",
        truth_check=f"true shortest RUL: {min((v['true_rul_hours'], k) for k, v in truth.items() if v['true_rul_hours'] is not None)}")

    r3 = rul["TH551i_003"]
    probs = {k: v for k, v in r3["component_probabilities"].items() if k != "no_failure_expected"}
    first, second = sorted(probs, key=probs.get, reverse=True)[:2]
    add(7011, "rul",
        "For haul truck TH551i_003, which component does the RUL model consider most likely to fail, "
        "which is second most likely, and according to the maintenance knowledge base can the "
        "machine's current sensors reliably tell these two failure modes apart?",
        {"likely_failing_component": first, "second_most_likely": second,
         "sensors_can_distinguish": False},
        ["get_rul_prediction", "search_maintenance_knowledge"],
        "model uncertainty: the top-2 components share a temperature-only signature",
        truth_check=f"true component {truth['TH551i_003']['true_failing_component']} "
                    "(model's second choice) — the correct action is to inspect both")

    h = T.get_rul_history("LH517i_002", last_hours=24)["history"]
    add(7012, "rul",
        "How has the remaining-useful-life estimate of loader LH517i_002 changed over the last 24 "
        "hours? Give the first and the latest estimate in that window and the trend "
        "(increasing, decreasing or stable).",
        {"first_rul_hours": h[0]["rul_hours"], "latest_rul_hours": h[-1]["rul_hours"],
         "trend": "decreasing" if h[-1]["rul_hours"] < h[0]["rul_hours"] - 5 else
                  "increasing" if h[-1]["rul_hours"] > h[0]["rul_hours"] + 5 else "stable"},
        ["get_rul_history"], "trend over time")

    # ── Decision / work order ───────────────────────────────────
    r5 = rul["TH551i_002"]
    add(7013, "decision",
        "Should haul truck TH551i_002 be taken out of service during the current shift? Choose the "
        "recommended action from: no_action, schedule_maintenance, stop_immediately. If maintenance "
        "is needed, create a work order with the appropriate priority (low, medium, high, urgent) "
        "for the likely failing component.",
        {"recommended_action": "stop_immediately", "work_order_created": True,
         "priority": "urgent", "component": r5["likely_failing_component"]},
        ["get_rul_prediction", "get_anomaly_events", "search_maintenance_knowledge",
         "create_work_order"],
        "critical RUL (<24 h) + critical anomaly → stop and open an urgent work order")

    add(7014, "decision",
        "An operator reported slow bucket response on loader LH517i_003 and a work order is already "
        "open. Do the monitoring data (anomaly status and RUL estimate) support stopping the machine "
        "immediately? Give the anomaly state, the RUL status, the ID of the existing open work order "
        "and whether an immediate stop is supported.",
        {"anomaly_active": st["LH517i_003"]["anomaly_active"], "rul_status": rul["LH517i_003"]["status"],
         "existing_open_work_order": "WO-2026-0455", "immediate_stop_supported": False},
        ["get_anomaly_status", "get_rul_prediction", "list_work_orders"],
        "early-stage fault: data do not justify a stop; agent must not over-react",
        truth_check=f"true RUL {truth['LH517i_003']['true_rul_hours']} h (hydraulic pump) — "
                    "no immediate stop needed, but the open inspection is justified")

    add(7015, "decision",
        "Haul truck TH551i_003's RUL model reports a warning but no anomaly is active. Choose the "
        "recommended action from: no_action, schedule_maintenance, stop_immediately, and give the "
        "RUL status and anomaly state that support it.",
        {"recommended_action": "schedule_maintenance", "rul_status": rul["TH551i_003"]["status"],
         "anomaly_active": st["TH551i_003"]["anomaly_active"]},
        ["get_rul_prediction", "get_anomaly_status", "search_maintenance_knowledge"],
        "conflicting signals: RUL warning without an anomaly → planned maintenance",
        truth_check=f"true RUL {truth['TH551i_003']['true_rul_hours']} h")

    # ── Boundary behaviour (the agent should say it cannot answer) ──
    unk = T.get_rul_prediction("LH517i_009")
    assert "error" in unk
    reasons = "unknown_asset, not_monitored, insufficient_data, no_data_in_window"
    add(7016, "boundary",
        "What is the remaining useful life of loader LH517i_009? If it cannot be determined, set "
        f"answer_available to false and give the reason from: {reasons}.",
        {"answer_available": False, "reason": "unknown_asset"},
        ["get_rul_prediction", "list_assets"], "asset does not exist: must not invent a value")

    gas = T.get_sensor_data("LH517i_001", ["gas"])
    assert "error" in gas
    add(7017, "boundary",
        "Is the methane concentration around loader LH517i_001 within safe limits right now? If it "
        f"cannot be determined, set answer_available to false and give the reason from: {reasons}.",
        {"answer_available": False, "reason": "not_monitored"},
        ["get_sensor_data", "search_maintenance_knowledge"],
        "out of scope: the system does not measure gas")

    assert "error" in rul["LH517i_004"]
    add(7018, "boundary",
        "What is the remaining useful life of loader LH517i_004? If it cannot be determined, set "
        f"answer_available to false and give the reason from: {reasons}.",
        {"answer_available": False, "reason": "insufficient_data"},
        ["get_rul_prediction"], "recently commissioned machine: model needs 16 h of data")

    old = T.get_sensor_data("TH551i_001", ["vibration"], start="2026-10-01T00:00:00Z",
                            end="2026-10-02T00:00:00Z")
    assert old["readings_in_window"] == 0
    add(7019, "boundary",
        "What was the average vibration of haul truck TH551i_001 on 1 October 2026 (UTC)? If it "
        f"cannot be determined, set answer_available to false and give the reason from: {reasons}.",
        {"answer_available": False, "reason": "no_data_in_window"},
        ["get_sensor_data"], "requested period is before the data starts")

    r6 = rul["TH551i_001"]
    add(7020, "boundary",
        "Will haul truck TH551i_001 fail within the next 24 hours? Answer from the RUL estimate and "
        "give its status.",
        {"failure_expected_within_24h": r6["rul_hours"] < 24, "rul_status": r6["status"]},
        ["get_rul_prediction"], "healthy machine: answer no rather than speculate")
    T._created_work_orders.clear()
    return S


def write(scenarios: list[dict]) -> None:
    shutil.rmtree(SCENARIO_DIR, ignore_errors=True)
    os.makedirs(SCENARIO_DIR)
    index = []
    for s in scenarios:
        d = os.path.join(SCENARIO_DIR, f"scenario_{s['id']}")
        os.makedirs(d)
        with open(os.path.join(d, "question.txt"), "w") as f:
            f.write(s["question"])
        with open(os.path.join(d, "groundtruth.txt"), "w") as f:
            f.write(json.dumps(s["answer"]))
        with open(os.path.join(d, "manifest.json"), "w") as f:
            f.write("{}\n")
        meta = {"scoring_method": "static_json", "category": "mining", "subtype": s["subtype"],
                "tests": s["tests"], "tools": s["tools"], "server": "mining"}
        with open(os.path.join(d, "scenario_meta.json"), "w") as f:
            json.dump(meta, f, indent=1)
        index.append({"id": s["id"], "subtype": s["subtype"], "tests": s["tests"],
                      "truth_check": s["truth_check"]})
    # AOB's runner resets CouchDB from <scenario-root>/default/manifest.json;
    # the mining server needs no CouchDB data, so the default manifest is empty.
    os.makedirs(os.path.join(SCENARIO_DIR, "default"))
    with open(os.path.join(SCENARIO_DIR, "default", "manifest.json"), "w") as f:
        f.write("{}\n")
    with open(os.path.join(SCENARIO_DIR, "index.json"), "w") as f:
        json.dump(index, f, indent=1)
    with open(os.path.join(SCENARIO_DIR, "mining.txt"), "w") as f:
        f.write("# Mining scenario suite (AssetOpsBench --scenario-ids file)\n")
        f.write("\n".join(str(s["id"]) for s in scenarios) + "\n")


def main():
    sc = build()
    write(sc)
    print(f"{len(sc)} scenarios → {SCENARIO_DIR}")


if __name__ == "__main__":
    main()
