# Requirements

The software the project depends on: external services and platforms, apps, command-line tools and libraries, without which it does not work. Only software is listed here. Files and folders are described in `data/config/storage-map.md`, the setup of a Mac (accounts, sign-ins, folder access, the git hook) in `docs/SETUP.md`, section «Налаштування на новому комп'ютері».

Versions of the packages to install: `requirements.txt` (Python) and `package.json` (Node). They also let GitHub warn about vulnerable versions.

Each entry says why it is needed, what it is used for, what it is required for (the whole project, or the skills and scripts that do not work without it) and how it is checked. `python3 scripts/check_env.py` checks what can be checked on the Mac (**Check** names its group); *by hand* means a script cannot check it.

Rules:

- A new dependency is added here first, in the same change that starts using it, and to `check_env.py` when a script can check it.
- A dependency that is no longer needed is removed here and in `check_env.py`.

## Services and platforms

### iCloud Drive

Required for: the whole project. Check: `core`.

- **Why:** the file sync service of the main storage. It keeps the project's files outside the repository the same on every Mac of the teacher and gives Cowork the same folder.
- **Used for:** reading and writing every project file that is not in the repository.

### Google Drive

Required for: `drive_sync.py`, `gforms.py`, `mriia-journal-fill`, `mriia-thematic-fill`, `mriia-semester-grades`, `mriia-check`, `mriia-groups-check`, `lesson-gforms-test`. Check: `drive`.

- **Why:** the helper storage: the classroom computer and sharing with students and colleagues work through it, and Google files (Sheets, Forms) live only there.
- **Used for:** copies of files from iCloud, the Google Sheets and Google Forms the skills work with.

### Google Forms API

Required for: `gforms.py` (`lesson-gforms-test`). Check: `forms`.

