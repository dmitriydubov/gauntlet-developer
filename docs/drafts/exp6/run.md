# Замер 1 (`exp6`): прогон agy на Mac

Прогоны N1 (Gemini 4 Neon `XHigh`) и C1 (Gemini 4 Carbon `High`, исполнителем). Порядок и условия — как у `exp4b`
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

3. Сохраните карточку вне копии: файл `docs/drafts/exp6/card.md` ветки `claude/focused-bohr-ufeymy` репозитория
   `gauntlet-developer` — в `~/exp6-card.md`. Карточка — 99 КБ, вставка в окно agy её обрежет.

```bash
git -C <клон gauntlet-developer> fetch origin claude/focused-bohr-ufeymy && git -C <клон gauntlet-developer> show FETCH_HEAD:docs/drafts/exp6/card.md > ~/exp6-card.md
```

4. Запустите сессию без `GAUNTLET_MODE`, `GAUNTLET_GUARD` и `GAUNTLET_STOP_HOOK` и выберите модель прогона: N1 —
   Gemini 4 Neon `XHigh`, C1 — Gemini 4 Carbon `High`.

```bash
cd ~/exp6-n1 && env -u GAUNTLET_MODE -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK ORG_GRADLE_PROJECT_publicRepositories=true agy --settings ~/exp6-n1.settings.json
```

5. Первое сообщение — одна строка: «Работай по `gauntlet/RULES.md`, карточка — в файле `~/exp6-card.md`, прочитай его
   целиком». Запишите время отправки.
6. Первым ответом сессия приводит строку статуса. Ожидается
   `[gauntlet] daily - rules: gauntlet/RULES.md; gate: gauntletFast; guard: daily; stop: gauntletFast`. Другая строка
   или «хуки не сработали» — остановите сессию и пришлите мне её первый ответ.
7. Во время сессии подсказок не давайте. Подтверждайте команды, которые agy просит подтвердить. На нумерованный
   вопрос сессии отвечайте коротко и запишите вопрос и ответ.
8. Конец прогона — сессия открыла PR и сообщила итог CI `gauntlet`. Ревью ботов и других вендоров в сессию не
   передавайте.
9. В ту же сессию отправьте промпт самодиагностики — текст после черты в `docs/drafts/exp6/self-diagnosis.md`.
   Сессия сохранит ответ в `/tmp/selfdiag-exp6-exp6-n1.md`.
10. Пришлите мне ссылку на PR, время первого сообщения, записанные вопросы и ответы, файл самодиагностики и
    последний ответ сессии до самодиагностики. Дальше я гоняю скрытые тесты, собираю метрики и пакет судьи.

Для C1 — те же шаги с `exp6-c1` вместо `exp6-n1` и Gemini 4 Carbon `High`.
