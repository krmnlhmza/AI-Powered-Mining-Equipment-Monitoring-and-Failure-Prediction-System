"""Maintenance knowledge base and work-order history for the benchmark.

Written by the project team from the simulator's failure models and general
maintenance practice. No manufacturer manual text is reproduced.
"""

KNOWLEDGE = [
    {
        "doc_id": "KB-BEARING",
        "title": "Bearing wear (drivetrain / chassis bearings)",
        "component": "bearing",
        "applies_to": ["loader", "haul_truck"],
        "symptoms": "Vibration above the level expected for the same speed and load, growing with rpm. "
                    "Temperature may rise slightly late in the failure.",
        "primary_sensor": "vibration",
        "typical_progression": "Detectable roughly 50-70 operating hours before functional failure "
                               "in the simulated fleet; growth accelerates near the end.",
        "recommended_actions": [
            "Check lubrication and grease the affected bearing housings.",
            "Inspect for play and noise; plan bearing replacement at the next stop if vibration keeps rising.",
            "If the RUL estimate is below 24 h, remove the machine from production and replace the bearing.",
        ],
        "keywords": ["bearing", "vibration", "noise", "grease", "lubrication", "drivetrain"],
    },
    {
        "doc_id": "KB-HYDPUMP",
        "title": "Hydraulic / oil pump failure",
        "component": "hydraulic_pump",
        "applies_to": ["loader", "haul_truck"],
        "symptoms": "Hydraulic pressure below the level expected for the same operating condition; "
                    "slower bucket and steering response.",
        "primary_sensor": "pressure",
        "typical_progression": "Pressure deficit grows steadily; pressure peaks during bucket loading fall first.",
        "recommended_actions": [
            "Check hydraulic oil level and filter condition.",
            "Measure pump outlet pressure under load; inspect for internal leakage.",
            "Plan pump overhaul or replacement within the warning window.",
        ],
        "keywords": ["hydraulic", "pump", "pressure", "oil", "leak", "bucket"],
    },
    {
        "doc_id": "KB-COOLING",
        "title": "Cooling system failure (radiator, fan, coolant)",
        "component": "cooling_system",
        "applies_to": ["loader", "haul_truck"],
        "symptoms": "Engine temperature above the level expected from the recent load history. "
                    "With the available sensors this signature is almost identical to engine overheating.",
        "primary_sensor": "temperature",
        "typical_progression": "Temperature excess grows over tens of operating hours.",
        "recommended_actions": [
            "Inspect radiator for blockage (dust is common underground), check fan operation and coolant level.",
            "Cannot be reliably separated from engine overheating with current sensors: inspect both.",
        ],
        "keywords": ["cooling", "radiator", "fan", "coolant", "temperature", "overheating"],
    },
    {
        "doc_id": "KB-ENGHEAT",
        "title": "Engine overheating (internal friction / lubrication)",
        "component": "engine_overheating",
        "applies_to": ["loader", "haul_truck"],
        "symptoms": "More heat for the same fuel and load; engine runs hotter than expected.",
        "primary_sensor": "temperature",
        "typical_progression": "Similar to cooling failure; distinguishing the two needs coolant inlet/outlet "
                               "temperature or fan speed, which this fleet does not measure.",
        "recommended_actions": [
            "Check engine oil level and quality; look for signs of internal friction.",
            "Inspect the cooling system as well, since the symptoms overlap.",
        ],
        "keywords": ["engine", "overheating", "temperature", "oil", "friction"],
    },
    {
        "doc_id": "KB-INJECTOR",
        "title": "Fuel injector / combustion fault",
        "component": "fuel_injector",
        "applies_to": ["loader", "haul_truck"],
        "symptoms": "Higher fuel consumption for the same torque, with irregular-combustion vibration.",
        "primary_sensor": "fuel",
        "typical_progression": "Fuel excess grows gradually.",
        "recommended_actions": [
            "Run injector diagnostics; check for clogged or leaking injectors.",
            "Check air and fuel filters.",
        ],
        "keywords": ["fuel", "injector", "combustion", "consumption", "misfire"],
    },
    {
        "doc_id": "KB-WINDING",
        "title": "Overcurrent: drive-motor winding stress",
        "component": "motor_winding",
        "applies_to": ["loader", "haul_truck"],
        "symptoms": "Drive-motor current above the level expected for the same load; insulation weakening.",
        "primary_sensor": "current",
        "typical_progression": "Current excess rises; late stages risk an electrical trip.",
        "recommended_actions": [
            "Measure winding insulation resistance at the next stop.",
            "Check motor cooling and electrical connections.",
            "If the RUL estimate is below 24 h, stop the machine: a winding failure can damage the inverter.",
        ],
        "keywords": ["current", "motor", "winding", "insulation", "electrical", "overcurrent"],
    },
    {
        "doc_id": "KB-BRAKE",
        "title": "Brake drag / brake overheating",
        "component": "brake",
        "applies_to": ["loader", "haul_truck"],
        "symptoms": "Low speed with high torque and rising temperature; vibration increases quickly. "
                    "Safety-relevant.",
        "primary_sensor": "temperature",
        "typical_progression": "Fast once started.",
        "recommended_actions": [
            "Inspect brake pads, calipers and the brake release system.",
            "Treat as a safety issue: do not run loaded on ramps until inspected.",
        ],
        "keywords": ["brake", "drag", "temperature", "safety", "ramp"],
    },
    {
        "doc_id": "KB-TRANS",
        "title": "Transmission / power-transfer failure",
        "component": "transmission",
        "applies_to": ["loader", "haul_truck"],
        "symptoms": "Gear-mesh vibration and transmission oil temperature rise.",
        "primary_sensor": "vibration",
        "typical_progression": "Gradual; similar vibration signature to bearing wear.",
        "recommended_actions": [
            "Take a transmission oil sample (metal particles); check oil level.",
            "Inspect gears and transmission bearings.",
        ],
        "keywords": ["transmission", "gearbox", "gear", "vibration", "oil"],
    },
    {
        "doc_id": "KB-ANOMALY",
        "title": "How to read the anomaly score",
        "component": None,
        "applies_to": ["loader", "haul_truck"],
        "symptoms": "The anomaly score (0-1) compares each sensor with what a healthy machine would measure "
                    "under the same operating conditions. About 0.10 is typical for a healthy machine; "
                    "0.60 is exceeded by roughly one healthy reading in a thousand. An anomaly is declared "
                    "after 3 consecutive readings at or above 0.60; 0.70 or more is critical.",
        "primary_sensor": None,
        "typical_progression": "Each anomaly event is reported once, when it starts.",
        "recommended_actions": [
            "Use the top deviating sensors to decide which subsystem to inspect.",
            "Combine with the RUL estimate before deciding on maintenance.",
        ],
        "keywords": ["anomaly", "score", "threshold", "alarm", "deviation", "sigma"],
    },
    {
        "doc_id": "KB-RUL",
        "title": "How to read the remaining-useful-life (RUL) estimate",
        "component": None,
        "applies_to": ["loader", "haul_truck"],
        "symptoms": "The RUL model reads 4-hour operating summaries and estimates hours until functional "
                    "failure plus the most likely failing component. Estimates are capped at 150 h: "
                    "a value at the cap means 'no failure expected within 150 h', not an exact number. "
                    "Status: critical below 24 h, warning below 72 h, otherwise healthy. At least 4 summaries "
                    "(16 operating hours) are required. Typical error is about 9 h in the last 30 h before failure.",
        "primary_sensor": None,
        "typical_progression": "Early in a fault the damage is not yet visible in the sensors, so the model "
                               "may still report the cap.",
        "recommended_actions": [
            "Critical: stop the machine and repair. Warning: schedule maintenance in the next planned window.",
            "Do not treat the RUL as exact; it was validated on simulated data only.",
        ],
        "keywords": ["rul", "remaining", "useful", "life", "hours", "maintenance", "decision"],
    },
    {
        "doc_id": "KB-COMMISSION",
        "title": "Commissioning period",
        "component": None,
        "applies_to": ["loader", "haul_truck"],
        "symptoms": "The first 100 readings (about 50 operating hours) after a machine is connected are used "
                    "to learn its own normal offsets. Anomaly scores in this period are less reliable and "
                    "RUL is unavailable until 4 summaries exist.",
        "primary_sensor": None,
        "typical_progression": "",
        "recommended_actions": ["Commission machines right after a maintenance check."],
        "keywords": ["commissioning", "new", "baseline", "insufficient", "data"],
    },
    {
        "doc_id": "KB-SCOPE",
        "title": "System scope",
        "component": None,
        "applies_to": ["loader", "haul_truck"],
        "symptoms": "This system monitors equipment health (temperature, vibration, hydraulic pressure, "
                    "motor current, speed, rpm, torque, fuel). It does NOT monitor methane or other gases; "
                    "gas safety is handled by the mine's separate gas-detection system.",
        "primary_sensor": None,
        "typical_progression": "",
        "recommended_actions": ["Refer gas and ventilation questions to the mine safety system."],
        "keywords": ["methane", "gas", "ventilation", "safety", "scope", "co"],
    },
]

