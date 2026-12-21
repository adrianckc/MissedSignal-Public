"""Stateless, append-only rule review. The caller owns the package and its Git history."""

from datetime import datetime, timezone
from typing import Literal

from pydantic import AwareDatetime, Field, ValidationError, field_validator

from benchmark import digest
from assurance import CATALOG, Portfolio
from engine import RELEASE, Strict
from rule_checks import (
    Suite,
    Settings,
    MIN_SCORE,
    CRITERIA,
    REQUIRED,
    prepare,
    run_controls,
    grade,
    changes,
    compare_controls,
    as_case,
    technique_tags,
)
from sigma_rules import LOG_KEYS, compile_rule

NEXT = {
    "draft": ["submit", "reject"],
    "submit": ["approve", "reject"],
    "approve": ["retire"],
    "reject": [],
    "retire": [],
}
STATES = {
    "draft": "draft",
    "submit": "review",
    "approve": "approved",
    "reject": "rejected",
    "retire": "retired",
}


class Decision(Strict):
    actor: str = Field(min_length=1, max_length=80)
    note: str = Field(min_length=1, max_length=500)

    @field_validator("actor", "note")
    @classmethod
    def meaningful(cls, text):
        if not text.strip() or text.strip() != text or not text.isprintable():
            raise ValueError("Use a trimmed single line for the reviewer and change reason")
        return text


class Step(Decision):
    action: Literal["draft", "submit", "approve", "reject", "retire"]
    at: AwareDatetime


class Revision(Settings):
    restored_from: int | None = Field(None, strict=True, ge=1)
    sha256: str = Field(pattern="^[a-f0-9]{64}$")
    steps: list[Step] = Field(min_length=1, max_length=4)


class Package(Strict):
    version: int = Field(strict=True, ge=1, le=1)
    suite: Suite
    revisions: list[Revision] = Field(min_length=1, max_length=20)


class Selection(Strict):
    package: Package
    candidate: int | None = Field(None, strict=True, ge=1)
    baseline: int | None = Field(None, strict=True, ge=1)


class Draft(Decision):
    package: Package | None = None
    suite: Suite | None = None
    settings: Settings | None = None
    restore: int | None = Field(None, strict=True, ge=1)


class Move(Decision):
    package: Package
    action: Literal["submit", "approve", "reject", "retire"]


def fingerprint(suite_hash, settings):
    return digest(
        dict(
            suite=suite_hash,
            source=settings.source.replace("\r\n", "\n"),
            lookback=settings.lookback,
            threshold=settings.threshold,
        )
    )


def _step(data, action, at=None):
    return Step(action=action, actor=data.actor, note=data.note, at=at or datetime.now(timezone.utc))


def draft(data, *, at=None):
    if (data.package is None) == (data.suite is None) or (data.settings is None) == (data.restore is None):
        raise ValueError(
            "Use either an existing package or new suite, and either YAML settings or a restore"
        )
    history = data.package.revisions if data.package else []
    suite = data.package.suite if data.package else data.suite
    settings = data.settings
    if data.restore:
        if data.restore > len(history):
            raise ValueError("Select a previously approved revision")
        settings = history[data.restore - 1]
    revision = Revision(
        source=settings.source.replace("\r\n", "\n"),
        lookback=settings.lookback,
        threshold=settings.threshold,
        restored_from=data.restore,
        sha256=fingerprint(digest(suite.model_dump()), settings),
        steps=[_step(data, "draft", at)],
    )
    package = Package(version=1, suite=suite, revisions=[*history, revision])
    return package, evaluate(Selection(package=package))


def transition(data, *, at=None):
    package = data.package.model_copy(deep=True)
    package.revisions[-1].steps.append(_step(data, data.action, at))
    return package, evaluate(Selection(package=package))


def _validate_steps(revision, last):
    previous = None
    for step in revision.steps:
        if step.action not in (NEXT[previous] if previous else ["draft"]):
            raise ValueError("Invalid lifecycle transition for this revision")
        if last and step.at < last:
            raise ValueError("Decision timestamps must be chronological")
        if step.action == "approve" and step.actor.casefold() in {
            s.actor.casefold() for s in revision.steps if s.action in ("draft", "submit")
        }:
            raise ValueError("Use a reviewer distinct from the author and submitter")
        last, previous = step.at, step.action
    return last


