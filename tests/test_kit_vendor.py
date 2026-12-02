"""Unit tests for the @kit.vendor(name) decorator and GAUNTLET_VENDORS parsing in tests/kit.py."""
import os
import unittest

import kit


class VendorMarkerTests(unittest.TestCase):
    """kit.vendor(name) skips frozen vendor classes and methods unless listed in GAUNTLET_VENDORS (or 'all')."""

    def run_case(self, case_cls, vendors_env):
        old = os.environ.get("GAUNTLET_VENDORS")
        try:
            if vendors_env is None:
                os.environ.pop("GAUNTLET_VENDORS", None)
            else:
                os.environ["GAUNTLET_VENDORS"] = vendors_env
            suite = unittest.defaultTestLoader.loadTestsFromTestCase(case_cls)
            res = unittest.TestResult()
            suite.run(res)
            return res
        finally:
            if old is None:
                os.environ.pop("GAUNTLET_VENDORS", None)
            else:
                os.environ["GAUNTLET_VENDORS"] = old

    def test_vendor_decorator_on_class_and_method(self):
        events = []

        @kit.vendor("codex")
        class FrozenClass(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                events.append("cls_up")

            def setUp(self):
                events.append("up")

            def test_one(self):
                events.append("run_cls")

        class MixedClass(unittest.TestCase):
            def test_active(self):
                events.append("active")

            @kit.vendor("qwen")
            def test_frozen_qwen(self):
                events.append("qwen")

        # Default (unset): FrozenClass and test_frozen_qwen are skipped with «вендор заморожен», setUpClass does not run
        r_def_cls = self.run_case(FrozenClass, None)
        self.assertEqual((r_def_cls.testsRun, len(r_def_cls.skipped), events), (1, 1, []))
        self.assertIn("вендор заморожен", r_def_cls.skipped[0][1])
        self.assertIn("codex", r_def_cls.skipped[0][1])

        r_def_mix = self.run_case(MixedClass, None)
        self.assertEqual((r_def_mix.testsRun, len(r_def_mix.skipped), events), (2, 1, ["active"]))
        self.assertIn("вендор заморожен", r_def_mix.skipped[0][1])
        self.assertIn("qwen", r_def_mix.skipped[0][1])

        # Selective GAUNTLET_VENDORS=codex,kimi enables codex, still skips qwen
        events.clear()
        r_sel_cls = self.run_case(FrozenClass, "codex, kimi")
        self.assertEqual((r_sel_cls.testsRun, len(r_sel_cls.skipped), events), (1, 0, ["cls_up", "up", "run_cls"]))
        events.clear()
        r_sel_mix = self.run_case(MixedClass, "codex, kimi")
        self.assertEqual((r_sel_mix.testsRun, len(r_sel_mix.skipped), events), (2, 1, ["active"]))

        # GAUNTLET_VENDORS=all enables every frozen vendor
        events.clear()
        r_all = self.run_case(MixedClass, "all")
        self.assertEqual((r_all.testsRun, len(r_all.skipped), sorted(events)), (2, 0, ["active", "qwen"]))


if __name__ == "__main__":
    unittest.main()
