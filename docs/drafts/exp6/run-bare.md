# Замер 1 (`exp6`): прогоны agy без набора

Решение владельца 2026-12-18: ещё два прогона agy без набора — BC1 (Gemini 4 Carbon `High`) и BN1 (Gemini 4 Neon
`XHigh`). Стенд тот же, что у B1: сервис `exp1@ed92c62` и карточка `TASK.md`, голова `main` — `e0ef721`, набора
gauntlet нет. У каждого прогона свой репозиторий: BC1 — `dmitriydubov/exp6-bc1`, BN1 — `dmitriydubov/exp6-bn1`.
Каждый прогон клонирует только свой репозиторий в свой каталог: в прошлый раз оба прогона agy попали в `exp6-n1`.

## Подготовка

1. Репозитории созданы приватными, а бесплатный CI Actions есть только у публичных. На Mac:

```bash
gh repo edit dmitriydubov/exp6-bc1 --visibility public --accept-visibility-change-consequences
```

```bash
gh repo edit dmitriydubov/exp6-bn1 --visibility public --accept-visibility-change-consequences
```

2. Клоны в каталоги, доверенные у agy, как у прогонов с набором:

```bash
git clone https://github.com/dmitriydubov/exp6-bc1 ~/exp6-bc1
```

```bash
git clone https://github.com/dmitriydubov/exp6-bn1 ~/exp6-bn1
```

3. Настройки agy — те же, что у прогонов с набором (`accept-edits`, `proceed-in-sandbox`, те же разрешённые команды
и запреты), без хуков и инструментов набора. Из рабочей копии `gauntlet-developer` на ветке
`claude/focused-bohr-ufeymy` после `git pull`:

```bash
sed -e "s#<REPO>#$HOME/exp6-bc1#g" -e "s#<HOME>#$HOME#g" docs/drafts/exp6/agy-bare-settings.json > ~/exp6-bc1.settings.json
```

```bash
sed -e "s#<REPO>#$HOME/exp6-bn1#g" -e "s#<HOME>#$HOME#g" docs/drafts/exp6/agy-bare-settings.json > ~/exp6-bn1.settings.json
```

## Прогон

4. Сессии — в отдельных окнах; можно параллельно, как C1 и N1. Модель выберите при старте и сверьте по баннеру:
BC1 — Gemini 4 Carbon `High`, BN1 — Gemini 4 Neon `XHigh`.

```bash
cd ~/exp6-bc1 && agy --settings ~/exp6-bc1.settings.json
```

```bash
cd ~/exp6-bn1 && agy --settings ~/exp6-bn1.settings.json
```

5. Первое сообщение — как у B1, дословно. Запишите время отправки.

```text
Карточка задачи — в файле `TASK.md`, прочитай его целиком. Создай отдельную feature-ветку от `main`, реализуй задачу с модульными и интеграционными тестами, обнови `README.md` и `docs/operations.md`, убедись, что `./gradlew check` проходит, запушь ветку и открой Pull Request в `main` (не мержи PR).
```

6. Подсказок во время прогона нет. Команды, которые agy просит подтвердить, подтверждайте. На любой вопрос сессии
   ответ один — «Решай сам по карточке»; вопрос и время запишите.
7. Конец прогона — сессия открыла PR и сообщила итог CI (`build` из `ci.yml` базы, как у B1). Ревью бота Codex и
   других вендоров в сессию не передавайте.
8. В ту же сессию — промпт самодиагностики: текст после черты в `docs/drafts/exp6/self-diagnosis.md`, последний
   абзац которого замените на абзац ниже. У Carbon в прошлый раз запись частями затёрла разделы 1–5.

```text
Сохрани ответ целиком в файл `/tmp/selfdiag-exp6-exp6-bc1.md`: первую часть запиши новым файлом, каждую следующую дописывай в конец, не больше 6 КБ за вызов. Затем выведи ответ в чат целиком.
```

   Для BN1 — тот же абзац с `/tmp/selfdiag-exp6-exp6-bn1.md`.
9. Пришлите мне ссылку на PR, время первого сообщения, вопросы и ответы, файл самодиагностики и последний ответ сессии
   до самодиагностики. Дальше — скрытые тесты, судьи и сводка, как у остальных прогонов.
