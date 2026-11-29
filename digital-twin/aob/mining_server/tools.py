"""Mining-equipment tools for AssetOpsBench agents (pure Python, stdlib only).

The functions here are what the MCP server exposes. They read ONLY the frozen
files in ``aob/data/served`` (or ``$MINING_DATA_DIR``). Simulator ground truth
(true RUL, true failing component, damage) lives in ``aob/data/truth`` and is
never opened here, so an agent cannot reach it.

All outputs are English. Every function returns a JSON-serialisable dict;
problems are reported as ``{"error": ...}`` instead of raising, so an agent
sees a clear message (e.g. for an unknown asset or missing data).
"""

from __future__ import annotations

import csv
import json
import os
import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Optional, Union

_DEFAULT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "data", "served")
NUMERIC = ["temperature", "vibration", "pressure", "current", "speed", "rpm", "torque", "fuel"]
MONITORED = ["temperature", "vibration", "pressure", "current", "fuel"]
PRIORITIES = ("low", "medium", "high", "urgent")

_created_work_orders: list[dict] = []   # per server process (one benchmark run)


def data_dir() -> str:
    return os.environ.get("MINING_DATA_DIR", _DEFAULT_DIR)


@lru_cache(maxsize=None)
def _json(name: str):
    with open(os.path.join(data_dir(), name), encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=None)
