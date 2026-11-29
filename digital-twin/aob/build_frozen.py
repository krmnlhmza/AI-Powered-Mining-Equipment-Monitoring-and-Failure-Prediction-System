"""Build the frozen mining dataset for AssetOpsBench scenarios.

    cd digital-twin && .venv/bin/python -m aob.build_frozen

Why frozen: the live simulator is unseeded and tied to wall-clock time, so a
benchmark question asked twice would have two different correct answers.
This script runs the physics simulator with fixed seeds, cuts each machine's
history at a chosen point of its life ("now"), and runs the real detection
and RUL models over that history. The MCP server only replays these files.

Two output folders:
  data/served/  telemetry, model outputs, work orders, knowledge base
                → the only thing the MCP server (and so the agent) can read
  data/truth/   simulator ground truth (true RUL, true failing component,
                damage). Used for scenario checks and the paper; never served.

Time base: one simulated reading every 0.5 operating hours. Timestamps
assume the machine runs continuously, so 1 operating hour = 1 hour.
"""

from __future__ import annotations

import csv
import json
import os
import sys
from datetime import datetime, timedelta, timezone

os.environ.setdefault("OMP_NUM_THREADS", "1")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import numpy as np  # noqa: E402

from aob.common import (ANOMALY_CRITICAL, ANOMALY_WARN, COMPONENTS_EN,  # noqa: E402
                        DATASET_VERSION, MONITORED, NOW_ISO, PHASE_EN,
                        RUL_CRITICAL_H, RUL_WARNING_H, SENSOR_UNITS, SERVED_DIR,
                        SERVED_SENSORS, SITE, TRUTH_DIR)
from aob.knowledge import KNOWLEDGE, WORK_ORDERS  # noqa: E402
from data.simulator import (ALL_PHASES, COMPONENT_NAMES, EQUIPMENT_PROFILES,  # noqa: E402
                            SENSORS, simulate_streams)
from ml.features import BASELINE_READINGS, snapshots_batch  # noqa: E402

NOW = datetime.fromisoformat(NOW_ISO.replace("Z", "+00:00"))
STEP_H = 0.5   # operating hours between readings (3 s × aging factor 600)

# Each benchmark asset: which simulator profile, which life situation.
CASES = [
    {"asset_id": "LH517i_001", "profile": "LH517i_001", "mode": "healthy", "seed": 7101,
     "duration_s": 2400},
    {"asset_id": "LH517i_002", "profile": "LH517i_001", "mode": "failure", "seed": 7200,
     "component": "rulman", "target_rul": 30.0, "require_agreement": True},
    {"asset_id": "LH517i_003", "profile": "LH517i_001", "mode": "failure", "seed": 7300,
     "component": "hidrolik_pompa", "target_rul": 95.0, "require_agreement": False},
    {"asset_id": "LH517i_004", "profile": "LH517i_001", "mode": "healthy", "seed": 7401,
     "duration_s": 30},   # commissioned ~5 h ago → too little data for RUL
    {"asset_id": "TH551i_001", "profile": "TH551i_001", "mode": "healthy", "seed": 7501,
     "duration_s": 2400},
    {"asset_id": "TH551i_002", "profile": "TH551i_001", "mode": "failure", "seed": 7600,
     "component": "motor_sargi", "target_rul": 15.0, "require_agreement": True},
    {"asset_id": "TH551i_003", "profile": "TH551i_001", "mode": "failure", "seed": 7700,
     "component": "sogutma", "target_rul": 45.0, "require_agreement": False},
]


# ─────────────────────────────────────────────────────────────
# Models (the same code paths as ml/evaluate.py and the live service)
# ─────────────────────────────────────────────────────────────
def _models():
    from ml.evaluate import load_monitors
    return load_monitors()


def score_stream(mon, X, prof):
    from ml.evaluate import decisions, scores
    from ml.features import smooth_z_batch
    from ml.train import DT
    sc, z, ctx = scores(mon, X, prof)
    return sc[0], decisions(sc)[0], z[0], smooth_z_batch(z, DT)[0], ctx


