#!/usr/bin/env python3
"""Metrics of one bench run: time by phase, tokens by role, CI and review rounds.

Three parts. `sessions` and `github` print JSON, `report` prints Markdown.

  sessions - inside the VM, as the user whose Claude Code sessions it reads, the script on stdin:
      limactl shell --workdir / agy-gauntlet sudo -u agy-coord -H python3 - sessions gauntlet-bench-a2 \
          < bench-metrics.py > a2-coord.json
      limactl shell --workdir / agy-gauntlet sudo -u agy-exec -H python3 - sessions gauntlet-bench-a2 \
          < bench-metrics.py > a2-exec.json
    or for one log directory: python3 bench-metrics.py sessions --dir=<~/.claude/projects/<dir>>
    It reads the logs session-digest.py reads and keeps timestamps, durations, counts, models, branch names, tool
    kinds and token counts. No message text, command text, file contents or tool output leave the VM.
  github - where `gh` is logged in: python3 bench-metrics.py github dmitriydubov/gauntlet-bench-a2 > a2-github.json
  report - python3 bench-metrics.py report a2-github.json [a2-coord.json a2-exec.json] [manual.json] > a2-metrics.md
    manual.json - what agy does not log, from the journal: {"kind": "manual", "rows": [{"role": ..., ...}, ...]}.

Phases of a session. A turn starts with a prompt - an owner message, a background notification, a message of
another session, a continued context - and ends with the last event before the next prompt. Active time is the
sum of the turns; the gap before a prompt is waiting, by what ended it: the owner, a background run or a subagent
(the notification), something else. Tool calls inside turns are timed from the call to its result, a background one
to its notification: gates (`gradlew` gauntlet tasks, `stop_gate.py --run-logged`), other Gradle, waiting in the
foreground (`sleep`, polling a background task, any other command that holds the turn for 5 minutes or more),
subagents by type (from the subagent's own log).
"""
import glob
import json
import os
import re
import subprocess
import sys
from datetime import datetime

GATE_TASKS = {"gauntlet", "gauntletFast", "mutationGate", "gherkinMutation"}
SKIP_PROMPT = ("<command-name>", "<local-command", "Caveat:", "[Request interrupted", "<system-reminder>")
RELEASE_MARK = "is still running (release"
REFUSAL_HINTS = ("hook", "guard", "[gauntlet")
WAIT_TOOLS = {"BashOutput", "TaskOutput", "Monitor"}
AGENT_TOOLS = {"Agent", "Task"}
RED = {"failure", "timed_out"}
LONG_CALL_S = 300           # a foreground command that is no gate and no Gradle and runs this long: a wait


# ---------------------------------------------------------------- sessions

