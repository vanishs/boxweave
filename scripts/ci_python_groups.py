"""Run the complete offline suite in bounded, module-preserving groups."""

import multiprocessing
import os
import sys
import time
import unittest


def partition(suite, workers):
    groups = [unittest.TestSuite() for _ in range(workers)]
    loads = [0] * workers
    for module in suite:
        index = loads.index(min(loads))
        groups[index].addTest(module)
        loads[index] += module.countTestCases()
    return [group for group in groups if group.countTestCases()]


def run_group(group, index, completed):
    started = time.monotonic()
    planned = group.countTestCases()
    result = unittest.TextTestRunner(verbosity=0).run(group)
    print(f"Python group {index}: {result.testsRun}/{planned} in "
          f"{time.monotonic() - started:.1f}s", flush=True)
    if not result.wasSuccessful() or result.testsRun != planned:
        raise SystemExit(1)
    completed.set()


def main():
    suite = unittest.defaultTestLoader.discover("scripts", pattern="test_*.py")
    total = suite.countTestCases()
    if not total or unittest.defaultTestLoader.errors:
        for error in unittest.defaultTestLoader.errors:
            print(error, file=sys.stderr)
        return 1
    # Discover once. Keep each module's fixtures and custom suites together.
    if sys.platform != "linux" or not os.environ.get("GITHUB_ACTIONS"):
        return int(not unittest.TextTestRunner(verbosity=0).run(suite).wasSuccessful())
    ctx = multiprocessing.get_context("fork")
    groups = partition(suite, min(3, len(os.sched_getaffinity(0))))
    if sum(group.countTestCases() for group in groups) != total:
        return 1
    print(f"Discovered {total} tests in {len(groups)} groups", flush=True)
    jobs = []
    for index, group in enumerate(groups):
        completed = ctx.Event()
        job = ctx.Process(target=run_group, args=(group, index, completed))
        job.start()
        jobs.append((job, completed))
    for job, _ in jobs:
        job.join()
    return int(any(job.exitcode != 0 or not done.is_set() for job, done in jobs))


if __name__ == "__main__":
    sys.exit(main())
