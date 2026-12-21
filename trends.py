"""Calendar-based detection failure review over independently scoped, labeled replays."""

from collections import Counter, defaultdict

from assurance import PROFILES_ORDER
from engine import RELEASE
from trend_demo import synthetic
from trend_evidence import Review, STATES, observations

# Fixed order within one tier. Signal codes are evidence leads, never causal proof.
CAUSE_ORDER = (
    "EXECUTION_FAILED",
    "LATE",
    "NO_ALERT",
    "UNEXPLAINED",
    "NOISE",
    "FIELD_GAP",
    "CLOCK",
    "COVERAGE",
    "RUN_UNKNOWN",
    "SUPPRESSED",
    "ALERT_UNKNOWN",
    "EVIDENCE",
    "NO_TICKET",
    "COUNT",
)
TIER = ("P1", "P2", "P3", "clear")


def calendar(month, count=6):
    year, m = map(int, month.split("-"))
    last = year * 12 + m - 1
    return [f"{i // 12:04}-{i % 12 + 1:02}" for i in range(last - count + 1, last + 1)]


def percent(n, d):
    return round(100 * n / d, 1) if d else None


def distribution(samples):
    values = sorted(samples)

    def rank(q):
        return values[(q * len(values) + 99) // 100 - 1] if values else None

    return dict(n=len(values), p50=rank(50), p95=rank(95))


def summarize(rows, policy):
    counts = Counter(r["outcome"] for r in rows)
    measured = counts["detected"] + counts["missed"]
    labeled = len(rows) - counts["unlabeled"]
    determined = labeled - counts["unknown"]
    samples = [r["clocks"] for r in rows]
    visible = [s for x in samples for s in x["search"]]
    margins = [r["margin"] for r in rows if r["margin"] is not None]
    return dict(
        total=len(rows),
        labeled=labeled,
        determined=determined,
        outcomes={k: counts[k] for k in STATES},
        miss_base=measured,
        miss_rate=percent(counts["missed"], measured),
        health=percent(counts["detected"] + counts["quiet"], labeled) if determined else None,
        events=sum(x["events"] for x in samples),
        invalid=sum(x["invalid"] for x in samples),
        ingest=distribution(s for x in samples for s in x["ingest"]),
        search=distribution(visible),
        over=sum(v > policy.latency_seconds for v in visible),
        tested=len(margins),
        lost=sum(m < policy.test_seconds for m in margins),
        recovered=sum(r["outcome"] == "missed" and r["trial"] == "RECOVERED_IN_REPLAY" for r in rows),
    )


def recurring(rows, month, policy):
    """A pattern needs a current observation and enough distinct local calendar days."""
    groups = defaultdict(list)
    for row in rows:
        for code in row["signals"]:
            groups[code].append(row)
    repeated = []
    for code in CAUSE_ORDER:
        if code not in groups:
            continue
        signals = groups[code]
        current = [r for r in signals if r["month"] == month]
        dates = sorted({r["date"] for r in signals})
        if current and len(dates) >= policy.repeat_days:
            repeated.append(
                dict(
                    code=code,
                    cases=len(signals),
                    current=len(current),
                    days=len(dates),
                    first=dates[0],
                    last=dates[-1],
                    witnesses=[r["index"] for r in signals],
                )
            )
    return repeated


def warnings(current, previous, patterns, changed, policy):
    flags = []
    if not current["total"]:
        return ["silent"]
    counts = current["outcomes"]
    if counts["missed"]:
        flags.append("miss")
    if counts["noise"]:
        flags.append("noise")
    if patterns:
        flags.append("repeat")
    if current["lost"]:
        flags.append("sensitive")
    if changed:
        flags.append("configuration")
    if current["determined"] >= policy.min_samples:
        if current["health"] < policy.health_floor:
            flags.append("low")
        if (
            not changed
            and previous["determined"] >= policy.min_samples
            and round(previous["health"] - current["health"], 1) >= policy.drop_points
        ):
            flags.append("decline")
    else:
        flags.append("sparse")
    now, old = current["search"], previous["search"]
    if now["n"] >= policy.min_samples:
        if now["p95"] > policy.latency_seconds:
            flags.append("budget")
        if (
            not changed
            and old["n"] >= policy.min_samples
            and now["p95"] >= old["p95"] * 1.5
            and now["p95"] - old["p95"] >= policy.drift_seconds
        ):
            flags.append("drift")
    if counts["unknown"] or counts["unlabeled"] or current["events"] > now["n"] or not now["n"]:
        flags.append("gaps")
    return flags


def prioritize(flags, codes, summary, miss_signals, repeated_miss):
    """Surface the observed miss first, then preventive and verification work."""
    if "silent" in flags:
        return "P3", "silent"
    if "miss" in flags:
        tier = (
            "P1"
            if (summary["outcomes"]["missed"] >= 2 or repeated_miss or "EXECUTION_FAILED" in miss_signals)
            else "P2"
        )
        action = next(
            (k for k in ("EXECUTION_FAILED", "LATE", "NO_ALERT", "COUNT") if k in miss_signals),
            "UNEXPLAINED",
        )
        return tier, action
    if "noise" in flags:
        return "P2", "NOISE"
    if "sensitive" in flags:
        return "P2", "timing"
    if "budget" in flags or "drift" in flags:
        return "P2", "latency"
    if codes:
        return ("P2" if any(k in flags for k in ("repeat", "low", "decline")) else "P3"), codes[0]
    if "low" in flags or "decline" in flags:
        return "P2", "health"
    if flags:
        return "P3", "configuration" if "configuration" in flags else "EVIDENCE"
    return "clear", "monitor"


def assess_rule(key, alias, rows, months, policy):
    today = [r for r in rows if r["month"] == months[-1]]
    prior = [r for r in rows if r["month"] == months[-2]]
    current, previous = summarize(today, policy), summarize(prior, policy)
    recent = [r for r in rows if r["month"] in months[-3:]]
    repeat = recurring(recent, months[-1], policy)
    changed = len({r["signature"] for r in today + prior}) > 1
    flags = warnings(current, previous, repeat, changed, policy)
    codes = [k for k in CAUSE_ORDER if any(k in row["signals"] for row in today)]
    miss_signals = {code for row in today if row["outcome"] == "missed" for code in row["signals"]}
    repeated_miss = any(item["code"] in miss_signals for item in repeat)
    tier, action = prioritize(flags, codes, current, miss_signals, repeated_miss)
    profile, rule = key
    return dict(
        alias=alias,
        profile=profile,
        rule=rule,
        priority=tier,
        action=action,
        series=[dict(month=m, **summarize([r for r in rows if r["month"] == m], policy)) for m in months],
        signals=codes,
        flags=flags,
        patterns=repeat,
        current=current,
        previous=previous,
        witnesses=[r["index"] for r in today],
    )


def priority_key(item):
    counts = item["current"]["outcomes"]
    return (
        TIER.index(item["priority"]),
        -counts["missed"],
        -len(item["patterns"]),
        -counts["noise"],
        -item["current"]["lost"],
        -counts["unknown"],
        item["alias"],
    )


def evaluate(review: Review):
    rows = observations(review)
    latest = max(r["month"] for r in rows)
    month = review.month or latest
    months = calendar(month)
    profiles = [p for p in PROFILES_ORDER if any(r["profile"] == p for r in rows)]
    if review.profile and review.profile not in profiles:
        raise ValueError("Profile is not present in this history")
    period = [
        r for r in rows if r["month"] in months and (not review.profile or review.profile == r["profile"])
    ]
    period.sort(key=lambda r: (r["date"], r["profile"], r["rule"], r["case_id"]))
    policy = review.history.policy
    series = [dict(month=m, **summarize([r for r in period if r["month"] == m], policy)) for m in months]
    grouped = defaultdict(list)
    for row in period:
        grouped[row["profile"], row["rule"]].append(row)
    aliases = {key: f"R{n:02}" for n, key in enumerate(sorted(grouped), 1)}
    rules = [
        assess_rule(key, aliases[key], items, months, policy)
        for key, items in grouped.items()
        if any(r["month"] in months[-2:] for r in items)
    ]
    rules.sort(key=priority_key)
    queue = [r for r in rules if r["priority"] != "clear"]
    active = [r for r in period if r["month"] == month]
    platforms = {
        p: summarize([r for r in active if r["profile"] == p], policy)
        for p in PROFILES_ORDER
        if any(item["profile"] == p for item in rules)
    }
    # The dashboard can jump back to a source by array position. Reports never receive raw events.
    evidence = []
    for row in period:
        evidence.append(
            dict(
                alias=aliases[row["profile"], row["rule"]],
                **{k: v for k, v in row.items() if k not in ("clocks", "signature")},
                search=distribution(row["clocks"]["search"]),
            )
        )
    return dict(
        release=RELEASE,
        synthetic=synthetic(review.history),
        month=month,
        zone=review.zone,
        profile=review.profile,
        profiles=profiles,
        policy=policy.model_dump(),
        series=series,
        platforms=platforms,
        rules=rules,
        evidence=evidence,
        open=len(queue),
        priorities={k: sum(r["priority"] == k for r in rules) for k in TIER},
        repeated=sum(len(r["patterns"]) for r in rules),
        actions=dict(Counter(r["action"] for r in queue)),
    )
