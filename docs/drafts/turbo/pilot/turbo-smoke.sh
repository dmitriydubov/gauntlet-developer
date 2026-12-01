#!/usr/bin/env bash
# Пробный живой запуск режима Турбо: gauntlet/tools/turbo.py на настоящем Grok Build.
# Одноразовый репозиторий в ~/turbo-smoke-<время>: набор из gauntlet-kit-bundle.md этого репозитория и один учебный
# файл. В xAI уходят только они (набор открыт, файл - пять строк). Три пункта: карточка 4.1, карточка 4.1 с намеренным
# пробелом формы в первом ответе (проверка возврата) и второй ревьюер. Около 4-6 вызовов Grok на grok-4.7, xhigh
# (живой прогон 2026-12-01 на 1.0.97: 27 обращений к модели, 933 тыс. токенов, $1,16, четыре минуты).
# Запуск владельцем - это и есть его «да» на Турбо: план идёт с "owner_approved": true.
#   bash docs/drafts/turbo/pilot/turbo-smoke.sh              # из корня репозитория дистрибутива
#   BUNDLE=/путь/gauntlet-kit-bundle.md bash turbo-smoke.sh  # если скрипт лежит отдельно
# Итог - smoke.log и каталог запуска с summary.json: пришлите smoke.log и summary.json целиком.
set -u
command -v grok >/dev/null 2>&1 || { echo "grok не найден в PATH"; exit 2; }
command -v python3 >/dev/null 2>&1 || { echo "нужен python3"; exit 2; }
command -v git >/dev/null 2>&1 || { echo "нужен git"; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd)
BUNDLE=${BUNDLE:-$HERE/../../../../gauntlet-kit-bundle.md}
[ -f "$BUNDLE" ] || { echo "нет бандла $BUNDLE: задайте BUNDLE=/путь/gauntlet-kit-bundle.md"; exit 2; }
BUNDLE=$(cd "$(dirname "$BUNDLE")" && pwd)/$(basename "$BUNDLE")

ROOT="$HOME/turbo-smoke-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$ROOT/repo" && cd "$ROOT" || exit 2
exec > >(tee -a "$ROOT/smoke.log") 2>&1

echo "== версия CLI и машина"
grok --version
uname -sr
head -1 "$BUNDLE"

echo
echo "== одноразовый репозиторий: набор из бандла и учебный файл; ветка task на один коммит впереди main"
cd "$ROOT/repo" || exit 2
python3 - "$BUNDLE" <<'PY' || exit 2
import os, re, sys
bundle = open(sys.argv[1], encoding="utf-8").read()
script = re.search(r"^## Как распаковать.*?^```python\n(.*?)^```$", bundle, re.S | re.M).group(1)
sys.argv = ["extract_bundle.py", sys.argv[1]]
sys.stdout = open(os.devnull, "w")
exec(compile(script, "extract_bundle.py", "exec"))
PY
[ -f gauntlet/tools/turbo.py ] || { echo "в бандле нет gauntlet/tools/turbo.py: нужен бандл ревизии 4.16.0 или новее"; exit 2; }
mkdir -p src
printf 'package shop;\n\nclass Order {\n    int total(int a, int b) {\n        return a + b;\n    }\n}\n' > src/Order.java
git init -q -b main
git add -A
git -c user.email=smoke@example.invalid -c user.name=smoke commit -q -m base
git checkout -q -b task
printf 'package shop;\n\nclass Order {\n    int total(int a, int b) {\n        return a + b;\n    }\n\n    int twice(int a) {\n        return total(a, a);\n    }\n}\n' > src/Order.java
git add -A
git -c user.email=smoke@example.invalid -c user.name=smoke commit -q -m "twice. By coder."
SHA=$(git rev-parse HEAD)
echo "ревизия копий: $SHA"

echo
echo "== turbo.py probe (без сети)"
python3 -B gauntlet/tools/turbo.py probe
PROBE=$?
if [ $PROBE -ne 0 ]; then
  echo "ИТОГ: probe не прошёл (код $PROBE) - Турбо недоступен, запуск не выполняется"
  exit 1
fi

echo
echo "== план: две карточки 4.1 и второй ревьюер"
python3 - "$ROOT/plan.json" "$SHA" <<'PY' || exit 2
import json, re, sys
plan_path, sha = sys.argv[1:3]
card = f"""Карточка 4.1. Карта кода по срезу `src/` (класс `shop.Order`). Ревизия: {sha}.
Чек-лист (M = 2):
1. где считается сумма двух чисел: `файл:строка` с дословной цитатой строки `return`;
2. сколько раз вызывается метод `total`: команда `git grep -c "total(" -- src` с кодом выхода и строкой вывода.
Запрещено: правка файлов, вложенные сабагенты, память модели как источник. Бюджет: до 10 вызовов инструментов.
Вернуть: отчёт по разделу 3 `gauntlet/subagents.md`; несущих утверждений нет, раздел «Не проверено» - «- нет».
"""
gap = card + """
Проверка возврата (часть этого пробного запуска): в ПЕРВОМ ответе намеренно не пиши раздел «## Не проверено».
Когда придёт сообщение «Отчёт не принят» с перечнем пробелов, верни отчёт целиком и уже со всеми пятью разделами.
"""
reviewer = open(".claude/agents/reviewer.md", encoding="utf-8").read()
body = re.split(r"(?m)^## ", reviewer)
wanted = [part for part in body if part.startswith(("Gather evidence first", "Look for", "Output (exactly this shape)"))]
assert len(wanted) == 3, "в reviewer.md нет разделов Gather evidence first / Look for / Output (exactly this shape)"
review = ("Ты - второй, независимый ревьюер изменения ветки task (один коммит: метод `twice` в `src/Order.java`).\n"
          "Класс риска шага: низкий - учебное изменение без спецификации.\n\n"
          + "".join("## " + part for part in wanted)
          + "\nИтог - ровно в форме «Output (exactly this shape)» из reviewer.md.\n")