def parse_ts(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else None


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text")


def prompt_cause(text):
    """What a user text that starts a turn is, or None when it starts none."""
    head = text.lstrip()
    if not head or head.startswith(SKIP_PROMPT):
        return None
    if head.startswith("<task-notification>"):
        return "notification"
    if head.startswith("This session is being continued"):
        return "continuation"
    if head.startswith("<agent-message") or "Another Claude session sent a message" in head[:200]:
        return "peer"
    return "owner"


def gate_kind(command):
    """('gate', task) for a gate run, ('gradle', '') for other Gradle, ('wait', '') for a sleep, else None."""
    logged = re.search(r"--run-logged\s+([A-Za-z]+)", command)
    if logged:
        return "gate", logged.group(1)
    called = re.search(r"gradlew\b([^;&|\n]*)", command)
    if called:
        tasks = [w for w in called.group(1).split() if not w.startswith("-") and "=" not in w]
        gates = [t.split(":")[-1] for t in tasks if t.split(":")[-1] in GATE_TASKS]
        return ("gate", "+".join(gates)) if gates else ("gradle", "")
    if re.search(r"(^|[;&|(\s])sleep\s+\d", command):
        return "wait", ""
    return None


def tool_kind(name, tool_input):
    if name == "Bash":
        found = gate_kind(str(tool_input.get("command", "")))
        return found if found else ("bash", "")
    if name in AGENT_TOOLS:
        return "subagent", str(tool_input.get("subagent_type") or "general-purpose")
    if name in WAIT_TOOLS:
        return "wait", ""
    return "tool", ""


def add_usage(acc, model, usage):
    row = acc.setdefault(model or "unknown", {"in": 0, "out": 0, "cache_read": 0, "cache_write": 0})
    row["in"] += int(usage.get("input_tokens") or 0)
    row["out"] += int(usage.get("output_tokens") or 0)
    row["cache_read"] += int(usage.get("cache_read_input_tokens") or 0)
    row["cache_write"] += int(usage.get("cache_creation_input_tokens") or 0)


def read_log(path):
    """Entries of one JSONL log that parse; a broken line is skipped."""
    entries = []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            try:
                entry = json.loads(raw)
            except ValueError:
                continue
            if isinstance(entry, dict):
                entries.append((entry, raw))
    return entries


def tokens_of(entries):
    usage_by_request, model_by_request, models = {}, {}, set()
    cost, seen_cost = 0.0, set()
    for entry, _ in entries:
        if entry.get("type") == "cost-state" and entry.get("startTime") not in seen_cost:
            seen_cost.add(entry.get("startTime"))
            cost += float(entry.get("totalCostUSD") or 0)
        message = entry.get("message") if isinstance(entry.get("message"), dict) else {}
        if entry.get("type") != "assistant":
            continue
        if message.get("model"):
            models.add(message["model"])
        key = entry.get("requestId") or entry.get("uuid")
        usage_by_request[key] = message.get("usage") or {}       # one request writes one entry per block
        model_by_request[key] = message.get("model")
    tokens = {}
    for key, usage in usage_by_request.items():
        add_usage(tokens, model_by_request.get(key), usage)
    return sorted(models), tokens, round(cost, 4) if seen_cost else None


def activity(entry):
    """True for what the agent or the owner did: a message, a tool call or result, the end of a turn. The log also
    keeps bookkeeping rows (mode, queue, route, reminders) that are written when the next prompt comes in: counted as
    activity they would stretch a turn over the wait that follows it."""
    kind = entry.get("type")
    return bool(entry.get("timestamp")) and (kind in ("assistant", "user") or kind == "system"
                                             and entry.get("subtype") == "stop_hook_summary")


def session_metrics(path):
    entries = read_log(path)
    stamps = [e.get("timestamp") for e, _ in entries if activity(e)]
    models, tokens, cost = tokens_of(entries)
    turns, calls, branches, stop_hooks = [], {}, set(), []
    counts = {"owner": 0, "notification": 0, "peer": 0, "continuation": 0, "refusals": 0, "releases": 0,
              "stop_blocks": 0}
    last_ts = None
    for entry, raw in entries:
        ts = entry.get("timestamp")
        if entry.get("gitBranch") and entry.get("gitBranch") != "HEAD":
            branches.add(entry["gitBranch"])
        if entry.get("type") in ("system", "attachment") and RELEASE_MARK in raw:
            counts["releases"] += 1                         # the hook's message, not an agent quoting it
        if entry.get("subtype") == "stop_hook_summary":
            # the Stop hook runs when the agent ends its turn; the gate's hook may run Gradle there
            blocked = "[gauntlet]" in json.dumps(entry.get("hookErrors") or [])
            counts["stop_blocks"] += int(blocked)
            if last_ts and ts:
                stop_hooks.append({"start": last_ts, "end": ts, "blocked": blocked})
        message = entry.get("message") if isinstance(entry.get("message"), dict) else {}
        content = message.get("content")
        cause = None
        hook_row = entry.get("rowSource") == "hook" or entry.get("hookText")
        if entry.get("type") == "user" and not entry.get("isMeta") and not hook_row:
            blocks = content if isinstance(content, list) else []
            results = [b for b in blocks if isinstance(b, dict) and b.get("type") == "tool_result"]
            for block in results:
                call = calls.get(block.get("tool_use_id"))
                if call and call["end"] is None:
                    call["end"] = ts
                body = block.get("content")
                body = body if isinstance(body, str) else text_of(body)
                if block.get("is_error") and any(h in (body or "")[:400].lower() for h in REFUSAL_HINTS):
                    counts["refusals"] += 1
                if call and "running in background" in (body or "")[:300]:
                    call["background"] = True
                    call["end"] = None                          # its end comes with the notification
            if not results:
                cause = prompt_cause(text_of(content))
                text = text_of(content)
                done = re.search(r"<tool-use-id>([^<]+)</tool-use-id>", text)
                if cause == "notification" and done and done.group(1) in calls:
                    calls[done.group(1)]["end"] = ts
        elif entry.get("type") == "attachment":
            # A message that came in while the agent worked waits in a queue and is handed over inside the same turn:
            # counted, never the start of a turn. Its timestamp is when it came in - for a background run or a
            # subagent, when that ended - and the log writes it later, out of order.
            att = entry.get("attachment") or {}
            if att.get("type") == "queued_command" and not att.get("isMeta"):
                text = str(att.get("prompt", ""))
                queued = prompt_cause(text)
                if queued:
                    counts[queued] += 1
                done = re.search(r"<tool-use-id>([^<]+)</tool-use-id>", text)
                if queued == "notification" and done and done.group(1) in calls:
                    calls[done.group(1)]["end"] = ts
        elif entry.get("type") == "assistant" and isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    tool_input = block.get("input") if isinstance(block.get("input"), dict) else {}
                    kind, detail = tool_kind(block.get("name"), tool_input)
                    calls[block.get("id")] = {"start": ts, "end": None, "kind": kind, "detail": detail,
                                              "background": bool(tool_input.get("run_in_background"))}
        if cause:
            counts[cause] += 1
            if turns:
                turns[-1]["end"] = last_ts
            turns.append({"start": ts, "end": None, "cause": cause, "gap_from": last_ts})
        if activity(entry) or cause:
            last_ts = ts
    if turns:
        turns[-1]["end"] = last_ts
    tools = [c for c in calls.values() if c["kind"] != "tool" and c["end"]]
    open_calls = sum(1 for c in calls.values() if c["kind"] != "tool" and not c["end"])
    return {"id": os.path.basename(path)[:-6], "first": stamps[0] if stamps else None,
            "last": stamps[-1] if stamps else None, "models": models, "branches": sorted(branches),
            "tokens": tokens, "cost_usd": cost, "turns": turns, "tools": tools, "open_calls": open_calls,
            "stop_hooks": stop_hooks, "counts": counts}


def subagent_metrics(path):
    meta_path = path[:-6] + ".meta.json"
    meta = {}
    if os.path.isfile(meta_path):
        try:
            meta = json.load(open(meta_path, encoding="utf-8"))
        except ValueError:
            meta = {}
    entries = read_log(path)
    stamps = [e.get("timestamp") for e, _ in entries if e.get("timestamp")]
    models, tokens, cost = tokens_of(entries)
    return {"id": os.path.basename(path)[:-6], "session": os.path.basename(os.path.dirname(os.path.dirname(path))),
            "type": str(meta.get("agentType") or "unknown"), "tool_use_id": meta.get("toolUseId"),
            "first": stamps[0] if stamps else None, "last": stamps[-1] if stamps else None,
            "models": models, "tokens": tokens, "cost_usd": cost}


def sanitized(path):
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def collect_sessions(argv):
    if len(argv) != 1:
        sys.exit("usage: sessions <repo> | sessions --dir=<project log dir>")
    if argv[0].startswith("--dir="):
        dirs = [argv[0][len("--dir="):]]
        marker = None
    else:
        marker = sanitized(f"/projects/{argv[0]}/")          # "-projects-<repo>-": the copy name follows it
        root = os.path.expanduser("~/.claude/projects")
        dirs = sorted(d for d in glob.glob(os.path.join(root, "*"))
                      if os.path.isdir(d) and marker in os.path.basename(d) + "-")
    out = {"kind": "claude-sessions", "version": 1, "user": os.path.basename(os.path.expanduser("~")),
           "repo": None if marker is None else argv[0], "dirs": []}
    for directory in dirs:
        name = os.path.basename(directory)
        copy = (name + "-").split(marker, 1)[1].rstrip("-") if marker else name
        out["dirs"].append({
            "copy": copy or "main",
            "sessions": [session_metrics(p) for p in sorted(glob.glob(os.path.join(directory, "*.jsonl")))],
            "subagents": [subagent_metrics(p)
                          for p in sorted(glob.glob(os.path.join(directory, "*", "subagents", "*.jsonl")))],
        })
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    print()


# ---------------------------------------------------------------- github

def gh_pages(path):
    """Every item of a list endpoint, page by page (gh --paginate may stop after the first page)."""
    items, page = [], 1
    while True:
        sep = "&" if "?" in path else "?"
        done = subprocess.run(["gh", "api", f"{path}{sep}per_page=100&page={page}"], capture_output=True, text=True)
        if done.returncode != 0:
            sys.exit(f"gh api {path}: {done.stderr.strip()[:300]}")
        batch = json.loads(done.stdout or "[]")
        if isinstance(batch, dict):                         # check-runs: {"total_count": n, "check_runs": [...]}
            batch = batch.get("check_runs", [])
        items.extend(batch)
        if len(batch) < 100:
            return items
        page += 1


def by_login(items):
    counts = {}
    for item in items:
        login = (item.get("user") or {}).get("login", "?")
        counts[login] = counts.get(login, 0) + 1
    return counts


def collect_github(argv):
    if len(argv) != 1 or "/" not in argv[0]:
        sys.exit("usage: github <owner/repo>")
    repo = argv[0]
    out = {"kind": "github", "version": 1, "repo": repo, "pulls": []}
    for pr in sorted(gh_pages(f"repos/{repo}/pulls?state=all"), key=lambda p: p["number"]):
        number = pr["number"]
        commits = gh_pages(f"repos/{repo}/pulls/{number}/commits")
        runs = []
        for commit in commits:
            for run in gh_pages(f"repos/{repo}/commits/{commit['sha']}/check-runs"):
                runs.append({"sha": commit["sha"][:7], "name": run.get("name"), "conclusion": run.get("conclusion"),
                             "started": run.get("started_at"), "completed": run.get("completed_at")})
        reviews = gh_pages(f"repos/{repo}/pulls/{number}/reviews")
        out["pulls"].append({
            "number": number, "title": pr.get("title"), "head": pr["head"]["ref"], "base": pr["base"]["ref"],
            "created": pr.get("created_at"), "merged": pr.get("merged_at"), "closed": pr.get("closed_at"),
            "commits": len(commits),
            "first_commit": min((c["commit"]["committer"]["date"] for c in commits), default=None),
            "check_runs": runs,
            "reviews": [{"login": (r.get("user") or {}).get("login"), "state": r.get("state"),
                         "submitted": r.get("submitted_at")} for r in reviews],
            "review_comments": by_login(gh_pages(f"repos/{repo}/pulls/{number}/comments")),
            "issue_comments": by_login(gh_pages(f"repos/{repo}/issues/{number}/comments")),
        })
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    print()


# ---------------------------------------------------------------- report

def seconds(start, end):
    a, b = parse_ts(start), parse_ts(end)
    return max((b - a).total_seconds(), 0.0) if a and b else 0.0


def union(intervals):
    """Seconds covered by (start, end) pairs, overlaps counted once."""
    spans = sorted((parse_ts(a), parse_ts(b)) for a, b in intervals if a and b and parse_ts(b) > parse_ts(a))
    total, current = 0.0, None
    for a, b in spans:
        if current and a <= current[1]:
            current = (current[0], max(current[1], b))
            continue
        if current:
            total += (current[1] - current[0]).total_seconds()
        current = (a, b)
    if current:
        total += (current[1] - current[0]).total_seconds()
    return total


def hm(secs):
    minutes = int(round(secs / 60))
    return f"{minutes // 60} ч {minutes % 60:02d} мин" if minutes >= 60 else f"{minutes} мин"


def kilo(n):
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f} млн".replace(".", ",")
    return f"{n / 1000:.0f} тыс." if n >= 1000 else str(n)


