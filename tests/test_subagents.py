"""The subagent core of the kit (gauntlet/subagents.md) and the files that must agree with it.

Revision 4.5 put the rules for subagents into one document of the kit and tied it to a role, a tool and a key: the
read-only role `checker` runs a card and returns the report format of section 3, which gauntlet/tools/report_check.py
checks; the roles of a task session carry the thoroughness fields of card 4.5; the key subagents.route of
gauntlet.properties takes the route values of section 5, and the method (section 1.1, item 27) names the same values.
Each of these lives in a file of its own; the tests below check that they agree.
"""
import hashlib
import os
import re
import tempfile
import unittest

import kit
import test_install as install
import test_report_check as report_check

CORE = "gauntlet/subagents.md"
PROPERTIES = "gauntlet/config/gauntlet.properties"
AGENTS = os.path.join(".claude", "agents")
WRITE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
OUTPUT = "Output (exactly this shape)"


def kit_text(rel):
    path = os.path.join(kit.kit(), rel)
    assert os.path.isfile(path), f"the kit has no {rel}"
    return kit.read(path)


def chapters(text):
    """{heading: body} of the '## ' headings of a Markdown text; a '## ' line inside a code fence is not a heading."""
    found, current, fenced = {}, None, False
    for line in text.split("\n"):
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and line.startswith("## "):
            current = line[3:]
            found[current] = []
            continue
        if current is not None:
            found[current].append(line)
    return {heading: "\n".join(body) for heading, body in found.items()}


def chapter(rel, heading):
    found = chapters(kit_text(rel)).get(heading)
    assert found is not None, f"{rel} has no section «## {heading}»"
    return found


def core_section(number):
    found = [body for heading, body in chapters(kit_text(CORE)).items() if heading.startswith(f"{number}. ")]
    assert found, f"{CORE} has no section {number}"
    return found[0]


def first_fence(text):
    m = re.search(r"(?ms)^```[^\n]*\n(.*?)^```[ \t]*$", text)
    return m.group(1) if m else None


def report_format():
    block = first_fence(core_section(3))
    assert block, f"section 3 of {CORE} has no report format block"
    return block


def unchecked_reasons(block):
    """The reasons the «Не проверено» line of the report format allows: '- <пункт> — <a (…) | b | c> — <…>'."""
    m = re.search(r"(?m)^- <[^>\n]*> — <([^>\n]*)> — ", block)
    assert m, "the report format has no «Не проверено» line with its reasons"
    return [re.sub(r"\s*\(.*?\)", "", reason).strip() for reason in m.group(1).split("|")]


def paragraphs(text):
    """The paragraphs of a Markdown text, each '- ' item one of them, with their wrapped lines joined by one space."""
    return [re.sub(r"\s*\n\s*", " ", p).strip() for p in re.split(r"\n[ \t]*\n|\n(?=- )", text) if p.strip()]


def front_matter(rel):
    m = re.match(r"---\n(.*?)\n---\n", kit_text(rel), re.S)
    assert m, f"{rel} has no front matter"
    return dict(re.findall(r"(?m)^(\w+):[ \t]*(.*)$", m.group(1)))


def tools_of(rel):
    return sorted(t.strip() for t in front_matter(rel).get("tools", "").split(",") if t.strip())


def role_names():
    directory = os.path.join(kit.kit(), AGENTS)
    return {front_matter(os.path.join(AGENTS, f)).get("name") for f in os.listdir(directory) if f.endswith(".md")}


def key_comment():
    """The comment right above subagents.route in gauntlet.properties."""
    m = re.search(r"(?m)((?:^#.*\n)+)^subagents\.route=", kit_text(PROPERTIES))
    assert m, f"{PROPERTIES} has no key subagents.route with a comment above it"
    return m.group(1)


def property_values():
    """The values the comment of the key lists, in its order: '#   own   = …', '#   codex | agy | … = …'."""
    values = []
    for listed in re.findall(r"(?m)^#\s+(\w+(?:\s*\|\s*\w+)*)\s+=\s", key_comment()):
        values += [value.strip() for value in listed.split("|")]
    assert values, f"the comment of subagents.route in {PROPERTIES} lists no values"
    return values


def core_values():
    """The values section 5 of the core gives the key: the sentence that names `subagents.route`, to its end."""
    m = re.search(r"`subagents\.route`(.*?)\.(?=\s)", core_section(5), re.S)
    assert m, f"section 5 of {CORE} does not name the key subagents.route"
    return re.findall(r"`([a-z]+)`", m.group(1))


def method_item(section, number):
    """Item <number> of the numbered list of section <section> of the method, or None."""
    body = re.search(r"(?ms)^#{2,3} " + re.escape(section) + r"\. .*?(?=^#{1,3} )", kit.read(kit.METHOD))
    assert body, f"the method has no section {section}"
    item = re.search(rf"(?ms)^{number}\. (.*?)(?=^\d+\. |\Z)", body.group(0))
    return item.group(1) if item else None


