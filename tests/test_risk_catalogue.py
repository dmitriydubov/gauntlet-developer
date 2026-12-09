"""gauntlet/risks.md, the catalogue of risk classes (5.1.0, contract item 1), and the owner's extension of it,
gauntlet/config/risks.properties."""
import os
import re
import unittest

import kit

# The twelve classes of contract item 1, in its order: the identifier is the test tag and the key of the risk map.
CLASSES = ("risk-storage", "risk-input-cost", "risk-order", "risk-race", "risk-atomicity", "risk-replay",
           "risk-infra-errors", "risk-time", "risk-money", "risk-state", "risk-volume", "risk-contract")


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

    def test_classes_without_a_trace_in_code_are_closed_by_the_card_and_the_reviewer(self):
        section = self.text.split("\n## Классы без следа в коде\n", 1)[1].split("\n## ", 1)[0]
        flat = re.sub(r"\s+", " ", section)
        for needle in ("последовательност", "чужому ресурсу", "ПДн в логах", "карточка", "ревьюер",
                       "Гейты их не проверяют"):
            self.assertIn(needle, flat)

    def test_closing_a_class_tagged_test_waiver_and_owner_switch(self):
        flat = re.sub(r"\s+", " ", self.text)
        for needle in ('`@Tag("risk-<класс>")`', "`@risk-<класс>`", "`risk-waivers.txt`",
                       "`<класс> <путь>:<строка, метод или сигнатура> # <причина>`", "`risk.<класс>.off=<причина>`",
                       # contract 18.8: an overloaded method is waived by its line or signature
                       "у перегрузок с триггерами класса — строка или сигнатура `parse(char[])`",
                       "`gauntlet/config/risks.properties`", "`riskCensus`", "`riskProbes`", "`RiskProbeFixtures`",
                       "`python3 gauntlet/tools/risk_map.py`"):
            self.assertIn(needle, flat)

    def test_the_census_checks_seven_classes_and_the_project_switches_one_in(self):
        # contract 16.2: the set is named here and in the constants of risk_map.py (test_risk_census)
        flat = re.sub(r"\s+", " ", self.text)
        m = re.search(r"- Перепись\. `riskCensus` требует тест с меткой или отказ для классов ((?:`risk-[a-z-]+`(?:, | и ))+"
                      r"`risk-[a-z-]+`)\. Классы ((?:`risk-[a-z-]+`(?:, | и ))+`risk-[a-z-]+`) — в карте, в разделе «Риски» "
                      r"карточки и в вердикте ревьюера", flat)
        self.assertIsNotNone(m, "the closing section names the classes of the census and the rest")
        self.assertEqual(tuple(re.findall(r"`(risk-[a-z-]+)`", m.group(1))), CLASSES[:7])
        self.assertEqual(sorted(re.findall(r"`(risk-[a-z-]+)`", m.group(2))), sorted(CLASSES[7:]))
        self.assertIn("`risk.<класс>.census=on`", flat)

    def test_the_gates_at_scope_all_are_red_only_outside_the_owner_s_baseline(self):
        # contract 16.1: the baseline of the old code, its line without a line number, and the owner who writes it
        flat = re.sub(r"\s+", " ", self.text.split("\n## Как закрыть класс\n", 1)[1].split("\n## ", 1)[0])
        for needle in ("изменённая строка — новый триггер",
                       "при `scope=all` — весь код и красные только вне базового списка "
                       "`gauntlet/config/risk-baseline.txt` (файл владельца)",
                       "Строка списка — класс, путь и текст строки триггера без номера",
                       "у пробы — класс, метод и путь или `risk-infra-errors handler <контроллер>`",
                       "Список пишет владелец: `python3 gauntlet/tools/risk_map.py --baseline` после "
                       "`riskCensus riskProbes` при `scope=all`", "закрытые и исчезнувшие записи гейты называют"):
            self.assertIn(needle, flat)

    def test_a_test_closes_the_order_only_on_a_monotonic_last_sort_key(self):
        # decision 15.1: the order of a query the change does not touch is the reviewer's question
        order = re.sub(r"\s+", " ", self.sections()["risk-order"])
        for needle in ("`IDENTITY`", "`AUTO_INCREMENT`", "`SERIAL`", "`GENERATED … AS IDENTITY`", "последовательность",
                       "тест не закрывает", "отказ с причиной", "порядок неизменённого запроса"):
            self.assertIn(needle, order)

    def test_the_probe_limits_are_stated(self):
        # contract 14.2: without RiskProbeFixtures an endpoint with path variables is probed before the lookup
        flat = re.sub(r"\s+", " ", self.text)
        self.assertIn("до записи которых проба не дошла", flat)
        self.assertIn("до `DataAccessException` включительно", flat)
        # contract 20.2 and 20.5: a wider handler counts when it answers other than 409/503 to a control RuntimeException
        self.assertNotIn("Обработчик `NestedRuntimeException`, `RuntimeException` и шире не засчитывается", flat)
        self.assertIn("контрольное", flat)
        self.assertIn("не 409 и не 503", flat)
        probes = re.sub(r"\s+", " ", self.text.split("\n## Пробы `riskProbes`\n", 1)[1].split("\n## ", 1)[0])
        self.assertIn("контрольное", probes)
        self.assertIn("не 409 и не 503", probes)
        # decision 15.4: the probe waits for an answer no longer than the budget and 1 s and leaves the thread running
        for needle in ("Ответ проба ждёт не дольше бюджета и 1 с", "его поток (daemon) не прерывается",
                       "поток запроса получает контекст безопасности теста", "до конца JVM гейта"):
            self.assertIn(needle, flat)


class OwnerExtension(unittest.TestCase):

    def test_the_template_documents_every_key_and_sets_none(self):
        text = kit.read(os.path.join(kit.kit(), "gauntlet", "config", "risks.properties"))
        for key in ("risk.<class>.trigger=", "risk.<class>.off=", "risk.<class>.census=on", "risk.probes=off", "risk.probes.reason=",
                    "risk.probe.budgetMs=", "risk.probe.exclude.<name>=", "risk.probe.package=", "risk.probe.base="):
            self.assertIn(key, text)
        live = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith(("#", "!"))]
        self.assertEqual(live, [], "the template must not switch anything on")


if __name__ == "__main__":
    unittest.main()
