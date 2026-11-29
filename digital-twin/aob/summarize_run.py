"""Summarise an AOB run of the mining scenarios as Markdown.

    .venv/bin/python -m aob.summarize_run aob/runs/claude-agent/<model> > summary.md

Reads the evaluator's ``reports/_aggregate.json`` and the trajectories, and
adds the scenario type, the tools the agent called, and the truth_check note.
"""

from __future__ import annotations

import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from aob.common import SCENARIO_DIR  # noqa: E402


def _tools(traj) -> list[str]:
    out = []
    turns = traj.get("turns", []) if isinstance(traj, dict) else []
    for t in turns:
        for c in t.get("tool_calls", []):
            name = c.get("name", "")
            if name.startswith("mcp__mining__"):
                out.append(name.removeprefix("mcp__mining__"))
    return out


def main(run_dir: str) -> None:
    # Raw run folder (reports/_aggregate.json) or saved results folder (_aggregate.json)
    agg_path = os.path.join(run_dir, "reports", "_aggregate.json")
    if not os.path.exists(agg_path):
        agg_path = os.path.join(run_dir, "_aggregate.json")
    agg = json.load(open(agg_path))
    index = {str(x["id"]): x for x in json.load(open(os.path.join(SCENARIO_DIR, "index.json")))}
    trajs = {}
    for p in glob.glob(os.path.join(run_dir, "trajectories", "*.json")):
        t = json.load(open(p))
        trajs[str(t.get("scenario_id"))] = t
    rows, by_type = [], {}
    for r in sorted(agg["results"], key=lambda r: r["scenario_id"]):
        sid = str(r["scenario_id"])
        meta = index.get(sid, {})
        ok = bool(r["score"]["passed"])
        typ = meta.get("subtype", "?")
        by_type.setdefault(typ, [0, 0])
        by_type[typ][0] += ok
        by_type[typ][1] += 1
        gold = open(os.path.join(SCENARIO_DIR, f"scenario_{sid}", "groundtruth.txt")).read().strip()
        tools = _tools(trajs.get(sid, {}).get("trajectory"))
        rows.append((sid, typ, ok, r["score"].get("score", 0.0), gold, r["answer"].strip(),
                     ", ".join(dict.fromkeys(tools)), len(tools)))
    tot = agg["totals"]
    runner = ", ".join(agg.get("runners", [])) if isinstance(agg.get("runners"), list) else agg.get("runners")
    models = ", ".join(agg.get("models", [])) if isinstance(agg.get("models"), list) else agg.get("models")
    print(f"# Mining scenarios: {runner} / {models}\n")
    print(f"**Passed {tot['passed']}/{tot['scored']} ({tot['pass_rate']*100:.0f}%)**, "
          "scored by AssetOpsBench `static_json` (numbers within +-1).\n")
    print("| Type | Passed |\n|---|---|")
    for typ, (p, n) in by_type.items():
        print(f"| {typ} | {p}/{n} |")
    print("\n| ID | Type | Pass | Score | Tool calls | Tools used |\n|---|---|---|---|---|---|")
    for sid, typ, ok, sc, gold, ans, tools, n in rows:
        print(f"| {sid} | {typ} | {'yes' if ok else '**no**'} | {sc:.2f} | {n} | {tools} |")
    fails = [x for x in rows if not x[2]]
    if fails:
        print("\n## Failed scenarios\n")
        for sid, typ, ok, sc, gold, ans, tools, n in fails:
            note = index.get(sid, {}).get("truth_check")
            print(f"**{sid}** ({typ})\n\n- expected: `{gold}`\n- answer: `{ans[:400]}`")
            if note:
                print(f"- truth check: {note}")
            print()


if __name__ == "__main__":
    main(sys.argv[1])
