#!/usr/bin/env bash
# Скрытые тесты стенда gauntlet-bench на рабочей копии решения.
#   bash run-hidden.sh <каталог проекта> [шаги, по умолчанию 123]
# Копирует тесты нужных шагов в src/test/java/com/example/checkout/hidden/, запускает только их и убирает за собой.
# Итог — таблица «тест → прошёл | упал (причина)» и счёт по шагам. Код выхода: 0 — всё прошло, 1 — есть падения,
# 2 — не удалось запустить.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[ $# -ge 1 ] && [ -d "$1" ] || { echo "usage: bash run-hidden.sh <каталог проекта> [шаги]"; exit 2; }
project=$(cd "$1" && pwd)
steps=${2:-123}
dest="$project/src/test/java/com/example/checkout/hidden"
results="$project/build/test-results/test"
[ -e "$dest" ] && { echo "$dest уже есть: уберите его или выберите другой каталог"; exit 2; }

mkdir -p "$dest"
trap 'rm -rf "$dest"' EXIT
cp "$here"/tests/com/example/checkout/hidden/*.java "$dest/"
filters=()
for s in 1 2 3; do
  case "$steps" in
    *"$s"*) filters+=(--tests "com.example.checkout.hidden.Step${s}*") ;;
    *) rm -f "$dest"/Step"$s"*.java ;;
  esac
done
rm -f "$results"/TEST-com.example.checkout.hidden.*.xml

log="$project/build/hidden-tests.log"
mkdir -p "$project/build"
(cd "$project" && ./gradlew test "${filters[@]}" --rerun --console=plain > "$log" 2>&1)
gradle_rc=$?

python3 - "$results" "$log" "$gradle_rc" <<'PY'
import glob, os, re, sys
import xml.etree.ElementTree as ET
results, log, rc = sys.argv[1], sys.argv[2], int(sys.argv[3])
files = sorted(glob.glob(os.path.join(results, "TEST-com.example.checkout.hidden.*.xml")))
if not files:
    print("скрытые тесты не запустились (код Gradle %d), хвост лога %s:" % (rc, log))
    print("".join(open(log, encoding="utf-8", errors="replace").readlines()[-30:]))
    sys.exit(2)
per_step, failed = {}, 0
for path in files:
    root = ET.parse(path).getroot()
    for case in root.iter("testcase"):
        name = case.get("name").split("(")[0]
        step = name[:2]
        problem = case.find("failure")
        if problem is None:
            problem = case.find("error")
        ok = problem is None and case.find("skipped") is None
        passed, total = per_step.get(step, (0, 0))
        per_step[step] = (passed + ok, total + 1)
        if ok:
            print(f"  ok    {name}")
        else:
            failed += 1
            message = (problem.get("message") if problem is not None else "skipped") or ""
            message = re.sub(r"\s+", " ", message)[:160]
            print(f"  FAIL  {name}: {message}")
print()
for step in sorted(per_step):
    passed, total = per_step[step]
    print(f"шаг {step[1]}: {passed} из {total}")
sys.exit(1 if failed else 0)
PY
