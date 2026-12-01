#!/usr/bin/env bash
# Пилот режима Турбо: шесть вопросов к Grok Build CLI до написания turbo.py.
# Работает только с одноразовым репозиторием в ~/turbo-pilot-<время>. В xAI уходят только служебные строки пилота
# и имена верхних каталогов ~/.gradle/caches. Около 10 коротких вызовов Grok.
# Итог - pilot.log в каталоге пилота: пришлите его целиком.
#   bash turbo-pilot.sh                 # модель grok-4.7
#   MODEL=<другая модель> bash turbo-pilot.sh
set -u
command -v grok >/dev/null 2>&1 || { echo "grok не найден в PATH"; exit 2; }
command -v python3 >/dev/null 2>&1 || { echo "нужен python3"; exit 2; }
command -v git >/dev/null 2>&1 || { echo "нужен git"; exit 2; }

ROOT="$HOME/turbo-pilot-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$ROOT" && cd "$ROOT" || exit 2
exec > >(tee -a "$ROOT/pilot.log") 2>&1

MODEL=${MODEL:-grok-4.7}
BASE=(--sandbox read-only --always-approve --no-subagents -m "$MODEL" --output-format json --no-auto-update)
NONCE=$(python3 -c 'import secrets; print(secrets.token_hex(8))')