def _csv(sub: str, asset_id: str) -> tuple:
    with open(os.path.join(data_dir(), sub, f"{asset_id}.csv"), encoding="utf-8") as f:
        return tuple(csv.DictReader(f))


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def _fmt(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _now() -> datetime:
    return _parse(_json("meta.json")["current_time"])


def _assets() -> dict:
    return {a["asset_id"]: a for a in _json("assets.json")}


def _unknown(asset_id: str) -> Optional[dict]:
    if asset_id in _assets():
        return None
    return {"error": f"Unknown asset_id '{asset_id}'. No data exists for this asset.",
            "known_assets": sorted(_assets())}


def _window(last_hours, start, end):
    """Resolve a time window; default is the last 24 h before 'now'."""
    try:
        t1 = _parse(end) if end else _now()
        if start:
            t0 = _parse(start)
        else:
            t0 = t1 - timedelta(hours=float(last_hours if last_hours is not None else 24))
    except (ValueError, TypeError) as e:
        return None, None, {"error": f"Invalid time window: {e}. Use ISO 8601, e.g. 2026-11-19T06:00:00Z."}
    if t0 > t1:
        return None, None, {"error": "Start time is after end time."}
    return t0, t1, None


def _sensor_list(sensors) -> Union[list, dict]:
    if sensors is None or sensors == "" or sensors == []:
        return list(NUMERIC)
    if isinstance(sensors, str):
        sensors = [s.strip() for s in sensors.split(",") if s.strip()]
    bad = [s for s in sensors if s not in NUMERIC]
    if bad:
        note = (" Methane/gas is not measured by this system (see knowledge base: System scope)."
                if any(b.lower() in ("gas", "methane", "ch4") for b in bad) else "")
        return {"error": f"Unknown sensor(s): {bad}. Available: {NUMERIC}.{note}"}
    return list(sensors)


# ─────────────────────────────────────────────────────────────
# Tools
# ─────────────────────────────────────────────────────────────
def get_current_time() -> dict:
    """Current date/time of the scenario (data is frozen at this moment)."""
    m = _json("meta.json")
    return {"current_time": m["current_time"], "site": m["site"], "dataset": m["dataset_version"],
            "note": m["note"]}


def list_assets() -> dict:
    """All monitored machines with type, model and operating hours."""
    out = []
    for a in _json("assets.json"):
        out.append({k: a[k] for k in ("asset_id", "asset_type", "model", "description", "site",
                                       "operating_hours_now", "data_start", "data_end")})
    return {"assets": out, "count": len(out)}


def get_asset_details(asset_id: str) -> dict:
    """Asset record including each sensor's unit and normal operating range."""
    err = _unknown(asset_id)
    return err or _assets()[asset_id]


def get_sensor_data(asset_id: str, sensors: Optional[Union[list[str], str]] = None, last_hours: Optional[float] = None,
                    start: Optional[str] = None, end: Optional[str] = None,
                    max_points: int = 60) -> dict:
    """Sensor readings in a time window with per-sensor min/max/mean/last.

    Readings are every 0.5 operating hours; long windows are downsampled to
    ``max_points`` rows, but the statistics always use every reading."""
    err = _unknown(asset_id)
    if err:
        return err
    sl = _sensor_list(sensors)
    if isinstance(sl, dict):
        return sl
    t0, t1, err = _window(last_hours, start, end)
    if err:
        return err
    rows = [r for r in _csv("telemetry", asset_id) if t0 <= _parse(r["timestamp"]) <= t1]
    if not rows:
        a = _assets()[asset_id]
        return {"asset_id": asset_id, "window_start": _fmt(t0), "window_end": _fmt(t1),
                "readings_in_window": 0,
                "message": f"No readings in this window. Data available from {a['data_start']} "
                           f"to {a['data_end']}."}
    stats = {}
    for s in sl:
        v = [float(r[s]) for r in rows]
        i_max, i_min = max(range(len(v)), key=v.__getitem__), min(range(len(v)), key=v.__getitem__)
        stats[s] = {"min": round(v[i_min], 2), "min_time": rows[i_min]["timestamp"],
                    "max": round(v[i_max], 2), "max_time": rows[i_max]["timestamp"],
                    "mean": round(sum(v) / len(v), 2), "last": round(v[-1], 2)}
    max_points = max(1, min(int(max_points or 60), 500))
    step = max(1, -(-len(rows) // max_points))
    sample = rows[::step]
    if sample[-1] is not rows[-1]:
        sample.append(rows[-1])
    return {
        "asset_id": asset_id, "window_start": _fmt(t0), "window_end": _fmt(t1),
        "readings_in_window": len(rows), "units": {s: _unit(asset_id, s) for s in sl},
        "statistics": stats,
        "readings": [{"timestamp": r["timestamp"], "phase": r["phase"],
                      **{s: float(r[s]) for s in sl}} for r in sample],
        "downsampled_every_n_readings": step,
    }


def _unit(asset_id: str, sensor: str) -> str:
    return next(s["unit"] for s in _assets()[asset_id]["sensors"] if s["name"] == sensor)


def get_anomaly_status(asset_id: str) -> dict:
    """Latest anomaly score, whether an anomaly is active, and current sensor deviations."""
    err = _unknown(asset_id)
    if err:
        return err
    rows = _csv("monitoring", asset_id)
    r = rows[-1]
    dev = {k: float(r[f"deviation_sigma_{k}"]) for k in MONITORED}
    active = [e for e in _json("anomaly_events.json")
              if e["asset_id"] == asset_id and e["status"] == "ongoing"]
    score = float(r["anomaly_score"])
    return {
        "asset_id": asset_id, "timestamp": r["timestamp"], "anomaly_score": score,
        "anomaly_active": bool(int(r["anomaly_flag"])),
        "active_event_id": active[0]["event_id"] if active else None,
        "in_commissioning_period": bool(int(r["commissioning"])),
        "thresholds": {"warning": 0.6, "critical": 0.7, "confirmation_readings": 3},
        "sensor_deviation_sigma": dev,
        "largest_deviation_sensor": max(dev, key=lambda k: abs(dev[k])),
    }


def get_anomaly_events(asset_id: Optional[str] = None, status: Optional[str] = None,
                       last_hours: Optional[float] = None) -> dict:
    """Anomaly events (one per episode), optionally filtered by asset, status
    ('ongoing' / 'cleared') or start within the last N hours."""
    if asset_id:
        err = _unknown(asset_id)
        if err:
            return err
    ev = _json("anomaly_events.json")
    if asset_id:
        ev = [e for e in ev if e["asset_id"] == asset_id]
    if status:
        ev = [e for e in ev if e["status"] == status]
    if last_hours is not None:
        t0 = _now() - timedelta(hours=float(last_hours))
        ev = [e for e in ev if _parse(e["start_time"]) >= t0]
    return {"events": ev, "count": len(ev)}


def get_rul_prediction(asset_id: str) -> dict:
    """Latest remaining-useful-life estimate (hours) and likely failing component."""
    err = _unknown(asset_id)
    if err:
        return err
    r = _json(f"rul/{asset_id}.json")
    if not r["predictions"]:
        return {"asset_id": asset_id,
                "error": f"Insufficient data for a RUL estimate: {r['summaries_available']} of "
                         f"{r['min_summaries_required']} required 4-hour operating summaries available.",
                "summaries_available": r["summaries_available"],
                "min_summaries_required": r["min_summaries_required"]}
    p = r["predictions"][-1]
    return {"asset_id": asset_id, **p,
            "interpretation": ("At the upper bound: no failure expected within "
                               f"{p['rul_upper_bound_hours']:.0f} h." if p["rul_at_upper_bound"] else
                               f"Estimated {p['rul_hours']} operating hours to functional failure."),
            "model": "LSTM over 4-hour operating summaries (validated on simulated data only)"}


def get_rul_history(asset_id: str, last_hours: Optional[float] = None) -> dict:
    """RUL estimates over time (one per 4-hour summary) to show the trend."""
    err = _unknown(asset_id)
    if err:
        return err
    preds = _json(f"rul/{asset_id}.json")["predictions"]
    if last_hours is not None:
        t0 = _now() - timedelta(hours=float(last_hours))
        preds = [p for p in preds if _parse(p["timestamp"]) >= t0]
    return {"asset_id": asset_id, "count": len(preds),
            "history": [{k: p[k] for k in ("timestamp", "rul_hours", "status",
                                           "likely_failing_component")} for p in preds]}


_WORD = re.compile(r"[a-z0-9]+")


def search_maintenance_knowledge(query: str, top_k: int = 3) -> dict:
    """Keyword search over the maintenance knowledge base (failure modes,
    symptoms, recommended actions, how to read scores, system scope)."""
    terms = set(_WORD.findall((query or "").lower()))
    if not terms:
        return {"error": "Empty query."}
    scored = []
    for d in _json("knowledge.json"):
        text = " ".join([d["title"], d["symptoms"], d.get("component") or "",
                         " ".join(d["recommended_actions"])]).lower()
        words = set(_WORD.findall(text))
        s = 3 * len(terms & set(d["keywords"])) + len(terms & words)
        if s:
            scored.append((s, d))
    scored.sort(key=lambda x: -x[0])
    hits = [d for _, d in scored[:max(1, min(int(top_k or 3), 10))]]
    return {"query": query, "results": [{k: v for k, v in d.items() if k != "keywords"}
                                        for d in hits], "count": len(hits)}


def list_work_orders(asset_id: Optional[str] = None, status: Optional[str] = None) -> dict:
    """Work orders (history plus any created in this session)."""
    if asset_id:
        err = _unknown(asset_id)
        if err:
            return err
    wos = list(_json("work_orders.json")) + _created_work_orders
    if asset_id:
        wos = [w for w in wos if w["asset_id"] == asset_id]
    if status:
        wos = [w for w in wos if w["status"] == status]
    return {"work_orders": wos, "count": len(wos)}


def create_work_order(asset_id: str, description: str, priority: str = "medium",
                      component: Optional[str] = None, work_type: str = "corrective") -> dict:
    """Create a maintenance work order. priority: low / medium / high / urgent."""
    err = _unknown(asset_id)
    if err:
        return err
    if priority not in PRIORITIES:
        return {"error": f"Invalid priority '{priority}'. Use one of {list(PRIORITIES)}."}
    if not (description or "").strip():
        return {"error": "A description is required."}
    n = len(_json("work_orders.json")) + len(_created_work_orders) + 1
    wo = {"work_order_id": f"WO-2026-{1000 + n}", "asset_id": asset_id, "type": work_type,
          "description": description.strip(), "component": component, "priority": priority,
          "status": "open", "created": _fmt(_now()), "closed": None}
    _created_work_orders.append(wo)
    return {"created": wo}


TOOLS = [get_current_time, list_assets, get_asset_details, get_sensor_data, get_anomaly_status,
         get_anomaly_events, get_rul_prediction, get_rul_history, search_maintenance_knowledge,
         list_work_orders, create_work_order]
