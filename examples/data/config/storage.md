---
root_marker: materials            # коренева папка — та, де є ця підпапка
root_candidates: ["@repo/examples/files"]   # приклад: вигадана коренева папка в репозиторії, а не справжня iCloud (шляхи від домашньої папки — у data/)
base_dir: "lessons/{semester}/base/grade-{grade}/lesson-{lesson}"   # матеріал уроку, один на паралель
day_dir: "lessons/{semester}/days/{date}/slot{slots}_grade-{grade}"       # готовий комплект на день
track_dir: "lessons/{semester}/{track}/grade-{grade}/lesson-{lesson}"   # напрям окремо від основних занять (data/tracks/<track>/, ATA_TRACK): одна папка на урок — матеріал уроку, тести, комплект і нотатка на день разом
tests_dir: "lessons/{semester}/base/grade-{grade}/lesson-{lesson}/{test}"   # тест разом із матеріалом уроку: test/ — до уроку, test-unit-N/ — тематичний, у папці останнього уроку теми
family_tests_dir: "family-tests/{semester}/grade-{grade}"   # контрольні тести сімейної форми за семестр — окремо від уроків (рішення вчителя 03.12.2026)
individual_tests_dir: "individual-tests/{semester}/grade-{grade}/{test}"   # індивідуальні тести — окремо від уроків (рішення вчителя 18.12.2026): lesson-NN-<date>/, unit-N-<date>/, semester-<date>/; тест для одного учня — ще _<Surname_Name> наприкінці
test_key_file: "Відповіді_до_тесту.docx"   # файл відповідей у папці тесту
test_results_file: "Результати_тесту.xlsx"  # бали й оцінки учнів у папці тесту (лише iCloud)
test_note_file: "Нотатка_до_тесту.docx"   # нотатка в папці сімейного чи індивідуального тесту: посилання, коментар, результати, відповіді (test_links.py)
slot_separator: "+"               # між номерами уроків у {slots}: slot1+7 — 1-й і 7-й урок
legacy_slot_separators: ["-"]     # роздільники старих папок: їх знаходять, якщо папки з новою назвою немає
topic_max: 40                     # скільки символів теми в назві файлу
materials_dir: materials
textbooks_dir: materials/textbooks          # підручники PDF, один на клас; назва — textbook_name + .pdf (скіл textbook-import)
textbooks_md_dir: "materials/textbooks-md/grade-{grade}"   # підручник у Markdown: файл на параграф і index.md (pdf_to_md.py)
textbook_name: "Інформатика {grade} клас — {authors} ({publisher}, {year})"   # назва підручника: ім'я PDF без .pdf, поле book у Markdown і textbook у покажчику; {authors} — «Й. Ривкінд, Т. Лисенко»
logs_dir: logs
backup_dir: Backups/ai-teaching-assistant   # резервні копії на цьому Mac (backup_lessons.py; шлях від домашньої папки, поза iCloud): records_*.zip — журнал дій, тести, списки, оцінки, копії журналів з Мрії й ЧЖ; lessons_*.zip — lessons/
reports_dir: reports                # звіти .xlsx (mriia-journal-export)
mriia_backup_dir: "backups/mriia/{semester}/{date}"   # копії журналів з Мрії (mriia-grades-backup): експорт .xlsx з ПІБ, оцінками й відвідуванням — лише тут, не в репозиторії й не на Google Drive; після кінця навчального року старі — в Кошик (`mriia_backup.py prune`)
mriia_backup_file: "Журнал_{class}.xlsx"   # файл копії журналу класу в папці дня
journal_backup_dir: "backups/journal/{semester}"   # копії ЧЖ — таблиці journal_<semester> з Google Drive (journal_backup.py): .xlsx з ПІБ, оцінками й відвідуванням — лише тут, не в репозиторії й не на Google Drive; нічого не перезаписується
journal_backup_file: "journal_{semester}_{time}.xlsx"   # файл копії ЧЖ; {time} — коли зроблено, YYYY-MM-DD_HHMMSS
downloads_candidates: ["Downloads", "mnt/Downloads"]   # куди Chrome зберігає завантаження (шляхи від домашньої папки: Mac, Cowork); звідси скрипт забирає експорт
mriia_check_dir: "mriia-check/{semester}"   # документи звірки з Мрією (mriia-check: склад груп, розклад тижня), по семестрах; до 09.12.2026 — mriia-lists-check, до 07.12.2026 — у корені
mriia_check_file: "Звірка_з_Мрією_{date}.docx"   # інструкція адміністратору Мрії зі звірки в mriia_check_dir; {date} — день створення, YYYY-MM-DD
staff_dir: staff                  # списки людей школи з ПІБ (лише iCloud): співробітники й класні керівники
staff_file: "staff_{date}.md"     # знімок списку співробітників на дату (поле as_of); поточний — найновіший
teaching_load_file: "teaching-load_{date}.md"   # хто які предмети в яких класах викладає, за розкладом школи з {date} (class_supervisors.py teachers); поточний — найновіший
students_dir: students            # списки учнів підгруп учителя з ПІБ (лише iCloud), первинне джерело списків для скілів
students_file: "students_{semester}.md"   # один файл на семестр: таблиця класів (підгрупа, учнів) і розділ на клас; без сімейної форми
evacuation_dir: "students/evacuation/{semester}"   # списки учнів, евакуйованих в укриття під час повітряної тривоги, PDF на клас (evacuation_lists.py); перезапуск оновлює змінені
evacuation_file: "Список_евакуйованих_в_укриття_{class}.pdf"   # файл класу в evacuation_dir
evacuation_all_file: "Списки_евакуйованих_в_укриття_усі_класи.pdf"   # усі класи одним файлом для друку, по сторінці на клас (evacuation_dir)
grades_dir: grades                # оцінки учнів з ПІБ (лише iCloud), по файлу на навчальний рік
annual_grades_file: "annual-grades_{school_year}.md"   # річні оцінки учнів за предметами за навчальний рік: рядок на учня (annual_grades.py)
student_cards_dir: "grades/cards/{school_year}"   # картки учнів з річними оцінками, .docx (student_card.py)
student_card_file: "Картка_{class}_{name}.docx"   # картка учня в student_cards_dir; {name} — ПІБ через «_»; перезаписується
class_supervisors_file: "class-supervisors_{school_year}.md"   # класні керівники на навчальний рік (class_supervisors.py)
backup_keep_all_days: 7             # резервні копії кожного з двох видів: копії за стільки останніх днів
backup_keep_minutes: 60             # але з копій, зроблених за одні стільки хвилин (60 — за годину), лише найновіша
backup_keep_days: 60                # і ще по одній (найновішій) на день за стільки днів; старіші видаляються, найновіша копія лишається завжди
print_per_computer: "кабінет"      # колонка «Друк»: по копії на комп'ютер кабінету (classroom.md computers), один раз на урок паралелі
print_per_student: "учень"         # колонка «Друк»: по копії на кожного учня класів уроку (teacher.yaml students)
lesson_plan_template: materials/templates/lesson-notes-template.docx
plan_template: materials/templates/mriia-plan-template.xlsx   # порожній шаблон КТП з Мрії (data/config/mriia.md)
plan_dir: "mriia-plan-import/{semester}"        # заповнені шаблони КТП для імпорту в Мрію (до 09.12.2026 — thematic-plan/)
track_plan_dir: "mriia-plan-import/{semester}/{track}"   # заповнені шаблони КТП напряму (ATA_TRACK), окремо від основних
plan_file: "mriia-plan-import_grade-{grade}.xlsx"   # {grade} — дві цифри; до 09.12.2026 — КТП_<grade>_клас.xlsx
updated: 2026-12-29
---

