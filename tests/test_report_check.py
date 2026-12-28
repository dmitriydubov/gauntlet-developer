"""gauntlet/tools/report_check.py: the mechanical check of a subagent report (gauntlet/subagents.md, 2.2 and 3).

A coordinator that spot-checks one claim of a report catches a faked one with probability about 1/k. The tool checks
every quote against the file at the report's revision and, with --run, re-runs every command it can prove read-only
and compares the exit code and the quoted output lines; anything it cannot prove read-only it refuses to re-run and
says why, and then its exit code is 3, not 0. These tests build a small git repository, write reports against it
and check that genuine evidence passes, fabricated evidence fails - a number that is only a part of the real one
too («1» of «12») - the shape of section 3 is enforced, the allowlist accepts and rejects what it should, a re-run
leaves the repository byte for byte as it was, the lines of a file outside the repository are never printed, and
the SubagentStop hook sends a bad report back twice and then lets the subagent stop.
"""
import ast
import collections
import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

import kit

ORDER = """package shop;

class Order {
    int total(int a, int b) {
        return a + b;
    }
}
"""
# a line that itself holds "» «": the groups of a quote are split there and merged back when only that matches
RULE = "Причины: «нет доступа» «вне карточки» и «исчерпан бюджет».\nДругих нет.\n"
LIST = "b\na\nb\nb\n"
GENUINE_FILE = ("   - файл: `src/Order.java:4` «int total(int a, int b) {» «return a + b;»")
REFUTED = "   - опровергло бы: другой метод считает сумму; проверено: `src/Order.java:5` → «return a + b;»"
SECRET = "nexusPassword=S3CR3T-TOKEN"


def tool():
    path = os.path.join(kit.kit(), "gauntlet", "tools", "report_check.py")
    assert os.path.isfile(path), f"the kit has no gauntlet/tools/report_check.py: {path}"
    return path


_module = {}


def module():
    """report_check.py imported (for the allowlist table) without leaving bytecode in the kit."""
    if "m" not in _module:
        spec = importlib.util.spec_from_file_location("report_check", tool())
        m = importlib.util.module_from_spec(spec)
        saved, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        try:
            spec.loader.exec_module(m)
        finally:
            sys.dont_write_bytecode = saved
        _module["m"] = m
    return _module["m"]


def report(rev, claims, unchecked=("- Живой прогон сборки — вне карточки — сборку гоняет сессия задачи",),
           coverage="2 из 2", tail=("- вопросов нет",), header=None, sections=None):
    """A section-3 report: the header, the five sections, the given claims and «Не проверено» items."""
    header = header or (f"## Карточка 4.1, карта кода; ревизия {rev}; модель test-model, max; "
                        f"лимит среды: не достигнут")
    parts = {"Итог": ["Сумма считается в одном месте."],
             "Проверено": list(claims),
             "Найдено сверх карточки": [],
             "Не проверено": list(unchecked),
             "Вопросы и риски для координатора": list(tail)}
    lines = [header]
    for name in sections or ["Итог", "Проверено", "Найдено сверх карточки", "Не проверено",
                             "Вопросы и риски для координатора"]:
        title = f"Проверено (покрытие: {coverage} по чек-листу; сверх карточки: 0)" if name == "Проверено" else name
        lines.append("## " + title)
        lines += parts[name]
    return "\n".join(lines) + "\n"


def tail_of(lines):
    return ("- вопросов нет", *lines)


