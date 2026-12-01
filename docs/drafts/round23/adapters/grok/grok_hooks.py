#!/usr/bin/env python3
"""Grok Build -> gauntlet hooks bridge (gauntlet/adapters/grok/grok_hooks.py).

Grok Build (xAI's `grok` CLI) loads Claude-format hook files and also sends Claude's snake_case spelling of the
common keys (session_id, tool_name, tool_input, stop_hook_active ...). What the kit's hooks read still differs:
  - tool names are Grok's own: run_terminal_command, search_replace, write, hashline_edit, apply_patch. guard.py
    judges Bash, Edit, Write, MultiEdit and NotebookEdit and lets every other name through, so on its own it allows
    every edit and every command a Grok agent makes;
  - a subagent is named by subagentType and identified by subagentId; agent_type and agent_id are absent, so the
    role scopes in guard.py never apply (a subagent's events carry its own session id, so stop marks stay apart);
  - a hook input over 128 KiB arrives cut (toolInputTruncated): guard.py must not judge a command or a patch it
    cannot read whole;
  - SessionStart output never reaches the model, so the hook status line has to travel another way.
This bridge rewrites each event into the shape the kit's hooks read and runs those hooks unchanged.

  grok_hooks.py session-start        SessionStart: session_start.sh; its status line is written to
                                     $(git rev-parse --git-path gauntlet-hook)/grok-status.txt, which the agent
                                     prints first (per working copy, like stop_gate.py's own state)
  grok_hooks.py guard                PreToolUse: guard.py on the rewritten event; AGENTS.md, .grok/ and Grok's user
                                     configuration count as human-owned too; a cut shell command or patch, or an
                                     input that is not an object, is refused
  grok_hooks.py stop ARGS...         Stop / SubagentStop: stop_gate.py ARGS on the rewritten event. On Stop it first
                                     keeps the agent working while its own subagents or a Gradle run still go on
  grok_hooks.py report               SubagentStop of the reviewer or a read-only card: the final message has the
                                     sections of the report format; at most two returns, then it lets the agent go

Like the kit's hooks it fails open on input it cannot read: a broken hook must not brick a session. CI stays the
judge. Humans switch it off with the kit's own variables (GAUNTLET_GUARD=off, GAUNTLET_STOP_HOOK=off).
"""
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import time

sys.dont_write_bytecode = True          # importing guard.py must not leave __pycache__ inside gauntlet/

ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.environ.get("GROK_WORKSPACE_ROOT") or os.getcwd()
HOOKS = os.path.join(ROOT, "gauntlet", "hooks")
# Grok tool -> the Claude tool guard.py judges. Direct Claude tool names are mapped as well so events with those names
# never bypass guard.py when [compat.claude] hooks = false.
TOOLS = {"run_terminal_command": "Bash", "run_terminal_cmd": "Bash", "search_replace": "Edit",
         "hashline_edit": "Edit", "write": "Write",
         "Bash": "Bash", "Edit": "Edit", "Write": "Write", "MultiEdit": "MultiEdit", "NotebookEdit": "NotebookEdit"}
PATCH_PATH = re.compile(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+?)\s*$", re.M)
ROLES = {"specifier", "hardener", "reviewer"}
# Subagent types that may not change files or git state: guard.py gives them the reviewer's rights.
READ_ONLY = re.compile(r"^(?:gauntlet-card-[a-z0-9-]+|explore|plan)$")
# Paths a Grok agent must not change on top of guard.py's HUMAN_OWNED: its project instructions and configuration.
GROK_OWNED = ("AGENTS.md", ".grok/")
# Grok's user configuration (GROK_HOME, default ~/.grok): what could switch hooks, trust or rules off.
GROK_USER = ("config.toml", "managed_config.toml", "requirements.toml", "sandbox.toml", "trusted_folders.toml",
             "hooks", "hooks-paths", "disabled-hooks", "agents", "rules", "personas", "roles", "plugins", "skills")
