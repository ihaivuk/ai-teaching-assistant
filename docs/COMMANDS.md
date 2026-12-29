# Команди

Усі скрипти проєкту: що запускати й для чого. Точні параметри, поля відповіді й коди виходу — у тексті на початку самого скрипта (`sed -n 1,40p scripts/<name>.py`) і в скілі, який ним користується. Правила роботи — [CLAUDE.md](../CLAUDE.md), формат даних — [FORMAT.md](FORMAT.md).

- Запускати з кореня репозиторію: `python3 scripts/<name>.py …`. Нижче — лише частина після `python3 scripts/`.
- Дані — з `data/` або з папки в `ATA_DATA` (`ATA_DATA=examples/data` — вигадані).
- Напрям `data/tracks/<track>/` — та сама команда з `ATA_TRACK=<track>` попереду: `ATA_TRACK=patronage python3 scripts/prepare_day.py status 2026-12-02` бачить лише його заняття.
- Довідки `--help` більшість скриптів не має, а `backup_lessons.py`, `build_plugin.py`, `run_tests.py` і `validate.py` без параметрів одразу працюють.
- Нова команда — рядок сюди разом зі зміною коду (`tests/test_docs.py` перевіряє, що тут є кожен скрипт).

## Уроки, класи, день

```bash
lessons.py on 2026-11-09 [--json]        # уроки дня з темами й матеріалами
lessons.py class 9-Б                     # усі уроки класу в семестрі (сьогоднішньому; інший — --semester 2026-27-s2)
profiles.py 5-В [--json]                 # підсумкові налаштування матеріалів для класу
profiles.py paths 5-В 9                  # матеріал уроку й папки днів цього уроку
profiles.py day 2026-11-09               # папки дня в порядку розкладу
profiles.py menus [LibreOffice Writer]   # звірені вчителем кроки меню (data/config/menus.md)
lo_ui.py find fontwork [--program "LibreOffice Writer"]   # де в меню й діалогах LibreOffice ця назва (reference/libreoffice/)
lo_ui.py check "LibreOffice Writer" "Формат → Абзац... → вкладка «Вирівнювання»"   # чи справжні назви кроків
```

## Комплекти уроків

```bash
prepare_day.py status 2026-11-09         # що готово на день, що зібрати чи скопіювати
pack_check.py <class> <lesson> <date>     # перевірка папки дня
publish_prep.py <date> [<class>]         # що можна публікувати в Мрію й що заважає
print_day.py 2026-11-20 [--dry-run]      # 00_Друк.pdf у папці кожного уроку: що друкувати, з копіями
drive_sync.py 2026-11-23 [2026-11-27] [--dry-run]   # копії готових комплектів дня, списків евакуйованих в укриття, нотаток і карток індивідуальних та сімейних тестів семестру на Google Drive (iCloud -> Drive)
```

## Тести Google Forms

```bash
quiz.py brief|check|key ...              # тест для Google Forms (скіл lesson-gforms-test)
gforms.py login|create|file|rename|responses ...   # форма з test.json (і в forms/ на Google Drive), реєстр data/tests/, відповіді; назви й описи форм — шаблони в data/config/test-kinds.md
gforms.py close|reopen <test.json>       # закрити тест (не приймає відповідей, для всієї паралелі) чи відкрити знову
gforms.py status|describe|repair ...     # усі тести семестру: що не так і чим виправити; опис форми за видом; form.json з живої форми
gforms.py template <kind>|templates      # шаблони форм з кольором виду тесту (види — data/config/test-kinds.md)
test_grading.py prepare|open|apply|analyse|report|confirm ...   # бали, оцінки, ШІ, час, списування; .xlsx в iCloud (аналіз рахує test_analysis.py, окремо не запускається)
test_links.py day 2026-12-08 | lesson 9 20 | test <test.json> [--replace] [--dry-run]   # test/Тести_до_уроку.docx і class/Посилання_на_тест.pdf (коротке посилання для дошки) у папці уроку з поточним чи тематичним тестом; Нотатка_до_тесту.docx у папці сімейного чи індивідуального: посилання, коментар, результати, відповіді
short_links.py make <url> [--grade N] [--title T] [--dry-run] | show <url> | list   # коротке посилання tinyurl.com/inf<grade><digits> на будь-що на Google Drive (реєстр data/short-links.md, налаштування data/config/short-links.md); для тестів уроку робить test_links.py
```

## Журнал: ЧЖ і Мрія

Файли з ПІБ — лише в тимчасовій папці розмови (scratchpad).

