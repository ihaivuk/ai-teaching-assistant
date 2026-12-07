---
main_storage: iCloud Drive         # основне сховище: корінь — папка ai-teaching-assistant-files
helper_storage: Google Drive       # допоміжне сховище: корінь — папка ai-teaching-assistant-classroom
share_root: false                  # корінь Google Drive цілком не поширюється; лише окремі папки чи файли за потреби (рішення вчителя 28.11.2026)
verified: 2026-11-28               # коли карту звірено з папками на Mac
updated: 2026-12-07
---

# Сховища проєкту

Проєкт зберігає файли у двох сховищах. Кожне сховище — це одна коренева папка. Де вона лежить, не фіксовано: її можна перенести, і скрипти знайдуть її за полями нижче. Фіксована лише внутрішня структура кореня, описана тут. Усе поза коренями до проєкту не належить.

Точні шаблони шляхів і назв файлів для скриптів задають `storage.md` (iCloud) і `drive-copy.md` (Google Drive), а тут описано, що це за папки, що в них класти і чого не класти. Структура з часом змінюється. Нову папку спершу описують тут (а якщо її пише скрипт, ще й у `storage.md`), а вже потім у коді. `validate.py` перевіряє, що кожна папка з `storage.md` і корінь із `drive-copy.md` мають рядок у цій карті. Після звірки з папками на Mac оновлюють `verified`.

## Сховища

| Сховище | Корінь | Як знаходиться | Роль | Хто бачить |
| --- | --- | --- | --- | --- |
| iCloud Drive | `ai-teaching-assistant-files` | `root_candidates` і `root_marker` у `storage.md`: перша папка з кандидатів, у якій є `materials/`. У Cowork папку підключають під іншою назвою | **Основне**: матеріали, комплекти уроків, тести, журнал дій, копії журналів з Мрії, звіти | лише вчитель |
| Google Drive | `ai-teaching-assistant-classroom` | `parent_candidates` і `folder` у `drive-copy.md`: папка `folder` у першій знайденій батьківській папці Google Drive for Desktop | **Допоміжне**: копії готових комплектів з iCloud для вчительського комп'ютера в кабінеті й поширення учням і колегам; файли, які живуть лише в Google, — таблиця `journal_<semester>`, форми тестів і проєкт Apps Script | вчитель; окремі папки чи файли — тим, кому вчитель їх відкрив |

Назви папок проєкту — `ai-teaching-assistant` із суфіксом ролі: репозиторій коду — без суфікса, сховище iCloud — `-files`, сховище Google Drive — `-classroom`, приватний репозиторій даних на GitHub — `-data`. Резервні копії на Mac — `~/Backups/ai-teaching-assistant/`: копії всього проєкту, тому без суфікса.

Інші місця проєкту — не сховища файлів. Мрія — місце публікації та звірки, теж не сховище.

| Місце | Де | Що там |
| --- | --- | --- |
| Репозиторій | `~/Projects/ai-teaching-assistant` | Дані навчального процесу, скрипти, скіли; без матеріалів з авторським правом і без ПІБ |
| Резервні копії | `~/Backups/ai-teaching-assistant/` | zip-копії `lessons/` і `logs/` з iCloud на цьому Mac (`backup_dir`, `backup_keep_all_days` і `backup_keep_days` у `storage.md`) |
| Тимчасова папка розмови | scratchpad Claude | Файли з ПІБ і оцінками на одну розмову (`mriia-journal-fill`, `mriia-thematic-fill`, `mriia-student-lists-check`) |

## Навчальний рік і семестр

Один формат на весь проєкт: у назвах папок і файлів, у шапках файлів даних, у полях і параметрах скриптів.

| Що | Формат | Приклад | Де вже так |
| --- | --- | --- | --- |
| Навчальний рік | `YYYY-YY` — рік початку й дві останні цифри року кінця | `2026-27` | `data/calendar/2026-27.md` |
| Семестр | `YYYY-YY-sN` — навчальний рік і номер семестру | `2026-27-s1`, `2026-27-s2` | `data/schedule/`, `data/exceptions/`, `data/thematic-plan/`, `data/tests/`, iCloud `lessons/`, `family-tests/`, `thematic-plan/`, `backups/mriia/`, Google Drive `lessons/`, `journal/`, `forms/` |
| Паралель | `grade-NN` — дві цифри | `grade-05`, `grade-11` | `data/thematic-plan/<semester>/`, iCloud `lessons/<semester>/base/`, `family-tests/<semester>/`, Google Drive `forms/<semester>/`, `forms/<semester>/family/` |

