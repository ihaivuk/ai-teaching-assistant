# Example data

`examples/data/` has the same structure as `data/`, the folder the scripts and skills read. Every value in it is made up:
- the teacher, Mriia IDs, Google IDs and links, the test registry and the AI salt are invented;
- the classes, groups, pupil counts, the timetable and its bell times, the classroom are invented;
- the calendar and the thematic plans follow the real 2026-27 school year and programs.

The tests and the public evals (tag `examples-data`) run on it.

```
data/                     <- your data: a separate private git repository cloned here
  config/                 teacher.yaml (classes, groups, Mriia IDs, rules), classroom, storage, Mriia, reports...
  calendar/<year>.md      school year: terms, holidays, days off
  schedule/<semester>.md  timetable of a term; the file name is the term id (2026-27-s1)
  exceptions/<semester>.md  cancelled, moved, merged and online lessons
  thematic-plan/<semester>/grade-NN.md  thematic plan of a grade for the term
  curriculum/             indices of textbooks, workbooks and sample presentations
  profiles/               settings of lesson materials by class, file headers
  tests/<semester>.md     registry of Google Forms tests
  criteria/               assessment criteria
  notes/                  your working notes (not in the example)
  evals/                  skill test prompts on your real environment (not in the example)
  CLAUDE.md               your private instructions for Claude (not in the example)
```

The format of every file is in [docs/FORMAT.md](../docs/FORMAT.md).

## Run on the example

Without `data/` the scripts need the folder in `ATA_DATA`:

```bash
ATA_DATA=examples/data python3 scripts/lessons.py on 2026-11-11
```

## Your own data

`data/` is in `.gitignore`: nothing in it can reach this public repository. Keep your data in a private repository of its own, which also keeps the history of its changes.

1. Make a private repository and fill it from a copy of `examples/data/`.
2. Clone it into the code repository: `git clone <URL of your data repository> data`.
3. Install its hook: `cp scripts/pre-commit-data data/.git/hooks/pre-commit && chmod +x data/.git/hooks/pre-commit`.
4. Run the checks: `python3 scripts/validate.py` and `python3 scripts/check_env.py`.

Commit data changes in that repository (`git -C data ...`), not here.
