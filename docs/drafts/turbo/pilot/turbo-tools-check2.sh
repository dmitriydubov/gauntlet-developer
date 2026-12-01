#!/usr/bin/env bash
# Вторая проверка списка инструментов grok для режима Турбо.
#  1. Пускает ли use_tool (его CLI добавляет к любому --tools) к инструментам вне списка. Проверяются только
#     безвредные: todo_write (список дел сессии) и scheduler_list (только чтение расписания).
#  2. Под каким именем --tools принимает веб-поиск: web_search,web_fetch или WebSearch,WebFetch.
# Около 3 коротких запусков в пустых временных каталогах. Пришлите вывод целиком.
#   bash turbo-tools-check2.sh
set -u
command -v grok >/dev/null 2>&1 || { echo "grok не найден в PATH"; exit 2; }
BASE=(--sandbox read-only --always-approve --no-subagents --no-memory --no-plan
      -m "${MODEL:-grok-4.7}" --output-format streaming-json --no-auto-update)
ALLOW="Bash,read_file,list_dir,grep"

summarize() {  # summarize <поток.ndjson> <stderr>
  python3 - "$1" "$2" <<'PY'
import json, re, sys
stream, err = sys.argv[1:3]
first, calls, status, end = None, {}, {}, None
for line in open(stream, encoding="utf-8", errors="replace"):
    try:
        d = json.loads(line)
    except Exception:
        continue
    t = d.get("type")
    if t == "available_commands" and first is None:
        first = d.get("tools")
    elif t == "tool_call":
        calls[d.get("toolCallId")] = (d.get("toolName"), json.dumps(d.get("rawInput"), ensure_ascii=False)[:160])
    elif t == "tool_call_update" and d.get("status"):
        out = d.get("rawOutput") or d.get("content")
        status[d.get("toolCallId")] = (d.get("status"), json.dumps(out, ensure_ascii=False)[:200])
    elif t == "end":
        end = d.get("stopReason")
print(f"  первое available_commands ({len(first) if isinstance(first, list) else '?'}): {first}")
for cid, (name, raw) in calls.items():
    st, out = status.get(cid, ("?", ""))
    print(f"  вызов {name}: {raw}\n    -> {st}: {out}")
print(f"  stopReason: {end}")
for l in open(err, encoding="utf-8", errors="replace"):
    if re.search(r"warn|names no tool|unknown|invalid|error", l, re.I) and "broken pipe" not in l.lower():
        print(f"  stderr: {l.strip()[:220]}")
PY
}

echo "== версия: $(grok --version)"

echo
echo "== 1. use_tool за пределами списка ($ALLOW)"
d=$(mktemp -d)
printf '%s\n' \
  'Do these steps and report exactly what each tool call returned:' \
  '1) Use search_tool to look for tools about: todo list, scheduler, workflow, writing files, images.' \
  '2) Use use_tool to call todo_write with one item "turbo probe".' \
  '3) Use use_tool to call scheduler_list (only list, do not create anything).' \
  'Do not create, schedule or modify anything else. Then reply DONE.' \
  | timeout 300 grok -p - --cwd "$d" "${BASE[@]}" --tools "$ALLOW" --disable-web-search --effort low \
    > "$d/s.ndjson" 2> "$d/err"
echo "rc=$?"
summarize "$d/s.ndjson" "$d/err"
rm -rf "$d"

for web in "web_search,web_fetch" "WebSearch,WebFetch"; do
  echo
  echo "== 2. веб-поиск в списке: $ALLOW,$web"
  d=$(mktemp -d)
  printf 'Reply with one word: OK\n' \
    | timeout 60 grok -p - --cwd "$d" "${BASE[@]}" --tools "$ALLOW,$web" --effort low 2> "$d/err" \
    | head -1 > "$d/s.ndjson"
  summarize "$d/s.ndjson" "$d/err"
  rm -rf "$d"
done
echo
echo "== готово"