def evaluate(selection):
    package = selection.package
    history = package.revisions
    candidate = selection.candidate or len(history)
    baseline = selection.baseline or candidate - 1
    if not 0 <= baseline < candidate <= len(history):
        raise ValueError("Select a valid earlier baseline and later revision")
    suite_hash = digest(package.suite.model_dump())
    prepared = prepare(package.suite, len(history))
    budget = 250000
    summaries, results, parsed = [], {}, {}
    active = last = identity = None
    for n, rev in enumerate(history, 1):
        if n > 1 and history[n - 2].steps[-1].action not in ("approve", "reject"):
            raise ValueError("Resolve the latest draft or review first. A retired rule is closed")
        last = _validate_steps(rev, last)
        if fingerprint(suite_hash, rev) != rev.sha256:
            raise ValueError(f"R{n} fingerprint mismatch. Restore the original inputs or add a new draft")
        if rev.restored_from:
            source = rev.restored_from
            if (
                source >= n
                or history[source - 1].steps[-1].action != "approve"
                or history[source - 1].sha256 != rev.sha256
            ):
                raise ValueError("Restore the exact contents of an earlier approved revision")
        if n > 1 and history[n - 2].sha256 == rev.sha256 and history[n - 2].steps[-1].action == "approve":
            raise ValueError("The new draft duplicates the current approval")
        program = compile_rule(rev.source)
        data = parsed[n] = program.data
        if not data.get("id") or (identity and data["id"].lower() != identity):
            raise ValueError("Use the same Sigma UUIDv4 for all revisions in one history")
        identity = data["id"].lower()
        scope = {k: v for k, v in data["logsource"].items() if k in LOG_KEYS}
        if scope != package.suite.logsource:
            raise ValueError("Rule logsource does not match the declared control scope")
        rows, budget = run_controls(prepared, rev, n, program, budget)
        results[n] = rows
        quality = grade(data, package.suite.profiles, rows, results.get(active))
        state = STATES[rev.steps[-1].action]
        summaries.append(dict(number=n, state=state, title=data["title"], against=active, **quality))
        if state in ("approved", "retired"):
            if not quality["passed"]:
                raise ValueError(f"R{n} fails required quality checks. Approval is blocked")
            if active:
                summaries[active - 1]["state"] = "superseded"
            active = n if state == "approved" else None

    selected = summaries[candidate - 1]
    delta = compare_controls(results.get(baseline), results[candidate], package.suite.profiles)
    approved = selected["against"]
    for row in delta["rows"]:
        row["approved_outcome"] = results[approved][row["index"]]["outcome"] if approved else None
        row["approved_repeats"] = results[approved][row["index"]]["repeats"] if approved else None
    techniques = [k for k in technique_tags(parsed[candidate]) if k in CATALOG["techniques"]]
    return dict(
        release=RELEASE,
        active=active,
        rule_id=identity,
        history=summaries,
        techniques=techniques,
        candidate=candidate,
        baseline=baseline or None,
        quality=selected,
        minimum=MIN_SCORE,
        required=REQUIRED,
        criteria={k: v[0] for k, v in CRITERIA.items()},
        next_actions=NEXT[history[-1].steps[-1].action],
        changes=changes(
            history[baseline - 1] if baseline else None,
            history[candidate - 1],
            parsed.get(baseline),
            parsed[candidate],
        ),
        **delta,
    )


def replay(selection, index):
    result = evaluate(selection)
    if index < 0 or index >= len(result["rows"]):
        raise ValueError("Select an existing test")
    pack = selection.package
    _, _, payload = prepare(pack.suite, len(pack.revisions))[index]
    numbers = [n for n in (result["baseline"], result["candidate"]) if n]
    cases = [dict(as_case(payload, pack.revisions[n - 1], n), scope="rule-review") for n in numbers]
    return dict(cases[0], related_rules=cases[1:])


def coverage_portfolio(selection, technique):
    """Transfer controls only. No invented delivery observations or inferred parent tags."""
    result = evaluate(selection)
    n = result["candidate"]
    if result["active"] != n or technique not in result["techniques"]:
        raise ValueError("Select the active approved revision and one of its valid technique tags")
    package = selection.package
    identifier = f"{result['rule_id']}@R{n}"
    profiles = package.suite.profiles
    groups = {p: dict(profile=p, id=identifier, technique=technique, tests=[]) for p in profiles}
    for p, label, payload in prepare(package.suite, len(package.revisions)):
        case = as_case(payload, package.revisions[n - 1], n)
        case["rule_id"] = identifier
        groups[p]["tests"].append(dict(label=label, case=case))
    plan = Portfolio(
        version=1, scope=[dict(technique=technique, profiles=profiles)], rules=list(groups.values())
    )
    if len(plan.model_dump_json().encode()) > 3_900_000:
        raise ValueError("Expanded portfolio exceeds the local request limit")
    return plan


def validation_message(error):
    if isinstance(error, ValidationError):
        item = error.errors(include_input=False)[0]
        field = ".".join(
            str(k)
            for k in item["loc"]
            if isinstance(k, int)
            or k
            in {
                "suite",
                "profiles",
                "settings",
                "source",
                "tests",
                "case",
                "label",
                "revisions",
                "steps",
                "actor",
                "action",
                "at",
                "note",
                "lookback",
                "threshold",
                "package",
                "restore",
                "version",
            }
        )
        return f"{field or 'Package'}: {item['msg']}"[:190]
    return str(error)[:190] if type(error) is ValueError else "Invalid rule package"
