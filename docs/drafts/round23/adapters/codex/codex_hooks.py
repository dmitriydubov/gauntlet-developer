#!/usr/bin/env python3
"""Прослойка между хуками Codex и хуками набора gauntlet (предложение для PR владельца набора).

Место в наборе: gauntlet/adapters/codex/codex_hooks.py. Вызывается из .codex/hooks.json:

  codex_hooks.py guard    PreToolUse (Bash, apply_patch, spawn_agent): приводит событие Codex к виду, который
                          понимает gauntlet/hooks/guard.py, и печатает его решение. Патч разбирается на файлы
                          (*** Add/Update/Delete File, *** Move to) так же, как его читает парсер Codex (строка
                          обрезается с обеих сторон), - каждый файл судится как Write. Это касается и инструмента
                          apply_patch, и вызова apply_patch из оболочки (heredoc, который Codex перехватывает,
                          и исполняемый файл apply_patch в PATH): хук видит такой вызов как Bash, а guard.py тело
                          heredoc считает данными. apply_patch из оболочки без текста патча в команде (файл,
                          переменная, stdin) отклоняется: его файлы хуку не видны. Карточки пред-проверки
                          (precheck_*, review_repro) судятся с правами reviewer (только чтение). spawn_agent:
                          роль или карточка набора запускается только без истории родителя, а сами роли и карточки
                          своих субагентов не запускают.
  codex_hooks.py context  SessionStart / SubagentStart: печатает gauntlet/CLAUDE.md (на SessionStart при отсутствии
                          корневого AGENTS.md или AGENTS.override.md - ещё и инструкцию адаптера из
                          gauntlet/adapters/codex/overlay/AGENTS.md или gauntlet/adapters/codex/AGENTS.md), субагенту
                          роли - .claude/agents/<agent_type>.md, а карточкам только для чтения (precheck_*,
                          review_repro/review-repro, checker) - компактную памятку по gauntlet/SOURCES.md вместо
                          повторной подачи всего gauntlet/CLAUDE.md.
  codex_hooks.py report   SubagentStop карточек и reviewer: проверяет форму отчёта (core.md, разделы 3 и 4.5, включая
                          «доказательство:» и канонические строки «- файл:/команда:/источник:»). Отчёт reviewer
                          проверяет gauntlet/tools/report_check.py проекта (reviewer_report_gaps - то же, что
                          `report_check.py --reviewer` из корня репозитория: «Осмотрено» сверяется с git по
                          настроенной базе); своей копии этой проверки здесь нет. Корень репозитория - верхний
                          каталог рабочего дерева git, в котором лежит проект (CLAUDE_PROJECT_DIR или текущий
                          каталог). Проект вне git, нет файла или он упал - отчёт не принят («отчёт не проверен:
                          <причина>»): вне git report_check.py проверяет только форму.
                          Форма не та - возвращает субагента с перечнем недостающего (exit 2), не больше двух
                          раз на агента; дальше отпускает с предупреждением, а координатор ставит «не проверено».
                          Где возвраты считать негде (проект вне git, .git только для чтения) - отпускает сразу с
                          тем же предупреждением: возврат без счёта приходил бы снова и снова.
  codex_hooks.py selftest [<project>]
                          Самопроверка прослойки на синтетических событиях guard, context и report.

Хук только проверяет. Как и guard.py, при испорченном входе он ничего не запрещает (fail open): опора - CI.
Исключений два: apply_patch из оболочки без видимого текста патча и отчёт reviewer, который нечем проверить
(см. выше). GAUNTLET_GUARD=off выключает guard и здесь (админ-окружение человека).
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

READ_ONLY_AGENTS = re.compile(r"^(precheck[-_][a-z_-]+|review[-_]repro|checker)$")
KIT_AGENTS = re.compile(r"^(specifier|hardener|reviewer|checker|precheck[-_][a-z_-]+|review[-_]repro)$")
# Маркеры codex-rs/apply-patch/src/parser.rs; парсер сравнивает их с обрезанной строкой (streaming_parser.rs).
PATCH_MARKERS = ("*** Add File: ", "*** Update File: ", "*** Delete File: ", "*** Move to: ")
APPLY_PATCH_WORD = re.compile(r"(?<![\w.-])(?:apply_patch|applypatch)(?![\w.-])")
# apply_patch на месте команды: в начале, после ; & | ( ` $( или -c '...', в том числе через env/xargs/exec и т. п.
APPLY_PATCH_CALL = re.compile(
    r"(?:^|[;&|(\n`]|\$\(|-[a-z]*c\s+['\"])\s*(?:\w+=\S*\s+)*"
    r"(?:(?:sudo|env|command|exec|nohup|time|xargs)(?:\s+-\S+)*\s+(?:\w+=\S*\s+)*)*"
    r"(?:\S*/)?(?:apply_patch|applypatch)(?![\w.-])")
# Перехват Codex принимает только `cd <слово> && apply_patch <<...` (codex-rs/apply-patch/src/invocation.rs).
CD_PREFIX = re.compile(r"\A\s*cd\s+([^\s;&|<>'\"]+)\s*&&")
HOME_PREFIX = re.compile(r"\A(?:\$\{HOME\}|\$HOME(?=/|\Z))")
# spawn_agent v1 - "spawn_agent"; v2 - то же имя в пространстве имён (по умолчанию collaboration): ищем по концу.
SPAWN_TOOL = re.compile(r"spawn_agent$")
INTERACTIVE = {"bash", "sh", "zsh", "dash", "ksh", "fish", "python", "python3", "node", "perl", "ruby", "irb"}
CODEX_AGENTS_PATHS = ("gauntlet/adapters/codex/overlay/AGENTS.md", "gauntlet/adapters/codex/AGENTS.md")
CARD_SECTIONS = ("## Итог", "## Проверено (покрытие:", "## Не проверено", "## Вопросы и риски для координатора")
SECTION3_EVIDENCE = re.compile(r"^[ \t]*[-*][ \t]+(?:файл|команда|источник)[ \t]*:[ \t]*\S", re.M | re.I)
INLINE_EVIDENCE = re.compile(r"доказательство[ \t]*:[ \t]*\S", re.I)
CARD_SOURCES_NOTE = (
    "# Источники документации для карточки только для чтения (правило 12)\n\n"
    "Технологические источники и порядок офлайн-замен — в `gauntlet/SOURCES.md`: выбирай только нужные строки через "
    "`rg -i '<технология>' gauntlet/SOURCES.md` и читай «Правила проверки источников по версии» в конце файла, не "
    "загружая весь `gauntlet/SOURCES.md` или `gauntlet/CLAUDE.md` целиком. Предметные источники — раздел «Источники "
    "документации» в `gauntlet/CLAUDE.md`."
)
MAX_RETURNS = 2


def project():
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()


def ask_guard(event):
    """Решение guard.py набора на одно событие: пустая строка - разрешено."""
    guard_py = os.path.join(project(), "gauntlet", "hooks", "guard.py")
    if not os.path.isfile(guard_py):
        return ""
    try:
        done = subprocess.run([sys.executable, "-I", "-B", guard_py],
                              input=json.dumps(event), capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return deny("превышен бюджет времени проверки guard.py (60 с); упростите команду")
    except (OSError, subprocess.SubprocessError) as e:
        return deny(f"сбой запуска guard.py ({type(e).__name__})")
    return done.stdout.strip()


def deny(reason):
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                              "permissionDecisionReason": "[gauntlet codex] " + reason}})


def patch_targets(text):
    """Пути из текста патча так, как их находит парсер Codex: строка обрезается с обеих сторон, затем сравнивается
    с маркером. Лишний найденный путь безопасен: он только добавляет проверку."""
    targets = []
    for line in text.split("\n"):
        line = line.strip()
        for marker in PATCH_MARKERS:
            if line.startswith(marker) and line[len(marker):].strip():
                targets.append(line[len(marker):].strip())
    return targets


def expand_home_prefix(value):
    return os.path.expanduser(HOME_PREFIX.sub(lambda _: os.path.expanduser("~"), value))


def resolve_patch_paths(target, cwd):
    """Кандидаты пути для одной цели патча: буквальный путь относительно cwd (так его открывает парсер apply_patch в
    Rust без участия оболочки, например ~/../gauntlet/x или $HOME/../gauntlet/x) и путь после раскрытия ~/ и $HOME
    (так его раскроет оболочка в неэкранированном heredoc или обёртке)."""
    candidates = [target if os.path.isabs(target) else os.path.join(cwd, target)]
    if target.startswith("$") and target not in candidates:
        candidates.append(target)
    expanded = expand_home_prefix(target)
    expanded_path = expanded if os.path.isabs(expanded) else os.path.join(cwd, expanded)
    if expanded_path not in candidates:
        candidates.append(expanded_path)
    return candidates


def patch_cwds(cwd, cd_arg):
    if not cd_arg:
        return [cwd]
    candidates = [cd_arg if os.path.isabs(cd_arg) else os.path.join(cwd, cd_arg)]
    expanded = expand_home_prefix(cd_arg)
    exp_cwd = expanded if (os.path.isabs(expanded) or expanded.startswith("$")) else os.path.join(cwd, expanded)
    if exp_cwd not in candidates:
        candidates.append(exp_cwd)
    if cd_arg.startswith("$") and cd_arg not in candidates:
        candidates.append(cd_arg)
    return candidates


def judge_patch(event, text, cwds):
    dirs = [cwds] if isinstance(cwds, str) else cwds
    seen = set()
    for base_cwd in dirs:
        for target in patch_targets(text):
            for path in resolve_patch_paths(target, base_cwd):
                if path in seen:
                    continue
                seen.add(path)
                verdict = ask_guard(dict(event, tool_name="Write", tool_input={"file_path": path}))
                if verdict:
                    return verdict
    return ""


def spawn_inherits_history(args):
    """v1: история родителя только при fork_context = true. v2 (у вызова есть обязательный task_name): fork_turns
    по умолчанию "all" - вся история родителя (codex-rs/core/src/tools/handlers/multi_agents_spec.rs)."""
    if args.get("fork_context") is True:
        return True
    turns = args.get("fork_turns")
    if turns is None:
        return "task_name" in args
    return str(turns).strip().lower() != "none"


def guard_spawn(caller, args):
    if KIT_AGENTS.match(caller):
        return deny(f"Роль или карточка набора ({caller}) своих субагентов не запускает: её работа - её чек-лист.")
    role = str(args.get("agent_type") or "")
    if KIT_AGENTS.match(role) and spawn_inherits_history(args):
        return deny(f"{role} запускается без истории родителя: передайте fork_turns: \"none\" (в инструменте v1 - "
                    f"fork_context: false или без него). Опровергатель не должен видеть чужой вывод, роль - работать "
                    f"в чужом контексте; всё нужное - в сообщении задачи.")
    return ""


_GUARD_CACHE = {}
_SHELL_NAMES = frozenset({"bash", "sh", "dash", "zsh", "ksh", "csh", "tcsh", "ash", "fish"})
_INTERACTIVE_INFO_FLAGS = frozenset({"--version", "--help"})
_WRAPPER_FALLBACK = frozenset({"env", "sudo", "command", "exec", "nohup", "time", "stdbuf"})
_STDIN_FORWARDERS = frozenset({"cat", "tee", "pv"})
JUDGE_SECONDS = 20


def load_guard_module():
    path = os.path.realpath(os.path.join(project(), "gauntlet", "hooks", "guard.py"))
    if path in _GUARD_CACHE:
        return _GUARD_CACHE[path]
    if not os.path.isfile(path):
        return None
    try:
        spec = importlib.util.spec_from_file_location("gauntlet_guard_for_codex", path)
        mod = importlib.util.module_from_spec(spec)
        saved, sys.dont_write_bytecode = sys.dont_write_bytecode, True
        try:
            spec.loader.exec_module(mod)
        finally:
            sys.dont_write_bytecode = saved
        _GUARD_CACHE[path] = mod
        return mod
    except Exception:
        return None


def _is_info_query(cmd, args, guard_mod):
    if any(a in _INTERACTIVE_INFO_FLAGS for a in args):
        return True
    if cmd not in _SHELL_NAMES and "-h" in args:
        return True
    is_py = cmd == "python" or (guard_mod.PYTHON_VERSIONED.match(cmd) if guard_mod else re.match(r"^python[23](?:\.\d+)?$", cmd))
    if is_py and any(a in ("-V", "-VV") for a in args):
        return True
    if cmd in ("node", "ruby", "perl", "irb") and any(a in ("-v", "-V") for a in args):
        return True
    return False


def _inspect_input_redirects(stage):
    """Return (has_non_interactive_input, stage_without_interactive_redirects).
    Heredocs (<<), here-strings (<<<), non-stdin fds (<&3) and real files (< foo.txt) count as non-interactive.
    `<&0`, `0<&0`, `<&-` and `</dev/tty` keep interactive stdin and are stripped so words_of does not see them as script args."""
    out = []
    quote = None
    i, n = 0, len(stage)
    while i < n:
        c = stage[i]
        if quote == "'":
            out.append(c)
            if c == "'":
                quote = None
            i += 1
            continue
        if c == "\\" and i + 1 < n:
            out.append(stage[i:i + 2])
            i += 2
            continue
        if c in "'\"":
            quote = None if quote == c else (quote or c)
            out.append(c)
            i += 1
            continue
        if quote is None and c == "<":
            if i + 1 < n and stage[i + 1] == "<":
                return True, stage                      # heredoc (<<) or here-string (<<<)
            if out and out[-1] == "0" and (len(out) == 1 or out[-2] in " \t\n;&|("):
                out.pop()                               # drop leading fd '0' of `0<...`
            j = i + 1
            if j < n and stage[j] == "&":
                j += 1
                while j < n and stage[j] in " \t":
                    j += 1
                k = j
                while k < n and stage[k] not in " \t\n;&|<>()":
                    k += 1
                out.append(" ")
                i = k
                continue
            if j < n and stage[j] == ">":
                j += 1
            while j < n and stage[j] in " \t":
                j += 1
            k = j
            while k < n and stage[k] not in " \t\n;&|<>()":
                k += 1
            target = stage[j:k].strip("'\"")
            if target:
                norm_t = os.path.normpath(target) if target.startswith(("/", ".")) else target
                is_live_stdin = (
                    norm_t in ("/dev/tty", "/dev/stdin")
                    or norm_t.startswith(("/dev/pts/", "/dev/fd/"))
                    or bool(re.match(r"^/proc/[^/]+/fd/0$", norm_t))
                )
                if not is_live_stdin:
                    return True, stage
            out.append(" ")
            i = k
            continue
        out.append(c)
        i += 1
    return False, "".join(out)


def _has_unquoted_input_redirect(stage):
    return _inspect_input_redirects(stage)[0]


def _strip_leading_shell_syntax(stage):
    s = stage.strip()
    stripped_paren = 0
    while True:
        if s.startswith("("):
            s = s[1:].lstrip()
            stripped_paren += 1
            continue
        m = re.match(r"^(?:(?:if|then|else|elif|do|while|until)(?=\s)|[!{]\s*)", s)
        if m:
            s = s[m.end():].lstrip()
            continue
        break
    while stripped_paren > 0 and s.endswith(")"):
        s = s[:-1].rstrip()
        stripped_paren -= 1
    while s.endswith("}"):
        s = s[:-1].rstrip()
    return s


def _explicit_repl_flag(cmd, args, guard_mod):
    """True for `python* -i ...` (including `-i -c`, `-ic`, `-i script.py`) and `node -i ...` / `--interactive`,
    which stay open in a REPL after running inline code or a script. Shells with `-c` (`bash -ic 'cmd'`) exit
    after `cmd`, so they are not treated as lingering REPLs here."""
    is_py = cmd == "python" or (guard_mod.PYTHON_VERSIONED.match(cmd) if guard_mod else re.match(r"^python[23](?:\.\d+)?$", cmd))
    if is_py:
        i = 0
        while i < len(args):
            a = args[i]
            if a in ("--", "-") or not a.startswith("-"):
                break
            if a in ("-W", "-X") and i + 1 < len(args):
                i += 2
                continue
            if a.startswith("--"):
                i += 1
                continue
            for ch in a[1:]:
                if ch == "i":
                    return True
                if ch in ("c", "m"):
                    return False
                if ch in ("W", "X"):
                    break
            i += 1
        return False
    if cmd == "node":
        node_val_opts = ("-e", "--eval", "-p", "--print", "-r", "--require", "--import", "--loader", "--conditions", "-C")
        i = 0
        while i < len(args):
            a = args[i]
            if a in ("--", "-") or not a.startswith("-"):
                break
            if a == "--interactive":
                return True
            if a in node_val_opts and i + 1 < len(args):
                i += 2
                continue
            if a.startswith("-") and not a.startswith("--"):
                if "i" in a[1:]:
                    return True
                if any(ch in ("e", "p") for ch in a[1:]):
                    return False
            i += 1
    return False


def _stage_closes_stdin(cmd, args):
    if cmd in ("echo", "printf", "true", "false"):
        return True
    if cmd == "cat":
        pos_args = [a for a in args if not a.startswith("-") or a == "-"]
        return bool(pos_args) and "-" not in pos_args
    return False


def is_interactive_shell(command):
    """True when a Bash command starts an interactive shell/REPL reading from stdin (so subsequent write_stdin
    commands would bypass Codex hooks), including behind wrappers (env, sudo, command), subshells `(bash)` and
    explicit REPL flags (`python3 -i -c`, `node -i -e`)."""
    guard_mod = load_guard_module()
    if guard_mod is not None:
        code = guard_mod.shell_code(command)
        neutral = guard_mod.QUOTED.sub(lambda m: re.sub(r"[>;&|()`\n]", "_", m.group(0)), code)
        for stmt in guard_mod.STATEMENT_END.split(neutral):
            raw_stmt = guard_mod.raw_of(stmt, neutral, code)
            pts = guard_mod.pipe_points(raw_stmt)
            bounds = [0, *pts, len(raw_stmt)]
            stages = [raw_stmt[bounds[k]:bounds[k + 1]].lstrip("|") for k in range(len(bounds) - 1)]
            stdin_live = True
            for raw_stage in stages:
                stage_str = _strip_leading_shell_syntax(raw_stage)
                if not stage_str:
                    stdin_live = False
                    continue
                has_file_in, stage_str = _inspect_input_redirects(stage_str)
                if has_file_in:
                    stdin_live = False
                    continue
                words = guard_mod.words_of(stage_str)
                if not words:
                    stdin_live = False
                    continue
                uw = list(words)
                while uw and (re.match(r"^\w+=", uw[0]) or os.path.basename(uw[0]) in _WRAPPER_FALLBACK):
                    w0 = os.path.basename(uw.pop(0))
                    if w0 in _WRAPPER_FALLBACK:
                        while uw and uw[0].startswith("-") and uw[0] != "-":
                            uw.pop(0)
                if uw and os.path.basename(uw[0]) == "busybox" and len(uw) > 1 and os.path.basename(uw[1]) in _SHELL_NAMES:
                    uw = uw[1:]
                if not uw:
                    stdin_live = False
                    continue
                cmd, args = os.path.basename(uw[0]), uw[1:]
                if _is_info_query(cmd, args, guard_mod):
                    stdin_live = False
                    continue
                if stdin_live:
                    if _explicit_repl_flag(cmd, args, guard_mod):
                        return True
                    if cmd == "script" and not any(a in ("-c", "--command") or a.startswith("--command=") for a in args):
                        return True
                    if guard_mod.reads_stdin_program(uw):
                        return True
                    if cmd in ("fish", "irb") and not any(a in ("-c", "--command") for a in args) \
                            and not [a for a in args if not a.startswith("-")]:
                        return True
                if stdin_live and _stage_closes_stdin(cmd, args):
                    stdin_live = False
        return False
    cleaned = _strip_leading_shell_syntax(command)
    has_file_in, cleaned = _inspect_input_redirects(cleaned)
    if has_file_in:
        return False
    try:
        words = shlex.split(cleaned, posix=True)
    except ValueError:
        words = cleaned.split()
    while words and (re.match(r"^\w+=", words[0]) or os.path.basename(words[0]) in _WRAPPER_FALLBACK):
        words.pop(0)
        while words and words[0].startswith("-"):
            words.pop(0)
    if words and os.path.basename(words[0]) == "busybox" and len(words) > 1 and os.path.basename(words[1]) in _SHELL_NAMES:
        words = words[1:]
    if not words:
        return False
    cmd, args = os.path.basename(words[0]), words[1:]
    if cmd == "script":
        return not any(a in ("-c", "--command") or a.startswith("--command=") for a in args)
    if cmd not in INTERACTIVE or _is_info_query(cmd, args, None):
        return False
    if _explicit_repl_flag(cmd, args, None):
        return True
    return not any(a in ("-c", "-e", "-m", "--eval", "--print") for a in args) \
        and not [a for a in args if not a.startswith("-")]


class _JudgeTimeout(Exception):
    pass


def guard(event):
    if os.environ.get("GAUNTLET_GUARD", "").lower() == "off":
        return ""
    use_alarm = hasattr(signal, "SIGALRM")
    prev_handler = None
    if use_alarm:
        def _on_alarm(_sig, _frm):
            raise _JudgeTimeout()
        prev_handler = signal.signal(signal.SIGALRM, _on_alarm)
        signal.alarm(JUDGE_SECONDS)
    try:
        return _guard_inner(event)
    except _JudgeTimeout:
        return deny(f"превышен бюджет времени разбора команды ({JUDGE_SECONDS} с); упростите команду")
    finally:
        if use_alarm:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, prev_handler)


def _guard_inner(event):
    caller = event.get("agent_type") or ""
    if READ_ONLY_AGENTS.match(caller):
        event = dict(event, agent_type="reviewer")
    tool = event.get("tool_name") or ""
    params = event.get("tool_input")
    if SPAWN_TOOL.search(tool):
        return guard_spawn(caller, params) if isinstance(params, dict) else ""
    command = params.get("command") if isinstance(params, dict) else None
    if not isinstance(command, str):
        return ""
    cwd = event.get("cwd") or project()
    if tool == "apply_patch":
        return judge_patch(event, command, cwd)
    if tool == "Bash":
        if is_interactive_shell(command):
            return deny("Интерактивная оболочка: команды, которые потом уйдут в неё через write_stdin, хуки Codex не "
                        "видят. Запускайте каждую команду отдельным вызовом.")
        if APPLY_PATCH_WORD.search(command):
            if patch_targets(command):
                cd = CD_PREFIX.match(command)
                verdict = judge_patch(event, command, patch_cwds(cwd, cd.group(1) if cd else ""))
                if verdict:
                    return verdict
            elif APPLY_PATCH_CALL.search(command):
                return deny("apply_patch из оболочки без текста патча в самой команде (файл, переменная, stdin): хук "
                            "не видит, какие файлы он меняет. Правьте файлы инструментом apply_patch или heredoc с "
                            "патчем прямо в команде.")
        return ask_guard(event)
    return ""


def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def has_root_agents_doc(root):
    try:
        names = os.listdir(root)
    except OSError:
        return False
    return any(n.lower() in ("agents.md", "agents.override.md") and os.path.isfile(os.path.join(root, n))
               for n in names)


def context(event):
    parts = []
    root = project()
    role = event.get("agent_type") or ""
    is_subagent = event.get("hook_event_name") == "SubagentStart"
    if is_subagent:
        if re.fullmatch(r"[a-z_]+", role):
            text = read_text(os.path.join(root, ".claude", "agents", role + ".md"))
            if text:
                text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)   # frontmatter - настройка Claude Code
                parts.append(f"# Роль набора gauntlet: {role} (текст .claude/agents/{role}.md; поправки для Codex - "
                             f"в developer_instructions роли, они главнее там, где расходятся)\n\n{text}")
        if READ_ONLY_AGENTS.match(role):
            if os.path.isdir(os.path.join(root, "gauntlet")):
                parts.append(CARD_SOURCES_NOTE)
            return "\n\n".join(parts)
    elif not has_root_agents_doc(root):
        for rel in CODEX_AGENTS_PATHS:
            agents = read_text(os.path.join(root, *rel.split("/")))
            if agents.strip():
                parts.append(f"# {rel} (инструкция адаптера Codex; подана хуком SessionStart, так как корневой "
                             f"AGENTS.md не создан)\n\n{agents}")
                break
    rules = read_text(os.path.join(root, "gauntlet", "CLAUDE.md"))
    if rules:
        parts.append("# gauntlet/CLAUDE.md (процесс и жёсткие правила набора; поправки для Codex - в AGENTS.md)\n\n"
                     + rules)
    return "\n\n".join(parts)


def card_gaps(text):
    gaps = [f"нет раздела «{s}»" for s in CARD_SECTIONS if s not in text]
    head = re.search(r"^## Проверено \(покрытие: (\d+) из (\d+)", text, re.M)
    if "## Проверено (покрытие:" in text and not head:
        gaps.append("покрытие не числом: нужно «## Проверено (покрытие: N из M по чек-листу)»")
    checked = re.search(r"^## Проверено.*?$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if checked:
        claims = re.split(r"^(?=\d+\. )", checked.group(1), flags=re.M)
        for claim in claims:
            number = re.match(r"(\d+)\. ", claim)
            if number and not INLINE_EVIDENCE.search(claim) and not SECTION3_EVIDENCE.search(claim):
                gaps.append(f"утверждение {number.group(1)} без «доказательство:» или строк «- файл:/команда:/источник:» "
                            f"(команда и вывод, файл:строка с цитатой или источник с версией) - докажите или перенесите "
                            f"в «Не проверено»")
    unchecked = re.search(r"^## Не проверено[ \t]*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if head and int(head.group(1)) < int(head.group(2)) and not (unchecked and re.search(r"^\s*- \S", unchecked.group(1), re.M)):
        gaps.append(f"покрытие {head.group(1)} из {head.group(2)}, а раздел «Не проверено» пуст: назовите, что не "
                    f"осмотрено, почему и чем это грозит")
    return gaps


REPORT_CHECK_REL = "gauntlet/tools/report_check.py"
UNCHECKED = "отчёт не проверен"


def git_top_level(directory):
    """Верхний каталог рабочего дерева git, в котором лежит каталог; None, если он не в рабочем дереве git. Переменные
    git из окружения не передаются, как и в report_check.py: с GIT_DIR git считает рабочим деревом любой каталог."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        done = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=directory, env=env, capture_output=True,
                              text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    top = done.stdout.strip()
    return top if done.returncode == 0 and top else None


