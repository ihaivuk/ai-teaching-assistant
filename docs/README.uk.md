# ai-teaching-assistant — опис українською

Два репозиторії: цей — код скілів Claude, скрипти, тести й вигадані приклади даних (публічний); дані навчального процесу вчителя — окремий приватний репозиторій, склонований у `data/` (у `.gitignore` коду). Дані — джерело правди; Мрія (school.mriia.gov.ua) — місце публікації результатів і звірки, не джерело даних.

> **Неофіційно.** Скіли `mriia-*` працюють з веб-інтерфейсом і недокументованими внутрішніми запитами Мрії, які можуть змінитися будь-коли. Проєкт не пов'язаний із Мрією чи МОН. Використовуйте лише зі своїм обліковим записом вчителя й на власний ризик.

## Структура

```
data/            ДАНІ ВЧИТЕЛЯ — окремий приватний git-репозиторій (у .gitignore; приклад — examples/data/)
  config/        teacher.yaml — класи, групи, ID у Мрії, правила; classroom.md — програми кабінету;
                 storage.md — структура папок і назви файлів комплектів;
                 drive-copy.md — копії готових комплектів на Google Drive;
                 storage-map.md — карта сховищ (iCloud, Google Drive) і правила, що де лежить
  calendar/      календар навчального року: семестри, канікули, вихідні (2026-27.md)
  schedule/      розклад семестру (2026-27-s1.md); назва файлу — ідентифікатор семестру
  exceptions/    винятки з розкладу семестру: скасовані, перенесені, об'єднані уроки
  thematic-plan/<semester>/  КТП на семестр, один файл на паралель (grade-05.md)
  curriculum/    покажчики підручників, зошитів і презентацій
  profiles/      налаштування матеріалів за класами й заголовки
  criteria/      критерії оцінювання (поки порожньо)
  notes/         робочі нотатки: план, пілот, відомі проблеми
  evals/         тестові запити скілів на справжньому середовищі (Мрія, iCloud)
  CLAUDE.md      приватні вказівки для Claude (підключає CLAUDE.md коду)
examples/data/   вигаданий повний набір даних тієї ж структури: на ньому тести й публічні evals
docs/            FORMAT.md — формат файлів даних; цей опис
reference/       довідник інтерфейсу LibreOffice мовою кабінету (згенерований; тексти LibreOffice — під MPL-2.0)
skills/          скіли Claude (кожен у своїй папці зі SKILL.md; evals/ — тестові запити)
scripts/         скрипти: дати й уроки, папки комплектів, перевірки, публікація, плагін
tests/           тести скриптів
.claude-plugin/  маніфест плагіна для claude.ai / Cowork (архів збирає scripts/build_plugin.py у dist/)
```

## Що де зберігається поза репозиторієм

Сховища — дві кореневі папки: `ai-teaching-assistant` в iCloud Drive (основне) і `ai-teaching-assistant-classroom` на Google Drive (допоміжне: кабінет, поширення учням і колегам, таблиця `journal_<semester>`, форми тестів; цілком не поширюється — лише окремі папки чи файли за потреби). Де вони лежать, не фіксовано; фіксована їхня внутрішня структура. Карта папок і правила для скілів — [data/config/storage-map.md](../examples/data/config/storage-map.md); коротко (поточне розміщення):

| Що | Де |
| --- | --- |
| Підручники, робочі зошити (PDF), зразки презентацій | iCloud Drive: `Teaching/ai-teaching-assistant/materials/` |
| Підручники в Markdown (по файлу на параграф) | iCloud Drive: `Teaching/ai-teaching-assistant/materials/textbooks-md/grade-NN/` (створює `scripts/pdf_to_md.py`) |
| Шаблон конспекту уроку | iCloud Drive: `Teaching/ai-teaching-assistant/materials/templates/lesson-notes-template.docx` |
| Готові комплекти до уроків | iCloud Drive: `Teaching/ai-teaching-assistant/lessons/` |
| Копії готових комплектів для класу й поширення | Google Drive: `My Drive/Teaching/ai-teaching-assistant-classroom/lessons/` (робить `scripts/drive_sync.py`; лише копії, правки — в iCloud) |
| Журнал дій у Мрії | iCloud Drive: `Teaching/ai-teaching-assistant/logs/` |
| Резервні копії комплектів і журналу | `~/Backups/ai-teaching-assistant/` на Mac, поза iCloud |
| Тести для учнів | Google Forms |
| Списки учнів, оцінки, відвідування | лише Мрія |
| Токени, паролі, вхід у Мрію | ніколи не в репозиторії |