Папки по навчальних роках і семестрах мають назву семестру: вона вже містить рік, тож окремої папки року немає. Інших написань («2026-2027», «26-27», «I семестр») у назвах і полях не буває; у тексті для людей рік і семестр пишуть словами.

## Правила

1. **Лише всередині коренів.** Скіли й скрипти пишуть файли проєкту лише в корені сховищ і лише в папки з таблиць нижче. Шляхи беруть зі `storage.md`, `drive-copy.md` чи `profiles.py` і самі їх не складають. Абсолютних шляхів до коренів у скілах і коді немає — лише пошук за полями з таблиці вище.
2. **Поза коренями — не проєкт.** Інший вміст iCloud Drive і Google Drive скіли не змінюють і не беруть як джерело; читати його можна лише за прямим проханням вчителя або у випадках, названих у розділі «Зовнішні джерела». Щоб матеріал став частиною проєкту, його переносять чи копіюють у папку з карти. Проєктне, що зараз лежить поза коренем, — тимчасово: воно в розділі «Не впорядковано» і має бути перенесене.
3. **Основне — iCloud.** Усе, що створюють скіли й скрипти, спершу лягає в iCloud. На Google Drive — лише копії з iCloud (`lessons/`) і те, що може жити лише в Google: таблиці `journal_<semester>` (`journal/`), форми тестів (`forms/`) і проєкт Apps Script (`apps-script/`).
4. **Напрям — лише iCloud → Google Drive.** Копії з Drive не беруться як джерело і назад автоматично не копіюються. Правку, зроблену на Drive, вчитель переносить в iCloud вручну (`drive_sync.py` показує такий файл як конфлікт).
5. **Нове місце — спершу в карту.** Для нового виду файлу, якому немає місця, скіл нічого не створює, а пропонує вчителю рядок у цій карті (і поле в `storage.md` чи `drive-copy.md`); пише лише після згоди.
6. **Корінь iCloud** — лише папки з карти. Корінь Google Drive — лише `README_CLASSROOM.docx`, `lessons/`, `journal/`, `forms/` і `apps-script/`.
7. **ПІБ і оцінки** — лише там, де в колонці «ПІБ і оцінки» стоїть «так», і в тимчасовій папці розмови. Ніколи — у репозиторії, `logs/`, `reports/` і в `lessons/` (ні в iCloud, ні на Google Drive), крім папок тестів у `base/` (і в папках тестів у папці уроку напряму `<track>`).
8. **Що бачать інші.** Корінь Google Drive цілком не поширюється (`share_root: false`). За потреби вчитель відкриває окремі папки чи файли: учням — файли чи папку `class/` уроку, колегам — потрібні уроки. `teacher/` учням не відкривають, `journal/`, `forms/` і `apps-script/` нікому не відкривають (учні отримують посилання на заповнення форми, а не доступ до файлу). Доступи змінює лише вчитель: скіли й скрипти доступів не змінюють.
9. **Нічого не видаляти.** Скіли й скрипти не видаляють файлів у сховищах і без згоди не перезаписують наявного. Старе — в Кошик, лише окремою командою після згоди вчителя (`mriia_backup.py prune --yes`).
10. **Назви.** Папки й службові файли — латиницею, англійською (`lessons/`, `pack.md`, `00_day_note.docx`); файли, які бачать учні й вчитель, — українською (`Практичне_завдання.docx`). Заповнювачі в шаблонах — `<semester>`, `<date>`, `<grade>`.
11. **Новий комп'ютер.** Корінь не знайдено — `check_env.py` і розділ «Налаштування на новому комп'ютері» у `docs/SETUP.md`. Коренів не створювати, крім кореня Google Drive, який створює `drive_sync.py`.

## iCloud Drive: корінь `ai-teaching-assistant-files`

Шляхи — від кореня.