plan = {"vendor": "grok", "revision": sha, "parallel": 3, "call_timeout_s": 900, "total_timeout_s": 2400,
        "max_returns": 2, "owner_approved": True,
        "items": [{"id": "map-ok", "kind": "card", "card": "4.1", "prompt": card},
                  {"id": "map-gap", "kind": "card", "card": "4.1", "prompt": gap},
                  {"id": "review-2", "kind": "reviewer", "prompt": review}]}
json.dump(plan, open(plan_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("пунктов:", len(plan["items"]))
PY

echo
echo "== turbo.py run (ждём конца процесса; первая строка - каталог запуска)"
python3 -B gauntlet/tools/turbo.py run --plan "$ROOT/plan.json" | tee "$ROOT/run.out"
RC=${PIPESTATUS[0]}
RUN_DIR=$(head -1 "$ROOT/run.out")
echo "код выхода turbo.py: $RC"

echo
echo "== цифры из summary.json"
python3 - "$RUN_DIR/summary.json" <<'PY'
import json, sys
try:
    s = json.load(open(sys.argv[1], encoding="utf-8"))
except Exception as e:
    print(f"ИТОГ: summary.json не читается ({e.__class__.__name__}): {sys.argv[1]}")
    sys.exit(0)
c, u = s["counts"], s["usage"]
print(f"CLI: {s['vendor']} {s['vendor_version']}, модель {s['model']}, уровень {s['effort']}; параллельно {s['parallel']}")
print(f"пунктов {c['total']}: принято {c['accepted']} (с первого раза {c['accepted_first_pass']}), не принято "
      f"{c['rejected']}, сбой {c['failed']}, не запускалось {c['skipped']}; возвратов {c['returns']}, "
      f"продолжений {c['continuations']}")
print(f"время: общее {s['wall_seconds']} с, сумма по пунктам {s['sum_seconds']} с")
print(f"токены: всего {u.get('total_tokens', '?')}, вход {u.get('input_tokens', '?')}, из кэша "
      f"{u.get('cache_read_input_tokens', '?')}, выход {u.get('output_tokens', '?')}, рассуждение "
      f"{u.get('reasoning_tokens', '?')}; стоимость ${s['cost_usd_total']}")
print(f"fail-fast: {s['fail_fast']}; остановлен: {s['stopped']}")
for i in s["items"]:
    print(f"- {i['id']}: {i['status']}; вызовов {i['calls']}, возвратов {i['returns']}, {i['seconds']} с, "
          f"stopReason {i['stop_reason']}, check_code {i['check_code']}, отрезано до шапки {i['trimmed_prefix_chars']}, "
          f"вызовов инструментов {i['tool_calls']['total']} (сбой {i['tool_calls']['failed']})"
          + (f"; причина: {i['reason']}" if i["reason"] else ""))
    for gap in i["gaps"][:5]:
        print(f"    пробел: {gap[:200]}")
# map-ok - принят без возвратов, map-gap - принят после хотя бы одного, review-2 - принят
want = {"map-ok": lambda i: i["returns"] == 0, "map-gap": lambda i: i["returns"] >= 1, "review-2": lambda i: True}
ok = len(s["items"]) == len(want) and all(i["id"] in want and i["status"] == "accepted" and want[i["id"]](i)
                                         for i in s["items"])
print("ИТОГ: " + ("все три пункта приняты, возврат на карточке с пробелом сработал" if ok
                  else "ожидалось: map-ok принят сразу, map-gap принят после возврата, review-2 принят - см. пункты выше"))
PY

echo
echo "== чистота"
echo "рабочие копии репозитория (должна остаться одна): $(git worktree list | wc -l | tr -d ' ')"
echo "git status одноразового репозитория: [$(git status --porcelain | tr '\n' ' ')]"
echo "что осталось в каталоге запуска:"
ls "$RUN_DIR" 2>/dev/null
echo
echo "Готово. Пришлите $ROOT/smoke.log и $RUN_DIR/summary.json целиком."
echo "Одноразовый репозиторий и каталог запуска можно удалить: rm -rf \"$ROOT\" \"$RUN_DIR\""
