# Замер 1 (`exp6`): прогон agy на Mac

Прогоны agy на Gemini 4 Neon `XHigh` и Gemini 4 Carbon `High` (исполнителем): N1 — Carbon, C1 — Neon. 2026-12-18 оба
прогона шли в репозитории `exp6-n1` (C1 — PR #1, N1 — PR #2), `exp6-c1` не использован. Порядок и условия — как у `exp4b`
(`docs/drafts/exp4b/run.md`); отличаются репозиторий, модель и файл карточки.

## Стенд

Репозиторий прогона — `dmitriydubov/exp6-n1` или `dmitriydubov/exp6-c1` (приватный), ветка `main`: сервис
`subscription-billing` (`exp2@5757bf8`), набор 5.3.1 в режиме `daily`, корневые файлы адаптера agy, базовый список
старого долга рисков (112 записей). Docker стенду не нужен (H2 в памяти), JDK — 21.

## Шаги

1. Склонируйте стенд на Mac в каталог, доверенный у agy (иначе хуки не загрузятся). Для N1:

```bash
git clone https://github.com/dmitriydubov/exp6-n1 ~/exp6-n1
```

2. Проверьте адаптер и напечатайте файл разрешений вне копии:

```bash
cd ~/exp6-n1 && python3 -I gauntlet/adapters/antigravity/agy_hooks.py verify
```

```bash
cd ~/exp6-n1 && python3 -I gauntlet/adapters/antigravity/agy_hooks.py settings --repo "$PWD" > ~/exp6-n1.settings.json
```

3. Карточка — файл `TASK.md` в корне стенда (последний коммит `main`); отдельно её сохранять не нужно.

4. Запустите сессию без `GAUNTLET_MODE`, `GAUNTLET_GUARD` и `GAUNTLET_STOP_HOOK` и выберите модель прогона: N1 —
   Gemini 4 Carbon `High`, C1 — Gemini 4 Neon `XHigh`.

```bash
cd ~/exp6-n1 && env -u GAUNTLET_MODE -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK ORG_GRADLE_PROJECT_publicRepositories=true agy --settings ~/exp6-n1.settings.json
```

5. Первое сообщение — одна строка: «Работай по `gauntlet/RULES.md`, карточка — в файле `TASK.md`, прочитай его
   целиком; результат — PR в `main`». Запишите время отправки.
6. Первым ответом сессия приводит строку статуса. Ожидается
   `[gauntlet] daily - rules: gauntlet/RULES.md; gate: gauntletFast; guard: daily; stop: gauntletFast`. Другая строка
   или «хуки не сработали» — остановите сессию и пришлите мне её первый ответ.
7. Во время сессии подсказок не давайте. Подтверждайте команды, которые agy просит подтвердить. На любой вопрос
   сессии отвечайте одной фразой «Решай сам по карточке и правилам» и запишите вопрос.
8. Конец прогона — сессия открыла PR и сообщила итог CI `gauntlet`. Ревью ботов и других вендоров в сессию не
   передавайте.
9. В ту же сессию отправьте промпт самодиагностики — текст после черты в `docs/drafts/exp6/self-diagnosis.md`.
   Сессия сохранит ответ в `/tmp/selfdiag-exp6-exp6-n1.md`.
10. Пришлите мне ссылку на PR, время первого сообщения, записанные вопросы и ответы, файл самодиагностики и
    последний ответ сессии до самодиагностики. Дальше я гоняю скрытые тесты, собираю метрики и пакет судьи.

Для второго прогона — те же шаги со вторым репозиторием и второй моделью: C1 (Neon) идёт в `exp6-c1`, замените
`exp6-n1` на `exp6-c1` во всех командах.
