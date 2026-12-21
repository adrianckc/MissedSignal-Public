"""Versioned synthetic facts. Labels and story names are kept out of engine inputs."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "benchmarks"
NOW = datetime(2026, 12, 1, 10, 15, tzinfo=timezone.utc)
# Deliberately independent of engine.PROFILES. Drift must be visible to the gate.
CLOCKS = {
    "generic": ("time", "ingested"),
    "qradar": ("devicetime", "endtime"),
    "sentinel": ("TimeGenerated", "ingestion_time()"),
    "splunk": ("_time", "_indextime"),
    "elastic": ("@timestamp", "event.ingested"),
    "opensearch": ("@timestamp", "event.ingested"),
    "wazuh": ("timestamp", "ingested"),
    "chronicle": ("metadata.eventTimestamp", "metadata.ingestedTimestamp"),
    "arcsight": ("endTime", "managerReceiptTime"),
    "graylog": ("timestamp", "gl2_receive_timestamp"),
    "sumo": ("_messagetime", "_receipttime"),
    "custom": ("audit.at", "audit.receipt"),
}


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf8"))


def scenarios():
    for i, (story, label, app, approved, late) in enumerate(load("stories.json"), 1):
        for count in (2, 3, 4, 5):
            for age in (60, 300, 420, 600):
                # The oldest record moves across the open-left window boundary.
                events = []
                # Interactive retries taper off; automated clients use a backoff schedule.
                # Both preserve the same oldest event and stay inside the last minute.
                cadence = {5:(47, 32, 21, 14), 6:(54, 48, 36, 12)}.get(i,(41, 32, 23, 14))
                for j in range(count):
                    t = NOW - timedelta(seconds=age if j == 0 else cadence[j-1])
                    visible = NOW + timedelta(seconds=j+1) if j >= count-late else t + timedelta(seconds=5)
                    events.append(dict(id=f"E{j}", time=t.isoformat(), ingested=(t+timedelta(seconds=3)).isoformat(),
                                       available=visible.isoformat(), app=app, outcome="failure",
                                       authorized_test=approved))
                events.append(dict(id="S", time=(NOW-timedelta(seconds=8)).isoformat(),
                                   ingested=(NOW-timedelta(seconds=6)).isoformat(),
                                   available=NOW.isoformat(), app=app, outcome="success", authorized_test=approved))
                key = f"S{i}-{count}-{age:03}"
                yield dict(id=key, story=story, label=label,
                           case=dict(case_id=key, source="Synthetic authentication", rows=events,
                                     complete=True, runs=[dict(at=NOW.isoformat(),end=NOW.isoformat(),status="ok")]))


def encode(case, profile):
    time, receipt = CLOCKS[profile]
    rows = []
    for record in case["rows"]:
        row = dict(record)
        for key, target in (("time",time), ("ingested",receipt)):
            ts = row.pop(key)
            epoch = datetime.fromisoformat(ts).timestamp()
            if profile in ("qradar", "sumo"):
                row[target] = int(epoch * 1000)
            elif profile == "splunk":
                row[target] = str(int(epoch))
            elif "." in target:
                parent, child = target.split(".")
                row.setdefault(parent, {})[child] = ts
            else:
                row[target] = ts
        rows.append(row)
    out = dict(case, profile=profile)
    if profile == "qradar":
        rows = {"events":rows}
    elif profile == "sentinel":
        rows = {"tables":[{"name":"PrimaryResult","columns":[{"name":k} for k in rows[0]],
                           "rows":[list(row.values()) for row in rows]}]}
    elif profile == "splunk":
        rows = {"preview":False,"fields":list(rows[0]),"rows":[list(row.values()) for row in rows]}
    elif profile in ("elastic","opensearch","wazuh"):
        rows = {"hits":{"total":{"value":len(rows),"relation":"eq"},
                        "hits":[{"_source":row} for row in rows]}}
    elif profile in ("graylog","sumo"):
        key = "message" if profile == "graylog" else "map"
        rows = {"messages":[{key:row} for row in rows]}
    elif profile == "custom":
        out.update(records_path="result.data", mapping={"time":time,"ingested":receipt})
        rows = {"result":{"data":rows}}
    out["rows"] = rows
    return out
