import os, subprocess, sys, tempfile
WT = os.path.abspath(sys.argv.pop(1))
sys.path.insert(0, os.path.join(WT, "tests"))
import kit
tmp = tempfile.mkdtemp(prefix="probe-report-")
root = os.path.join(tmp, "service")
kit.copy_kit(root)
kit.set_property(root, "module", "")
def git(*a):
    r = kit.run(["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *a], cwd=root); assert r.code == 0, r; return r.out.strip()
kit.write(os.path.join(root, "src/main/java/x/Order.java"), "package x; class Order {}\n")
git("init", "-q", "-b", "main"); git("add", "-A"); git("commit", "-q", "-m", "base")
git("update-ref", "refs/remotes/origin/main", "HEAD"); git("checkout", "-q", "-b", "feat/task")
kit.write(os.path.join(root, "src/main/java/x/Order.java"), "package x; class Order { int n; }\n")
kit.write(os.path.join(root, "src/test/java/x/OrderTest.java"), "package x; class OrderTest {}\n")
git("add", "-A"); git("commit", "-q", "-m", "change")
print(kit.run([sys.executable, "-B", "gauntlet/hooks/stop_gate.py", "--diff-digest", "origin/main", "--list"], cwd=root).out)
BODY = """
## Чек-лист

| № | Значение | Доказательство |
|---|---|---|
| 1 | да | AC-1: `OrderTest.total`, строки 1-1, assertEquals упадёт |
| 2 | не применимо | в PR нет таблицы статусов |

## Находки

Нет.

## Правила

Нет.

## Отброшенные гипотезы

- Поле `n` пишут два потока — снято чтением `src/main/java/x/Order.java:1`: класс не используется.

## Не проверено

- Нет.

## Риски решений карточки

- Нет.

## Покрытие

- Целиком: `src/main/java/x/Order.java`, `src/test/java/x/OrderTest.java`.
- Частично: нет. Не открыты: нет.
"""
def check(label, head):
    path = os.path.join(tmp, "report.md")
    kit.write(path, head + BODY)
    r = kit.run([sys.executable, "-B", "gauntlet/tools/report_check.py", "--reviewer", path], cwd=root)
    print(f"{label}: rc={r.code} {r.out.strip()[:300]}")
check("1. the form of roles/reviewer.md, 2 of 2",
      "VERDICT: APPROVED\nОсмотрено: файлы диффа 2 из 2 — src/main/java/x/Order.java, src/test/java/x/OrderTest.java\n"
      "Residual risks: нет новых — дифф меняет одно поле — ничем\n")
check("2. N < M, the line of the form copied with its words «при N < M —»",
      "VERDICT: CHANGES REQUESTED\nОсмотрено: файлы диффа 1 из 2 — src/main/java/x/Order.java; при N < M — не прочитаны: src/test/java/x/OrderTest.java\n"
      "Residual risks: тест не прочитан — нет времени — пропуск дефекта\n")
check("3. N < M, the tail «; не прочитаны: <пути>» without the words of the condition",
      "VERDICT: CHANGES REQUESTED\nОсмотрено: файлы диффа 1 из 2 — src/main/java/x/Order.java; не прочитаны: src/test/java/x/OrderTest.java\n"
      "Residual risks: тест не прочитан — нет времени — пропуск дефекта\n")
check("4. APPROVED with N < M",
      "VERDICT: APPROVED\nОсмотрено: файлы диффа 1 из 2 — src/main/java/x/Order.java; не прочитаны: src/test/java/x/OrderTest.java\n"
      "Residual risks: нет — — \n")
check("5. wrong M",
      "VERDICT: APPROVED\nОсмотрено: файлы диффа 3 из 3 — src/main/java/x/Order.java, src/test/java/x/OrderTest.java, a\n"
      "Residual risks: нет — — \n")
check("6. no Residual risks line",
      "VERDICT: APPROVED\nОсмотрено: файлы диффа 2 из 2 — src/main/java/x/Order.java, src/test/java/x/OrderTest.java\n")