| Шлях | Що зберігається | Хто пише | ПІБ і оцінки | Копія на Drive |
| --- | --- | --- | --- | --- |
| `materials/` | Навчальні матеріали з авторським правом; у репозиторії — лише покажчики `data/curriculum/` | вчитель | ні | ні |
| `materials/textbooks/` | Підручники PDF, один на клас; назва — `textbook_name` зі `storage.md` («Інформатика 7 клас — Й. Ривкінд, … (Генеза, 2024).pdf») | `textbook_import.py` (скіл `textbook-import`) | ні | ні |
| `materials/textbooks-md/grade-<grade>/` | Підручники в Markdown: файл на параграф і `index.md`; `.obsidian/` у `textbooks-md/` — налаштування Obsidian | `textbook_import.py` (через `pdf_to_md.py`) | ні | ні |
| `materials/workbooks/` | Робочі зошити 3–4 класу PDF | вчитель | ні | ні |
| `materials/presentations/<collection>/<lesson>/` | Збірки авторів підручників (папка «NN клас - Автор рік»): презентації, конспекти авторів `.docx`, проєкти Scratch, моделі Blender | вчитель | ні | ні |
| `materials/presentations/_docs-review/<collection>/` | Навчальні програми й календарні планування до збірок (рішення вчителя 22.11.2026) | вчитель | ні | ні |
| `materials/templates/` | Шаблони: конспект уроку `lesson-notes-template.docx`, КТП Мрії `mriia-plan-template.xlsx` | вчитель | ні | ні |
| `materials/tracks/<track>/` | Документи вчителя для напряму (напр. `patronage`): навчальна програма й КТП для школи | вчитель | ні | ні |
| `lessons/<semester>/base/grade-<grade>/lesson-<lesson>/` | Матеріал уроку, один на паралель: `sources.md`, `lesson.md`, `pack.md` | `lesson-content`, `lesson-materials-pack` | ні | ніколи |
| `lessons/<semester>/base/grade-<grade>/lesson-<lesson>/<test>/` | Тест: `test/` — поточний (до уроку), `test-unit-N/` — тематичний (у папці останнього уроку теми), `test-individual-<date>/` і `test-unit-N-individual-<date>/` — індивідуальний, поруч із тестом класу (види — `test-kinds.md`). `test.json`, `Відповіді_до_тесту.docx`, `form.json`; після тесту — `responses.json`, `grading.json`, `Результати_тесту.xlsx` | `lesson-gforms-test`, `gforms.py`, `test_grading.py` | так (відповіді й результати) | ніколи |
| `lessons/<semester>/days/<date>/` | День: нотатка на день `00_day_note.docx` і папки уроків у порядку розкладу | `lesson-materials-pack` | ні | так, коли є уроки в стані `ready` |
| `lessons/<semester>/days/<date>/slot<slots>_grade-<grade>/` | Комплект уроку: `00_teacher_note.docx`, `00_Друк.pdf` і папки `class/`, `teacher/`, `mriia/` | `lesson-*`, `print_day.py` | ні | так, у стані `ready` |
| `lessons/<semester>/days/<date>/slot<slots>_grade-<grade>/class/` | Для учнів і екрана: презентація, практичне завдання, флеш-картки, паперові картки, тематична робота | `lesson-slides`, `lesson-practice` | ні | так; можна давати учням |
| `lessons/<semester>/days/<date>/slot<slots>_grade-<grade>/teacher/` | Для вчителя: конспект уроку, текст для презентера, відповіді до практичного й тематичної | `lesson-notes`, `lesson-slides`, `lesson-practice` | ні | так; учням не давати |
| `lessons/<semester>/days/<date>/slot<slots>_grade-<grade>/mriia/` | Для публікації в Мрії: опорний конспект, опис і файл ДЗ | `mriia-study-notes`, `mriia-homework-task` | ні | так |
| `lessons/<semester>/<track>/grade-<grade>/lesson-<lesson>/` | Напрям окремо від основних занять (`data/tracks/<track>/`, скрипти з `ATA_TRACK=<track>`; напр. `patronage` — педагогічний патронаж): одна папка на урок — `sources.md`, `lesson.md`, `pack.md`, тести, `00_teacher_note.docx`, `00_day_note.docx`, `00_Друк.pdf` і папки `class/`, `teacher/`, `mriia/` | `lesson-*`, `lesson-gforms-test`, `print_day.py` | так (лише в папках тестів) | так, у стані `ready`, без `sources.md`, `lesson.md`, `pack.md` і тестів |
| `family-tests/<semester>/grade-<grade>/` | Контрольний тест сімейної форми навчання за семестр, окремо від уроків (рішення вчителя 03.12.2026): `test.json`, `Відповіді_до_тесту.docx`, `form.json`; після тесту — `responses.json`, `grading.json`, `Результати_тесту.xlsx` | `family-gforms-test`, `gforms.py`, `test_grading.py` | так (відповіді й результати) | ніколи |
| `thematic-plan/<semester>/` | Заповнені шаблони КТП `КТП_<grade>_клас.xlsx` для імпорту в Мрію | `plan_export.py` (`mriia-plan-builder`) | ні | ні |
| `thematic-plan/<semester>/<track>/` | Заповнені шаблони КТП напряму (`ATA_TRACK`), окремо від основних | `plan_export.py` (`mriia-plan-builder`) | ні | ні |
| `logs/` | Журнал дій у Мрії `mriia-actions-YYYY-MM.md`, лише дописувати | `mriia-*` | ні | ні |
| `reports/` | Звіти `.xlsx` звірки журналів Мрії; папка з'являється з першим звітом | `mriia-journal-export` | ні | ні |
| `backups/mriia/<semester>/<date>/` | Копії журналів з Мрії: `Журнал_<class>.xlsx` і `backup.json`; після кінця навчального року — в Кошик | `mriia_backup.py` (`mriia-grades-backup`) | так | ніколи |
| `staff/` | Списки людей школи з ПІБ (`staff_dir`, файли — `staff_file`, `class_supervisors_file`, `teaching_load_file` у `storage.md`); читає `class_supervisors.py` (скіл `class-supervisors`) | вчитель; Claude на прохання вчителя | так (ПІБ) | ніколи |
| `staff/staff_<date>.md` | Список співробітників школи (ПІБ і предмети) — знімок станом на `<date>` (поле `as_of`); поточний — найновіший | вчитель | так (ПІБ) | ніколи |
| `staff/class-supervisors_<school-year>.md` | Класні керівники на навчальний рік; `verified: false` — перенесено з попереднього року, може бути частково не актуалізовано | вчитель | так (ПІБ) | ніколи |
| `staff/teaching-load_<date>.md` | Хто які предмети в яких класах викладає — за розкладом школи по вчителях, що діє з `<date>` (поле `as_of`): таблиця за класами (`columns`) і розшифровка скорочень (`legend_columns`); поточний — найновіший | вчитель | так (ПІБ) | ніколи |
| `mriia-lists-check/<semester>/` | Документи звірки списків груп з Мрією: `Звірка_груп_Мрія_<date>.docx` — інструкція адміністратору Мрії (`lists_check_dir`, `lists_check_file` у `storage.md`); новий — новим файлом з датою, старі не перезаписуються. До 07.12.2026 лежали в корені (рішення вчителя 07.12.2026) | `mriia-student-lists-check` | так (ПІБ) | ніколи |

