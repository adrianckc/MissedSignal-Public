"""Batch SOC review for a single history. No AI, HTTP service or database required."""

import argparse
import json
from pathlib import Path
import sys

from assurance import PROFILES_ORDER
from reporting import Options, pdf_report
from rule_checks import ERRORS
from rulebook import read, parse
from trend_demo import demo_history
from trend_evidence import History, Policy, Review, review_error
from trend_report import monthly_report
from trends import TIER, evaluate


def summary(result):
    """Allowlist aggregate fields. No rule names, observations, scope or witness positions."""
    data = {
        k: result[k]
        for k in (
            "release",
            "month",
            "profile",
            "zone",
            "synthetic",
            "series",
            "policy",
            "priorities",
            "repeated",
            "platforms",
            "actions",
            "open",
        )
    }
    data["rules"] = [
        {
            k: r[k]
            for k in ("alias", "profile", "priority", "action", "flags", "signals", "current", "previous")
        }
        for r in result["rules"]
    ]
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="Use the synthetic 6-month exercise")
    source.add_argument("--history", type=Path, help="UTF-8 JSON history under 4 MB")
    parser.add_argument("--month", help="YYYY-MM, default latest execution month")
    parser.add_argument("--zone", choices=["UTC", "HKT"], default="UTC")
    parser.add_argument("--profile", choices=PROFILES_ORDER)
    parser.add_argument("--delay", type=int, help="Override the visibility delay test in seconds")
    parser.add_argument("--language", choices=["en", "zh-HK"], default="en")
    parser.add_argument("--audience", choices=["full", "executive", "technical"], default="full")
    parser.add_argument("--out", type=Path, help="New .html, .pdf or aggregate .json file")
    parser.add_argument(
        "--fail-on", choices=TIER[:-1], help="Exit 3 on no current cases or at or above this review tier"
    )
    args = parser.parse_args(argv)
    try:
        history = demo_history() if args.demo else History.model_validate(parse(read(args.history)))
        if args.delay is not None:
            history.policy = Policy.model_validate(
                {**history.policy.model_dump(), "test_seconds": args.delay}
            )
        result = evaluate(Review(history=history, month=args.month, profile=args.profile, zone=args.zone))
    except ERRORS as exc:
        print(review_error(exc), file=sys.stderr)
        return 1
    if args.out:
        suffix = args.out.suffix.lower()
        if suffix == ".json":
            content = (json.dumps(summary(result), indent=2, allow_nan=False) + "\n").encode()
        elif suffix in (".html", ".pdf"):
            opts = Options(language=args.language, zone=args.zone, audience=args.audience)
            doc = monthly_report(result, opts)
            try:
                content = pdf_report(doc) if suffix == ".pdf" else doc.encode()
            except Exception:
                print("PDF renderer unavailable. Check Playwright and Edge or Chromium.", file=sys.stderr)
                return 1
        else:
            parser.error("Choose .html, .pdf or .json")
        try:
            with args.out.open("xb") as file:
                file.write(content)
        except OSError:
            print("Cannot write report. Choose a new file in a writable folder.", file=sys.stderr)
            return 1
    current = result["series"][-1]
    print(
        json.dumps(
            dict(
                month=result["month"],
                zone=result["zone"],
                profile=result["profile"],
                synthetic=result["synthetic"],
                cases=current["total"],
                outcomes=current["outcomes"],
                health=current["health"],
                miss_rate=current["miss_rate"],
                delay_test=dict(
                    seconds=history.policy.test_seconds, eligible=current["tested"], lost=current["lost"]
                ),
                repeated=result["repeated"],
                priorities=result["priorities"],
            )
        )
    )
    if args.fail_on:
        tiers = TIER[: TIER.index(args.fail_on) + 1]
        if not current["total"] or any(result["priorities"][key] for key in tiers):
            return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
