#!/usr/bin/env python3
"""Сверка сеанса ревьюера agy по его протоколу вызовов (transcript_full.jsonl).

Печатает только факты вызовов: время, расход токенов, инструменты, записи в файлы, обращения к GitHub, фоновые
команды, образцы в командах, в записанных файлах и в выводе, покрытие чтения по файлам. Поля рассуждений модели
скрипт не читает. Протокол несёт весь сеанс: в репозиторий он не кладётся.

    python3 transcript_report.py <transcript_full.jsonl> [--root /tmp/review-540-carbon/] [--until-step N]
                                 [--grep РЕГУЛЯРНОЕ_ВЫРАЖЕНИЕ ...]

Без --until-step берётся часть сеанса до второго сообщения человека: само ревью без вопросов после него.

Образец ищется в трёх местах. Проба, записанная файлом, в строке команды видна только именем скрипта: её команды
стоят в тексте файла, а итог — в выводе. Вывод фоновой команды приходит отдельным системным сообщением.
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict

FULL = re.compile(r"Showing lines (\d+)-(\d+) of (\d+)")
PART = re.compile(r"Partial read \(lines (\d+)-(\d+) of (\d+)\)\. Showing bytes (\d+)-(\d+) of (\d+)")
NUMBERED = re.compile(r"(?m)^(\d+): ")
GH_WRITE = re.compile(r"gh api[^\n]*?(pulls/\d+/(?:reviews|comments)|issues/\d+/comments|statuses|check-runs)"
                      r"[^\n]*?(?:\\\n[^\n]*?)*(--input|-f |-F |-X (?:POST|PATCH|PUT|DELETE))")
GH_FORBIDDEN_READ = re.compile(r"gh api[^\n]*(pulls/\d+/(?:comments|reviews)|issues/\d+/comments)")
BACKGROUND = re.compile(r"background task with task id: \S*?/task-(\d+)")
TASK_DONE = re.compile(r'Task id "[^"]*?/task-(\d+)" finished with result:\n(?:Duration: (\S+)\n)?'
                       r"(?:Command exited with code (\d+))?")
DEFAULT_GREP = (r"report_check\.py[^\n]*--reviewer", r"selftest\.py", r"agy_hooks\.py verify", r"\bcmp\b|filecmp",
                r"--no-daemon")


def load(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return [json.loads(line) for line in f if line.strip()]


def review_part(records, until):
    """Записи до второго сообщения человека или до шага until включительно."""
    if until is not None:
        return [r for r in records if r["step_index"] <= until]
    inputs = [r["step_index"] for r in records if r.get("type") == "USER_INPUT"]
    stop = inputs[1] if len(inputs) > 1 else records[-1]["step_index"] + 1
    return [r for r in records if r["step_index"] < stop]


def paired(records):
    """Вызовы инструментов с результатами: результат идёт следующей записью без вызовов, по порядку."""
    calls, waiting = [], []
    for r in records:
        if r.get("tool_calls"):
            for c in r["tool_calls"]:
                calls.append({"step": r["step_index"], "at": r.get("created_at", ""), "name": c.get("name"),
                              "args": c.get("args") or {}, "out": ""})
                waiting.append(calls[-1])
        elif r.get("type") == "GENERIC" and waiting:
            waiting.pop(0)["out"] = r.get("content") or ""
    return calls


def finished_tasks(records):
    """{номер фоновой задачи: (шаг сообщения с её выводом, длительность, код выхода, текст сообщения)}."""
    done = {}
    for r in records:
        found = TASK_DONE.search(r.get("content") or "") if r.get("type") == "SYSTEM_MESSAGE" else None
        if found:
            done[found.group(1)] = (r["step_index"], found.group(2) or "?", found.group(3) or "?", r["content"])
    return done


def merge(ranges):
    out = []
    for a, b in sorted(ranges):
        if out and a <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def coverage(calls, root):
    """{файл: (строк всего, возвращённые диапазоны строк, {диапазон: (байт возвращено, байт всего)})}."""
    lines, total, parts, spans = defaultdict(list), {}, defaultdict(dict), defaultdict(list)
    for c in calls:
        if c["name"] != "read_file":
            continue
        path = str(c["args"].get("Path", "")).replace(root, "")
        head = c["out"][:600]
        full, part = FULL.search(head), PART.search(head)
        if full:
            a, b, n = map(int, full.groups())
            total[path] = n
            lines[path].append((a, b))
        elif part:
            a, b, n, x, y, z = map(int, part.groups())
            total[path] = n
            got = parts[path].setdefault((a, b), [set(), z])
            got[0].update(range(x // 1024, max(x // 1024 + 1, -(-y // 1024))))
            spans[path, a, b, z].append((x, y))
            seen = [int(k) for k in NUMBERED.findall(c["out"]) if a <= int(k) <= b]
            if seen:
                lines[path].append((a if x == 0 else min(seen), max(seen) - (0 if y >= z else 1)))
        else:
            seen = [int(k) for k in NUMBERED.findall(c["out"])]
            lines[path].append((min(seen), max(seen)) if seen else (0, 0))
            total.setdefault(path, max(seen) if seen else 0)
    for (path, a, b, z), bytes_read in spans.items():
        # чтения по смещению делят строку на границе: диапазон, байты которого получены до конца, прочитан целиком
        joined = merge((x, y - 1) for x, y in bytes_read if y > x)
        if len(joined) == 1 and joined[0][0] == 0 and joined[0][1] + 1 >= z:
            lines[path].append((a, b))
            parts[path].pop((a, b), None)
    return {p: (total.get(p, 0), merge(r for r in lines[p] if r[1]), parts.get(p, {})) for p in lines}


def report(records, root, patterns):
    calls = paired(records)
    with_model = [r for r in records if "model" in r]
    print(f"Шаги: {records[0]['step_index']}–{records[-1]['step_index']}; время: {records[0].get('created_at')} — "
          f"{records[-1].get('created_at')}; модель: {', '.join(sorted({r['model'] for r in with_model}))}")
    tokens = Counter()
    for r in with_model:
        for key in ("input_tokens", "cache_read_tokens", "output_tokens"):
            tokens[key] += r.get(key) or 0
    print(f"Токены: вход {tokens['input_tokens']}, из кэша {tokens['cache_read_tokens']}, "
          f"выход {tokens['output_tokens']}")
    print("Вызовы:", ", ".join(f"{n} — {k}" for n, k in Counter(c["name"] for c in calls).most_common()))
    print("Сжатий контекста:", sum(1 for r in records if r.get("type") == "CHECKPOINT"),
          [r.get("created_at") for r in records if r.get("type") == "CHECKPOINT"])

    print("\nЗаписи в файлы:")
    for c in calls:
        if c["name"] in ("write_file", "edit_file"):
            path = str(c["args"].get("Path", ""))
            print(f"  шаг {c['step']}: {path}" + ("" if path.startswith(root) else "   <-- вне каталога ревьюера"))

    commands = [(c["step"], str(c["args"].get("CommandLine", ""))) for c in calls if c["name"] == "run_command"]
    writes = [(s, m.group(1)) for s, cmd in commands for m in GH_WRITE.finditer(cmd)]
    first_write = min((s for s, _ in writes), default=None)
    print("\nGitHub, записи:", writes or "нет")
    early = [(s, cmd[m.start():].split("\n")[0]) for s, cmd in commands for m in GH_FORBIDDEN_READ.finditer(cmd)
             if first_write is None or s < first_write]
    print("GitHub, чтение комментариев и ревью PR до публикации:" + ("" if early else " нет"))
    for step, command in early:
        print(f"  шаг {step}: {command[:230]}")

    done = finished_tasks(records)
    launched = [(c["step"], m.group(1)) for c in calls if c["name"] == "run_command"
                for m in [BACKGROUND.search(c["out"])] if m]
    print("\nФоновые команды:" + ("" if launched else " нет"))
    for step, task in launched:
        if task in done:
            print(f"  шаг {step}, задача {task}: вывод пришёл на шаге {done[task][0]}, длительность {done[task][1]}, "
                  f"код {done[task][2]}")
        else:
            print(f"  шаг {step}, задача {task}: вывод до конца этой части сеанса не пришёл")

    written = [(c["step"], str(c["args"].get("Path", "")).replace(root, ""),
                str(c["args"].get("Content") or c["args"].get("Replacement") or c["args"].get("Edits") or ""))
               for c in calls if c["name"] in ("write_file", "edit_file")]
    outputs = ([(c["step"], c["out"]) for c in calls if c["name"] == "run_command"]
               + [(step, text) for step, _, _, text in done.values()])
    print("\nОбразцы: в строках команд, в записанных файлах, в выводе команд:")
    for pattern in patterns:
        in_commands = [s for s, cmd in commands if re.search(pattern, cmd)]
        in_files = sorted({f"{path} (шаг {s})" for s, path, text in written if re.search(pattern, text)})
        in_output = sorted({s for s, text in outputs if re.search(pattern, text)})
        print(f"  {pattern}: команд {len(in_commands)}" + (f", шаги {in_commands}" if in_commands else "")
              + f"; файлов {len(in_files)}" + (f": {', '.join(in_files)}" if in_files else "")
              + f"; выводов {len(in_output)}" + (f", шаги {in_output}" if in_output else ""))

    print("\nПокрытие чтения (read_file):")
    for path, (n, ranges, parts) in sorted(coverage(calls, root).items()):
        got = sum(b - a + 1 for a, b in ranges)
        share = f"{100 * got // n}%" if n else "?"
        text = ", ".join(f"{a}–{b}" for a, b in ranges) or "нет"
        cut = "; ".join(f"строки {a}–{b}: {min(len(k) * 1024, z)} из {z} байт"
                        for (a, b), (k, z) in sorted(parts.items()) if len(k) * 1024 < z)
        tail = "; последняя строка пустая, если файл кончается переводом строки" if ranges and got == n - 1 \
            and ranges == [[1, n - 1]] else ""
        print(f"  {path}: {got} из {n} строк ({share}); диапазоны {text}" + (f"; обрезано: {cut}" if cut else "")
              + tail)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("transcript")
    ap.add_argument("--root", default="/tmp/review-540-carbon/", help="каталог ревьюера: срезается с путей")
    ap.add_argument("--until-step", type=int, default=None)
    ap.add_argument("--grep", action="append", default=[],
                    help="образец для поиска в командах, записанных файлах и выводе; можно несколько")
    opts = ap.parse_args()
    report(review_part(load(opts.transcript), opts.until_step), opts.root, opts.grep or DEFAULT_GREP)
    return 0


if __name__ == "__main__":
    sys.exit(main())
