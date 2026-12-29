"""Read-only readiness checks. Optional renderers and model services are independent."""

import json
from pathlib import Path

from assurance import PROFILES_ORDER
from engine import RELEASE, analyze
from rulebook import load_package
from showcase import demo_case

ROOT = Path(__file__).resolve().parent
BRIEFS = {lang: f"samples/portfolio/MissedSignal-v1.1.0-interview-{lang}.pdf" for lang in ("en", "zh-HK")}


def valid_replay(report):
    return (
        report["release"] == RELEASE
        and report["timeline"][0]["ingested"] == "2026-12-01T10:03:00+00:00"
        and report["timeline"][0]["available"] == "2026-12-01T10:08:00+00:00"
        and [r["prediction"] for r in report["trial"]] == ["LATE_ARRIVAL", "MATCH", "BELOW_THRESHOLD"]
        and [r["observed_alerts"] for r in report["runs"]] == [0, 0, 0]
        and report["comparison"][0]["matches"] == 0
        and report["comparison"][1]["unique_events"] == 1
    )


def is_pdf(data):
    return data.startswith(b"%PDF-") and b"%%EOF" in data[-1024:]


def check_ui(root):
    assets = root / "static"
    page = (assets / "index.html").read_text(encoding="utf8")
    return (
        "/static/app.js" in page
        and "/static/app.css" in page
        and "v" + RELEASE in (assets / "app.js").read_text(encoding="utf8")
        and all((assets / name).stat().st_size > 0 for name in ("app.css", "demo.js", "demo.css"))
    )


def check_samples(root):
    examples = sorted((root / "examples").glob("*.json"))
    benchmark = json.loads((root / "static/benchmark.json").read_text(encoding="utf8"))
    return (
        len(examples) >= 17
        and all(isinstance(json.loads(f.read_text(encoding="utf8")), dict) for f in examples)
        and benchmark["synthetic"] is True
        and set(benchmark["profiles"]) == set(PROFILES_ORDER)
        and all(
            json.loads((root / "benchmarks" / f).read_text(encoding="utf8"))
            for f in ("rules.json", "stories.json", "gates.json")
        )
        and bool(load_package(root / "rules/authentication"))
    )


def checks(root=ROOT):
    tests = {
        "workspace": lambda: check_ui(root),
        "samples": lambda: check_samples(root),
        "briefs": lambda: all(is_pdf((root / f).read_bytes()) for f in BRIEFS.values()),
        "replay": lambda: all(valid_replay(analyze(demo_case(p))) for p in PROFILES_ORDER),
    }
    results = {}
    for name, check in tests.items():
        try:
            results[name] = bool(check())
        except Exception:
            # Never include filesystem paths, input data or exception details in a public probe.
            results[name] = False
    return results