# Де лежать матеріали

Єдине місце, де задано шаблони шляхів і назви файлів для скриптів. Що це за папки, що в них можна класти і правила для обох сховищ — `data/config/storage-map.md` (кожна папка звідси має там рядок). Усі шляхи — відносно кореневої папки. Копії готових комплектів на Google Drive (для класу й поширення) — `data/config/drive-copy.md`; основне місце лишається тут. Правило назв: папки й робочі файли англійською, файли, які можна поширювати, українською. Зміни діють на нові комплекти; вже створені автоматично не переносяться.

| Артефакт | Назва | Файл | Місце | Друк |
| --- | --- | --- | --- | --- |
| day_note | Нотатка на день | 00_day_note.docx | date | |
| teacher_note | Нотатка для вчителя | 00_teacher_note.docx | day | |
| sources | Джерела | sources.md | base | |
| lesson | Матеріал уроку | lesson.md | base | |
| pack | Паспорт комплекту | pack.md | base | |
| presentation | Презентація | class/Презентація_{topic}.pptx | day | |
| flashcards | Флеш-картки | class/Флеш-картки.pptx | day | |
| print_cards | Паперові картки | class/Паперові_картки.docx | day | |
| practice | Практичне завдання | class/Практичне_завдання.docx | day | кабінет |
| practice_key | Відповіді до практичного завдання | teacher/Відповіді_до_практичного_завдання.docx | day | |
| presenter_notes | Текст для презентера | teacher/Текст_для_презентера.docx | day | |
| lesson_plan | Конспект уроку | teacher/Конспект_уроку.docx | day | |
| study_notes | Опорний конспект | mriia/Опорний_конспект.html | day | |
| homework | Домашнє завдання | mriia/ДЗ_опис.txt | day | |
| homework_file | Файл до домашнього завдання | mriia/Домашнє_завдання.docx | day | |
| assessment | Тематична робота | class/Тематична_робота.docx | day | учень |
| assessment_key | Відповіді до тематичної роботи | teacher/Відповіді_до_тематичної_роботи.docx | day | |
| gforms_test | Тест у Google Forms |  |  | |
| print_lesson | Друк до уроку | 00_Друк.pdf | day |  |
| test_links | Тести до уроку | test/Тести_до_уроку.docx | day | |
| test_board | Тест на дошку | class/Посилання_на_тест.pdf | day | |