## Google Drive: корінь `ai-teaching-assistant-classroom`

Шляхи — від кореня. `lessons/` — копії з iCloud (`drive-copy.md`), правити їх в iCloud; `journal/`, `forms/` і `apps-script/` — файли Google, які є лише тут.

| Шлях | Що зберігається | Хто пише | ПІБ і оцінки | Звідки |
| --- | --- | --- | --- | --- |
| `README_CLASSROOM.docx` | Пояснення для тих, хто відкрив папку: що це копії, як знайти урок, що в папці уроку; текст — у `drive-copy.md` | `drive_sync.py` | ні | `drive-copy.md` |
| `lessons/<semester>/days/<date>/` | Нотатка на день `00_day_note.docx` і папки уроків у стані `ready` | `drive_sync.py` | ні | iCloud, та сама папка |
| `lessons/<semester>/days/<date>/slot<slots>_grade-<grade>/` | Комплект уроку з папками `class/` (учням можна давати), `teacher/` (учням не давати), `mriia/`; `base/` не копіюється ніколи | `drive_sync.py` | ні | iCloud, та сама папка |
| `lessons/<semester>/<track>/grade-<grade>/lesson-<lesson>/` | Комплект заняття напряму (`ATA_TRACK`) у стані `ready`, з нотаткою на день: `class/`, `teacher/`, `mriia/`, `00_*`; без матеріалу уроку й тестів | `drive_sync.py` з `ATA_TRACK` | ні | iCloud, та сама папка |
| `journal/<semester>/` | Таблиця оцінок і відвідування `journal_<semester>` (Google Sheet; до 28.11.2026 — «ЖУРНАЛИ»), одна на семестр: журнал ведеться тут, поки в Мрії не налаштовано й не узгоджено списки учнів, уроки та інше, а оцінки згодом переносять у Мрію. Титульний аркуш і аркуш на клас, блоки «Звірка з Мрією» й «Внесення в Мрію». ID — `journal-source.md`, оформлення — `journal-book.md` | вчитель; блоки — `mriia-student-lists-check`, `mriia-journal-fill` | так | лише тут (джерело оцінок і відвідування) |
| `forms/<semester>/grade-<grade>/` | Форми тестів Google Forms паралелі з відповідями учнів (одна форма — на всі класи паралелі). ID форми — `form.json` у папці тесту в iCloud, реєстр — `data/tests/`. Forms API створює форму в корені My Drive; `gforms.py create` (і `file`) одразу переносить її сюди | `gforms.py` (`lesson-gforms-test`) | так (відповіді учнів) | лише тут |
| `forms/<semester>/family/grade-<grade>/` | Форми контрольних тестів сімейної форми навчання з відповідями учнів, окремо від інших тестів (рішення вчителя 03.12.2026). ID форми — `form.json` у папці тесту в iCloud (`family-tests/`), реєстр — `data/tests/` | `gforms.py` (`family-gforms-test`) | так (відповіді учнів) | лише тут |
| `forms/<semester>/<track>/grade-<grade>/` | Форми тестів Google Forms напряму (`ATA_TRACK`, напр. педагогічний патронаж) з відповідями учнів, окремо від основних; реєстр — `data/tracks/<track>/tests/` | `gforms.py` (`lesson-gforms-test`) з `ATA_TRACK` | так (відповіді учнів) | лише тут |
| `forms/templates/` | Порожні форми-шаблони, по одній на вид тесту, з кольором виду (рішення вчителя 07.12.2026). ID — `data/config/test-kinds.md`; `gforms.py create` копіює шаблон виду, копія з'являється тут і одразу переноситься в папку форм тесту. Учням не відкривають, вміст не змінюють — лише колір | `gforms.py template` (колір — вчитель чи Claude в інтерфейсі Forms) | ні | лише тут |
| `apps-script/` | Проєкт Apps Script `ai-teaching-assistant form settings` — налаштування форм, яких немає у Forms API (рішення вчителя 29.11.2026). Код — копія `scripts/apps_script/` з репозиторію (джерело — репозиторій; після зміни вставити знову); `gforms.py` знаходить його за ID розгортання (`~/.config/ai-teaching-assistant/google/apps_script.json`), а не за місцем. Google створює проєкт у корені My Drive; переносить сюди вчитель чи Claude один раз | вчитель (`docs/SETUP.md`, «Google Forms») | ні | репозиторій, `scripts/apps_script/` |

