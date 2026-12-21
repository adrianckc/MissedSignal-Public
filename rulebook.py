"""Validate the rules/ tree in CI or round-trip a local package without a running server."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

from lifecycle import Package, Selection, Draft, Move, draft, transition, evaluate, validation_message
from rule_checks import ERRORS
from sigma_rules import compile_rule

ROOT = Path(__file__).resolve().parent
RULES = ROOT / "rules"
DEMO = RULES / "authentication"
LIMIT = 4_000_000
NAME = re.compile("[a-z][a-z0-9_-]{0,59}")
FILES = re.compile(r"(suite\.json|revisions\.json|r[0-9]{3}\.yml)")


def unique(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return record


def read(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError("Use regular files under 4 MB")
    return path.read_text(encoding="utf-8-sig")


def parse(text):
    return json.loads(text, object_pairs_hook=unique)


def dump(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n"


def decode(files):
    if not {"suite.json", "revisions.json"} <= files.keys():
        raise ValueError("Expected suite.json and revisions.json")
    if sum(len(v.encode()) for v in files.values()) > LIMIT:
        raise ValueError("Use a package under 4 MB")
    manifest = parse(files["revisions.json"])
    if not isinstance(manifest, dict) or set(manifest) != {"version", "revisions"}:
        raise ValueError("Expected version and revisions")
    revisions = manifest["revisions"]
    if not isinstance(revisions, list) or len(files) != len(revisions) + 2:
        raise ValueError("Supply one rNNN.yml file per revision")
    for n, item in enumerate(revisions, 1):
        name = f"r{n:03}.yml"
        if name not in files or "source" in item:
            raise ValueError(f"Use a separate {name} source file")
        item["source"] = files[name]
    return Package.model_validate(dict(manifest, suite=parse(files["suite.json"])))


def load_package(path):
    if path.is_symlink():
        raise ValueError("Use a regular package or directory")
    if not path.is_dir():
        return Package.model_validate(parse(read(path)))
    files = {}
    for entry in path.iterdir():
        if not FILES.fullmatch(entry.name) or len(files) >= 22:
            raise ValueError("Unexpected rule file. Use suite.json, revisions.json and rNNN.yml")
        files[entry.name] = read(entry)
    return decode(files)


def unpack(package, path):
    manifest = package.model_dump(mode="json")
    files = {"suite.json": dump(manifest.pop("suite"))}
    for n, item in enumerate(manifest["revisions"], 1):
        files[f"r{n:03}.yml"] = item.pop("source").replace("\r\n", "\n")
    files["revisions.json"] = dump(manifest)
    decode(files)
    path.mkdir(exist_ok=False)
    for name, body in files.items():
        with (path / name).open("x", encoding="utf8", newline="\n") as file:
            file.write(body)


def previous_packages(base):
    if not base or base == "0" * 40:
        return {}
    if not re.fullmatch("[0-9a-f]{40}", base):
        raise ValueError("Use a full lowercase Git commit SHA")

    def git(*args):
        return subprocess.run(
            ["git", *args], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True
        ).stdout.decode("utf8")

    grouped = {}
    for name in git("ls-tree", "-rz", "--name-only", base, "--", "rules").split("\0"):
        if not name:
            continue
        parts = name.split("/")
        if len(parts) != 3 or not NAME.fullmatch(parts[1]) or not FILES.fullmatch(parts[2]):
            raise ValueError("Unexpected historical rule path")
        grouped.setdefault(parts[1], {})[parts[2]] = git("show", base + ":" + name).replace("\r\n", "\n")
    return {k: decode(v) for k, v in grouped.items()}


def verify_history(old, new):
    """Compare against a Git ancestor even if someone recalculated all local fingerprints."""
    if old.suite != new.suite or len(new.revisions) < len(old.revisions):
        raise ValueError("Preserve the committed controls and all earlier revisions")
    for n, (before, after) in enumerate(zip(old.revisions, new.revisions, strict=False), 1):
        if (
            after.model_dump(exclude={"steps"}) != before.model_dump(exclude={"steps"})
            or before.steps != after.steps[: len(before.steps)]
        ):
            raise ValueError(f"R{n} changed committed content or decisions. Append a revision instead")


def check(path=None, base=None, require_approved=False):
    if path is not None and base:
        raise ValueError("Use --base with the repository rules tree")
    previous = previous_packages(base)
    if path is None:
        if RULES.is_symlink() or not RULES.is_dir():
            raise ValueError("Expected a rules directory")
        paths = sorted(RULES.iterdir())
        if any(not p.is_dir() or not NAME.fullmatch(p.name) for p in paths):
            raise ValueError("Use lowercase rule folders only")
        if not paths or previous.keys() - {p.name for p in paths}:
            raise ValueError("Retain rule folders and retire obsolete rules through lifecycle review")
    else:
        paths = [path]
    seen = set()
    failed = False
    print("## Detection-as-Code")
    print("\n| Rule | Head | State | Score | Profiles | Replays in history | Gate |")
    print("|---|---|---|---:|---:|---:|---|")
    for i, folder in enumerate(paths, 1):
        pack = load_package(folder)
        if folder.name in previous:
            verify_history(previous[folder.name], pack)
        result = evaluate(Selection(package=pack))
        if result["rule_id"] in seen:
            raise ValueError("Duplicate rule UUID in repository")
        seen.add(result["rule_id"])
        q = result["quality"]
        approved = q["state"] in ("approved", "retired")
        ok = q["passed"] and (not require_approved or approved)
        failed |= not ok
        name = folder.name if path is None else f"Local {i}"
        count = len(result["rows"]) * len(pack.revisions)
        print(
            f"| {name} | R{q['number']} | {q['state']} | {q['points']}/100 | "
            f"{len(result['profiles'])} | {count} | {'PASS' if ok else 'BLOCK'} |"
        )
        if not ok:
            problems = q["failures"] + ([] if approved or not require_approved else ["approval"])
            print(f"Rule {i} blocked: " + ", ".join(problems), file=sys.stderr)
    print("\nEach revision uses the same labeled controls. This check does not deploy rules.")
    return int(failed)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    lint = sub.add_parser("lint", help="Check a single YAML source against the supported subset")
    lint.add_argument("path", type=Path)
    gate = sub.add_parser("check", help="Validate a package or the complete rules tree")
    gate.add_argument("path", type=Path, nargs="?")
    gate.add_argument("--base", help="Compare committed history against a full Git commit SHA")
    gate.add_argument("--require-approved", action="store_true")
    for command in ("pack", "unpack", "draft", "move"):
        parser = sub.add_parser(command)
        parser.add_argument("--out", type=Path, required=True, help="New output file or unpack directory")
        if command != "draft":
            parser.add_argument("path", type=Path)
        if command in ("draft", "move"):
            parser.add_argument("--actor", required=True)
            parser.add_argument("--note", required=True)
        if command == "draft":
            group = parser.add_mutually_exclusive_group(required=True)
            group.add_argument("--suite", type=Path)
            group.add_argument("--from-package", type=Path)
            group = parser.add_mutually_exclusive_group(required=True)
            group.add_argument("--source", type=Path)
            group.add_argument("--restore", type=int)
            parser.add_argument("--lookback", type=int)
            parser.add_argument("--threshold", type=int)
        if command == "move":
            parser.add_argument("action", choices=["submit", "approve", "reject", "retire"])
    args = cli.parse_args(argv)
    try:
        if args.command == "lint":
            program = compile_rule(read(args.path))
            print(
                f"Supported Sigma subset. {len(program.selectors)} selection(s). "
                + ("UUID present." if program.data.get("id") else "Add a UUIDv4 for lifecycle review.")
                + " No controls replayed."
            )
            return 0
        if args.command == "check":
            return check(args.path, args.base, args.require_approved)
        if args.command == "draft":
            if args.restore and (args.lookback is not None or args.threshold is not None):
                raise ValueError("A restore keeps its original window and threshold")
            package, result = draft(
                Draft(
                    actor=args.actor,
                    note=args.note,
                    package=load_package(args.from_package) if args.from_package else None,
                    suite=parse(read(args.suite)) if args.suite else None,
                    restore=args.restore,
                    settings=dict(
                        source=read(args.source), lookback=args.lookback, threshold=args.threshold
                    )
                    if args.source
                    else None,
                )
            )
        else:
            package = load_package(args.path)
            if args.command == "move":
                package, result = transition(
                    Move(package=package, actor=args.actor, note=args.note, action=args.action)
                )
            else:
                result = evaluate(Selection(package=package))
        if args.command == "unpack":
            unpack(package, args.out)
        else:
            with args.out.open("x", encoding="utf8", newline="\n") as file:
                file.write(dump(package.model_dump(mode="json")))
        q = result["quality"]
        print(
            f"R{q['number']} {q['state']}, quality {q['points']}/100, "
            f"checks {'PASS' if q['passed'] else 'BLOCK'}. No SIEM changes."
        )
        return 0
    except (FileExistsError, subprocess.CalledProcessError) as exc:
        print(
            "Output already exists"
            if isinstance(exc, FileExistsError)
            else "Could not read the Git base. Check the SHA and fetch history.",
            file=sys.stderr,
        )
        return 2
    except ERRORS as exc:
        print("Invalid rule input:", validation_message(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