def out_tokens(tokens):
    return sum(row.get("out", 0) for row in tokens.values())


def merged_turns(turns):
    """Turns with a turn that starts before the one before it ends joined to that one: a message handed over inside
    a turn, whose timestamp is older than the work before it (a log written by a collector before queued messages
    were told apart)."""
    out = []
    for turn in turns:
        if out and parse_ts(turn["start"]) and parse_ts(out[-1]["end"]) and \
                parse_ts(turn["start"]) <= parse_ts(out[-1]["end"]):
            if parse_ts(turn["end"]) and parse_ts(turn["end"]) > parse_ts(out[-1]["end"]):
                out[-1] = dict(out[-1], end=turn["end"])
            continue
        out.append(dict(turn))
    return out


def phases(session, subagents):
    """Seconds by phase of one main session and of its subagents."""
    turns, tools = merged_turns(session["turns"]), session["tools"]
    wait = {"owner": 0.0, "notification": 0.0, "peer": 0.0, "continuation": 0.0}
    for turn in turns:
        if turn.get("gap_from"):
            wait[turn["cause"]] += seconds(turn["gap_from"], turn["start"])
    gates = [(t["start"], t["end"]) for t in tools if t["kind"] == "gate"]
    fg_wait = [(t["start"], t["end"]) for t in tools if t["kind"] == "wait" or t["kind"] == "bash"
               and not t["background"] and seconds(t["start"], t["end"]) >= LONG_CALL_S]
    by_type = {}
    for sub in subagents:
        by_type.setdefault(sub["type"], []).append((sub["first"], sub["last"]))
    return {
        "wall": seconds(session["first"], session["last"]),
        "active": sum(seconds(t["start"], t["end"]) for t in turns),
        "wait_owner": wait["owner"], "wait_background": wait["notification"],
        "wait_other": wait["peer"] + wait["continuation"],
        "gates": union(gates), "gate_runs": len(gates), "fg_wait": union(fg_wait),
        "stop_hook": union([(h["start"], h["end"]) for h in session.get("stop_hooks", [])]),
        "stop_hook_runs": len(session.get("stop_hooks", [])),
        "subagents": {k: (len(v), union(v)) for k, v in sorted(by_type.items())},
    }


