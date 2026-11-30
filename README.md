# ai-teaching-assistant

*Replacing myself as a teacher with AI*

Claude skills and Python scripts that take the routine off a school computer-science teacher in Ukraine:

- **Lessons from data.** Lesson dates and topics come from the timetable, the school calendar and the thematic plan, with cancelled, moved and merged lessons.
- **Lesson materials.** Lesson text, slides, practice sheets, lesson notes and Google Forms tests, built per class profile.
- **Mriia.** Publishing to and checking against [Mriia](https://school.mriia.gov.ua), the Ukrainian school portal: lesson notes, homework, journals, marks, online lessons.

It is one teacher's working setup, used daily, not a product. Lesson materials, data and the skills' dialogue are in Ukrainian; code and comments are in English.

> **Unofficial.** The `mriia-*` skills drive the Mriia web interface and its undocumented internal requests, which can change at any time. This project is not affiliated with or endorsed by Mriia or the Ministry of Education and Science of Ukraine. Use it only with your own teacher account, at your own risk. Nothing is written to Mriia without a preview and an explicit "yes" from the teacher.

## What it does

The teacher asks in plain words ("prepare tomorrow's lessons", "what do I have on Friday?", "put the marks of 5-B into Mriia"). Claude picks the skill, and the skill runs the scripts and shows the result. The data files are the source of truth; Mriia is only where results are published and checked.

**Timetable and plan**
- Lessons of any day: time, class, lesson number in the thematic plan, topic, textbook section, workbook pages, sample presentation. Holidays, odd/even weeks and the timetable exceptions (cancelled, moved, merged, online lessons) are taken into account, and a cancelled lesson shifts the plan topics.
- A brief for a day or a week, compared with what is already in Mriia: lesson, topic, homework, study notes.
- The thematic plan filled into Mriia's Excel import template, with a warning when a class has fewer lessons in the term than the plan has topics.

**Lesson materials** (one set per grade and plan lesson, shared by the parallel classes)
- The lesson text `lesson.md` from the textbook or the workbook. Every other material is made only from it, and the teacher reviews it before anything is published.
- A slide deck, flash cards, printed cards and presenter notes, styled by the class profile.
- A one-page practice task for the programs actually installed in the classroom (LibreOffice in Ukrainian, Scratch, Python).
- Formal lesson notes from the school's template, a note for the teacher for the lesson and the day, homework, and study notes in the format Mriia's editor accepts.
- A whole day at once: what is missing is built, what is ready is copied from the day another class had the same lesson. Then the folder is checked automatically, a print PDF is made with the number of copies, a copy goes to Google Drive for the classroom, and a dated backup is kept outside iCloud.
- Google Forms tests for a lesson or a whole unit: question mix and difficulty by class profile, optional traps against AI answers, an answer key. Then grading: scores, open answers, grades, signs of copying and AI use, a report.

**Mriia**
- Publishing study notes, homework and the presentation to a lesson, without duplicates.
- Journals checked against the timetable and the plan: missing or extra lessons, topics not from the plan, lessons without topic, notes or homework.
- Marks and absences moved from the teacher's Google Sheet into Mriia: only new marks, conflicts shown, everything verified after writing. Thematic grades get their own "thematic" column on the lesson.
- Pupil lists of the Sheet compared with the groups in Mriia, with a verdict whether marks can go in and a letter for the school's Mriia administrator.
- Lessons switched to online and back, with one Google Meet link for all classes.
- Backups of the journals through Mriia's own export.

**Safety rules built into the skills**
- Reading Mriia: only GET requests.
- Writing to Mriia: only through the web interface, after a preview and the teacher's "yes" for each lesson or class, then a check and a line in the action log.
- No passwords or ID.GOV.UA codes are ever typed by Claude.
- Pupils' names and marks never go into a repository.

## Skills and how they depend on each other

19 skills in four groups by what they may change. Skills that work with Mriia reach the data and Mriia only through the core `mriia-core`; lesson preparation skills go through the core `lesson-core`.

```mermaid
flowchart TB
    T1["Teacher in Claude Code or Cowork"] --> G0 & G1 & G2 & G3
    subgraph G0["Lesson preparation · files only, nothing written to Mriia"]
        P0["lesson-materials-pack<br/>runs the set for a day or a lesson"]
        P1["lesson-content<br/>sources → lesson.md"]
        P2["lesson-slides<br/>slides, cards, presenter notes"]
        P3["lesson-practice<br/>practice task in class"]
        P6["mriia-homework-task<br/>homework as Mriia takes it"]
        P4["lesson-notes<br/>lesson notes from the template"]
        P5["mriia-study-notes<br/>study notes as Mriia's editor takes them"]
        P0 --> P1 --> P2 & P3 & P6 & P4 & P5
    end
    G0 --> LC["lesson-core<br/>class profile · headers · classroom · lesson.md format · file checks"]
    LC --> D1 & D2
    subgraph G1["Planning and publishing · writes what pupils see"]
        S1["mriia-plan-builder"]
        S3["lesson-gforms-test"]
        S4["mriia-lesson-publish"]
        S13["mriia-online-lessons<br/>online on a date and back"]
    end
    P1 -.->|lesson.md| S3
    subgraph G2["Grading · writes marks and attendance"]
        S6["mriia-journal-fill<br/>marks and absences from the Sheet"]
        S7["mriia-thematic-fill<br/>thematic grades from the Sheet"]
    end
    subgraph G3["Overview and reports · reads Mriia only"]
        S9["mriia-day-brief"]
        S10["mriia-journal-export"]
        S11["mriia-student-lists-check"]
        S12["mriia-grades-backup"]
    end
    G1 & G2 & G3 --> C["mriia-core<br/>data · lessons of a day · journal IDs · preview → yes → write → check · action log"]
    C --> D1[("Data repository<br/>data/")]
    C --> D2[("iCloud Drive<br/>materials/, lessons/, logs/")]
    C --> M1["Mriia · read<br/>GET /api/v2"]
    C --> M2["Mriia · write<br/>web interface only, after yes"]
    S3 --> GF["Google Forms"]
    S6 & S7 & S11 --> GS[("Google Sheet<br/>marks and absences")]
```

A typical evening: `mriia-day-brief` finds tomorrow's lessons and plan topics → one set of materials per grade (`lesson-materials-pack`) → preview → "yes" for each lesson → `mriia-lesson-publish` → check in Mriia. The grading skills run only when the teacher asks.

### Lesson preparation

How a lesson is prepared depends on the class, so the settings live in the data, not in the skills. A new variation is a new line in a profile file.

```mermaid
flowchart LR
    subgraph CFG["Settings · data/"]
        PR["profiles/<br/>rules by class"]
        HD["profiles/headers.md<br/>headers"]
        CL["config/classroom.md<br/>pupils' computers"]
        ST["config/storage.md<br/>folders and file names"]
    end
    ST --> CH
    TP["Thematic plan<br/>lesson number; topic for grades 5+"] --> SRC
    PR --> SRC
    SRC["1 · sources.md<br/>list of sources"] --> LM["2 · lesson.md<br/>full lesson material"]
    MAT["Textbook · workbook · presentations · Internet"] --> LM
    LM --> V{{"review by the teacher"}}
    V --> SL["lesson-slides"]
    V --> PA["lesson-practice"]
    V --> HW["mriia-homework-task"]
    V --> NO["lesson-notes"]
    V --> SN["mriia-study-notes"]
    V -.-> TE["lesson-gforms-test<br/>separately, later"]
    HD --> SL & PA & HW & NO & SN
    CL --> PA
    PR --> SL & PA & HW & NO & SN
    FMT["references/notes-format.md<br/>what Mriia's editor supports"] --> SN
    SL & PA & HW & NO & SN --> CH["3 · checks and pack.md"]
```

## Layout

```
skills/          Claude skills (SKILL.md each); evals/ - test prompts that need no real data
scripts/         lessons and dates, class profiles, day folders, checks, Google Forms, Mriia helpers, plugin build
tests/           unittest suite, runs on examples/data
examples/data/   a complete made-up data set with the structure of data/ (examples/README.md)
docs/            FORMAT.md - format of the data files; README.uk.md - full description and setup (Ukrainian)
reference/       LibreOffice menus and dialogs in Ukrainian, generated by scripts/lo_ui.py
requirements.txt, package.json   versions of the Python and Node packages (REQUIREMENTS.md)
.github/         GitHub Actions: validate.py on examples/data, tests and public_check.py on every push
.claude-plugin/  plugin manifest for Claude Cowork (scripts/build_plugin.py builds dist/*.plugin)
data/            the teacher's real data - NOT in this repository: a separate private repository cloned here
```

## Try it on the examples

Python 3.9+ and the standard library are enough for the scripts and tests:

```bash
python3 -m unittest discover -s tests                                  # all tests, on examples/data
ATA_DATA=examples/data python3 scripts/validate.py                     # check the data files
ATA_DATA=examples/data python3 scripts/lessons.py on 2026-11-11        # lessons of a day with plan topics
ATA_DATA=examples/data python3 scripts/profiles.py day 2026-11-12      # lesson folders of a day, parallels grouped
```

To use it for real, put your own data in `data/`, preferably a private git repository of its own. Start from a copy of `examples/data/`; the format is in [docs/FORMAT.md](docs/FORMAT.md). The full setup on a new Mac is in [docs/README.uk.md](docs/README.uk.md): iCloud and Google Drive folders, Claude Code and Cowork, LibreOffice, Node packages, Google Forms. The software the project depends on is listed in [REQUIREMENTS.md](REQUIREMENTS.md).

## Privacy

- **The teacher's data.** It lives only in `data/`, a separate private repository. Tests and public evals use the made-up `examples/data`.
- **Leak check.** `scripts/public_check.py` (also in the pre-commit hook) looks for private values in what is committed here: e-mails, Google IDs and links, and, when `data/` is present, the teacher's name, Mriia IDs and other values taken from it, and whether `examples/data` repeats the real classes, groups, pupil counts or timetable.
- **Pupils' data.** Pupils' names, marks and attendance never go to any repository. They stay in Mriia and in the teacher's own Google Sheet.
- **Copyrighted materials.** Textbooks and presentations are not included; `data/` holds only their tables of contents.

## License

[MIT](LICENSE), except `reference/libreoffice/`: its menu and dialog texts are LibreOffice's own, taken from its Ukrainian language pack, and stay under LibreOffice's [MPL-2.0](https://www.mozilla.org/MPL/2.0/) (© The Document Foundation and contributors).