class CheckerRole(unittest.TestCase):
    """.claude/agents/checker.md: the role a read-only card runs in (core, sections 0.1 and 5)."""

    def test_the_checker_is_named_checker_and_has_exactly_the_reviewer_s_tools(self):
        # the guard judges a subagent by its agent_type, the role's name: "checker" is read-only there, as "reviewer"
        checker, reviewer = os.path.join(AGENTS, "checker.md"), os.path.join(AGENTS, "reviewer.md")
        self.assertEqual(front_matter(checker).get("name"), "checker")
        self.assertEqual(tools_of(checker), tools_of(reviewer))
        self.assertEqual([t for t in tools_of(checker) if t in WRITE_TOOLS], [])

    def test_install_puts_the_checker_where_claude_code_looks(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = install.Project(tmp)
            r = p.install()
            self.assertEqual(r.code, 0, r)
            self.assertIn("added  .claude/agents/checker.md", r.out)
            self.assertEqual(kit.read(p.path(".claude/agents/checker.md")),
                             kit_text(os.path.join(AGENTS, "checker.md")))

    def test_5_4_1_checker_uses_opus_xhigh_and_subagents_core_documents_card_model_decision(self):
        fm = front_matter(os.path.join(AGENTS, "checker.md"))
        self.assertEqual(fm.get("model"), "opus")
        self.assertEqual(fm.get("effort"), "xhigh")
        sec0 = re.sub(r"\s+", " ", core_section(0))
        self.assertNotIn("Есть в вызове уровень тщательности — ставится самый высокий", sec0)
        self.assertIn("на рабочей модели исполнителя с уровнем `xhigh`", sec0)
        self.assertIn("поднимает на модель координатора своим решением в плане", sec0)
        sec5 = re.sub(r"\s+", " ", core_section(5))
        self.assertIn("модель, уровень (`xhigh` на рабочей модели исполнителя", sec5)
        self.assertIn("ожидаемая цена карточек", sec5)
        full_core = re.sub(r"\s+", " ", kit_text(CORE))
        self.assertNotIn("приложение D", full_core)
        self.assertNotIn("метод, раздел 1.1", full_core)


class ReviewerOfTheDay(unittest.TestCase):
    """5.4.0, contract section 4: the subagent reviewer gets one line of choice - the first line of its body after the
    front matter. In daily it reads gauntlet/roles/reviewer.md and the checklist and works by them; in refactor the
    text of 5.3.1 holds. Without that line the file is the one of 5.3.1, byte for byte."""

    SHA256_5_3_1 = "60d405021c022e78c53bc2687eae84f988e49ba5fcc4c7d5dd4d57304239fa97"

    def test_5_4_0_the_card_review_card(self):
        # contract section 8: a read-only card for the review of a task card before the human approves it
        text = kit_text(os.path.join("gauntlet", "subagents.md"))
        card = re.sub(r"\s+", " ", text.split("### 4.14. Ревью карточки\n", 1)[1].split("\n## ", 1)[0])
        for needle in ("`<registry.dir>/tasks/<задача>.md`", "`файл:строка`",
                       "критерий против существующего поведения, теста, сценария или предела сервиса",
                       "нельзя проверить наблюдаемым исходом", "противоречие между решениями и критериями",
                       "закрытый исполнителю или правилом модуля",
                       "принятый риск без посылки и заранее выданный отказ", "«Проектирование данных»",
                       "объём больше одной задачи", "Запрещено: править карточку и решать за человека",
                       "`report_check.py` сверяет её с файлом на ревизии", "правкой или причиной",
                       "модель другого вендора"):
            self.assertIn(needle, card)

    def test_the_line_of_choice_and_the_file_of_5_3_1_around_it(self):
        text = kit_text(os.path.join(AGENTS, "reviewer.md"))
        head, sep, body = text.partition("\n---\n")
        self.assertTrue(head.startswith("---\nname: reviewer\n"), head)
        line, rest = body.split("\n", 1)
        for needle in ("`printenv GAUNTLET_MODE`", "Unset or `daily`", "`gauntlet/roles/reviewer.md`",
                       "`gauntlet/roles/reviewer-checklist.md`", "`GAUNTLET_MODE=refactor`"):
            self.assertIn(needle, line)
        self.assertEqual(hashlib.sha256((head + sep + rest).encode("utf-8")).hexdigest(), self.SHA256_5_3_1)


class ReportFormat(unittest.TestCase):
    """One report format: section 3 of the core, the checker's output and what report_check.py enforces."""

    def test_the_checker_returns_exactly_the_format_of_section_3(self):
        checker = first_fence(chapter(os.path.join(AGENTS, "checker.md"), OUTPUT))
        self.assertEqual(checker, report_format())

    def test_report_check_enforces_the_sections_and_reasons_of_section_3(self):
        block = report_format()
        headings = re.findall(r"(?m)^## (.+)$", block)        # the first is the header «Карточка …»
        tool = report_check.module()
        self.assertEqual([re.sub(r"\s*\(.*$", "", h) for h in headings[1:]], list(tool.SECTIONS))
        self.assertEqual(unchecked_reasons(block), list(tool.REASONS))


class RoleFormats(unittest.TestCase):
    """The roles of a task session keep their formats and carry the thoroughness fields of card 4.5 of the core."""

    def assert_core_has_card(self, number):
        self.assertRegex(kit_text(CORE), rf"(?m)^### {re.escape(number)}\. ", f"{CORE} has no card {number}")

    def test_a_reviewer_finding_quotes_its_line_and_the_verdict_names_the_files_read(self):
        output = chapter(os.path.join(AGENTS, "reviewer.md"), OUTPUT)
        shape = first_fence(output) or ""
        self.assertIn("VERDICT: APPROVED | CHANGES REQUESTED", shape)
        self.assertRegex(shape, r"(?m)^1\. .* \S+:\d+ «[^»\n]+»")             # the quote right after file:line
        self.assertRegex(shape, r"(?m)^Осмотрено: файлы диффа N из M\b")
        risks = re.search(r"(?m)^Residual risks: (.*)$", shape)
        self.assertIsNotNone(risks, shape)
        for reason in unchecked_reasons(report_format()):                    # the three reasons of the core
            self.assertIn(reason, risks.group(1))
        self.assertIn("APPROVED only with N из N", output)
        self.assertIn("--diff-digest", output)
        self.assertIn("M <= 15", output)
        self.assertIn("M > 15", output)
        self.assertIn("sha256=", output)
        self.assertIn("не прочитаны:", output)
        reviewer_full = kit_text(os.path.join(AGENTS, "reviewer.md"))
        self.assertRegex(reviewer_full, r"do not\s+load `gauntlet/subagents\.md` in full")
        gather = chapter(os.path.join(AGENTS, "reviewer.md"), "Gather evidence first")
        self.assertIn("--verify-green gauntletFast", gather)
        self.assertIn("--diff-digest", gather)
        self.assertIn("gauntlet/tools/prose_check.py", gather)
        self.assertIn("gauntlet/tools/symbol_map.py", gather)
        self.assertIn("<base_worktree>/gauntlet/hooks/stop_gate.py", gather)
        self.assertIn("<base_worktree>/gauntlet/tools/{prose_check,symbol_map}.py --repo <head_worktree>", gather)
        self.assertNotRegex(gather, r"stop_gate\.py[^\n.]*--repo")
        self.assertIn("acceptance.inputs", gather)
        self.assertIn("test.inputs", gather)
        self.assertIn("30 KB", gather)
        self.assertIn("diff -U15", gather)
        self.assertNotIn("stat -c", gather)
        self.assertIn("--diff-digest", kit_text(CORE))
        self.assertIn("gauntlet/tools/symbol_map.py", kit_text(CORE))
        self.assert_core_has_card("4.5")

    def test_the_hardener_quotes_the_gate_lines_before_and_after_and_the_mutant_each_test_kills(self):
        final = chapter(os.path.join(AGENTS, "hardener.md"), "Final message")
        self.assertIn("the mutant it kills", final)
        # the mutant it kills: for each test added or sharpened, not for some
        kills = " ".join(p for p in paragraphs(final) if "the mutant it kills" in p)
        self.assertRegex(kills, r"\b(?:[Ee]ach|[Ee]very) test\b", "the hardener is not asked for each test's mutant")
        # before and after: what names the gate's summary lines asks for them from the first run and from the last run
        # (a label «Before and after» over the last run alone is not both)
        gate = " ".join(p for p in paragraphs(final) if "`PIT summary: …`" in p)
        self.assertTrue(gate, f"the hardener's Final message does not name the `PIT summary: …` line:\n{final}")
        self.assertRegex(gate, r"\bfirst run\b", "the hardener is not asked for the gate lines of its first run")
        self.assertRegex(gate, r"\blast run\b", "the hardener is not asked for the gate lines of its last run")
        named = re.findall(r"`([\w ]+): …`", final)
        self.assertIn("PIT summary", named)
        # the lines are the ones the gate prints: the main agent compares them with the gate's own output
        tools = os.path.join(kit.kit(), "gauntlet", "tools")
        printed = "".join(
            kit.read(os.path.join(d, f))
            for d, _, names in sorted(os.walk(tools))
            for f in sorted(names) if f.endswith(".java")
        )
        self.assertEqual([line for line in named if f'"{line}: ' not in printed], [])
        self.assert_core_has_card("4.5")

    def test_a_specifier_assumption_names_a_source_for_the_build_s_version(self):
        final = chapter(os.path.join(AGENTS, "specifier.md"), "Final message")
        self.assertRegex(final, r"card 4\.2 of\s+gauntlet/subagents\.md")
        self.assertIn("verbatim quote", final)
        self.assert_core_has_card("4.2")

    def test_the_reviewer_gives_a_verdict_on_every_risk_class_of_the_map_and_every_waiver(self):
        # 5.1, contract item 6 and answer 14.4: the classes of gauntlet/risks.md the map of the change names, the
        # waivers of risk-waivers.txt and the classes without a trace in the code each get a verdict
        reviewer = re.sub(r"\s+", " ", kit_text(os.path.join(AGENTS, "reviewer.md")))
        for needle in ("12. **Risk classes of the map** (`gauntlet/risks.md`)",
                       '`python3 -B "$(git rev-parse --show-toplevel)/gauntlet/tools/risk_map.py" --base <base>`',
                       "`risk-waivers.txt`", "the `riskCensus` table of the gate log", "A verdict on every class of the map",
                       "not only the execution of the line", "otherwise «не закрыт» - a `major` «дефект»",
                       "A verdict on every waiver", "otherwise «отклонён» - a `major` «дефект» that needs a tagged test",
                       "The classes without a trace in the code"):
            self.assertIn(needle, reviewer)
        shape = first_fence(chapter(os.path.join(AGENTS, "reviewer.md"), OUTPUT)) or ""
        self.assertRegex(shape, r"(?m)^Риски: <класс> <path>:<line> - закрыт <test> \| не закрыт \| отказ принят \| "
                                r"отказ отклонён; ")
        self.assertRegex(shape, r"(?m)^Без следа в коде: <класс> - <verdict>; …$")
        self.assertLess(shape.index("Риски:"), shape.index("Осмотрено:"))


    def test_the_agy_reviewer_gives_the_same_risk_verdicts_as_the_reviewer_of_claude_code(self):
        # 5.1, contract item 9 and answer 14.4: the same map command, waivers, verdicts and lines in both roles
        cc = re.sub(r"\s+", " ", kit_text(os.path.join(AGENTS, "reviewer.md")))
        agy = re.sub(r"\s+", " ", kit_text(os.path.join(AGY_AGENTS, "reviewer", "agent.md")))
        command = '`python3 -B "$(git rev-parse --show-toplevel)/gauntlet/tools/risk_map.py" --base <base>`'
        for text in (cc, agy):
            for needle in (command, "`--module <module>`", "`risk-waivers.txt`", "`riskCensus`", "«закрыт»",
                           "«не закрыт»", "«принят»", "«отклонён»", "`major`"):
                self.assertIn(needle, text)
        for needle in ("5. Классы риска (`gauntlet/risks.md`, п. 12 роли)", "Вердикт по каждому классу карты",
                       "а не только выполнение строки", "Вердикт по каждому отказу", "нужен тест с меткой",
                       "Классы без следа в коде из каталога", "строки `Риски:` и `Без следа в коде:` формы роли"):
            self.assertIn(needle, agy)

class Route(unittest.TestCase):
    """subagents.route: one list of values in the core (section 5), in gauntlet.properties and in the method."""

    def test_section_5_gives_the_key_exactly_the_values_of_its_comment(self):
        self.assertEqual(sorted(core_values()), sorted(property_values()))

    def test_the_key_defaults_to_ask(self):
        self.assertEqual(re.findall(r"(?m)^subagents\.route=(.*)$", kit_text(PROPERTIES)), ["ask"])
        self.assertIn("ask", property_values())

    def test_every_vendor_value_has_its_command_in_the_external_route(self):
        # «**Codex CLI** (`codex`, …):» and right after it the block of the command that runs that CLI
        commands = re.findall(r"(?ms)^\*\*[^*\n]+\*\* \(`([a-z]+)`[^\n]*\n```[^\n]*\n(.*?)^```", core_section(5))
        self.assertEqual(sorted(v for v, _ in commands), sorted(set(property_values()) - {"ask", "own"}))
        for value, command in commands:
            self.assertRegex(command, rf"(?<![\w-]){value}(?![\w-])", f"the command of `{value}` does not run it")

    def test_the_comment_of_the_key_points_at_the_route_section_of_the_core(self):
        # the comment names the section by title and by number; both must be the one section that gives the values
        comment = key_comment()
        titles = re.findall(r'gauntlet/subagents\.md, "([^"]+)"', comment)
        numbers = re.findall(r"gauntlet/subagents\.md, section (\d+)", comment)
        self.assertTrue(titles or numbers, f"the comment of subagents.route does not point at {CORE}")
        sections = {h.split(". ", 1)[0]: (h.split(". ", 1)[1], body)
                    for h, body in chapters(kit_text(CORE)).items() if re.match(r"\d+\. ", h)}
        route = [n for n, (_, body) in sections.items() if "`subagents.route`" in body]
        self.assertEqual(len(route), 1, f"sections of {CORE} that give the key its values: {route}")
        for title in titles:
            self.assertEqual([n for n, (t, _) in sections.items() if t.startswith(title)], route, title)
        for number in numbers:
            self.assertEqual([number], route)

    def test_item_27_of_the_method_names_exactly_the_route_values_of_the_kit(self):
        values = sorted(property_values())
        # the method cites the route as «раздел 1.1, п. 27»: no item 27 is red, not a skip - tests/run.py counts
        # a skipped test as passed, and the values would go unchecked
        item = method_item("1.1", 27)
        self.assertIsNotNone(item, "section 1.1 of the method has no item 27 (the subagent route of revision 4.5)")
        self.assertIn("`subagents.route`", item, "item 27 of section 1.1 of the method does not name the key")
        # the values are what item 27 puts in backticks as a bare lowercase word, a role name (`checker`) aside
        named = sorted(set(re.findall(r"`([a-z]+)`", item)) - role_names())
        self.assertEqual(named, values, "the route values item 27 of the method names are not the key's")

    def test_frozen_vendors_are_refused_in_core_and_preserved_in_drafts(self):
        self.assertEqual(sorted(property_values()), ["agy", "ask", "grok", "own"])
        sec5 = core_section(5)
        flat_sec5 = re.sub(r"\s+", " ", sec5)
        self.assertIn("вендор заморожен (README репозитория, «Статусы вендоров»)", flat_sec5)
        self.assertIn("не из списка и не замороженное — как `ask`", flat_sec5)
        self.assertIn("`own`; `agy` и `grok` — если CLI установлен и отвечает", flat_sec5)
        self.assertIn("not in this list and not frozen = ask", re.sub(r"\s+", " ", re.sub(r"(?m)^#", " ", key_comment())))
        commands = {v: cmd for v, cmd in re.findall(r"(?ms)^\*\*[^*\n]+\*\* \(`([a-z]+)`[^\n]*\n```[^\n]*\n(.*?)^```", sec5)}
        self.assertEqual(sorted(commands), ["agy", "grok"])
        adapters = os.path.join(kit.REPO, "docs", "drafts", "round23", "adapters")
        expected = {
            "codex": ("**Codex CLI** (`codex`, сверено на 0.172.0):", "codex exec --sandbox read-only"),
            "kimi": ("**Kimi Code CLI** (`kimi`, сверено на 2.7.3):", "KIMI_MODEL_THINKING_EFFORT=max timeout 3600 kimi"),
            "qwen": ("**Qwen Code** (`qwen`, сверено на 0.28.4):", "qwen -p \"$(cat <карточка.md>)\" --model qwen4-max"),
        }
        for name, (header, snippet) in expected.items():
            with self.subTest(vendor=name):
                draft = kit.read(os.path.join(adapters, f"{name}.md"))
                self.assertIn("заморожен с 4.18.0, см. README репозитория", draft)
                self.assertIn("## Маршрут карточек (заморожен)", draft)
                frozen_sec = draft.split("## Маршрут карточек (заморожен)", 1)[1].split("\n## A.", 1)[0]
                self.assertIn(header, frozen_sec)
                self.assertIn(snippet, frozen_sec)



class PreCheckByRisk(unittest.TestCase):
    """Revision 4.15 (item 2.6 of the core, section 8.3 of the method): card 4.2 is skipped only when the registry of
    verified facts covers every claim - `docs_registry.py --verify` exits 0 and `--query` finds the fact with the
    coordinates the build resolved (`./gradlew dependencies`); `project.*` and `gate.java.version` of gauntletInfo are
    values written in gauntlet.properties, not versions of the build, and never count. The low risk class runs the code
    map (with symbol_map.py) and the critic as one checker card; the reviewer of the step checks the class."""

    def item_2_6(self):
        item = re.search(r"(?ms)^6\. \*\*Масштаб по риску\.\*\*(.*?)(?=^7\. )", core_section(2))
        self.assertIsNotNone(item, "section 2 of the core has no item 6 «Масштаб по риску»")
        return re.sub(r"\s+", " ", item.group(1))

    def test_card_4_2_is_skipped_only_on_verified_registry_entries_of_the_build_s_coordinates(self):
        item = self.item_2_6()
        for text in ("`--query`", "`./gradlew dependencies`", "`project.*` и `gate.java.version`",
                     "не засчитываются", "в журнал приёмки", "`--verify` всего реестра — уборка",
                     "пропуску 4.2 для других утверждений они не мешают"):
            self.assertIn(text, item)
        self.assertNotIn("`docs_registry.py --verify` с кодом `0`", item)
        card = re.sub(r"\s+", " ", core_section(4).split("### 4.3.", 1)[0].split("### 4.2.", 1)[1])
        self.assertIn("`--query`", card)
        self.assertIn("`--dependencies` из `./gradlew dependencies`", card)
        self.assertIn("`project.*` и `gate.java.version` не в счёт", card)
        self.assertIn("`--verify` всего реестра — уборка", card)
        self.assertIn("пропуску 4.2 для других утверждений они не мешают", card)
        self.assertNotIn("проходит `--verify` с кодом `0`", card)
        self.assertNotIn("подтверждённая через `docs_registry.py --query`, повторный запуск", card)

    def test_the_low_class_runs_the_map_and_the_critic_as_one_checker_card(self):
        item = self.item_2_6()
        low = item.split("*низкий*", 1)[1].split("*средний*", 1)[0]
        for text in ("без новых контрактов фреймворка", "не больше 5 файлов", "4.1 (с выводом `symbol_map.py`)",
                     "критик 4.3 — одной карточкой `checker`"):
            self.assertIn(text, low)
        self.assertIn("ревьюер шага проверяет классификацию", item)
        # the medium and the high class are as they were
        self.assertIn("*средний* — поведение со спецификацией: одно опровержение списком для несущих гарантий;", item)
        self.assertIn("плюс 4.9–4.11 по предмету, до трёх опровержений по группам.", item)

    def test_the_class_reaches_the_reviewer_who_checks_it(self):
        """The core says the reviewer of the step checks the classification: then the class and its reason must reach
        the reviewer (the session prompt of appendix D, step 7 of the kit's CLAUDE.md) and the role must check it."""
        reviewer = re.sub(r"\s+", " ", kit_text(os.path.join(AGENTS, "reviewer.md")))
        self.assertIn("**Risk class of the step** (given in your prompt with its reason", reviewer)
        self.assertIn("more than 5 files is misclassified", reviewer)
        prompt = re.sub(r"\s+", " ", kit.read(kit.METHOD).split("## Приложение D.", 1)[1])
        self.assertIn("- Класс риска шага: <низкий | средний | высокий> — <причина", prompt)
        claude = re.sub(r"\s+", " ", kit_text("gauntlet/PROCESS.md"))
        step_7 = claude.split("7. **Ревью.**", 1)[1].split("8. **Финал.**", 1)[0]
        self.assertIn("класс риска шага с причиной — в его промпт", step_7)
        self.assertIn("координатор пишет класс и причину в промпт сессии", self.item_2_6())

    def test_project_versions_are_reference_values_everywhere(self):
        """project.* of gauntletInfo are values written in gauntlet.properties: rule 12 and the cards 4.2 and 4.9 say
        so like item 2.6 does - none of them offers project.* as a version the build resolved."""
        claude = re.sub(r"\s+", " ", kit_text("gauntlet/PROCESS.md"))
        rule_12 = claude.split("12. **Сверяйся с официальной документацией версии из сборки**", 1)[1].split("13. **", 1)[0]
        self.assertIn("разрешённые версии — `./gradlew dependencies`", rule_12)
        self.assertIn("`project.*` в `gauntletInfo` — ориентиры из `gauntlet.properties`", rule_12)
        cards = re.sub(r"\s+", " ", core_section(4))
        card_4_2 = cards.split("### 4.2.", 1)[1].split("### 4.3.", 1)[0]
        self.assertIn("не `project.*` из `./gradlew gauntletInfo`: это ориентиры, записанные в `gauntlet.properties`", card_4_2)
        self.assertNotIn("вывод `./gradlew gauntletInfo` (`project.*`) или", card_4_2)
        card_4_9 = cards.split("### 4.9.", 1)[1].split("### 4.10.", 1)[0]
        self.assertIn("`project.*` — только ориентиры из `gauntlet.properties`", card_4_9)

    def test_the_method_names_the_same_rule(self):
        item = re.sub(r"\s+", " ", method_item("8.3", 2) or "")
        for text in ("`docs_registry.py`", "`--query`", "`./gradlew dependencies`",
                     "`project.*` и `gate.java.version`", "`--verify` всего реестра — уборка",
                     "пропуску 4.2 для других утверждений они не мешают",
                     "«низкий»", "одной карточкой `checker`", "ревьюер шага проверяет классификацию"):
            self.assertIn(text, item)
        self.assertNotIn("`--verify` с кодом 0", item)


class RolePolicyAndLoggedRuns(unittest.TestCase):
    """Revision 4.15: every role reads gauntlet/config/role-policy.md when the project has one - it only tightens the
    kit's rules -, and the gate runs of the hardener and of step 8 go through stop_gate.py --run-logged."""

    def test_every_role_reads_the_project_role_policy_and_the_stricter_rule_wins(self):
        for name in sorted(os.listdir(os.path.join(kit.kit(), AGENTS))):
            text = re.sub(r"\s+", " ", kit_text(os.path.join(AGENTS, name)))
            with self.subTest(role=name):
                self.assertIn("If `gauntlet/config/role-policy.md` exists, read it", text)
                self.assertIn("It can only tighten the kit's rules", text)
                self.assertIn("the stricter rule wins", text)
        reference = re.sub(r"\s+", " ", kit_text("gauntlet/REFERENCE.md"))
        self.assertIn("Правила для кодера (основной сессии) проект держит в своих `CLAUDE.md`", reference)
        self.assertNotIn("gauntlet/config/role-policy.md", kit.read(kit.BUNDLE).split("## Файлы", 1)[0])

    def test_the_hardener_and_step_8_run_the_gate_through_run_logged(self):
        hardener = re.sub(r"\s+", " ", kit_text(os.path.join(AGENTS, "hardener.md")))
        self.assertIn("--run-logged mutationGate --timeout 3300", hardener)
        self.assertNotIn("./gradlew mutationGate > /tmp/mutation-gate.log", hardener)
        claude = re.sub(r"\s+", " ", kit_text("gauntlet/PROCESS.md"))
        step_8 = claude.split("8. **Финал.**", 1)[1].split("### Отчёт", 1)[0]
        self.assertIn("--run-logged gauntlet --timeout 0", step_8)
        self.assertIn("`run_in_background`", step_8)
        self.assertIn("без циклов ожидания", step_8)
        self.assertIn("отчёт и PR — только после результата прогона", step_8)
        self.assertNotIn("ход не заканчивай до конца прогона", claude)
        self.assertNotIn("Ход не заканчивай, пока идёт прогон", claude)
        self.assertNotIn("./gradlew gauntlet --continue", step_8)
        reference = re.sub(r"\s+", " ", kit_text("gauntlet/REFERENCE.md"))
        self.assertIn("`run_in_background`", reference)
        self.assertNotIn("дождись его завершения до конца хода", reference)
        self.assertNotIn("Ход не заканчивай, пока идёт прогон гейтов", reference)
        self.assertIn("Qwen Code, `QWEN.md`", reference)
        self.assertIn("Лог — только файл вне репозитория", reference)
        self.assertIn("`sizing:` в строке статуса `SessionStart`", reference)
        core = re.sub(r"\s+", " ", kit_text(CORE))
        self.assertIn("по своему прогону `mutationGate` через `stop_gate.py --run-logged`", core)
        self.assertNotIn("по своему `./gradlew mutationGate`", core)
        method = kit.read(kit.METHOD)
        self.assertNotIn("< 24 КБ — без обрезки", method)
        self.assertNotIn("строго до 24 000 байт**", method)

    def test_the_boundary_of_what_goes_to_the_coordinator_is_as_it_was(self):
        claude = re.sub(r"\s+", " ", kit_text("gauntlet/PROCESS.md"))
        self.assertIn("«ответьте здесь» (выбор спецификации/критериев/рисков шага) или «переслать координатору» "
                      "(план вне шага, набор и allowlist'ы, соседние сервисы, долг вне шага, лимиты;", claude)


AGY_AGENTS = os.path.join("gauntlet", "adapters", "antigravity", "project", ".agents", "agents")


class BlindPanelLessons(unittest.TestCase):
    """Revision 4.20.0, item 4: blind-panel pair-1 rules in both adapters, cards 4.1/4.3, REFERENCE.md and properties."""

    def flat(self, rel):
        return re.sub(r"\s+", " ", kit_text(rel))

    def test_specifier_cards_4_1_and_4_3_and_string_length_convention(self):
        spec_cc = self.flat(os.path.join(AGENTS, "specifier.md"))
        spec_agy = self.flat(os.path.join(AGY_AGENTS, "specifier", "agent.md"))
        for needle in ("wrong JSON type", "empty string", "detail", "field name", "same key concurrently",
                       "retry after failure of the first", "code points", "unless the ТЗ states another unit",
                       "outside the BMP"):
            self.assertIn(needle, spec_cc)
        for needle in ("неверный JSON-тип", "пустая строка", "`detail` с именем поля", "тот же ключ одновременно",
                       "повтор после отказа первого", "кодовых точках", "если ТЗ не задаёт другую единицу", "вне BMP"):
            self.assertIn(needle, spec_agy)
        self.assertNotIn("с указанием, где имя поля", spec_agy)
        cards = re.sub(r"\s+", " ", core_section(4))
        card_4_1 = cards.split("### 4.1.", 1)[1].split("### 4.2.", 1)[0]
        card_4_3 = cards.split("### 4.3.", 1)[1].split("### 4.4.", 1)[0]
        mapper_agy = self.flat(os.path.join(AGY_AGENTS, "precheck-mapper", "agent.md"))
        critic_agy = self.flat(os.path.join(AGY_AGENTS, "precheck-critic", "agent.md"))
        for doc in (card_4_1, mapper_agy):
            for needle in ("JSON-типы", "detail", "длину строк", "если ТЗ не задаёт другую единицу"):
                self.assertIn(needle, doc)
        for doc in (card_4_3, critic_agy):
            for needle in ("ошибок полей", "гонок", "второго хранилища"):
                self.assertIn(needle, doc)
        ref = self.flat("gauntlet/REFERENCE.md")
        doc_sec = ref.split("### Документация модуля и эксплуатационные таблицы", 1)[1].split("### Закрытый", 1)[0]
        for needle in ("кодовых точках", "если ТЗ не задаёт другую единицу"):
            self.assertIn(needle, doc_sec)

    def test_two_stores_shared_files_and_thread_waiting_timings(self):
        props = kit_text(PROPERTIES)
        self.assertEqual(re.findall(r"(?m)^shared\.files=(.*)$", props), [""])
        m = re.search(r"(?m)((?:^#.*\n)+)^shared\.files=", props)
        self.assertIsNotNone(m)
        for needle in ("serialization", "money", "time"):
            self.assertIn(needle, m.group(1).lower())
        ref = self.flat("gauntlet/REFERENCE.md")
        self.assertIn("`shared.files`", ref)
        for needle in ("два хранилища", "сбоем второго", "компенсация, порядок операций или транзакция"):
            self.assertIn(needle, ref)
        rev_cc = self.flat(os.path.join(AGENTS, "reviewer.md"))
        rev_agy = self.flat(os.path.join(AGY_AGENTS, "reviewer", "agent.md"))
        hard_cc = self.flat(os.path.join(AGENTS, "hardener.md"))
        hard_agy = self.flat(os.path.join(AGY_AGENTS, "hardener", "agent.md"))
        for needle in ("two stores", "failure of the second", "compensation", "shared.files", "affected endpoints",
                       "Thread.sleep", "get(", "minor", "major"):
            self.assertIn(needle, rev_cc)
        for needle in ("два хранилища", "сбоем второго", "shared.files", "затронутых эндпоинтов",
                       "Thread.sleep", "get(", "minor", "major"):
            self.assertIn(needle, rev_agy)
        for needle in ("No `Thread.sleep`", "latches, barriers or Awaitility (with a timeout)", "get("):
            self.assertIn(needle, hard_cc)
        self.assertNotIn("minor", hard_cc)
        for needle in ("Никаких `Thread.sleep`", "защёлки, барьеры или Awaitility с таймаутом", "get("):
            self.assertIn(needle, hard_agy)
        self.assertNotIn("minor", hard_agy)


AGY_COORDINATOR = os.path.join("gauntlet", "adapters", "antigravity", "coordinator.md")


def flat(text):
    return re.sub(r"\s+", " ", text)


def method_start_of_series():
    """The paragraph «Старт по слову `coordinate`» of section 8.3 of the method, up to its numbered list."""
    section = kit.read(kit.METHOD).split("### 8.3.", 1)[1].split("### 8.4.", 1)[0]
    return flat(section.split("Старт по слову `coordinate`", 1)[1].split("\n1. ", 1)[0])


class Revision421(unittest.TestCase):
    """Revision 4.21.0 (docs/drafts/kit-4.21.0/contract.md, items 1-7): the coordinator's method and the roles."""

    def test_item_1_the_series_starts_with_a_scope_all_run_on_the_base(self):
        start = method_start_of_series()
        for text in ("`./gradlew gauntlet -Pgauntlet.scope=all`", "на голове основной ветки",
                     "`git worktree add ../verify <SHA>`", "шаг гигиены первым шагом серии", "«долг базы принят»",
                     "SHA и итог по гейтам", "`module=`", "для каждой охраняемой сборки", "`--module <m>`",
                     "по модулям", "код выхода 2 выбора модуля — ошибка команды, не красный гейт"):
            self.assertIn(text, start)
        agy = flat(kit_text(AGY_COORDINATOR)).split("## 1. Цикл одной задачи", 1)[0]
        for text in ('GAUNTLET_GRADLE_ARGS="-Pgauntlet.scope=all"', "--run-logged gauntlet --timeout 0",
                     "шаг гигиены первым шагом серии", "«долг базы принят»", "SHA и итогом по гейтам",
                     "`module=`", "для каждой охраняемой сборки", "`--module <m>`",
                     "по модулям", "код выхода 2 выбора модуля — ошибка команды, не красный гейт"):
            self.assertIn(text, agy)

    def test_item_2_the_coordinator_keeps_the_registry_from_step_1(self):
        cards = flat(core_section(4))
        card_4_2 = cards.split("### 4.2.", 1)[1].split("### 4.3.", 1)[0]
        card_4_4 = cards.split("### 4.4.", 1)[1].split("### 4.5.", 1)[0]
        self.assertIn("Координатор ведёт `verified-docs.md` с шага 1", card_4_2)
        self.assertIn("записывает в реестр при приёмке отчёта", card_4_2)
        self.assertIn("На шагах 2..N карточка 4.2 идёт только по утверждениям без `VALID`-записи", card_4_2)
        self.assertNotIn("Координатор может вести", card_4_2)
        self.assertIn("только по новым несущим утверждениям", card_4_4)
        item_2_6 = flat(core_section(2).split("6. **Масштаб по риску.**", 1)[1].split("\n7. ", 1)[0])
        for doc in (item_2_6, flat(method_item("8.3", 2) or "")):
            self.assertIn("ведёт с шага 1", doc)
            self.assertIn("только по утверждениям без `VALID`-записи", doc)
            self.assertIn("только по новым несущим утверждениям", doc)
        agy = flat(kit_text(AGY_COORDINATOR))
        for text in ("`verified-docs.md` (п. 4.2) ведёт координатор с шага 1", "при приёмке отчёта",
                     "только по утверждениям без `VALID`-записи", "только по новым несущим утверждениям",
                     "`--verify` всего реестра — уборка", "пропуску 4.2 для других утверждений они не мешают"):
            self.assertIn(text, agy)
        self.assertNotIn("`docs_registry.py --verify` с кодом `0`", agy)

    def test_item_3_the_session_echoes_the_task_line_and_the_coordinator_checks_it(self):
        prompt = flat(kit.read(kit.METHOD).split("## Приложение D.", 1)[1].split("## Приложение E.", 1)[0])
        intro = prompt.split("База — origin/", 1)[0]
        self.assertIn("строку «Задача: <тема>, оценка <N> ч» из раздела «Задача»", intro)
        self.assertIn("## Задача (Jira согласована, оценка <N> ч; заново не пиши)", prompt)
        item_4 = flat(method_item("8.3", 4) or "")
        for text in ("«Задача: <тема>, оценка <N> ч»", "сверяет", "промпт не дошёл", "передать промпт заново"):
            self.assertIn(text, item_4)
        agy = flat(kit_text(AGY_COORDINATOR))
        cycle = agy.split("## 1. Цикл одной задачи", 1)[1].split("## 2.", 1)[0]
        for text in ("«Задача: <тема>, оценка <N> ч»", "промпт не дошёл", "передать промпт заново"):
            self.assertIn(text, cycle)
        self.assertIn("строка «Задача: <тема>, оценка <N> ч» остаётся рядом с ним", agy.split("## 4.", 1)[1])

    def test_item_4_a_card_never_edits_tracked_files_and_hands_a_patch(self):
        rule_6 = flat(core_section(1).split("6. **Без правок", 1)[1].split("\n7. ", 1)[0])
        card_4_4 = flat(core_section(4)).split("### 4.4.", 1)[1].split("### 4.5.", 1)[0]
        refuter = flat(kit_text(os.path.join(AGY_AGENTS, "precheck-refuter", "agent.md")))
        for doc in (rule_6, card_4_4, refuter):
            self.assertIn("не правит отслеживаемые файлы", doc)
            self.assertIn("`diff -u`", doc)
            self.assertIn("`git apply`", doc)
        self.assertIn("ни в рабочем дереве, ни в копии", rule_6)
        checker = flat(kit_text(os.path.join(AGENTS, "checker.md")))
        for text in ("You never edit a tracked file", "`diff -u`", "`git apply`"):
            self.assertIn(text, checker)

    def test_item_5_the_hardener_exits_fast_on_a_green_start(self):
        cc = flat(kit_text(os.path.join(AGENTS, "hardener.md")))
        self.assertIn("**Fast exit on a green start.**", cc)
        fast = cc.split("**Fast exit on a green start.**", 1)[1].split("## Rules", 1)[0]
        for text in ("If your first `mutationGate` run is clean (0 `SURVIVED`, 0 `NO_COVERAGE`, 0 `RUN_ERROR`) "
                     "and your first `gherkinMutation` run prints `Gherkin mutation: OK` with no `GHERKIN LOOKUP` line",
                     "step definitions of the changed features", "every parameter is used", "rule 7",
                     "latches or Awaitility, no `Thread.sleep`", "no manual hunt for mutants"):
            self.assertIn(text, fast)
        agy = flat(kit_text(os.path.join(AGY_AGENTS, "hardener", "agent.md")))
        self.assertIn("**Быстрый выход при зелёном старте.**", agy)
        fast = agy.split("**Быстрый выход при зелёном старте.**", 1)[1].split(" 6. ", 1)[0]
        for text in ("Если первый `mutationGate` чистый (0 `SURVIVED`, 0 `NO_COVERAGE`, 0 `RUN_ERROR`) "
                     "и первый `gherkinMutation` даёт `Gherkin mutation: OK` без строк `GHERKIN LOOKUP`",
                     "step-определения изменённых фич", "каждый параметр используется", "правило 7",
                     "защёлки или Awaitility, без `Thread.sleep`", "Ручной поиск мутантов сверх этого не нужен"):
            self.assertIn(text, fast)

    def test_item_6_a_second_reviewer_of_another_model_is_recommended_for_the_high_class(self):
        item_2_6 = flat(core_section(2).split("6. **Масштаб по риску.**", 1)[1].split("\n7. ", 1)[0])
        for text in ("Второго ревьюера другой модели", "для шагов класса «высокий»", "— включить",
                     "для «низкий» и «средний» — по решению человека, по умолчанию без него", "Решение человека — в плане",
                     "внешний ревьюер на PR"):
            self.assertIn(text, item_2_6)
        turbo = flat(kit_text(CORE).split("### Режим Турбо", 1)[1].split("## 6.", 1)[0])
        self.assertIn("рекомендует его по классу риска (п. 2.6) — для «высокий» включить", turbo)
        self.assertIn("Турбо: on (grok, reviewer=on|off) | off", turbo)
        self.assertIn("только при `reviewer=on` из промпта", turbo)
        self.assertIn("`Турбо: on (grok, reviewer=off)`", turbo)
        prompt = flat(kit.read(kit.METHOD).split("## Приложение D.", 1)[1].split("## Приложение E.", 1)[0])
        self.assertIn("- Турбо: on (grok, reviewer=on|off) | off", prompt)
        item_32 = flat(method_item("1.1", 32) or "")
        item_2 = flat(method_item("8.3", 2) or "")
        for doc in (item_32, item_2):
            self.assertIn("для шагов класса «высокий»", doc)
            self.assertIn("по умолчанию без него", doc)
            self.assertIn("внешний ревьюер на PR", doc)
        agy = flat(kit_text(AGY_COORDINATOR)).split("## 1. Цикл одной задачи", 1)[1].split(" 3. ", 1)[0]
        self.assertIn("для шага класса «высокий» рекомендуй человеку внешнего ревьюера на PR", agy)

    def test_item_7_invisible_characters_are_named_by_code_and_inserted_from_a_script(self):
        env = flat(kit_text("gauntlet/REFERENCE.md").split("## 1. ", 1)[1].split("## 2. ", 1)[0])
        backslash = chr(92)
        for text in ("невидимый или спорный символ называй кодом (`U+00A0`)", "вставляй из скрипта",
                     "`chr(0x00A0)`", "`'" + backslash * 2 + "u00A0'`", "`od -c`",
                     "`grep -P '" + backslash + "x{00A0}'`"):
            self.assertIn(text, env)
        self.assertNotIn(chr(0xA0), kit_text("gauntlet/REFERENCE.md"))


class Revision422WaitingProseTest(unittest.TestCase):
    """Revision 4.22.0, item 1: background --run-logged waiting rules in CLAUDE.md, REFERENCE.md and hardener.md."""

    def test_claude_md_reference_and_hardener_state_waiting_rules(self):
        claude = re.sub(r"\s+", " ", kit_text("gauntlet/PROCESS.md"))
        for needle in ("`run_in_background`", "`nohup`", "`&`", "основной агент: закончи ход",
                       "сабагент ждёт свой прогон, не заканчивая ход", "уведомления",
                       "`tail -F`", "`sleep`", "`specifier`, `hardener`, `reviewer` — на переднем плане",
                       "отчёт и PR — только после результата прогона"):
            self.assertIn(needle, claude)
        ref = re.sub(r"\s+", " ", kit_text("gauntlet/REFERENCE.md").split("## 1. ", 1)[1].split("## 2. ", 1)[0])
        for needle in ("`run_in_background`", "`nohup`", "`tail -F | grep`", "`sleep`",
                       "на переднем плане: результат приходит в том же вызове",
                       "`exit code:`", "в выводе самой фоновой задачи",
                       "Итог шага (коммит финала, отчёт, PR, «готово») — только после результата прогона.",
                       "не больше `3` раз на одном дереве", "отпуски считаются по сессии и дереву",
                       "на другом дереве счёт начинается с `1`", "и конец прогона счёт не сбрасывают",
                       "`CLAUDE_ENV_FILE`", "`session_id`",
                       "хук проверяет дерево обычным путём", "засчитывает зелёный результат этого дерева",
                       "иначе запускает Gradle сам", "Сообщение отпуска говорит то же и Gradle не обещает.",
                       "`NOT done`", "дождаться результата прогона всё равно нужно"):
            self.assertIn(needle, ref)
        self.assertGreaterEqual(ref.count("`--max-attempts`"), 2)
        self.assertNotIn("удерживает ход до конца прогона", ref)
        self.assertNotIn("счётчик сбрасывают", ref)             # 11.1: no green result ends the count of releases
        self.assertNotIn("или свой прогон Gradle", ref)         # 11.3: a green result of the tree counts first
        hardener = re.sub(r"\s+", " ", kit_text(os.path.join(AGENTS, "hardener.md")))
        for needle in ("do not end your turn while it runs", "`--max-attempts`", "2 for `hardener`",
                       "`NOT done`", "still must wait for the run's result",
                       "`run_in_background`", "`nohup`", "`exit code:`", "not to the Gradle log"):
            self.assertIn(needle, hardener)
        self.assertNotIn("until the run ends", hardener)
        app_c = re.sub(r"\s+", " ", kit.read(kit.METHOD).split("## Приложение C.", 1)[1].split("## Приложение D.", 1)[0])
        self.assertNotIn("Фоновый прогон дожидаться до конца хода либо запускать в копии рабочего дерева", app_c)
        for needle in ("`stop_gate.py --run-logged`", "`run_in_background`", "блокировку файла живости"):
            self.assertIn(needle, app_c)

    def test_reference_names_the_busy_liveness_file_and_the_live_pid_as_two_checks(self):
        # contract 9.3.3: the hook does not find out who holds the liveness file. It checks that the file is busy, and
        # - apart from that - that the process of the turn mark is alive; the text said the one held the other.
        ref = re.sub(r"\s+", " ", kit_text("gauntlet/REFERENCE.md").split("## 1. ", 1)[1].split("## 2. ", 1)[0])
        for needle in ("только когда сошлись отдельные проверки: файл живости модуля занят (кто держит блокировку, хук "
                       "не устанавливает), процесс с `pid` из метки очереди `.turn` жив, задача в метке связана с "
                       "задачей хука, а сессия в метке",):
            self.assertIn(needle, ref)
        self.assertNotIn("держит живой процесс из метки", ref)

    def test_reference_human_files_section_mentions_inline_code_and_variable_paths(self):
        sec3 = re.sub(r"\s+", " ", kit_text("gauntlet/REFERENCE.md").split("### Файлы человека", 1)[1].split("### ", 1)[0])
        for needle in ("`python3 -c`", "`node -e`", "`ruby -e`", "`python3 - <<EOF`",
                       "`Read`", "`Grep`", "`Write`", "`Edit`", "переменную или подстановку"):
            self.assertIn(needle, sec3)

    def test_reference_states_the_limit_of_the_guard_without_examples(self):
        # contract 9.4.4, 10.6 and 11.10.2: how the guard knows a write (by closed lists of programs), what it refuses,
        # what the text match catches, what it does not see (a path made when the line runs, code that runs later),
        # and what stands behind it - with what that check sees and what it does not
        sec3 = re.sub(r"\s+", " ", kit_text("gauntlet/REFERENCE.md").split("### Файлы человека", 1)[1].split("### ", 1)[0])
        limit = sec3.split("- Запись guard узнаёт по имени команды.", 1)
        self.assertEqual(len(limit), 2, sec3)
        limit = limit[1].split(" - ", 1)[0]
        for needle in ("Имя команды, собранное подстановкой, переменной, раскрытием фигурных скобок или шаблоном, — отказ "
                       "всем ролям", "имя команды пиши целиком", "Путь записи из переменной или подстановки guard не раскрывает",
                       "сверяет текст команды и ловит только явно названные охраняемые пути", "путь записи пиши целиком",
                       "Путь, собранный при исполнении из частей без явного охраняемого имени, guard не видит",
                       "проверка CI `gauntlet kit unchanged`",
                       # 11.10.2 (Astra 24): the two limits of contract 10.9.3 and what the CI check covers
                       "Имена он берёт из закрытых списков программ", "программу, которой в списках нет, записью он не считает",
                       "Отложенный код", "guard не разбирает", "она видит файлы набора и агентных инструментов в pull request'е",
                       "(`gauntlet/README.md`, раздел 5)", "не домашние настройки агентов и Gradle",
                       "не состояние гейта в `build/`"):
            self.assertIn(needle, limit)
        # no examples: the only code in the statement is the name of the CI check, the document that describes it and
        # the directory of the gate's state
        self.assertEqual(re.findall(r"`[^`]*`", limit), ["`gauntlet kit unchanged`", "`gauntlet/README.md`", "`build/`"])
        self.assertNotIn("$", limit)


if __name__ == "__main__":
    unittest.main()
