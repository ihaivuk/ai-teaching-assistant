// Compare Mriia journals with the expected lessons, GET requests only. Run in a school.mriia.gov.ua tab.
// EXPECTED: the one-line output of `python3 scripts/journal_check.py expect <from> <to> [classes]`.
// The tool returns about 1000 characters, so the result is kept in window.__journal and read
// in pages: window.__journal.slice(900 * i, 900 * (i + 1)) for i = 0 .. pages - 1 (see SKILL.md), joined into one JSON file.
// Row: [class, date, start, kind, plan lesson, Mriia topic (60 chars), study notes, homeworks]
// kind: ok | topic | empty | missing | extra; homeworks: [[deadline, received, completed, total, files]].
// No students' names are requested or returned.
const EXPECTED = {"from": "", "to": "", "classes": []};

const norm = (t) => (t || "").toLowerCase().replace(/[^0-9a-z\u0400-\u04ff]+/g, "").slice(0, 40);
const get = async (u) => { const r = await fetch(u); if (!r.ok) throw new Error(r.status + " " + u.split("?")[0]); return r.json(); };
const rows = [], errors = [];
for (const [cls, epy, want] of EXPECTED.classes) {
  try {
    const plan = await get(`/api/v2/lesson-planning/educational-plan-years/${epy}`);
    const have = (plan.items || []).filter((x) => x.day.slice(0, 10) >= EXPECTED.from && x.day.slice(0, 10) <= EXPECTED.to);
    const used = new Set();
    for (const [d, t, k, topic] of want) {
      const x = have.find((y) => y.day.slice(0, 10) === d && (y.startTime || "").slice(0, 5) === t);
      if (!x) { rows.push([cls, d, t, "missing", k, "", 0, []]); continue; }
      used.add(x.lessonId);
      const mt = ((x.topics || [])[0] || {}).name || "";
      const kind = !mt ? "empty" : norm(mt).startsWith(topic) ? "ok" : "topic";
      rows.push([cls, d, t, kind, k, mt.slice(0, 60), x.lessonId]);
    }
    for (const x of have.filter((y) => !used.has(y.lessonId))) {
      rows.push([cls, x.day.slice(0, 10), (x.startTime || "").slice(0, 5), "extra", null, (((x.topics || [])[0] || {}).name || "").slice(0, 60), x.lessonId]);
    }
  } catch (e) { errors.push(cls + ": " + e.message); }
}
for (const r of rows) {
  if (r[3] === "missing") continue;
  const id = r[6];
  try {
    const m = await get(`/api/v2/class-lessons/${id}/materials`);
    const h = await get(`/api/v2/class-lessons/${id}/homeworks`);
    r[6] = (m.materials || []).length;
    r[7] = (h.items || []).filter((y) => y.lessonDay.slice(0, 10) === r[1])
      .map((y) => [y.deadline.slice(0, 10), y.receivedCount, y.completedCount, y.totalCount, y.filesCount]);
  } catch (e) { errors.push(r[0] + " " + r[1] + ": " + e.message); r[6] = null; r[7] = null; }
}
window.__journal = JSON.stringify({ collected_at: new Date().toISOString(), from: EXPECTED.from, to: EXPECTED.to, rows, errors });
JSON.stringify({ length: window.__journal.length, pages: Math.ceil(window.__journal.length / 900), rows: rows.length, errors: errors.length });
