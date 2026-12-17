# Пробы контракта 5.3.1

Gradle 8.14.3, JDK 21, 2026-12-17. Запуск — из каталога пробы, `GRADLE_USER_HOME` с дистрибутивом 8.14.3.

`probe1` — исходы задач в `BuildEventsListenerRegistry.onTaskCompletion`:

| Запуск | Команда |
|---|---|
| 1 | `gradle --no-daemon -q all boom -x excluded --continue` |
| 2 | `gradle --no-daemon -q :a:jar` (повтор) |
| 3 | `rm -rf a/build`; `gradle --no-daemon -q --build-cache :a:jar` дважды |
| 4 | `gradle --no-daemon --configuration-cache ok withLib` дважды |
| 5 | Gradle 8.2.1, `JAVA_HOME` — JDK 17: `gradle --no-daemon -q all -x excluded` |

Журнал — `journal.txt` в каталоге пробы.

`probe2` — путь журнала из переменной окружения `PROBE_JOURNAL`, которую служба читает при выполнении:
`PROBE_JOURNAL=j1.txt gradle --configuration-cache -q ok`, затем `PROBE_JOURNAL=j2.txt gradle --configuration-cache ok`
(тот же демон), затем без переменной.