```bash
journal_fill.py source|roster|plan|verify ...      # оцінки й «н» з таблиці journal_<semester> в Мрію (скіл mriia-journal-fill)
journal_fill.py pull|pull-verify ...               # навпаки: позначки, що є лише в Мрії, — у порожні клітинки таблиці (той самий скіл)
journal_fill.py plan ... --thematic [--absent-too] # тематичні: колонки, яких бракує, і оцінки в них (скіл mriia-thematic-fill)
journal_fill.py thematic-calc <src.json>           # тематичні, яких бракує в таблиці, за правилом Мрії (числом; ручні лишаються)
semester_grades.py calc|check-table|plan|replace|merge|steps ...   # тематичні, яких бракує, і семестрові: у ЧЖ, потім у Мрію; «має вийти N» — --want, окрема клітинка — --set (скіл mriia-semester-grades)
journal_blocks.py src.json grades.json --date YYYY-MM-DD --text    # блоки аркуша класу в journal_<semester>: звірка з висновком і стан внесення (скіли mriia-groups-check, mriia-check)
journal_check.py expect|report ...                 # звірка журналів Мрії (скіл mriia-journal-export)
journal_check.py timetable ids|report ... [--today D]   # чи стоять уроки поточного тижня в Мрії на своїх місцях, з парністю тижнів (скіли mriia-timetable-check, mriia-check)
online_lessons.py expect|plan 2026-12-01 [2026-12-05] [--mriia state.json]   # дистанційні уроки: дані й що змінити в Мрії (скіл mriia-online-lessons)
plan_export.py 11 [--semester 2026-27-s2] [--dry-run]   # КТП у шаблоні Мрії для імпорту (скіл mriia-plan-builder)
```

## Резервні копії

```bash
mriia_backup.py plan|take|status|list|prune ...    # копії журналів з Мрії (експорт .xlsx) в iCloud; prune [--yes] — старі в Кошик після кінця навч. року (скіл mriia-grades-backup)
journal_backup.py take <export.xlsx> | list        # копія ЧЖ (таблиці journal_<semester>) в iCloud, якщо таблиця змінилася; експорт завантажує скіл (mriia-journal-fill, крок 1)
backup_lessons.py [records|lessons] [--list]       # копії поза iCloud (якщо щось змінилося): records — журнал дій, тести, списки, оцінки, журнали; lessons — комплекти. Сама — після prepare_day.py record, mriia_backup.py take і journal_backup.py take
```

## Учні, класи, співробітники

```bash
students.py list | class 5-В                       # списки підгруп учителя (iCloud students/), первинне джерело списків учнів
class_supervisors.py class 9-В|person <name>|list [--year 2026-27]   # класний керівник класу й навпаки, зі списків в iCloud staff/ (скіл class-supervisors)
class_supervisors.py teachers 5-Г [англійську]     # хто що викладає в класі, за розкладом школи (staff/teaching-load_<date>.md)
annual_grades.py student <name>|class 9-Б [--now]|years [--year 2025-26]   # річні оцінки учня чи класу з iCloud grades/ (скіл student-annual-grades)
annual_grades.py roster [9-В]                      # підгрупи вчителя цього семестру з торішніми річними (скіл my-students-annual)
annual_grades.py stats 9-Б|9|all [--subject інформатика]   # рівні, середній бал, успішність, якість (скіл annual-grades-stats)
annual_grades.py attention 7-А|all [--subject S] [--low 3 --missed 80 ...]   # учні, що потребують уваги (скіл students-attention)
student_card.py <name> [--class 7-А] [--no-absences] [--dry-run]   # картка учня з річними, .docx в iCloud grades/cards/ (скіл student-card)
evacuation_lists.py status | build [5-В ...] [--force] [--dry-run]   # списки евакуйованих в укриття, PDF на клас; перезапуск оновлює змінені й копіює на Google Drive (скіл evacuation-lists)
```

## Підручники й презентації

```bash
textbook_import.py status|check|plan|run ...       # підручник: PDF, Markdown і покажчик одним способом (скіл textbook-import)
textbook_index.py "<iCloud>/materials/textbooks-md" data/curriculum          # покажчики підручників
presentations_index.py "<iCloud>/materials/presentations" data/curriculum    # покажчики презентацій
pdf_to_md.py <book.pdf> <out_dir> [--grade 05] ... # підручник у Markdown; зазвичай його запускає textbook_import.py
```

## Перевірки й розробка

```bash
validate.py                                        # перевірка даних (основні заняття й усі напрями)
run_tests.py [test_lessons ...]                    # усі тести, кілька модулів одночасно (або лише названі модулі)
names_check.py [--staged]                          # чи немає ПІБ учнів у data/ (списки — з iCloud; виводить лише місця й ініціали)
public_check.py [--staged | FILE...]               # чи немає приватного в тому, що йде в публічний репозиторій (у pre-commit і pre-push hook — сам)
check_env.py                                       # чи готовий цей комп'ютер: інструменти, пакети, iCloud, hook, копії, плагін
eval_runs.py status [<skill>] [--json]             # тестові запити скілів: коли й на якій версії пройдено востаннє, що треба пройти знову
eval_runs.py record <skill>/<case> pass|fail [<grader> ...] [--where code|cowork|eval] [--place public|private] [--model M] [--note "..."]   # записати прогін у data/evals/RUNS.md; після fail — які graders не пройдено
build_plugin.py [--check]                          # перевірити скіли й зібрати dist/ai-teaching-assistant.plugin
mriia_write_guard.py                               # hook Claude Code: зупиняє прямі запити на запис із JavaScript у браузері; вручну не запускається
```
