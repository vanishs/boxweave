"""Run complete offline discovery with bounded, duration-aware worker groups."""

import hashlib
import json
import math
import multiprocessing
import os
import statistics
import sys
import time
import unittest
from pathlib import Path

TIMING_LIMIT = 1024 * 1024
TIMING_ENV = "BOXWEAVE_PYTHON_TIMINGS"


def independent_cases(module):
    # Only this reviewed class uses a fresh TemporaryDirectory per test.
    if type(module) is not unittest.TestSuite:
        return None
    cases = list(module)
    if len(cases) != 1 or type(cases[0]) is not unittest.TestSuite:
        return None
    tests = list(cases[0])
    if not tests or not all(type(t).__module__ == "test_bwdev_duodiscover"
                            and type(t).__name__ == "DuoDiscoverTests" for t in tests):
        return None
    cls = type(tests[0])
    source = sys.modules[cls.__module__]
    if (any(hasattr(source, key) for key in ("setUpModule", "tearDownModule"))
            or any(getattr(getattr(cls, key), "__func__", None) is not getattr(unittest.TestCase, key).__func__
                   for key in ("setUpClass", "tearDownClass"))
            or getattr(cls, "_class_cleanups", ())
            or getattr(unittest.case, "_module_cleanups", ())):
        return None
    return tests


def identity(suite):
    # Do not flatten or introspect custom suites: their run semantics are opaque.
    def ids(node):
        if type(node) is unittest.TestSuite:
            for child in node:
                yield from ids(child)
        elif isinstance(node, unittest.TestCase):
            yield node.id()
        else:
            raise ValueError("custom suite")

    try:
        names = list(ids(suite))
    except ValueError:
        return "custom-suite", None
    if not names:
        return "empty-suite", None
    label = names[0].rsplit(".", 2)[0]
    key = hashlib.sha256(json.dumps(names).encode()).hexdigest()
    return label, key


def tasks(suite, workers):
    units = []
    for module in suite:
        tests = independent_cases(module)
        if tests is None:
            label, key = identity(module)
            units.append((module, label, key))
        else:
            for index in range(workers):
                part = tests[index::workers]
                if part:
                    shard = unittest.TestSuite(part)
                    label, key = identity(shard)
                    units.append((shard, f"{label}[{index + 1}/{workers}]", key))
    return units


def load_timings(path):
    if not path:
        return {}
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(TIMING_LIMIT + 1)
        if len(raw) > TIMING_LIMIT:
            raise ValueError("oversized timing file")
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("schema") != 1:
            raise ValueError("unknown timing schema")
        timings = data["seconds"]
        if not isinstance(timings, dict):
            raise ValueError("invalid timing map")
        return {key: float(value) for key, value in timings.items()
                if isinstance(key, str) and len(key) == 64
                and type(value) in (int, float) and 0 < value <= 3600
                and math.isfinite(value)}
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        print("Python timing history unavailable; scheduling by test count", flush=True)
        return {}


def ordered_tasks(units, timings):
    # A known module cost beats raw test count. Estimate unseen modules using
    # the median observed seconds per test, or count alone on a cold run.
    rates = [timings[key] / max(1, suite.countTestCases())
             for suite, _, key in units if key in timings]
    rate = statistics.median(rates) if rates else 1.0
    return sorted(units, key=lambda unit: timings.get(
        unit[2], rate * max(1, unit[0].countTestCases())), reverse=True)


def save_timings(path, units, elapsed):
    if not path:
        return
    try:
        data = {key: max(0.000001, seconds) for (_, _, key), seconds in zip(units, elapsed)
                if key is not None and 0 < seconds <= 3600}
        target = Path(path)
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps({"schema": 1, "seconds": data}, sort_keys=True) + "\n",
                             encoding="utf-8")
        temporary.replace(target)
    except (OSError, ValueError):
        print("Python timing history could not be saved", flush=True)


def run_group(units, index, cursor, outcomes, elapsed):
    started = time.monotonic()
    planned = executed = 0
    failed = False
    while True:
        with cursor.get_lock():
            position = cursor.value
            if position >= len(units):
                break
            cursor.value += 1
        suite, label, _ = units[position]
        count = suite.countTestCases()
        before = time.monotonic()
        result = unittest.TextTestRunner(verbosity=0).run(suite)
        seconds = time.monotonic() - before
        elapsed[position] = seconds
        planned += count
        executed += result.testsRun
        outcomes[position] = 1 if result.wasSuccessful() and result.testsRun == count else -1
        failed |= outcomes[position] != 1
        print(f"Python module {label}: {result.testsRun}/{count} in {seconds:.3f}s "
              f"(group {index}, {'PASS' if outcomes[position] == 1 else 'FAIL'})", flush=True)
    print(f"Python group {index}: {executed}/{planned} in "
          f"{time.monotonic() - started:.1f}s", flush=True)
    if failed:
        raise SystemExit(1)


def run_parallel(suite, total, workers, path=None):
    units = ordered_tasks(tasks(suite, workers), load_timings(path))
    if sum(unit[0].countTestCases() for unit in units) != total:
        return 1
    workers = min(workers, len(units))
    print(f"Discovered {total} tests in {len(units)} module tasks, {workers} groups", flush=True)
    ctx = multiprocessing.get_context("fork")
    cursor = ctx.Value("i", 0)
    outcomes = ctx.Array("i", len(units), lock=False)
    elapsed = ctx.Array("d", len(units), lock=False)
    jobs = [ctx.Process(target=run_group, args=(units, index, cursor, outcomes, elapsed))
            for index in range(workers)]
    for job in jobs:
        job.start()
    for job in jobs:
        job.join()
    # A crashed worker, incomplete task, failed assertion or count mismatch
    # cannot become success even when every other task completed.
    if any(job.exitcode != 0 for job in jobs) or any(outcome != 1 for outcome in outcomes):
        print(f"Python incomplete: {sum(outcome == 1 for outcome in outcomes)}/{len(units)} "
              "module tasks passed", flush=True)
        return 1
    print(f"Python complete: {total}/{total} tests", flush=True)
    save_timings(path, units, elapsed)
    return 0


def main():
    suite = unittest.defaultTestLoader.discover("scripts", pattern="test_*.py")
    total = suite.countTestCases()
    if not total or unittest.defaultTestLoader.errors:
        for error in unittest.defaultTestLoader.errors:
            print(error, file=sys.stderr)
        return 1
    if sys.platform != "linux" or not os.environ.get("GITHUB_ACTIONS"):
        return int(not unittest.TextTestRunner(verbosity=0).run(suite).wasSuccessful())
    return run_parallel(suite, total, min(4, len(os.sched_getaffinity(0))),
                        os.environ.get(TIMING_ENV))


if __name__ == "__main__":
    sys.exit(main())
