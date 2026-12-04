// Read the format of lessons (in class / online) from Mriia for scripts/online_lessons.py plan.
// Before running: window.__olIn = <JSON printed by 'online_lessons.py expect ... --json'>.
// Read only: GET /api/v2 requests, no clicks, no key presses.
// The tool returns about 1000 characters, so the result is kept in window.__ol and read in pages:
// window.__ol.slice(900 * i, 900 * (i + 1)) for i = 0 .. pages - 1, joined without changes (see SKILL.md).
//
// Result: {collected_at, from, to,
//   lessons: [{class, date, slot, id, start, online, single, general, offline, edit, expired, other_time}
//             | {class, date, slot, missing: true}],      - the lessons of window.__olIn, matched by date and start time;
//                                                           other_time - no lesson at this start time, the only lesson
//                                                           of the journal on this date starts at 'start' instead
//   others:  [{class, date, start, id}],                    - Mriia lessons on these dates that are not in window.__olIn
//   journals: [{class, epy, id, general}],                  - every journal: its link for all lessons (null - none)
//   errors: []}
// single - link for this lesson, general - the journal has a link for all lessons (journals[].general - the link),
// offline - "hold this lesson offline" is ticked.
const inp = window.__olIn;
const errors = [];
const get = async (u) => { const r = await fetch(u); if (!r.ok) throw new Error(r.status + " " + u.split("?")[0]); return r.json(); };
const day = (x) => String(x.day || "").slice(0, 10);
const hhmm = (t) => String(t || "").slice(0, 5);
const out = { collected_at: new Date().toISOString(), from: inp && inp.from, to: inp && inp.to, lessons: [], others: [], journals: [], errors };
if (!inp || !Array.isArray(inp.lessons) || !Array.isArray(inp.journals)) {
  errors.push("window.__olIn is not set: run online_lessons.py expect --json and assign its output first");
} else {
  // today in Ukraine, not in UTC: between 00:00 and 02:00/03:00 Kyiv time UTC still shows yesterday
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Kyiv", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
  const byEpy = {};
  for (const j of inp.journals) {
    try {
      const plan = await get(`/api/v2/lesson-planning/educational-plan-years/${j.epy}`);
      const items = (plan.items || []).slice().sort((a, b) => (day(a) + a.startTime).localeCompare(day(b) + b.startTime));
      byEpy[j.epy] = items;
      if (items.length && !("lessonId" in items[0] && "startTime" in items[0])) errors.push(`lesson-planning ${j.class}: no lessonId/startTime`);
      const probe = items.find((x) => day(x) >= today) || items[items.length - 1];
      let general = null;
      if (probe) {
        const d = await get(`/api/v2/class-lessons/${probe.lessonId}/details`);
        if (!("generalLessonLink" in d)) errors.push(`details ${j.class}: no generalLessonLink`);
        general = d.generalLessonLink || null;
      }
      out.journals.push({ class: j.class, epy: j.epy, id: probe ? probe.lessonId : null, general });
    } catch (e) { errors.push(`${j.class}: ${e.message}`); }
  }
  const used = new Set();
  for (const r of inp.lessons) {
    const items = byEpy[r.epy];
    if (!items) { errors.push(`${r.class}: journal ${r.epy} not read`); continue; }
    const same = items.filter((x) => day(x) === r.date);
    const exact = same.find((x) => hhmm(x.startTime) === r.start);
    const hit = exact || (same.length === 1 ? same[0] : null);
    if (!hit) { out.lessons.push({ class: r.class, date: r.date, slot: r.slot, missing: true }); continue; }
    used.add(hit.lessonId);
    try {
      const d = await get(`/api/v2/class-lessons/${hit.lessonId}/details`);
      for (const k of ["isOnline", "singleLessonLink", "generalLessonLink", "isMarkedAsOffline", "canEdit"]) {
        if (!(k in d)) errors.push(`details ${hit.lessonId}: no ${k}`);
      }
      out.lessons.push({ class: r.class, date: r.date, slot: r.slot, id: hit.lessonId, start: hhmm(d.startTime),
        online: !!d.isOnline, single: d.singleLessonLink || null, general: !!d.generalLessonLink,
        offline: !!d.isMarkedAsOffline, edit: d.canEdit !== false, expired: !!d.isExpired, other_time: !exact });
    } catch (e) { errors.push(`${r.class} ${r.date}: ${e.message}`); }
  }
  for (const j of inp.journals) {
    for (const x of byEpy[j.epy] || []) {
      if (day(x) >= inp.from && day(x) <= inp.to && !used.has(x.lessonId)) {
        out.others.push({ class: j.class, date: day(x), start: hhmm(x.startTime), id: x.lessonId });
      }
    }
  }
}
window.__ol = JSON.stringify(out);
JSON.stringify({ lessons: out.lessons.length, others: out.others.length, journals: out.journals.length, errors: errors.length ? errors : 0, length: window.__ol.length, pages: Math.ceil(window.__ol.length / 900) });