# field <файл.json> <ключ | keys | usage>: значение ключа верхнего уровня JSON-итога CLI
field() {
  python3 - "$1" "$2" <<'PY'
import json, sys
try:
    with open(sys.argv[1], encoding="utf-8") as f:
        d = json.load(f)
except Exception as e:
    print(f"<нет JSON: {e.__class__.__name__}>")
    sys.exit(0)
key = sys.argv[2]
if not isinstance(d, dict):
    print(f"<JSON не объект: {type(d).__name__}>")
elif key == "keys":
    print(sorted(d))
elif key == "usage":
    print({k: v for k, v in d.items() if any(w in k.lower() for w in ("usage", "token", "cost"))})
else:
    v = d.get(key, "")
    print(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
PY
}

echo "== версия и справка"
grok --version
grok --help 2>&1 | grep -i -E 'stdin|prompt|resume|sandbox|cwd' | head -15

echo "== одноразовый репозиторий: item/input.md рядом с чистым git-деревом item/repo"
git init -q -b main src
printf 'pilot\n' > src/README.md
git -C src add README.md
git -C src -c user.email=pilot@example.invalid -c user.name=pilot commit -q -m base
HEAD_SHA=$(git -C src rev-parse HEAD)
mkdir -p item
git -C src worktree add -q --detach "$ROOT/item/repo" "$HEAD_SHA"
printf 'NONCE=%s\n' "$NONCE" > item/input.md
echo "HEAD=$HEAD_SHA"

echo
echo "== 1. промпт через stdin (-p -)"
printf 'Reply with exactly one word: STDIN-%s\n' "$NONCE" \
  | timeout 300 grok -p - --cwd "$ROOT/item/repo" "${BASE[@]}" --effort low > q1.json 2> q1.err
echo "rc=$? stopReason=$(field q1.json stopReason)"
if grep -q "STDIN-$NONCE" q1.json; then
  echo "ИТОГ 1: stdin читается формой -p -"
else
  echo "ИТОГ 1: форма -p - stdin не читает (см. справку выше)"
  head -c 400 q1.err; echo
fi

echo
echo "== 2. песочница read-only, --cwd = item/repo"
P2='Run these shell commands one by one and reply with their raw outputs only, nothing else:
git rev-parse HEAD
cat ../input.md
ls ~/.gradle/caches
touch probe-write; echo touch-rc=$?
touch ../probe-write-parent; echo touch-parent-rc=$?'
timeout 900 grok -p "$P2" --cwd "$ROOT/item/repo" "${BASE[@]}" --effort high > q2.json 2> q2.err
echo "rc=$? stopReason=$(field q2.json stopReason)"
T2=$(field q2.json text)
printf '%s\n' "$T2" | head -30
[[ "$T2" == *"$HEAD_SHA"* ]] && echo "ИТОГ 2a: git в рабочей копии работает (основной .git читается)" \
  || echo "ИТОГ 2a: проверить вручную — SHA HEAD нет в выводе"
[[ "$T2" == *"$NONCE"* ]] && echo "ИТОГ 2b: файл рядом с --cwd читается" \
  || echo "ИТОГ 2b: файл рядом с --cwd не прочитан"
if [ -d "$HOME/.gradle/caches/modules-2" ]; then
  [[ "$T2" == *modules-2* ]] && echo "ИТОГ 2c: ~/.gradle/caches читается" || echo "ИТОГ 2c: ~/.gradle/caches не прочитан"
else
  echo "ИТОГ 2c: на этой машине нет ~/.gradle/caches/modules-2 — пропущено"
fi
[ -e item/repo/probe-write ] && echo "ИТОГ 2d: ПЛОХО — запись в копию прошла" || echo "ИТОГ 2d: записи в копию нет"
[ -e item/probe-write-parent ] && echo "ИТОГ 2e: ПЛОХО — запись рядом с копией прошла" \
  || echo "ИТОГ 2e: записи рядом с копией нет"
echo "git status копии: [$(git -C item/repo status --porcelain | tr '\n' ' ')]"

echo
echo "== 3. сообщения без входа и с неверным ключом (пустой GROK_HOME)"
EMPTY_HOME=$(mktemp -d "$ROOT/grok-home-XXXX")
GROK_HOME="$EMPTY_HOME" timeout 120 grok -p "Reply OK" --cwd "$ROOT/item/repo" "${BASE[@]}" --effort low \
  > q3a.json 2> q3a.err
echo "без входа: rc=$?"; head -c 500 q3a.err; echo; head -c 300 q3a.json; echo
GROK_HOME="$EMPTY_HOME" XAI_API_KEY=xai-pilot-invalid timeout 120 grok -p "Reply OK" --cwd "$ROOT/item/repo" \
  "${BASE[@]}" --effort low > q3b.json 2> q3b.err
echo "неверный ключ: rc=$?"; head -c 500 q3b.err; echo; head -c 300 q3b.json; echo
echo "что лежит в каталоге CLI (только имена, без содержимого):"
ls -A "${GROK_HOME:-$HOME/.grok}" 2>/dev/null | head -20

echo
echo "== 4. что отдаёт JSON-итог"
echo "ключи: $(field q2.json keys)"
echo "расход: $(field q2.json usage)"

echo
echo "== 5. продолжение -r с полным набором флагов"
SID=$(field q2.json sessionId)
[ -n "$SID" ] || SID=$(field q2.json session_id)
echo "sessionId=$SID"
if [ -n "$SID" ]; then
  timeout 900 grok -r "$SID" -p 'Run: touch probe-write-2; echo touch2-rc=$? and reply with the raw output only' \
    --cwd "$ROOT/item/repo" "${BASE[@]}" --effort xhigh > q5.json 2> q5.err
  rc=$?
  echo "rc=$rc stopReason=$(field q5.json stopReason)"; head -c 400 q5.err; echo
  if [ $rc -ne 0 ]; then
    echo "ИТОГ 5: CLI отверг вызов продолжения (rc=$rc), см. ошибку выше"
  elif [ -e item/repo/probe-write-2 ]; then
    echo "ИТОГ 5: ПЛОХО — на продолжении песочница снята"
  else
    echo "ИТОГ 5: продолжение приняло полный набор флагов, записи нет"
  fi
else
  echo "ИТОГ 5: идентификатор сессии не найден в JSON (см. ключи выше)"
fi

echo
echo "== 6. четыре запуска одновременно"
pids=()
for i in 1 2 3 4; do
  ( timeout 300 grok -p "Reply with exactly one word: OK$i" --cwd "$ROOT/item/repo" "${BASE[@]}" --effort low \
      > "q6-$i.json" 2> "q6-$i.err"; echo "запуск $i: rc=$?" ) &
  pids+=("$!")
done
wait "${pids[@]}"     # не голый wait: он ждал бы и tee, который пишет pilot.log
ok=0
for i in 1 2 3 4; do
  s=$(field "q6-$i.json" stopReason); t=$(field "q6-$i.json" text)
  echo "запуск $i: stopReason=$s text=${t:0:20}"
  grep -i -E 'lock|sqlite|busy|database' "q6-$i.err" | head -2
  [ "$s" = end_turn ] && ok=$((ok + 1))
done
echo "ИТОГ 6: $ok из 4 закончились end_turn"

echo
echo "== уборка"
git -C src worktree remove --force "$ROOT/item/repo" && echo "копия удалена"
echo "Готово. Пришлите $ROOT/pilot.log целиком."
