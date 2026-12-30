"""gauntlet/tools/prose_check.py: Rule 15 contour hygiene, relative Markdown links & anchors, and optional readme.maxChars."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import kit


def git(cwd, *args):
    r = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert r.returncode == 0, f"git {args}: {r.stderr}"
    return r.stdout


class ProseCheckTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = os.path.join(self.tmp.name, "repo")
        os.makedirs(self.repo)
        git(self.repo, "init", "-q", "-b", "main")
        shutil.copytree(
            os.path.join(kit.kit(), "gauntlet"),
            os.path.join(self.repo, "gauntlet"),
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        kit.write(os.path.join(self.repo, ".gitignore"), "/build/\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        self.tool = os.path.join(self.repo, "gauntlet", "tools", "prose_check.py")

    def run_prose(self, *args, cwd=None):
        return subprocess.run(
            [sys.executable, "-I", "-B", self.tool, *args],
            cwd=cwd or self.repo,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def test_rule15_detects_out_of_contour_traces_without_technical_prose_or_code_fence_false_positives(self):
        clean_doc = (
            "# Обработчик заказов\n\n"
            "Транзакция БД завершается командой commit после записи события; при конфликте ключей\n"
            "выполняется merge состояния по идентификатору операции (`--commit`, `merge_key`).\n"
            "Для обхода сбоя сокета используйте fix/workaround на уровне пула соединений.\n"
            "Матрица origin/destination задаёт маршруты доставки уведомлений.\n"
            "Checker Framework проверяет nullness-аннотации при компиляции.\n"
            "Перед записью модуль вызывает permission checker и health checker.\n"
            "Code reviewer во внешней системе аудита назначается по расписанию.\n"
            "Для операции требуется одобрение владельца счёта и проверка владельца карты.\n"
            "Одобрение владельца процесса требуется для отката.\n"
            "Сессии шага авторизации живут 5 минут.\n"
            "Поле `checker` хранит имя проверяющего модуля.\n"
            "Класс `reviewer` из пакета audit.\n"
            "Параметр `specifier` задаёт формат сериализации.\n"
            "Метод `hardener` вызывается при инициализации фильтра.\n"
            "См. файлы `release/notes.md`, `fix/FIX44.xml` и блокировку `origin/main.lock` в `origin/mainline`.\n"
            "Следующий шаг плана миграции БД выполняется без остановки трафика.\n"
            "Сериализация использует [Jackson](https://github.com/FasterXML/jackson-databind).\n\n"
            "```sql\n"
            "MERGE INTO orders USING staging ON (orders.id = staging.id);\n"
            "COMMIT;\n"
            "```\n\n"
            "~~~bash\n"
            "# Пример в блоке кода не считается утечкой прозы:\n"
            "./gradlew gauntletFast && git push origin main\n"
            "~~~\n\n"
            "> ```markdown\n"
            "> Внутри цитаты с кодом: PR #1, reviewer и [пример](missing.md)\n"
            "> ```\n\n"
            "- Шаг списка с отступом блока кода:\n\n"
            "    ```bash\n"
            "    git checkout -b feat/demo && ./gradlew mutationGate\n"
            "    ```\n"
        )
        kit.write(os.path.join(self.repo, "docs", "architecture.md"), clean_doc)
        r_clean = self.run_prose("docs/architecture.md")
        self.assertEqual(r_clean.returncode, 0, r_clean.stdout + r_clean.stderr)
        self.assertIn("PROSE CHECK OK (1 file(s))", r_clean.stdout)

        leaky_cases = (
            ("Добавлено в PR #42 для идемпотентности.\n", "out-of-contour:pr"),
            ("Этот PR добавляет проверку подписи.\n", "out-of-contour:pr"),
            ("В PR обновлён обработчик повторов.\n", "out-of-contour:pr"),
            ("После PR включён лимит очереди.\n", "out-of-contour:pr"),
            ("См. Issue #42 для контекста.\n", "out-of-contour:pr"),
            ("См. Pull request #7.\n", "out-of-contour:pr"),
            ("См. https://github.com/example/service/pull/15 для контекста.\n", "out-of-contour:github"),
            ("На GitHub опубликован журнал прогона.\n", "out-of-contour:github"),
            ("Ветка origin/main уже содержит миграцию.\n", "out-of-contour:branch"),
            ("Изменения слиты в origin/main.\n", "out-of-contour:branch"),
            ("Сборка идёт из origin/develop.\n", "out-of-contour:branch"),
            ("Патч перенесён в origin/release/1.2.\n", "out-of-contour:branch"),
            ("Ветка `origin/main` уже содержит миграцию.\n", "out-of-contour:branch"),
            ("Изменения подготовлены в ветке `feat/login-form`.\n", "out-of-contour:branch"),
            ("См. `feat/login-form`.\n", "out-of-contour:branch"),
            ("Собрано веткой release/2.1.\n", "out-of-contour:branch"),
            ("Проверено гейтом gauntletFast и mutationGate.\n", "out-of-contour:gauntlet"),
            ("Триггеры закрыты по отчёту riskCensus.\n", "out-of-contour:gauntlet"),
            ("Эндпоинты прошли riskProbes без 5xx.\n", "out-of-contour:gauntlet"),
            ("Роль reviewer подтвердила отсутствие ПДн.\n", "out-of-contour:role"),
            ("Роль `reviewer` подтвердила отсутствие ПДн.\n", "out-of-contour:role"),
            ("Замечание сабагента `checker` учтено.\n", "out-of-contour:role"),
            ("Подтверждено ролью reviewer.\n", "out-of-contour:role"),
            ("Замечание выдал reviewer.\n", "out-of-contour:role"),
            ("Тесты дописал hardener.\n", "out-of-contour:role"),
            ("Спецификацию подготовил `specifier`.\n", "out-of-contour:role"),
            ("Сгенерировано через Claude Code в облачной сессии.\n", "out-of-contour:agent-cli"),
            ("По решению владельца таймаут увеличен до 5 с.\n", "out-of-contour:owner-decision"),
            ("Лимит зафиксирован решением владельца.\n", "out-of-contour:owner-decision"),
            ("Правка внесена в сессии шага.\n", "out-of-contour:owner-decision"),
            ("Подробности см. в корневом CLAUDE.md.\n", "out-of-contour:agent-cli"),
        )
        for idx, (line, expected_rule) in enumerate(leaky_cases):
            with self.subTest(idx=idx, line=line.strip()):
                rel = f"docs/leak_{idx}.md"
                kit.write(os.path.join(self.repo, rel), f"# Раздел\n\n{line}")
                r_leak = self.run_prose(rel)
                self.assertEqual(r_leak.returncode, 1, f"expected failure on {line!r}: {r_leak.stdout}")
                self.assertIn(expected_rule, r_leak.stdout)
                if "origin/release/1.2." in line:
                    self.assertIn("«origin/release/1.2»", r_leak.stdout)

    def test_markdown_links_setext_bom_anchor_collisions_multiline_and_null_byte(self):
        guide = (
            "\ufeffНастройка сервиса\n"
            "=================\n\n"
            "Описание параметров.\n\n"
            "Детали протокола\n"
            "----------------\n\n"
            "## Коды ошибок\n\n"
            "Первая таблица.\n\n"
            "## Коды ошибок\n\n"
            "Вторая таблица.\n\n"
            "## Errors\n\n"
            "## Errors-1\n\n"
            "## Errors\n"
        )
        kit.write(os.path.join(self.repo, "docs", "guide.md"), guide)
        valid_readme = (
            "Сервис расчёта\n"
            "==============\n\n"
            "- Наверх страницы: [наверх](#)\n"
            "- Наверх соседнего файла: [наверх руководства](docs/guide.md#)\n"
            "- Внутренний Setext-якорь: [описание](#сервис-расчёта)\n"
            "- Соседний файл: [руководство](docs/guide.md)\n"
            "- Setext H1 с BOM: [настройка](docs/guide.md#настройка-сервиса)\n"
            "- Setext H2: [протокол](docs/guide.md#детали-протокола)\n"
            "- Первый дубликат: [коды 1](docs/guide.md#коды-ошибок)\n"
            "- Второй дубликат: [коды 2](docs/guide.md#коды-ошибок-1)\n"
            "- Коллизия суффикса Errors / Errors-1 / Errors: [третий](docs/guide.md#errors-2)\n"
            "- Перенос текста ссылки:\n"
            "  см. в [подробном руководстве\n"
            "  по настройке](docs/guide.md#детали-протокола)\n"
            "- URL-encoded якорь: [кодированный](docs/guide.md#%D0%BD%D0%B0%D1%81%D1%82%D1%80%D0%BE%D0%B9%D0%BA%D0%B0-%D1%81%D0%B5%D1%80%D0%B2%D0%B8%D1%81%D0%B0)\n"
            "- Внешний адрес: [спецификация TLS](https://datatracker.ietf.org/doc/html/rfc8446)\n"
            "- Перенос внутри inline-кода игнорируется: `первая строка\n"
            "  вторая [битая](no-such-file.md)` и `[пример](no-such-file.md#nope)`\n\n"
            "```markdown\n"
            "[ссылка в примере](does-not-exist.md#missing)\n"
            "```\n"
        )
        kit.write(os.path.join(self.repo, "README.md"), valid_readme)
        r_ok = self.run_prose("README.md", "docs/guide.md")
        self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)

        # BOM before a fenced code block on line 1 must not invert fence tracking
        bom_fence = "\ufeff```bash\ngit push origin main\n```\n\nПроверено гейтом gauntletFast.\n"
        kit.write(os.path.join(self.repo, "docs", "bom_fence.md"), bom_fence)
        r_bom = self.run_prose("docs/bom_fence.md")
        self.assertEqual(r_bom.returncode, 1, r_bom.stdout)
        self.assertIn("out-of-contour:gauntlet", r_bom.stdout)

        # 4-space indented code block containing ``` must NOT open an unclosed fence and hide subsequent prose/links
        indented_code_doc = (
            "Пример оформления блока кода:\n\n"
            "    ```\n"
            "    код\n\n"
            "Дальше обычный текст. См. PR #42 и [ссылку](absent.md).\n"
        )
        kit.write(os.path.join(self.repo, "docs", "indented_fence.md"), indented_code_doc)
        r_ind = self.run_prose("docs/indented_fence.md")
        self.assertEqual(r_ind.returncode, 1, r_ind.stdout)
        self.assertIn("out-of-contour:pr", r_ind.stdout)
        self.assertIn("absent.md", r_ind.stdout)

        # Unmatched single backtick in a table row must NOT mask links across adjacent rows;
        # nested clickable image `[![Diagram](missing.svg)](guide.md)` and whitespace anchor `guide.md#%20` are caught
        kit.write(
            os.path.join(self.repo, "docs", "broken.md"),
            "# Ошибки ссылок\n\n"
            "1. Нет файла с переносом: [руководстве по\n"
            "эксплуатации](absent.md)\n"
            "2. Нет якоря: [якорь](guide.md#errors-3)\n"
            "3. Пробельный якорь: [пусто](guide.md#%20)\n"
            "4. Выход наружу: [наружу](../../outside.md)\n"
            "5. Нулевой байт: [нуль](file%00.md)\n"
            "6. Картинка внутри ссылки: [![Diagram](missing.svg)](guide.md)\n\n"
            "| Колонка 1 | Колонка 2 |\n"
            "|---|---|\n"
            "| одиночный ` бэктик | [ссылка](absent_table.md) |\n"
            "| ещё `код | текст |\n",
        )
        r_bad = self.run_prose("docs/broken.md")
        self.assertEqual(r_bad.returncode, 1, r_bad.stdout + r_bad.stderr)
        self.assertNotIn("Traceback", r_bad.stderr)
        for expected in ("absent.md", "errors-3", "guide.md#%20", "outside.md",
                         "file%00.md", "missing.svg", "absent_table.md"):
            self.assertIn(expected, r_bad.stdout)

        # Abbreviated --rep option is rejected with exit code 2 (allow_abbrev=False)
        r_abbrev = self.run_prose("--rep", self.repo, "README.md")
        self.assertEqual(r_abbrev.returncode, 2)

    def test_base_sees_a_same_size_edit_made_in_the_second_of_the_last_index_write(self):
        """--base lists the changed documents with a copy of the index; a copy stamped now (copyfile) dropped git's
        re-read of racily clean entries, and an edit that kept the size and the mtime the index recorded was not
        checked. Deterministic: one fixed second for the file and the index (os.utime), core.trustctime=false."""
        second = (1_700_000_000, 1_700_000_000)
        git(self.repo, "config", "core.trustctime", "false")
        doc = kit.write(os.path.join(self.repo, "docs", "notes.md"), "# Заметки\n\nСм. ветку aaaaaa/bbbb.\n")
        os.utime(doc, second)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "docs")
        git(self.repo, "checkout", "-q", "-b", "feat/docs")
        size = os.stat(doc).st_size
        kit.write(doc, "# Заметки\n\nСм. ветку origin/main.\n")       # the same size in bytes, a trace of rule 15
        self.assertEqual(os.stat(doc).st_size, size)
        os.utime(doc, second)
        os.utime(os.path.join(self.repo, ".git", "index"), second)
        r = self.run_prose("--base", "main")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("docs/notes.md", r.stdout)

    def test_contour_exclusions_docs_build_subdir_base_broken_links_and_symlink_escape(self):
        outside_secret = kit.write(
            os.path.join(self.tmp.name, "outside_secret.md"),
            "# Secret\n\nВетка origin/main TOP_SECRET_TOKEN.\n",
        )
        # Baseline on `main`:
        # - README.md linking to docs/guide.md#настройка AND to git-ignored build/reports/jacoco/index.html
        # - docs/old.md with a pre-existing broken link to gone.md (unrelated to branch edits)
        # - docs/legacy_ext.md symlink pointing outside repo_root (pre-existing on main)
        # - docs/type_change.md initially a symlink to docs/guide.md
        kit.write(os.path.join(self.repo, "docs", "guide.md"), "# Настройка\n\nПараметры.\n")
        kit.write(os.path.join(self.repo, "docs", "old.md"), "# Архив\n\nСтарая [ссылка](gone.md).\n")
        kit.write(
            os.path.join(self.repo, "README.md"),
            "# Сервис\n\nСм. [настройку](docs/guide.md#настройка) и [отчёт](build/reports/jacoco/index.html).\n",
        )
        os.symlink(outside_secret, os.path.join(self.repo, "docs", "legacy_ext.md"))
        os.symlink("guide.md", os.path.join(self.repo, "docs", "type_change.md"))
        git(self.repo, "add", "docs/guide.md", "docs/old.md", "README.md", "docs/legacy_ext.md", "docs/type_change.md")
        git(self.repo, "commit", "-q", "-m", "docs baseline")

        git(self.repo, "checkout", "-q", "-b", "feat/docs")
        excluded = {
            "CLAUDE.md": "@gauntlet/CLAUDE.md\n",
            "AGENTS.md": "Инструкция Codex для gauntletFast и PR #1.\n",
            "GEMINI.md": "Инструкция Antigravity для reviewer.\n",
            "QWEN.md": "Инструкция Qwen для specifier.\n",
            ".claude/agents/reviewer.md": "Reviewer checks gauntletFast and PRs.\n",
            ".codex/notes.md": "Codex local notes.\n",
            ".github/PULL_REQUEST_TEMPLATE.md": "PR #123 template.\n",
            "src/acceptanceTest/README.md": "Стенд приёмки запускает gauntletFast в GitHub Actions.\n",
            "core/src/acceptanceTest/README.md": "Модульная приёмка для specifier и hardener.\n",
        }
        for rel, body in excluded.items():
            kit.write(os.path.join(self.repo, rel), body)

        # Contour docs inside docs/build/ MUST NOT be excluded
        kit.write(os.path.join(self.repo, "docs", "build", "pipeline.md"), "# Сборка образов\n\nОписание слоёв контейнера.\n")
        r_docs_build = self.run_prose("docs/build/pipeline.md")
        self.assertEqual(r_docs_build.returncode, 0, r_docs_build.stdout + r_docs_build.stderr)
        self.assertIn("PROSE CHECK OK (1 file(s))", r_docs_build.stdout)

        # In-contour Unicode filename (tracked) + untracked module README (clean)
        kit.write(os.path.join(self.repo, "docs", "Эксплуатация очередей.md"), "# Очереди\n\nПараметры очередей.\n")
        git(self.repo, "add", "docs/Эксплуатация очередей.md", "docs/build/pipeline.md",
            "CLAUDE.md", "AGENTS.md", "src/acceptanceTest/README.md")
        git(self.repo, "commit", "-q", "-m", "docs update")
        kit.write(os.path.join(self.repo, "core", "README.md"),
                  "# Модуль ядра\n\nСм. [очереди](../docs/Эксплуатация%20очередей.md#очереди).\n")

        # Pre-existing broken link in untouched docs/old.md, git-ignored build/reports/..., and untouched legacy_ext.md
        # symlink do NOT fail `--base main` (legacy_ext.md emits warning on stderr without reading external file)
        r_base = self.run_prose("--base", "main")
        self.assertEqual(r_base.returncode, 0, r_base.stdout + r_base.stderr)
        self.assertIn("PROSE CHECK OK (7 file(s))", r_base.stdout)
        self.assertIn("warning: skipping symlink outside repository root: docs/legacy_ext.md", r_base.stderr)
        self.assertNotIn("TOP_SECRET_TOKEN", r_base.stdout + r_base.stderr)

        # Also works when tempfile.tempdir is unwritable/nonexistent (falls back cleanly without traceback)
        r_notmp = subprocess.run(
            [
                sys.executable, "-I", "-B", "-c",
                "import runpy, sys, tempfile; tempfile.tempdir = '/nonexistent-prose-tmp'; "
                f"sys.argv = ['prose_check.py', '--base', 'main']; "
                f"runpy.run_path({self.tool!r}, run_name='__main__')",
            ],
            cwd=self.repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        self.assertEqual(r_notmp.returncode, 0, r_notmp.stdout + r_notmp.stderr)
        self.assertNotIn("Traceback", r_notmp.stderr)

        # Renaming docs/guide.md -> docs/handbook.md breaks the link in untouched README.md and MUST fail --base main
        os.rename(os.path.join(self.repo, "docs", "guide.md"), os.path.join(self.repo, "docs", "handbook.md"))
        r_rename = self.run_prose("--base", "main")
        self.assertEqual(r_rename.returncode, 1, r_rename.stdout)
        self.assertIn("README.md:3: [broken-link]", r_rename.stdout)
        os.rename(os.path.join(self.repo, "docs", "handbook.md"), os.path.join(self.repo, "docs", "guide.md"))

        # Replacing symlink docs/type_change.md with a regular file (`git diff` status `T`) catches Rule 15 traces in both modes
        os.remove(os.path.join(self.repo, "docs", "type_change.md"))
        kit.write(os.path.join(self.repo, "docs", "type_change.md"), "# Замена\n\nОбновлено в PR #42.\n")
        r_type_base = self.run_prose("--base", "main")
        r_type_file = self.run_prose("docs/type_change.md")
        self.assertEqual(r_type_base.returncode, 1, r_type_base.stdout)
        self.assertEqual(r_type_file.returncode, 1, r_type_file.stdout)
        self.assertIn("[out-of-contour:pr]", r_type_base.stdout)
        self.assertIn("[out-of-contour:pr]", r_type_file.stdout)
        os.remove(os.path.join(self.repo, "docs", "type_change.md"))
        os.symlink("guide.md", os.path.join(self.repo, "docs", "type_change.md"))

        # `--repo <subdir> --base main` detects Rule 15 traces in `svc/docs/a.md` (--relative on git diff)
        kit.write(os.path.join(self.repo, "svc", "docs", "a.md"), "# Сервис\n\nДобавлено по решению владельца в PR #5.\n")
        git(self.repo, "add", "svc/docs/a.md")
        git(self.repo, "commit", "-q", "-m", "svc doc")
        r_sub_base = self.run_prose("--repo", os.path.join(self.repo, "svc"), "--base", "main")
        r_sub_file = self.run_prose("--repo", os.path.join(self.repo, "svc"), "docs/a.md")
        self.assertEqual(r_sub_base.returncode, 1, r_sub_base.stdout)
        self.assertEqual(r_sub_file.returncode, 1, r_sub_file.stdout)
        self.assertIn("out-of-contour:owner-decision", r_sub_base.stdout)
        self.assertIn("out-of-contour:pr", r_sub_base.stdout)
        git(self.repo, "rm", "-q", "svc/docs/a.md")
        git(self.repo, "commit", "-q", "-m", "drop svc doc")

        # Passing excluded files explicitly skips them cleanly (0 contour files checked -> exit 0)
        r_excl = self.run_prose("CLAUDE.md", "AGENTS.md", "src/acceptanceTest/README.md", "core/src/acceptanceTest/README.md")
        self.assertEqual(r_excl.returncode, 0, r_excl.stdout + r_excl.stderr)
        self.assertIn("PROSE CHECK OK (0 file(s))", r_excl.stdout)

        # New/modified symlink escaping repo_root:
        # - in `--base` mode: reports `[broken-link]` (exit 1) without aborting other files or quoting external content
        # - as explicit `FILE` argument: refused with exit code 2 without quoting external content
        sym_path = os.path.join(self.repo, "docs", "escaped_link.md")
        os.symlink(outside_secret, sym_path)
        kit.write(os.path.join(self.repo, "docs", "untracked_leak.md"), "# Черновик\n\nИсправлено по замечанию reviewer в PR #9.\n")
        r_sym_base = self.run_prose("--base", "main")
        self.assertEqual(r_sym_base.returncode, 1, r_sym_base.stdout + r_sym_base.stderr)
        self.assertIn("docs/escaped_link.md:1: [broken-link]", r_sym_base.stdout)
        self.assertIn("docs/untracked_leak.md", r_sym_base.stdout)
        self.assertNotIn("TOP_SECRET_TOKEN", r_sym_base.stdout + r_sym_base.stderr)

        r_sym_explicit = self.run_prose("docs/escaped_link.md")
        self.assertEqual(r_sym_explicit.returncode, 2, r_sym_explicit.stdout + r_sym_explicit.stderr)
        self.assertNotIn("TOP_SECRET_TOKEN", r_sym_explicit.stdout + r_sym_explicit.stderr)
        os.remove(sym_path)

    def test_optional_readme_max_chars_unset_by_default_and_supports_module_overlay(self):
        kit.set_property(self.repo, "module", "core,adapter")
        kit.write(os.path.join(self.repo, "core", "README.md"), "# Ядро\n\n" + ("Описание параметров. " * 12) + "\n")
        kit.write(os.path.join(self.repo, "adapter", "README.md"), "# Адаптер\n\n" + ("Описание транспорта. " * 12) + "\n")
        kit.write(os.path.join(self.repo, "docs", "design.md"), "# Архитектура\n\n" + ("Детали подсистемы. " * 30) + "\n")

        r_unset = self.run_prose("core/README.md", "adapter/README.md", "docs/design.md")
        self.assertEqual(r_unset.returncode, 0, r_unset.stdout + r_unset.stderr)

        kit.set_property(self.repo, "readme.maxChars", "120")
        r_common = self.run_prose("core/README.md", "adapter/README.md", "docs/design.md")
        self.assertEqual(r_common.returncode, 1, r_common.stdout)
        self.assertIn("core/README.md", r_common.stdout)
        self.assertIn("adapter/README.md", r_common.stdout)
        self.assertNotIn("docs/design.md", r_common.stdout)

        kit.write(os.path.join(self.repo, "gauntlet", "config", "core", "gauntlet.properties"), "readme.maxChars=500\n")
        r_overlay_core = self.run_prose("core/README.md", "docs/design.md")
        self.assertEqual(r_overlay_core.returncode, 0, r_overlay_core.stdout + r_overlay_core.stderr)
        r_overlay_adapter = self.run_prose("adapter/README.md")
        self.assertEqual(r_overlay_adapter.returncode, 1, r_overlay_adapter.stdout)

        kit.set_property(self.repo, "readme.maxChars", "not-an-int")
        r_invalid = self.run_prose("core/README.md")
        self.assertEqual(r_invalid.returncode, 2, r_invalid.stderr)

    def test_5_4_0_the_directory_of_the_coordinator_s_state_is_out_of_the_contour(self):
        # contract section 9: registry.dir (docs/registry by default) holds the plan, the journal of tasks, the
        # registry of facts and the cards - they name tasks and PRs on purpose; the trace rule does not apply there
        trace = "# Журнал задач\n\nЗадача 1: PR #12 смержен, ветка `feat/orders` удалена.\n"
        for registry, inside, outside in (("", "docs/registry/journal.md", "docs/journal.md"),
                                          ("state/coordinator", "state/coordinator/journal.md", "docs/registry/journal.md")):
            with self.subTest(registry=registry or "default"):
                if registry:
                    kit.set_property(self.repo, "registry.dir", registry)
                for rel in (inside, outside):
                    kit.write(os.path.join(self.repo, rel), trace)
                r = self.run_prose(inside)
                self.assertEqual((r.returncode, r.stdout), (0, "PROSE CHECK OK (0 file(s))\n"), r.stderr)
                r = self.run_prose("--base", "HEAD")
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn(outside, r.stdout)
                self.assertNotIn(inside, r.stdout)
                for rel in (inside, outside):
                    os.remove(os.path.join(self.repo, rel))

    def test_5_4_0_registry_dir_is_read_as_a_path(self):
        # contract section 24.8 (probes/f8_registry_dir.py): the value of registry.dir is normalized - ./, // and /.
        # name the same directory; a value that is . after it or goes out of the root excludes nothing
        trace = "# Журнал задач\n\nЗадача 1: PR #12 смержен, ветка `feat/orders` удалена.\n"
        rel = "docs/registry/journal.md"
        kit.write(os.path.join(self.repo, rel), trace)
        for value, excluded in (("docs/registry", True), ("./docs/registry", True), ("./docs/registry/", True),
                                ("docs//registry", True), ("docs/registry/.", True), (".", False), ("./", False),
                                ("../docs/registry", False), ("docs/../..", False)):
            with self.subTest(registry=value):
                kit.set_property(self.repo, "registry.dir", value)
                r = self.run_prose(rel)
                if excluded:
                    self.assertEqual((r.returncode, r.stdout), (0, "PROSE CHECK OK (0 file(s))\n"), r.stderr)
                else:
                    self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                    self.assertIn(rel, r.stdout)
        os.remove(os.path.join(self.repo, rel))

    def test_rules_of_daily_work_are_held_to_6000_characters(self):
        # 5.0: gauntlet/RULES.md is read in every session; its limit is fixed, not opt-in like readme.maxChars
        rules = os.path.join(self.repo, "gauntlet", "RULES.md")
        for size, code in ((6000, 0), (6001, 1)):
            with self.subTest(size=size):
                kit.write(rules, "# Правила\n\n" + "я" * (size - 12) + "\n")
                self.assertEqual(len(kit.read(rules)), size)
                named = self.run_prose("gauntlet/RULES.md")
                self.assertEqual(named.returncode, code, named.stdout + named.stderr)
                changed = self.run_prose("--json", "--base", "main")    # --base mode: the file changed since the base
                self.assertEqual(changed.returncode, code, changed.stdout + changed.stderr)
                data = json.loads(changed.stdout)
                self.assertIn("gauntlet/RULES.md", data["checked"])
                if code:
                    self.assertIn("gauntlet/RULES.md:1: [rules.maxChars] длина gauntlet/RULES.md составляет 6001 симв., "
                                  "что превышает rules.maxChars=6000", named.stdout)
                    self.assertEqual(data["findings"], [{
                        "file": "gauntlet/RULES.md", "line": 1, "rule": "rules.maxChars",
                        "message": "длина gauntlet/RULES.md составляет 6001 симв., что превышает rules.maxChars=6000"}])
        # the rest of gauntlet/ stays out of the contour checks, whatever its length
        kit.write(os.path.join(self.repo, "gauntlet", "NOTES.md"), "gauntlet PR #1 " * 1000)
        self.assertEqual(self.run_prose("gauntlet/NOTES.md").returncode, 0)

    def test_guard_allows_read_only_roles_to_run_prose_check_and_blocks_worktree_writes(self):
        guard_py = os.path.join(self.repo, "gauntlet", "hooks", "guard.py")
        clean_env = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        clean_env["CLAUDE_PROJECT_DIR"] = self.repo
        for role in ("reviewer", "precheck-card"):
            for ok_cmd in (
                'python3 -B "$(git rev-parse --show-toplevel)/gauntlet/tools/prose_check.py" --base main',
                "python3 -I -B gauntlet/tools/prose_check.py README.md",
                "command -v python3",
                "python3 -m pydoc json",
                "python3 /tmp/clone/repro.py",
            ):
                ev = {"hook_event_name": "PreToolUse", "agent_type": role, "tool_name": "Bash",
                      "cwd": self.repo, "tool_input": {"command": ok_cmd}}
                r = subprocess.run([sys.executable, "-I", guard_py], input=json.dumps(ev),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                   env=clean_env)
                self.assertEqual((r.returncode, r.stdout.strip()), (0, ""), f"{role}: {ok_cmd} -> {r.stdout}")

            for bad_cmd in (
                'python3 -c "open(\'README.md\', \'w\').write(\'x\')"',
                "python3 gauntlet/tools/prose_check.py README.md > README.md",
            ):
                ev = {"hook_event_name": "PreToolUse", "agent_type": role, "tool_name": "Bash",
                      "cwd": self.repo, "tool_input": {"command": bad_cmd}}
                r = subprocess.run([sys.executable, "-I", guard_py], input=json.dumps(ev),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                   env=clean_env)
                out = json.loads(r.stdout or "{}").get("hookSpecificOutput") or {}
                self.assertEqual(out.get("permissionDecision"), "deny", f"{role}: expected deny for {bad_cmd}")


class ProseCheckSec17Test(unittest.TestCase):
    """5.4.1 AC-3 and AC-6: unconditional 'решение человека' trace, prose.properties, --doc-structure and --prose-rules."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gauntlet-prose17-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.script = os.path.join(kit.kit(), "gauntlet", "tools", "prose_check.py")
        os.makedirs(os.path.join(self.tmp, "gauntlet", "config"), exist_ok=True)
        shutil.copy2(os.path.join(kit.kit(), "gauntlet", "config", "prose.properties"),
                     os.path.join(self.tmp, "gauntlet", "config", "prose.properties"))

    def run_prose(self, *args):
        return subprocess.run(
            [sys.executable, "-I", self.script, "--repo", self.tmp, *args],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )

    def test_unconditional_human_decision_trace_and_exclusions(self):
        for idx, line in enumerate((
            "Лимит поднят по решению человека.\n",
            "Правило введено решением человека.\n",
            "Выпуск прошёл после одобрения человека.\n",
            "Порог изменён после согласования человека.\n",
            "Получен апрув человека на отключение кэша.\n",
        )):
            doc = kit.write(os.path.join(self.tmp, "docs", f"h{idx}.md"), f"# Сервис\n\n{line}")
            r = self.run_prose(doc)
            self.assertEqual(r.returncode, 1, f"{line}: {r.stdout + r.stderr}")
            self.assertIn("out-of-contour:human-decision", r.stdout)
        # Excluded paths: gauntlet/** and docs/registry/**
        kit_doc = kit.write(os.path.join(self.tmp, "gauntlet", "note.md"), "По решению человека.\n")
        reg_doc = kit.write(os.path.join(self.tmp, "docs", "registry", "plan.md"), "По решению человека.\n")
        self.assertEqual(self.run_prose(kit_doc).returncode, 0)
        self.assertEqual(self.run_prose(reg_doc).returncode, 0)

    def test_doc_structure_limits_toc_and_adr_names(self):
        kit.write(os.path.join(self.tmp, "README.md"), "# Сервис\n\nОписание сервиса.\n")
        kit.write(os.path.join(self.tmp, "docs", "huge.md"), "# Большой\n\n" + ("текст " * 6000) + "\n")
        kit.write(os.path.join(self.tmp, "docs", "adr", "bad-name.md"), "# ADR\n\nТекст.\n")
        kit.write(os.path.join(self.tmp, "billing", "CLAUDE.md"), "# Модуль\n\n" + ("правило " * 1500) + "\n")
        r = self.run_prose("--doc-structure")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("doc-structure:max-bytes", r.stdout)
        self.assertIn("doc-structure:module-instruction-size", r.stdout)
        self.assertIn("doc-structure:adr-name", r.stdout)
        self.assertIn("doc-structure:toc", r.stdout)

        # Fix all four and verify clean pass (also override moduleInstruction.maxBytes via prose.properties)
        kit.write(os.path.join(self.tmp, "docs", "huge.md"), "# Короткий\n\nТекст.\n")
        os.remove(os.path.join(self.tmp, "docs", "adr", "bad-name.md"))
        kit.write(os.path.join(self.tmp, "docs", "adr", "0001-use-postgres.md"), "# ADR\n\nТекст.\n")
        kit.write(os.path.join(self.tmp, "docs", "README.md"), "# Документы\n\n- [Короткий](huge.md)\n")
        kit.write(os.path.join(self.tmp, "gauntlet", "config", "prose.properties"),
                  "doc.structure=on\nmoduleInstruction.maxBytes=24000\n")
        r_ok = self.run_prose()
        self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)

    def test_prose_rules_and_properties_exceptions(self):
        bad_doc = kit.write(
            os.path.join(self.tmp, "docs", "style.md"),
            "# Заголовок\n\n"
            "### Скачок\n\n"
            "Важно отметить, что сервис осуществляет проверку ручки через listener-ы и лучше ждать 30s.\n\n"
            "Сервис принимает ДМС и обрабатывает orderService за 20000 заказов 01.02.2026 сегодня.\n\n"
            "Слишком длинное предложение " + "слово " * 26 + "(в этих скобках больше восьми разных слов сразу сейчас).\n\n"
            "- Единственный пункт списка.\n\n"
            "| Заголовок | |\n|---|---|\n| раз / два | |\n\n"
            "```\necho hi\n```\n"
            "Невидимый\u200bсимвол и задача PROJ-42.\n",
        )
        r = self.run_prose("--prose-rules", bad_doc)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        for rule in ("prose:P1", "prose:P2", "prose:P3", "prose:P4", "prose:P5", "prose:P6",
                     "prose:P11", "prose:P14", "prose:P15", "prose:P16", "prose:P18",
                     "prose:P20", "prose:P21", "prose:P22", "prose:P16-list", "prose:P25",
                     "prose:P26", "prose:P25-chars"):
            self.assertIn(f"[{rule}]", r.stdout, f"missing {rule} in:\n{r.stdout}")

        # Verify prose.properties exceptions (stoplist.exceptions, trace.allowed, dictionary.acronyms, dictionary.forbidden)
        cfg = kit.write(
            os.path.join(self.tmp, "custom-prose.properties"),
            "stoplist.exceptions=ключевое слово\n"
            "trace.allowed=PROJ-42\n"
            "dictionary.acronyms=ДМС\n"
            "dictionary.forbidden=костыль=>обходное решение\n",
        )
        exc_doc = kit.write(
            os.path.join(self.tmp, "docs", "clean.md"),
            "# Сервис\n\n"
            "Запрос передаёт ключевое слово для ДМС по шаблону PROJ-42.\n",
        )
        self.assertEqual(self.run_prose("--prose-rules", "--config", cfg, exc_doc).returncode, 0)
        dict_bad = kit.write(os.path.join(self.tmp, "docs", "dict.md"), "# Сервис\n\nВ коде остался костыль.\n")
        r_dict = self.run_prose("--prose-rules", "--config", cfg, dict_bad)
        self.assertEqual(r_dict.returncode, 1, r_dict.stdout)
        self.assertIn("prose:P6-dict", r_dict.stdout)

        # P18 catches multi-word PascalCase outside backticks (while allowing P18_ALLOWED_DEFAULT like PostgreSQL)
        pascal_doc = kit.write(
            os.path.join(self.tmp, "docs", "pascal.md"),
            "# Сервис\n\nМодуль использует PostgreSQL и вызывает OrderService напрямую.\n",
        )
        r_pascal = self.run_prose("--prose-rules", pascal_doc)
        self.assertEqual(r_pascal.returncode, 1, r_pascal.stdout)
        self.assertIn("prose:P18", r_pascal.stdout)
        self.assertIn("OrderService", r_pascal.stdout)
        self.assertNotIn("PostgreSQL", r_pascal.stdout)

    def test_module_instruction_doc_checked_for_traces_and_broken_links(self):
        mod_doc = kit.write(
            os.path.join(self.tmp, "billing", "CLAUDE.md"),
            "# Инструкция модуля\n\nПорог поднят по решению человека. См. [схему](missing.md).\n",
        )
        r = self.run_prose(mod_doc)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("out-of-contour:human-decision", r.stdout)
        self.assertIn("broken-link", r.stdout)


if __name__ == "__main__":
    unittest.main()
