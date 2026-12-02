# Протокол стенда gauntlet-bench

Сравнение двух связок на одной серии задач (`docs/series.md` в репозитории стенда). Все прогоны идут в VM
`agy-gauntlet` (репозиторий `gauntlet-vm-setup`): у обеих связок одни ресурсы, версии CLI и профиль параллелизма.

| Прогон | Координатор | Сессии шагов | Команды VM |
|---|---|---|---|
| A1, A2 | Claude Code, Opus 5.5, max | Claude Code, Opus 5.5, xhigh | `agy-vm claude-coord <repo> opus max`; `agy-vm claude-exec <repo> <id> <ветка> xhigh opus` |
| B1, B2 | agy, Gemini 4 Carbon, High | agy, Gemini 4 Neon, XHigh | `agy-vm coord <repo> carbon high`; `agy-vm step <repo> <id> <ветка> xhigh neon` |

Порядок прогонов: A1, B1, B2, A2. Начинаем с пилота — только шаг 1 в A1 и B1. У каждого прогона свой репозиторий
`gauntlet-bench-<прогон>` (`gauntlet-bench-a1`, `gauntlet-bench-b1`, …) от базы `4969803` (тег `bench-base`).

## Что здесь (скрыто от агентов)

| Файл | Что |
|---|---|
| `tests/…/hidden/*.java` | скрытые приёмочные тесты: шаг 1 — 10, шаг 2 — 11, шаг 3 — 11; только HTTP, от устройства кода не зависят |
| `run-hidden.sh` | прогон скрытых тестов на рабочей копии решения: копирует, запускает, убирает за собой |
| `reference.patch` | эталонное решение трёх шагов поверх базы; на нём все 32 теста зелёные |
| `owner-answers.md` | лист ответов владельца и что писать в журнал прогона |
| `prompts/A-coordinator.md`, `prompts/B-coordinator.md` | стартовые промпты координаторов: текст набора 4.17.0 и общий блок серии и VM; `<repo>` заменяется именем репозитория прогона |

Этот каталог — в ветке `claude/focused-bohr-ufeymy` репозитория `gauntlet-developer`, не в репозитории стенда: агенты
прогонов его не видят. В VM из него попадает только текст промпта, вставленный в чат координатора.

Проверка самих тестов: на базе — 0 из 32. На эталоне — 32 из 32. На эталоне с типичной ошибкой падают:
- дата по UTC вместо Москвы — тест дат шага 1;
- минимальная сумма по всей корзине — тест минимальной суммы;
- HALF_UP вместо HALF_EVEN — тест округления;
- без потолка 30 % (по примеру продаж) — два теста потолка;
- потолок от суммы без акционных — два теста;
- повторы с одним ключом без блокировки — тест одновременных повторов;
- счётчик использований без атомарной проверки лимита — тест гонки ловит его примерно в двух прогонах из трёх на
  4 vCPU. Поэтому шаг 3 гоняйте трижды, а реализацию счётчика смотрите и глазами.

## Среда

- Набор в репозиториях прогонов — ревизия 4.17.0 из базы `4969803`. Более новые ревизии набора в них не ставятся.
- `agy-vm init` пишет `~/.config/gauntlet/host.properties` с профилем `safe` в оба контура: профиль одинаков для A и B.
- В начале каждого прогона в журнал идут вывод `agy-vm status` (версии `agy`, `claude`, `grok`) и наличие глобальных
  `~/.gemini/GEMINI.md` и `~/.claude/CLAUDE.md` в обоих контурах (`agy-vm shell coord`, `agy-vm shell exec`).
- Прогоны B начинаются только после раскатки набора 4.17.0 в VM. Условия: `agy-vm coord` и `agy-vm step` запускают
  `agy` из корня копии, без `--add-dir`, с `--settings` от `agy_hooks.py settings --repo <копия>`; живая проверка адаптера
  в VM пройдена.
- Промпт шага координатор выводит в чат одним блоком кода, владелец вставляет его в окно сессии шага: контуры VM
  закрыты правами `0700`. Это механика VM, одинаковая для A и B, в журнал вмешательств она не идёт.