- **Why:** the only way for a program to create a form and read its responses; the claude.ai connectors do not cover Google Forms. The API needs an OAuth client («Desktop app») in the teacher's own Google Cloud project with the Forms API enabled. The app stays in Testing mode, so Google does not have to review it, but the sign-in expires every 7 days. Only two permissions: edit forms and read responses.
- **Used for:** `gforms.py login`, `create` (a quiz form with points, correct answers and sections, published), `responses` (students' answers for grading), `close` and `reopen` (stop or resume accepting responses).

### Google Apps Script API

Required for: the form settings of `gforms.py` (`create`, `settings`); without it the form is still made and the settings are set by hand. Check: `forms`.

- **Why:** the Forms API cannot shuffle the question order, forbid editing after submit or hide the link to answer again; FormApp in Apps Script can. The code (`scripts/apps_script/`) runs in the teacher's own Apps Script project, linked to the same Google Cloud project as the OAuth client and deployed as an API executable for the teacher only; the Apps Script API is enabled in that Cloud project (the «Google Apps Script API» switch in the Apps Script user settings stays off: running a function does not need it). One more permission in the sign-in: FormApp access to forms.
- **Used for:** `gforms.py` calls `applyFormSettings` for each new form before publishing it, and for older forms with `gforms.py settings`.

### Google Drive API

Required for: the form colour of `gforms.py create` (copies of the form templates); without it the form is still made and its colour is set by hand. Check: `forms`.

- **Why:** neither the Forms API nor Apps Script sets the theme (colour) of a form, but a copy of a form keeps it. `gforms.py` copies the empty template of the test kind (`data/config/test-kinds.md`) with `files.copy`. Enabled in the same Google Cloud project as the OAuth client. One more permission in the sign-in: `drive.file` — only the files this app made (the templates and their copies), nothing else in the Drive.
- **Used for:** `gforms.py template <kind>` (the template is made with the Forms API; the Drive API checks it), `templates` (whether each template can be copied) and `create`.

### Mriia, `school.mriia.gov.ua`

Required for: all `mriia-*` skills. Check: by hand.

- **Why:** the school's official e-journal, where lesson topics, homework, study notes, grades and attendance must end up. The teacher signs in with ID.GOV.UA personally; Claude never enters passwords or codes.
- **Used for:** reading (only GET requests to `/api/v2`) for day briefs and checks; writing through the site's interface after a preview and the teacher's «так»; journal exports.

### TinyURL, `tinyurl.com`

Required for: short links to things on Google Drive (`short_links.py`; now used by `test_links.py` for the lesson and unit tests of a day); without it the documents are still made, the board file waits for the short link. Check: by hand (open a short link on a classroom computer).

- **Why:** students type links from the board (now the link of a Google Forms test) on the classroom computers; the form link is far too long for that. `forms.gle` links have random mixed-case codes, and is.gd shows a warning page before Google Forms; TinyURL redirects straight to the form and takes a chosen alias. Its `api-create.php` needs no account.
- **Used for:** one short link per URL, `tinyurl.com/inf<grade><digits>` (`alias` in `data/config/short-links.md`, registry `data/short-links.md`), checked to redirect to the URL before it is saved. Only links to Google Drive, Docs and Forms. TinyURL receives only the link, never names or answers. Links cannot be changed or deleted; a free service without guarantees, so the full link stays next to it (e.g. in the tests document).

### GitHub Pages of this repository

Required for: the Viber links in the draft journal (`viber_link` in `data/config/teacher.yaml`, field `viber` of `class_supervisors.py`, the class rows of the family form sheet); without it the numbers are still there as text. Check: by hand (open `viber_link` with a test number in a browser).

- **Why:** Google Sheets accepts only http(s) links, not `viber://`, and Viber has no https link that opens a chat by number. The page `pages/viber/` takes the number from the part after `#` (which never reaches a server) and goes on to `viber://chat`. A service of our own instead of a third-party redirect (`viber.click`, hosted in Russia, is blocked in Ukraine).
- **Used for:** publishing `pages/` (only that folder) with `.github/workflows/pages.yml` on a push to `main`; the Pages source of the repository is «GitHub Actions».

### Claude platform: claude.ai account, Claude Code, Cowork, the plugin

Required for: the whole project. Check: `account`.

- **Why:** the skills are instructions for Claude and run only in Claude apps signed in to this account. Cowork gets the skills from the plugin `ai-teaching-assistant` uploaded to the account.
- **Used for:** every skill.

### claude.ai connector Google Drive

Required for: `mriia-journal-fill`, `mriia-thematic-fill`, `mriia-semester-grades`, `mriia-check`, `lesson-gforms-test`. Check: by hand.

- **Why:** a Google Sheet is not a file on disk: its cells can be read only through Google, as an .xlsx export. The connector does that in Cowork too, where Google Drive for Desktop is not available.
- **Used for:** exporting a Google Sheet as .xlsx, finding a file by title, moving a replaced form to the trash.

### claude.ai connector Google Sheets

Required for: `mriia-check`, `mriia-groups-check`, `mriia-timetable-check`, `mriia-journal-fill`. Check: by hand.

- **Why:** writing values and formatting into a Google Sheet needs the Sheets API; the Drive connector only reads and exports.
- **Used for:** updating cells and their formatting in a Google Sheet.

## Apps on the Mac

### macOS

Required for: the whole project. Check: `core` (the version is in the report).

- **Why:** the project is tested only on macOS. The storage paths (`Library/Mobile Documents`, `Library/CloudStorage`), the LibreOffice location, the Homebrew folders and the iCloud placeholder files are macOS ones.
- **Used for:** everything. What to change for another system: docs/SETUP.md, table «Що прив'язано до macOS».

### Claude desktop app (Cowork)

Required for: the whole project. Check: `account`.

- **Why:** this is how the teacher uses the skills day to day, without a terminal. Cowork runs the skills' commands in the folders connected to it: the repository and the iCloud root.
- **Used for:** preparing lessons and tests, grading tests, day briefs, publishing to Mriia.

### Claude Code (in the terminal or the VS Code extension)

Required for: `gforms.py`, `drive_sync.py`, work on the repository. Check: `access`.

- **Why:** some steps need the Mac itself — the Google Forms sign-in and the Google Drive for Desktop folder, which Cowork does not see. Changes to data, scripts and skills are also made here.
- **Used for:** creating forms and fetching responses, copying to Google Drive, development, commits.

### Google Drive for Desktop

Required for: `drive_sync.py`, `gforms.py create` and `file`. Check: `drive`.

- **Why:** it turns the Google Drive storage into an ordinary folder on the Mac, so scripts copy and move files with plain file operations — without Google keys and without access to the whole Drive. The Forms API has no folder parameter, so this is also how a new form gets into its folder.
- **Used for:** `drive_sync.py` (copies from iCloud), `gforms.py` (moving a new form out of the My Drive root).

### Google Chrome with the Claude in Chrome extension

Required for: all `mriia-*` skills that read or write Mriia. Check: by hand.

- **Why:** Mriia has no API for writing, and its pages and data are available only in the teacher's own session, which only the browser has.
- **Used for:** reading Mriia pages and data; publishing study notes, homework and files; entering grades and attendance; journal exports.

### LibreOffice (`soffice`)

Required for: `pack_check.py`, `print_day.py`, `evacuation_lists.py`, `student_card.py`, the board file of `test_links.py`, `lesson-*` skills. Check: `render`.

- **Why:** generated documents and presentations must be checked as they will look on paper and on screen; LibreOffice converts them to PDF without opening a window. The classroom computers use LibreOffice too, so this is what students will see.
- **Used for:** real rendering and page counts (`pack_check.py`), print files (`print_day.py`), evacuation lists (`evacuation_lists.py`), the board file with the short links of the tests (`test_links.py`), student cards in `.docx` (`student_card.py`), previews of slides and documents in the `lesson-*` skills.

### LibreOffice with the classroom language pack on Ubuntu (for `lo_ui.py dump` only)

Required for: rebuilding the LibreOffice interface reference (`lo_ui.py dump`), when the classroom LibreOffice version changes; `lo_ui.py find` and `check` read the reference in the repository and need nothing. Check: by hand (not on the Mac).

- **Why:** the menu and dialog texts of the reference must be the ones students see, so they are read from the program's own files: the menu and dialog structure (`share/config/soffice.cfg`) and the language pack (registry and gettext catalogs) of the classroom version. A Linux installation keeps them as plain files; the version must match `classroom.md`.
- **Used for:** `lo_ui.py dump` on Ubuntu (the classroom OS, or a cloud session) with `libreoffice`, `libreoffice-l10n-uk`, `libreoffice-base` and `libreoffice-report-builder` of the classroom version.

## Command-line tools and libraries

### Python 3.9 or newer

Required for: the whole project. Check: `core`.

- **Why:** all scripts are Python. They use the standard library only (except `openpyxl`), so nothing else has to be installed; 3.9 is the oldest version with everything they use (for example `zoneinfo`).
- **Used for:** every script in `scripts/`.

### `openpyxl`

Required for: `test_grading.py`, `plan_export.py`, `journal_fill.py`, `journal_check.py`, `mriia_backup.py`, `journal_backup.py`, `mriia-check`, `mriia-groups-check`. Check: `xlsx`.

- **Why:** the only third-party Python package; .xlsx is the format of Mriia's exports and templates, of Google Sheets exports and of the reports for the teacher.
- **Used for:** reading and writing .xlsx files in these scripts.
- **Install:** `python3 -m pip install --user -r requirements.txt` (the version range is there).

### `git`

Required for: the whole project. Check: `core`, `repo`.

- **Why:** the repository is the source of truth; its history makes every change reviewable and reversible.
- **Used for:** commits (on the teacher's request), the pre-commit hook, the commit hash written into the Mriia action log.

### Node.js (`node`) with global npm packages `docx`, `pptxgenjs`, `react`, `react-dom`, `react-icons`, `sharp`

Required for: `lesson-slides`, `lesson-practice`, `lesson-notes`, `lesson-materials-pack`, `quiz.py key` (`lesson-gforms-test`). Check: `materials`.

- **Why:** lesson files are generated by JavaScript libraries (renderers in `lesson-core` and `lesson-slides`): `docx` writes Word documents, `pptxgenjs` writes presentations, `react`, `react-dom` and `react-icons` draw icons for slides, `sharp` turns them into images. The `.js` files of `mriia-*` skills run in the browser; Node runs only their tests (`tests/js/`, no packages needed; without Node these tests are skipped).
- **Used for:** presentations, cards, practice sheets, lesson plans, notes, homework files, answer keys.
- **Install:** globally, with the versions of `package.json` (`dependencies`): `check_env.py` prints the `npm install -g` command for what is missing. Not `npm install` in the repository: the skills load the packages from `npm root -g`.

### poppler: `pdfinfo`, `pdftoppm`, `pdfunite`, `pdftotext`

Required for: `pack_check.py`, `print_day.py`, visual checks in `lesson-core`, `lesson-content`, `mriia-check`; `pdftotext` — `pdf_to_md.py`. Check: `render` (`pdftotext` by hand).

- **Why:** quick work with PDF files without opening them: page counts, page images, joining files, text.
- **Used for:** `pdfinfo` — page counts (`pack_check.py`, `evacuation_lists.py` and `test_links.py`, which also read the PDF keywords); `pdftoppm` — page images for visual checks; `pdfunite` — joining files to print (`print_day.py`, the file of all classes of `evacuation_lists.py`); `pdftotext` — text of a PDF for `pdf_to_md.py`.
