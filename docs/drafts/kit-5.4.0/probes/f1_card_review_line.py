"""Finding 1 of the Carbon review of PR #42: the evidence line of card 4.14 in the form the card spells
(no backticks around the address) against report_check.py. Run: python3 -B triage_f1.py <worktree>."""
import os
import sys
import unittest

WT = os.path.abspath(sys.argv.pop(1))
sys.path.insert(0, os.path.join(WT, "tests"))
import test_report_check as t  # noqa: E402


class Probe(t.CardReviewReport):
    def runTest(self):
        self.add("docs/registry/tasks/orders-1.md", self.CARD)
        rev = self.add("src/main/resources/application.properties", self.LIMIT)
        good = self.card_review(rev)
        literal = good.replace("- файл: `docs/registry/tasks/orders-1.md:5` «", "- файл: docs/registry/tasks/orders-1.md:5 «") \
                      .replace("- файл: `docs/registry/tasks/orders-1.md:9` «", "- файл: docs/registry/tasks/orders-1.md:9 «")
        assert literal != good
        for label, text in (("control, address in backticks", good), ("the form of card 4.14, no backticks", literal)):
            code, out, err = self.check(text)
            lines = [line for line in (out + err).splitlines() if line.strip()]
            print(f"{label}: rc={code}")
            for line in lines[:6]:
                print("   ", line[:200])


if __name__ == "__main__":
    unittest.TextTestRunner(verbosity=0).run(Probe())