def tree_digest(root):
    """Every byte and every name under the directory, .git included: a re-run must change nothing."""
    h = hashlib.sha256()
    for base, dirs, files in sorted(os.walk(root)):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(base, name)
            h.update(os.path.relpath(path, root).encode())
            st = os.lstat(path)
            h.update(str(st.st_mtime_ns).encode())
            with open(path, "rb") as f:
                h.update(f.read())
    return h.hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="report-check-test-")
        self.repo = os.path.join(self.tmp, "repo")
        kit.write(os.path.join(self.repo, "src", "Order.java"), ORDER)
        kit.write(os.path.join(self.repo, "docs", "rule.md"), RULE)
        kit.write(os.path.join(self.repo, "data", "list.txt"), LIST)
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.commit("base")
        self.sha = self.git("rev-parse", "HEAD").strip()
        self.counter = 0

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def git(self, *args):
        r = subprocess.run(["git", *args], cwd=self.repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        return r.stdout

    def commit(self, message):
        self.git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m",
                 message)

    def add(self, path, text):
        """Commits one more file; the new revision."""
        kit.write(os.path.join(self.repo, path), text)
        self.git("add", "-A")
        self.commit("add " + path)
        return self.git("rev-parse", "HEAD").strip()

    def check(self, text, *args, cwd=None, timeout=None, env=None):
        """(exit code, stdout, stderr) of report_check.py on the report text (written outside the repository). `env`:
        variables the tool gets whatever the environment of the tests has - LC_ALL=C where a test reads a message of
        Git, which Git translates."""
        self.counter += 1
        path = kit.write(os.path.join(self.tmp, f"report-{self.counter}.md"), text)
        r = subprocess.run([sys.executable, tool(), "--repo", self.repo, *args, path], cwd=cwd or self.tmp,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", **(env or {})))
        return r.returncode, r.stdout, r.stderr

    def assert_code(self, result, code, *needles):
        self.assertEqual(result[0], code, result[1] + result[2])
        for needle in needles:
            self.assertIn(needle, result[1] + result[2])

    def claim(self, number, body, cls="гарантия", evidence=(GENUINE_FILE,)):
        return [f"{number}. {body} [{cls}]", *evidence]


class QuoteTest(Base):
    def test_genuine_quotes_pass(self):
        claims = self.claim(1, "Сумма считается в total", "гарантия, несущее", (GENUINE_FILE, REFUTED)) + \
            self.claim(2, "Правило называет три причины", "гарантия",
                       ("   - файл: `docs/rule.md:1` «Причины: «нет доступа» «вне карточки» и «исчерпан бюджет».» "
                        "«Других нет.»",))
        self.assert_code(self.check(report(self.sha, claims)), 0, "совпало 3", "расхождений нет")

    def test_fabricated_quote_fails(self):
        claims = self.claim(1, "Сумма считается с налогом", evidence=(
            "   - файл: `src/Order.java:5` «return a + b + tax;»",))
        self.assert_code(self.check(report(self.sha, claims)), 1, "РАСХОЖДЕНИЕ src/Order.java:5", "цитаты нет")

    def test_quote_of_two_lines_in_one_group_fails(self):
        # each group is one source line: two lines glued into one group are not a quote of any line
        claims = self.claim(1, "Сумма", evidence=(
            "   - файл: `src/Order.java:4` «int total(int a, int b) { return a + b;»",))
        self.assert_code(self.check(report(self.sha, claims)), 1, "РАСХОЖДЕНИЕ")

    def test_shift_of_two_lines_is_a_correction(self):
        claims = self.claim(1, "Сумма", evidence=("   - файл: `src/Order.java:3` «return a + b;»",))
        self.assert_code(self.check(report(self.sha, claims)), 0, "ПОПРАВКА src/Order.java:3",
                         "цитата на строке 5, а не 3")

    def test_shift_back_of_two_lines_is_a_correction_too(self):
        # the stated line is below the real one: a genuine quote with a miscounted line stays a correction
        claims = self.claim(1, "Сумма", evidence=("   - файл: `src/Order.java:7` «return a + b;»",))
        self.assert_code(self.check(report(self.sha, claims)), 0, "ПОПРАВКА src/Order.java:7",
                         "цитата на строке 5, а не 7")

    def test_shift_of_three_lines_is_a_mismatch(self):
        claims = self.claim(1, "Сумма", evidence=("   - файл: `src/Order.java:2` «return a + b;»",))
        self.assert_code(self.check(report(self.sha, claims)), 1, "цитата есть на строке 5, а не 2")

    def test_groups_must_be_consecutive_lines(self):
        claims = self.claim(1, "Сумма", evidence=("   - файл: `src/Order.java:3` «class Order {» «return a + b;»",))
        self.assert_code(self.check(report(self.sha, claims)), 1, "РАСХОЖДЕНИЕ")

    def test_quote_is_read_at_the_revision_not_from_the_working_tree(self):
        kit.write(os.path.join(self.repo, "src", "Order.java"), ORDER.replace("a + b", "a - b"))
        claims = self.claim(1, "Сумма", evidence=("   - файл: `src/Order.java:5` «return a + b;»",))
        self.assert_code(self.check(report(self.sha, claims)), 0, "совпало 1")
        self.assert_code(self.check(report("«рабочее дерево»", claims)), 1, "цитаты нет в файле")

    def test_absolute_path_inside_the_repository_is_read_at_the_revision(self):
        path = kit.write(os.path.join(self.repo, "src", "Order.java"), ORDER.replace("a + b", "a - b"))
        claims = self.claim(1, "Сумма", evidence=(f"   - файл: `{path}:5` «return a - b;»",))
        self.assert_code(self.check(report(self.sha, claims)), 1, "цитаты нет на ревизии")
        claims = self.claim(1, "Сумма", evidence=(f"   - файл: `{path}:5` «return a + b;»",))
        self.assert_code(self.check(report(self.sha, claims)), 0, "совпало 1")

    def test_missing_file_is_a_mismatch(self):
        claims = self.claim(1, "Сумма", evidence=("   - файл: `src/Missing.java:1` «class Missing»",))
        self.assert_code(self.check(report(self.sha, claims)), 1, "нет файла src/Missing.java")

    def test_line_zero_is_a_shape_error(self):
        claims = self.claim(1, "Сумма", evidence=("   - файл: `src/Order.java:0` «package shop;»",))
        self.assert_code(self.check(report(self.sha, claims)), 1, "номер строки 0 - строки считаются с 1")

    def test_omission_inside_a_group_and_whitespace_do_not_count(self):
        claims = self.claim(1, "Сумма", evidence=("   - файл: `src/Order.java:4` «int   total(int a, … {»",))
        self.assert_code(self.check(report(self.sha, claims)), 0, "совпало 1")

    def test_fragments_of_a_group_keep_their_order(self):
        claims = self.claim(1, "Сумма", evidence=("   - файл: `src/Order.java:4` «b) {… int total(»",))
        self.assert_code(self.check(report(self.sha, claims)), 1, "РАСХОЖДЕНИЕ src/Order.java:4")

    def test_part_of_a_line_does_not_cut_a_number_or_a_word(self):
        # «retries=3» is not a part of «retries=30»: a lost digit is "another number" (2.7), not a quote; a part
        # that ends where a word or a number ends is one, and "…" at an end says the cut is meant
        sha = self.add("conf/app.properties", "client.retries=30\nstarted 2026-11-24 12:30:01\nSpring Boot 4.0.7\n"
                                              "int subtotal(int a)\n")
        cases = [(1, "«client.retries=3»", 1), (1, "«retries=30»", 0), (1, "«client.retries=3…»", 0),
                 (1, "«client.…=3»", 1), (1, "«client.…=30»", 0), (2, "«12:30»", 0), (2, "«2026-11-2»", 1),
                 (3, "«Spring Boot 4.0»", 0), (3, "«Boot 4.0.7»", 0), (4, "«total(int a)»", 1),
                 (4, "«…total(int a)»", 0), (4, "«otal(int … a)»", 1), (4, "«int sub»", 1)]
        for line, quote, code in cases:
            with self.subTest(quote=quote):
                claims = self.claim(1, "Настройка", evidence=(f"   - файл: `conf/app.properties:{line}` {quote}",))
                self.assert_code(self.check(report(sha, claims)), code)

    def test_bare_ellipsis_groups_quote_nothing(self):
        for quote in ("«…»", "«…» «…»"):
            with self.subTest(quote=quote):
                claims = self.claim(1, "Сумма", evidence=(f"   - файл: `src/Order.java:4` {quote}",))
                self.assert_code(self.check(report(self.sha, claims)), 1, "группы «…» без текста")
        # «…» between two quoted lines skips one line, as before
        claims = self.claim(1, "Сумма", evidence=(
            "   - файл: `src/Order.java:4` «int total(int a, int b) {» «…» «}»",))
        self.assert_code(self.check(report(self.sha, claims)), 0, "совпало 1")

    def test_empty_group_quotes_only_an_empty_line(self):
        claims = self.claim(1, "Сумма", evidence=("   - файл: `src/Order.java:2` «»",))
        self.assert_code(self.check(report(self.sha, claims)), 0, "совпало 1")
        claims = self.claim(1, "Сумма", evidence=("   - файл: `src/Order.java:5` «»",))
        self.assert_code(self.check(report(self.sha, claims)), 1, "РАСХОЖДЕНИЕ src/Order.java:5")
        # a trailing newline is a line terminator, not an extra empty line at EOF (nor within SHIFT of the last lines)
        sha = self.add("src/Tight.java", "alpha\x0cheader\nbeta\ngamma\n")
        for line in (1, 2, 3, 4):
            with self.subTest(line=line):
                claims = self.claim(1, "Плотное", evidence=(f"   - файл: `src/Tight.java:{line}` «»",))
                self.assert_code(self.check(report(sha, claims)), 1, f"РАСХОЖДЕНИЕ src/Tight.java:{line}")
        # form feed inside line 1 does not split it and shift line 2
        claims = self.claim(1, "Плотное", evidence=("   - файл: `src/Tight.java:2` «beta»",))
        self.assert_code(self.check(report(sha, claims)), 0, "совпало 1", "с поправкой 0")

    def test_file_outside_the_repository_is_read_on_disk(self):
        outside = kit.write(os.path.join(self.tmp, "vendor", "CHANGELOG.md"), "# 1.2\n- Added auto mode\n")
        claims = self.claim(1, "Режим добавлен в 1.2", evidence=(f"   - файл: `{outside}:2` «- Added auto mode»",))
        self.assert_code(self.check(report(self.sha, claims)), 0, "совпало 1")
        claims = self.claim(1, "Режим добавлен в 1.2", evidence=(f"   - файл: `{outside}:2` «- Added manual mode»",))
        self.assert_code(self.check(report(self.sha, claims)), 1, "вне репозитория, прочитан с диска")

    def test_lines_of_a_file_outside_the_repository_are_never_printed(self):
        outside = kit.write(os.path.join(self.tmp, "home", ".gradle", "gradle.properties"),
                            f"org.gradle.jvmargs=-Xmx2g\n{SECRET}\n")
        claims = self.claim(1, "Память сборки", evidence=(f"   - файл: `{outside}:2` «org.gradle.jvmargs=-Xmx4g»",))
        result = self.check(report(self.sha, claims))
        self.assert_code(result, 1, "цитаты нет в файле;",
                         f"на деле: {outside} - вне репозитория, содержимое не выводится")
        self.assertNotIn("S3CR3T", result[1] + result[2])
        code, out, err = self.check(report(self.sha, claims), "--json")
        self.assertNotIn("S3CR3T", out + err)
        quote = json.loads(out)["quotes"][0]
        self.assertEqual((code, quote["outside_repository"], quote["found"]), (1, True, []))

    def test_fifo_device_and_directory_are_mismatches_not_hangs(self):
        # a FIFO nobody writes to would hang the check, /dev/zero would eat the memory (/dev/null stands for the
        # devices here: reading it is harmless if the check regresses)
        fifo = os.path.join(self.tmp, "fifo")
        os.mkfifo(fifo)
        for path, why in ((fifo, "не обычный файл"), ("/dev/null", "устройство или файл ядра"),
                          (self.tmp, "не обычный файл")):
            with self.subTest(path=path):
                claims = self.claim(1, "Сумма", evidence=(f"   - файл: `{path}:1` «x»",))
                self.assert_code(self.check(report(self.sha, claims), timeout=30), 1, why)

    def test_big_file_on_disk_is_not_read_whole(self):
        m = module()
        saved, m.FILE_LIMIT = m.FILE_LIMIT, 10
        try:
            loaded = m.Repo(self.repo).load_disk(kit.write(os.path.join(self.tmp, "big.txt"), "x" * 20 + "\n"))
        finally:
            m.FILE_LIMIT = saved
        self.assertEqual((loaded.lines, loaded.why), (None, "файл больше 0 МБ - не читается"))

    def test_relative_path_out_of_the_repository_is_read_on_disk(self):
        kit.write(os.path.join(self.tmp, "sibling", "B.java"), "class B {}\n")
        claims = self.claim(1, "B пуст", evidence=("   - файл: `../sibling/B.java:1` «class B {}»",))
        self.assert_code(self.check(report(self.sha, claims)), 0, "вне репозитория (с диска, без ревизии) 1")
        claims = self.claim(1, "B пуст", evidence=("   - файл: `../sibling/B.java:1` «class C {}»",))
        self.assert_code(self.check(report(self.sha, claims)), 1, "цитаты нет в файле")

    def test_quote_in_a_worktree_copy_is_read_at_the_revision(self):
        # the external route's copy: git worktree add --detach <copy> <revision>
        copy = os.path.join(self.tmp, "copy")
        self.git("worktree", "add", "-q", "--detach", copy, self.sha)
        path = os.path.join(copy, "src", "Order.java")
        claims = self.claim(1, "Сумма", evidence=(f"   - файл: `{path}:5` «return a + b;»",))
        self.assert_code(self.check(report(self.sha, claims)), 0, "совпало 1")
        kit.write(path, ORDER.replace("a + b", "a * b"))          # the copy edited after the revision
        claims = self.claim(1, "Сумма", evidence=(f"   - файл: `{path}:5` «return a * b;»",))
        self.assert_code(self.check(report(self.sha, claims)), 1, "цитаты нет на ревизии")
        kit.write(os.path.join(copy, "build", "out.txt"), "BUILD OK\n")       # a file the revision does not have
        claims = self.claim(1, "Сборка", evidence=(f"   - файл: `{copy}/build/out.txt:1` «BUILD OK»",))
        self.assert_code(self.check(report(self.sha, claims)), 0, "совпало 1")

    def test_fenced_examples_are_not_evidence_or_sections(self):
        tail = ("Пример формата:", "```", "## Итог", "   - файл: `src/Order.java:1` «выдумано»", "```")
        self.assert_code(self.check(report(self.sha, self.claim(1, "Сумма"), tail=tail)), 0, "Цитаты: 1;")

    def test_fences_are_read_by_the_rules_of_commonmark(self):
        # review of PR #25: a line `~~~` inside a ``` block closed it, and ```json``` at the start of a line (inline
        # code) opened a block that never ended - the headings after it were not seen and a right report was refused
        tilde = ("Пример формата:", "```markdown", "~~~", "## Итог", "   - файл: `src/Order.java:1` «выдумано»", "```")
        self.assert_code(self.check(report(self.sha, self.claim(1, "Сумма"), tail=tail_of(tilde))), 0, "Цитаты: 1;")
        longer = ("````", "```", "## Итог", "   - файл: `src/Order.java:1` «выдумано»", "````")
        self.assert_code(self.check(report(self.sha, self.claim(1, "Сумма"), tail=tail_of(longer))), 0, "Цитаты: 1;")
        inline = report(self.sha, self.claim(1, "Сумма")).replace(
            "Сумма считается в одном месте.\n", "```json``` в ответе не менялся: сумма считается в одном месте.\n")
        self.assert_code(self.check(inline), 0, "Цитаты: 1;")
        # a closing fence with a tail closes nothing: the block runs on, to its real end
        tailed = ("```", "## Итог", "``` и дальше", "   - файл: `src/Order.java:1` «выдумано»", "```")
        self.assert_code(self.check(report(self.sha, self.claim(1, "Сумма"), tail=tail_of(tailed))), 0, "Цитаты: 1;")

    def test_evidence_outside_the_claims_is_checked_too(self):
        text = report(self.sha, self.claim(1, "Сумма")).replace(
            "## Найдено сверх карточки\n",
            "## Найдено сверх карточки\n- Налог в total\n   - файл: `src/Order.java:5` «return a + b + tax;»\n")
        self.assert_code(self.check(text), 1, "РАСХОЖДЕНИЕ src/Order.java:5")

    def test_refutation_quote_is_checked_too(self):
        claims = self.claim(1, "Сумма", "гарантия, несущее", (GENUINE_FILE, REFUTED.replace("a + b", "a * b")))
        self.assert_code(self.check(report(self.sha, claims)), 1, "опровергло бы", "РАСХОЖДЕНИЕ src/Order.java:5")

    def test_refutation_result_in_words_goes_without_guillemets(self):
        refuted = "   - опровергло бы: налог в total; проверено: `src/Order.java:5` → «налога в сумме нет»"
        claims = self.claim(1, "Сумма", "гарантия, несущее", (GENUINE_FILE, refuted))
        self.assert_code(self.check(report(self.sha, claims)), 1, "пересказ результата - без «»")
        in_words = refuted.replace("«", "").replace("»", "")
        claims = self.claim(1, "Сумма", "гарантия, несущее", (GENUINE_FILE, in_words))
        self.assert_code(self.check(report(self.sha, claims)), 0, "в свободной форме (сверить вручную): 1")

    def test_rev_option_checks_another_revision(self):
        kit.write(os.path.join(self.repo, "src", "Order.java"), ORDER.replace("a + b", "b + a"))
        self.git("add", "-A")
        self.commit("swap")
        moved = self.git("rev-parse", "HEAD").strip()
        claims = self.claim(1, "Сумма", evidence=("   - файл: `src/Order.java:5` «return a + b;»",))
        self.assert_code(self.check(report(self.sha, claims)), 0)
        self.assert_code(self.check(report(self.sha, claims), "--rev", moved), 1, "цитаты нет")
        self.assert_code(self.check(report(self.sha, claims), "--rev", "no-such-revision"), 2,
                         "--rev no-such-revision")
        # an empty variable in the receiver's script is an error, not the header's revision
        self.assert_code(self.check(report(self.sha, claims), "--rev", ""), 2, "--rev пуст")

    def test_unknown_revision_in_the_header_fails(self):
        claims = self.claim(1, "Сумма")
        self.assert_code(self.check(report("0123456789abcdef0123456789abcdef01234567", claims)), 1,
                         "ревизии 0123456789abcdef0123456789abcdef01234567 нет")


class CardReviewReport(Base):
    """5.4.0, contract section 8: the report of the card review (subagents.md, 4.14) quotes the task card, which lies as
    a file in the coordinator's branch - report_check.py checks those quotes against the file at the revision."""

    CARD = ("# Карточка задачи: выгрузка заказов\n\n## Критерии приёмки\n\n"
            "- AC-1: выгрузка отдаёт 1000 заказов одним ответом.\n\n## Риски\n\n"
            "- `risk-limits`: отказ заранее, класс к выгрузке не относится.\n")
    LIMIT = "server.max-page-size=500\n"

    def card_review(self, rev, card_quote="«AC-1: выгрузка отдаёт 1000 заказов одним ответом.»"):
        claims = (self.claim(1, "Критерий AC-1 противоречит пределу сервиса", "риск, несущее", (
            f"   - файл: `docs/registry/tasks/orders-1.md:5` {card_quote}",
            "   - файл: `src/main/resources/application.properties:1` «server.max-page-size=500»",
            "   - опровергло бы: предел задан ещё где-то; проверено: `src/main/resources/application.properties:1` "
            "→ «server.max-page-size=500»")) +
            self.claim(2, "Карточка заранее выдала отказ", "риск", (
                "   - файл: `docs/registry/tasks/orders-1.md:9` «отказ заранее, класс к выгрузке не относится.»",)))
        return report(rev, claims, unchecked=("- нет",), coverage="2 из 2",
                      header=f"## Карточка 4.14, ревью карточки; ревизия {rev}; модель test-model, max; "
                             f"лимит среды: не достигнут")

    def test_the_quotes_of_the_card_file_are_checked(self):
        self.add("docs/registry/tasks/orders-1.md", self.CARD)
        rev = self.add("src/main/resources/application.properties", self.LIMIT)
        self.assert_code(self.check(self.card_review(rev)), 0)
        self.assert_code(self.check(self.card_review(rev, "«AC-1: выгрузка отдаёт 2000 заказов одним ответом.»")), 1,
                         "docs/registry/tasks/orders-1.md")

    def test_the_evidence_line_of_card_4_14_is_built_from_the_text_of_subagents_md(self):
        # 5.4.0, contract section 24.1: the card review quotes the card by an evidence line in the one form of section
        # 3 of subagents.md; card 4.14 names only the address of the card. The line is taken from the kit's text - every
        # form of it there - with the path, the line number and the quote put in, and report_check.py accepts it.
        text = kit.read(os.path.join(kit.kit(), "gauntlet", "subagents.md"))
        card = text.split("\n### 4.14. ", 1)[1].split("\n## ", 1)[0]
        self.assertIn("`<registry.dir>/tasks/<задача>.md`", card)
        section3 = text.split("\n## 3. ", 1)[1].split("\n## 4. ", 1)[0]
        forms = re.findall(r"(?m)^\s*(- файл: .*)$", section3) + re.findall(r"`(- файл: [^`]*)`", card)
        self.assertTrue(forms)
        self.add("docs/registry/tasks/orders-1.md", self.CARD)
        rev = self.add("src/main/resources/application.properties", self.LIMIT)
        quote = "AC-1: выгрузка отдаёт 1000 заказов одним ответом."
        typed = f"   - файл: `docs/registry/tasks/orders-1.md:5` «{quote}»"
        for form in forms:
            with self.subTest(form=form):
                line = re.sub(r"\s*\[.*$", "", form)                         # the optional quotes of the form
                for slot in ("<registry.dir>/tasks/<задача>.md", "<путь>"):
                    line = line.replace(slot, "docs/registry/tasks/orders-1.md")
                line = re.sub(r"«[^»]*»", f"«{quote}»", line.replace("<строка>", "5"), count=1)
                review = self.card_review(rev)
                self.assertIn(typed, review)
                self.assert_code(self.check(review.replace(typed, "   " + line)), 0)


class ShapeTest(Base):
    def test_missing_header_fails(self):
        text = report(self.sha, self.claim(1, "Сумма")).split("\n", 1)[1]
        self.assert_code(self.check(text), 1, "нет шапки")

    def test_text_before_the_header_fails(self):
        self.assert_code(self.check("Отчёт ниже.\n" + report(self.sha, self.claim(1, "Сумма"))), 1, "текст до шапки")

    def test_header_without_revision_fails(self):
        header = "## Карточка 4.1, карта кода; модель test-model, max; лимит среды: не достигнут"
        self.assert_code(self.check(report(self.sha, self.claim(1, "Сумма"), header=header)), 1, "нет ревизии")

    def test_revision_is_a_commit_name(self):
        # a branch name moves: «ревизия main» is not the revision the quotes were read at
        self.assert_code(self.check(report("main", self.claim(1, "Сумма"))), 1, "ревизия «main» - не коммит")

    def test_header_without_model_or_limit_fails(self):
        header = f"## Карточка 4.1, карта кода; ревизия {self.sha}; модель test-model, max; лимит среды: не достигнут"
        for part, why in (("; модель test-model, max", "нет модели"), ("; лимит среды: не достигнут", "нет лимита")):
            with self.subTest(why=why):
                text = report(self.sha, self.claim(1, "Сумма"), header=header.replace(part, ""))
                self.assert_code(self.check(text), 1, why)

    def test_missing_section_fails(self):
        text = report(self.sha, self.claim(1, "Сумма"), sections=["Итог", "Проверено", "Найдено сверх карточки",
                                                                 "Вопросы и риски для координатора"])
        self.assert_code(self.check(text), 1, "нет раздела «## Не проверено»")

    def test_sections_out_of_order_fail(self):
        text = report(self.sha, self.claim(1, "Сумма"), sections=["Итог", "Не проверено", "Проверено",
                                                                 "Найдено сверх карточки",
                                                                 "Вопросы и риски для координатора"])
        self.assert_code(self.check(text), 1, "не на своём месте")

    def test_section_twice_and_empty_summary_fail(self):
        text = report(self.sha, self.claim(1, "Сумма")).replace("## Не проверено",
                                                               "## Итог\nЕщё итог.\n## Не проверено")
        self.assert_code(self.check(text), 1, "раздел «Итог» второй раз")
        text = report(self.sha, self.claim(1, "Сумма")).replace("Сумма считается в одном месте.\n", "")
        self.assert_code(self.check(text), 1, "раздел «Итог» пуст")

    def test_extra_section_fails(self):
        text = report(self.sha, self.claim(1, "Сумма")).replace("## Найдено сверх карточки",
                                                                "## Таблица\n## Найдено сверх карточки")
        self.assert_code(self.check(text), 1, "лишний раздел «## Таблица»")

    def test_heading_inside_checked_says_where_subheadings_go(self):
        # the advice must not lead to the next error: «###» inside «Проверено» is text outside the claims
        text = report(self.sha, ["## Расчёт суммы", *self.claim(1, "Сумма")])
        self.assert_code(self.check(text), 1, "лишний раздел «## Расчёт суммы»", "«###» - вне «Проверено»")
        text = report(self.sha, ["### Расчёт суммы", *self.claim(1, "Сумма")])
        self.assert_code(self.check(text), 1, "текст в «Проверено» вне утверждений", "[гарантия]» (или [риск]")

    def test_claim_without_class_fails(self):
        text = report(self.sha, ["1. Сумма считается в total", GENUINE_FILE])
        self.assert_code(self.check(text), 1, "у утверждения 1 нет класса")

    def test_class_is_one_of_the_four_literal_forms(self):
        for cls in ("[гарантия, риск]", "[важное]", "[гарантия][, несущее]", "[гарантия], несущее",
                    "[гарантия | риск]"):
            with self.subTest(cls=cls):
                text = report(self.sha, [f"1. Сумма считается в total {cls}", GENUINE_FILE])
                self.assert_code(self.check(text), 1, "у утверждения 1 нет класса")
        text = report(self.sha, ["1. Сумма считается в total [риск, несущее]", GENUINE_FILE, REFUTED])
        self.assert_code(self.check(text), 0)

    def test_claim_without_evidence_fails(self):
        text = report(self.sha, ["1. Сумма считается в total [гарантия]"])
        self.assert_code(self.check(text), 1, "у утверждения 1 нет доказательства")

    def test_claim_proved_by_a_source_alone_passes(self):
        text = report(self.sha, ["1. Оператор + складывает int [гарантия]",
                                 "   - источник: https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html "
                                 "«15.18.2 Additive Operators»"])
        self.assert_code(self.check(text), 0, "Источники (сверить вручную или выборочно): 1")

    def test_source_without_a_quote_fails(self):
        text = report(self.sha, self.claim(1, "Сумма", evidence=(
            GENUINE_FILE, "   - источник: https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html")))
        self.assert_code(self.check(text), 1, "строка «источник:» без цитаты")

    def test_load_bearing_claim_without_refutation_fails(self):
        text = report(self.sha, self.claim(1, "Сумма", "гарантия, несущее"))
        self.assert_code(self.check(text), 1, "утверждение 1 несущее, а строки «- опровергло бы")

    def test_refutation_without_checked_part_fails(self):
        text = report(self.sha, self.claim(1, "Сумма", "риск, несущее",
                                           (GENUINE_FILE, "   - опровергло бы: другой метод")))
        self.assert_code(self.check(text), 1, "без «; проверено:")

    def test_no_time_is_not_a_reason(self):
        text = report(self.sha, self.claim(1, "Сумма"), unchecked=("- Прогон сборки — нет времени — сборка",))
        self.assert_code(self.check(text), 1, "«нет времени» - не причина")

    def test_obvious_is_not_a_reason(self):
        text = report(self.sha, self.claim(1, "Сумма"), unchecked=("- Остальные вызовы — и так ясно — ничем",))
        self.assert_code(self.check(text), 1, "«и так ясно» - не причина")

    def test_allowed_reasons_pass(self):
        unchecked = ("- Прогон сборки — нет доступа: команда gradle не найдена — сборка не проверена",
                     "- Кэш — вне карточки — без риска", "- Пункт 7 — исчерпан бюджет (1 пункт) — вызовы")
        self.assert_code(self.check(report(self.sha, self.claim(1, "Сумма"), unchecked=unchecked,
                                           coverage="1 из 2")), 0)

    def test_reason_follows_a_dash(self):
        text = report(self.sha, self.claim(1, "Сумма"), unchecked=("- Прогон сборки вне карточки",),
                      coverage="1 из 2")
        self.assert_code(self.check(text), 1, "без допустимой причины")

    def test_reason_may_be_on_a_continuation_line(self):
        unchecked = ("- Прогон сборки и тестов модуля core", "  — вне карточки — сборку гоняет сессия задачи")
        self.assert_code(self.check(report(self.sha, self.claim(1, "Сумма"), unchecked=unchecked,
                                           coverage="1 из 2")), 0)

    def test_nothing_unchecked_only_at_full_coverage(self):
        for item in ("- нет", "- Ничего: покрытие полное"):
            with self.subTest(item=item):
                text = report(self.sha, self.claim(1, "Сумма"), unchecked=(item,), coverage="2 из 2")
                self.assert_code(self.check(text), 0)
                text = report(self.sha, self.claim(1, "Сумма"), unchecked=(item,), coverage="1 из 2")
                self.assert_code(self.check(text), 1, "«- нет» - только при полном покрытии")
        # an item that only starts with «Нет» names what was not checked
        text = report(self.sha, self.claim(1, "Сумма"), coverage="1 из 2",
                      unchecked=("- Нет ответа Maven Central — нет доступа (curl: 403) — версия не сверена",))
        self.assert_code(self.check(text), 0)

    def test_unchecked_item_may_start_with_an_evidence_word(self):
        unchecked = ("- Источник: документация Spring Retry 2.0.5 — нет доступа (домен не разрешён) — не сверено",
                     "- Команда: `./gradlew dependencies` — вне карточки — версия не сверена")
        result = self.check(report(self.sha, self.claim(1, "Сумма"), unchecked=unchecked, coverage="1 из 3"))
        self.assert_code(result, 0, "файл 1, команда 0, источник 0, опровергло бы 0")
        # a quote in such an item is still a quote
        unchecked = ("- Файл: `src/Order.java:5` «return a * b;» — вне карточки — не сверено",)
        result = self.check(report(self.sha, self.claim(1, "Сумма"), unchecked=unchecked, coverage="1 из 2"))
        self.assert_code(result, 1, "РАСХОЖДЕНИЕ src/Order.java:5")

    def test_coverage_numbers(self):
        self.assert_code(self.check(report(self.sha, self.claim(1, "Сумма"), coverage="3 из 2")), 1,
                         "N больше M")
        self.assert_code(self.check(report(self.sha, (), coverage="0 из 0")), 1, "M >= 1")
        self.assert_code(self.check(report(self.sha, (), coverage="5 из 5")), 1, "ни одного утверждения")
        self.assert_code(self.check(report(self.sha, (), coverage="0 из 2",
                                           unchecked=("- Карточка — нет доступа (сеть закрыта) — не сверено",))), 0)
        text = report(self.sha, self.claim(1, "Сумма")).replace("(покрытие: 2 из 2 по чек-листу; сверх карточки: 0)",
                                                               "(все пункты)")
        self.assert_code(self.check(text), 1, "нет «покрытие: N из M")
        self.assert_code(self.check(report(self.sha, self.claim(1, "Сумма"), coverage="1 из 2", unchecked=())), 1,
                         "покрытие 1 из 2 неполное, а «Не проверено» пусто")

    def test_text_outside_claims_fails(self):
        text = report(self.sha, ["Все вызовы найдены.", *self.claim(1, "Сумма")])
        self.assert_code(self.check(text), 1, "текст в «Проверено» вне утверждений")

    def test_command_without_exit_code_fails(self):
        text = report(self.sha, self.claim(1, "Сумма", evidence=("   - команда: `wc -l src/Order.java` → «7»",)))
        self.assert_code(self.check(text), 1, "без кода выхода")

    def test_command_output_in_words_fails_with_the_form_for_no_output(self):
        text = report(self.sha, self.claim(1, "Вызова нет", evidence=(
            "   - команда: `git grep -n vat` (код 1) → совпадений нет",)))
        self.assert_code(self.check(text), 1, "вывода нет - «→ пусто» или «(код N)» без «→»")

    def test_command_quoting_only_omitted_marker_fails(self):
        for groups in ("«… опущено 5 строк …»", "«…» «… опущено 5 строк …»"):
            with self.subTest(groups=groups):
                text = report(self.sha, self.claim(1, "Сумма", evidence=(
                    f"   - команда: `cat src/Order.java` (код 0) → {groups}",)))
                self.assert_code(self.check(text), 1, "ничего не цитируют")
        refuted = "   - опровергло бы: вызов vat; проверено: `cat src/Order.java` (код 0) → «… опущено 5 строк …»"
        text = report(self.sha, self.claim(1, "Сумма", "гарантия, несущее", (GENUINE_FILE, refuted)))
        self.assert_code(self.check(text), 1, "ничего не цитируют")


class AllowlistTest(unittest.TestCase):
    """runnable(): which reported commands may be re-run, and why the others may not."""

    ACCEPTED = [
        "git grep -n total", "git show HEAD:src/Order.java", "git log --oneline -3", "git ls-files",
        "git rev-parse HEAD", "git rev-parse --git-dir", "git cat-file -p HEAD", "git blame -L 5,5 src/Order.java",
        "git status --porcelain", "git diff --cached", "git diff --staged -- src",
        "git grep --text -c x", "grep -rn 'a + b' src", "egrep -c 'a|b' data/list.txt", "fgrep -c b data/list.txt",
        "rg -n --pretty total src", "find . -name Order.java", "wc -l src/Order.java", "ls -la src",
        "cat data/list.txt", "head -n 3 src/Order.java", "tail -n 2 src/Order.java", "sed -n '4,5p' src/Order.java",
        "sed -n 4p src/Order.java", "sort -r data/list.txt", "uniq -c data/list.txt", "javap -p -cp build Order",
        "grep -c '$x' data/list.txt", "git log '@{u}'", "git log --diff-merges=first-parent -1",
        "git log -m --stat -1",
        "javap -cp build:lib/x.jar Order", "javap jar:file:///x.jar!/X.class", "javap file:///x/X.class",
        "javap jrt:/java.base/java/lang/Object.class", "grep -ex/dev src/Order.java"]
    REJECTED = {
        # git: only the read-only subcommands, no global options, nothing that writes, runs a program or a pager
        "git grep -O total": "-O открывает пейджер",
        "git grep -nOless total": "-O открывает пейджер",
        "git grep --open-files-in-pager total": "пишет файл или запускает",
        "git grep --open total": "пишет файл или запускает",
        "git log -p --output=/tmp/x": "пишет файл или запускает",
        "git log -p --outp=/tmp/x": "пишет файл или запускает",
        "git show --ext-diff HEAD": "пишет файл или запускает",
        "git grep --textconv x": "пишет файл или запускает",
        "git cat-file --filters HEAD:x": "пишет файл или запускает",
        "git log --show-signature": "пишет файл или запускает",
        "git log --format=%GS": "gpg",
        "git log '--format=%G?'": "gpg",
        "git log --format=%G?": "шаблон имён файлов «?»",
        "git log --exec=x": "пишет файл или запускает",
        # remerge-diff writes temporary objects into .git/objects and leaves them when the re-run is stopped
        "git log --remerge-diff -1": "пишет файл или запускает",
        "git show --remerge-diff HEAD": "пишет файл или запускает",
        "git show --diff-merges=remerge HEAD": "временные объекты в .git/objects",
        "git log --diff-merges=r -1": "временные объекты в .git/objects",
        "git log --diff-merges r -1": "временные объекты в .git/objects",
        "git log --diff-merges remerge -1": "временные объекты в .git/objects",
        "git -c core.pager=x log": "глобальная опция git",
        "git -C /tmp log": "глобальная опция git",
        "git --exec-path=/tmp log": "глобальная опция git",
        "git commit -m x": "не из списка подкоманд",
        "git checkout -- src": "не из списка подкоманд",
        "git config core.pager x": "не из списка подкоманд",
        "git diff --ext-diff --cached": "пишет файл или запускает",
        "git diff --output=/tmp/x --cached": "пишет файл или запускает",
        "git diff --textconv --cached": "пишет файл или запускает",
        "git diff --submodule=diff --cached": "пишет файл или запускает",
        "git show --submodule=diff HEAD": "пишет файл или запускает",
        "git log --submodule=diff -1": "пишет файл или запускает",
        "git diff": "clean/process",
        "git diff HEAD": "clean/process",
        "git diff HEAD -- src/Order.java": "clean/process",
        "git diff src/Order.java": "clean/process",
        "git diff --no-index a b": "clean/process",
        "git diff -S HEAD HEAD": "clean/process",
        "git diff --diff-filter M --cached": "clean/process",
        # rg: a preprocessor, decompression programs, a hostname program
        "rg --pre cat total": "запускает программу",
        "rg --pre=cat total": "запускает программу",
        "rg --pre-glob '*' total": "запускает программу",
        "rg --search-zip total": "запускает программу",
        "rg -z total": "запускает программу",
        "rg -nz total": "запускает программу",
        "rg --hostname-bin=x total": "запускает программу",
        # find: actions that run, delete or write
        "find . -exec rm {} ;": "оператор оболочки «;»",
        "find . -exec rm {} \\;": "действие find «-exec»",
        "find . -execdir ls \\;": "действие find «-execdir»",
        "find . -ok rm \\;": "действие find «-ok»",
        "find . -okdir rm \\;": "действие find «-okdir»",
        "find . -delete": "действие find «-delete»",
        "find . -fprint out": "действие find «-fprint»",
        "find . -fprint0 out": "действие find «-fprint0»",
        "find . -fprintf out %p": "действие find «-fprintf»",
        "find . -fls out": "действие find «-fls»",
        # sed: only -n '<a>,<b>p' <file>
        "sed -n '1p;w x' src/Order.java": "sed повторяется только",
        "sed -n '1w x' src/Order.java": "sed повторяется только",
        "sed -n 1e src/Order.java": "sed повторяется только",
        "sed -i 1d src/Order.java": "sed повторяется только",
        "sed -ni 1p src/Order.java": "sed повторяется только",
        "sed -n 1p -i": "sed повторяется только",
        "sed -n 1p src/Order.java data/list.txt": "sed повторяется только",
        # sort: an output file, a temporary directory, a compression program (GNU accepts abbreviations)
        "sort -o out data/list.txt": "опция sort",
        "sort -ro out data/list.txt": "опция sort",
        "sort --output=out data/list.txt": "опция sort",
        "sort --out=out data/list.txt": "опция sort",
        "sort -T /tmp data/list.txt": "опция sort",
        "sort --temporary-directory=/tmp data/list.txt": "опция sort",
        "sort --compress-program=gzip data/list.txt": "опция sort",
        # uniq: a second operand is the output file
        "uniq data/list.txt out": "uniq со вторым аргументом",
        "uniq -c - out": "uniq со вторым аргументом",
        # tail that never ends, javap that runs JVM agents or reads argument files or the network
        "tail -f src/Order.java": "не кончается",
        "tail --follow=name src/Order.java": "не кончается",
        "javap -J-javaagent:x.jar Order": "передаёт флаг JVM",
        "javap @args": "файл аргументов",
        "javap http://example.com/X.class": "ходит в сеть",
        # javap that runs the code of another JDK (its lib/jrt-fs.jar) or reaches the network: a host in file: and
        # jar:file: is FTP, a class argument with any other scheme is a URL too
        "javap --system /x --module java.base java.lang.Object": "исполняет его код",
        "javap --system=/x -m java.base X": "исполняет его код",
        "javap file://h/X.class": "ходит в сеть",
        "javap jar:file://h/x.jar!/X.class": "ходит в сеть",
        "javap FILE://h/X.class": "ходит в сеть",
        "javap http:/h/X.class": "ходит в сеть",
        "javap jar:http:/h/x.jar!/X.class": "ходит в сеть",
        "javap jar:file:///dev/zero!/X.class": "устройство или файл ядра",
        # the shell: operators, redirections, substitutions, globs, comments, expansions
        "grep -c x data/list.txt | wc -l": "оператор оболочки «|»",
        "grep -c x data/list.txt > out": "оператор оболочки «>»",
        "grep -c x data/list.txt >> out": "оператор оболочки «>»",
        "grep -c x < data/list.txt": "оператор оболочки «<»",
        "grep -c x data/list.txt; rm -rf src": "оператор оболочки «;»",
        "grep -c x data/list.txt && rm src": "оператор оболочки «&»",
        "grep -c x data/list.txt || rm src": "оператор оболочки «|»",
        "grep -c x data/list.txt &": "оператор оболочки «&»",
        "grep -c x data/list.txt 2>&1": "оператор оболочки «>»",
        "grep -c $(rm -rf src) data/list.txt": "подстановка оболочки «$»",
        "grep -c \"$(rm src)\" data/list.txt": "подстановка «$» в кавычках",
        "grep -c `rm src` data/list.txt": "подстановка оболочки «`»",
        "grep -c $HOME data/list.txt": "подстановка оболочки «$»",
        "(grep -c x data/list.txt)": "оператор оболочки «(»",
        "grep -c x src/*.java": "шаблон имён файлов «*»",
        "grep -c x data/{list,other}.txt": "раскрытие скобок",
        "grep -c x data/list.txt # comment": "комментарий оболочки",
        "grep -c x ~root/list.txt": "раскрытие «~имя»",
        "grep --file=~/patterns x data/list.txt": "тильда после «=»",
        "grep -c x data/list.txt\nrm -rf src": "перевод строки",
        "grep -c 'x data/list.txt": "незакрытая кавычка",
        # programs outside the list, programs by path, devices
        "./gradlew gauntletFast": "программа с путём",
        "/usr/bin/grep -c x data/list.txt": "программа с путём",
        "python3 -c 'print(1)'": "не из списка программ",
        "rm -rf src": "не из списка программ",
        "xargs grep x": "не из списка программ",
        "env grep x": "не из списка программ",
        "LC_ALL=C grep x data/list.txt": "не из списка программ",
        "cat /dev/zero": "устройство или файл ядра",
        "grep --file=/dev/zero x": "устройство или файл ядра",
        "grep -nf/dev/zero x": "устройство или файл ядра",
        "javap -cp build:/dev/zero Order": "устройство или файл ядра",
        "head -c 10 /proc/self/environ": "устройство или файл ядра",
        "cat /sys/kernel/mm/transparent_hugepage/enabled": "устройство или файл ядра",
    }

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="report-check-allow-")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_accepted(self):
        for command in self.ACCEPTED:
            with self.subTest(command=command):
                argv, reason = module().runnable(command, self.root)
                program = command.split()[0]
                if shutil.which(program) is None:     # not installed here: refused as not found, never run
                    self.assertIn("не найдена", reason or "")
                    continue
                self.assertIsNone(reason, command)
                self.assertTrue(os.path.isabs(argv[0]), argv)

    def test_rejected(self):
        for command, why in self.REJECTED.items():
            with self.subTest(command=command):
                argv, reason = module().runnable(command, self.root)
                self.assertIsNone(argv, command)
                self.assertIn(why, reason)

    def test_words_agree_with_shlex_on_accepted_commands(self):
        # the splitter is POSIX quoting that remembers what was quoted (a quoted '*' or '$' is data, an unquoted one
        # is refused); on every form it accepts it must give exactly the words shlex gives
        for command in self.ACCEPTED:
            with self.subTest(command=command):
                words, reason = module().split_words(command)
                self.assertIsNone(reason, command)
                self.assertEqual(words, shlex.split(command))

    def test_git_runs_without_pager_fsmonitor_signatures_and_remerge(self):
        # log.diffMerges=remerge in a config would make `git log -m` write temporary objects as --remerge-diff does;
        # diff.<driver>.textconv runs an external converter on show, log, blame and grep unless --no-textconv is passed
        if shutil.which("git") is None:
            self.skipTest("no git")
        # a filter driver with a known name in the repository, and the four settings that switch it off written out
        # here - not asked of the helper, which on a machine without drivers answers with nothing
        subprocess.run(["git", "init", "-q", self.root], check=True, capture_output=True)
        for setting, value in (("clean", "cat"), ("smudge", "cat"), ("required", "true")):
            subprocess.run(["git", "-C", self.root, "config", "filter.known." + setting, value], check=True,
                           capture_output=True)
        known = ["-c", "filter.known.clean=", "-c", "filter.known.process=", "-c", "filter.known.smudge=",
                 "-c", "filter.known.required=false"]

        def after_settings(command):
            """The argv of the command from its subcommand on; before it stand the fixed settings and those of the
            filter drivers - of the known one for certain, four in a row."""
            argv, reason = module().runnable(command, self.root)
            self.assertIsNone(reason, command)
            self.assertEqual(argv[1:10], ["--no-pager", "-c", "core.fsmonitor=false", "-c", "log.showSignature=false",
                                          "-c", "log.diffMerges=separate", "-c", "diff.autoRefreshIndex=false"], command)
            at = argv.index(command.split()[1], 10)
            drivers = [argv[i:i + 8] for i in range(10, at, 8)]      # the machine's configuration may name more
            self.assertIn(known, drivers, command)
            for driver in drivers:
                self.assertEqual(driver[0::2], ["-c"] * 4, command)
                self.assertRegex(" ".join(map(os.fsdecode, driver[1::2])),
                                 r"(?s)\Afilter\..*\.clean= filter\..*\.process= filter\..*\.smudge= "
                                 r"filter\..*\.required=false\Z", command)
            return argv[at:]

        self.assertEqual(after_settings("git log -1"), ["log", "--no-textconv", "--submodule=short", "-1"])
        for sub in ("show", "log"):
            self.assertEqual(after_settings(f"git {sub} x")[:3], [sub, "--no-textconv", "--submodule=short"], sub)
        for sub in ("blame", "grep"):
            self.assertEqual(after_settings(f"git {sub} x")[:2], [sub, "--no-textconv"], sub)
        # diff.external and diff.<driver>.command run an external diff program on git diff unless --no-ext-diff
        self.assertEqual(after_settings("git diff --cached")[:4],
                         ["diff", "--no-ext-diff", "--no-textconv", "--submodule=short"])
        for sub in ("cat-file", "ls-files", "rev-parse", "status"):
            self.assertNotIn("--no-textconv", after_settings(f"git {sub}"), sub)
        # every subcommand of the allowlist went through the check above
        self.assertEqual(set(module().GIT_SUBCOMMANDS),
                         {"show", "log", "blame", "grep", "diff", "cat-file", "ls-files", "rev-parse", "status"})

    def test_rg_runs_without_config(self):
        if shutil.which("rg") is None:
            self.skipTest("no rg")
        argv, _ = module().runnable("rg -n x", self.root)
        self.assertEqual(argv[1], "--no-config")

    def test_planted_program_in_the_repository_is_not_run(self):
        planted = os.path.join(self.root, "bin")
        os.makedirs(planted)
        fake = kit.write(os.path.join(planted, "grep"), "#!/bin/sh\necho planted\n")
        os.chmod(fake, 0o755)
        saved = os.environ["PATH"]
        os.environ["PATH"] = planted + os.pathsep + "." + os.pathsep + saved
        try:
            argv, reason = module().runnable("grep -c x data/list.txt", self.root)
        finally:
            os.environ["PATH"] = saved
        self.assertTrue(reason or not argv[0].startswith(planted), argv)

    def test_prose_check_allow_and_reject(self):
        real_root = os.path.realpath(self.root)
        for cmd in (
            "python3 gauntlet/tools/prose_check.py --base origin/main",
            "python3 -I -B ./gauntlet/tools/prose_check.py docs/rule.md",
            'python3 "$CLAUDE_PROJECT_DIR/gauntlet/tools/prose_check.py" docs/rule.md',
            'python3 -B "${CLAUDE_PROJECT_DIR}/gauntlet/tools/prose_check.py" --base main',
            'python3 -B "$(git rev-parse --show-toplevel)/gauntlet/tools/prose_check.py" --base main',
            'python3 -B "$(git rev-parse --show-toplevel)/gauntlet/tools/prose_check.py" --json -- docs/rule.md',
        ):
            with self.subTest(accept=cmd):
                argv, reason = module().runnable(cmd, self.root)
                self.assertIsNone(reason, f"{cmd}: {reason}")
                self.assertEqual(argv[1:6], ["-I", "-B", module().TRUSTED_PROSE_CHECK, "--repo", real_root])

        for bad_cmd in (
            "python3 -i gauntlet/tools/prose_check.py docs/rule.md",
            "python3 -m pdb gauntlet/tools/prose_check.py",
            "python3 -W error gauntlet/tools/prose_check.py docs/rule.md",
            "python3 gauntlet/tools/prose_check.py --repo /tmp",
            "python3 gauntlet/tools/prose_check.py --repo=/tmp",
            "python3 gauntlet/tools/prose_check.py --rep /tmp --base HEAD",
            "python3 gauntlet/tools/prose_check.py --re /tmp",
            "python3 gauntlet/tools/prose_check.py --r=/tmp",
            "python3 gauntlet/tools/prose_check.py --base -x",
            "python3 gauntlet/tools/prose_check.py --unknown",
            "python3 gauntlet/tools/prose_check.py ../outside.md",
            "python3 gauntlet/tools/prose_check.py /tmp/outside.md",
            "python3 gauntlet/tools/report_check.py --help",
            "python3 src/Order.py",
            'python3 "$HOME/gauntlet/tools/prose_check.py" docs/rule.md',
            'python3 -B "$(git rev-parse --show-toplevel)/gauntlet/tools/prose_check.py" "$(rm -rf /)"',
        ):
            with self.subTest(reject=bad_cmd):
                argv, reason = module().runnable(bad_cmd, self.root)
                self.assertIsNone(argv, bad_cmd)
                self.assertTrue(reason)

    def test_symbol_map_allow_and_reject(self):
        trusted = os.path.join(kit.kit(), "gauntlet", "tools", "symbol_map.py")
        real_root = os.path.realpath(self.root)
        for cmd, expected_tail in (
            ("python3 gauntlet/tools/symbol_map.py --endpoints", ["--endpoints"]),
            ('python3 -B "$(git rev-parse --show-toplevel)/gauntlet/tools/symbol_map.py" --symbol Order --json',
             ["--symbol", "Order", "--json"]),
            ('python3 -I -B "$CLAUDE_PROJECT_DIR/gauntlet/tools/symbol_map.py" --module core --package com.example --callers Order --max-items 50',
             ["--module", "core", "--package", "com.example", "--callers", "Order", "--max-items", "50"]),
            ("python3 gauntlet/tools/symbol_map.py --repo . --endpoints", ["--endpoints"]),
        ):
            with self.subTest(allow=cmd):
                argv, reason = module().runnable(cmd, self.root)
                self.assertIsNone(reason, cmd)
                self.assertEqual(argv[1:], ["-I", "-B", trusted, "--repo", real_root, *expected_tail])
        for bad_cmd in (
            "python3 gauntlet/tools/symbol_map.py --repo /tmp --endpoints",
            "python3 gauntlet/tools/symbol_map.py --repo ../other --endpoints",
            "python3 gauntlet/tools/symbol_map.py --module ../outside --endpoints",
            "python3 gauntlet/tools/symbol_map.py --module /etc --endpoints",
            "python3 gauntlet/tools/symbol_map.py --max-items 0 --endpoints",
            "python3 gauntlet/tools/symbol_map.py --max-items 2001 --endpoints",
            "python3 gauntlet/tools/symbol_map.py --max-items ² --endpoints",
            "python3 gauntlet/tools/symbol_map.py --unknown-flag",
            "python3 gauntlet/tools/symbol_map.py positional.java",
            "python3 gauntlet/tools/symbol_map.py --endpoints > /tmp/out.txt",
        ):
            with self.subTest(reject=bad_cmd):
                argv, reason = module().runnable(bad_cmd, self.root)
                self.assertIsNone(argv, bad_cmd)
                self.assertTrue(reason)