## Правила формату даних

Файли мають бути зручними і для людини (перегляд в Obsidian), і для скілів. Повні правила — у [docs/FORMAT.md](FORMAT.md). Коротко:

- YAML-шапка з простими полями + заголовок + таблиці; заголовки колонок і значення — українською.
- Без об'єднаних клітинок, переносів рядків і символу `|` у тексті клітинок.
- Дати в даних — `YYYY-MM-DD`; у матеріалах для людей скіли показують `ДД.ММ.РРРР`.
- У КТП — номери уроків без дат; дати обчислюються з розкладу й календаря.
- Назви файлів і папок — англійською, номери класів двоцифрові (`grade-05`).

## Скрипти

- Код скриптів і скілів — без кирилиці: коментарі, повідомлення й ідентифікатори англійською.
- Українські слова, які потрібні скрипту (позначки парності, типи періодів), задаються в шапці файлів даних, а таблиці читаються за позицією колонок.
- `scripts/lessons.py on <date>` — уроки дня з темами; `scripts/lessons.py class <class>` — усі уроки класу (з урахуванням винятків; семестр — за датою або `--semester`).
- `scripts/profiles.py` — налаштування матеріалів для класу, шляхи до матеріалу уроку й папок дня.
- `scripts/prepare_day.py` — стан комплектів на день (`status`), копії з попередніх днів (`copy`), запис у `pack.md` (`record`).
- `scripts/pack_check.py` — автоматичні перевірки папки дня за вимогами до матеріалів.
- `scripts/publish_prep.py` — що на дату можна публікувати в Мрію і що цьому заважає.
- `scripts/quiz.py` — тест для Google Forms: бриф із профілю класу, перевірка `test.json`, файл відповідей для вчителя (скіл `lesson-gforms-test`).
- `scripts/print_day.py` — PDF для друку до кожного уроку дня (`00_Друк.pdf` у папці уроку): що й скільки копій — за колонкою «Друк» у `storage.md`.
- `scripts/journal_check.py` — звірка журналів Мрії з розкладом, КТП і винятками; звіт і `.xlsx` (скіл `mriia-journal-export`).
- `scripts/pdf_to_md.py` — підручник PDF → Markdown по параграфах (текстовий шар, виправлення старого кодування або сторінки OCR).
- `scripts/textbook_index.py` — покажчики підручників `data/curriculum/textbook-grade-NN.md` (зміст і сторінки, без тексту); запускати після `pdf_to_md.py`.
- `scripts/presentations_index.py` — покажчики зразкових презентацій `data/curriculum/presentations-grade-NN.md`.
- `scripts/validate.py` — перевірка файлів даних: помилки (дані зламані) і попередження; код виходу 1 при помилках.
- `scripts/backup_lessons.py` — zip-копія `lessons/` і `logs/` із датою в `~/Backups/ai-teaching-assistant/` (лише якщо щось змінилося; 30 останніх); її робить і `prepare_day.py record`.
- `scripts/drive_sync.py` — копії готових комплектів дня з iCloud на Google Drive (`ai-teaching-assistant-classroom`) для класу й поширення; змінене на Drive не перезаписує, нічого не видаляє.
- `scripts/check_env.py` — перевірка середовища на Mac: Python 3.9+, git, Node з пакетами, LibreOffice, poppler, `openpyxl`, папки iCloud і Google Drive, доступ Claude Code до них, pre-commit hook, версія плагіна в акаунті; підказує, як встановити відсутнє.
- `scripts/build_plugin.py` — перевірка скілів і збирання плагіна `dist/ai-teaching-assistant.plugin`.
- `tests/` — тести скриптів на стандартному `unittest`, без залежностей: `python3 -m unittest discover -s tests`.
- `scripts/public_check.py` — пошук приватного в публічному репозиторії: пошта, ID і посилання Google, а за наявності `data/` — ПІБ вчителя, ID Мрії, ID таблиці, форми тестів, «сіль», час дзвінків, а також чи не повторює `examples/data` справжніх класів, груп, кількості учнів і розкладу (навіть в інші дні тижня); `--stdin` — для `git log -p`.
- `scripts/pre-commit` — git-hook коду: не пускає коміт із помилками в даних, з тестами, що падають, чи з приватним у файлах коміту. `scripts/pre-commit-data` — hook репозиторію даних (`validate.py`). Встановлення (один раз на кожному комп'ютері): `cp scripts/pre-commit .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit` і `cp scripts/pre-commit-data data/.git/hooks/pre-commit && chmod +x data/.git/hooks/pre-commit`.

## Налаштування на новому комп'ютері

Перевірено на macOS; кроки нижче — для нього. Інші системи — у кінці розділу. Програмні залежності (і те, чого скрипт не перевіряє: сервіси, конектори claude.ai, Claude in Chrome) — [REQUIREMENTS.md](../REQUIREMENTS.md).

Кожен крок перевіряє `python3 scripts/check_env.py` (у дужках — група в його виводі). Готово, коли він пише `0 required missing`, а попередження лише ті, що свідомо лишаються.

1. **iCloud** (`core`). Увійти тим самим Apple ID, увімкнути iCloud Drive. У Finder: iCloud Drive → `Teaching` → `ai-teaching-assistant` → «Зберігати завантаженим», щоб файли були на диску, а не лише в хмарі.
2. **Google Drive** (`drive`). Встановити Google Drive for Desktop і увійти тим самим акаунтом Google. Папка `My Drive/Teaching/ai-teaching-assistant-classroom` з'явиться сама або створиться першим запуском `scripts/drive_sync.py`.
3. **Репозиторії** (`core`, `repo`). Клонувати код у `~/Projects/ai-teaching-assistant`, а приватний репозиторій даних — у його `data/`: `git clone <адреса репозиторію даних> data`. Встановити обидва hooks: `cp scripts/pre-commit .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit` і `cp scripts/pre-commit-data data/.git/hooks/pre-commit && chmod +x data/.git/hooks/pre-commit`.
4. **Програми** (`materials`, `render`, `xlsx`). Node.js із пакетами, LibreOffice, poppler, `openpyxl` — `check_env.py` підкаже, що й як встановити. Версії пакетів — у `requirements.txt` (Python: `python3 -m pip install --user -r requirements.txt`) і `package.json` (Node, глобально: `npm install -g` з назвами й версіями звідти).
5. **Доступ Claude Code до папок і сайтів** (`access`). У `.claude/settings.local.json` (не в git, на кожному комп'ютері свій):

   ```json
   {
     "permissions": {
       "additionalDirectories": [
         "/Users/<user>/Library/Mobile Documents/com~apple~CloudDocs/Teaching/ai-teaching-assistant",
         "/Users/<user>/Library/CloudStorage/GoogleDrive-<account>/My Drive/Teaching/ai-teaching-assistant-classroom"
       ],
       "allow": [
         "ClaudeInChromeDomain(school.mriia.gov.ua)",
         "mcp__claude-in-chrome__tabs_context_mcp",
         "mcp__claude-in-chrome__tabs_create_mcp",
         "ClaudeInChromeDomain(claude.ai)",
         "ClaudeInChromeDomain(drive.google.com)",
         "ClaudeInChromeDomain(script.google.com)",
         "ClaudeInChromeDomain(console.cloud.google.com)",
         "ClaudeInChromeDomain(docs.google.com)"
       ]
     }
   }
   ```

   `allow` — сайти, на яких Claude in Chrome працює без окремого запиту (Мрія, Google Drive, Apps Script); у репозиторії їх немає, щоб клон не давав цього доступу сам.

   Точні шляхи цього комп'ютера `check_env.py` показує в підказці.
6. **Google Forms** (`forms`, для `lesson-gforms-test`). Файли `credentials.json` (клієнт OAuth) і `apps_script.json` (ID розгортання Apps Script) — у `~/.config/ai-teaching-assistant/google/` (перенести з іншого Mac, не через репозиторій), потім `python3 scripts/gforms.py login`.

   **Apps Script для налаштувань форми** (один раз на акаунт; без нього форму створено, але перемішування запитань і заборону редагувати відповіді доводиться ставити вручну):
   1. Google Cloud Console, той самий проєкт, що й клієнт OAuth: APIs & Services → Library → «Apps Script API» → Enable. На головній сторінці проєкту — записати **Project number**.
   2. [script.google.com](https://script.google.com) → New project, назва `ai-teaching-assistant form settings`; файл проєкту з кореня My Drive перенести в `apps-script/` кореня Google Drive (`data/config/storage-map.md`). Project Settings: увімкнути «Show "appsscript.json" manifest file in editor»; у «Google Cloud Platform (GCP) Project» → Change project → Project number з кроку 1.
   3. У редакторі: вміст `Code.gs` замінити на [scripts/apps_script/form_settings.gs](../scripts/apps_script/form_settings.gs), вміст `appsscript.json` — на [scripts/apps_script/appsscript.json](../scripts/apps_script/appsscript.json); зберегти.
   4. Deploy → New deployment → тип «API Executable», Who has access: «Only myself» → Deploy; скопіювати **Deployment ID**.
   5. `python3 scripts/gforms.py apps-script <Deployment ID>`, потім `python3 scripts/gforms.py login` (новий дозвіл — редагування форм через Apps Script).
   6. Перевірка: `python3 scripts/gforms.py settings <test.json>` для вже створеної форми.

   Перемикач «Google Apps Script API» у [script.google.com/home/usersettings](https://script.google.com/home/usersettings) не потрібен (він дає стороннім програмам змінювати проєкти Apps Script; запуск працює без нього) — лишати вимкненим. Після зміни `form_settings.gs` у репозиторії — вставити його в проєкт ще раз і зберегти (нове розгортання не потрібне); `gforms.py` підкаже, якщо версія в проєкті старіша.
7. **Мрія.** Розширення Claude in Chrome; у Мрію вчитель входить сам (ID.GOV.UA).
8. **Cowork.** Завантажити `dist/ai-teaching-assistant.plugin` в акаунт (Settings → Customize → Plugins) і підключити дві папки: репозиторій і iCloud `Teaching/ai-teaching-assistant` (у сесії — `$HOME/mnt/Projects--ai-teaching-assistant` і `$HOME/mnt/Teaching--ai-teaching-assistant`). Google Drive у Cowork не потрібен: копії робляться на комп'ютері.

**Що прив'язано до macOS** (на Windows і Linux не перевірено; скрипти Python, дані, Node-скрипти скілів, тести й Cowork від системи не залежать):

| Що | Де | Що змінити для іншої системи |
| --- | --- | --- |
| Папка iCloud: `Library/Mobile Documents/com~apple~CloudDocs/…` | `root_candidates` у [data/config/storage.md](../examples/data/config/storage.md) | Windows: `iCloudDrive/…` у домашній папці. Linux: iCloud немає — інше сховище |
| Папка Google Drive: `Library/CloudStorage/GoogleDrive-*/My Drive/…` | `parent_candidates` у [data/config/drive-copy.md](../examples/data/config/drive-copy.md), `find_drive` у [scripts/drive_sync.py](../scripts/drive_sync.py) | Windows: окремий диск `G:\My Drive\…` — навчити `find_drive` абсолютних шляхів |
| Файли iCloud лише в хмарі: `.<ім'я>.icloud`, підказка «Finder → Download Now» | [scripts/backup_lessons.py](../scripts/backup_lessons.py), [scripts/drive_sync.py](../scripts/drive_sync.py), [skills/lesson-materials-pack/SKILL.md](../skills/lesson-materials-pack/SKILL.md) | Windows позначає такі файли інакше |
| LibreOffice у `/Applications/LibreOffice.app/…`, програми з `/opt/homebrew/bin` | [scripts/pack_check.py](../scripts/pack_check.py), [scripts/print_day.py](../scripts/print_day.py), [scripts/check_env.py](../scripts/check_env.py), [skills/lesson-core/SKILL.md](../skills/lesson-core/SKILL.md) | Шляхи встановлення для системи |
| Тимчасовий профіль LibreOffice `file://{tmp}/lo` | [scripts/pack_check.py](../scripts/pack_check.py), [scripts/print_day.py](../scripts/print_day.py) | Windows: `Path.as_uri()` замість склеювання рядка |
| Підказки `xcode-select --install`, `brew install …`, версія macOS у звіті, плагін у `~/.claude/plugins/synced` | [scripts/check_env.py](../scripts/check_env.py) | Підказки й шляхи для системи |
| Команди в скілах для bash/zsh (`export PATH`, `[ -x … ]`, `"$LIB/…"`), виклик `python3` | скіли, зокрема [skills/lesson-core/SKILL.md](../skills/lesson-core/SKILL.md) | Windows: Git Bash або WSL; `python3` там зазвичай `py` |

## Робота зі змінами

- Claude робить зміни й коміти на прохання власника; push і pull робить власник.
- Перед кожним комітом pre-commit hook запускає `validate.py`, тести й `public_check.py`; з помилками коміт не проходить. Після кожного пушу те саме на чистому клоні без `data/` робить GitHub Actions (`.github/workflows/tests.yml`, macOS; без LibreOffice й poppler — тести з ними пропускаються). Зміни даних — окремим комітом у `data/` (`git -C data …`).
- Скіли на початку роботи читають актуальні локальні файли. Зміна скіла — підняти його `version`, перевірити тестові запити (`skills/<skill>/evals/` і `data/evals/<skill>/`), зібрати й завантажити плагін.
