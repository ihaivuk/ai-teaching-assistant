# ai-teaching-assistant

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

There are 19 skills in two families. All `lesson-*` skills, plus `mriia-homework-task` and `mriia-study-notes`, first read `lesson-core`: class profile, headers, classroom programs, paths, rendering. All `mriia-*` skills first read `mriia-core`: data, Mriia IDs, finding a lesson in Mriia, the "preview → yes → write → check" protocol and the action log.

### Lesson materials

```mermaid
flowchart TB
  core[["lesson-core<br/>(read first by every skill below)"]]
  pack["lesson-materials-pack<br/>a day or one lesson"]
  content["lesson-content<br/>sources.md, lesson.md"]
  lesson[("lesson.md<br/>reviewed by the teacher")]
  subgraph built ["made only from lesson.md"]
    slides["lesson-slides<br/>slides, cards, presenter notes"]
    practice["lesson-practice<br/>practice task"]
    hw["mriia-homework-task<br/>homework"]
    sn["mriia-study-notes<br/>study notes"]
    notes["lesson-notes<br/>lesson notes, teacher's notes"]
  end
  gforms["lesson-gforms-test<br/>Google Forms test, grading"]
  day[("day folder in iCloud<br/>+ copy on Google Drive")]
  publish["mriia-lesson-publish"]

  pack -- "runs first" --> content
  content --> lesson
  lesson --> built
  lesson --> gforms
  pack -- "then runs" --> built
  built --> day
  gforms -- "test links for the day note" --> notes
  day --> publish
  publish -- "after yes" --> mriia[("Mriia")]
```

### Mriia: plan, journals and marks

```mermaid
flowchart TB
  core[["mriia-core<br/>(read first by every skill below)"]]
  sheet[("teacher's Google Sheet<br/>marks and absences")]
  mriia[("Mriia")]

  brief["mriia-day-brief"]
  plan["mriia-plan-builder"]
  export["mriia-journal-export"]
  lists["mriia-student-lists-check"]
  fill["mriia-journal-fill"]
  them["mriia-thematic-fill"]
  online["mriia-online-lessons"]
  backup["mriia-grades-backup"]
  publish["mriia-lesson-publish"]

  plan -- "file the teacher imports" --> mriia
  plan -- "check after the import" --> export
  sheet --> lists
  lists -- "verdict: can marks go in" --> fill
  lists -- "blocks on each class sheet" --> sheet
  sheet --> fill
  fill -- "thematic grades" --> them
  fill -- "after yes" --> mriia
  them -- "after yes" --> mriia
  online -- "after yes" --> mriia
  publish -- "after yes" --> mriia
  mriia -. read .-> brief
  mriia -. read .-> export
  mriia -. read .-> lists
  mriia -. export .-> backup

  classDef reads fill:#e8f3fd,stroke:#1e88e5
  classDef writes fill:#fff1de,stroke:#e67700
  class brief,export,lists,backup reads
  class fill,them,online,publish writes
```

Blue skills only read Mriia; orange ones write to it, each write after the teacher's "yes". `mriia-plan-builder` writes nothing itself: the teacher imports its file. `mriia-thematic-fill` also works on its own, for one class or for every thematic date.

## Layout

```
skills/          Claude skills (SKILL.md each); evals/ - test prompts that need no real data
scripts/         lessons and dates, class profiles, day folders, checks, Google Forms, Mriia helpers, plugin build
tests/           unittest suite, runs on examples/data
examples/data/   a complete made-up data set with the structure of data/ (examples/README.md)
docs/            FORMAT.md - format of the data files; README.uk.md - full description and setup (Ukrainian)
reference/       LibreOffice menus and dialogs in Ukrainian, generated by scripts/lo_ui.py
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
- **Leak check.** `scripts/public_check.py` (also in the pre-commit hook) looks for private values in what is committed here: e-mails, Google IDs and links, and, when `data/` is present, the teacher's name, Mriia IDs and other values taken from it.
- **Pupils' data.** Pupils' names, marks and attendance never go to any repository. They stay in Mriia and in the teacher's own Google Sheet.
- **Copyrighted materials.** Textbooks and presentations are not included; `data/` holds only their tables of contents.

## License

[MIT](LICENSE).
