// The timetable of the Mriia journals, GET requests only. Run in a school.mriia.gov.ua tab.
// IDS: the one-line output of `python3 scripts/journal_check.py timetable ids` (the week of today).
// The tool returns about 1000 characters, so the result is kept in window.__timetable and read
// in pages: window.__timetable.slice(900 * i, 900 * (i + 1)) for i = 0 .. pages - 1 (mriia-core, 4.3),
// joined into one JSON file for `journal_check.py timetable report`.
// Result: {collected_at, from, to, classes: {class: [[date, start], ...]}, errors}. No names, no topics.
const IDS = {"from": "", "to": "", "classes": []};

const get = async (u) => { const r = await fetch(u); if (!r.ok) throw new Error(r.status + " " + u.split("?")[0]); return r.json(); };
const classes = {}, errors = [];
for (const [cls, epy] of IDS.classes) {
  try {
    const plan = await get(`/api/v2/lesson-planning/educational-plan-years/${epy}`);
    classes[cls] = (plan.items || [])
      .map((x) => [x.day.slice(0, 10), (x.startTime || "").slice(0, 5)])
      .filter(([d]) => d >= IDS.from && d <= IDS.to)
      .sort();
  } catch (e) { errors.push(cls + ": " + e.message); }
}
window.__timetable = JSON.stringify({ collected_at: new Date().toISOString(), from: IDS.from, to: IDS.to, classes, errors });
JSON.stringify({ length: window.__timetable.length, pages: Math.ceil(window.__timetable.length / 900), classes: Object.keys(classes).length, errors: errors.length });
