"""Shared constants for the AssetOpsBench (AOB) mining package.

Everything an agent can see is in English; the dashboard stays Turkish.
"""

from __future__ import annotations

import os

AOB_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(AOB_DIR, "data")
SERVED_DIR = os.path.join(DATA_DIR, "served")   # the only folder the MCP server reads
TRUTH_DIR = os.path.join(DATA_DIR, "truth")     # simulator ground truth — never served
SCENARIO_DIR = os.path.join(AOB_DIR, "scenarios")

DATASET_VERSION = "mining-frozen-v1"
NOW_ISO = "2026-11-20T06:00:00Z"   # frozen "current time" for every scenario
SITE = "Underground Mine A (simulated)"

# Simulator component key → (English id, English name, subsystem)
COMPONENTS_EN = {
    "rulman":         ("bearing", "Bearing wear", "Drivetrain / chassis bearing"),
    "hidrolik_pompa": ("hydraulic_pump", "Hydraulic / oil pump failure", "Hydraulic system pump"),
    "sogutma":        ("cooling_system", "Cooling system failure", "Cooling: radiator and fan"),
    "motor_isi":      ("engine_overheating", "Engine overheating", "Engine: internal friction and lubrication"),
    "enjektor":       ("fuel_injector", "Fuel injector / combustion fault", "Powertrain: fuel injection"),
    "motor_sargi":    ("motor_winding", "Overcurrent: drive-motor winding stress", "Electric drive motor winding"),
    "fren":           ("brake", "Brake drag / overheating", "Brake system"),
    "transmisyon":    ("transmission", "Transmission / power-transfer failure", "Powertrain: gearbox"),
}

SENSOR_UNITS = {
    "temperature": "degC", "vibration": "mm/s RMS", "pressure": "bar", "current": "A",
    "speed": "km/h", "rpm": "rpm", "torque": "Nm", "fuel": "L/h",
}
# Sensors the agent can read. Methane (gas) is deliberately absent: gas
# safety is outside the scope of this monitoring system.
SERVED_SENSORS = list(SENSOR_UNITS)
MONITORED = ["temperature", "vibration", "pressure", "current", "fuel"]   # model targets

PHASE_EN = {"kotu_yol": "rough_road"}   # all other phase names are already English

RUL_CRITICAL_H = 24.0   # same thresholds as the live dashboard
RUL_WARNING_H = 72.0
ANOMALY_WARN = 0.6
ANOMALY_CRITICAL = 0.7
