#!/usr/bin/env python3
"""Summarize the minor-revision fixed-slot audit; fail on incomplete runs."""
import csv
import math
import statistics
from collections import defaultdict
from pathlib import Path

here = Path(__file__).resolve().parent
out = here / "ci_results"
prefix = "revision-minor-slot-placement"
runs = defaultdict(dict)
with (out / (prefix + "_scalars.csv")).open(newline="") as f:
    for row in csv.DictReader(f):
        if row.get("type") == "scalar" and row.get("module", "").endswith(".queue"):
            runs[row["run"]][row["name"]] = float(row["value"])
groups = defaultdict(list)
for run, s in runs.items():
    assert s["measured_completed_packets"] == 1000000, run
    assert s["warmup_type1_completions"] == 200000, run
    assert s["available_slots"] == 24 and s["total_slots"] == 24, run
    assert s["frame_ms"] == 10 and s["traffic_model_code"] == 0, run
    assert s["r"] == 30 and s["L_effective"] == 24 // int(s["D"]), run
    key = (int(s["D"]), int(s["slot_layout_code"]), round(s["load_factor_rho_over_rho_sat"], 8))
    groups[key].append((run, s))
expected = {(d, layout, load) for d in (6, 10, 20)
            for layout in ((0,) if d == 20 else (0, 1))
            for load in (0.2, 0.5)}
assert set(groups) == expected, (set(groups), expected)
assert len(runs) == 100 and all(len(g) == 10 for g in groups.values())
def mean_ci(vals):
    assert all(math.isfinite(x) for x in vals)
    return statistics.mean(vals), 2.262157163 * statistics.stdev(vals) / math.sqrt(len(vals))
rows = []
for (d, layout, load), samples in sorted(groups.items()):
    row = dict(D=d, L=24//d, r=30, slot_layout="contiguous" if layout == 0 else "distributed",
               normalized_load=load, lambda_per_ms=round(load*(24//d)/10, 12), repetitions=len(samples))
    for k in ("mean_delay_direct_ms", "blocking_probability", "mean_type1_number",
              "effective_throughput_departures_per_ms", "mean_delay_little_ms"):
        row[k], row[k+"_ci95"] = mean_ci([s[k] for _, s in samples])
    rows.append(row)
with (out / (prefix + "_summary.csv")).open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
print("Verified 100 complete OMNeT++ runs across 10 configuration groups.")
for row in rows:
    print("D={D}, {slot_layout}, load={normalized_load}: {mean_delay_direct_ms:.6f} +/- {mean_delay_direct_ms_ci95:.6f} ms".format(**row))