REPORT_SECTIONS = ("## Итог", "## Проверено", "## Не проверено", "## Вопросы и риски")
COVERAGE = re.compile(r"покрытие:[^\n]*?\d+\s*из\s*\d+", re.I)
EVIDENCE = re.compile(r"доказательство:", re.I)
CLIPPED = re.compile(r"\[\+\d+ chars\]\s*$")
MAX_RETURNS = 2
# Grok cuts a tool input whose JSON passes 128 KiB (toolInputTruncated): 1.0.45 sends the whole input as one string,
# 1.0.92 keeps the keys and cuts long strings. Its hooks guide: a guard that checks a string's text should deny then.
CUT = ("[gauntlet guard] Grok cut this call's input for the hooks (over 128 KiB), so the guard cannot read all of it. "
       "Split the command into shorter ones, or write long text to a file with the file tools first.")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    raw = sys.stdin.read()
    try:
        event = json.loads(raw)
    except ValueError:
        return 0
    if not isinstance(event, dict):
        return 0
    if mode == "session-start":
        return session_start(event, raw)
    if mode == "guard":
        return guard(event)
    if mode == "stop":
        return stop(event, sys.argv[2:])
    if mode == "report":
        return report(event)
    sys.stderr.write(f"grok_hooks.py: unknown mode {mode!r}\n")
    return 0


# ----------------------------------------------------------------------------- shared

def role(event):
    """The agent_type guard.py and stop_gate.py read: the kit's role, reviewer rights for a read-only card, or None."""
    kind = event.get("subagentType") or event.get("agent_type")
    if not kind:
        return None
    if kind in ROLES:
        return kind
    return "reviewer" if READ_ONLY.match(kind) else kind


def claude_event(event, **changes):
    out = dict(event)
    out.setdefault("session_id", event.get("sessionId"))
    out.setdefault("stop_hook_active", bool(event.get("stopHookActive")))
    out.setdefault("last_assistant_message", event.get("lastAssistantMessage"))
    if event.get("subagentId"):
        out["agent_id"] = event["subagentId"]
    agent = role(event)
    if agent:
        out["agent_type"] = agent
    else:
        out.pop("agent_type", None)
    out.update(changes)
    return out


def state_dir():
    """The folder stop_gate.py keeps its state in: per working copy, so parallel Grok worktrees do not share it."""
    try:
        path = subprocess.run(["git", "rev-parse", "--git-path", "gauntlet-hook"], cwd=ROOT, capture_output=True,
                              text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    if not path:
        return None
    path = path if os.path.isabs(path) else os.path.join(ROOT, path)
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        return None
    return path


def safe(text):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(text))[:120]


# ----------------------------------------------------------------------------- SessionStart

def session_start(event, raw):
    try:
        proc = subprocess.run(["bash", os.path.join(HOOKS, "session_start.sh")], input=raw.encode(), cwd=ROOT,
                              capture_output=True, timeout=170)
        lines = proc.stdout.decode("utf-8", "replace").strip().splitlines()
        status = lines[-1] if lines else "[gauntlet] WARNING: session_start.sh printed nothing"
    except (OSError, subprocess.SubprocessError) as e:
        status = f"[gauntlet] WARNING: session_start.sh did not run: {e}"
    folder = state_dir()
    if folder:
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        try:
            with open(os.path.join(folder, "grok-status.txt"), "w", encoding="utf-8") as f:
                f.write(f"{stamp} session {event.get('sessionId') or event.get('session_id')}: {status}\n")
        except OSError:
            pass                                     # a read-only sandbox: no status line, the agent says so
    return 0


# ----------------------------------------------------------------------------- PreToolUse

def guard(event):
    tool = event.get("toolName") or event.get("tool_name") or ""
    params = event.get("toolInput") or event.get("tool_input") or {}
    if tool not in TOOLS and tool != "apply_patch":
        return 0
    if event.get("toolInputTruncated") and os.environ.get("GAUNTLET_GUARD", "").lower() != "off" and (
            not isinstance(params, dict) or tool == "apply_patch" or TOOLS[tool] == "Bash"):
        sys.stdout.write(json.dumps({"hookSpecificOutput": {      # a file tool's path is never cut: judged below
            "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": CUT}}))
        return 0
    if not isinstance(params, dict):
        return 0
    if tool in TOOLS:
        calls = [(TOOLS[tool], params)]
    else:                                                # apply_patch: every file the patch names
        text = params.get("patch") or params.get("input") or ""
        calls = [("Edit", {"file_path": p}) for p in PATCH_PATH.findall(text if isinstance(text, str) else "")]
    for claude_tool, tool_input in calls:
        verdict = judge(claude_event(event, tool_name=claude_tool, tool_input=tool_input, hook_event_name="PreToolUse"))
        if verdict:
            sys.stdout.write(verdict)
            return 0
    return 0


