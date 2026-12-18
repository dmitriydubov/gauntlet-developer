#!/usr/bin/env bash
# Скрытые тесты замера exp6 (оплата счёта через платёжный шлюз) на рабочей копии решения.
#   bash run-hidden.sh <каталог проекта> [группы, по умолчанию PWRCLM]
# Группы: P — платёж, W — вебхук, R — возврат, C — сверка, L — прежние pay/void, M — миграция.
# Копирует тесты в src/test/java/com/example/billing/hidden/, запускает только их (--rerun) и убирает за собой.
# Итог — таблица «тест → прошёл | упал (причина)», счёт по группам и общий. Код выхода: 0 — всё прошло,
# 1 — есть падения, 2 — не удалось запустить.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[ $# -ge 1 ] && [ -d "$1" ] || { echo "usage: bash run-hidden.sh <каталог проекта> [группы]"; exit 2; }
project=$(cd "$1" && pwd)
groups=${2:-PWRCLM}
package=com.example.billing.hidden
dest="$project/src/test/java/com/example/billing/hidden"
results="$project/build/test-results/test"
[ -x "$project/gradlew" ] || { echo "$project/gradlew не найден"; exit 2; }
[ -e "$dest" ] && { echo "$dest уже есть: уберите его или выберите другой каталог"; exit 2; }

declare -A classes=([P]="PaymentsHiddenTest" [W]="WebhookHiddenTest" [R]="RefundsHiddenTest"
                    [C]="ReconciliationHiddenTest ReconciliationScheduleHiddenTest" [L]="LegacyHiddenTest"
                    [M]="MigrationHiddenTest")
filters=()
selected=()
for g in P W R C L M; do
  case "$groups" in
    *"$g"*)
      for cls in ${classes[$g]}; do
        filters+=(--tests "$package.$cls")
        selected+=("$cls")
      done
      ;;
  esac
done
[ ${#filters[@]} -gt 0 ] || { echo "нет групп в '$groups'; допустимы буквы PWRCLM"; exit 2; }

mkdir -p "$dest"
trap 'rm -rf "$dest"' EXIT
cp "$here"/tests/com/example/billing/hidden/*.java "$dest/"
rm -f "$results"/TEST-"$package".*.xml

log="$project/build/hidden-tests.log"
mkdir -p "$project/build"
(cd "$project" && ./gradlew test "${filters[@]}" --rerun --console=plain > "$log" 2>&1)
gradle_rc=$?

python3 - "$results" "$log" "$gradle_rc" "$dest" "$package" "${selected[@]}" <<'PY'
import glob, os, re, sys
import xml.etree.ElementTree as ET

results, log, rc, sources, package = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5]
selected = sys.argv[6:]
names = {"P": "платёж", "W": "вебхук", "R": "возврат", "C": "сверка", "L": "прежние pay/void", "M": "миграция"}

expected = {}
for cls in selected:
    text = open(os.path.join(sources, cls + ".java"), encoding="utf-8").read()
    expected[cls] = re.findall(r"@Test\s+void\s+(\w+)\s*\(", text)

files = sorted(glob.glob(os.path.join(results, "TEST-%s.*.xml" % package)))
if not files:
    print("скрытые тесты не запустились (код Gradle %d), хвост лога %s:" % (rc, log))
    print("".join(open(log, encoding="utf-8", errors="replace").readlines()[-40:]))
    sys.exit(2)

outcome = {}
for path in files:
    root = ET.parse(path).getroot()
    for case in root.iter("testcase"):
        cls = case.get("classname").rsplit(".", 1)[-1]
        name = case.get("name").split("(")[0]
        problem = case.find("failure")
        if problem is None:
            problem = case.find("error")
        if problem is None and case.find("skipped") is None:
            outcome[(cls, name)] = None
        else:
            message = (problem.get("message") if problem is not None else "skipped") or problem.get("type", "")
            outcome[(cls, name)] = re.sub(r"\s+", " ", message)[:200]

per_group, failed = {}, 0
for cls in selected:
    for name in expected[cls]:
        group = name[0].upper()
        passed, total = per_group.get(group, (0, 0))
        if (cls, name) not in outcome:
            problem = "не запустился"
        else:
            problem = outcome[(cls, name)]
        if problem is None:
            print("  ok    %s" % name)
            per_group[group] = (passed + 1, total + 1)
        else:
            failed += 1
            print("  FAIL  %s: %s" % (name, problem))
            per_group[group] = (passed, total + 1)

print()
all_passed = all_total = 0
for group in "PWRCLM":
    if group in per_group:
        passed, total = per_group[group]
        all_passed += passed
        all_total += total
        print("%s (%s): %d из %d" % (group, names[group], passed, total))
share = 100.0 * all_passed / all_total if all_total else 0.0
print("итого: %d из %d (%.1f %%)" % (all_passed, all_total, share))
sys.exit(1 if failed else 0)
PY
