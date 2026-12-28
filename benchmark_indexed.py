"""Reproduce synthetic candidate lookup timings vs the pinned v1.0.0 replay.

This optional development harness does not affect runtime, CI gates or verdicts.
It extracts only the original replay function from the fixed public Git commit.
"""
import ast
import json
import platform
import statistics
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import engine

BASE = "66c1c3e1adf6fa12ba3c4c114dfd33eacad7ed80"
ROOT = Path(__file__).resolve().parent


def original():
    source = subprocess.run(["git", "show", f"{BASE}:engine.py"], cwd=ROOT, check=True,
                            capture_output=True, text=True, encoding="utf8").stdout
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == "replay")
    # Baseline replay shares unchanged engine.pipeline; no network or compiler.
    scope = {"timedelta": timedelta, "pipeline": engine.pipeline}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<pinned-baseline-replay>", "exec"), scope)
    return scope["replay"]


def run():
    scan = original()
    base = engine.Case.model_validate(json.loads((ROOT / "examples/01 Late arrival.json").read_text(encoding="utf8")))
    stamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    result = {"baseline_commit": BASE, "candidate_release": engine.RELEASE,
              "python": platform.python_version(), "system": platform.system(),
              "method": "Warmed, alternating 9-run median of replay only; normalized input already loaded; full output exact comparison; excludes validation, JSON, API, browser and PDF time.",
              "caveat": "Single workstation synthetic workloads; possible other host activity. No universal speed or memory claim.",
              "cases": []}
    for n, q, minutes, step, label in [
        (10, 3, 5, 30, "small"),
        (1000, 250, 1, 60, "sparse-pair-cap"),
        (1000, 250, 10080, 1, "dense-pair-cap"),
    ]:
        events = {f"id-{i}": (stamp + timedelta(seconds=step*i),
                 stamp + timedelta(seconds=step*i+i%37), None,
                 ["field"] if i%19 == 0 else [], i%13==0) for i in range(n)}
        runs = [engine.Run(at=stamp+timedelta(seconds=step*(i+1)+7),
                           end=stamp+timedelta(seconds=step*(i+1)), status="ok", alerts=None)
                for i in range(q)]
        c = base.model_copy(update={"runs": runs})
        expected = scan(c, events, minutes)
        replays = {"original": scan, "candidate": engine.replay}
        for func in replays.values():
            if func(c, events, minutes) != expected:
                raise AssertionError("Replay disagrees before timing")
        data = {name: [] for name in replays}
        for i in range(9):
            for name in (list(replays) if i % 2 == 0 else list(reversed(replays))):
                t = time.perf_counter_ns()
                output = replays[name](c, events, minutes)
                data[name].append((time.perf_counter_ns()-t)/1e6)
                if output != expected:
                    raise AssertionError("Timed replay disagrees")
        medians = {k: statistics.median(v) for k,v in data.items()}
        result["cases"].append(dict(case=label, events=n, runs=q, lookback_minutes=minutes,
                                    event_run_pairs=n*q, samples_ms=data, median_ms=medians,
                                    speedup=medians["original"]/medians["candidate"]))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    run()