def step_of(branches, pulls):
    for pr in pulls:
        if pr["head"] in branches:
            return pr["number"]
    return None


def render_sessions(dump, pulls, lines):
    role = "координатор" if dump.get("user", "").endswith("coord") else "сессия"
    for directory in dump["dirs"]:
        subs = directory["subagents"]
        for session in directory["sessions"]:
            own = [s for s in subs if s["session"] == session["id"]]
            p = phases(session, own)
            number = step_of(session["branches"], pulls)
            sub_out = sum(out_tokens(s["tokens"]) for s in own)
            types = ", ".join(f"{k} ×{n} {hm(v)}" for k, (n, v) in p["subagents"].items()) or "—"
            lines.append(
                f"| {role} `{directory['copy']}` {session['id'][:8]} | {'#' + str(number) if number else '—'} "
                f"| {hm(p['wall'])} | {hm(p['active'])} | {hm(p['wait_owner'])} | {hm(p['wait_background'])} "
                f"| {hm(p['gates'])} ({p['gate_runs']}) | {hm(p['stop_hook'])} ({p['stop_hook_runs']}) "
                f"| {hm(p['fg_wait'])} | {types} "
                f"| {kilo(out_tokens(session['tokens']))} / {kilo(sub_out)} | {session['counts']['refusals']} "
                f"| {session['counts']['stop_blocks']} | {session['counts']['releases']} |")


