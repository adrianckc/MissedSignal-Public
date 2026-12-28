"""Run read-only parity and performance checks against original MissedSignal checkout."""
import argparse
import hashlib
import json
import random
import statistics
import sys
import time
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import partial
from pathlib import Path

from indexed_replay import indexed_select, make_replay, rust_select


@contextmanager
def replacement(engine, replacement):
    old = engine.replay
    engine.replay = replacement
    try:
        yield
    finally:
        engine.replay = old


def check_manifest(repo):
    manifest = json.loads(Path(__file__).with_name("base_manifest.json").read_text())
    for item in manifest["files"]:
        path = repo / item["path"]
        data = path.read_bytes()
        actual = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if actual != item["sha"]:
            raise ValueError("Baseline hash mismatch: " + item["path"])
    return len(manifest["files"])


def randomized(selector):
    rng = random.Random(739)
    fixed = [
        ([8, 2, 5, 5, 9, -2], [(2, 8), (-3, 5)], [[0, 2, 3], [1, 2, 3, 5]]),
        ([], [(0, 1)], [[]]),
        ([0, 1, 2], [(0, 1), (1, 2)], [[1], [2]]),
        ([-1, 0, 1], [(-2, -1), (-1, 0)], [[0], [1]]),
    ]
    for times, windows, expected in fixed:
        assert selector(times, windows) == expected
    for _ in range(250):
        times = [rng.randint(-100, 100) for _ in range(rng.randrange(0, 300))]
        windows = [(a := rng.randint(-120, 120), a + rng.randint(1, 100))
                   for _ in range(rng.randrange(1, 50))]
        expected = [[i for i, t in enumerate(times) if start < t <= end]
                    for start, end in windows]
        assert selector(times, windows) == expected
    return len(fixed) + 250


def tests(engine, replay=None):
    names = ["test_engine", "test_adapters", "test_sigma_rules", "test_diagnostics", "test_benchmark"]
    suite = unittest.defaultTestLoader.loadTestsFromNames(names)
    with replacement(engine, replay or engine.replay):
        result = unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful():
        raise RuntimeError("Upstream regression tests failed")
    return result.testsRun


def parity(engine, benchmark, corpus, repo, replay):
    samples = list(corpus.scenarios())
    rules = benchmark.versions(corpus.load("rules.json"))
    cases = []
    for path in sorted((repo / "examples").glob("*.json")):
        cases.append((str(path.name), json.loads(path.read_text(encoding="utf-8"))))
    for profile in corpus.CLOCKS:
        for sample in samples:
            for key, version in rules.items():
                cases.append((f"{profile}/{sample['id']}/{key}", benchmark.apply_version(
                    corpus.encode(sample["case"], profile), version)))
    start = time.perf_counter()
    for label, case in cases:
        expected = engine.analyze(case)
        with replacement(engine, replay):
            actual = engine.analyze(case)
        if actual != expected:
            raise AssertionError("Full report mismatch: " + label)
    return {"examples": len(list((repo/"examples").glob("*.json"))),
            "rule_evaluations": len(samples)*len(corpus.CLOCKS)*len(rules),
            "full_reports_equal": len(cases), "seconds": round(time.perf_counter()-start, 3)}


def workloads(engine, repo, replays):
    original = engine.replay
    base = engine.Case.model_validate(json.loads((repo / "examples/01 Late arrival.json").read_text()))
    stamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    datasets = [(10, 3, 5, 30, "small"),
                (1000, 250, 1, 60, "sparse-envelope"),
                (1000, 250, 10080, 1, "dense-envelope")]
    reports=[]
    for n, q, minutes, step, label in datasets:
        events = {f"id-{i}": (stamp + timedelta(seconds=step*i),
                     stamp + timedelta(seconds=step*i + i%37), None,
                     ["field"] if i%19 == 0 else [], i%13==0)
                  for i in range(n)}
        runs = [engine.Run(at=stamp+timedelta(seconds=step*(i+1)+7),
                           end=stamp+timedelta(seconds=step*(i+1)),
                           status="ok", alerts=None) for i in range(q)]
        c=base.model_copy(update={"runs":runs})
        expected = original(c,events,minutes)
        row={"case": label, "event_run_pairs":n*q, "median_ms":{}}
        for name, func in replays.items():
            assert func(c,events,minutes)==expected
        measurements = {name: [] for name in replays}
        for round_no in range(9):
            names=list(replays)
            if round_no%2: names.reverse()
            for name in names:
                t=time.perf_counter()
                output=replays[name](c,events,minutes)
                measurements[name].append((time.perf_counter()-t)*1000)
                assert output==expected
        row["median_ms"]={name:round(statistics.median(v),3) for name,v in measurements.items()}
        reports.append(row)
    return reports


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--rust-bin", type=Path, help="Compiled release binary; omitted means Rust is NOT tested")
    p.add_argument("--output", type=Path, required=True)
    args=p.parse_args()
    repo=args.repo.resolve()
    manifest_checked=check_manifest(repo)
    sys.path.insert(0,str(repo))
    import engine, benchmark, corpus
    python_original=engine.replay
    indexed=make_replay(python_original)
    data={"source_commit":"66c1c3e1adf6fa12ba3c4c114dfd33eacad7ed80",
          "files_hash_verified":manifest_checked,
          "python_version":sys.version,
          "python_original_tests":tests(engine),
          "python_indexed_tests":tests(engine,indexed),
          "python_indexed_selector_cases":randomized(indexed_select),
          "python_full_report_parity":parity(engine,benchmark,corpus,repo,indexed),
          "rust_status":"NOT_RUN_NO_COMPILER_OR_BINARY"}
    replays={"original_python":python_original,"indexed_python":indexed}
    if args.rust_bin:
        selector=partial(rust_select,args.rust_bin)
        rust_verified=make_replay(python_original,selector,verify_native=True)
        rust_benchmark=make_replay(python_original,selector)
        data["rust_selector_cases"]=randomized(selector)
        data["rust_regression_tests"]=tests(engine,rust_verified)
        data["rust_full_report_parity"]=parity(engine,benchmark,corpus,repo,rust_verified)
        data["rust_status"]="PASS_PARITY"
        replays["rust_cli"]=rust_benchmark
    data["workloads"]=workloads(engine,repo,replays)
    args.output.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(data,indent=2))


if __name__=="__main__":
    main()
