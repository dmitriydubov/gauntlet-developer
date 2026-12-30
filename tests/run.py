#!/usr/bin/env python3
"""Regression suite of the Gauntlet distribution itself (it is not part of the bundle).

    python3 tests/run.py              # everything that needs only python3, git, bash and a JDK 21+ (about 2 min)
    python3 tests/run.py --fast       # skip the hooks' own selftest (the slow part)
    python3 tests/run.py --gradle     # also the real-Gradle scenarios (Gradle 8.14+, Maven Central; several minutes)
    python3 tests/run.py --gradle-only   # only the real-Gradle scenarios and Gradle-cache tests (the second job of the kit's CI)
    python3 tests/run.py -k crap      # only the tests whose id contains "crap"
    GAUNTLET_VENDORS=all python3 tests/run.py   # include frozen vendor drafts (codex, kimi, qwen)

The suite never tests a working copy: it unpacks gauntlet-kit-bundle.md with the script published in the
bundle's own header and tests that copy, so what is green here is what a user of the bundle gets.
Exit code 0 = all green.
"""
import argparse
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kit  # noqa: E402  (after the path is set)


def main():
    for env_key in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK", "GAUNTLET_TASK_JOURNAL", "GAUNTLET_GATE_JAVA_HOME"):
        os.environ.pop(env_key, None)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fast", action="store_true", help="skip gauntlet/hooks/selftest.py")
    ap.add_argument("--gradle", action="store_true", help="run the real-Gradle scenarios too")
    ap.add_argument("--gradle-only", action="store_true", help="run only the real-Gradle scenarios and Gradle-cache tests")
    ap.add_argument("-k", dest="pattern", default="", help="run only tests whose id contains this text")
    ap.add_argument("-v", "--verbose", action="store_true")
    opts = ap.parse_args()
    gradle = opts.gradle or opts.gradle_only
    if gradle and not shutil.which("gradle"):
        # the scenarios would skip themselves, and a run that checked nothing must not read as green
        print("--gradle: no `gradle` on PATH, the real-Gradle scenarios cannot run", file=sys.stderr)
        return 2

    root = tempfile.mkdtemp(prefix="gauntlet-kit-tests-")
    try:
        unpacked = kit.unpack(kit.BUNDLE, os.path.join(root, "kit"))
        classes = kit.compile_tools(unpacked, os.path.join(root, "classes"))
        os.environ.update(GAUNTLET_REPO=kit.REPO, GAUNTLET_KIT=unpacked, GAUNTLET_CLASSES=classes)
        os.environ.setdefault("LC_ALL", "C.UTF-8")
        if opts.fast:
            os.environ["GAUNTLET_SKIP_SELFTEST"] = "1"
        if gradle:
            os.environ["GAUNTLET_E2E"] = "1"
        suite = unittest.defaultTestLoader.discover(HERE, pattern="test_*.py", top_level_dir=HERE)
        mode = "all" if opts.gradle else "gradle" if opts.gradle_only else "plain"
        suite = select(suite, mode)
        if not gradle:
            print("the real-Gradle scenarios are left out: --gradle or --gradle-only runs them", file=sys.stderr)
        if opts.pattern:
            suite = unittest.TestSuite(t for t in flatten(suite) if opts.pattern.lower() in t.id().lower())
        # 5.4.0, contract section 24.17: a run that selects no test checks nothing - red, whatever the mode and -k
        if not suite.countTestCases():
            named = {"all": "--gradle", "gradle": "--gradle-only", "plain": "tests/run.py"}[mode]
            print(f"{named}{f' -k {opts.pattern}' if opts.pattern else ''}: no test selected, nothing ran",
                  file=sys.stderr)
            return 1
        result = unittest.TextTestRunner(verbosity=2 if opts.verbose else 1).run(suite)
        if result.skipped:
            reasons = {}
            for _, why in result.skipped:
                reasons[why] = reasons.get(why, 0) + 1
            for why, count in reasons.items():
                print(f"skipped ({count}): {why}", file=sys.stderr)
        return 0 if result.wasSuccessful() else 1
    finally:
        shutil.rmtree(root, ignore_errors=True)


def is_gradle_scenario(test):
    """A real-Gradle scenario: a GradleCase of test_gradle_e2e (test_risk_probes has them too)."""
    module = sys.modules.get("test_gradle_e2e")
    return module is not None and isinstance(test, module.GradleCase)


def needs_gradle_cache(test):
    """A test that reads JARs from the Gradle cache the scenarios fill (test_gradle_e2e.needs_gradle_cache)."""
    return bool(getattr(getattr(test, getattr(test, "_testMethodName", ""), None), "needs_gradle_cache", False))


def select(suite, mode):
    """The tests of a run: all, plain (without the real-Gradle scenarios) or gradle (only them) - 5.4.0, contract
    section 24.14: the kit's CI runs plain and gradle as two parallel jobs. A test that reads the Gradle cache goes with
    the scenarios, after the last of them (24.18); the stand-in of a module that failed to import stays in every mode
    (24.17), so the failure is never selected away."""
    tests = list(flatten(suite))
    if mode != "all":
        tests = [t for t in tests if isinstance(t, unittest.loader._FailedTest)
                 or (is_gradle_scenario(t) or needs_gradle_cache(t)) == (mode == "gradle")]
    tests = [t for t in tests if not needs_gradle_cache(t)] + [t for t in tests if needs_gradle_cache(t)]
    return unittest.TestSuite(tests)


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


if __name__ == "__main__":
    sys.exit(main())