def role_tokens(dumps):
    """Tokens by role over the run: the coordinator, the step sessions, each subagent type."""
    roles = {}
    for dump in dumps:
        own = "координатор" if dump.get("user", "").endswith("coord") else "сессии шагов"
        for directory in dump["dirs"]:
            pairs = [(own, s["tokens"]) for s in directory["sessions"]]
            pairs += [(f"{own}: {s['type']}", s["tokens"]) for s in directory["subagents"]]
            for role, tokens in pairs:
                row = roles.setdefault(role, {"out": 0, "read": 0, "runs": 0})
                row["runs"] += 1
                for use in tokens.values():
                    row["out"] += use.get("out", 0)
                    row["read"] += use.get("in", 0) + use.get("cache_read", 0) + use.get("cache_write", 0)
    return roles


def render_report(paths):
    docs = [json.load(open(p, encoding="utf-8")) for p in paths]
    github = next((d for d in docs if d.get("kind") == "github"), {"repo": "?", "pulls": []})
    pulls = github["pulls"]
    lines = [f"# Метрики прогона `{github['repo']}`", "", "## PR", "",
             "| PR | Ветка | Первый коммит → открыт | Открыт → мерж | Коммиты | Чеки (красных) | Ревью GitHub | "
             "Комментарии |", "|---|---|---|---|---|---|---|---|"]
    for pr in pulls:
        runs = pr["check_runs"]
        red = sum(1 for r in runs if r["conclusion"] in RED)
        reviews = ", ".join(f"{r['login']} {r['state']}" for r in pr["reviews"]) or "—"
        comments = {**pr["issue_comments"]}
        for login, n in pr["review_comments"].items():
            comments[login] = comments.get(login, 0) + n
        merged = hm(seconds(pr["created"], pr["merged"])) if pr["merged"] else "не смержен"
        lines.append(f"| #{pr['number']} | `{pr['head']}` | {hm(seconds(pr['first_commit'], pr['created']))} "
                     f"| {merged} | {pr['commits']} | {len(runs)} ({red}) | {reviews} "
                     f"| {', '.join(f'{k} {v}' for k, v in comments.items()) or '—'} |")
    dumps = [d for d in docs if d.get("kind") == "claude-sessions"]
    if dumps:
        lines += ["", "## Сессии Claude Code", "",
                  "Активное время — сумма ходов; ожидание — промежутки перед ходом по тому, что его начало. Гейты — "
                  "вызовы гейтов от запуска до результата, фоновые — до уведомления (в скобках — число запусков). "
                  "Stop-хук — от конца хода до ответа хука: в нём гейт набора может сам гонять Gradle (в скобках — "
                  "число срабатываний; в журналах до версии сборщика с этой колонкой — пусто). "
                  "Ожидание на переднем плане — `sleep`, опрос фоновой задачи и другие команды, которые держат ход "
                  "5 мин и дольше. "
                  "Токены — выходные, сессия / сабагенты.", "",
                  "| Сессия | PR | Всего | Активно | Ждёт владельца | Ждёт фон | Гейты | Stop-хук | "
                  "Ожидание на переднем плане | "
                  "Сабагенты | Токены | Отказы guard | Stop держал | Отпуски |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for dump in dumps:
            render_sessions(dump, pulls, lines)
        lines += ["", "## Токены по ролям", "",
                  "Входные — вместе с чтением и записью кэша.", "",
                  "| Роль | Сессий и запусков | Выходные | Входные |", "|---|---|---|---|"]
        for role, row in sorted(role_tokens(dumps).items()):
            lines.append(f"| {role} | {row['runs']} | {kilo(row['out'])} | {kilo(row['read'])} |")
    manual = [d for d in docs if d.get("kind") == "manual"]
    for doc in manual:
        rows = doc.get("rows", [])
        keys = sorted({k for row in rows for k in row})
        lines += ["", "## Вручную (журнал)", "", "| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
        for row in rows:
            lines.append("| " + " | ".join(str(row.get(k, "")) for k in keys) + " |")
    print("\n".join(lines))


def main(argv):
    if not argv or argv[0] not in ("sessions", "github", "report"):
        sys.exit("usage: bench-metrics.py sessions|github|report ...")
    if argv[0] == "sessions":
        collect_sessions(argv[1:])
    elif argv[0] == "github":
        collect_github(argv[1:])
    else:
        render_report(argv[1:])


if __name__ == "__main__":
    main(sys.argv[1:])
