# Налаштування й структура даних

Як підготувати Mac до роботи з проєктом і як улаштована папка `data/`. Інше описано окремо:

| Що | Де |
| --- | --- |
| Що вміє проєкт, скіли, приватність | [README.md](../README.md) |
| Програмні залежності з версіями | [REQUIREMENTS.md](../REQUIREMENTS.md) |
| Формат файлів даних | [FORMAT.md](FORMAT.md) |
| Що де зберігається (iCloud, Google Drive, `data/`) і правила для скілів | [data/config/storage-map.md](../examples/data/config/storage-map.md) |
| Усі скрипти й команди | [COMMANDS.md](COMMANDS.md) |
| Правила для Claude; коли й чому їх ухвалено | [CLAUDE.md](../CLAUDE.md); [DECISIONS.md](DECISIONS.md) |

## Структура `data/`

Дані вчителя — окремий приватний git-репозиторій, склонований у `data/` (у `.gitignore` коду). Вигаданий повний набір тієї ж структури — `examples/data/`: на ньому працюють тести й публічні evals.

```
data/
  config/        налаштування: teacher.yaml — класи, групи, ID у Мрії, правила; classroom.md — програми кабінету;
                 storage.md, drive-copy.md, storage-map.md — папки й сховища; решта — Мрія, таблиця
                 оцінок, тести (кожен файл описано в FORMAT.md)
  calendar/      календар навчального року: семестри, канікули, вихідні (2026-27.md)
  schedule/      розклад семестру (2026-27-s1.md); назва файлу — ідентифікатор семестру
  exceptions/    винятки з розкладу семестру: скасовані, перенесені, об'єднані, дистанційні уроки
  thematic-plan/<semester>/  КТП на семестр, один файл на паралель (grade-05.md)
  curriculum/    покажчики підручників, зошитів і презентацій
  profiles/      налаштування матеріалів за класами й заголовки
  tracks/<track>/  напрями окремо від основних занять (свої класи, розклад, КТП); скрипти — з ATA_TRACK=<track>
  tests/         реєстр форм Google Forms на семестр
  criteria/      критерії оцінювання (поки порожньо)
  notes/         робочі нотатки: план, пілот, відомі проблеми
  evals/         тестові запити скілів на справжньому середовищі (Мрія, iCloud)
  CLAUDE.md      приватні вказівки для Claude (підключає CLAUDE.md коду)
```

## Налаштування на новому комп'ютері

Перевірено на macOS; кроки нижче — для нього. Інші системи — у кінці розділу. Програмні залежності (і те, чого скрипт не перевіряє: сервіси, конектори claude.ai, Claude in Chrome) — [REQUIREMENTS.md](../REQUIREMENTS.md).

Кожен крок перевіряє `python3 scripts/check_env.py` (у дужках — група в його виводі). Готово, коли він пише `0 required missing`, а попередження лише ті, що свідомо лишаються.

