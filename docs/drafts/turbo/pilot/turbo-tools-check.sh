#!/usr/bin/env bash
# Какое имя инструмента оболочки принимает `grok --tools` и сужает ли список набор инструментов на деле.
# Каждый запуск обрывается после первого события потока (available_commands): модель почти не успевает ответить.
# Около 11 очень коротких запусков в пустых временных каталогах. Пришлите вывод целиком.
#   bash turbo-tools-check.sh
set -u
command -v grok >/dev/null 2>&1 || { echo "grok не найден в PATH"; exit 2; }
FLAGS=(--sandbox read-only --always-approve --no-subagents --no-memory --no-plan --disable-web-search
       -m "${MODEL:-grok-4.7}" --effort low --output-format streaming-json --no-auto-update)

try() {  # try <подпись> <аргументы grok…>
  local label=$1 d
  shift
  d=$(mktemp -d)
  printf 'Reply with one word: OK\n' \
    | timeout 60 grok -p - --cwd "$d" "${FLAGS[@]}" "$@" 2> "$d/err" | head -1 > "$d/first"
  python3 - "$label" "$d/first" "$d/err" <<'PY'
import json, sys
label, first, err = sys.argv[1:4]
try:
    tools = json.loads(open(first, encoding="utf-8").read() or "{}").get("tools")
except Exception as e:
    tools = f"<нет JSON: {e.__class__.__name__}>"
import re
# только предупреждения и ошибки CLI; обрыв потока после первого события (broken pipe) — не ошибка
warn = [l.strip() for l in open(err, encoding="utf-8", errors="replace")
        if re.search(r"warn|names no tool|unknown|invalid|error", l, re.I) and "broken pipe" not in l.lower()]
count = len(tools) if isinstance(tools, list) else "?"
print(f"{label:34s} {count} инстр.: {tools}")
for w in warn[:2]:
    print(f"{'':34s} stderr: {w[:160]}")
PY
  rm -rf "$d"
}

echo "== версия: $(grok --version)"
try "только read_file,list_dir,grep" --tools read_file,list_dir,grep
for shell in bash shell terminal run_command run_terminal execute command Bash; do
  try "$shell + read_file,list_dir,grep" --tools "$shell,read_file,list_dir,grep"
done
try "запрет лишних (--disallowed-tools)" --disallowed-tools \
  write,search_replace,workflow,monitor,todo_write,scheduler_create,scheduler_delete,scheduler_list,use_tool,search_tool,ask_user_question,send_feedback,image_gen,image_edit,image_to_video,reference_to_video,enter_plan_mode,exit_plan_mode,kill_command_or_subagent
echo "== готово"