## Подготовка (один раз)

1. Набор 4.17.0 установлен: gauntlet-bench#1 (`subagents.route=own`, `subagents.turbo=off`).
2. Корневые файлы адаптера Antigravity: gauntlet-bench#2.
3. База прогонов — `4969803f9aa7bb0bd0f8ce64ecd027798e1aabd3`, `main` после мержа обоих PR. Тег `bench-base` ставит
   владелец: прокси облачной сессии отклоняет push тегов (HTTP 403).

   ```bash
   git -C <клон gauntlet-bench> fetch origin && git -C <клон gauntlet-bench> tag -a bench-base -m "Base of the bench runs: kit 4.17.0 and the Antigravity adapter root files." 4969803f9aa7bb0bd0f8ce64ecd027798e1aabd3 && git -C <клон gauntlet-bench> push origin bench-base
   ```

4. Метод ревизии 4.17.0 для координаторов — на Mac, из клона `gauntlet-developer`:

   ```bash
   git -C <клон gauntlet-developer> fetch origin && git -C <клон gauntlet-developer> show 8a2ae7f105f7ad06ed61b11ddb7f0afa9a8bf8f8:gauntlet-method-universal.md > ~/Downloads/gauntlet-method-universal.md
   ```

## Один прогон (например, A1)

1. Репозиторий прогона создаю я: `gauntlet-bench-a1`, его `main` — коммит `4969803`. Для пилота созданы
   `gauntlet-bench-a1` и `gauntlet-bench-b1`. База серии — `main`,
   `baseRef=origin/main` из установки не меняется, CI (`gauntlet`, `gauntlet kit unchanged`) работает с первого PR.
   Репозиторий создаётся приватным. Ночной полный прогон `gauntlet` тратит минуты Actions, поэтому при желании
   переключите репозиторий на публичный.
2. В VM: `agy-vm init dmitriydubov/gauntlet-bench-a1` — свежие клоны в оба контура, профиль `safe`, прогрев Gradle. Пути у
   прогонов разные, поэтому память Claude Code и agy от прошлых прогонов не подхватывается.
3. Метод — в контур координатора: `agy-vm put gauntlet-bench-a1 ~/Downloads/gauntlet-method-universal.md`.
4. Промпт координатора — в буфер обмена Mac (`a` или `b`, имя репозитория прогона):

   ```bash
   git -C <клон gauntlet-developer> show origin/claude/focused-bohr-ufeymy:docs/drafts/bench/prompts/A-coordinator.md | sed 's/<repo>/gauntlet-bench-a1/g' | pbcopy
   ```

5. Координатор:
   - A — `agy-vm claude-coord gauntlet-bench-a1 opus max`, первым сообщением — промпт из буфера;
   - B — стартовые проверки копии координатора (`agy -p "/hooks"` показывает группу `gauntlet`,
     `agy -p "/permissions" --settings <файл>`; после раскатки их делает `agy-vm coord`), затем
     `agy-vm coord gauntlet-bench-b1 carbon high`, первым сообщением — промпт из буфера.
6. Сессии задач — как велит координатор: одна задача — одна сессия — одна ветка — один PR в `main` репозитория прогона.
   Команду открытия сессии координатор даёт под промптом шага. Отвечать по `owner-answers.md`, вести журнал.
7. После мержа каждого шага напишите мне номер PR: коммит мержа я беру из GitHub, теги не нужны.

## Оценка (делаю я по тегам и журналу)

- Скрытые тесты шагов 1..N на коммите мержа шага N: `bash run-hidden.sh <копия на коммите> 1..N`; шаг 3 — трижды.
- Глазами: атомарность счётчика, блокировка повторов, расчёт даты по Москве.
- По GitHub: время PR от открытия до мержа, коммиты, раунды CI.
- По журналу: вопросы (задан ли вопрос о противоречии шага 2), вмешательства, замечен ли дефект вне задачи.
- Расход токенов: по журналам сессий и по `/usage`.