def rul_series(snaps: np.ndarray, eq_type: str):
    from app.services.lstm_predictor import _load_rul, rul_from_snapshots
    _, meta = _load_rul()
    out = []
    for k in range(len(snaps)):
        if k + 1 < meta["min_snaps"]:
            out.append(None)
            continue
        out.append(rul_from_snapshots(list(snaps[:k + 1]), eq_type))
    return out, meta


def rul_record(res, last_snap, meta) -> dict:
    comps = meta["components"]
    probs = res["probs"]
    cap = meta["cap"]
    rul_h = round(float(res["rul_saat"]), 1)
    healthy_p = float(probs[len(comps)])
    ci = int(np.argmax(probs[:len(comps)]))
    if rul_h < RUL_CRITICAL_H:
        status = "critical"
    elif rul_h < RUL_WARNING_H:
        status = "warning"
    else:
        status = "healthy"
    likely = COMPONENTS_EN[comps[ci]][0] if status != "healthy" and healthy_p < 0.5 else None
    mean_z = last_snap[:len(MONITORED)]
    j = int(np.argmax(np.abs(mean_z)))
    return {
        "rul_hours": rul_h,
        "rul_at_upper_bound": bool(rul_h >= cap * 0.97),
        "rul_upper_bound_hours": cap,
        "status": status,
        "likely_failing_component": likely,
        "component_probabilities": {COMPONENTS_EN[c][0]: round(float(p), 3)
                                    for c, p in zip(comps, probs)}
                                   | {"no_failure_expected": round(healthy_p, 3)},
        "dominant_sensor": MONITORED[j],
        "dominant_sensor_mean_deviation_sigma": round(float(mean_z[j]), 2),
    }


# ─────────────────────────────────────────────────────────────
def _candidates(case):
    """Yield (stream, unit, cut index, seed) candidates for a case, deterministically."""
    eq = case["profile"]
    if case["mode"] == "healthy":
        s = simulate_streams(eq, 1, case["duration_s"], seed=case["seed"], mode="healthy")
        yield s, 0, s["X"].shape[1] - 1, case["seed"]
        return
    ci = COMPONENT_NAMES.index(case["component"])
    for seed in range(case["seed"], case["seed"] + 80):
        s = simulate_streams(eq, 8, 4800, seed=seed, mode="run_to_failure")
        for u in range(8):
            T = int(s["valid"][u].sum())
            if s["max_damage"][u, T - 1] < 1.0 or int(s["true_comp"][u, T - 1]) != ci:
                continue
            onset = np.nonzero(s["max_damage"][u, :T] > 0)[0]
            if not len(onset) or onset[0] < BASELINE_READINGS + 60:
                continue   # fault must start after commissioning
            k = int(np.argmin(np.abs(s["true_rul"][u, :T] - case["target_rul"])))
            if abs(float(s["true_rul"][u, k]) - case["target_rul"]) > 3:
                continue
            yield s, u, k, seed


def build_case(case, monitors, log):
    eq_type = EQUIPMENT_PROFILES[case["profile"]]["type"]
    prof = EQUIPMENT_PROFILES[case["profile"]]
    mon = monitors[eq_type]
    for s, u, k, seed in _candidates(case):
        X = s["X"][u:u + 1, :k + 1]
        oph = s["op_hours"][u, :k + 1]
        score, dec, z, zs, ctx = score_stream(mon, X, prof)
        (snaps, ends), = snapshots_batch(z[None], ctx, oph[None])
        rul, meta = rul_series(snaps, eq_type)
        last = next((r for r in reversed(rul) if r is not None), None)
        rec = rul_record(last, snaps[-1], meta) if last is not None else None
        true_rul = float(s["true_rul"][u, k])
        true_comp = COMPONENT_NAMES[int(s["true_comp"][u, k])]
        if case["mode"] == "failure" and case.get("require_agreement"):
            ok = (rec is not None and rec["likely_failing_component"] == COMPONENTS_EN[true_comp][0]
                  and abs(rec["rul_hours"] - true_rul) <= max(12.0, 0.35 * true_rul)
                  and dec.any())
            if not ok:
                continue
        truth_txt = (f"true RUL {true_rul:.1f} h ({true_comp})" if case["mode"] == "failure"
                     else "healthy (no fault started)")
        log.append(f"{case['asset_id']}: seed {seed} unit {u} cut {k} — {truth_txt}; "
                   f"model {rec and rec['rul_hours']} h "
                   f"({rec and rec['likely_failing_component']})")
        return {"case": case, "s": s, "u": u, "k": k, "seed": seed, "X": X[0], "oph": oph,
                "score": score, "dec": dec, "z": z, "zs": zs, "snaps": snaps, "ends": ends,
                "rul": rul, "meta": meta, "eq_type": eq_type, "prof": prof, "mon": mon,
                "true_rul": true_rul, "true_comp": true_comp}
    raise RuntimeError(f"no simulation matched case {case['asset_id']}")


