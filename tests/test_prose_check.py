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
            ("Ветка `origin/main` уже содержит миграцию.\n", "out-of-contour:branch"),
            ("Изменения подготовлены в ветке `feat/login-form`.\n", "out-of-contour:branch"),
            ("Собрано веткой release/2.1.\n", "out-of-contour:branch"),
            ("Проверено гейтом gauntletFast и mutationGate.\n", "out-of-contour:gauntlet"),
            ("Роль reviewer подтвердила отсутствие ПДн.\n", "out-of-contour:role"),
            ("Роль `reviewer` подтвердила отсутствие ПДн.\n", "out-of-contour:role"),
            ("Замечание сабагента `checker` учтено.\n", "out-of-contour:role"),
            ("Подтверждено ролью reviewer.\n", "out-of-contour:role"),
            ("Замечание выдал reviewer.\n", "out-of-contour:role"),
            ("Тесты дописал hardener.\n", "out-of-contour:role"),
            ("Сгенерировано через Claude Code в облачной сессии.\n", "out-of-contour:agent-cli"),
            ("По решению владельца таймаут увеличен до 5 с.\n", "out-of-contour:owner-decision"),
            ("Лимит зафиксирован решением владельца.\n", "out-of-contour:owner-decision"),
            ("Подробности см. в корневом CLAUDE.md.\n", "out-of-contour:agent-cli"),
        )
        for idx, (line, expected_rule) in enumerate(leaky_cases):
            with self.subTest(idx=idx, line=line.strip()):
                rel = f"docs/leak_{idx}.md"
                kit.write(os.path.join(self.repo, rel), f"# Раздел\n\n{line}")
                r_leak = self.run_prose(rel)
                self.assertEqual(r_leak.returncode, 1, f"expected failure on {line!r}: {r_leak.stdout}")
                self.assertIn(expected_rule, r_leak.stdout)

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

        # Broken target file (including wrapped link and %00 NUL without Python traceback), broken anchor, and escape
        kit.write(
            os.path.join(self.repo, "docs", "broken.md"),
            "# Ошибки ссылок\n\n"
            "1. Нет файла с переносом: [руководстве по\n"
            "эксплуатации](absent.md)\n"
            "2. Нет якоря: [якорь](guide.md#errors-3)\n"
            "3. Выход наружу: [наружу](../../outside.md)\n"
            "4. Нулевой байт: [нуль](file%00.md)\n",
        )
        r_bad = self.run_prose("docs/broken.md")
        self.assertEqual(r_bad.returncode, 1, r_bad.stdout + r_bad.stderr)
        self.assertNotIn("Traceback", r_bad.stderr)
        self.assertIn("absent.md", r_bad.stdout)
        self.assertIn("errors-3", r_bad.stdout)
        self.assertIn("outside.md", r_bad.stdout)
        self.assertIn("file%00.md", r_bad.stdout)

        # Abbreviated --rep option is rejected with exit code 2 (allow_abbrev=False)
        r_abbrev = self.run_prose("--rep", self.repo, "README.md")
        self.assertEqual(r_abbrev.returncode, 2)

    def test_contour_exclusions_docs_build_subdir_base_broken_links_and_symlink_escape(self):
        # Baseline tracked README linking to docs/guide.md#настройка
        kit.write(os.path.join(self.repo, "docs", "guide.md"), "# Настройка\n\nПараметры.\n")
        kit.write(os.path.join(self.repo, "README.md"), "# Сервис\n\nСм. [настройку](docs/guide.md#настройка).\n")
        git(self.repo, "add", "docs/guide.md", "README.md")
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

        r_base = self.run_prose("--base", "main")
        self.assertEqual(r_base.returncode, 0, r_base.stdout + r_base.stderr)
        self.assertIn("PROSE CHECK OK (5 file(s))", r_base.stdout)

        # Renaming docs/guide.md -> docs/handbook.md breaks the link in untouched README.md and MUST fail --base main
        os.rename(os.path.join(self.repo, "docs", "guide.md"), os.path.join(self.repo, "docs", "handbook.md"))
        r_rename = self.run_prose("--base", "main")
        self.assertEqual(r_rename.returncode, 1, r_rename.stdout)
        self.assertIn("README.md:3: [broken-link]", r_rename.stdout)
        os.rename(os.path.join(self.repo, "docs", "handbook.md"), os.path.join(self.repo, "docs", "guide.md"))

        # Passing excluded files explicitly skips them cleanly (0 contour files checked -> exit 0)
        r_excl = self.run_prose("CLAUDE.md", "AGENTS.md", "src/acceptanceTest/README.md", "core/src/acceptanceTest/README.md")
        self.assertEqual(r_excl.returncode, 0, r_excl.stdout + r_excl.stderr)
        self.assertIn("PROSE CHECK OK (0 file(s))", r_excl.stdout)

        # Symlink in --base pointing outside repository root is refused with exit code 2 without quoting external content
        outside_secret = kit.write(os.path.join(self.tmp.name, "outside_secret.md"), "# Secret\n\nВетка origin/main TOP_SECRET_TOKEN.\n")
        sym_path = os.path.join(self.repo, "docs", "escaped_link.md")
        os.symlink(outside_secret, sym_path)
        r_sym = self.run_prose("--base", "main")
        self.assertEqual(r_sym.returncode, 2, r_sym.stdout + r_sym.stderr)
        self.assertNotIn("TOP_SECRET_TOKEN", r_sym.stdout + r_sym.stderr)
        os.remove(sym_path)

        # Introducing a Rule 15 trace in an untracked contour file makes --base main fail with exit 1
        kit.write(os.path.join(self.repo, "docs", "untracked_leak.md"), "# Черновик\n\nИсправлено по замечанию reviewer в PR #9.\n")
        r_base_fail = self.run_prose("--base", "main")
        self.assertEqual(r_base_fail.returncode, 1, r_base_fail.stdout)
        self.assertIn("docs/untracked_leak.md", r_base_fail.stdout)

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

    def test_guard_allows_read_only_roles_to_run_prose_check_and_blocks_worktree_writes(self):
        guard_py = os.path.join(self.repo, "gauntlet", "hooks", "guard.py")
        clean_env = {k: v for k, v in os.environ.items() if k not in ("GAUNTLET_GUARD", "GAUNTLET_STOP_HOOK")}
        clean_env["CLAUDE_PROJECT_DIR"] = self.repo
        for role in ("reviewer", "checker"):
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


if __name__ == "__main__":
    unittest.main()
