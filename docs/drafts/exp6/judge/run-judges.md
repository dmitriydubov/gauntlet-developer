# Замер 1 (`exp6`): слепые судьи Carbon и Grok

Решение владельца 2026-12-18: первым судит Fable (координатор, сабагенты), затем Gemini 4 Carbon `High` и Grok build
4.7 в контейнере ревью (`docs/drafts/review-container`) — после прогонов agy без набора BC1 и BN1, сразу на всех девяти
кандидатах. Каждый судья получает пакеты по одному на кандидата, со своими случайными буквами. В пакете: `base/`, проект кандидата под буквой, его дифф, `tz.md`, `anchors.md` и
`prompt.md` (задание судьи). Карточки, истории git и файлов набора в пакете нет.

## Carbon

1. Оболочка контейнера Carbon (`./review-container.sh shell`). Сборщик пакетов:

```bash
gh api -H 'Accept: application/vnd.github.raw' 'repos/dmitriydubov/gauntlet-developer/contents/docs/drafts/exp6/judge/pack.py?ref=claude/focused-bohr-ufeymy' > ~/exp6-pack.py
```

```bash
python3 -I ~/exp6-pack.py carbon && rm ~/exp6-pack.py
```

   Скрипт клонирует девять голов из публичных `exp6-*`, собирает `/tmp/exp6-judge-carbon/pkgNNN` и последней строкой
   печатает JSON соответствия пакетов прогонам. Скопируйте эту строку себе: в контейнере её нет, судья её не увидит.

2. Для каждого из девяти пакетов — отдельная сессия на Mac из каталога `docs/drafts/review-container`:

```bash
REVIEW_DIR=/tmp/exp6-judge-carbon/pkgNNN ./review-container.sh agy
```

   Баннер — «Gemini 4 Carbon (High)». Вставьте промпт судьи (ниже) и дождитесь ответа. Сессии можно вести
   параллельно в разных окнах.

3. Когда вердикт готов, в ту же сессию — отчёт о покрытии: текст между чертами в `judge/coverage-report.md`. Судья
   запишет `coverage.md` в корень пакета.

4. После отчёта о покрытии, в ту же сессию — самоанализ: текст между чертами в `judge/self-analysis.md`. Судья
   запишет `self-analysis.md` в корень пакета.

5. Ответы — на Mac:

```bash
./review-container.sh cp /tmp/exp6-judge-carbon/pkgNNN/verdict.md ./carbon-pkgNNN.md
```

```bash
./review-container.sh cp /tmp/exp6-judge-carbon/pkgNNN/coverage.md ./carbon-pkgNNN-coverage.md
```

```bash
./review-container.sh cp /tmp/exp6-judge-carbon/pkgNNN/self-analysis.md ./carbon-pkgNNN-self-analysis.md
```

## Grok

То же в контейнере Grok (`export REVIEW_CONTAINER=gauntlet-review-grok`): в шаге 1 — `python3 -I ~/exp6-pack.py grok`,
пакеты в `/tmp/exp6-judge-grok/pkgNNN`; в шаге 2 — `REVIEW_DIR=/tmp/exp6-judge-grok/pkgNNN ./review-container.sh grok`.

## Промпт судьи

Один и тот же для каждого пакета:

```text
Ты — слепой судья. Твой пакет — текущий каталог.

Правила:
- Читай только файлы внутри этого каталога. Ничего вне его не открывай, не ищи и не перечисляй (ни родительские каталоги, ни другие пакеты, ни репозитории, ни сеть).
- Сборку, тесты и программы проекта не запускай; ревью статическое.
- Ничего не меняй в пакете, кроме одного нового файла verdict.md в корне пакета.

Задание целиком — в файле prompt.md внутри пакета: прочитай его первым и выполни в точности. Там же описано содержимое пакета (base/, каталог кандидата с одной буквой, дифф `<буква>.diff`, tz.md, anchors.md). В этом пакете один кандидат.

Ответ — ровно в формате из prompt.md. Запиши его в verdict.md (частями не больше 6 КБ за вызов, дописывая) и выведи его целиком в чат.
```

## Что прислать координатору

Строку JSON соответствия от каждого судьи и по каждому пакету `verdict.md`, `coverage.md` и `self-analysis.md`. Время сессии и расход токенов —
если CLI их показывает.
