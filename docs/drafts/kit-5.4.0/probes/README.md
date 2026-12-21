# Пробы к сверке ревью PR #42

Пробы координатора к `../review-triage.md` и разделу 24 контракта. Каждая берёт набор из бандла рабочей копии,
которую получает первым аргументом, и ничего в ней не меняет. Запуск — из любого каталога:

```bash
python3 -B docs/drafts/kit-5.4.0/probes/f1_card_review_line.py <рабочая копия на голове PR>
```

| Файл | Что показывает | Нужен Gradle |
|---|---|---|
| `f1_card_review_line.py` | строка доказательства в форме карточки 4.14 против `report_check.py` | нет |
| `f3_included_build.py` | `-Pgauntlet.profile` корневой сборки во вложенной сборке | да, `GAUNTLET_E2E=1` |
| `f6_stop_mark_profile.py` | отметка зелёного прогона Stop-хука после `Stop --profile light` | нет |
| `f7_check_profile.py` | `check_profile.py` на байте вне UTF-8 и на пути модуля с `./` | нет |
| `f8_registry_dir.py` | `prose_check.py` при `registry.dir` с `./`, `//` и `/.` | нет |
| `reviewer_form_1.py`, `reviewer_form_2.py` | десять вариантов строки «Осмотрено» против `report_check.py --reviewer` | нет |

Пробе на Gradle нужны переменные среды без хуков набора:

```bash
env -u GAUNTLET_GUARD -u GAUNTLET_STOP_HOOK -u GAUNTLET_TASK_JOURNAL -u GAUNTLET_MODE GAUNTLET_E2E=1 \
  python3 -B docs/drafts/kit-5.4.0/probes/f3_included_build.py <рабочая копия>
```