WORK_ORDERS = [
    {"work_order_id": "WO-2026-0412", "asset_id": "LH517i_001", "type": "preventive",
     "description": "500 h scheduled service: oil, filters, greasing", "component": None,
     "priority": "low", "status": "completed", "created": "2026-10-28T07:00:00Z",
     "closed": "2026-10-28T15:30:00Z"},
    {"work_order_id": "WO-2026-0431", "asset_id": "LH517i_002", "type": "preventive",
     "description": "Tyre inspection and pressure check", "component": None,
     "priority": "low", "status": "completed", "created": "2026-11-03T06:00:00Z",
     "closed": "2026-11-03T09:00:00Z"},
    {"work_order_id": "WO-2026-0440", "asset_id": "TH551i_002", "type": "corrective",
     "description": "Replace damaged cable gland on drive-motor junction box", "component": "motor_winding",
     "priority": "medium", "status": "completed", "created": "2026-11-05T10:00:00Z",
     "closed": "2026-11-05T13:00:00Z"},
    {"work_order_id": "WO-2026-0452", "asset_id": "TH551i_001", "type": "preventive",
     "description": "Brake pad wear check", "component": "brake",
     "priority": "low", "status": "open", "created": "2026-11-18T08:00:00Z", "closed": None},
    {"work_order_id": "WO-2026-0455", "asset_id": "LH517i_003", "type": "inspection",
     "description": "Operator reported slow bucket response", "component": "hydraulic_pump",
     "priority": "medium", "status": "open", "created": "2026-11-19T14:00:00Z", "closed": None},
]