## Зовнішні джерела

Документи вчителя поза сховищами, з яких складено дані репозиторію. Вони лишаються документами вчителя: їх веде вчитель, проєкт у них нічого не пише і не копіює їх у сховища. Читати їх — лише у випадках з колонки «Коли проєкт читає». Для скілів джерело правди — дані репозиторію; розбіжність із зовнішнім джерелом — сказати вчителю, а не виправляти самому.

| Що | Де (Google Drive) | Коли проєкт читає | Що з нього в репозиторії |
| --- | --- | --- | --- |
| Календарне планування на семестр — офіційний документ для школи, Google Doc на паралель | `Teaching/Календарне планування/Календарне планування <рік>/Календарне планування <рік>, <N> семестр/Календарне планування <клас> клас` | складання й оновлення КТП; звірка дат тематичного оцінювання (`journal-book.md`, розділи 8 і 12) | `data/thematic-plan/<semester>/grade-NN.md` (поле `source`) |
| Календарне планування на рік | `Teaching/Календарне планування/Календарне планування <рік>/Календарне планування <рік>, рік/` | складання КТП 2 семестру | — |

Зараз `<рік>` — «2026-2027». Копії цих документів в iCloud (`Teaching/Календарне планування/`) — теж вчителя; джерелом для проєкту вони не є.

Розклад зовнішнього джерела не має: він ведеться лише в репозиторії, `data/schedule/<semester>.md` (рішення вчителя 28.11.2026). Новий розклад семестру пишуть одразу туди.

## Не впорядковано

Тимчасові відхилення від карти, які треба виправити, — таблицею з колонками «Що», «Де зараз», «Що не так»; вирішене прибирають звідси.

Стан на 28.11.2026: відхилень немає (після чистки iCloud і перенесення таблиці журналу й форм у корінь Google Drive).
