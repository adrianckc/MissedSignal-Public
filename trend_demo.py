"""Fixed, synthetic case histories. Profile differences are training inputs only."""

from datetime import datetime, timedelta, timezone
from functools import lru_cache

from assurance import PROFILES_ORDER
from corpus import encode
from benchmark import digest
from trend_evidence import History


def training_case(profile, month, i):
    """Six expected alerts and four quiet controls per profile per month."""
    at = datetime(2026, month, 2 + i * 3, 10, 5, tzinfo=timezone.utc)
    event = at - timedelta(minutes=4)
    k = month - 6
    rule = "LAB-" + profile.upper() + "-01"
    expected = "alert" if i < 6 else "quiet"
    status, alerts, complete = "ok", int(expected == "alert"), True
    delay = 23 + ((i * 7 + k * 3) % 18)
    ticket = None
    if profile == "qradar" and i < (1, 0, 1, 1, 2, 3)[k]:
        delay, alerts = 420, 0
    if profile == "sentinel" and i < (0, 1, 0, 0, 1, 2)[k]:
        status, alerts = "failed", 0
    if profile == "splunk" and i == 2 and k >= 3:
        alerts = 0
    if profile == "elastic":
        delay = (30, 33, 41, 51, 58, 104)[k] - i
    if profile == "custom" and i == 0 and k == 5:
        # Healthy measured latency, yet only 14 seconds until the final scheduled opportunity.
        event = at - timedelta(seconds=delay + 14)
    if profile == "opensearch" and i == 0 and k in (2, 5):
        complete, alerts = False, 0
    if profile == "wazuh" and i == 6 and k in (0, 1, 3, 5):
        alerts = 1
    if profile == "chronicle" and i == 0 and k in (1, 5):
        alerts = None
    if profile == "arcsight" and i == 0 and k == 5:
        ticket = False
    if profile == "graylog" and i == 0 and k == 2:
        delay, alerts = 325, 0
    if profile == "sumo" and i == 1 and k == 5:
        status, alerts = "suppressed", 0
    row = dict(
        id=f"EVENT-{month}-{i}",
        time=event.isoformat(),
        ingested=(event + timedelta(seconds=9)).isoformat(),
        available=(event + timedelta(seconds=delay)).isoformat(),
        activity="flag" if expected == "alert" else "routine",
    )
    if profile == "chronicle" and i == 0 and k == 5:
        row.pop("available")
    run = dict(at=at.isoformat(), end=at.isoformat(), status=status, alerts=alerts, ticket=ticket)
    runs = [run]
    if delay > 240:
        second = (at + timedelta(minutes=5)).isoformat()
        runs.append(dict(at=second, end=second, alerts=0, status="ok"))
    case = dict(
        case_id=f"LAB-{profile}-{month}-{i:02}",
        rule_id=rule,
        scope="TRAINING",
        source="Synthetic identity feed",
        rows=[row],
        runs=runs,
        lookback=5,
        threshold=1,
        match={"activity": "flag"},
        complete=complete,
        trial=10,
    )
    return dict(
        rule=rule, expected=expected, alerts_complete=alerts is not None, case=encode(case, profile)
    )


def demo_history():
    records = [
        training_case(profile, m, i) for m in range(6, 12) for profile in PROFILES_ORDER for i in range(10)
    ]
    return History(version=1, scope="TRAINING", records=records)


def starter_history():
    records = [training_case("qradar", m, 0) for m in (9, 10, 11)]
    records += [training_case("sentinel", 11, 0), training_case("splunk", 11, 2)]
    records += [training_case("elastic", m, i) for m in (10, 11) for i in range(5)]
    return History(version=1, scope="TRAINING", records=records)


@lru_cache(maxsize=1)
def training_digests():
    return {
        len(h.records): digest([x.model_dump() for x in h.records])
        for h in (demo_history(), starter_history())
    }


def synthetic(history):
    known = training_digests().get(len(history.records))
    return known is not None and digest([x.model_dump() for x in history.records]) == known