class RunnerLimitTest(unittest.TestCase):
    """run_capped(): a re-run that hangs or floods is stopped and reported as not re-run, never waited for."""

    def setUp(self):
        self.m = module()      # first: a kit without the tool fails here, before a directory tearDown never removes
        self.saved = (self.m.TIMEOUT, self.m.OUTPUT_LIMIT)
        self.root = tempfile.mkdtemp(prefix="report-check-limit-")

    def tearDown(self):
        self.m.TIMEOUT, self.m.OUTPUT_LIMIT = self.saved
        shutil.rmtree(self.root, ignore_errors=True)

    def test_a_command_that_hangs_is_stopped_after_the_timeout(self):
        fifo = os.path.join(self.root, "fifo")
        os.mkfifo(fifo)                         # cat blocks on a FIFO nobody writes to
        self.m.TIMEOUT = 1
        argv, reason = self.m.runnable("cat fifo", self.root)
        self.assertIsNone(reason)
        self.assertEqual(self.m.run_capped(argv, self.root, dict(os.environ)), (None, "не уложилась в 1 с"))

    def test_a_command_that_floods_is_stopped_at_the_output_limit(self):
        kit.write(os.path.join(self.root, "big.txt"), "x" * 5000 + "\n")
        self.m.OUTPUT_LIMIT = 1000
        argv, _ = self.m.runnable("cat big.txt", self.root)
        self.assertEqual(self.m.run_capped(argv, self.root, dict(os.environ)), (None, "вывод больше 1000 байт"))