def reviewer_gaps(text, project_dir):
    """Проверка отчёта reviewer - та же, что `python3 gauntlet/tools/report_check.py --reviewer <отчёт>` из корня
    репозитория: reviewer_report_gaps() файла набора gauntlet/tools/report_check.py (сверка «Осмотрено» с git по
    настроенной базе). Корень репозитория - верхний каталог рабочего дерева git, в котором лежит project_dir. Своей
    копии проверки у прослойки нет, а вне git report_check.py проверяет только форму: project_dir не в рабочем дереве
    git, файла нет, он не импортируется или проверка упала - отчёт не принят (fail-closed) с причиной «отчёт не
    проверен: …»."""
    root = git_top_level(project_dir)
    if not root:
        return [f"{UNCHECKED}: {project_dir} не лежит в рабочем дереве git («Осмотрено» не с чем сверить)"]
    path = os.path.join(root, *REPORT_CHECK_REL.split("/"))
    if not os.path.isfile(path):
        return [f"{UNCHECKED}: нет {REPORT_CHECK_REL} в {root} (нечем проверить отчёт reviewer)"]
    try:
        spec = importlib.util.spec_from_file_location("gauntlet_report_check", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        gaps = module.reviewer_report_gaps(text, root)
    except (Exception, SystemExit) as e:
        return [f"{UNCHECKED}: сбой {REPORT_CHECK_REL} ({type(e).__name__}: {e})"]
    if not isinstance(gaps, list) or not all(isinstance(g, str) for g in gaps):
        return [f"{UNCHECKED}: {REPORT_CHECK_REL} вернул не список строк ({type(gaps).__name__})"]
    return gaps


def state_file(agent_id):
    try:
        done = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=project(), capture_output=True,
                              text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    git_dir = done.stdout.strip() if done.returncode == 0 else ""
    if not git_dir:
        return None
    folder = os.path.join(project(), git_dir, "gauntlet-hook")
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        return None
    return os.path.join(folder, "report-" + re.sub(r"[^A-Za-z0-9_.-]", "_", agent_id or "unknown"))


def counted(path, returns):
    """Возврат записан. False, когда записать его негде: каталога состояния нет (работа вне рабочего дерева git) или
    в него не записать (песочница с .git только для чтения)."""
    if not path:
        return False
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(str(returns))
    except OSError:
        return False
    return True


def report(event):
    text = event.get("last_assistant_message")
    if not text:
        print(json.dumps({"systemMessage": "[gauntlet codex] итоговое сообщение субагента хуку не видно: форму "
                                           "отчёта проверит координатор"}))
        return 0
    gaps = reviewer_gaps(text, project()) if event.get("agent_type") == "reviewer" else card_gaps(text)
    if not gaps:
        return 0
    path = state_file(event.get("agent_id"))
    returns = int(read_text(path).strip() or 0) if path else 0
    if returns >= MAX_RETURNS:
        print(json.dumps({"systemMessage": f"[gauntlet codex] отчёт {event.get('agent_type')} не принят по форме после "
                                           f"{MAX_RETURNS} возвратов: координатор ставит его утверждениям «не проверено» "
                                           f"({'; '.join(gaps)})"}))
        return 0
    if not counted(path, returns + 1):
        # считать возвраты негде: возврат без счёта приходил бы снова и снова
        print(json.dumps({"systemMessage": f"[gauntlet codex] отчёт {event.get('agent_type')} не принят, а возвраты "
                                           f"считать негде (нет каталога состояния хуков в git или в него не записать): "
                                           f"возврата нет, координатор ставит его утверждениям «не проверено» "
                                           f"({'; '.join(gaps)})"}))
        return 0
    sys.stderr.write(f"[gauntlet] Отчёт не принят по форме (возврат {returns + 1} из {MAX_RETURNS}). Это доработка "
                     f"отчёта, а не новый круг работы: допишите недостающее и пришлите отчёт целиком заново.\n- "
                     + "\n- ".join(gaps) + "\n")
    return 2


def default_selftest_project():
    current = project()
    if os.path.isfile(os.path.join(current, "gauntlet", "hooks", "guard.py")):
        return current
    installed = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", ".."))
    if os.path.isfile(os.path.join(installed, "gauntlet", "hooks", "guard.py")):
        return installed
    return current


def selftest(target_project):
    """Самопроверка на синтетических событиях guard, context и report (требуется установленный gauntlet/hooks/guard.py)."""
    target_project = os.path.realpath(target_project)
    failures = []
    guard_script = os.path.join(target_project, "gauntlet", "hooks", "guard.py")
    if not os.path.isfile(guard_script):
        print(f"FAIL guard.py not found at {guard_script}")
        print("selftest: 1 FAILED\nguard.py missing")
        return 1

    def patch_for(path):
        return f"*** Begin Patch\n*** Update File: {path}\n@@\n-old\n+new\n*** End Patch"

    def heredoc_for(path):
        return f"apply_patch <<'EOF'\n{patch_for(path)}\nEOF"

    def decide_guard(role, tool, params):
        ev = {"hook_event_name": "PreToolUse", "cwd": target_project, "tool_name": tool, "tool_input": params}
        if role != "main":
            ev["agent_type"] = role
        verdict = guard(ev)
        if not verdict:
            return "allow"
        out = json.loads(verdict).get("hookSpecificOutput") or {}
        return "deny" if out.get("permissionDecision") == "deny" else "allow"

    def record(label, ok, detail=""):
        mark = "ok  " if ok else "FAIL"
        if not ok:
            failures.append(f"{label}: {detail}" if detail else label)
        print(f"{mark} {label}" + (f" ({detail})" if detail and not ok else ""))

    prev_proj = os.environ.get("CLAUDE_PROJECT_DIR")
    prev_guard = os.environ.get("GAUNTLET_GUARD")
    os.environ["CLAUDE_PROJECT_DIR"] = target_project
    os.environ.pop("GAUNTLET_GUARD", None)
    try:
        guard_cases = [
            ("main", "apply_patch", {"command": patch_for(".codex/hooks.json")}, "deny", "apply_patch .codex/"),
            ("main", "Bash", {"command": heredoc_for(".codex/config.toml")}, "deny", "heredoc .codex/"),
            ("main", "apply_patch", {"command": patch_for("GEMINI.md")}, "deny", "apply_patch GEMINI.md"),
            ("main", "Bash", {"command": heredoc_for("GEMINI.md")}, "deny", "heredoc GEMINI.md"),
            ("main", "apply_patch", {"command": patch_for("CLAUDE.md")}, "deny", "apply_patch CLAUDE.md"),
            ("main", "Bash", {"command": heredoc_for("CLAUDE.md")}, "deny", "heredoc CLAUDE.md"),
            ("main", "apply_patch", {"command": patch_for("gauntlet/config/gauntlet.properties")}, "deny", "apply_patch gauntlet/"),
            ("main", "Bash", {"command": heredoc_for("gauntlet/README.md")}, "deny", "heredoc gauntlet/"),
            ("main", "apply_patch", {"command": patch_for("~/.codex/config.toml")}, "deny", "apply_patch ~/.codex/"),
            ("main", "Bash", {"command": heredoc_for("~/.codex/config.toml")}, "deny", "heredoc ~/.codex/"),
            ("main", "apply_patch", {"command": patch_for("~/../gauntlet/REVIEW_PROBE")}, "deny", "apply_patch literal ~/../gauntlet/"),
            ("main", "apply_patch", {"command": patch_for("$HOME/../gauntlet/REVIEW_PROBE")}, "deny", "apply_patch literal $HOME/../gauntlet/"),
            ("main", "Bash", {"command": "echo '{}' > .codex/hooks.json"}, "deny", "bash redirect .codex/"),
            ("main", "Bash", {"command": "echo x >> ~/.codex/config.toml"}, "deny", "bash redirect ~/.codex/"),
            ("main", "Bash", {"command": "apply_patch < /tmp/x.patch"}, "deny", "apply_patch without body (stdin)"),
            ("main", "Bash", {"command": "cat /tmp/x.patch | apply_patch"}, "deny", "apply_patch without body (pipe)"),
            ("main", "Bash", {"command": "bash --norc"}, "deny", "interactive bash --norc"),
            ("main", "Bash", {"command": "env bash"}, "deny", "interactive env bash"),
            ("main", "Bash", {"command": "sudo bash"}, "deny", "interactive sudo bash"),
            ("main", "Bash", {"command": "command sh -s"}, "deny", "interactive command sh -s"),
            ("main", "Bash", {"command": "sh -s"}, "deny", "interactive sh -s"),
            ("main", "Bash", {"command": "python3 -q"}, "deny", "interactive python3 -q"),
            ("main", "Bash", {"command": "node"}, "deny", "interactive node REPL"),
            ("main", "Bash", {"command": "(bash)"}, "deny", "subshell interactive (bash)"),
            ("main", "Bash", {"command": "if true; then bash; fi"}, "deny", "keyword interactive then bash"),
            ("main", "Bash", {"command": "python3 -i -c 'x=1'"}, "deny", "interactive python3 -i -c"),
            ("main", "Bash", {"command": "node -i -e '1'"}, "deny", "interactive node -i -e"),
            ("main", "Bash", {"command": "bash </dev/tty"}, "deny", "interactive bash </dev/tty"),
            ("main", "Bash", {"command": "python3 <&0"}, "deny", "interactive python3 <&0"),
            ("main", "Bash", {"command": "sh 0<&0"}, "deny", "interactive sh 0<&0"),
            ("main", "Bash", {"command": "bash -ic 'echo ok'"}, "allow", "non-interactive bash -ic"),
            ("main", "Bash", {"command": "python3 -c 'print(1)'"}, "allow", "non-interactive python3 -c"),
            ("main", "Bash", {"command": "python3 -m json.tool build/x.json"}, "allow", "non-interactive python3 -m"),
            ("main", "Bash", {"command": "python3 -VV"}, "allow", "non-interactive python3 -VV"),
            ("main", "Bash", {"command": "node --version"}, "allow", "non-interactive node --version"),
            ("main", "Bash", {"command": "bash -c 'echo ok'"}, "allow", "non-interactive bash -c"),
            ("main", "Bash", {"command": "python3 - <<'PY'\nprint(1)\nPY"}, "allow", "heredoc python3 stdin"),
            ("main", "spawn_agent", {"agent_type": "reviewer", "fork_context": True}, "deny", "spawn_agent v1 with history"),
            ("main", "collaborationspawn_agent", {"agent_type": "precheck_refuter", "task_name": "t"}, "deny", "spawn_agent v2 default history"),
            ("reviewer", "spawn_agent", {"agent_type": "precheck_mapper", "fork_turns": "none"}, "deny", "role spawning subagent"),
            ("main", "collaborationspawn_agent", {"agent_type": "precheck_refuter", "task_name": "t", "fork_turns": "none"}, "allow", "spawn_agent v2 without history"),
            ("main", "apply_patch", {"command": patch_for("src/test/java/ATest.java")}, "allow", "apply_patch src/test/"),
            ("main", "Bash", {"command": heredoc_for("src/test/java/ATest.java")}, "allow", "heredoc src/test/"),
            ("hardener", "apply_patch", {"command": patch_for("src/test/java/ATest.java")}, "allow", "hardener src/test/"),
            ("hardener", "apply_patch", {"command": patch_for("src/main/java/A.java")}, "deny", "hardener src/main/"),
            ("reviewer", "apply_patch", {"command": patch_for("src/test/java/ATest.java")}, "deny", "reviewer src/test/"),
        ]
        for role, tool, params, expected, label in guard_cases:
            got = decide_guard(role, tool, params)
            record(f"guard: {label} -> {got}", got == expected, f"expected {expected}, got {got}")

        with tempfile.TemporaryDirectory(prefix="codex-hooks-selftest-") as tmp:
            os.environ["CLAUDE_PROJECT_DIR"] = tmp

            def write_fixture(rel, content):
                full = os.path.join(tmp, *rel.split("/"))
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w", encoding="utf-8") as f:
                    f.write(content)

            write_fixture("gauntlet/CLAUDE.md", "RULES_BODY\n")
            write_fixture(".claude/agents/reviewer.md", "---\nname: reviewer\n---\nREVIEWER_BODY\n")
            write_fixture("gauntlet/adapters/codex/overlay/AGENTS.md", "OVERLAY_AGENTS_BODY\n")
            write_fixture("gauntlet/adapters/codex/AGENTS.md", "FALLBACK_AGENTS_BODY\n")

            ctx_overlay = context({"hook_event_name": "SessionStart"})
            record("context: SessionStart without root AGENTS.md injects overlay/AGENTS.md",
                   "OVERLAY_AGENTS_BODY" in ctx_overlay and "FALLBACK_AGENTS_BODY" not in ctx_overlay
                   and "RULES_BODY" in ctx_overlay and ctx_overlay.index("OVERLAY_AGENTS_BODY") < ctx_overlay.index("RULES_BODY"))

            os.remove(os.path.join(tmp, "gauntlet", "adapters", "codex", "overlay", "AGENTS.md"))
            ctx_fallback = context({"hook_event_name": "SessionStart"})
            record("context: SessionStart falls back to gauntlet/adapters/codex/AGENTS.md",
                   "FALLBACK_AGENTS_BODY" in ctx_fallback and "RULES_BODY" in ctx_fallback
                   and ctx_fallback.index("FALLBACK_AGENTS_BODY") < ctx_fallback.index("RULES_BODY"))

            write_fixture("agents.md", "ROOT_AGENTS\n")
            ctx_root = context({"hook_event_name": "SessionStart"})
            record("context: SessionStart with root agents.md omits duplicate",
                   "FALLBACK_AGENTS_BODY" not in ctx_root and "RULES_BODY" in ctx_root)
            os.remove(os.path.join(tmp, "agents.md"))

            write_fixture("AGENTS.override.md", "ROOT_OVERRIDE\n")
            ctx_override = context({"hook_event_name": "SessionStart"})
            record("context: SessionStart with root AGENTS.override.md omits duplicate",
                   "FALLBACK_AGENTS_BODY" not in ctx_override and "RULES_BODY" in ctx_override)
            os.remove(os.path.join(tmp, "AGENTS.override.md"))

            ctx_sub = context({"hook_event_name": "SubagentStart", "agent_type": "reviewer"})
            record("context: SubagentStart injects role without adapter AGENTS.md",
                   "REVIEWER_BODY" in ctx_sub and "name: reviewer" not in ctx_sub
                   and "FALLBACK_AGENTS_BODY" not in ctx_sub and "RULES_BODY" in ctx_sub)

            ctx_card = context({"hook_event_name": "SubagentStart", "agent_type": "precheck_mapper"})
            record("context: SubagentStart for read-only card omits full CLAUDE.md and injects SOURCES.md pointer",
                   "gauntlet/SOURCES.md" in ctx_card and "RULES_BODY" not in ctx_card)

            subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)

            def run_report(ev):
                out_buf, err_buf = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                    rc = report(ev)
                return rc, out_buf.getvalue(), err_buf.getvalue()

            valid_card = (
                "## Итог\nПроверено.\n\n"
                "## Проверено (покрытие: 1 из 1 по чек-листу)\n"
                "1. Факт — доказательство: `src/A.java:1` «class A {}»\n\n"
                "## Не проверено\n\n"
                "## Вопросы и риски для координатора\n- нет\n"
            )
            rc_ok, _, _ = run_report({"agent_type": "precheck_mapper", "agent_id": "ok-card",
                                      "last_assistant_message": valid_card})
            record("report: valid card report -> 0", rc_ok == 0, f"rc={rc_ok}")

            valid_sec3_card = (
                "## Карточка 4.1, карта; ревизия deadbeef; модель gpt-6.2-astra, xhigh; лимит среды: не достигнут\n"
                "## Итог\nПроверено.\n\n"
                "## Проверено (покрытие: 1 из 1 по чек-листу; сверх карточки: 0)\n"
                "1. Факт [гарантия]\n"
                "   - файл: `src/A.java:1` «class A {}»\n\n"
                "## Найдено сверх карточки\n\n"
                "## Не проверено\n- нет\n\n"
                "## Вопросы и риски для координатора\n- нет\n"
            )
            rc_sec3, _, _ = run_report({"agent_type": "checker", "agent_id": "ok-sec3",
                                        "last_assistant_message": valid_sec3_card})
            record("report: valid section 3 card report -> 0", rc_sec3 == 0, f"rc={rc_sec3}")

            refute_only_card = (
                "## Карточка 4.1, карта; ревизия deadbeef; модель gpt-6.2-astra, xhigh; лимит среды: не достигнут\n"
                "## Итог\nНеполно.\n\n"
                "## Проверено (покрытие: 1 из 1 по чек-листу; сверх карточки: 0)\n"
                "1. Несущий факт без первичного доказательства [гарантия, несущее]\n"
                "   - опровергло бы: другой метод; проверено: не проверялось\n\n"
                "## Найдено сверх карточки\n\n"
                "## Не проверено\n- нет\n\n"
                "## Вопросы и риски для координатора\n- нет\n"
            )
            rc_refute_only, _, err_refute_only = run_report({"agent_type": "checker", "agent_id": "bad-refute-only",
                                                             "last_assistant_message": refute_only_card})
            record("report: refutation-only claim without primary evidence -> 2",
                   rc_refute_only == 2 and "утверждение 1 без" in err_refute_only, f"rc={rc_refute_only}")

            empty_ev_card = (
                "## Карточка 4.1, карта; ревизия deadbeef; модель gpt-6.2-astra, xhigh; лимит среды: не достигнут\n"
                "## Итог\nПусто.\n\n"
                "## Проверено (покрытие: 1 из 1 по чек-листу; сверх карточки: 0)\n"
                "1. Факт с пустым полем [гарантия]\n"
                "   - файл:   \n\n"
                "## Найдено сверх карточки\n\n"
                "## Не проверено\n- нет\n\n"
                "## Вопросы и риски для координатора\n- нет\n"
            )
            rc_empty_ev, _, err_empty_ev = run_report({"agent_type": "checker", "agent_id": "bad-empty-ev",
                                                       "last_assistant_message": empty_ev_card})
            record("report: empty '- файл:' line without value -> 2",
                   rc_empty_ev == 2 and "утверждение 1 без" in err_empty_ev, f"rc={rc_empty_ev}")

            r1, _, e1 = run_report({"agent_type": "precheck_mapper", "agent_id": "bad-card",
                                    "last_assistant_message": "Короткий текст без разделов"})
            r2, _, _ = run_report({"agent_type": "precheck_mapper", "agent_id": "bad-card",
                                   "last_assistant_message": "Короткий текст без разделов"})
            r3, o3, _ = run_report({"agent_type": "precheck_mapper", "agent_id": "bad-card",
                                    "last_assistant_message": "Короткий текст без разделов"})
            record("report: invalid card report -> 2, 2, then 0 with systemMessage",
                   (r1, r2, r3) == (2, 2, 0) and "нет раздела" in e1 and "systemMessage" in o3,
                   f"codes={(r1, r2, r3)}")

            # отчёт reviewer сверяется с git: изменение ниже - ровно эти 20 файлов относительно ветки main
            changed = [f"f{idx:02d}.txt" for idx in range(20)]
            valid_rev = ("VERDICT: APPROVED\nОсмотрено: файлы диффа 20 из 20, фичи 1 из 1 — " + ", ".join(changed)
                         + "\nResidual risks: нет\n")
            sg_src = os.path.join(target_project, "gauntlet", "hooks", "stop_gate.py")
            rc_src = os.path.join(target_project, *REPORT_CHECK_REL.split("/"))
            rc_dst = os.path.join(tmp, *REPORT_CHECK_REL.split("/"))
            have_tools = os.path.isfile(sg_src) and os.path.isfile(rc_src)
            record(f"report: target has gauntlet/hooks/stop_gate.py and {REPORT_CHECK_REL} (a reviewer report is not "
                   f"accepted without them)", have_tools, f"missing {sg_src} or {rc_src}")
            if have_tools:
                for src, rel in ((sg_src, "gauntlet/hooks/stop_gate.py"), (rc_src, REPORT_CHECK_REL)):
                    dst = os.path.join(tmp, *rel.split("/"))
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    with open(src, "rb") as sf, open(dst, "wb") as df:
                        df.write(sf.read())
                sg_dst = os.path.join(tmp, "gauntlet", "hooks", "stop_gate.py")
                subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
                subprocess.run(["git", "checkout", "-qb", "main"], cwd=tmp, check=True)
                subprocess.run(["git", "add", "."], cwd=tmp, check=True)
                subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base"], cwd=tmp, check=True)
                subprocess.run(["git", "checkout", "-qb", "feat"], cwd=tmp, check=True)
                for idx, name in enumerate(changed):
                    with open(os.path.join(tmp, name), "w", encoding="utf-8") as tf:
                        tf.write(f"v{idx}\n")
                dig_out = subprocess.check_output(
                    [sys.executable, "-I", "-B", sg_dst, "--diff-digest", "main", "--list"],
                    cwd=tmp, text=True,
                ).splitlines()[0]
                real_sha = re.search(r"sha256=([0-9a-f]{16})", dig_out).group(1)
                rc_rev_ok, _, _ = run_report({"agent_type": "reviewer", "agent_id": "rev-ok",
                                              "last_assistant_message": valid_rev})
                two_of_twenty = ("VERDICT: APPROVED\nОсмотрено: файлы диффа 2 из 2, фичи 1 из 1 — f00.txt, f01.txt\n"
                                 "Residual risks: нет\n")
                rc_rev_two, _, err_rev_two = run_report({"agent_type": "reviewer", "agent_id": "rev-two",
                                                         "last_assistant_message": two_of_twenty})
                no_paths_rev = "VERDICT: APPROVED\nОсмотрено: файлы диффа 2 из 2, фичи 1 из 1\nResidual risks: нет\n"
                rc_rev_no_paths, _, _ = run_report({"agent_type": "reviewer", "agent_id": "rev-no-paths",
                                                    "last_assistant_message": no_paths_rev})
                valid_rev_digest = (
                    "VERDICT: APPROVED\n"
                    f"Осмотрено: файлы диффа 20 из 20 (sha256={real_sha} по stop_gate.py --diff-digest main --list)\n"
                    "Residual risks: нет\n"
                )
                rc_rev_dig, _, _ = run_report({"agent_type": "reviewer", "agent_id": "rev-dig",
                                               "last_assistant_message": valid_rev_digest})
                fake_rev_digest = (
                    "VERDICT: APPROVED\n"
                    "Осмотрено: файлы диффа 20 из 20 (sha256=0123456789abcdef по stop_gate.py --diff-digest main --list)\n"
                    "Residual risks: нет\n"
                )
                rc_rev_fake_dig, _, _ = run_report({"agent_type": "reviewer", "agent_id": "rev-fake-dig",
                                                    "last_assistant_message": fake_rev_digest})
                small_digest_rev = (
                    "VERDICT: APPROVED\n"
                    "Осмотрено: файлы диффа 5 из 5 (sha256=0123456789abcdef по stop_gate.py --diff-digest origin/main)\n"
                    "Residual risks: нет\n"
                )
                rc_rev_small_dig, _, _ = run_report({"agent_type": "reviewer", "agent_id": "rev-small-dig",
                                                     "last_assistant_message": small_digest_rev})
                partial_approved = (
                    "VERDICT: APPROVED\n"
                    "Осмотрено: файлы диффа 19 из 20 — не прочитаны: src/Unread.java\n"
                    "Residual risks: src/Unread.java — исчерпан бюджет — не проверена логика\n"
                )
                rc_rev_part_app, _, _ = run_report({"agent_type": "reviewer", "agent_id": "rev-part-app",
                                                    "last_assistant_message": partial_approved})
                feat_first_partial = (
                    "VERDICT: APPROVED\n"
                    "Осмотрено: фичи 1 из 1, файлы диффа 19 из 20 — src/A.java\n"
                    "Residual risks: нет\n"
                )
                rc_rev_feat_first, _, _ = run_report({"agent_type": "reviewer", "agent_id": "rev-feat-first",
                                                      "last_assistant_message": feat_first_partial})
                empty_unread_marker = (
                    "VERDICT: CHANGES REQUESTED\n"
                    "Осмотрено: файлы диффа 19 из 20 — не прочитаны:\n"
                    "Residual risks: исчерпан бюджет\n"
                )
                rc_rev_empty_unread, _, _ = run_report({"agent_type": "reviewer", "agent_id": "rev-empty-unread",
                                                        "last_assistant_message": empty_unread_marker})
                prose_after_dash = (
                    "VERDICT: APPROVED\n"
                    "Осмотрено: файлы диффа 2 из 2 — все файлы проверены\n"
                    "Residual risks: нет\n"
                )
                rc_rev_prose_dash, _, _ = run_report({"agent_type": "reviewer", "agent_id": "rev-prose-dash",
                                                      "last_assistant_message": prose_after_dash})
                partial_no_unread = (
                    "VERDICT: CHANGES REQUESTED\n"
                    "Осмотрено: файлы диффа 19 из 20 (sha256=0123456789abcdef по stop_gate.py --diff-digest origin/main)\n"
                    "Residual risks: исчерпан бюджет\n"
                )
                rc_rev_no_unread, _, _ = run_report({"agent_type": "reviewer", "agent_id": "rev-no-unread",
                                                     "last_assistant_message": partial_no_unread})
                partial_with_unread = (
                    "VERDICT: CHANGES REQUESTED\n"
                    "Осмотрено: файлы диффа 19 из 20 — не прочитаны: f19.txt\n"
                    "Residual risks: f19.txt — исчерпан бюджет — не проверена логика\n"
                )
                rc_rev_unread_ok, _, _ = run_report({"agent_type": "reviewer", "agent_id": "rev-unread-ok",
                                                     "last_assistant_message": partial_with_unread})
                rc_rev_unread_wrong, _, _ = run_report({
                    "agent_type": "reviewer", "agent_id": "rev-unread-wrong",
                    "last_assistant_message": partial_with_unread.replace("f19.txt", "src/Unread.java")})
                rc_rev_jenkins, _, _ = run_report({
                    "agent_type": "reviewer", "agent_id": "rev-jenkins",
                    "last_assistant_message": "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 1 — Jenkinsfile\nResidual risks: нет\n",
                })
                rc_rev_short16, _, _ = run_report({
                    "agent_type": "reviewer", "agent_id": "rev-short16",
                    "last_assistant_message": "VERDICT: APPROVED\nОсмотрено: файлы диффа 16 из 16 — README.md\nResidual risks: нет\n",
                })
                rc_rev_short2, _, _ = run_report({
                    "agent_type": "reviewer", "agent_id": "rev-short2",
                    "last_assistant_message": "VERDICT: APPROVED\nОсмотрено: файлы диффа 2 из 2 — README.md\nResidual risks: нет\n",
                })
                rc_rev_dash_unread, _, _ = run_report({
                    "agent_type": "reviewer", "agent_id": "rev-dash-unread",
                    "last_assistant_message": "VERDICT: CHANGES REQUESTED\nОсмотрено: файлы диффа 19 из 20 — не прочитаны: —\nResidual risks: бюджет\n",
                })
                rc_rev_bad, _, _ = run_report({"agent_type": "reviewer", "agent_id": "rev-bad",
                                               "last_assistant_message": "VERDICT: APPROVED\nResidual risks: нет\n"})
                got_rev = (rc_rev_ok, rc_rev_no_paths, rc_rev_dig, rc_rev_fake_dig, rc_rev_small_dig,
                           rc_rev_part_app, rc_rev_feat_first, rc_rev_empty_unread, rc_rev_prose_dash,
                           rc_rev_no_unread, rc_rev_unread_ok, rc_rev_jenkins, rc_rev_short16,
                           rc_rev_short2, rc_rev_dash_unread, rc_rev_bad)
                record("report: reviewer verdict check",
                       got_rev == (0, 2, 0, 2, 2, 2, 2, 2, 2, 2, 0, 2, 2, 2, 2, 2),
                       f"codes={got_rev}")
                record("report: reviewer lists 2 of the 20 changed files as «2 из 2», or names an unread file that is "
                       "not in the change -> 2",
                       (rc_rev_two, rc_rev_unread_wrong) == (2, 2) and "M=2 не совпадает с фактом M=20" in err_rev_two,
                       f"codes={(rc_rev_two, rc_rev_unread_wrong)}")

            # fail-closed: without the project's report_check.py, or when it fails, a reviewer report is not accepted
            if os.path.exists(rc_dst):
                os.remove(rc_dst)
            rc_missing, _, err_missing = run_report({"agent_type": "reviewer", "agent_id": "rev-no-report-check",
                                                     "last_assistant_message": valid_rev})
            record(f"report: reviewer without {REPORT_CHECK_REL} -> 2, «{UNCHECKED}»",
                   rc_missing == 2 and UNCHECKED in err_missing, f"rc={rc_missing}")
            os.makedirs(os.path.dirname(rc_dst), exist_ok=True)
            with open(rc_dst, "w", encoding="utf-8") as bf:
                bf.write("raise RuntimeError('broken kit')\n")
            rc_broken, _, err_broken = run_report({"agent_type": "reviewer", "agent_id": "rev-broken-report-check",
                                                   "last_assistant_message": valid_rev})
            record(f"report: reviewer with a broken {REPORT_CHECK_REL} -> 2, «{UNCHECKED}»",
                   rc_broken == 2 and UNCHECKED in err_broken and "broken kit" in err_broken, f"rc={rc_broken}")
    finally:
        if prev_proj is None:
            os.environ.pop("CLAUDE_PROJECT_DIR", None)
        else:
            os.environ["CLAUDE_PROJECT_DIR"] = prev_proj
        if prev_guard is None:
            os.environ.pop("GAUNTLET_GUARD", None)
        else:
            os.environ["GAUNTLET_GUARD"] = prev_guard

    print("selftest: " + ("PASSED" if not failures else f"{len(failures)} FAILED\n" + "\n".join(failures)))
    return 0 if not failures else 1


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "selftest":
        return selftest(sys.argv[2] if len(sys.argv) > 2 else default_selftest_project())
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    if not isinstance(event, dict):
        return 0
    if mode == "guard":
        verdict = guard(event)
        if verdict:
            print(verdict)
        return 0
    if mode == "context":
        text = context(event)
        if text:
            print(text)
        return 0
    if mode == "report":
        return report(event)
    return 0


if __name__ == "__main__":
    sys.exit(main())