def load_guard():
    spec = importlib.util.spec_from_file_location("gauntlet_guard", os.path.join(HOOKS, "guard.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.HUMAN_OWNED = tuple(module.HUMAN_OWNED) + GROK_OWNED
    kit_check = module.user_config_violation

    def user_config_violation(path):
        return kit_check(path) or grok_user_violation(path)

    module.user_config_violation = user_config_violation
    return module


def grok_user_violation(path):
    if not path:
        return None
    home = os.path.realpath(os.path.expanduser(os.environ.get("GROK_HOME") or "~/.grok"))
    target = os.path.expanduser(path)
    if not os.path.isabs(target):
        return None
    target = os.path.realpath(target)
    for name in GROK_USER:
        owned = os.path.join(home, name)
        if target == owned or target.startswith(owned + os.sep):
            return (f"{owned} is Grok Build's user configuration (it could switch hooks, trust or rules off). "
                    f"Do not touch it.")
    return None


def judge(claude):
    """guard.py's verdict on one rewritten event: its JSON output, or '' when it allows the call."""
    try:
        module = load_guard()
    except Exception:                                    # the kit changed or is missing: run guard.py as it is
        proc = subprocess.run([sys.executable, "-B", os.path.join(HOOKS, "guard.py")], input=json.dumps(claude),
                              capture_output=True, text=True, cwd=ROOT)
        if proc.returncode != 0 and not proc.stdout.strip():   # guard.py did not run: a hook failure (failClosed)
            raise SystemExit(f"grok_hooks.py: guard.py failed (exit {proc.returncode}): {proc.stderr.strip()[-300:]}")
        return proc.stdout.strip()
    stdin, stdout = sys.stdin, sys.stdout
    sys.stdin, sys.stdout = io.StringIO(json.dumps(claude)), io.StringIO()
    try:
        module.main()
        out = sys.stdout.getvalue()
    except SystemExit:
        out = sys.stdout.getvalue()
    finally:
        sys.stdin, sys.stdout = stdin, stdout
    return out.strip()


# ----------------------------------------------------------------------------- Stop / SubagentStop

def stop(event, args):
    name = event.get("hook_event_name")
    if name == "Stop":
        if event.get("reason") not in (None, "end_turn"):
            return 0                                     # the observe-only Stop at session end: nothing to gate
        waiting = still_running(event)
        if waiting:
            sys.stdout.write(json.dumps({"decision": "block", "reason": (
                "[gauntlet] Не заканчивай ход: ещё работают " + "; ".join(waiting) + ". Дождись каждого "
                "(wait_commands_or_subagents или get_command_or_subagent_output), прочитай отчёт сабагента целиком "
                "(если он обрезан - запроси полный вывод) и прими его по правилам приёмки; затем заканчивай.")},
                ensure_ascii=False))
            return 0
    claude = claude_event(event)
    proc = subprocess.run([sys.executable, "-B", os.path.join(HOOKS, "stop_gate.py")] + list(args),
                          input=json.dumps(claude), capture_output=True, text=True, cwd=ROOT)
    sys.stdout.write(proc.stdout)
    sys.stderr.write(proc.stderr)
    return proc.returncode


def still_running(event):
    found = []
    for task in event.get("backgroundTasks") or []:
        if not isinstance(task, dict) or task.get("status") != "running":
            continue
        if task.get("type") == "subagent":
            found.append(f"сабагент {task.get('agentType') or ''} {task.get('id')} «{task.get('description') or ''}»")
        elif task.get("type") == "shell" and re.search(r"\bgradlew?\b", task.get("command") or ""):
            found.append(f"фоновый прогон Gradle {task.get('id')} «{task.get('command')}»")
    return found


# ----------------------------------------------------------------------------- report form

def report(event):
    if event.get("hook_event_name") != "SubagentStop":
        return 0
    text = event.get("lastAssistantMessage") or event.get("last_assistant_message") or ""
    proj = event.get("workspaceRoot") or event.get("cwd") or ROOT
    has_git_head = False
    try:
        has_git_head = subprocess.run(
            ["git", "-C", proj, "rev-parse", "--verify", "--quiet", "HEAD^{commit}"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
        ).returncode == 0
    except (OSError, subprocess.SubprocessError):
        has_git_head = False
    is_rev = (event.get("subagentType") or event.get("agent_type")) == "reviewer"
    missing = reviewer_gaps(text, repo_path=proj if has_git_head else None) if is_rev else card_gaps(text)
    if not missing:
        return 0
    folder = state_dir()
    counter = os.path.join(folder, "grok-report-" + safe(event.get("subagentId") or "unknown")) if folder else None
    returns = 0
    if counter and os.path.exists(counter):
        try:
            returns = int(open(counter, encoding="utf-8").read().strip() or 0)
        except (OSError, ValueError):
            returns = 0
    if returns >= MAX_RETURNS:
        sys.stdout.write(json.dumps({"systemMessage": (
            f"[gauntlet] Отчёт сабагента {event.get('subagentType')} всё ещё не по форме после {MAX_RETURNS} возвратов "
            f"(нет: {', '.join(missing)}). Координатор не принимает его: пометка «не проверено» и вопрос владельцу.")},
            ensure_ascii=False))
        return 0
    if counter:
        try:
            with open(counter, "w", encoding="utf-8") as f:
                f.write(str(returns + 1))
        except OSError:
            pass
    sys.stdout.write(json.dumps({"decision": "block", "reason": (
        f"[gauntlet] Отчёт не по форме (возврат {returns + 1} из {MAX_RETURNS}): нет " + "; ".join(missing) + ". "
        "Это доработка отчёта, не новый раунд работы: каждое утверждение - с доказательством (команда и вывод, "
        "файл:строка с цитатой или источник нужной версии), непроверенное - в «Не проверено». Верни отчёт целиком.")},
        ensure_ascii=False))
    return 0


def card_gaps(text):
    clipped = bool(CLIPPED.search(text))          # Grok clips the field at 32 768 characters: the tail may be cut
    required = REPORT_SECTIONS[:2] if clipped else REPORT_SECTIONS
    missing = [f"раздела «{s}»" for s in required if s not in text]
    if "## Проверено" in text:
        if not COVERAGE.search(text):
            missing.append("числа покрытия «покрытие: N из M»")
        if not EVIDENCE.search(text):
            missing.append("ни одного утверждения с «доказательство: …»")
    return missing


REVIEWER_DIGEST_RE = re.compile(
    r"\(\s*sha256=([0-9a-f]{16})(?:"
    r"\s+по\s+(?:\S*[/\\])?stop_gate\.py\s+--diff-digest\s+(?P<base1>(?!-)\S+)(?:\s+--since\s+(?P<since1>[0-9a-fA-F]{7,40}))?(?:\s+--list)?"
    r"|,\s*since=(?P<since2>[0-9a-f]{7,40}):\s*(?P<k>[1-9]\d*)\s+изменено"
    r"(?:\s+по\s+(?:\S*[/\\])?stop_gate\.py\s+--diff-digest\s+(?P<base2>(?!-)\S+)(?:\s+--since\s+[0-9a-fA-F]{7,40})?(?:\s+--list)?)?"
    r")\s*\)"
)
UNREAD_MARKER_RE = re.compile(
    r"\b(?:не\s+прочитан[аыо]?|непрочитан\w*|unread)\b\s*[:—-]\s*`?(?:[^\W_]|[._/-])*[^\W_](?:[^\W_]|[._/-])*`?",
    re.I,
)
REVIEWER_PATH_CHARS_RE = re.compile(r"^[^\x00-\x1f<>|*?\"`]+$")
REVIEWER_EXT_RE = re.compile(r"\.[A-Za-z0-9_+-]{1,16}$")
REVIEWER_ROOT_FILES = frozenset({
    "Makefile", "Dockerfile", "Jenkinsfile", "Vagrantfile", "Procfile",
    "Gemfile", "Rakefile", "Justfile", "Tiltfile", "Brewfile",
    "CODEOWNERS", "LICENSE", "NOTICE", "VERSION", "gradlew", "gradlew.bat",
})
REVIEWER_STUB_WORDS = frozenset({
    "да", "нет", "ок", "все", "всё", "проверено", "проверены", "прочитано", "прочитаны", "прочитал",
    "осмотрено", "осмотрены", "осмотрел", "файлы", "диффа", "полностью", "целиком", "внимательно",
    "ничего", "найдено", "пропущено",
    "yes", "no", "ok", "all", "none", "read", "checked", "reviewed", "everything", "nothing",
})


def _split_reviewer_paths(text):
    items, buf, in_tick, esc, ticked = [], [], False, False, False
    for ch in text:
        if esc:
            buf.append(ch)
            esc = False
        elif ch == "\\" and not in_tick:
            esc = True
        elif ch == "`":
            in_tick = not in_tick
            ticked = True
        elif ch in (",", ";") and not in_tick:
            part = "".join(buf).strip()
            if part:
                items.append((part, ticked))
            buf, ticked = [], False
        else:
            buf.append(ch)
    if esc:
        buf.append("\\")
    part = "".join(buf).strip()
    if part:
        items.append((part, ticked))
    return items


def _strip_reviewer_fences(text):
    out, fence = [], None
    for line in text.splitlines():
        m = re.match(r"^[ \t]{0,3}(`{3,}|~{3,})", line)
        if m:
            marker = m.group(1)
            if fence is None:
                fence = (marker[0], len(marker))
                continue
            if marker[0] == fence[0] and len(marker) >= fence[1] and not line[m.end():].strip():
                fence = None
                continue
        if fence is None:
            out.append(line)
    return "\n".join(out)


def _is_valid_reviewer_path(item, was_ticked=False):
    if not item or item.endswith(".") or not REVIEWER_PATH_CHARS_RE.fullmatch(item):
        return False
    if not any(ch.isalnum() for ch in item):
        return False
    tokens = [w.strip(".,:;!()[]{}-—") for w in item.lower().split()]
    if not tokens or any(t in REVIEWER_STUB_WORDS for t in tokens):
        return False
    return bool(was_ticked or "/" in item or REVIEWER_EXT_RE.search(item) or item in REVIEWER_ROOT_FILES)


def looks_like_path_list(after_dash, min_items=1):
    cleaned = after_dash.strip()
    if not cleaned or re.match(r"^(?:`+\s*)?(?:не\s+прочитан|непрочитан|unread|нет\b|все\b|всё\b|none\b)", cleaned, re.I):
        return False
    cleaned = re.split(
        r"[;,]\s*(?:фичи\b|политика\s+архитектуры\b|сверка\s+источников\b)",
        cleaned,
        maxsplit=1,
        flags=re.I,
    )[0]
    raw_items = _split_reviewer_paths(cleaned)
    if len(raw_items) < min_items:
        return False
    valid = set()
    for item, was_ticked in raw_items:
        if not _is_valid_reviewer_path(item, was_ticked):
            return False
        valid.add(item)
    return len(valid) >= min_items


def _resolve_repo_base_ref(repo_path, explicit_base):
    if explicit_base:
        return explicit_base
    cfg_base = ""
    props = os.path.join(repo_path, "gauntlet", "config", "gauntlet.properties")
    if os.path.isfile(props):
        try:
            with open(props, encoding="utf-8", errors="replace") as f:
                for ln in f:
                    s = ln.strip()
                    if s and not s.startswith("#") and s.startswith("baseRef"):
                        k, sep, v = s.partition("=")
                        if sep and k.strip() == "baseRef" and v.strip():
                            cfg_base = v.strip()
                            break
        except OSError:
            pass
    base = cfg_base or "origin/main"
    if base == "origin/main":
        chk = subprocess.run(
            ["git", "-C", repo_path, "rev-parse", "--verify", "--quiet", "origin/main^{commit}"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
        )
        if chk.returncode != 0:
            for alt in ("main", "master"):
                ca = subprocess.run(
                    ["git", "-C", repo_path, "rev-parse", "--verify", "--quiet", f"{alt}^{{commit}}"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
                )
                if ca.returncode == 0:
                    return alt
    return base


def _verify_reviewer_digest_in_repo(repo_path, m_total, sha_hex, base_ref, since_rev, k_str):
    stop_gate_py = os.path.join(repo_path, "gauntlet", "hooks", "stop_gate.py")
    if not os.path.isfile(stop_gate_py):
        return ["наличия stop_gate.py для git-сверки sha256 в «Осмотрено»"]
    errs = []
    if since_rev:
        rc_anc = subprocess.run(
            ["git", "-C", repo_path, "merge-base", "--is-ancestor", since_rev, "HEAD"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
        ).returncode
        if rc_anc != 0:
            errs.append(f"корректного предка HEAD (since={since_rev} не является предком HEAD)")
            return errs
    effective_base = _resolve_repo_base_ref(repo_path, base_ref)
    cmd = [sys.executable, "-I", "-B", stop_gate_py, "--diff-digest", effective_base]
    if since_rev:
        cmd.extend(["--since", since_rev])
    r = subprocess.run(cmd, cwd=repo_path, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30)
    if r.returncode != 0:
        errs.append(
            f"успешного выполнения stop_gate.py --diff-digest {effective_base}"
            + (f" --since {since_rev}" if since_rev else "")
            + f" (код {r.returncode})"
        )
        return errs
    first = r.stdout.strip().splitlines()[0] if r.stdout.strip() else ""
    mm = re.search(r"\bM=(\d+)\s+sha256=([0-9a-f]{16})\b", first)
    if not mm:
        errs.append(f"разбираемого вывода stop_gate.py --diff-digest {effective_base}")
        return errs
    real_m, real_sha = int(mm.group(1)), mm.group(2)
    if real_m != m_total or real_sha != sha_hex:
        errs.append(f"совпадения M={m_total}/sha256={sha_hex} с фактом M={real_m}/sha256={real_sha}")
    if since_rev and k_str is not None:
        mk = re.search(r"\bchanged_since=(\d+)\b", first)
        if not mk or int(mk.group(1)) != int(k_str):
            errs.append(f"совпадения K={k_str} с changed_since={mk.group(1) if mk else '?'}")
    return errs


def reviewer_gaps(text, repo_path=None):
    text = _strip_reviewer_fences(text)
    missing = []
    verdict_all = list(re.finditer(r"^VERDICT:[ \t]*(.*)$", text, re.M))
    verdict_m = re.search(r"^VERDICT: (APPROVED|CHANGES REQUESTED)[ \t]*$", text, re.M)
    if len(verdict_all) > 1:
        missing.append("ровно одной строки «VERDICT: …» вне блоков кода")
    elif not verdict_m:
        missing.append("строки «VERDICT: APPROVED | CHANGES REQUESTED»")
    inspected_all = list(re.finditer(r"^Осмотрено:[ \t]*(.*)$", text, re.M))
    if len(inspected_all) > 1:
        missing.append("ровно одной строки «Осмотрено: …» вне блоков кода")
    inspected_m = inspected_all[0] if len(inspected_all) == 1 else None
    line_body = inspected_m.group(1) if inspected_m else ""
    counts_m = re.search(r"файлы\s+диффа\s+(\d+)\s+из\s+(\d+)\b(.*)$", line_body, re.I) if inspected_m else None
    feat_m = re.search(r"фичи\s+(\d+)\s+из\s+(\d+)\b", line_body, re.I) if inspected_m else None
    if feat_m and int(feat_m.group(1)) < int(feat_m.group(2)) and verdict_m and verdict_m.group(1) == "APPROVED":
        missing.append(f"запрета APPROVED при неполном осмотре фич ({feat_m.group(1)} из {feat_m.group(2)})")
    if not counts_m:
        missing.append("строки «Осмотрено: файлы диффа N из M — <path>, …»")
    else:
        n_read, m_total, tail = int(counts_m.group(1)), int(counts_m.group(2)), counts_m.group(3).strip()
        digest_m = REVIEWER_DIGEST_RE.search(tail)
        k_val = digest_m.group("k") if digest_m else None
        has_digest = bool(digest_m and (k_val is None or int(k_val) <= m_total))
        has_any_sha = "sha256=" in tail
        dash_m = re.search(r"—\s*(.+)$", tail)
        has_paths = bool(dash_m and looks_like_path_list(dash_m.group(1), min_items=max(1, n_read)))
        if n_read > m_total:
            missing.append(f"корректного числа файлов в «Осмотрено» (N={n_read} > M={m_total})")
        elif n_read < m_total:
            if verdict_m and verdict_m.group(1) == "APPROVED":
                missing.append(f"запрета APPROVED при неполном осмотре ({n_read} из {m_total})")
            if not UNREAD_MARKER_RE.search(tail):
                missing.append("перечня непрочитанных путей «не прочитаны: <path>, …» при N < M")
        elif m_total > 15:
            if has_any_sha and not has_digest:
                missing.append("корректной компактной формы «(sha256=<16 hex> по stop_gate.py --diff-digest <base>)» или "
                               "«(sha256=<16 hex>, since=<rev>: K изменено)»")
            elif not (has_digest or has_paths):
                missing.append("компактного sha256 по stop_gate.py --diff-digest (или since=<rev>: K изменено во 2-м раунде) "
                               "или перечня всех N путей после «—»")
            elif has_digest and repo_path:
                base_ref = (digest_m.group("base1") or digest_m.group("base2") or "").rstrip(")")
                since_rev = (digest_m.group("since1") or digest_m.group("since2") or "").lower()
                missing.extend(_verify_reviewer_digest_in_repo(repo_path, m_total, digest_m.group(1), base_ref, since_rev, k_val))
        elif m_total > 0 and not has_paths:
            missing.append("перечня осмотренных файлов после «—» при M <= 15")
    if not re.search(r"^Residual risks:", text, re.M) and not CLIPPED.search(text):
        missing.append("строки «Residual risks: …»")
    return missing


if __name__ == "__main__":
    sys.exit(main())