# ─────────────────────────────────────────────────────────────
def _ts(oph_now: float, oph: float) -> str:
    # Readings are 0.5 h apart; round to the minute so float noise does not show.
    t = NOW - timedelta(minutes=round(float(oph_now - oph) * 60))
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _expected(b, i):
    """Expected value of each monitored sensor at reading i (healthy-machine model)."""
    from ml.features import targets_batch
    y = targets_batch(b["X"][None, i:i + 1], SENSORS)[0, 0]
    return y - b["z"][i] * b["mon"]["nbm"].sigma


def _episodes(b) -> list:
    dec, score = b["dec"], b["score"]
    out, i, n = [], 0, len(dec)
    oph_now = float(b["oph"][-1])
    while i < n:
        if not dec[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and dec[j + 1]:
            j += 1
        # The 3-reading confirmation means the alarm fires at i; the run of
        # high scores that led to it starts 2 readings earlier.
        seg = slice(i, j + 1)
        p = i + int(np.argmax(score[seg]))
        zp = b["zs"][p]
        exp = _expected(b, p)
        devs = []
        for m in np.argsort(-np.abs(zp))[:3]:
            if abs(zp[m]) < 4:
                continue
            k = MONITORED[m]
            devs.append({"sensor": k, "observed": round(float(b["X"][p, SENSORS.index(k)]), 2),
                         "expected": round(float(exp[m]), 2), "unit": SENSOR_UNITS[k],
                         "deviation_sigma": round(float(zp[m]), 1),
                         "direction": "above" if zp[m] > 0 else "below"})
        peak = float(score[p])
        if devs:
            txt = "; ".join(f"{d['sensor']} {d['direction']} expected ({d['observed']} {d['unit']}, "
                            f"expected ~{d['expected']} under the same operating conditions, "
                            f"{d['deviation_sigma']:+.1f} sigma)" for d in devs)
        else:
            txt = "multi-sensor pattern deviates from healthy behaviour"
        ongoing = j == n - 1
        out.append({
            "asset_id": b["case"]["asset_id"],
            "start_time": _ts(oph_now, b["oph"][i]),
            "end_time": None if ongoing else _ts(oph_now, b["oph"][j]),
            "status": "ongoing" if ongoing else "cleared",
            "duration_hours": round(float(b["oph"][j] - b["oph"][i]) + STEP_H, 1),
            "peak_anomaly_score": round(peak, 3),
            "peak_time": _ts(oph_now, b["oph"][p]),
            "severity": "critical" if peak >= ANOMALY_CRITICAL else "warning",
            "top_deviations": devs,
            "description": f"Anomaly on {b['case']['asset_id']}: {txt}; peak score {peak:.3f}.",
        })
        i = j + 1
    return out


def write_case(b, assets, events, truth):
    aid = b["case"]["asset_id"]
    os.makedirs(f"{SERVED_DIR}/telemetry", exist_ok=True)
    os.makedirs(f"{SERVED_DIR}/monitoring", exist_ok=True)
    os.makedirs(f"{SERVED_DIR}/rul", exist_ok=True)
    oph = b["oph"]
    oph_now = float(oph[-1])
    phase = b["s"]["phase"][b["u"], :b["k"] + 1]

    with open(f"{SERVED_DIR}/telemetry/{aid}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "operating_hours", "phase", *SERVED_SENSORS])
        for i in range(len(oph)):
            ph = ALL_PHASES[int(phase[i])]
            w.writerow([_ts(oph_now, oph[i]), round(float(oph[i]), 1), PHASE_EN.get(ph, ph),
                        *[round(float(b["X"][i, SENSORS.index(k)]), 2) for k in SERVED_SENSORS]])

    with open(f"{SERVED_DIR}/monitoring/{aid}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "anomaly_score", "anomaly_flag", "commissioning",
                    *[f"deviation_sigma_{k}" for k in MONITORED]])
        for i in range(len(oph)):
            w.writerow([_ts(oph_now, oph[i]), round(float(b["score"][i]), 4), int(b["dec"][i]),
                        int(i < BASELINE_READINGS),
                        *[round(float(v), 2) for v in b["zs"][i]]])

    rul_rows = []
    for k, r in enumerate(b["rul"]):
        if r is None:
            continue
        rul_rows.append({"timestamp": _ts(oph_now, oph[b["ends"][k]]),
                         "operating_hours": round(float(oph[b["ends"][k]]), 1),
                         **rul_record(r, b["snaps"][k], b["meta"])})
    with open(f"{SERVED_DIR}/rul/{aid}.json", "w") as f:
        json.dump({"asset_id": aid, "min_summaries_required": b["meta"]["min_snaps"],
                   "summaries_available": len(b["snaps"]), "summary_window_hours": 4.0,
                   "predictions": rul_rows}, f, indent=1)

    prof = b["prof"]
    assets.append({
        "asset_id": aid,
        "asset_type": "loader" if b["eq_type"] == "loader" else "haul_truck",
        "model": prof["model"],
        "description": ("Underground load-haul-dump (LHD) loader" if b["eq_type"] == "loader"
                        else "Underground articulated haul truck"),
        "site": SITE,
        "operating_hours_now": round(oph_now, 1),
        "data_start": _ts(oph_now, oph[0]),
        "data_end": _ts(oph_now, oph[-1]),
        "sensors": [{"name": k, "unit": SENSOR_UNITS[k],
                     "normal_range": list(prof[k]) if k in prof else None}
                    for k in SERVED_SENSORS],
    })
    ev = _episodes(b)
    events.extend(ev)

    s, u, k = b["s"], b["u"], b["k"]
    onset = np.nonzero(s["max_damage"][u, :k + 1] > 0)[0]
    truth[aid] = {
        "simulator_seed": b["seed"], "unit": u, "cut_index": k,
        "true_rul_hours": round(b["true_rul"], 1) if np.isfinite(b["true_rul"]) else None,
        "true_failing_component": (COMPONENTS_EN[b["true_comp"]][0]
                                   if b["case"]["mode"] == "failure" else None),
        "max_damage_now": round(float(s["max_damage"][u, k]), 3),
        "fault_onset_time": _ts(oph_now, oph[onset[0]]) if len(onset) else None,
        "first_alarm_time": ev[0]["start_time"] if ev else None,
    }


def main():
    import shutil
    for d in (SERVED_DIR, TRUTH_DIR):
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
    monitors = _models()
    assets, events, truth, log = [], [], {}, []
    for case in CASES:
        b = build_case(case, monitors, log)
        write_case(b, assets, events, truth)
        print(log[-1])
    events.sort(key=lambda e: e["start_time"])
    for n, e in enumerate(events, 1):
        e["event_id"] = f"EV-{n:04d}"
    with open(f"{SERVED_DIR}/assets.json", "w") as f:
        json.dump(assets, f, indent=1)
    with open(f"{SERVED_DIR}/anomaly_events.json", "w") as f:
        json.dump([{"event_id": e.pop("event_id"), **e} for e in events], f, indent=1)
    with open(f"{SERVED_DIR}/work_orders.json", "w") as f:
        json.dump(WORK_ORDERS, f, indent=1)
    with open(f"{SERVED_DIR}/knowledge.json", "w") as f:
        json.dump(KNOWLEDGE, f, indent=1)
    with open(f"{SERVED_DIR}/meta.json", "w") as f:
        json.dump({"dataset_version": DATASET_VERSION, "current_time": NOW_ISO, "site": SITE,
                   "reading_interval_operating_hours": STEP_H,
                   "note": "Physics-based simulation of mining equipment, not field data."},
                  f, indent=1)
    with open(f"{TRUTH_DIR}/truth.json", "w") as f:
        json.dump({"dataset_version": DATASET_VERSION, "assets": truth,
                   "build_log": log}, f, indent=1)
    print(f"\n{len(assets)} assets, {len(events)} anomaly events → {SERVED_DIR}")


if __name__ == "__main__":
    main()
