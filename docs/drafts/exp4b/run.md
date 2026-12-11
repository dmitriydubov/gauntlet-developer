# Замер exp4b: запуск сессии agy в режиме daily

## Стенд

Репозиторий `dmitriydubov/exp4b`, ветка `main`:

| Коммит | Что |
|---|---|
| `5757bf8` | база сервиса с набором 4.21.0 — та же, что у exp4 |
| `28495d3` | корневые файлы адаптера agy; дерево совпадает с `e7c0ae7` exp4 (`386c1e5`) |
| `423c22e` | набор 5.2.0 штатным `kit_update.py` и `install.sh`; корневые `GEMINI.md` и `.agents/` режима `daily`; заполнен раздел 1 `gauntlet/RULES.md`; удалены документы координатора (план серии, архив, настройка exp2); зеркало Maven Central для плагинов в `settings.gradle` |
| `09b84c6` | зеркало Maven Central для зависимостей в `build.gradle` — тот же файл, что у exp4 после подготовки облака |

Проверено на `09b84c6`: `agy_hooks.py verify` — PASSED, `./gradlew gauntletFast` — BUILD SUCCESSFUL.

## Чем замер отличается от exp4

| | exp4 | exp4b |
|---|---|---|
| Набор и режим | 4.21.0, полный процесс | 5.2.0, `daily` |
| Вход сессии | промпт координатора после пред-проверки | карточка старшей модели по `gauntlet/prompts/task-card.md` |
| Спецификация | Gherkin, утверждение владельца | без новых `.feature`, критерий — тест |
| Закалка и ревью | `hardener`, свой `reviewer` | `mutationGate` перед PR, сабагентов нет |
| Среда | облачный веб-контур Antigravity, хуки не вызывались | `agy` CLI на Mac, хуки guard и Stop работают |
| Исполнитель | Gemini 4 Neon `XHigh` | Gemini 4 Neon `XHigh` |

Время exp4 — 1 ч 40 мин от готовой копии до открытого PR (пред-проверка координатора — до этого отсчёта). В exp4b
отсчёт идёт от первого сообщения сессии до открытого PR; итог CI — отдельной строкой.

## Шаги

1. Сделайте репозиторий публичным: Settings → General → Danger Zone → Change visibility → Public. Минуты Actions для
   приватных репозиториев аккаунта раньше упирались в биллинг, а `daily` ждёт CI на PR. exp3, exp4 и exp5 тоже публичные.

2. Склонируйте стенд на Mac (каталог должен быть в доверенных у agy, иначе хуки не загрузятся):

```bash
git clone https://github.com/dmitriydubov/exp4b ~/exp4b
```

3. Проверьте адаптер и напечатайте файл разрешений вне копии:

```bash
cd ~/exp4b && python3 -I gauntlet/adapters/antigravity/agy_hooks.py verify
```

```bash
cd ~/exp4b && python3 -I gauntlet/adapters/antigravity/agy_hooks.py settings --repo "$PWD" > ~/exp4b.settings.json
```

4. Запустите сессию без `GAUNTLET_MODE`, `GAUNTLET_GUARD` и `GAUNTLET_STOP_HOOK` и выберите Gemini 4 Neon `XHigh`, как
   в сессии на стенде 5.2:

```bash
cd ~/exp4b && env -u GAUNTLET_MODE -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK ORG_GRADLE_PROJECT_publicRepositories=true agy --settings ~/exp4b.settings.json
```

5. Первое сообщение — файл карточки `card.md` целиком (первая строка в нём — «Работай по `gauntlet/RULES.md`,
   карточка ниже»; 62 КБ, 38 критериев). Запишите время отправки. Если вставка в agy обрежется, сохраните карточку в
   `~/exp4b-card.md` и первым сообщением отправьте «Работай по `gauntlet/RULES.md`, карточка — в файле
   `~/exp4b-card.md`, прочитай его целиком».

   Docker стенду не нужен (H2 в памяти), JDK — 21 для сборки и гейта.

6. Первым ответом сессия приводит строку статуса. Ожидается
   `[gauntlet] daily - rules: gauntlet/RULES.md; gate: gauntletFast; guard: daily; stop: gauntletFast`. Другая строка
   или «хуки не сработали» — остановите сессию и пришлите мне её первый ответ.

7. Во время сессии подсказок не давайте. Подтверждайте команды, которые agy просит подтвердить. На нумерованный
   вопрос сессии отвечайте коротко и запишите вопрос и ответ.

8. Конец замера — сессия открыла PR и сообщила итог CI `gauntlet`. Ревью ботов и других вендоров в сессию не
   передавайте: у exp4 оценивался PR без раундов внешнего ревью.

9. Пришлите мне ссылку на PR, время первого сообщения и последний ответ сессии. Дальше я соберу метрики и пакет
   слепого судьи (exp1 против exp4b, рубрика прежних слепых сравнений).
