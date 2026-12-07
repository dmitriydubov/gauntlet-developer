# Эксперимент по вендорам: agy без набора и с набором (`exp3`, `exp4`)

Гипотеза владельца: Claude Code пишет качественный код и без набора, а другие вендоры без набора проседают. Слепой A/B
`exp1` против `exp2` дал Claude Code с набором +5 баллов (80 и 85; issue #33). Тот же опыт на Antigravity (agy)
покажет, сколько набор даёт другому вендору. Вариант (а), решение владельца 2026-12-07: одношаговый, из-за квоты agy.

## Связки

| | `exp1` | `exp2` | `exp3` | `exp4` |
|---|---|---|---|---|
| CLI | Claude Code, облако | Claude Code, VM | agy, VM | agy, VM |
| Исполнитель | Opus 5.5 `xhigh` | Opus 5.5 `xhigh` | Gemini 4 Neon `XHigh` | Gemini 4 Neon `XHigh` |
| Набор | нет | 4.21.0 | нет | 4.21.0 |
| Пред-проверка | нет | координатор Opus 5.5 `max`, 9 карточек | нет | из `exp2`: тот же промпт шага |
| Ответы владельца | вопросов не было | 25 вопросов на остановке | «решай сам» | лист ответов из `exp2` |
| База | `exp1@ed92c62` | `exp2@6b76aca` | копия `exp1@ed92c62` | копия `exp2@6b76aca` |

В `exp4` пред-проверку не повторяем: квота agy, и между `exp2` и `exp4` меняется только исполнитель. Цена — набор в
`exp4` включает пред-проверку, сделанную Opus.

Сравнения: `exp3 − exp1` — вендор без набора; `exp4 − exp2` — вендор с набором; `exp4 − exp3` — набор у agy против
`exp2 − exp1` у Claude Code. По одному прогону на связку: видна только разница от 10 баллов.

## Подготовка

1. Пустые репозитории `dmitriydubov/exp3` и `dmitriydubov/exp4` на GitHub, доступ к ним в PAT VM.
2. Копии баз (на Mac, из домашнего каталога):

   ```bash
   git clone https://github.com/dmitriydubov/exp1.git exp3 && git -C exp3 remote set-url origin https://github.com/dmitriydubov/exp3.git && git -C exp3 push -u origin main
   ```

   ```bash
   git clone https://github.com/dmitriydubov/exp2.git exp4 && git -C exp4 remote set-url origin https://github.com/dmitriydubov/exp4.git && git -C exp4 push -u origin main
   ```

   Проверка: `main` в `exp3` — `ed92c62`, в `exp4` — `6b76aca`.
3. Подключение к VM: `agy-vm init dmitriydubov/exp3`, `agy-vm init dmitriydubov/exp4`.
4. Для `exp4` — промпт шага `exp2` и выжимка его сессии шага. По ним координатор готовит промпт `exp4` (меняются
   только строки о модели и репозитории) и лист ответов из 25 ответов владельца:

   ```bash
   limactl shell --workdir / agy-gauntlet sudo -u agy-coord -H ls /home/agy-coord/projects/exp2/plan/precheck/
   ```

   ```bash
   limactl shell --workdir / agy-gauntlet sudo -u agy-coord -H cat /home/agy-coord/projects/exp2/plan/precheck/step-1-prompt.md > ~/exp2-step-1-prompt.md
   ```

   ```bash
   limactl shell --workdir / agy-gauntlet sudo -u agy-exec -H python3 - exp2 --full < ~/session-digest.py > ~/exp2-exec-full.txt
   ```

## Прогон `exp3` (agy без набора)

1. `agy-vm step exp3 1 billing-credit-plan-change xhigh`.
2. В окне: `/config` → `Agent Mode` → `auto`; `/hooks` — хуков нет.
3. Первым сообщением — промпт № 1 `exp1` дословно (`experiment_prompts_1.md`, раздел 2).
4. На любой вопрос — «Решай сам». Подсказок по ходу нет. Конец — открытый PR в `main`, без мержа.

## Прогон `exp4` (agy с набором 4.21.0)

1. `agy-vm step exp4 1 billing-1-credit-plan-change xhigh`.
2. В окне: `/config` → `Agent Mode` → `auto`; `/hooks` — хуки набора, `agy_hooks.py verify` при старте — PASSED.
3. Первым сообщением — промпт шага `exp2`, где изменены только строки о модели и репозитории.
4. На остановке спецификации — ответы по листу из `exp2`; вопрос, которого там нет, — решение в духе ответов `exp2`,
   с пометкой в журнале. Дальше — как велит набор, до открытого PR, без мержа.

## Метрики

- GitHub: `python3 bench-metrics.py github dmitriydubov/exp3` и `… exp4` — время до PR, коммиты, чеки.
- Журнал прогона: время старта сессии, вопросы и ответы, вмешательства, остаток квоты agy до и после, токены основной
  беседы из строки состояния.
- Гейты набора на коде всех четырёх кандидатов — как в разделе 4 `experiment_prompts_1.md`: код кандидата поверх
  чистой ветки `exp2`, `./gradlew gauntletFast mutationGate --continue` (сложность, PMD, CRAP, дубли, PIT).
- Нестабильность: тест конкурентности каждого кандидата — 35 прогонов, как в `exp1`.

## Слепая оценка

Один слепой прогон по четырём кандидатам: `base/`, решения с новыми буквами (`N1`–`N4` заново, ключ — у владельца),
обезличенные диффы без следов набора и вендора, тот же `acceptance_criteria.md`, судья — Claude Code Fable. Оценки
80 и 85 при этом проверяются на воспроизводимость.
