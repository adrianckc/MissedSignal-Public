"""Standalone interview exercise generated only from the synthetic fixture below."""

from datetime import datetime, timedelta, timezone
from functools import lru_cache
import json

from assurance import PROFILES_ORDER
from corpus import CLOCKS, encode
from engine import RELEASE, analyze
from rule_report import PLATFORMS

START = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
WINDOWS = (5, 10, 20)
DELAYS = (0, 60, 120, 121, 180, 300)


def moment(minutes, seconds=0):
    return (START + timedelta(minutes=minutes, seconds=seconds)).isoformat()


def demo_case(profile, minutes=10, delay=0):
    """Vary search visibility only. The receipt and recorded outcomes never change."""
    return encode(
        dict(
            case_id="DEMO-01",
            source="Synthetic sign-in",
            rows=[
                dict(
                    id="EV-01",
                    time=moment(1),
                    ingested=moment(3),
                    available=moment(8, delay),
                    outcome="success",
                )
            ],
            complete=True,
            match={"outcome": "success"},
            lookback=5,
            threshold=1,
            trial=minutes,
            runs=[dict(at=moment(m), end=moment(m), alerts=0, status="ok") for m in (5, 10, 15)],
        ),
        profile,
    )


def compact(report):
    return {
        **report["comparison"][1],
        "runs": [
            dict(at=r["at"][11:16], start=r["start"][11:16], result=r["prediction"])
            for r in report["trial"]
        ],
    }


def exercise():
    profiles = {}
    for name in PROFILES_ORDER:
        trials = {}
        for minutes in WINDOWS:
            for delay in DELAYS:
                report = analyze(demo_case(name, minutes, delay))
                trials[f"{minutes}/{delay}"] = compact(report)
        profiles[name] = dict(
            name=PLATFORMS.get(name, name.title()),
            fields=CLOCKS[name],
            format=report["import_audit"]["format"],
            trials=trials,
        )
    reference = demo_case("generic")
    event = reference["rows"][0]
    return dict(
        release=RELEASE,
        profiles=profiles,
        event=event["time"][11:16],
        received=event["ingested"][11:16],
        visible={delay: moment(8, delay)[11:19] for delay in DELAYS},
        windows=WINDOWS,
        alerts=sum(run["alerts"] for run in reference["runs"]),
    )


@lru_cache(maxsize=1)
def demo_html():
    data = json.dumps(exercise(), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    data = data.replace("<", "\\u003c")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; style-src 'self'; base-uri 'none'; form-action 'none'">
<title>MissedSignal / Interview demo</title>
<link rel="stylesheet" href="static/demo.css">
</head><body><div id="root"></div>
<script type="application/json" id="exercise">{data}</script>
<script src="static/demo.js"></script></body></html>
"""