1. **iCloud** (`core`). Увійти тим самим Apple ID, увімкнути iCloud Drive. У Finder: iCloud Drive → `Teaching` → `ai-teaching-assistant-files` → «Зберігати завантаженим», щоб файли були на диску, а не лише в хмарі.
2. **Google Drive** (`drive`). Встановити Google Drive for Desktop і увійти тим самим акаунтом Google. Папка `My Drive/Teaching/ai-teaching-assistant-classroom` з'явиться сама або створиться першим запуском `scripts/drive_sync.py`.
3. **Репозиторії** (`core`, `repo`). Клонувати код у `~/Projects/ai-teaching-assistant`, а приватний репозиторій даних — у його `data/`: `git clone <адреса репозиторію даних> data`. Встановити три hooks: `cp scripts/pre-commit .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit`, `cp scripts/pre-push .git/hooks/pre-push && chmod +x .git/hooks/pre-push` (не дає опублікувати приватне й гілки `backup/*`) і `cp scripts/pre-commit-data data/.git/hooks/pre-commit && chmod +x data/.git/hooks/pre-commit`.
4. **Програми** (`materials`, `render`, `xlsx`). Node.js із пакетами, LibreOffice, poppler, `openpyxl` — `check_env.py` підкаже, що й як встановити. Версії пакетів — у `requirements.txt` (Python: `python3 -m pip install --user -r requirements.txt`) і `package.json` (Node, глобально: `npm install -g` з назвами й версіями звідти).
5. **Доступ Claude Code до папок і сайтів** (`access`). У `.claude/settings.local.json` (не в git, на кожному комп'ютері свій):

   ```json
   {
     "syncClaudeAiPlugins": false,
     "permissions": {
       "additionalDirectories": [
         "/Users/<user>/Library/Mobile Documents/com~apple~CloudDocs/Teaching/ai-teaching-assistant-files",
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

   `syncClaudeAiPlugins: false` — у цьому проєкті не завантажуються плагіни з акаунта claude.ai: скіли тут ідуть із самого репозиторію (`.claude/skills`), а плагін для Cowork повторював би їх, часто старішими. Інші плагіни акаунта в цьому проєкті теж не видно; в інших папках усе як було.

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

   **Колір форми за видом тесту** (один раз на акаунт; без цього форма створюється без кольору виду):
   1. Google Cloud Console, той самий проєкт: APIs & Services → Library → «Google Drive API» → Enable. OAuth consent screen → Data access: додати дозвіл `.../auth/drive.file`.
   2. `python3 scripts/gforms.py login` (новий дозвіл — копіювати шаблони форм, лише файли, створені цим застосунком).
   3. Для кожного виду з `data/config/test-kinds.md`: `python3 scripts/gforms.py template <kind>` — порожня форма-шаблон у `forms/templates/`; у ній «Налаштувати тему» → колір із таблиці, фон — найсвітліший відтінок. На іншому Mac шаблони вже є (ID — у `test-kinds.md`), лише крок 2.
   4. Перевірка: `python3 scripts/gforms.py templates` — у кожного виду `ok`.

   Перемикач «Google Apps Script API» у [script.google.com/home/usersettings](https://script.google.com/home/usersettings) не потрібен (він дає стороннім програмам змінювати проєкти Apps Script; запуск працює без нього) — лишати вимкненим. Після зміни `form_settings.gs` у репозиторії — вставити його в проєкт ще раз і зберегти (нове розгортання не потрібне); `gforms.py` підкаже, якщо версія в проєкті старіша.
7. **Мрія.** Розширення Claude in Chrome; у Мрію вчитель входить сам (ID.GOV.UA).
8. **Cowork.** Завантажити `dist/ai-teaching-assistant.plugin` в акаунт (Settings → Customize → Plugins) і підключити дві папки: репозиторій і iCloud `Teaching/ai-teaching-assistant-files` (у сесії — `$HOME/mnt/Projects--ai-teaching-assistant` і `$HOME/mnt/Teaching--ai-teaching-assistant-files`). Google Drive у Cowork не потрібен: копії робляться на комп'ютері.
9. **Копія поза комп'ютером** (`backup`). Архіви `~/Backups/ai-teaching-assistant/` лежать на тому самому Mac. Щоб вони пережили його поломку чи втрату, під'єднати зовнішній диск і ввімкнути Time Machine: Системні параметри → Загальні → Time Machine → додати диск, **із шифруванням** (в архівах ПІБ і оцінки). Окремо копіювати нічого не треба.

**Що прив'язано до macOS** (на Windows і Linux не перевірено; скрипти Python, дані, Node-скрипти скілів, тести й Cowork від системи не залежать):

| Що | Де | Що змінити для іншої системи |
| --- | --- | --- |
| Папка iCloud: `Library/Mobile Documents/com~apple~CloudDocs/…` | `root_candidates` у `data/config/storage.md` (у [прикладі](../examples/data/config/storage.md) — вигадана `@repo/examples/files`, не iCloud) | Windows: `iCloudDrive/…` у домашній папці. Linux: iCloud немає — інше сховище |
| Папка Google Drive: `Library/CloudStorage/GoogleDrive-*/My Drive/…` | `parent_candidates` у `data/config/drive-copy.md` (у [прикладі](../examples/data/config/drive-copy.md) — вигадана `@repo/examples/drive`, не Google Drive), `find_drive` у [scripts/lib/drive.py](../scripts/lib/drive.py) | Windows: окремий диск `G:\My Drive\…` — навчити `find_drive` абсолютних шляхів |
| Файли iCloud лише в хмарі: `.<ім'я>.icloud`, підказка «Finder → Download Now» | [scripts/lib/storage.py](../scripts/lib/storage.py), [skills/lesson-materials-pack/SKILL.md](../skills/lesson-materials-pack/SKILL.md) | Windows позначає такі файли інакше |
| LibreOffice у `/Applications/LibreOffice.app/…`, програми з `/opt/homebrew/bin` | [scripts/lib/pdf.py](../scripts/lib/pdf.py), [scripts/check_env.py](../scripts/check_env.py), [skills/lesson-core/SKILL.md](../skills/lesson-core/SKILL.md) | Шляхи встановлення для системи |
| Тимчасовий профіль LibreOffice `file://{tmp}/lo` | [scripts/lib/pdf.py](../scripts/lib/pdf.py) | Windows: `Path.as_uri()` замість склеювання рядка |
| Підказки `xcode-select --install`, `brew install …`, версія macOS у звіті, Time Machine (`tmutil`), плагін у `~/.claude/plugins/synced` | [scripts/check_env.py](../scripts/check_env.py) | Підказки й шляхи для системи |
| Команди в скілах для bash/zsh (`export PATH`, `[ -x … ]`, `"$LIB/…"`), виклик `python3` | скіли, зокрема [skills/lesson-core/SKILL.md](../skills/lesson-core/SKILL.md) | Windows: Git Bash або WSL; `python3` там зазвичай `py` |
