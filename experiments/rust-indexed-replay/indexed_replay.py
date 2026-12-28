"""Experimental opt-in index; original Python verdict/pipeline remains authoritative."""
from bisect import bisect_right
from datetime import datetime, timezone, timedelta
from pathlib import Path
import subprocess

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
MAX_PAIRS = 250_000
MAX_RUNS = 500
PROTOCOL = "MSR1"


def micros(value):
    # No float conversion: preserve microseconds and negative timestamps.
    delta = value.astimezone(timezone.utc) - EPOCH
    return (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds


def inputs(c, events, minutes):
    if not 1 <= len(c.runs) <= MAX_RUNS or max(1, len(events)) * len(c.runs) > MAX_PAIRS:
        raise ValueError("Replay pair budget exceeded")
    times = [micros(event[0]) for event in events.values()]
    windows = [(micros(run.end - timedelta(minutes=minutes)), micros(run.end)) for run in c.runs]
    return times, windows


def indexed_select(times, windows):
    index = sorted((time, i) for i, time in enumerate(times))
    ordered_times = [time for time, _ in index]
    return [sorted(index[i][1] for i in range(bisect_right(ordered_times, start),
                                              bisect_right(ordered_times, end)))
            for start, end in windows]


def rust_select(binary, times, windows):
    parts = [f"{PROTOCOL} {len(times)} {len(windows)}"]
    parts.extend(str(t) for t in times)
    parts.extend(f"{start} {end}" for start, end in windows)
    request = "\n".join(parts) + "\n"
    result = subprocess.run([str(Path(binary).resolve())], input=request,
                            capture_output=True, text=True, timeout=30, check=True)
    lines = result.stdout.splitlines()
    if not lines or lines[0] != f"{PROTOCOL} {len(windows)}" or len(lines) != len(windows) + 1:
        raise ValueError("Invalid native selection response")
    selections = []
    for line, (start, end) in zip(lines[1:], windows):
        row = [int(item) for item in line.split()]
        if not row or row[0] != len(row) - 1:
            raise ValueError("Invalid native selection count")
        ids = row[1:]
        if ids != sorted(set(ids)) or any(i < 0 or i >= len(times) or not start < times[i] <= end for i in ids):
            raise ValueError("Invalid native selection ordinal or scope")
        selections.append(ids)
    return selections


def make_replay(original, selector=indexed_select, *, verify_native=False):
    """Create an experimental callable without changing engine.py or any API.

    Verify native against Python index when opt-in correctness checking is enabled.
    Do not turn off verification or expose production use until acceptance gates pass.
    """
    def replay(c, events, minutes, trial=False):
        times, windows = inputs(c, events, minutes)
        selections = selector(times, windows)
        if len(selections) != len(windows):
            raise ValueError("Selection length mismatch")
        if verify_native and selections != indexed_select(times, windows):
            raise ValueError("Native selector disagrees with independent Python index")
        entries = list(events.items())
        reports = []
        for run, ids in zip(c.runs, selections):
            # Reuse exact upstream semantics, including missing visibility, observed
            # alert/ticket status, threshold, and original reference order.
            scoped = {entries[i][0]: entries[i][1] for i in ids}
            reports.extend(original(c.model_copy(update={"runs": [run]}), scoped, minutes, trial))
        return reports
    return replay