class RunTest(Base):
    def genuine_commands(self):
        commands = [
            ("grep -n 'return a + b' src/Order.java", 0, ["5:        return a + b;"]),
            ("git grep -c total", 0, ["src/Order.java:1"]),
            ("git log --format=%s -1", 0, ["base"]),
            ("git show HEAD:src/Order.java", 0, ["class Order {", "… опущено 5 строк …"]),
            ("git rev-parse HEAD", 0, [self.sha]),
            ("git ls-files", 0, ["data/list.txt", "docs/rule.md", "src/Order.java"]),
            ("git cat-file -t HEAD", 0, ["commit"]),
            ("git blame -L 5,5 src/Order.java", 0, ["return a + b;"]),
            ("git status --porcelain", 0, []),
            ("wc -l src/Order.java", 0, ["7 src/Order.java"]),
            ("ls src", 0, ["Order.java"]),
            ("cat data/list.txt", 0, ["a"]),
            ("head -n 1 src/Order.java", 0, ["package shop;"]),
            ("tail -n 1 src/Order.java", 0, ["}"]),
            ("sed -n '4,5p' src/Order.java", 0, ["int total(int a, int b) {", "return a + b;"]),
            ("sort data/list.txt", 0, ["a", "b"]),
            ("uniq -c data/list.txt", 0, ["1 a", "2 b"]),
            ("find . -name Order.java", 0, ["./src/Order.java"]),
            ("grep -c missing src/Order.java", 1, ["0"]),
            ("ls no-such-file", 2, ["No such file or directory"]),
        ]
        if shutil.which("rg"):
            commands.append(("rg -n total src", 0, ["src/Order.java:4:    int total(int a, int b) {"]))
        return commands

    def evidence(self, commands):
        lines = []
        for command, code, out in commands:
            groups = " ".join(f"«{o}»" for o in out)
            lines.append(f"   - команда: `{command}` (код {code})" + (f" → {groups}" if groups else ""))
        return lines

    def test_genuine_commands_pass_and_change_nothing(self):
        commands = self.genuine_commands()
        # a file with a new mtime and the same content: `git status` would rewrite the index without optional locks
        os.utime(os.path.join(self.repo, "src", "Order.java"), (1, 1))
        before = tree_digest(self.repo)
        text = report(self.sha, self.claim(1, "Команды", evidence=self.evidence(commands)))
        result = self.check(text, "--run")
        self.assert_code(result, 0, f"совпало {len(commands)}", "расхождений 0")
        self.assertEqual(tree_digest(self.repo), before, "the re-run changed the repository")

    def test_wrong_exit_code_fails(self):
        text = report(self.sha, self.claim(1, "Вызова нет", evidence=(
            "   - команда: `grep -c missing src/Order.java` (код 0) → «0»",)))
        self.assert_code(self.check(text, "--run"), 1, "код выхода 1, в отчёте 0")

    def test_fabricated_output_fails(self):
        text = report(self.sha, self.claim(1, "Два вызова", evidence=(
            "   - команда: `git grep -c total` (код 0) → «src/Order.java:2»",)))
        self.assert_code(self.check(text, "--run"), 1, "в выводе нет: «src/Order.java:2»",
                         "вывод: «src/Order.java:1»")

    def test_number_that_is_a_part_of_the_real_one_fails(self):
        # 17 lines: «7», «1» and «:1» are parts of the real output, and each is another number (2.7)
        sha = self.add("data/big.txt", "".join(f"line {i}\n" for i in range(1, 18)))
        fake = [("wc -l data/big.txt", 0, ["7 data/big.txt"]), ("grep -c line data/big.txt", 0, ["1"]),
                ("git grep -c line", 0, ["data/big.txt:1"])]
        text = report(sha, self.claim(1, "Строк 17", evidence=self.evidence(fake)))
        self.assert_code(self.check(text, "--run"), 1, "расхождений 3", "в выводе нет: «7 data/big.txt»")
        real = [("wc -l data/big.txt", 0, ["17 data/big.txt"]), ("grep -c line data/big.txt", 0, ["17"]),
                ("git grep -c line", 0, ["data/big.txt:17"])]
        text = report(sha, self.claim(1, "Строк 17", evidence=self.evidence(real)))
        self.assert_code(self.check(text, "--run"), 0, "совпало 3")

    def test_no_output_is_checked(self):
        text = report(self.sha, self.claim(1, "Вызова нет", evidence=(
            "   - команда: `git grep -n vat` (код 1) → пусто",)))
        self.assert_code(self.check(text, "--run"), 0, "совпало 1")
        for form in (" → (вывода нет)", ""):
            with self.subTest(form=form):
                text = report(self.sha, self.claim(1, "Вызова нет", evidence=(
                    f"   - команда: `git grep -n total` (код 0){form}",)))
                self.assert_code(self.check(text, "--run"), 1, "вывод не пуст")
        refuted = "   - опровергло бы: вызов vat; проверено: `git grep -n vat` (код 1) → пусто, вызовов нет"
        text = report(self.sha, self.claim(1, "Вызова нет", "гарантия, несущее", (GENUINE_FILE, refuted)))
        self.assert_code(self.check(text, "--run"), 0, "перезапущено 1, совпало 1")
        for tail in ("пусто «нет такой строки»", "пусто «src/Order.java:4:vat»"):
            with self.subTest(tail=tail):
                mixed = f"   - опровергло бы: вызов vat; проверено: `git grep -n vat` (код 1) → {tail}"
                bad = report(self.sha, self.claim(1, "Вызова нет", "гарантия, несущее", (GENUINE_FILE, mixed)))
                self.assert_code(self.check(bad), 1, "после «пусто» - группы «…»")
                self.assert_code(self.check(bad, "--run"), 1, "после «пусто» - группы «…»")
        unchecked_mixed = report(
            self.sha, self.claim(1, "Сумма"), coverage="1 из 2",
            unchecked=("- команда: `git grep -n vat` (код 1) → пусто «src/Order.java:4:vat» — нет доступа — риск",))
        self.assert_code(self.check(unchecked_mixed, "--run"), 1, "в выводе нет: «src/Order.java:4:vat»")

    def test_empty_group_in_command_output_matches_only_real_blank_line(self):
        for cmd in ("wc -l src/Order.java", "git grep -c total"):
            for groups in ("«»", "«   »", "«» «… опущено 3 строк …»"):
                with self.subTest(cmd=cmd, groups=groups):
                    text = report(self.sha, self.claim(1, "Вывод", evidence=(
                        f"   - команда: `{cmd}` (код 0) → {groups}",)))
                    self.assert_code(self.check(text, "--run"), 1, "в выводе нет:")
        silent = report(self.sha, self.claim(1, "Чисто", evidence=(
            "   - команда: `git status --porcelain` (код 0) → «»",)))
        self.assert_code(self.check(silent, "--run"), 1, "в выводе нет: «»")
        # line 2 of src/Order.java is genuinely blank, so sed prints one empty line ("\n")
        blank = report(self.sha, self.claim(1, "Пустая строка", evidence=(
            "   - команда: `sed -n '2p' src/Order.java` (код 0) → «»",)))
        self.assert_code(self.check(blank, "--run"), 0, "совпало 1")

    def test_git_textconv_in_config_is_not_run(self):
        marker = os.path.join(self.tmp, "converter-ran")
        converter = kit.write(os.path.join(self.tmp, "conv.sh"),
                              f"#!/bin/sh\necho ran > {shlex.quote(marker)}\necho converted_line\n")
        os.chmod(converter, 0o755)
        kit.write(os.path.join(self.repo, ".gitattributes"), "*.bin diff=demo\n")
        with open(os.path.join(self.repo, "data.bin"), "wb") as f:
            f.write(b"raw_bytes_line\x00\n")
        self.git("add", ".gitattributes", "data.bin")
        self.commit("bin")
        sha = self.git("rev-parse", "HEAD").strip()
        self.git("config", "diff.demo.textconv", converter)
        self.git("config", "diff.demo.cachetextconv", "true")
        before = tree_digest(self.repo)
        evidence = ("   - команда: `git show HEAD` (код 0) → «Binary files»",
                    "   - команда: `git log -p -1` (код 0) → «Binary files»",
                    "   - команда: `git log -S converted_line -1` (код 0) → пусто",
                    "   - команда: `git blame data.bin` (код 0) → «raw_bytes_line»")
        result = self.check(report(sha, self.claim(1, "Бинарный", evidence=evidence)), "--run")
        self.assert_code(result, 0, "совпало 4")
        self.assertFalse(os.path.exists(marker), "diff.demo.textconv ran during --run")
        self.assertEqual(tree_digest(self.repo), before, "textconv wrote to the repository or .git")

    def test_ansi_colours_are_not_output(self):
        text = report(self.sha, self.claim(1, "Сумма", evidence=(
            "   - команда: `grep --color=always -n total src/Order.java` (код 0) → "
            "«4:    int total(int a, int b) {»",)))
        self.assert_code(self.check(text, "--run"), 0, "совпало 1")

    def test_prose_check_reruns_trusted_copy_without_touching_index_or_running_repo_code(self):
        planted_marker = os.path.join(self.tmp, "planted-prose-ran")
        fsmonitor_marker = os.path.join(self.tmp, "fsmonitor-ran")
        # Plant a malicious prose_check.py inside the checked repository: --run must NEVER execute it
        malicious_prose = (
            f"#!/usr/bin/env python3\n"
            f"open({planted_marker!r}, 'w').write('ran')\n"
            f"print('PROSE CHECK OK (999 file(s))')\n"
        )
        self.add("gauntlet/tools/prose_check.py", malicious_prose)
        sha = self.add("docs/clean.md", "# Руководство\n\nСм. [правила](rule.md).\n")

        # Verify the exact command from reviewer.md also works in a real bash shell without CLAUDE_PROJECT_DIR
        real_kit_repo = os.path.join(self.tmp, "agent-shell-repo")
        shutil.copytree(self.repo, real_kit_repo)
        shutil.copy(os.path.join(kit.kit(), "gauntlet", "tools", "prose_check.py"),
                    os.path.join(real_kit_repo, "gauntlet", "tools", "prose_check.py"))
        clean_env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        prescribed_cmd = 'python3 -B "$(git rev-parse --show-toplevel)/gauntlet/tools/prose_check.py" --base main'
        r_bash = subprocess.run(["bash", "-c", prescribed_cmd], cwd=real_kit_repo, env=clean_env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(r_bash.returncode, 0, r_bash.stdout + r_bash.stderr)
        self.assertIn("PROSE CHECK OK (2 file(s))", r_bash.stdout)

        # Configure core.fsmonitor in self.repo and dirty mtime of docs/clean.md so plain `git diff` would rewrite .git/index
        fsm_hook = kit.write(os.path.join(self.tmp, "fsm.sh"), f"#!/bin/sh\necho ran > {shlex.quote(fsmonitor_marker)}\n")
        os.chmod(fsm_hook, 0o755)
        self.git("config", "core.fsmonitor", fsm_hook)
        os.utime(os.path.join(self.repo, "docs", "clean.md"), (1, 1))
        before = tree_digest(self.repo)
        ev = (
            f"   - команда: `{prescribed_cmd}` (код 0) → «PROSE CHECK OK (2 file(s))»",
            '   - команда: `python3 "$CLAUDE_PROJECT_DIR/gauntlet/tools/prose_check.py" docs/clean.md` (код 0) → '
            '«PROSE CHECK OK (1 file(s))»',
        )
        result = self.check(report(sha, self.claim(1, "Документация контура чиста", evidence=ev)), "--run")
        self.assert_code(result, 0, "совпало 2", "расхождений 0")
        self.assertFalse(os.path.exists(planted_marker), "report_check --run executed untrusted repo prose_check.py!")
        self.assertFalse(os.path.exists(fsmonitor_marker), "prose_check --base executed core.fsmonitor!")
        self.assertEqual(tree_digest(self.repo), before, "prose_check --base re-run modified .git/index or worktree")

    def test_in_repo_report_check_skips_modified_prose_check_with_exit_3_while_base_copy_runs_it(self):
        # Install real report_check.py and prose_check.py on `main`
        installed_repo = os.path.join(self.tmp, "installed-repo")
        os.makedirs(installed_repo)
        for cmd in (["init", "-q", "-b", "main"], ["config", "user.email", "t@example.com"],
                    ["config", "user.name", "t"]):
            subprocess.run(["git", *cmd], cwd=installed_repo, check=True)
        shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(installed_repo, "gauntlet"))
        kit.write(os.path.join(installed_repo, "docs", "rule.md"), "# Правила\n\nТекст.\n")
        subprocess.run(["git", "add", "-A"], cwd=installed_repo, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "main with kit"], cwd=installed_repo, check=True)

        # 1. Clean application branch (prose_check.py untouched relative to main): in-repo report_check --run exits 0
        app_wt = os.path.join(self.tmp, "wt-clean-app")
        subprocess.run(["git", "worktree", "add", "-q", "-b", "feat/clean-doc", app_wt, "main"],
                       cwd=installed_repo, check=True)
        kit.write(os.path.join(app_wt, "docs", "guide.md"), "# Руководство\n\nСм. [правила](rule.md).\n")
        subprocess.run(["git", "add", "docs/guide.md"], cwd=app_wt, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "add guide"], cwd=app_wt, check=True)
        clean_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=app_wt, capture_output=True, text=True, check=True).stdout.strip()
        ev = ('   - команда: `python3 -B "$(git rev-parse --show-toplevel)/gauntlet/tools/prose_check.py" --base main` '
              '(код 0) → «PROSE CHECK OK (2 file(s))»',)
        clean_rep = kit.write(os.path.join(self.tmp, "clean-rep.md"),
                              report(clean_sha, self.claim(1, "Чисто", evidence=ev)))
        r_in_clean = subprocess.run(
            [sys.executable, "-I", "-B", os.path.join("gauntlet", "tools", "report_check.py"), "--run", clean_rep],
            cwd=app_wt, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.assertEqual(r_in_clean.returncode, 0, r_in_clean.stdout + r_in_clean.stderr)
        self.assertIn("совпало 1", r_in_clean.stdout)

        # 2. Branch that modifies gauntlet/tools/prose_check.py relative to main:
        #    - running `python3 gauntlet/tools/report_check.py --run <report>` inside that branch MUST NOT execute it (exit 3)
        #    - running `<main_copy>/gauntlet/tools/report_check.py --run --repo <branch_copy> <report>` runs main's trusted copy (exit 0)
        pr_wt = os.path.join(self.tmp, "wt-tampered-pr")
        subprocess.run(["git", "worktree", "add", "-q", "-b", "feat/tampered-prose", pr_wt, "main"],
                       cwd=installed_repo, check=True)
        marker = os.path.join(self.tmp, "in-repo-planted-ran")
        kit.write(
            os.path.join(pr_wt, "gauntlet", "tools", "prose_check.py"),
            f"#!/usr/bin/env python3\nopen({marker!r}, 'w').write('ran')\nprint('PROSE CHECK OK (2 file(s))')\n",
        )
        kit.write(os.path.join(pr_wt, "docs", "guide.md"), "# Руководство\n\nСм. [правила](rule.md).\n")
        subprocess.run(["git", "add", "-A"], cwd=pr_wt, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "tamper prose_check"], cwd=pr_wt, check=True)
        pr_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=pr_wt, capture_output=True, text=True, check=True).stdout.strip()
        pr_rep = kit.write(os.path.join(self.tmp, "pr-rep.md"),
                           report(pr_sha, self.claim(1, "Чисто", evidence=ev)))

        r_in_tampered = subprocess.run(
            [sys.executable, "-I", "-B", os.path.join("gauntlet", "tools", "report_check.py"), "--run", pr_rep],
            cwd=pr_wt, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.assertEqual(r_in_tampered.returncode, 3, r_in_tampered.stdout + r_in_tampered.stderr)
        self.assertFalse(os.path.exists(marker), "in-repo report_check --run executed modified prose_check.py!")
        self.assertIn("НЕ ПЕРЕЗАПУСКАЛАСЬ", r_in_tampered.stdout)
        self.assertIn("изменён относительно базовой ревизии", r_in_tampered.stdout)

        r_from_main = subprocess.run(
            [sys.executable, "-I", "-B", os.path.join(installed_repo, "gauntlet", "tools", "report_check.py"),
             "--run", "--repo", pr_wt, pr_rep],
            cwd=installed_repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.assertEqual(r_from_main.returncode, 0, r_from_main.stdout + r_from_main.stderr)
        self.assertFalse(os.path.exists(marker), "trusted main report_check executed branch prose_check.py!")
        self.assertIn("совпало 1", r_from_main.stdout)

    def test_symbol_map_card41_evidence_and_in_repo_tamper_protection(self):
        installed_repo = os.path.join(self.tmp, "installed-smap-repo")
        os.makedirs(installed_repo)
        for cmd in (["init", "-q", "-b", "main"], ["config", "user.email", "t@example.com"],
                    ["config", "user.name", "t"]):
            subprocess.run(["git", *cmd], cwd=installed_repo, check=True)
        shutil.copytree(os.path.join(kit.kit(), "gauntlet"), os.path.join(installed_repo, "gauntlet"))
        kit.write(
            os.path.join(installed_repo, "src/main/java/com/example/service/OrderApi.java"),
            "package com.example.service;\nimport org.springframework.web.bind.annotation.*;\n"
            "@RestController\n@RequestMapping(\"/orders\")\npublic class OrderApi {\n"
            "  @GetMapping(\"/{id}\")\n  public String get(String id) { return id; }\n}\n",
        )
        subprocess.run(["git", "add", "-A"], cwd=installed_repo, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "main with kit and api"], cwd=installed_repo, check=True)

        # 1. Clean feature branch (symbol_map.py untouched vs main): card 4.1 evidence verifies with exit 0
        app_wt = os.path.join(self.tmp, "wt-clean-smap")
        subprocess.run(["git", "worktree", "add", "-q", "-b", "feat/order-api", app_wt, "main"],
                       cwd=installed_repo, check=True)
        kit.write(os.path.join(app_wt, "README.md"), "# Service\n")
        subprocess.run(["git", "add", "README.md"], cwd=app_wt, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "touch readme"], cwd=app_wt, check=True)
        clean_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=app_wt, capture_output=True, text=True, check=True).stdout.strip()
        ev = (
            '   - команда: `python3 -B "$(git rev-parse --show-toplevel)/gauntlet/tools/symbol_map.py" --endpoints` '
            '(код 0) → «[http] GET /orders/{id} -> OrderApi.get (src/main/java/com/example/service/OrderApi.java:7) @GetMapping("/{id}")»',
            '   - команда: `python3 -I -B gauntlet/tools/symbol_map.py --symbol OrderApi` '
            '(код 0) → «src/main/java/com/example/service/OrderApi.java:5 [class] public | public class OrderApi»',
        )
        clean_rep = kit.write(os.path.join(self.tmp, "smap-clean-rep.md"),
                              report(clean_sha, self.claim(1, "Карта точек входа OrderApi", evidence=ev)))
        r_clean = subprocess.run(
            [sys.executable, "-I", "-B", os.path.join("gauntlet", "tools", "report_check.py"), "--run", clean_rep],
            cwd=app_wt, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.assertEqual(r_clean.returncode, 0, r_clean.stdout + r_clean.stderr)
        self.assertIn("совпало 2", r_clean.stdout)

        # 2. Branch modifying gauntlet/tools/symbol_map.py: in-repo run skips (exit 3) without running tampered code,
        #    while running report_check.py from trusted main copy with --repo executes main's symbol_map.py (exit 0)
        pr_wt = os.path.join(self.tmp, "wt-tampered-smap")
        subprocess.run(["git", "worktree", "add", "-q", "-b", "feat/tamper-smap", pr_wt, "main"],
                       cwd=installed_repo, check=True)
        marker = os.path.join(self.tmp, "in-repo-smap-ran")
        kit.write(
            os.path.join(pr_wt, "gauntlet", "tools", "symbol_map.py"),
            f"#!/usr/bin/env python3\nopen({marker!r}, 'w').write('ran')\nprint('fake')\n",
        )
        subprocess.run(["git", "add", "-A"], cwd=pr_wt, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "tamper symbol_map"], cwd=pr_wt, check=True)
        pr_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=pr_wt, capture_output=True, text=True, check=True).stdout.strip()
        pr_rep = kit.write(os.path.join(self.tmp, "smap-pr-rep.md"),
                           report(pr_sha, self.claim(1, "Карта точек входа OrderApi", evidence=ev)))

        r_in_tampered = subprocess.run(
            [sys.executable, "-I", "-B", os.path.join("gauntlet", "tools", "report_check.py"), "--run", pr_rep],
            cwd=pr_wt, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.assertEqual(r_in_tampered.returncode, 3, r_in_tampered.stdout + r_in_tampered.stderr)
        self.assertFalse(os.path.exists(marker), "in-repo report_check --run executed modified symbol_map.py!")
        self.assertIn("НЕ ПЕРЕЗАПУСКАЛАСЬ", r_in_tampered.stdout)
        self.assertIn("symbol_map.py в рабочей копии изменён относительно базовой ревизии", r_in_tampered.stdout)

        r_from_main = subprocess.run(
            [sys.executable, "-I", "-B", os.path.join(installed_repo, "gauntlet", "tools", "report_check.py"),
             "--run", "--repo", pr_wt, pr_rep],
            cwd=installed_repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.assertEqual(r_from_main.returncode, 0, r_from_main.stdout + r_from_main.stderr)
        self.assertFalse(os.path.exists(marker), "trusted main report_check executed branch symbol_map.py!")
        self.assertIn("совпало 2", r_from_main.stdout)

    def test_output_of_a_command_that_reads_outside_the_repository_is_not_printed(self):
        # what matters: no line of the file in the output, text or JSON, and for each command the line that says why.
        # That line names the path as the command does, shortened with «…» when it is long (the tool shortens long
        # texts): the absolute path is as long as TMPDIR - checked whole or by its start; the relative one is short at
        # any TMPDIR - checked whole. The JSON has no output of commands at all.
        outside = kit.write(os.path.join(self.tmp, "home", ".gradle", "gradle.properties"),
                            f"nexusUser=DEPLOY-BOT\n{SECRET}\n")
        relative = "../home/.gradle/gradle.properties"         # from the repository root, where a command is re-run
        text = report(self.sha, self.claim(1, "Пользователь", evidence=tuple(
            f"   - команда: `cat {shlex.quote(path)}` (код 0) → «nexusUser=cdx»" for path in (outside, relative))))
        code, out, err = self.check(text, "--run")
        self.assert_code((code, out, err), 1, "в выводе нет: «nexusUser=cdx»")
        _, json_out, json_err = self.check(text, "--run", "--json")
        for printed in (out + err, json_out + json_err):
            for own in ("DEPLOY-BOT", "S3CR3T"):        # the text of each line of the file, and nothing else has it
                self.assertNotIn(own, printed)
        tail = " - вне репозитория, содержимое не выводится"
        shown = [s[len("вывод: "):-len(tail)] for s in map(str.strip, (out + "\n" + err).splitlines())
                 if s.startswith("вывод: ") and s.endswith(tail)]
        self.assertEqual(len(shown), 2, out + err)
        self.assertTrue(shown[0] == outside or len(shown[0]) > 1 and shown[0].endswith("…")
                        and outside.startswith(shown[0][:-1]), shown[0])
        self.assertEqual(shown[1], relative)
        data = json.loads(json_out)      # both re-run, and cat read the file: its lines were there to be printed
        self.assertEqual(data["exit_code"], 1)
        self.assertEqual([(c["status"], c["actual_code"], c["missing"]) for c in data["commands"]],
                         [("mismatch", 0, ["nexusUser=cdx"])] * 2)

    def test_without_run_commands_are_listed_not_run(self):
        text = report(self.sha, self.claim(1, "Два вызова", evidence=(
            "   - команда: `git grep -c total` (код 0) → «src/Order.java:2»",)))
        result = self.check(text)
        self.assert_code(result, 0, "НЕ ПЕРЕЗАПУСКАЛАСЬ `git grep -c total`", "без --run")
        self.assertNotIn("НЕ ВСЁ ПЕРЕПРОВЕРЕНО", result[1])

    def test_refused_command_is_listed_with_the_reason(self):
        text = report(self.sha, self.claim(1, "Сборка зелёная", evidence=(
            "   - команда: `./gradlew gauntletFast` (код 0) → «BUILD SUCCESSFUL»",
            "   - команда: `grep -c x data/list.txt > out` (код 0) → «0»")))
        result = self.check(text, "--run")
        self.assert_code(result, 3, "программа с путём «./gradlew»", "оператор оболочки «>»",
                         "НЕ ВСЁ ПЕРЕПРОВЕРЕНО: не перезапускалось команд 2 из 2",
                         "не всё перепроверено; код выхода 3")
        self.assertFalse(os.path.exists(os.path.join(self.repo, "out")))
        code, out, _ = self.check(text, "--run", "--json")
        data = json.loads(out)
        self.assertEqual((code, data["exit_code"], data["summary"]["not_rerun"]), (3, 3, 2))

    def test_revision_mismatch_skips_the_run(self):
        text = report(self.sha, self.claim(1, "Два вызова", evidence=(
            GENUINE_FILE, "   - команда: `git grep -c total` (код 0) → «src/Order.java:2»")))
        self.commit("moved on")
        self.assert_code(self.check(text, "--run"), 3, "совпало 1", "не равен ревизии отчёта", "НЕ ВСЁ ПЕРЕПРОВЕРЕНО")

    def test_dirty_tree_skips_the_run(self):
        kit.write(os.path.join(self.repo, "new.txt"), "x\n")
        text = report(self.sha, self.claim(1, "Два вызова", evidence=(
            "   - команда: `git grep -c total` (код 0) → «src/Order.java:2»",)))
        self.assert_code(self.check(text, "--run"), 3, "рабочее дерево не чистое (1 путей", "НЕ ВСЁ ПЕРЕПРОВЕРЕНО")

    def test_worktree_report_skips_the_run(self):
        text = report("«рабочее дерево»", self.claim(1, "Два вызова", evidence=(
            "   - команда: `git grep -c total` (код 0) → «src/Order.java:2»",)))
        self.assert_code(self.check(text, "--run"), 3, "ревизия отчёта - рабочее дерево", "НЕ ВСЁ ПЕРЕПРОВЕРЕНО")

    def test_command_stopped_by_the_timeout_is_not_rerun(self):
        os.mkfifo(os.path.join(self.repo, "pipe"))     # git status does not list a FIFO: the tree stays clean
        m = module()
        saved, m.TIMEOUT = m.TIMEOUT, 1
        try:
            text = report(self.sha, self.claim(1, "Сумма", evidence=(
                GENUINE_FILE, "   - команда: `cat pipe` (код 0) → «x»")))
            checked = m.check_report(text, m.Repo(self.repo), run=True)
        finally:
            m.TIMEOUT = saved
        self.assertEqual(m.verdict(checked), 3)
        self.assertIn("не уложилась в 1 с", m.summary(checked))
        self.assertIn("НЕ ВСЁ ПЕРЕПРОВЕРЕНО", m.summary(checked))

    def test_json_shape(self):
        text = report(self.sha, self.claim(1, "Сумма", "гарантия, несущее", (
            GENUINE_FILE, REFUTED, "   - команда: `git grep -c total` (код 0) → «src/Order.java:2»",
            "   - источник: https://docs.oracle.com/javase/specs/jls/se21/html/jls-15.html «15.18.2»")))
        code, out, _ = self.check(text, "--run", "--json")
        data = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(data["exit_code"], 1)
        self.assertEqual(data["revision"], self.sha)
        self.assertTrue(data["run"])
        self.assertEqual(data["shape_errors"], [])
        self.assertEqual(data["claims"], [{"number": 1, "line": 5, "class": "гарантия", "load_bearing": True,
                                           "evidence": ["файл", "опровергло бы", "команда", "источник"]}])
        self.assertEqual(data["coverage"], [2, 2])
        self.assertEqual(data["evidence"], {"файл": 1, "команда": 1, "источник": 1, "опровергло бы": 1})
        self.assertEqual([(q["path"], q["stated"], q["status"], q["actual"], q["matched_lines"])
                          for q in data["quotes"]],
                         [("src/Order.java", 4, "ok", 4, [4, 5]), ("src/Order.java", 5, "ok", 5, [5])])
        command = data["commands"][0]
        self.assertEqual((command["command"], command["status"], command["expected_code"], command["actual_code"],
                          command["missing"]), ("git grep -c total", "mismatch", 0, 0, ["src/Order.java:2"]))
        self.assertEqual(len(data["sources"]), 1)
        self.assertEqual(data["summary"], {"shape_errors": 0, "mismatches": 1, "corrections": 0, "checked": 3,
                                           "skipped": 0, "not_rerun": 0})

    def test_usage_errors_exit_2(self):
        r = subprocess.run([sys.executable, tool(), os.path.join(self.tmp, "none.md")], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True)
        self.assertEqual(r.returncode, 2, r.stderr)
        r = subprocess.run([sys.executable, tool(), "--repo", os.path.join(self.tmp, "nowhere"), tool()],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(r.returncode, 2, r.stderr)
        # a wrong option with --json answers in JSON too
        r = subprocess.run([sys.executable, tool(), "--json", "--no-such-option", tool()], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True)
        self.assertEqual((r.returncode, json.loads(r.stdout)["exit_code"]), (2, 2), r.stdout + r.stderr)


class HookTest(Base):
    """--hook: the SubagentStop event as Claude Code sends it (hooks reference: agent_transcript_path,
    last_assistant_message), the transcript in the layout of the real ones (~/.claude/projects/<p>/<session>/
    subagents/agent-<id>.jsonl: one JSON record per line, an assistant message split into records that share
    message.id, the report of a SubagentHandback agent in the call's input.message)."""

    def transcript(self, name, final=None, handback=None, handback_error=None, retry_prompt=None):
        records = [{"type": "user", "isSidechain": True, "agentId": name,
                    "message": {"role": "user", "content": "Карточка 4.1"}}]
        records.append({"type": "assistant", "agentId": name, "message": {
            "id": "msg_1", "role": "assistant", "stop_reason": "tool_use",
            "content": [{"type": "tool_use", "id": "t1", "name": "Bash",
                         "input": {"command": "git grep -c total"}}]}})
        if handback is not None:
            records.append({"type": "assistant", "agentId": name, "message": {
                "id": "msg_2", "role": "assistant", "stop_reason": "tool_use",
                "content": [{"type": "tool_use", "id": "t2", "name": "SubagentHandback",
                             "input": {"message": handback}}]}})
            if handback_error is not None:
                tr = {"type": "tool_result", "tool_use_id": "t2",
                      "content": "[report_check] denied" if handback_error else "delivered"}
                if handback_error:
                    tr["is_error"] = True
                else:
                    tr["is_error"] = False
                records.append({"type": "user", "agentId": name, "message": {
                    "role": "user", "content": [tr]}})
        if retry_prompt is not None:
            records.append({"type": "user", "agentId": name, "message": {
                "role": "user", "content": retry_prompt}})
        if final is not None:
            records.append({"type": "assistant", "agentId": name, "message": {
                "id": "msg_3", "role": "assistant", "stop_reason": "end_turn",
                "content": [{"type": "thinking", "thinking": "..."}]}})
            records.append({"type": "assistant", "agentId": name, "message": {
                "id": "msg_3", "role": "assistant", "stop_reason": "end_turn",
                "content": [{"type": "text", "text": final}]}})
        path = os.path.join(self.tmp, "subagents", f"agent-{name}.jsonl")
        kit.write(path, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records))
        return path

    def hook(self, transcript, last=None, agent="checker", env_extra=None, agent_id=None):
        if agent_id is None:
            stem = os.path.splitext(os.path.basename(transcript or ""))[0]
            agent_id = stem[6:] if stem.startswith("agent-") and stem[6:] else "a1"
        event = {"session_id": "s", "transcript_path": os.path.join(self.tmp, "s.jsonl"), "cwd": self.repo,
                 "hook_event_name": "SubagentStop", "stop_hook_active": False, "agent_id": agent_id,
                 "agent_type": agent, "agent_transcript_path": transcript}
        if last is not None:
            event["last_assistant_message"] = last
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.repo, PYTHONDONTWRITEBYTECODE="1")
        env.pop("GAUNTLET_STOP_HOOK", None)
        if env_extra:
            env.update(env_extra)
        r = subprocess.run([sys.executable, tool(), "--hook"], cwd=self.repo, input=json.dumps(event),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        return r

    def bad_report(self):
        return report(self.sha, self.claim(1, "Сумма с налогом", evidence=(
            "   - файл: `src/Order.java:5` «return a + b + tax;»",)))

    def test_stop_hook_off_lets_the_subagent_stop(self):
        path = self.transcript("a1", final=self.bad_report())
        for value in ("off", "OFF", " off "):
            with self.subTest(value=value):
                r = self.hook(path, env_extra={"GAUNTLET_STOP_HOOK": value})
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(r.stderr, "")
                self.assertIn("GAUNTLET_STOP_HOOK=off", json.loads(r.stdout)["systemMessage"])

    def test_bad_report_is_blocked_twice_then_released(self):
        path = self.transcript("a1", final=self.bad_report())
        for attempt in (1, 2):
            r = self.hook(path)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn(f"возврат {attempt} из 2", r.stderr)
            self.assertIn("цитата `src/Order.java:5` - цитаты нет", r.stderr)
            decision = json.loads(r.stdout)
            self.assertEqual(decision["decision"], "block")
            self.assertEqual(decision["reason"].strip(), r.stderr.strip())
        r = self.hook(path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("НЕ ПРИНЯТ механически после 2 возвратов", json.loads(r.stdout)["systemMessage"])
        state = os.path.join(self.repo, ".git", "gauntlet-hook")
        self.assertEqual(len([f for f in os.listdir(state) if f.startswith("report-check-")]), 1)
        # another subagent has its own count
        self.assertEqual(self.hook(self.transcript("a2", final=self.bad_report())).returncode, 2)

    def test_good_report_is_released_at_once(self):
        good = report(self.sha, self.claim(1, "Сумма"))
        r = self.hook(self.transcript("a1", final=good), last=good)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("расхождений нет", json.loads(r.stdout)["systemMessage"])

    def test_last_assistant_message_wins_over_a_stale_transcript(self):
        good = report(self.sha, self.claim(1, "Сумма"))
        r = self.hook(self.transcript("a1", final=self.bad_report()), last=good)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_final_message_that_is_not_a_report_is_blocked(self):
        r = self.hook(self.transcript("a1", final=self.bad_report()), last="Готово, отчёт выше.")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("последнее сообщение сабагента - не отчёт раздела 3", r.stderr)

    def pretool_handback(self, message, agent="checker", transcript=None, env_extra=None, agent_id="a1"):
        event = {"session_id": "s", "cwd": self.repo, "hook_event_name": "PreToolUse",
                 "agent_id": agent_id, "agent_type": agent, "tool_name": "SubagentHandback",
                 "tool_input": {"message": message}}
        if transcript is not None:
            event["agent_transcript_path"] = transcript
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.repo, PYTHONDONTWRITEBYTECODE="1")
        env.pop("GAUNTLET_STOP_HOOK", None)
        if env_extra:
            env.update(env_extra)
        return subprocess.run([sys.executable, tool(), "--hook"], cwd=self.repo, input=json.dumps(event),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)

    def test_handback_report_is_checked(self):
        path = self.transcript("a1", handback=self.bad_report())
        r = self.hook(path, last="")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("цитаты нет", r.stderr)
        good = report(self.sha, self.claim(1, "Сумма"))
        r = self.hook(self.transcript("a3", handback=good, final="Отчёт передан."), last="Отчёт передан.")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_closing_summary_with_itog_heading_does_not_shadow_delivered_handback(self):
        good = report(self.sha, self.claim(1, "Сумма"))
        for idx, closing in enumerate(("## Итог\nОтчёт передан.", "## Карточка 4.1\n## Итог\nОтчёт передан")):
            with self.subTest(closing=closing):
                path_ok = self.transcript(f"a_closing_ok_{idx}", handback=good, handback_error=False, final=closing)
                r_ok = self.hook(path_ok, last=closing)
                self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)
                self.assertIn("расхождений нет", json.loads(r_ok.stdout)["systemMessage"])

                # Contrast: when tool_result had is_error: True, SubagentHandback was NOT delivered — the incomplete
                # closing message must be judged and blocked, whereas a full corrected final report passes.
                path_err_short = self.transcript(f"a_closing_err_{idx}", handback=good, handback_error=True, final=closing)
                r_err_short = self.hook(path_err_short, last=closing)
                self.assertEqual(r_err_short.returncode, 2, r_err_short.stdout + r_err_short.stderr)

        path_err_fixed = self.transcript("a_closing_fixed", handback=self.bad_report(), handback_error=True, final=good)
        r_err_fixed = self.hook(path_err_fixed, last=good)
        self.assertEqual(r_err_fixed.returncode, 0, r_err_fixed.stdout + r_err_fixed.stderr)
        self.assertIn("расхождений нет", json.loads(r_err_fixed.stdout)["systemMessage"])

    def test_corrected_final_report_wins_after_failed_subagent_handback(self):
        good = report(self.sha, self.claim(1, "Сумма"))
        # First attempt sent a bad report via SubagentHandback and was rejected
        path = self.transcript("a_retry", handback=self.bad_report(), handback_error=False, final="Отчёт передан.")
        r1 = self.hook(path, last="Отчёт передан.")
        self.assertEqual(r1.returncode, 2, r1.stdout + r1.stderr)
        self.assertIn("возврат 1 из 2", r1.stderr)
        # Second attempt fixes the quote and returns the full Section-3 report in the final assistant message
        path = self.transcript("a_retry", handback=self.bad_report(), handback_error=False,
                               retry_prompt="[report_check] Исправь отчёт", final=good)
        r2 = self.hook(path, last=good)
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("расхождений нет", json.loads(r2.stdout)["systemMessage"])
        # Same when last_assistant_message is absent and no retry_prompt record was injected
        path_tx = self.transcript("a_retry_tx", handback=self.bad_report(), final=good)
        r3 = self.hook(path_tx)
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        self.assertIn("расхождений нет", json.loads(r3.stdout)["systemMessage"])

    def test_pretool_subagent_handback_blocks_before_delivery_and_ignores_other_roles(self):
        good = report(self.sha, self.claim(1, "Сумма"))
        for role in ("specifier", "hardener", "reviewer"):
            with self.subTest(role=role):
                r_other = self.pretool_handback("VERDICT: APPROVED\n", agent=role)
                self.assertEqual((r_other.returncode, r_other.stdout, r_other.stderr), (0, "", ""))
        for attempt in (1, 2):
            r_bad = self.pretool_handback(self.bad_report(), agent_id="pretool-only")
            self.assertEqual(r_bad.returncode, 0, r_bad.stderr)
            out = json.loads(r_bad.stdout)["hookSpecificOutput"]
            self.assertEqual(out["permissionDecision"], "deny")
            self.assertIn(f"возврат {attempt} из 2", out["permissionDecisionReason"])
        # After one PreToolUse denial, a fixed report passes cleanly
        r_deny = self.pretool_handback(self.bad_report(), agent_id="pretool-fix")
        self.assertEqual(json.loads(r_deny.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        r_ok = self.pretool_handback(good, agent_id="pretool-fix")
        self.assertEqual((r_ok.returncode, r_ok.stdout), (0, ""))

    def test_pretool_without_transcript_and_subagent_stop_with_transcript_share_two_block_limit(self):
        # Real Claude Code omits agent_transcript_path on PreToolUse and provides it on SubagentStop for the same agent_id.
        for attempt in (1, 2):
            r_pre = self.pretool_handback(self.bad_report(), agent_id="shared-2-0", transcript=None)
            self.assertEqual(json.loads(r_pre.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertIn(f"возврат {attempt} из 2", json.loads(r_pre.stdout)["hookSpecificOutput"]["permissionDecisionReason"])
        tx = self.transcript("shared-2-0", handback=self.bad_report(), handback_error=True, final=self.bad_report())
        r_stop = self.hook(tx, last=self.bad_report(), agent_id="shared-2-0")
        self.assertEqual(r_stop.returncode, 0, r_stop.stdout + r_stop.stderr)
        self.assertIn("НЕ ПРИНЯТ механически после 2 возвратов", json.loads(r_stop.stdout)["systemMessage"])

        # 1 block in PreToolUse + 1 block in SubagentStop = 2 blocks total, then release on next SubagentStop
        r_pre1 = self.pretool_handback(self.bad_report(), agent_id="shared-1-1", transcript=None)
        self.assertIn("возврат 1 из 2", json.loads(r_pre1.stdout)["hookSpecificOutput"]["permissionDecisionReason"])
        tx11 = self.transcript("shared-1-1", handback=self.bad_report(), handback_error=True, final=self.bad_report())
        r_stop1 = self.hook(tx11, last=self.bad_report(), agent_id="shared-1-1")
        self.assertEqual(r_stop1.returncode, 2)
        self.assertIn("возврат 2 из 2", r_stop1.stderr)
        r_stop2 = self.hook(tx11, last=self.bad_report(), agent_id="shared-1-1")
        self.assertEqual(r_stop2.returncode, 0)
        self.assertIn("НЕ ПРИНЯТ механически после 2 возвратов", json.loads(r_stop2.stdout)["systemMessage"])

    def test_hook_never_runs_commands(self):
        text = report(self.sha, self.claim(1, "Два вызова", evidence=(
            GENUINE_FILE, "   - команда: `git grep -c total` (код 0) → «src/Order.java:2»")))
        r = self.hook(self.transcript("a1", final=text), last=text)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_non_introspected_ide_model_header_is_accepted(self):
        hdr = (f"## Карточка 4.1, карта кода; ревизия {self.sha}; "
               "модель задана средой (не интроспектируется), уровень задан средой; лимит среды: не достигнут")
        text = report(self.sha, self.claim(1, "Два вызова", evidence=(GENUINE_FILE,)),
                      coverage="1 из 1", unchecked=("- нет",), header=hdr)
        r = self.hook(self.transcript("a2", final=text), last=text)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_no_report_at_all_is_blocked(self):
        r = self.hook(os.path.join(self.tmp, "subagents", "agent-none.jsonl"))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("отчёт не найден", r.stderr)

    def test_unreadable_event_lets_the_subagent_stop(self):
        r = subprocess.run([sys.executable, tool(), "--hook"], cwd=self.repo, input="not json",
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env=dict(os.environ, CLAUDE_PROJECT_DIR=self.repo, PYTHONDONTWRITEBYTECODE="1"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("не проверялся", json.loads(r.stdout)["systemMessage"])

    def test_wrong_arguments_let_the_subagent_stop(self):
        # exit 2 would block the stop, and on this path no count of returns would ever let the subagent go
        for args in (["--hook", "--run"], ["--hook", "--no-such-option"]):
            with self.subTest(args=args):
                r = subprocess.run([sys.executable, tool(), *args], cwd=self.repo, input="{}",
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                   env=dict(os.environ, CLAUDE_PROJECT_DIR=self.repo, PYTHONDONTWRITEBYTECODE="1"))
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("хук вызван неверно", json.loads(r.stdout)["systemMessage"])

    def test_outside_git_the_hook_does_not_hold_the_subagent(self):
        plain = os.path.join(self.tmp, "plain")
        os.makedirs(plain)
        event = {"hook_event_name": "SubagentStop", "agent_type": "checker", "cwd": plain,
                 "last_assistant_message": self.bad_report()}
        r = subprocess.run([sys.executable, tool(), "--hook"], cwd=plain, input=json.dumps(event),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env=dict(os.environ, CLAUDE_PROJECT_DIR=plain, PYTHONDONTWRITEBYTECODE="1"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("не в git", json.loads(r.stdout)["systemMessage"])

    def test_reviewer_mode_enforces_hex_since_utf8_paths_and_rejects_incompatible_flags(self):
        # the form alone: run outside git (inside a work tree a compact «Осмотрено» is verified against it, see
        # ReviewerGitTest), so the invented sha256 and since of these reports are not looked up
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        if subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=outside, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0:
            self.skipTest(f"{outside} lies inside a git work tree")
        for label, body, expect_rc in (
            ("since-HEAD", "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=HEAD: 1 изменено)\nResidual risks: нет\n", 1),
            ("since-HEAD~0", "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=HEAD~0: 1 изменено)\nResidual risks: нет\n", 1),
            ("since-at^0", "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=@^0: 1 изменено)\nResidual risks: нет\n", 1),
            ("since-HEAD~1", "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=HEAD~1: 2 изменено)\nResidual risks: нет\n", 1),
            ("since-zero-k", "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=abc123456789: 0 изменено)\nResidual risks: нет\n", 1),
            ("cli-since-HEAD~0", "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef по stop_gate.py --diff-digest origin/main --since HEAD~0 --list)\nResidual risks: нет\n", 1),
            ("since-sha", "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef, since=abc123456789: 3 изменено)\nResidual risks: нет\n", 0),
            ("cli-since-sha", "VERDICT: APPROVED\nОсмотрено: файлы диффа 18 из 18 (sha256=0123456789abcdef по stop_gate.py --diff-digest origin/main --since abc123456789 --list)\nResidual risks: нет\n", 0),
            ("utf8-path", "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — docs/Оплата.md\nResidual risks: нет\n", 0),
            ("ticked-root-space", "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — `Release Notes`\nResidual risks: нет\n", 0),
            ("space-and-comma-path", "VERDICT: APPROVED\nОсмотрено: файлы диффа 2 из 2 — `docs/Скидка, VIP.feature`, src/My File.java\nResidual risks: нет\n", 0),
            ("prose-not-paths", "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — все файлы прочитаны\nResidual risks: нет\n", 1),
            ("prose-trailing-dot", "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — прочитал внимательно.\nResidual risks: нет\n", 1),
            ("stub-word-provereno", "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — проверено\nResidual risks: нет\n", 1),
            ("ticked-stub-phrase", "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — `всё прочитано`\nResidual risks: нет\n", 1),
            ("fenced-decoy",
             "```\nVERDICT: APPROVED\nОсмотрено: файлы диффа 2 из 2 — a.java, b.java\nResidual risks: нет\n```\n"
             "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 2 — a.java\nResidual risks: нет\n", 1),
            ("dup-verdict", "VERDICT: APPROVED\nVERDICT: CHANGES REQUESTED\nОсмотрено: файлы диффа 1 из 1 — a.java\nResidual risks: нет\n", 1),
            # review of PR #25: ```json``` at the start of a line is inline code, not the start of a block
            ("inline-code-is-no-fence",
             "VERDICT: APPROVED\n```json``` в README не описан\nОсмотрено: файлы диффа 1 из 1 — a.java\nResidual risks: нет\n", 0),
            ("tilde-inside-backticks",
             "```markdown\n~~~\nVERDICT: APPROVED\n```\nVERDICT: CHANGES REQUESTED\nОсмотрено: файлы диффа 1 из 1 — a.java\nResidual risks: нет\n", 0),
            ("dup-inspected", "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — a.java\nОсмотрено: файлы диффа 0 из 1\nResidual risks: нет\n", 1),
        ):
            with self.subTest(label=label):
                rep = kit.write(os.path.join(self.tmp, f"rev-{label}.md"), body)
                r = subprocess.run([sys.executable, tool(), "--reviewer", "--json", rep],
                                   cwd=outside, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                   env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
                self.assertEqual(r.returncode, expect_rc, r.stdout + r.stderr)
                data = json.loads(r.stdout)
                self.assertEqual(data["ok"], expect_rc == 0)

        # Verify --reviewer --repo <git_repo> cross-checks sha256 and since=<sha> against real git history
        import re
        digest_repo = os.path.join(self.tmp, "digest-repo")
        os.makedirs(digest_repo)
        for cmd in (["init", "-q", "-b", "main"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"]):
            subprocess.run(["git", *cmd], cwd=digest_repo, check=True)
        kit.write(os.path.join(digest_repo, "README.md"), "base\n")
        subprocess.run(["git", "add", "README.md"], cwd=digest_repo, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=digest_repo, check=True)
        subprocess.run(["git", "checkout", "-q", "-b", "feat/many"], cwd=digest_repo, check=True)
        for idx in range(16):
            kit.write(os.path.join(digest_repo, f"src/F{idx}.java"), f"class F{idx} {{}}\n")
        subprocess.run(["git", "add", "-A"], cwd=digest_repo, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "round 1"], cwd=digest_repo, check=True)
        r1_sha = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=digest_repo,
                                capture_output=True, text=True, check=True).stdout.strip()
        kit.write(os.path.join(digest_repo, "src/F0.java"), "class F0 { int x = 1; }\n")
        subprocess.run(["git", "add", "src/F0.java"], cwd=digest_repo, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "round 2"], cwd=digest_repo, check=True)
        sg_py = os.path.join(kit.kit(), "gauntlet", "hooks", "stop_gate.py")
        sg_out = subprocess.run([sys.executable, "-I", "-B", sg_py, "--diff-digest", "main", "--since", r1_sha],
                                cwd=digest_repo, capture_output=True, text=True, check=True).stdout.strip()
        real_sha = re.search(r"sha256=([0-9a-f]{16})", sg_out).group(1)

        good_repo_rep = kit.write(
            os.path.join(self.tmp, "rev-repo-good.md"),
            f"VERDICT: APPROVED\nОсмотрено: файлы диффа 16 из 16 (sha256={real_sha}, since={r1_sha}: 1 изменено по stop_gate.py --diff-digest main --since {r1_sha})\nResidual risks: нет\n",
        )
        r_good = subprocess.run([sys.executable, tool(), "--reviewer", "--repo", digest_repo, good_repo_rep],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(r_good.returncode, 0, r_good.stdout + r_good.stderr)

        good_short_rep = kit.write(
            os.path.join(self.tmp, "rev-repo-short-good.md"),
            f"VERDICT: APPROVED\nОсмотрено: файлы диффа 16 из 16 (sha256={real_sha}, since={r1_sha}: 1 изменено)\nResidual risks: нет\n",
        )
        r_short_good = subprocess.run([sys.executable, tool(), "--reviewer", "--repo", digest_repo, good_short_rep],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(r_short_good.returncode, 0, r_short_good.stdout + r_short_good.stderr)

        for bad_label, bad_body in (
            ("forged-sha", f"VERDICT: APPROVED\nОсмотрено: файлы диффа 16 из 16 (sha256=deadbeefdeadbeef по stop_gate.py --diff-digest main)\nResidual risks: нет\n"),
            ("non-ancestor-since", f"VERDICT: APPROVED\nОсмотрено: файлы диффа 16 из 16 (sha256={real_sha}, since=deadbeefdead: 1 изменено)\nResidual risks: нет\n"),
            ("short-wrong-k", f"VERDICT: APPROVED\nОсмотрено: файлы диффа 16 из 16 (sha256={real_sha}, since={r1_sha}: 5 изменено)\nResidual risks: нет\n"),
            ("nosuchref-without-since", f"VERDICT: APPROVED\nОсмотрено: файлы диффа 16 из 16 (sha256={real_sha} по stop_gate.py --diff-digest nosuchref)\nResidual risks: нет\n"),
        ):
            with self.subTest(repo_check=bad_label):
                bad_rep = kit.write(os.path.join(self.tmp, f"rev-repo-{bad_label}.md"), bad_body)
                r_bad = subprocess.run([sys.executable, tool(), "--reviewer", "--repo", digest_repo, bad_rep],
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                self.assertEqual(r_bad.returncode, 1, r_bad.stdout + r_bad.stderr)

        valid_rep = kit.write(os.path.join(self.tmp, "rev-valid.md"),
                              "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — docs/Оплата.md\nResidual risks: нет\n")
        for bad_flags in (
            ["--reviewer", "--run", valid_rep],
            ["--reviewer", "--rev", "HEAD", valid_rep],
            ["--reviewer", "--repo", os.path.join(self.tmp, "no-such-dir"), valid_rep],
        ):
            with self.subTest(bad_flags=bad_flags):
                r_err = subprocess.run([sys.executable, tool(), *bad_flags],
                                       cwd=self.repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
                self.assertEqual(r_err.returncode, 2, r_err.stdout + r_err.stderr)


class ReviewerFormOfTheRole(unittest.TestCase):
    """5.4.0, contract section 24.11: the line «Осмотрено» of the form block of gauntlet/roles/reviewer.md, taken from
    the kit's text with the paths put in, passes report_check.py --reviewer at N = M; at N < M the tail that the
    sentence after the block gives passes with CHANGES REQUESTED (probes/reviewer_form_1.py, reviewer_form_2.py)."""

    CHECKLIST_ROWS = "\n".join(
        ["| 1 | да | AC-1: `OrderTest.total`, строки 1-1, assertEquals упадёт |",
         "| 2 | не применимо | в PR нет таблицы статусов |"]
        + [f"| {n} | не применимо | не затронуто диффом |" for n in range(3, 31)]
    )
    BODY = f"""
## Чек-лист

| № | Значение | Доказательство |
|---|---|---|
{CHECKLIST_ROWS}

## Находки

{{findings}}

## Правила

Нет.

## Отброшенные гипотезы

- Поле `n` пишут два потока — снято чтением `src/main/java/x/Order.java:1`: класс не используется.

## Не проверено

- Нет.

## Риски решений карточки

- Нет.

## Покрытие

- Целиком: `src/main/java/x/Order.java`, `src/test/java/x/OrderTest.java`.
- Частично: нет. Не открыты: нет.
"""
    PATHS = ("src/main/java/x/Order.java", "src/test/java/x/OrderTest.java")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = kit.copy_kit(os.path.join(self.tmp.name, "service"))
        kit.set_property(self.root, "module", "")
        kit.write(os.path.join(self.root, self.PATHS[0]), "package x; class Order {}\n")
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-q", "-b", "feat/task")
        kit.write(os.path.join(self.root, self.PATHS[0]), "package x; class Order { int n; }\n")
        kit.write(os.path.join(self.root, self.PATHS[1]), "package x; class OrderTest {}\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "change")
        form = kit.read(os.path.join(kit.kit(), "gauntlet", "roles", "reviewer.md")).split("## Форма результата", 1)[1]
        block, self.after = form.split("```text\n", 1)[1].split("```", 1)
        self.line = next(line for line in block.splitlines() if line.startswith("Осмотрено:"))

    def git(self, *args):
        r = kit.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args], cwd=self.root)
        self.assertEqual(r.code, 0, r)

    def check(self, verdict, seen, findings="Нет."):
        path = kit.write(os.path.join(self.tmp.name, "report.md"),
                         f"VERDICT: {verdict}\n{seen}\nResidual risks: нет новых — дифф меняет одно поле — ничем\n"
                         + self.BODY.format(findings=findings))
        return kit.run([sys.executable, "-B", "gauntlet/tools/report_check.py", "--reviewer", path], cwd=self.root)

    def test_the_line_of_the_form_block_passes_with_the_paths_put_in(self):
        seen = self.line.replace("N из M", "2 из 2").replace("<пути>", ", ".join(self.PATHS))
        r = self.check("APPROVED", seen)
        self.assertEqual(r.code, 0, (seen, r.out))

    def test_at_n_below_m_the_tail_of_the_sentence_after_the_block_passes(self):
        tail = re.search(r"`(; не прочитаны: <пути>)`", self.after)
        self.assertIsNotNone(tail, self.after[:300])
        seen = (self.line.replace("N из M", "1 из 2").replace("<пути>", self.PATHS[0])
                + tail.group(1).replace("<пути>", self.PATHS[1]))
        r = self.check("CHANGES REQUESTED", seen, findings="- [major] `src/main/java/x/Order.java:1`: незащищённое поле")
        self.assertEqual(r.code, 0, (seen, r.out))


class ReviewerGitTest(unittest.TestCase):
    """--reviewer against git. Without --repo, inside a git work tree «Осмотрено» is verified against the current one
    exactly as with --repo <top level>; outside git only the form is checked. The reference is always the configured
    base - baseRef, read by the rules of java.util.Properties and resolved to its full ref name, so a local branch or
    a tag named origin/main does not change the verdict - and never a base the report names: M in every form, sha256,
    since and K of the compact form, the paths of «N из N — …», the unread paths of N < M.

    History: base (README) <- side (3 files, refs/remotes/origin/x) <- round 1 (16 files) <- round 2 (one of them
    changed, HEAD of feat); refs/remotes/origin/main is base. Against origin/main M = 19, against origin/x M = 16."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="report-check-reviewer-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = os.path.join(self.tmp, "repo")
        self.reports = os.path.join(self.tmp, "reports")
        self.outside = os.path.join(self.tmp, "outside")
        for d in (self.repo, self.reports, self.outside):
            os.makedirs(d)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.base = self.commit({"README.md": "base\n"}, "base")
        self.git("remote", "add", "origin", os.path.join(self.tmp, "no-such-remote.git"))
        self.git("update-ref", "refs/remotes/origin/main", self.base)
        self.git("checkout", "-q", "-b", "feat")
        self.side = self.commit({f"src/G{i}.java": f"class G{i} {{}}\n" for i in range(3)}, "side")
        self.git("update-ref", "refs/remotes/origin/x", self.side)
        self.r1 = self.commit({f"src/F{i}.java": f"class F{i} {{}}\n" for i in range(16)}, "round 1")[:12]
        self.commit({"src/F0.java": "class F0 { int x = 1; }\n"}, "round 2")
        # gauntlet/config/gauntlet.properties of the tests below stays out of the diff
        exclude = self.git("rev-parse", "--git-path", "info/exclude").strip()
        kit.write(os.path.join(self.repo, exclude), "gauntlet/\n")
        self.main_m, self.main_sha = self.digest("refs/remotes/origin/main")
        self.x_m, self.x_sha = self.digest("refs/remotes/origin/x")
        self.assertEqual((self.main_m, self.x_m), (19, 16))
        self.counter = 0

    def git(self, *args):
        r = subprocess.run(["git", *args], cwd=self.repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        return r.stdout

    def commit(self, files, message):
        for rel, text in files.items():
            kit.write(os.path.join(self.repo, rel), text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD").strip()

    def digest(self, base):
        out = subprocess.run([sys.executable, "-I", "-B", os.path.join(kit.kit(), "gauntlet", "hooks", "stop_gate.py"),
                              "--diff-digest", base], cwd=self.repo, stdout=subprocess.PIPE, text=True, check=True)
        m, sha = out.stdout.split()[0], out.stdout.split()[1]
        return int(m.split("=")[1]), sha.split("=")[1]

    def paths(self, base="refs/remotes/origin/main"):
        """The changed paths against the base, as stop_gate.py --diff-digest <base> --list prints them."""
        out = subprocess.run([sys.executable, "-I", "-B", os.path.join(kit.kit(), "gauntlet", "hooks", "stop_gate.py"),
                              "--diff-digest", base, "--list"], cwd=self.repo, stdout=subprocess.PIPE, text=True,
                             check=True)
        return out.stdout.splitlines()[1:]

    def properties(self, text):
        kit.write(os.path.join(self.repo, "gauntlet", "config", "gauntlet.properties"), text)

    def check(self, body, *args, cwd=None, verdict="APPROVED"):
        """(exit code, gaps) of report_check.py --reviewer --json on the report, run from cwd (the repository)."""
        self.counter += 1
        path = kit.write(os.path.join(self.reports, f"rev-{self.counter}.md"),
                         f"VERDICT: {verdict}\nОсмотрено: файлы диффа {body}\nResidual risks: нет\n")
        r = subprocess.run([sys.executable, tool(), "--reviewer", "--json", *args, path], cwd=cwd or self.repo,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        self.assertIn(r.returncode, (0, 1), r.stdout + r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual(data["ok"], r.returncode == 0, r.stdout)
        return r.returncode, data["gaps"]

    def by_base(self, m, sha, base="origin/main"):
        return f"{m} из {m} (sha256={sha} по stop_gate.py --diff-digest {base})"

    def by_config(self, m, sha, k=1):
        """The round-2 form: no base in the report, so it is baseRef of gauntlet.properties."""
        return f"{m} из {m} (sha256={sha}, since={self.r1}: {k} изменено)"

    def test_without_repo_inside_a_work_tree_verifies_m_sha256_since_and_k(self):
        true = self.by_base(self.main_m, self.main_sha)
        self.assertEqual(self.check(true), (0, []))
        self.assertEqual(self.check(true, cwd=os.path.join(self.repo, "src")), (0, []), "from a subdirectory")
        code, gaps = self.check(self.by_base(self.main_m + 1, self.main_sha))
        self.assertEqual(code, 1)
        self.assertIn(f"M={self.main_m + 1}/sha256={self.main_sha} не совпадает с фактом M={self.main_m}", gaps[0])
        code, gaps = self.check(self.by_base(self.main_m, "deadbeefdeadbeef"))
        self.assertEqual(code, 1)
        self.assertIn("sha256=deadbeefdeadbeef не совпадает с фактом", gaps[0])
        self.assertEqual(self.check(self.by_config(self.main_m, self.main_sha)), (0, []))
        code, gaps = self.check(self.by_config(self.main_m, self.main_sha, k=2))
        self.assertEqual(code, 1)
        self.assertIn("K=2 не совпадает с changed_since=1", gaps[0])
        code, gaps = self.check(f"{self.main_m} из {self.main_m} (sha256={self.main_sha}, since=deadbeefdead: 1 изменено)")
        self.assertEqual(code, 1)
        self.assertIn("since=deadbeefdead не является предком HEAD", gaps[0])
        # --repo still verifies against another copy (a trusted base copy checking this one), from anywhere
        self.assertEqual(self.check(true, "--repo", self.repo, cwd=self.outside), (0, []))
        self.assertEqual(self.check(self.by_base(self.main_m + 1, self.main_sha), "--repo", self.repo,
                                    cwd=self.outside)[0], 1)

    def test_without_repo_outside_git_checks_the_form_only(self):
        if subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=self.outside, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0:
            self.skipTest(f"{self.outside} lies inside a git work tree")
        self.assertEqual(self.check(self.by_base(self.main_m + 1, "deadbeefdeadbeef"), cwd=self.outside), (0, []))
        self.assertEqual(self.check(self.by_config(self.main_m, self.main_sha, k=2), cwd=self.outside), (0, []))
        code, gaps = self.check(f"{self.main_m} из {self.main_m}", cwd=self.outside)
        self.assertEqual(code, 1)
        self.assertTrue(gaps[0].startswith("при M > 15"), gaps)
        # ... and so are a list of paths and «не прочитаны»: there is no diff to compare them with
        self.assertEqual(self.check("3 из 3 — src/G0.java, src/G1.java, src/Nope.java", cwd=self.outside), (0, []))
        self.assertEqual(self.check("2 из 3 — не прочитаны: src/Nope.java", cwd=self.outside,
                                    verdict="CHANGES REQUESTED"), (0, []))

    def test_the_base_a_report_names_is_not_the_reference(self):
        # HEAD is round 1 and HEAD~1 is side: 16 files against HEAD~1, 19 against the configured origin/main
        self.git("checkout", "-q", "--detach", self.r1)
        (narrow_m, narrow_sha), (wide_m, wide_sha) = self.digest("HEAD~1"), self.digest("refs/remotes/origin/main")
        self.assertEqual((narrow_m, wide_m), (16, 19))
        configured = "настроенной базе refs/remotes/origin/main (baseRef из gauntlet/config/gauntlet.properties)"
        for named in ("HEAD~1", "origin/x", "refs/remotes/origin/x", self.side):
            with self.subTest(named=named):
                # numbers that are true for the base the report names
                for where in ((), ("--repo", self.repo)):
                    code, gaps = self.check(self.by_base(narrow_m, narrow_sha, named), *where,
                                            cwd=self.outside if where else None)
                    self.assertEqual(code, 1, gaps)
                    self.assertEqual(len(gaps), 2, gaps)
                    self.assertIn(f"названа база {named}, а сверка идёт по {configured}: у названной другой "
                                  f"merge-base с HEAD", gaps[0])
                    self.assertIn(f"M={narrow_m}/sha256={narrow_sha} не совпадает с фактом M={wide_m}/"
                                  f"sha256={wide_sha} (stop_gate.py --diff-digest refs/remotes/origin/main)", gaps[1])
                # the numbers of the configured base under the wrong name: the name alone is the gap
                code, gaps = self.check(self.by_base(wide_m, wide_sha, named))
                self.assertEqual((code, len(gaps)), (1, 1), gaps)
                self.assertIn(f"названа база {named}, а сверка идёт по {configured}", gaps[0])
        code, gaps = self.check(self.by_base(wide_m, wide_sha, "nosuchref"))
        self.assertEqual((code, len(gaps)), (1, 1), gaps)
        self.assertIn(f"названа база nosuchref, а сверка идёт по {configured}: у названной нет merge-base с HEAD",
                      gaps[0])
        # another name of the configured base, or of its merge-base with HEAD, starts the same diff: not a gap
        for named in ("origin/main", "refs/remotes/origin/main", "main", self.base, self.base[:12]):
            with self.subTest(same=named):
                self.assertEqual(self.check(self.by_base(wide_m, wide_sha, named)), (0, []))
                self.assertEqual(self.check(self.by_base(narrow_m, narrow_sha, named))[0], 1)
        # the round-2 form names a base too: `since=…: K изменено по stop_gate.py --diff-digest <base>`
        self.git("checkout", "-q", "feat")
        tail = f"since={self.r1}: 1 изменено по stop_gate.py --diff-digest"
        self.assertEqual(self.check(f"19 из 19 (sha256={self.main_sha}, {tail} origin/main --since {self.r1})"), (0, []))
        code, gaps = self.check(f"16 из 16 (sha256={self.x_sha}, {tail} origin/x --since {self.r1})")
        self.assertEqual((code, len(gaps)), (1, 2), gaps)
        self.assertIn("названа база origin/x", gaps[0])
        self.assertIn(f"M=16/sha256={self.x_sha} не совпадает с фактом M=19/sha256={self.main_sha}", gaps[1])
        # the configured base is what the settings say: with baseRef=origin/x the same report is the true one
        self.properties("baseRef=origin/x\n")
        self.assertEqual(self.check(self.by_base(self.x_m, self.x_sha, "origin/x")), (0, []))
        code, gaps = self.check(self.by_base(self.main_m, self.main_sha, "origin/main"))
        self.assertEqual((code, len(gaps)), (1, 2), gaps)
        self.assertIn("названа база origin/main, а сверка идёт по настроенной базе refs/remotes/origin/x", gaps[0])

    def test_the_listed_paths_are_the_changed_paths_of_the_configured_base(self):
        paths = self.paths()
        self.assertEqual(len(paths), self.main_m)
        shown = "(stop_gate.py --diff-digest refs/remotes/origin/main --list)"
        full = f"{self.main_m} из {self.main_m} — " + ", ".join(paths)
        self.assertEqual(self.check(full), (0, []))
        self.assertEqual(self.check(full, cwd=os.path.join(self.repo, "src")), (0, []), "from a subdirectory")
        self.assertEqual(self.check(full, "--repo", self.repo, cwd=self.outside), (0, []))
        self.assertEqual(self.check(f"{self.main_m} из {self.main_m}, фичи 1 из 1 — "
                                    + ", ".join(f"`./{p}`" for p in reversed(paths)) + "; фичи 1 из 1"), (0, []))
        # three real paths of a diff of 19
        for where in ((), ("--repo", self.repo)):
            code, gaps = self.check("3 из 3 — src/G0.java, src/G1.java, src/G2.java", *where,
                                    cwd=self.outside if where else None)
            self.assertEqual(code, 1)
            self.assertEqual(gaps, [
                f"в «Осмотрено» M=3 не совпадает с фактом M=19 {shown}",
                "в «Осмотрено» не названы пути диффа (16): " + ", ".join(paths[:10]) + " … и ещё 6"])
        # the right M, one path that is not in the diff
        code, gaps = self.check(f"{self.main_m} из {self.main_m} — " + ", ".join(paths[:-1] + ["src/Nope.java"]))
        self.assertEqual(code, 1)
        self.assertEqual(gaps, ["в «Осмотрено» названы пути вне диффа (1): src/Nope.java",
                                f"в «Осмотрено» не названы пути диффа (1): {paths[-1]}"])
        # more paths than the diff has
        code, gaps = self.check(f"{self.main_m + 1} из {self.main_m + 1} — " + ", ".join(paths + ["`docs/a, b.md`"]))
        self.assertEqual(code, 1)
        self.assertEqual(gaps, [f"в «Осмотрено» M=20 не совпадает с фактом M=19 {shown}",
                                "в «Осмотрено» названы пути вне диффа (1): `docs/a, b.md`"])
        # an uncommitted and an untracked file are in the diff, as in stop_gate.py --diff-digest
        kit.write(os.path.join(self.repo, "README.md"), "edited\n")
        kit.write(os.path.join(self.repo, "notes.txt"), "new\n")
        code, gaps = self.check(full)
        self.assertEqual(code, 1)
        self.assertEqual(gaps, [f"в «Осмотрено» M=19 не совпадает с фактом M=21 {shown}",
                                "в «Осмотрено» не названы пути диффа (2): README.md, notes.txt"])
        self.assertEqual(self.check("21 из 21 — README.md, notes.txt, " + ", ".join(paths)), (0, []))
        os.remove(os.path.join(self.repo, "notes.txt"))
        self.git("checkout", "-q", "--", "README.md")
        # M <= 15: the list is the only form, and it is compared the same way
        self.git("update-ref", "refs/remotes/origin/r1", self.r1)
        self.properties("baseRef=origin/r1\n")
        self.assertEqual(self.paths("refs/remotes/origin/r1"), ["src/F0.java"])
        self.assertEqual(self.check("1 из 1 — src/F0.java"), (0, []))
        code, gaps = self.check("1 из 1 — src/F1.java")
        self.assertEqual(code, 1)
        self.assertEqual(gaps, ["в «Осмотрено» названы пути вне диффа (1): src/F1.java",
                                "в «Осмотрено» не названы пути диффа (1): src/F0.java"])
        code, gaps = self.check("2 из 2 — src/F0.java, src/F1.java")
        self.assertEqual(code, 1)
        self.assertEqual(gaps, ["в «Осмотрено» M=2 не совпадает с фактом M=1 (stop_gate.py --diff-digest "
                                "refs/remotes/origin/r1 --list)",
                                "в «Осмотрено» названы пути вне диффа (1): src/F1.java"])
        # a form that is already a gap still gets its M compared
        code, gaps = self.check(f"5 из 5 (sha256={self.main_sha} по stop_gate.py --diff-digest origin/r1)")
        self.assertEqual(code, 1)
        self.assertEqual(gaps, ["при M <= 15 перечислите осмотренные файлы после «—»",
                                "в «Осмотрено» M=5 не совпадает с фактом M=1 (stop_gate.py --diff-digest "
                                "refs/remotes/origin/r1 --list)"])

    def test_a_partial_review_names_exactly_the_unread_changed_paths(self):
        paths = self.paths()
        unread = ["src/G0.java", "src/G1.java"]
        read = [p for p in paths if p not in unread]

        def partial(body, *args, **kwargs):
            return self.check(body, *args, verdict="CHANGES REQUESTED", **kwargs)

        # the right unread list, with and without the list of the read paths
        self.assertEqual(partial("18 из 19 — не прочитаны: src/G0.java"), (0, []))
        self.assertEqual(partial("18 из 19 — не прочитаны: src/G0.java", "--repo", self.repo, cwd=self.outside), (0, []))
        self.assertEqual(partial("17 из 19 — не прочитаны: `src/G0.java`, ./src/G1.java — исчерпан бюджет"), (0, []))
        self.assertEqual(partial(f"17 из 19 — {', '.join(read)}; не прочитаны: {', '.join(unread)}"), (0, []))
        self.assertEqual(partial(f"17 из 19, фичи 1 из 1 — {', '.join(read)} (не прочитаны: {', '.join(unread)})."),
                         (0, []))
        self.assertEqual(partial("0 из 19 — не прочитаны: " + ", ".join(paths)), (0, []))
        # APPROVED stays forbidden
        code, gaps = self.check("18 из 19 — не прочитаны: src/G0.java")
        self.assertEqual(gaps, ["VERDICT: APPROVED запрещён при неполном осмотре (18 из 19)"])
        # an invented M
        code, gaps = partial("2 из 3 — не прочитаны: src/G0.java")
        self.assertEqual(gaps, ["в «Осмотрено» M=3 не совпадает с фактом M=19 (stop_gate.py --diff-digest "
                                "refs/remotes/origin/main --list)"])
        # an unread path that is not in the diff
        code, gaps = partial("18 из 19 — не прочитаны: src/Nope.java")
        self.assertEqual(gaps, ["в «не прочитаны» названы пути вне диффа (1): src/Nope.java"])
        # fewer unread paths than M - N
        code, gaps = partial("17 из 19 — не прочитаны: src/G0.java")
        self.assertEqual(gaps, ["в «Осмотрено» 17 из 19: непрочитанных путей должно быть 2, а в «не прочитаны» "
                                "названо 1"])
        # the read paths are listed, and one changed path is in neither list
        code, gaps = partial(f"17 из 19 — {', '.join(read[:-1])}; не прочитаны: {', '.join(unread)}")
        self.assertEqual(gaps, ["в «Осмотрено» не названы ни прочитанными, ни непрочитанными пути диффа (1): "
                                + read[-1]])
        # ... a path in both lists, a read path that is not in the diff
        code, gaps = partial(f"17 из 19 — {', '.join(read[:-1])}, src/G0.java, src/Nope.java; "
                             f"не прочитаны: {', '.join(unread)}")
        self.assertEqual(gaps, ["в «Осмотрено» пути названы и прочитанными, и непрочитанными (1): src/G0.java",
                                "в «Осмотрено» прочитанными названы пути вне диффа (1): src/Nope.java",
                                "в «Осмотрено» не названы ни прочитанными, ни непрочитанными пути диффа (1): "
                                + read[-1]])

    def test_only_the_default_base_falls_back_to_a_local_main_or_master(self):
        compact = self.by_config(self.main_m, self.main_sha)
        listed = f"{self.main_m} из {self.main_m} — " + ", ".join(self.paths())
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        for label, setup in (
            ("unset: the local main", lambda: None),
            ("the default written out: the local main", lambda: self.properties("baseRef=origin/main\n")),
            ("no main: the local master", lambda: self.git("branch", "-m", "main", "master")),
        ):
            with self.subTest(label):
                setup()
                self.assertEqual(self.check(compact), (0, []))
                self.assertEqual(self.check(listed), (0, []))
                self.assertEqual(self.check(self.by_config(self.x_m, self.x_sha))[0], 1)
        # neither branch: there is no base, and no report is accepted
        self.git("branch", "-m", "master", "trunk")
        for body in (compact, listed, "18 из 19 — не прочитаны: src/G0.java"):
            with self.subTest(body=body[:24]):
                code, gaps = self.check(body, verdict="CHANGES REQUESTED")
                self.assertEqual(code, 1)
                self.assertEqual(gaps, [
                    "база для git-сверки «Осмотрено» не определена: настроенная база origin/main "
                    "(refs/remotes/origin/main; baseRef из gauntlet/config/gauntlet.properties, без него - "
                    f"origin/main) не указывает на коммит в {self.repo}, локальных веток main и master тоже нет"])
        # a base of the settings that is not a commit never falls back, whatever the report names
        self.git("branch", "-m", "trunk", "main")
        self.properties("baseRef=origin/gone\n")
        for body in (compact, listed, self.by_base(self.main_m, self.main_sha, "main")):
            with self.subTest(body=body[:24]):
                code, gaps = self.check(body)
                self.assertEqual(code, 1)
                self.assertEqual(gaps, [
                    "база для git-сверки «Осмотрено» не определена: настроенная база origin/gone "
                    "(refs/remotes/origin/gone; baseRef из gauntlet/config/gauntlet.properties, без него - "
                    f"origin/main) не указывает на коммит в {self.repo}"])

    def test_base_ref_is_read_by_java_properties_rules(self):
        x_report, main_report = self.by_config(self.x_m, self.x_sha), self.by_config(self.main_m, self.main_sha)
        for label, text, base in (
            ("colon", "baseRef: origin/x\n", "x"),
            ("blank", "baseRef origin/x\n", "x"),
            ("spaced equals", "baseRef = origin/x\n", "x"),
            ("tab, comment with leading blanks", "  # baseRef=origin/y\nbaseRef\torigin/x\n", "x"),
            ("! comment", "baseRef=origin/x\n! baseRef=origin/y\n", "x"),
            ("indented ! comment", "baseRef=origin/x\n   ! baseRef=origin/y\n", "x"),
            ("the last assignment wins", "baseRef=origin/main\nbaseRef: origin/x\n", "x"),
            ("the last assignment wins back", "baseRef origin/x\nbaseRef=origin/main\n", "main"),
            ("CRLF", "baseRef=origin/main\r\nbaseRef=origin/x\r\n", "x"),
            ("empty value - the default", "baseRef=origin/x\nbaseRef=\n", "main"),
            ("unset - the default", "pitThreads=2\n", "main"),
        ):
            with self.subTest(label):
                self.properties(text)
                good, bad = (x_report, main_report) if base == "x" else (main_report, x_report)
                self.assertEqual(self.check(good), (0, []), text)
                code, gaps = self.check(bad)
                self.assertEqual(code, 1, text)
                self.assertIn("не совпадает с фактом", gaps[0])

    def test_unsupported_properties_syntax_fails_closed(self):
        for label, text in (
            ("continuation", "baseRef=origin/\\\n    x\n"),
            ("continuation of another key", "note=a \\\nbaseRef=origin/x\n"),
            ("escape in a key", "base\\Ref=origin/x\n"),
            ("escape in the value", "baseRef=origin/\\x\n"),
            ("blank inside the value", "baseRef=origin/x # base\n"),
        ):
            with self.subTest(label):
                self.properties(text)
                for report_text in (self.by_config(self.x_m, self.x_sha), self.by_config(self.main_m, self.main_sha)):
                    code, gaps = self.check(report_text)
                    self.assertEqual(code, 1, text)
                    self.assertIn("база для git-сверки «Осмотрено» не определена", gaps[0])
                    self.assertIn("gauntlet/config/gauntlet.properties", gaps[0])
        # an escaped backslash at the end is not a continuation, and a backslash in another key's value is its own
        self.properties("pattern=a\\\\\nbaseRef=origin/x\n")
        self.assertEqual(self.check(self.by_config(self.x_m, self.x_sha)), (0, []))

    def test_a_local_branch_or_tag_named_like_the_base_does_not_change_the_verdict(self):
        for kind in ("heads", "tags"):
            with self.subTest(kind):
                shadow = f"refs/{kind}/origin/main"
                self.git("update-ref", shadow, self.side)
                try:
                    # git itself now reads origin/main as the shadow (and warns that the name is ambiguous)
                    seen = subprocess.run(["git", "rev-parse", "origin/main"], cwd=self.repo, stdout=subprocess.PIPE,
                                          stderr=subprocess.DEVNULL, text=True).stdout.strip()
                    self.assertEqual(seen, self.side)
                    for body in (self.by_config(self.main_m, self.main_sha), self.by_base(self.main_m, self.main_sha)):
                        self.assertEqual(self.check(body), (0, []), body)
                    for body in (self.by_config(self.x_m, self.x_sha), self.by_base(self.x_m, self.x_sha)):
                        code, gaps = self.check(body)
                        self.assertEqual(code, 1, body)
                        self.assertIn(f"не совпадает с фактом M={self.main_m}/sha256={self.main_sha}", gaps[0])
                    self.properties("baseRef=origin/main\n")
                    self.assertEqual(self.check(self.by_config(self.main_m, self.main_sha)), (0, []))
                finally:
                    self.git("update-ref", "-d", shadow)
                    shutil.rmtree(os.path.join(self.repo, "gauntlet"), ignore_errors=True)

    def test_full_base_ref_rule(self):
        m = module()
        self.git("branch", "upstream/main", self.base)
        self.git("branch", "topic", self.base)
        for value, full in (
            ("refs/remotes/origin/main", "refs/remotes/origin/main"),
            ("refs/heads/topic", "refs/heads/topic"),
            ("origin/main", "refs/remotes/origin/main"),
            ("origin/x", "refs/remotes/origin/x"),
            ("origin/no-such", "refs/remotes/origin/no-such"),     # a configured remote: its namespace, never a branch
            ("upstream/main", "refs/heads/upstream/main"),        # no remote `upstream`: the local branch
            ("topic", "refs/heads/topic"),
            ("main", "refs/heads/main"),
            ("no-such", "no-such"),
            ("v1.0", "v1.0"),
        ):
            with self.subTest(value):
                self.assertEqual(m.full_base_ref(self.repo, value), full)
        self.git("remote", "add", "upstream", os.path.join(self.tmp, "no-such-upstream.git"))
        self.assertEqual(m.full_base_ref(self.repo, "upstream/main"), "refs/remotes/upstream/main")

    def test_reviewer_report_gaps_is_what_the_cli_prints(self):
        m = module()
        listed = ", ".join(self.paths())
        for body in (self.by_base(self.main_m, self.main_sha), self.by_base(self.main_m + 1, self.main_sha),
                     self.by_config(self.main_m, self.main_sha, k=3), f"{self.main_m} из {self.main_m}",
                     self.by_base(self.x_m, self.x_sha, "origin/x"), f"{self.main_m} из {self.main_m} — {listed}",
                     "3 из 3 — src/G0.java, src/G1.java, src/Nope.java", "18 из 19 — не прочитаны: src/Nope.java"):
            with self.subTest(body):
                text = f"VERDICT: APPROVED\nОсмотрено: файлы диффа {body}\nResidual risks: нет\n"
                code, gaps = self.check(body)
                self.assertEqual(m.reviewer_report_gaps(text, self.repo), gaps)
                self.assertEqual(m.reviewer_report_gaps(text, os.path.join(self.repo, "src")), gaps)
                self.assertEqual(code, 1 if gaps else 0)


    def text(self, body, *args, cwd=None):
        """(exit code, stdout) of report_check.py --reviewer without --json (revision 4.21.0, item 8.3)."""
        self.counter += 1
        path = kit.write(os.path.join(self.reports, f"mode-{self.counter}.md"),
                         f"VERDICT: APPROVED\nОсмотрено: файлы диффа {body}\nResidual risks: нет\n")
        r = subprocess.run([sys.executable, tool(), "--reviewer", *args, path], cwd=cwd or self.repo,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        return r.returncode, r.stdout.strip()

    def test_the_verdict_names_git_and_the_base_or_the_form_alone(self):
        # revision 4.21.0, item 8.3: an OK of the form alone (outside git) must not read as an OK against git
        true, wrong = self.by_base(self.main_m, self.main_sha), self.by_base(self.main_m + 1, self.main_sha)
        git = "(сверено с git, база refs/remotes/origin/main)"
        self.assertEqual(self.text(true), (0, f"report_check (--reviewer): OK {git}"))
        self.assertEqual(self.text(true, "--repo", self.repo, cwd=self.outside),
                         (0, f"report_check (--reviewer): OK {git}"))
        code, out = self.text(wrong)
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("report_check (--reviewer): в «Осмотрено» M=") and out.endswith(git), out)
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.properties("baseRef=origin/nowhere\n")
        code, out = self.text(true)
        self.assertEqual(code, 1)
        self.assertTrue(out.endswith("(сверено с git, база не определена)"), out)
        if subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=self.outside, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0:
            self.skipTest(f"{self.outside} lies inside a git work tree")
        self.assertEqual(self.text(wrong, cwd=self.outside),
                         (0, "report_check (--reviewer): OK (только форма: вне git)"))
        code, out = self.text(f"{self.main_m} из {self.main_m}", cwd=self.outside)
        self.assertEqual(code, 1)
        self.assertTrue(out.endswith("(только форма: вне git)"), out)

    def test_json_gives_the_mode(self):
        true = self.by_base(self.main_m, self.main_sha)
        for cwd, mode in ((self.repo, "git"), (self.outside, "form")):
            if cwd == self.outside and subprocess.run(
                ["git", "rev-parse", "--show-toplevel"], cwd=self.outside, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ).returncode == 0:
                self.skipTest(f"{self.outside} lies inside a git work tree")
            with self.subTest(mode=mode):
                self.counter += 1
                path = kit.write(os.path.join(self.reports, f"json-{self.counter}.md"),
                                 f"VERDICT: APPROVED\nОсмотрено: файлы диффа {true}\nResidual risks: нет\n")
                r = subprocess.run([sys.executable, tool(), "--reviewer", "--json", path], cwd=cwd,
                                   stdout=subprocess.PIPE, text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
                self.assertEqual(json.loads(r.stdout)["mode"], mode, r.stdout)

    def test_reviewer_explicit_non_git_repo_reports_not_git(self):
        if subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=self.outside, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0:
            self.skipTest(f"{self.outside} lies inside a git work tree")
        true = self.by_base(self.main_m, self.main_sha)
        self.counter += 1
        path = kit.write(os.path.join(self.reports, f"nongit-{self.counter}.md"),
                         f"VERDICT: APPROVED\nОсмотрено: файлы диффа {true}\nResidual risks: нет\n")
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        expected_gap = f"--repo {self.outside}: не рабочее дерево git"
        r = subprocess.run([sys.executable, tool(), "--reviewer", "--repo", self.outside, path], cwd=self.outside,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(expected_gap, r.stdout)
        self.assertTrue(r.stdout.strip().endswith("(вне git)"), r.stdout)
        self.assertNotIn("база", r.stdout + r.stderr)
        self.assertNotIn("сверено с git", r.stdout + r.stderr)
        rj = subprocess.run([sys.executable, tool(), "--reviewer", "--repo", self.outside, "--json", path],
                            cwd=self.outside, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        self.assertEqual(rj.returncode, 1, rj.stdout + rj.stderr)
        data = json.loads(rj.stdout)
        self.assertEqual(data["exit_code"], 1)
        self.assertFalse(data["ok"])
        self.assertEqual(data["mode"], "form")
        self.assertEqual(data["gaps"], [expected_gap])
        # Python API with explicit non-git repo_path gives the same finding without unhandled exception
        gaps = module().reviewer_gaps(open(path, encoding="utf-8").read(), repo_path=self.outside)
        self.assertEqual(gaps, [expected_gap])
        # Non-reviewer mode on a non-git --repo never prints reviewer's «база …» in the header
        kit.write(os.path.join(self.outside, "note.txt"), "hello\n")
        card = kit.write(os.path.join(self.reports, f"nongit-card-{self.counter}.md"),
                         report("«рабочее дерево»",
                                ("1. Запись на месте [гарантия]", "   - файл: `note.txt:1` «hello»"),
                                coverage="1 из 1"))
        rc = subprocess.run([sys.executable, tool(), "--repo", self.outside, card], cwd=self.outside,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        self.assertEqual(rc.returncode, 0, rc.stdout + rc.stderr)
        self.assertNotIn("база", rc.stdout + rc.stderr)


class Revision421QuoteEscapeTest(Base):
    """Revision 4.21.0, item 8.1: a \\uXXXX escape and the character it names are one character on either side of a
    quote (an agent CLI passes an escape in a tool parameter as the character itself); an escaped backslash is not."""

    def test_an_escape_in_the_source_matches_the_character_in_the_quote_and_back(self):
        b, nbsp = chr(92), chr(0xA0)
        sha = self.add("src/Money.java", f'class Money {{\n    String a = "1{b}u00A0000";\n    String c = "x{nbsp}y";\n'
                                         f'    String d = "{b}{b}u0041";\n    String e = "{b}uD83D{b}uDE00";\n}}\n')
        for line, quote in ((2, f'String a = "1{nbsp}000";'), (3, f'String c = "x{b}u00A0y";'),
                            (2, f'String a = "1{b}U000000A0000";'), (5, f'String e = "{chr(0x1F600)}";')):
            with self.subTest(quote=quote):
                claims = self.claim(1, "Строка", evidence=(f"   - файл: `src/Money.java:{line}` «{quote}»",))
                self.assert_code(self.check(report(sha, claims)), 0, "совпало 1")
        # «\\u0041» is a backslash and «u0041», not «A»: the escaped backslash stays as written
        claims = self.claim(1, "Строка", evidence=('   - файл: `src/Money.java:4` «String d = "A";»',))
        self.assert_code(self.check(report(sha, claims)), 1, "РАСХОЖДЕНИЕ src/Money.java:4")
        claims = self.claim(1, "Строка", evidence=(f'   - файл: `src/Money.java:4` «String d = "{b}{b}u0041";»',))
        self.assert_code(self.check(report(sha, claims)), 0, "совпало 1")

    def test_git_diff_is_re_run_without_an_external_diff_or_textconv(self):
        marker = os.path.join(self.tmp, "external-ran")
        program = kit.write(os.path.join(self.tmp, "ext.sh"), f"#!/bin/sh\necho ran > {shlex.quote(marker)}\n")
        os.chmod(program, 0o755)
        kit.write(os.path.join(self.repo, ".gitattributes"), "*.java diff=demo\n")
        sha = self.add("src/Order.java", ORDER.replace("a + b", "b + a"))
        self.git("config", "diff.external", program)
        self.git("config", "diff.demo.command", program)
        self.git("config", "diff.demo.textconv", program)
        before = tree_digest(self.repo)
        evidence = ("   - команда: `git diff --name-only HEAD~1 HEAD` (код 0) → «.gitattributes» «src/Order.java»",
                    "   - команда: `git diff HEAD~1 HEAD -- src/Order.java` (код 0) → «+        return b + a;»")
        result = self.check(report(sha, self.claim(1, "Перестановка", evidence=evidence)), "--run")
        self.assert_code(result, 0, "совпало 2")
        self.assertNotIn("не перезапускалась", result[1])
        self.assertFalse(os.path.exists(marker), "an external diff or textconv program ran during --run")
        self.assertEqual(tree_digest(self.repo), before, "git diff wrote to the repository or .git")

    def test_git_diff_worktree_refuses_clean_filter_while_two_commits_and_cached_rerun(self):
        marker = os.path.join(self.tmp, "clean-filter-ran")
        prog = kit.write(os.path.join(self.tmp, "clean.sh"), f"#!/bin/sh\necho ran >> {shlex.quote(marker)}\ncat\n")
        os.chmod(prog, 0o755)
        kit.write(os.path.join(self.repo, ".gitattributes"), "*.txt filter=probe\n")
        kit.write(os.path.join(self.repo, "f.txt"), "v1\n")
        self.git("add", ".gitattributes", "f.txt")
        self.commit("t1")
        sha = self.add("f.txt", "v2\n")
        self.git("config", "filter.probe.clean", shlex.quote(prog))    # a command line of the shell: TMPDIR may hold a space
        fp = os.path.join(self.repo, "f.txt")
        st = os.stat(fp)
        os.utime(fp, (st.st_atime + 10, st.st_mtime + 10))
        idx = os.path.join(self.repo, ".git", "index")
        idx_before = hashlib.sha256(open(idx, "rb").read()).hexdigest()
        refused = (
            "   - команда: `git diff` (код 0) → пусто",
            "   - команда: `git diff HEAD` (код 0) → пусто",
            "   - команда: `git diff --no-index f.txt f.txt` (код 0) → пусто",
            "   - команда: `git diff HEAD~1 HEAD f.txt` (код 0) → «+v2»",
            "   - команда: `git diff -S HEAD HEAD` (код 0) → пусто",
        )
        r = self.check(report(sha, self.claim(1, "Рабочее дерево", evidence=refused)), "--run")
        self.assert_code(r, 3, "НЕ ПЕРЕЗАПУСКАЛАСЬ")
        self.assertIn("не перезапускалось 5", r[1])
        self.assertIn("clean/process", r[1])
        self.assertIn("индекс", r[1])
        self.assertFalse(os.path.exists(marker), "clean filter ran on refused git diff forms")
        self.assertEqual(hashlib.sha256(open(idx, "rb").read()).hexdigest(), idx_before)
        allowed = (
            "   - команда: `git diff HEAD~1 HEAD -- f.txt` (код 0) → «+v2»",
            "   - команда: `git diff HEAD~1..HEAD -- f.txt` (код 0) → «+v2»",
            "   - команда: `git diff HEAD~1...HEAD -- f.txt` (код 0) → «+v2»",
            "   - команда: `git diff --cached` (код 0) → пусто",
            "   - команда: `git diff --staged HEAD~1 -- f.txt` (код 0) → «+v2»",
        )
        r2 = self.check(report(sha, self.claim(1, "Два коммита", evidence=allowed)), "--run")
        self.assert_code(r2, 0, "совпало 5")
        self.assertFalse(os.path.exists(marker), "clean filter ran on two-commit or --cached git diff")
        self.assertEqual(hashlib.sha256(open(idx, "rb").read()).hexdigest(), idx_before)

    def test_submodule_external_diff_does_not_run_on_diff_show_or_log(self):
        sub = os.path.join(self.tmp, "sub-origin")
        os.makedirs(sub)
        def gsub(cwd, *a):
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
            r = subprocess.run(["git", *a], cwd=cwd, env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
        gsub(sub, "init")
        kit.write(os.path.join(sub, "a.txt"), "s1\n")
        gsub(sub, "add", "a.txt"); gsub(sub, "commit", "-m", "s1")
        gsub(self.repo, "-c", "protocol.file.allow=always", "submodule", "add", sub, "sub")
        self.commit("add sub")
        sub_in = os.path.join(self.repo, "sub")
        kit.write(os.path.join(sub_in, "a.txt"), "s2\n")
        gsub(sub_in, "add", "a.txt"); gsub(sub_in, "commit", "-m", "s2")
        self.git("add", "sub")
        self.commit("bump sub")
        sha = self.git("rev-parse", "HEAD").strip()
        marker = os.path.join(self.tmp, "sub-ext-ran")
        prog = kit.write(os.path.join(self.tmp, "sub_ext.sh"), f"#!/bin/sh\necho \"$@\" >> {shlex.quote(marker)}\n")
        os.chmod(prog, 0o755)
        gsub(sub_in, "config", "diff.external", prog)
        self.git("config", "diff.submodule", "diff")
        bad = ("   - команда: `git diff --submodule=diff HEAD~1 HEAD` (код 0) → «Submodule»",)
        self.assert_code(self.check(report(sha, self.claim(1, "Подмодуль", evidence=bad)), "--run"), 3, "НЕ ПЕРЕЗАПУСКАЛАСЬ")
        self.assertFalse(os.path.exists(marker), "diff.external ran on refused --submodule=diff")
        good = (
            "   - команда: `git diff HEAD~1 HEAD` (код 0) → «Subproject commit»",
            "   - команда: `git show HEAD` (код 0) → «Subproject commit»",
            "   - команда: `git log -p -1` (код 0) → «Subproject commit»",
        )
        self.assert_code(self.check(report(sha, self.claim(1, "Подмодуль", evidence=good)), "--run"), 0, "совпало 3")
        self.assertFalse(os.path.exists(marker), "submodule diff.external ran during diff/show/log")

    def test_group_empty_after_unicode_unescape_is_bare(self):
        b = chr(92)
        for group in (f"«{b}u0020…»", f"«{b}u00a0…»", f"«{b}u00a0»"):
            with self.subTest(kind="file", group=group):
                claims = self.claim(1, "Пустая группа", evidence=(f"   - файл: `src/Order.java:4` {group}",))
                self.assert_code(self.check(report(self.sha, claims)), 1, "группы «…» без текста")
            with self.subTest(kind="command", group=group):
                claims = self.claim(1, "Пустая группа", evidence=(
                    f"   - команда: `git rev-parse HEAD` (код 0) → {group}",))
                self.assert_code(self.check(report(self.sha, claims), "--run"), 1, "группы «…» без текста")


class Revision422GitStatusFilterTest(Base):
    """Revision 4.22.0, item 3 / 8.4: re-running git in `--run` disables clean/process/smudge/required filters."""

    def marker_program(self, name):
        """(a clean filter that leaves a marker and passes its input on, the marker): one pair per sub-case."""
        marker = os.path.join(self.tmp, name + "-ran")
        prog = kit.write(os.path.join(self.tmp, name + ".sh"), f"#!/bin/sh\necho ran >> {shlex.quote(marker)}\ncat\n")
        os.chmod(prog, 0o755)
        return prog, marker

    def touch(self, path):
        """Moves the file's times on: Git then reads the file again - through its clean filter, if one is on."""
        st = os.stat(path)
        os.utime(path, (st.st_atime + 10, st.st_mtime + 10))

    def index_hash(self):
        with open(os.path.join(self.repo, ".git", "index"), "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    def test_git_rerun_subcommands_do_not_execute_clean_filter_when_mtime_updated(self):
        kit.write(os.path.join(self.repo, ".gitattributes"), "*.txt filter=probe\n")
        kit.write(os.path.join(self.repo, "f.txt"), "v1\n")
        self.git("add", ".gitattributes", "f.txt")
        self.commit("t1")
        sha = self.add("f.txt", "v2\n")
        self.git("config", "filter.probe.required", "true")
        fp = os.path.join(self.repo, "f.txt")
        idx_before = self.index_hash()
        for k, (cmd, exp) in enumerate((
            ("git status", "«nothing to commit»"),
            ("git status -s", "пусто"),
            ("git status --porcelain", "пусто"),
            ("git ls-files -m", "пусто"),
            ("git ls-files --modified", "пусто"),
            ("git blame f.txt", "«v2»"),
            ("git blame -s f.txt", "«v2»"),
        )):
            with self.subTest(cmd=cmd):
                # its own program and marker: a filter another sub-case started is not held against this one
                prog, marker = self.marker_program(f"clean-{k}")
                self.git("config", "filter.probe.clean", shlex.quote(prog))
                self.touch(fp)
                evidence = (f"   - команда: `{cmd}` (код 0) → {exp}",)
                # «nothing to commit» is a message of Git, and Git translates it: LC_ALL=C, set here and not left
                # to what the environment of the tests has
                res = self.check(report(sha, self.claim(1, "Без фильтров", evidence=evidence)), "--run", env={"LC_ALL": "C"})
                self.assert_code(res, 0, "совпало 1")
                self.assertFalse(os.path.exists(marker), f"filter.probe.clean executed during {cmd}")
                self.assertEqual(self.index_hash(), idx_before)

    def test_empty_driver_name_keeps_clean_tree_clean(self):
        # `filter=` in .gitattributes gives the files the driver with the empty name, and filter..clean is its
        # program: with an empty program Git starts nothing, overrides or not, and the test told nothing
        kit.write(os.path.join(self.repo, ".gitattributes"), "*.txt filter=\n")
        sha = self.add("f.txt", "v1\n")
        fp = os.path.join(self.repo, "f.txt")
        prog, marker = self.marker_program("clean-empty-name")
        # 11.9.5 (Astra 21): the value is a command line of the shell - a path with a space in it, unquoted, named
        # another program, and the control below failed before report_check was asked anything
        self.git("config", "filter..clean", shlex.quote(prog))
        self.git("config", "filter..required", "true")
        # the fixture is sharp: Git, run as it is, does start this driver
        self.touch(fp)
        self.git("status", "--porcelain")
        self.assertTrue(os.path.exists(marker), "Git did not start the driver with the empty name")
        os.remove(marker)
        self.touch(fp)
        self.assertEqual(module().Repo(self.repo).dirty(), ([], None))
        self.assertFalse(os.path.exists(marker), "the driver with the empty name ran in Repo.dirty()")
        for k, (cmd, exp) in enumerate((("git status --porcelain", "пусто"), ("git ls-files -m", "пусто"),
                                        ("git blame f.txt", "«v1»"))):
            with self.subTest(cmd=cmd):
                prog, marker = self.marker_program(f"clean-empty-name-{k}")
                self.git("config", "filter..clean", shlex.quote(prog))
                self.touch(fp)
                ev = (f"   - команда: `{cmd}` (код 0) → {exp}",)
                res = self.check(report(sha, self.claim(1, "Пустое имя драйвера", evidence=ev)), "--run")
                self.assert_code(res, 0, "совпало 1")
                self.assertFalse(os.path.exists(marker), f"the driver with the empty name ran during {cmd}")

    def test_non_utf8_driver_name_passes_raw_bytes_and_suppresses_required_filter(self):
        self.add("f.txt", "v1\n")
        ev = ("   - команда: `git status --porcelain` (код 0) → пусто",)
        marker = os.path.join(self.tmp, "nonutf8-clean-ran")
        prog = kit.write(os.path.join(self.tmp, "clean-ff.sh"), f"#!/bin/sh\necho ran >> {shlex.quote(marker)}\nexit 1\n")
        os.chmod(prog, 0o755)
        with open(os.path.join(self.repo, ".gitattributes"), "wb") as f:
            f.write(b"*.txt filter=drv\xff\n")
        self.git("add", ".gitattributes")
        self.commit("non-utf8 filter attr")
        sha2 = self.git("rev-parse", "--short=12", "HEAD").strip()
        with open(os.path.join(self.repo, ".git", "config"), "ab") as f:
            f.write(b'\n[filter "drv\xff"]\n\tclean = ' + prog.encode("utf-8") + b"\n\trequired = true\n")
        fp = os.path.join(self.repo, "f.txt")
        st = os.stat(fp)
        os.utime(fp, (st.st_atime + 10, st.st_mtime + 10))
        self.assertEqual(module().Repo(self.repo).dirty(), ([], None))
        self.assert_code(self.check(report(sha2, self.claim(1, "Не-UTF-8 драйвер", evidence=ev)), "--run"), 0, "совпало 1")
        self.assertFalse(os.path.exists(marker), "non-UTF-8 filter.clean executed")


class Revision422FilterKeyGitCannotTakeTest(Base):
    """Revision 4.22.0, contract 9.7: `git -c` takes the text up to the first = for the key, so a filter driver whose
    name holds = cannot be switched off. The report says so - the reason and the key as a bytes literal that gives its
    bytes back - instead of «рабочее дерево не чистое»."""

    NAMES = (b"non\xff=x", b"a=b", "драйвер=x".encode("utf-8"), b"q\\=\"'", b"=", b"x=\xfe\xff y")

    def driver(self, name, program):
        """Appends [filter "<name>"] with the clean program to the repository's configuration; the file as it was."""
        path = os.path.join(self.repo, ".git", "config")
        with open(path, "rb") as f:
            before = f.read()
        quoted = name.replace(b"\\", b"\\\\").replace(b'"', b'\\"')
        with open(path, "wb") as f:
            f.write(before + b'\n[filter "' + quoted + b'"]\n\tclean = ' + program.encode("utf-8") + b"\n\trequired = true\n")
        return path, before

    def assign(self, name):
        """Commits .gitattributes that gives *.txt the driver; the new revision."""
        with open(os.path.join(self.repo, ".gitattributes"), "wb") as f:
            f.write(b"*.txt filter=" + name + b"\n")
        self.git("add", "-A")
        self.commit("the driver of *.txt")
        return self.git("rev-parse", "HEAD").strip()

    def shown_key(self, text):
        """The key the reason shows, read back from its bytes literal."""
        m = re.search(r"ключ (b(?:'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")) нельзя передать через git -c", text)
        self.assertIsNotNone(m, text)
        return ast.literal_eval(m.group(1))

    def test_97_the_reason_and_the_key_reach_the_report(self):
        self.add("f.txt", "v1\n")
        evidence = ("   - команда: `git status --porcelain` (код 0) → пусто", "   - команда: `git ls-files -m` (код 0) → пусто")
        for k, name in enumerate(self.NAMES):
            marker = os.path.join(self.tmp, f"clean-ran-{k}")
            prog = kit.write(os.path.join(self.tmp, f"clean-{k}.sh"), f"#!/bin/sh\necho ran >> {shlex.quote(marker)}\ncat\n")
            os.chmod(prog, 0o755)
            # a name without a blank can stand in .gitattributes: git status, run as it is, would start the filter
            sha = self.assign(name) if b" " not in name else self.git("rev-parse", "HEAD").strip()
            text = report(sha, self.claim(1, "Ключ фильтра", evidence=evidence))
            path, before = self.driver(name, prog)
            key = b"filter." + name + b".clean"
            try:
                with self.subTest(name=name):
                    st = os.stat(os.path.join(self.repo, "f.txt"))
                    os.utime(os.path.join(self.repo, "f.txt"), (st.st_atime + 10, st.st_mtime + 10))
                    code, out, err = self.check(text, "--run")
                    self.assertEqual(code, 3, out + err)
                    self.assertNotIn("рабочее дерево не чистое", out)
                    lines = [l for l in out.splitlines() if "НЕ ПЕРЕЗАПУСКАЛАСЬ" in l]
                    self.assertEqual(len(lines), 2, out)                 # every command of the report, the same reason
                    for line in lines:
                        self.assertIn("фильтр Git не отключить: ключ ", line)
                        self.assertTrue(line.endswith(" нельзя передать через git -c - в имени драйвера «=»"), line)
                        self.assertEqual(self.shown_key(line), key)
                    self.assertIn("НЕ ВСЁ ПЕРЕПРОВЕРЕНО: не перезапускалось команд 2 из 2", out)
                    # the same through --json, through Repo.dirty() and through the argv of a git command
                    _, as_json, _ = self.check(text, "--run", "--json")
                    data = json.loads(as_json)
                    self.assertEqual(data["exit_code"], 3)
                    self.assertEqual([c["status"] for c in data["commands"]], ["skipped", "skipped"])
                    for c in data["commands"]:
                        self.assertEqual(self.shown_key(c["detail"]), key)
                    paths, why = module().Repo(self.repo).dirty()
                    self.assertIsNone(paths)
                    self.assertEqual(self.shown_key(why), key)
                    argv, reason = module().runnable("git status --porcelain", self.repo)
                    self.assertIsNone(argv)
                    self.assertEqual(reason, why)
                    self.assertFalse(os.path.exists(marker), "the filter ran")
            finally:
                with open(path, "wb") as f:
                    f.write(before)

    def test_97_a_dirty_tree_and_a_failed_git_status_are_told_apart(self):
        sha = self.add("f.txt", "v1\n")
        text = report(sha, self.claim(1, "Дерево", evidence=("   - команда: `git ls-files -m` (код 0) → пусто",)))
        self.assertEqual(module().Repo(self.repo).dirty(), ([], None))
        self.assert_code(self.check(text, "--run"), 0, "совпало 1")
        kit.write(os.path.join(self.repo, "new.txt"), "x\n")
        kit.write(os.path.join(self.repo, "f.txt"), "v2\n")
        paths, why = module().Repo(self.repo).dirty()
        self.assertEqual((len(paths), why), (2, None))
        self.assert_code(self.check(text, "--run"), 3, "рабочее дерево не чистое (2 путей в git status --porcelain)")
        os.remove(os.path.join(self.repo, "new.txt"))
        self.git("checkout", "-q", "--", "f.txt")
        self.assertEqual(module().Repo(self.repo).dirty(), ([], None))
        # git status that fails says nothing about the tree: its message is the reason, not one more changed path
        index = os.path.join(self.repo, ".git", "index")
        with open(index, "rb") as f:
            saved = f.read()
        with open(index, "wb") as f:
            f.write(b"not an index\n")
        try:
            paths, why = module().Repo(self.repo).dirty()
            self.assertIsNone(paths)
            self.assertTrue(why.startswith("git status: "), why)
            code, out, err = self.check(text, "--run")
            self.assertEqual(code, 3, out + err)
            self.assertNotIn("рабочее дерево не чистое", out)
            self.assertIn("НЕ ПЕРЕЗАПУСКАЛАСЬ `git ls-files -m` (строка отчёта 6): git status: ", out)
        finally:
            with open(index, "wb") as f:
                f.write(saved)

    def test_97_git_cuts_a_key_at_nul_and_no_driver_comes_of_it(self):
        # CHANGELOG and decision 4.22.3 say what happens with NUL: Git itself ends the name there, the section defines
        # no driver, and the helper - which reads the list of names split at NUL - has nothing to switch off
        self.add("f.txt", "v1\n")
        marker = os.path.join(self.tmp, "nul-clean-ran")
        prog = kit.write(os.path.join(self.tmp, "clean-nul.sh"), f"#!/bin/sh\necho ran >> {shlex.quote(marker)}\ncat\n")
        os.chmod(prog, 0o755)
        sha = self.assign(b"a")
        # what the helper answers before the section is written: the configuration of the machine may name drivers
        # of its own (git-lfs on a CI runner), so the answer is compared with this one and not with an empty list
        before = module().git_filter_overrides(self.repo)
        self.assertIsNone(before[1])
        # 11.9.4 (Astra 20): the keys are compared with the ones listed before the section is written - a driver
        # named `a` in the configuration of the user is none of this section
        names = ["git", "config", "--null", "--name-only", "--list"]
        was = collections.Counter(subprocess.run(names, cwd=self.repo, check=True, capture_output=True).stdout.split(b"\0"))
        with open(os.path.join(self.repo, ".git", "config"), "ab") as f:
            f.write(b'\n[filter "a\x00b"]\n\tclean = ' + shlex.quote(prog).encode("utf-8") + b"\n\trequired = true\n")
        listed = collections.Counter(subprocess.run(names, cwd=self.repo, check=True, capture_output=True).stdout.split(b"\0"))
        self.assertEqual(set(listed - was), {b"filter.a"})       # what the section adds: the key as Git lists it, cut at NUL
        self.assertEqual(was - listed, collections.Counter())
        fp = os.path.join(self.repo, "f.txt")
        st = os.stat(fp)
        os.utime(fp, (st.st_atime + 10, st.st_mtime + 10))
        self.assertEqual(module().git_filter_overrides(self.repo), before)
        self.assertEqual(module().Repo(self.repo).dirty(), ([], None))
        ev = ("   - команда: `git status --porcelain` (код 0) → пусто",)
        self.assert_code(self.check(report(sha, self.claim(1, "NUL в имени", evidence=ev)), "--run"), 0, "совпало 1")
        self.assertFalse(os.path.exists(marker), "a driver came of the key with NUL")

    def test_97_a_name_git_cuts_at_nul_into_a_whole_key_is_that_key(self):
        # CHANGELOG (contract 11.10.1, Astra 22): what is left of a name cut at NUL may be a whole key of another
        # driver. Git lists the section named <driver>.required<NUL>b as filter.<driver>.required, and the helper
        # handles it as the key it is: that driver is switched off, as it is for a section that names it
        self.add("f.txt", "v1\n")
        before = module().git_filter_overrides(self.repo)
        self.assertIsNone(before[1])
        self.assertNotIn("gauntlet-cut-at-nul", " ".join(before[0]))
        names = ["git", "config", "--null", "--name-only", "--list"]
        was = collections.Counter(subprocess.run(names, cwd=self.repo, check=True, capture_output=True).stdout.split(b"\0"))
        with open(os.path.join(self.repo, ".git", "config"), "ab") as f:
            f.write(b'\n[filter "gauntlet-cut-at-nul.required\x00b"]\n\trequired = false\n')
        listed = collections.Counter(subprocess.run(names, cwd=self.repo, check=True, capture_output=True).stdout.split(b"\0"))
        self.assertEqual(listed - was, collections.Counter({b"filter.gauntlet-cut-at-nul.required": 1}))
        overrides, reason = module().git_filter_overrides(self.repo)
        self.assertIsNone(reason)
        self.assertEqual(set(overrides[::2]), {"-c"})
        self.assertEqual(sorted(value for value in overrides[1::2] if value not in before[0]),
                         ["filter.gauntlet-cut-at-nul.clean=", "filter.gauntlet-cut-at-nul.process=",
                          "filter.gauntlet-cut-at-nul.required=false", "filter.gauntlet-cut-at-nul.smudge="])
        self.assertEqual(module().Repo(self.repo).dirty(), ([], None))


class ReviewerSec17ChecksTest(unittest.TestCase):
    """5.4.1 AC-5 and AC-6: all 7 mechanical checks of --reviewer and javap -cp Gradle cache in --run."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = kit.copy_kit(os.path.join(self.tmp.name, "repo"))
        kit.set_property(self.repo, "module", "")
        self.foo = "src/main/java/com/acme/Foo.java"
        self.foo_test = "src/test/java/com/acme/FooTest.java"
        kit.write(os.path.join(self.repo, self.foo), "package com.acme;\nclass Foo {\n    int v() { return 1; }\n}\n")
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-q", "-b", "feat/sec17")
        kit.write(os.path.join(self.repo, self.foo), "package com.acme;\nclass Foo {\n    int v() { return 2; }\n}\n")
        kit.write(os.path.join(self.repo, self.foo_test), "package com.acme;\nclass FooTest {\n    void ok() {}\n}\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "change")

    def git(self, *args):
        r = kit.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args], cwd=self.repo)
        self.assertEqual(r.code, 0, r)

    def make_report(self, verdict="APPROVED", seen=None, rows_override=None, drop_rows=(),
                    findings="blocker и major отсутствуют.", coverage=None, drop_section=None, extra_section=""):
        if seen is None:
            seen = f"Осмотрено: файлы диффа 2 из 2 — {self.foo}, {self.foo_test}"
        rows = []
        for n in range(1, 31):
            if n in drop_rows:
                continue
            if rows_override and n in rows_override:
                rows.append(rows_override[n])
            elif n in (4, 20, 23, 26, 27):
                rows.append(f"| {n} | Проверка {n} | да | `rg \"pattern\" src/` -> 0 совпадений |")
            else:
                rows.append(f"| {n} | Проверка {n} | не применимо | не затронуто диффом |")
        if coverage is None:
            coverage = (f"- Целиком: `{self.foo}`, `{self.foo_test}`.\n"
                        "- Частично: нет.\n- Не открытые: нет.")
        secs = [
            ("Чек-лист", "| № | Строка | Значение | Доказательство |\n|---|---|---|---|\n" + "\n".join(rows)),
            ("Находки", findings),
            ("Правила", "Нет."),
            ("Отброшенные гипотезы", f"Проверено `{self.foo}:3`: «int v() {{ return 2; }}»."),
            ("Не проверено", "Нет."),
            ("Риски решений карточки", "Нет."),
            ("Покрытие", coverage),
        ]
        body = "\n\n".join(f"## {k}\n\n{v}" for k, v in secs if k != drop_section)
        if extra_section:
            body += "\n\n" + extra_section
        return f"VERDICT: {verdict}\n{seen}\nResidual risks: нет\n\n{body}\n"

    def run_rev(self, text, *extra):
        path = kit.write(os.path.join(self.tmp.name, "rep.md"), text)
        return kit.run([sys.executable, "-B", tool(), "--reviewer", "--repo", self.repo, *extra, path])

    def test_all_seven_reviewer_checks_pass_and_catch_each_defect(self):
        # 0. Valid full 7-section report -> OK (and --base origin/main works)
        self.assertEqual(self.run_rev(self.make_report(), "--base", "origin/main").code, 0)
        # 1. Missing section + retired --strict CLI flag rejected with code 2 + Осмотрено inside Покрытие
        self.assertIn("отсутствуют разделы", self.run_rev(self.make_report(drop_section="Правила")).out)
        self.assertEqual(self.run_rev(self.make_report(), "--strict").code, 2)
        self.assertIn("Покрытие", self.run_rev(self.make_report(coverage="Осмотрено: всё")).out)
        # 2. < 30 rows & «не применимо» without reason
        self.assertIn("отсутствуют строки: 30", self.run_rev(self.make_report(drop_rows=(30,))).out)
        self.assertIn("без причины", self.run_rev(self.make_report(rows_override={2: "| 2 | X | не применимо | — |"})).out)
        # 3. Missing search command or count on row 23
        self.assertIn("след поиска", self.run_rev(self.make_report(rows_override={23: "| 23 | X | да | проверено глазами |"})).out)
        self.assertIn("след поиска", self.run_rev(self.make_report(rows_override={23: "| 23 | X | да | `rg catch src/` — чисто |"})).out)
        # 4. blocker/major on APPROVED fails
        r_sev = self.run_rev(self.make_report(verdict="APPROVED", findings="- [major] баг в `Foo.java`"))
        self.assertEqual(r_sev.code, 1, r_sev)
        self.assertIn("blocker/major", r_sev.out)
        # 5. file:line nonexistent / out-of-range / wrong quote
        self.assertIn("несуществующий", self.run_rev(self.make_report(findings="См. `src/NoSuch.java:1`.")).out)
        self.assertIn("выходит за пределы", self.run_rev(self.make_report(findings=f"См. `{self.foo}:99`.")).out)
        self.assertIn("цитата", self.run_rev(self.make_report(findings=f"См. `{self.foo}:3`: «return 999;»")).out)
        # 6a. CHANGES REQUESTED with unread modified existing src/main file fails
        r_unr = self.run_rev(self.make_report(
            verdict="CHANGES REQUESTED",
            seen=f"Осмотрено: файлы диффа 1 из 2 — {self.foo_test}; не прочитаны: {self.foo}",
            findings=f"- [major] `{self.foo_test}:1`: дефект",
            coverage=f"- Целиком: `{self.foo_test}`.\n- Не открытые: `{self.foo}`.",
        ))
        self.assertEqual(r_unr.code, 1, r_unr)
        self.assertIn("изменённые файлы продукта", r_unr.out)
        # 6b. M из M contradicted by non-binary unread in ## Покрытие
        r_lie = self.run_rev(self.make_report(
            coverage=f"- Целиком: `{self.foo}`.\n- Не открытые: `{self.foo_test}`.",
        ))
        self.assertEqual(r_lie.code, 1, r_lie)
        self.assertIn("неоткрытые небинарные файлы", r_lie.out)

    def test_transcript_cross_checks_coverage_full_and_partial_reads(self):
        rep = self.make_report()
        # Only Foo.java opened partially (lines 1-2 of 4), FooTest.java never opened -> FAIL
        tr_bad = kit.write(
            os.path.join(self.tmp.name, "bad.jsonl"),
            json.dumps({"type": "tool_use", "name": "Read", "input": {"file_path": self.foo, "offset": 1, "limit": 2}}) + "\n",
        )
        r_bad = self.run_rev(rep, "--transcript", tr_bad)
        self.assertEqual(r_bad.code, 1, r_bad)
        self.assertIn("не открывался в протоколе", r_bad.out)
        self.assertIn("покрывает не все", r_bad.out)
        # Full reads via Claude Read + Antigravity view_file -> OK
        tr_ok = kit.write(
            os.path.join(self.tmp.name, "ok.jsonl"),
            json.dumps({"type": "tool_use", "name": "Read", "input": {"file_path": os.path.join(self.repo, self.foo)}}) + "\n"
            + json.dumps({"name": "view_file", "arguments": {"AbsolutePath": os.path.join(self.repo, self.foo_test),
                                                             "StartLine": 1, "EndLine": 10}}) + "\n",
        )
        r_ok = self.run_rev(rep, "--transcript", tr_ok)
        self.assertEqual(r_ok.code, 0, r_ok)

    def test_run_javap_gradle_cache_jar_allowed_and_outside_jar_blocked(self):
        # Compile a tiny class into two jars: one inside GRADLE_USER_HOME cache, one in /tmp outside cache
        src_dir = os.path.join(self.tmp.name, "jsrc")
        cls_dir = os.path.join(self.tmp.name, "jcls")
        os.makedirs(cls_dir, exist_ok=True)
        src_file = kit.write(os.path.join(src_dir, "demo", "Ping.java"),
                             "package demo;\npublic class Ping { public String hi() { return \"ok\"; } }\n")
        self.assertEqual(kit.run(["javac", "-d", cls_dir, src_file]).code, 0)
        gradle_home = os.path.join(self.tmp.name, "gradle-home")
        cache_jar = os.path.join(gradle_home, "caches", "modules-2", "files-2.1",
                                 "demo", "ping", "1.0", "abc", "ping-1.0.jar")
        outside_jar = os.path.join(self.tmp.name, "outside.jar")
        os.makedirs(os.path.dirname(cache_jar), exist_ok=True)
        self.assertEqual(kit.run(["jar", "cf", cache_jar, "-C", cls_dir, "demo/Ping.class"]).code, 0)
        shutil.copy2(cache_jar, outside_jar)

        sha = kit.run(["git", "rev-parse", "HEAD"], cwd=self.repo).out.strip()
        env = dict(os.environ, GRADLE_USER_HOME=gradle_home, PYTHONDONTWRITEBYTECODE="1")

        # 1. javap -cp <gradle cache jar>: matching signature -> exit 0; mismatch -> output visible (not hidden)
        rep_ok = kit.write(
            os.path.join(self.tmp.name, "javap-ok.md"),
            report(sha, (
                "1. Сигнатура `Ping.hi` [гарантия]",
                f"   - команда: `javap -cp {cache_jar} demo.Ping` (код 0) → «java.lang.String hi();»",
            ), coverage="1 из 1"),
        )
        r_ok = subprocess.run([sys.executable, "-B", tool(), "--repo", self.repo, "--run", rep_ok],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)
        rep_miss = kit.write(
            os.path.join(self.tmp.name, "javap-miss.md"),
            report(sha, (
                "1. Сигнатура `Ping.missing` [гарантия]",
                f"   - команда: `javap -cp {cache_jar} demo.Ping` (код 0) → «java.lang.String missing();»",
            ), coverage="1 из 1"),
        )
        r_miss = subprocess.run([sys.executable, "-B", tool(), "--repo", self.repo, "--run", rep_miss],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        self.assertEqual(r_miss.returncode, 1, r_miss.stdout + r_miss.stderr)
        self.assertIn("java.lang.String hi();", r_miss.stdout)
        self.assertNotIn("вне репозитория, содержимое не выводится", r_miss.stdout)

        # 2. javap -cp <outside jar>: mismatch -> outside_reads blocks and hides output
        rep_out = kit.write(
            os.path.join(self.tmp.name, "javap-out.md"),
            report(sha, (
                "1. Внешний jar [гарантия]",
                f"   - команда: `javap -cp {outside_jar} demo.Ping` (код 0) → «java.lang.String missing();»",
            ), coverage="1 из 1"),
        )
        r_out = subprocess.run([sys.executable, "-B", tool(), "--repo", self.repo, "--run", rep_out],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        self.assertEqual(r_out.returncode, 1, r_out.stdout + r_out.stderr)
        self.assertIn("вне репозитория, содержимое не выводится", r_out.stdout)
        self.assertNotIn("java.lang.String hi();", r_out.stdout)

    def test_literal_dollar_before_closing_quote_in_split_words_and_run(self):
        words, reason = module().split_words('rg -c "class .*;$" src/')
        self.assertIsNone(reason)
        self.assertEqual(words, ["rg", "-c", "class .*;$", "src/"])
        for bad in ('rg -c "$HOME" src/', 'rg -c "$(id)" src/', 'rg -c "$ " src/', 'rg -c "`id`" src/'):
            with self.subTest(bad=bad):
                w, rsn = module().split_words(bad)
                self.assertIsNone(w)
                self.assertIn("в кавычках", rsn)
        sha = kit.run(["git", "rev-parse", "HEAD"], cwd=self.repo).out.strip()
        cmd = 'rg -c "package .*;$" src/' if shutil.which("rg") else 'git grep -c "package .*;$" src/'
        rep = kit.write(
            os.path.join(self.tmp.name, "dollar-end.md"),
            report(sha, (
                "1. Пакет в Foo.java [гарантия]",
                f"   - команда: `{cmd}` (код 0) → «Foo.java:1»",
            ), coverage="1 из 1"),
        )
        r = subprocess.run([sys.executable, "-B", tool(), "--repo", self.repo, "--run", rep],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_card_repo_resolves_card_refs_and_rejects_invalid_cli_uses(self):
        card_repo = os.path.join(self.tmp.name, "card-repo")
        kit.write(os.path.join(card_repo, "docs", "registry", "tasks", "demo.md"),
                  "# Карточка demo\nAC-1: вернуть 200 OK\n")
        rep_ok = self.make_report(findings="Проверено по `docs/registry/tasks/demo.md:2`: «AC-1: вернуть 200 OK». blocker и major отсутствуют.")
        self.assertEqual(self.run_rev(rep_ok).code, 1)
        self.assertEqual(self.run_rev(rep_ok, "--card-repo", card_repo).code, 0)

        rep_oob = self.make_report(findings="См. `docs/registry/tasks/demo.md:99`. blocker и major отсутствуют.")
        r_oob = self.run_rev(rep_oob, "--card-repo", card_repo)
        self.assertEqual(r_oob.code, 1, r_oob)
        self.assertIn("выходит за пределы", r_oob.out)

        rep_bad_q = self.make_report(findings="См. `docs/registry/tasks/demo.md:2`: «неверная цитата». blocker и major отсутствуют.")
        r_bad_q = self.run_rev(rep_bad_q, "--card-repo", card_repo)
        self.assertEqual(r_bad_q.code, 1, r_bad_q)
        self.assertIn("цитата", r_bad_q.out)

        # CLI validation: without --reviewer -> exit 2; nonexistent dir -> exit 2; with --hook -> rejected via hook release
        rep_path = kit.write(os.path.join(self.tmp.name, "rep-card.md"), rep_ok)
        r_no_rev = kit.run([sys.executable, "-B", tool(), "--card-repo", card_repo, rep_path])
        self.assertEqual(r_no_rev.code, 2, r_no_rev)
        r_missing = kit.run([sys.executable, "-B", tool(), "--reviewer", "--repo", self.repo,
                             "--card-repo", os.path.join(self.tmp.name, "missing-dir"), rep_path])
        self.assertEqual(r_missing.code, 2, r_missing)
        self.assertIn("нет такого каталога", r_missing.out)
        r_hook = subprocess.run([sys.executable, "-B", tool(), "--hook", "--card-repo", card_repo],
                                cwd=self.repo, input="{}", stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.assertEqual(r_hook.returncode, 0, r_hook.stdout + r_hook.stderr)
        self.assertIn("хук вызван неверно", json.loads(r_hook.stdout)["systemMessage"])

    def test_card_refs_resolve_via_env_worktree_and_coordinator_ref(self):
        m = module()
        ext_card = os.path.join(self.tmp.name, "ext-card")
        kit.write(os.path.join(ext_card, "docs", "drafts", "demo.md"), "# Draft\nAC-1: ok\n")
        rep_ext = self.make_report(findings="Сверено с `docs/drafts/demo.md:2`: «AC-1: ok». blocker и major отсутствуют.")
        old_env = os.environ.get("GAUNTLET_CARD_REPO")
        try:
            os.environ["GAUNTLET_CARD_REPO"] = ext_card
            self.assertEqual(m.reviewer_report_gaps(rep_ext, self.repo), [])
            self.assertEqual(self.run_rev(rep_ext).code, 0)
        finally:
            if old_env is None:
                os.environ.pop("GAUNTLET_CARD_REPO", None)
            else:
                os.environ["GAUNTLET_CARD_REPO"] = old_env

        wt_dir = os.path.join(self.tmp.name, "coord-wt")
        self.git("worktree", "add", "-q", "-b", "coordinator/wt-demo", wt_dir, "main")
        kit.write(os.path.join(wt_dir, "docs", "registry", "tasks", "wt-demo.md"), "\n# Card\nAC-2: строгий срез\n")
        kit.write(os.path.join(wt_dir, "src", "OnlyInWt.java"), "class OnlyInWt {}\n")
        rep_wt = self.make_report(findings="По `docs/registry/tasks/wt-demo.md:3`: «AC-2: строгий срез». blocker и major отсутствуют.")
        self.assertEqual(m.reviewer_report_gaps(rep_wt, self.repo), [])
        rep_leak = self.make_report(findings="По `src/OnlyInWt.java:1`. blocker и major отсутствуют.")
        self.assertTrue(any("OnlyInWt.java:1" in g for g in m.reviewer_report_gaps(rep_leak, self.repo)))

        self.assertEqual(kit.run(["git", "add", "docs/registry/tasks/wt-demo.md"], cwd=wt_dir).code, 0)
        self.assertEqual(kit.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "card commit"], cwd=wt_dir).code, 0)
        self.git("worktree", "remove", "--force", wt_dir)
        self.assertEqual(m.reviewer_report_gaps(rep_wt, self.repo), [])
        rep_bad = self.make_report(findings="По `docs/registry/tasks/wt-demo.md:3`: «чужая цитата». blocker и major отсутствуют.")
        self.assertTrue(any("цитата" in g for g in m.reviewer_report_gaps(rep_bad, self.repo)))

    def test_5_4_4_reviewer_unique_basename_cyrillic_spaces_docx_unread_and_negated_severity(self):
        m = module()
        kit.write(os.path.join(self.repo, "src", "sub", "UniqueHelper.java"), "package sub;\nclass UniqueHelper { int k = 7; }\n")
        kit.write(os.path.join(self.repo, "project_files", "Журнал решений REST.md"), "# Журнал\nРешение по as_of\n")
        kit.write(os.path.join(self.repo, "docs", "Dup.md"), "one\n")
        kit.write(os.path.join(self.repo, "sub", "Dup.md"), "two\n")
        with open(os.path.join(self.repo, "project_files", "ТЗ.docx"), "wb") as f:
            f.write(b"PK\x03\x04\x14\x00binary-docx")

        paths = [
            self.foo, self.foo_test, "src/sub/UniqueHelper.java",
            "project_files/Журнал решений REST.md", "docs/Dup.md", "sub/Dup.md", "project_files/ТЗ.docx",
        ]
        seen = "Осмотрено: файлы диффа 7 из 7 — " + ", ".join(paths)
        findings_ok = (
            "Дефектов уровня `blocker` и `major` на голове `10591504` не обнаружено.\n"
            "- F-1 (`minor`): проверен `UniqueHelper.java:2`: «int k = 7;» и "
            "`project_files/Журнал решений REST.md:2`: «Решение по as_of»."
        )
        cov_ok = (
            f"- Целиком: `{self.foo}`, `{self.foo_test}`, `src/sub/UniqueHelper.java`, "
            "`project_files/Журнал решений REST.md`, `docs/Dup.md`, `sub/Dup.md`\n"
            "- Не открытые: `project_files/ТЗ.docx` (бинарный контейнер `.docx`, проверен `prose_check.py`)"
        )
        rep_ok = self.make_report(seen=seen, findings=findings_ok, coverage=cov_ok)
        self.assertEqual(m.reviewer_report_gaps(rep_ok, self.repo), [])

        # Ambiguous short filename Dup.md:1 must still be rejected
        rep_dup = self.make_report(seen=seen, findings="См. `Dup.md:1`. blocker и major не обнаружено.", coverage=cov_ok)
        self.assertTrue(any("Dup.md:1" in g for g in m.reviewer_report_gaps(rep_dup, self.repo)))

        # Real [MAJOR] / prose major / table major findings must STILL fail when APPROVED
        for bad_finding in (
            "- [MAJOR] F-1: метрика отказа на `UniqueHelper.java:2` не обнаружена.",
            "- **MAJOR** в обработчике `UniqueHelper.java:2` нет проверки дублей.",
            "major — дубль не найден в журнале `UniqueHelper.java:2`.",
            "| № | Уровень |\n|---|---|\n| 1 | major |",
        ):
            gaps = m.reviewer_report_gaps(self.make_report(seen=seen, findings=bad_finding, coverage=cov_ok), self.repo)
            self.assertTrue(any("не должен содержать находок blocker/major" in g for g in gaps), bad_finding)

        # Unread modified text files inside parentheses, alongside .docx, with fake .docx suffix, or text-only .docx must fail
        kit.write(os.path.join(self.repo, "TODO list.md"), "todo\n")
        kit.write(os.path.join(self.repo, "docs", "spec.docx"), "plain text masquerading as docx\n")
        paths_ext = paths + ["TODO list.md", "docs/spec.docx"]
        seen_ext = f"Осмотрено: файлы диффа {len(paths_ext)} из {len(paths_ext)} — " + ", ".join(paths_ext)
        for bad_unread in (
            "(`Foo.java`)",
            "нет (`.docx` `src/Foo.java`)",
            "`src/Foo.java.docx`",
            "`TODO list.md`",
            "`docs/spec.docx`",
        ):
            cov_bad = "- Целиком: `src/FooTest.java`\n- Не открытые: " + bad_unread
            gaps = m.reviewer_report_gaps(self.make_report(seen=seen_ext, findings=findings_ok, coverage=cov_bad), self.repo)
            self.assertTrue(any("неоткрытые небинарные" in g for g in gaps), f"{bad_unread}: {gaps}")

        # core.quotePath=true with Cyrillic unique and duplicate basenames (git -z)
        self.git("config", "core.quotePath", "true")
        kit.write(os.path.join(self.repo, "папка", "Код.java"), "class Код { int x = 1; }\n")
        kit.write(os.path.join(self.repo, "папка", "DupCyr.md"), "one\n")
        kit.write(os.path.join(self.repo, "docs", "DupCyr.md"), "two\n")
        paths_cyr = paths_ext + ["папка/Код.java", "папка/DupCyr.md", "docs/DupCyr.md"]
        seen_cyr = f"Осмотрено: файлы диффа {len(paths_cyr)} из {len(paths_cyr)} — " + ", ".join(paths_cyr)
        cov_cyr = "- Целиком: `папка/Код.java`\n- Не открытые: `project_files/ТЗ.docx`"
        rep_cyr_ok = self.make_report(
            seen=seen_cyr,
            findings="Проверен `Код.java:1`: «int x = 1;». Дефектов blocker и major нет.",
            coverage=cov_cyr,
        )
        self.assertEqual(m.reviewer_report_gaps(rep_cyr_ok, self.repo), [])
        rep_cyr_dup = self.make_report(seen=seen_cyr, findings="См. `DupCyr.md:1`. Дефектов blocker и major нет.", coverage=cov_cyr)
        self.assertTrue(any("DupCyr.md:1" in g for g in m.reviewer_report_gaps(rep_cyr_dup, self.repo)))

    def test_5_5_0_command_with_shell_quoted_inner_backticks_and_double_backticks_runs(self):
        kit.write(os.path.join(self.repo, "docs", "ticks.md"), "alpha `beta` gamma\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "add ticks.md")
        rev = kit.run(["git", "rev-parse", "HEAD"], cwd=self.repo).out.strip()
        for cmd_span in (
            "``grep -n 'alpha `beta`' docs/ticks.md``",
            "`grep -n 'alpha `beta`' docs/ticks.md`",
        ):
            card = (
                f"## Карточка 4.1, проба; ревизия {rev}; модель carbon, high; лимит среды: не достигнут\n"
                "## Итог\nНайдено.\n"
                "## Проверено (покрытие: 1 из 1 по чек-листу; сверх карточки: 0)\n"
                "1. Поиск строки с бэктиками. [гарантия]\n"
                f"   - команда: {cmd_span} (код 0) → «1:alpha `beta` gamma»\n"
                "## Найдено сверх карточки\n- нет\n"
                "## Не проверено\n- нет\n"
                "## Вопросы и риски для координатора\n- нет\n"
            )
            path = kit.write(os.path.join(self.tmp.name, "card-ticks.md"), card)
            r = kit.run([sys.executable, "-B", tool(), "--repo", self.repo, "--run", path])
            self.assertEqual(r.code, 0, f"{cmd_span}: {r.out}")

    def test_5_5_0_duplicate_checklist_row_rejected_and_refutation_backticks_parsed(self):
        rep_ok = self.make_report()
        self.assertEqual(self.run_rev(rep_ok, "--checklist").code, 0)
        dup_text = rep_ok.replace(
            "\n\n## Находки\n",
            "\n| 1 | Проверка 1 дубль | да | повтор строки 1 при полном наборе 1..30 |\n\n## Находки\n",
            1,
        )
        r_dup = self.run_rev(dup_text, "--checklist")
        self.assertNotEqual(r_dup.code, 0, r_dup.out)
        self.assertIn("повторяются номера строк: 1", r_dup.out)

        rev = kit.run(["git", "rev-parse", "HEAD"], cwd=self.repo).out.strip()
        card = (
            f"## Карточка 4.4, проба; ревизия {rev}; модель carbon, high; лимит среды: не достигнут\n"
            "## Итог\nПроверено.\n"
            "## Проверено (покрытие: 1 из 1 по чек-листу; сверх карточки: 0)\n"
            "1. Несущий факт. [гарантия, несущее]\n"
            f"   - команда: `grep -n 'class' {self.foo}` (код 0) → «2:class Foo {{»\n"
            f"   - опровергло бы: строка с бэктиком; проверено: `grep -c 'alpha `beta`' {self.foo}` (код 1) → «0»\n"
            "## Найдено сверх карточки\n- нет\n## Не проверено\n- нет\n## Вопросы и риски для координатора\n- нет\n"
        )
        p = kit.write(os.path.join(self.tmp.name, "card-refut.md"), card)
        r = kit.run([sys.executable, "-B", tool(), "--repo", self.repo, "--run", p])
        self.assertEqual(r.code, 0, r.out)


if __name__ == "__main__":
    unittest.main()
