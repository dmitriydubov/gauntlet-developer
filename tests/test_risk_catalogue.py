"""gauntlet/risks.md (15 classes including AppSec in 5.5.0) and gauntlet/config/risks.properties."""
import os
import re
import unittest

import kit

CLASSES = (
    "risk-storage",
    "risk-input-cost",
    "risk-order",
    "risk-race",
    "risk-atomicity",
    "risk-replay",
    "risk-infra-errors",
    "risk-time",
    "risk-money",
    "risk-state",
    "risk-volume",
    "risk-contract",
    "risk-authz",
    "risk-injection-io",
    "risk-secrets-pii",
)


class RiskCatalogue(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.text = kit.read(os.path.join(kit.kit(), "gauntlet", "risks.md"))

    def sections(self):
        return dict(re.findall(r"(?ms)^## (risk-[a-z-]+) — [^\n]+\n(.*?)(?=^## |\Z)", self.text))

    def test_fits_15000_characters(self):
        self.assertLessEqual(len(self.text), 15000)

    def test_a_section_per_class_in_the_contract_order(self):
        self.assertEqual(tuple(re.findall(r"(?m)^## (risk-[a-z-]+) — ", self.text)), CLASSES)

    def test_every_class_names_its_trigger_closure_probe_and_reviewer_question(self):
        for name, body in self.sections().items():
            with self.subTest(name):
                for field in ("Триггер", "Закрытие", "Проба", "Ревьюеру"):
                    self.assertRegex(body, rf"(?m)^- {field}: \S", field)

    def test_classes_without_a_trace_in_code_are_closed_by_the_card_tester_and_reviewer(self):
        section = self.text.split("\n## Классы без следа в коде\n", 1)[1].split("\n## ", 1)[0]
        flat = re.sub(r"\s+", " ", section)
        for needle in ("последовательност", "карточка", "tester", "ревьюер"):
            self.assertIn(needle, flat)

    def test_closing_contour_names_security_gate_allowlist_and_risk_probes(self):
        flat = re.sub(r"\s+", " ", self.text)
        for needle in (
            "`securityGate`",
            "`gauntlet/config/security-allowlist.txt`",
            "`riskProbes`",
            "`RiskProbeFixtures`",
            "`gauntlet/tools/probe_scope.py`",
            "`gauntlet/config/risks.properties`",
            "`gauntlet/roles/reviewer-checklist.md`",
        ):
            self.assertIn(needle, flat)
        for removed in ("`riskCensus`", "`risk-baseline.txt`", "`risk-waivers.txt`", "`risk_map.py`"):
            self.assertNotIn(removed, flat)

    def test_order_and_probe_limits_are_stated(self):
        order = re.sub(r"\s+", " ", self.sections()["risk-order"])
        for needle in ("`IDENTITY`", "`AUTO_INCREMENT`", "`SERIAL`", "детерминированный", "неизменённого запроса"):
            self.assertIn(needle, order)
        flat = re.sub(r"\s+", " ", self.text)
        for needle in (
            "до записи которых проба не дошла",
            "контрольное",
            "не 409 и не 503",
            "Ответ проба ждёт не дольше бюджета и 1 с",
            "его поток (daemon) не прерывается",
            "поток запроса получает контекст безопасности теста",
            "до конца JVM гейта",
        ):
            self.assertIn(needle, flat)


class OwnerExtension(unittest.TestCase):

    def test_the_template_documents_every_probe_key_and_sets_none(self):
        text = kit.read(os.path.join(kit.kit(), "gauntlet", "config", "risks.properties"))
        for key in (
            "risk.probes=off",
            "risk.probes.reason=",
            "risk.probe.budgetMs=",
            "risk.probe.exclude.<name>=",
            "risk.probe.package=",
            "risk.probe.base=",
        ):
            self.assertIn(key, text)
        live = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith(("#", "!"))]
        self.assertEqual(live, [], "the template must not switch anything on")


if __name__ == "__main__":
    unittest.main()
