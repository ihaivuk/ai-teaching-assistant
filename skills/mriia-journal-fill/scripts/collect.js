// Read one Mriia journal page of a class group from the page's own data (window.model):
// grades - /Diary?educationalPlanYearID=<epy>&classId=<id>; attendance - the "attendance" tab link of that page.
// Read only: no requests, no clicks, no key presses.
// The tool returns about 1000 characters, so the result is kept in window.__jfill and read in pages:
// window.__jfill.slice(900 * i, 900 * (i + 1)) for i = 0 .. pages - 1, joined without changes (see SKILL.md).
//
// grades:     {page, collected_at, class, group, subject, epy, class_id, current, values: {id: text},
//              cols: [[date, lesson, score_group, type_short, lesson_editable]],
//              students: [{id, name, status, cells: [[col, score|null, flags]]}], errors}
//   flags: x - not listed in the group on this date, r - mark not editable, a - absent, c - comment
//   score: Mriia text of the score ("10", or a word); any other non-empty score is kept as "?<raw>"
// attendance: {page, collected_at, class, subject, epy, class_id, current, absence_default,
//              cols: [[date, lesson, lesson_editable]], students: [{id, name, status, cells: [[col, type_id|null, short, available]]}], errors}
// Only non-empty cells are listed (a score, an absence, a flag).
const errors = [];
const status = (r) => [r.MarkName, r.AikomStatusTooltip].filter(Boolean);
const scoreText = (s, values) => {
  if (s === null || s === undefined || s === "") return null;
  if (typeof s === "number" || typeof s === "string") return values[s] || String(s);
  const id = s.ScoreValueID ?? s.GlobalScoreValueID ?? s.ID;
  if (id !== undefined && values[id]) return values[id];
  if (s.Value !== undefined && s.Value !== null) return String(s.Value);
  return "?" + JSON.stringify(s).slice(0, 60);
};
let out = null;
for (let i = 0; i < 30 && !out; i++) {
  const m = typeof model !== "undefined" ? model : null;
  if (m && m.Rows && m.Header && m.Header.length && m.Header[0].SubHeader) {
    const cols = [];
    // an added column (e.g. a thematic one, "T.Z.") is a header of its own: no SubHeader, its group and short name on the header
    const subs = (h) => (h.SubHeader && h.SubHeader.length ? h.SubHeader : [{ LessonScoreGroupID: h.ClassLessonScoreGroupID, ScoreTypeShortName: h.Name }]);
    m.Header.forEach((h) => subs(h).forEach((s) => cols.push([String(h.Day).slice(0, 10), h.LessonID, s.LessonScoreGroupID, s.ScoreTypeShortName || "", !!h.IsLessonEditable])));
    const first = (m.Rows[0] || { Cells: [] }).Cells[0] || {};
    const values = {};
    (first.ScoreValues || []).forEach((v) => { values[v.ID] = String(v.Value); });
    const students = m.Rows.map((r) => {
      if (r.Cells.length !== cols.length) errors.push(`grades: student ${r.PupilID} has ${r.Cells.length} cells for ${cols.length} columns`);
      const cells = [];
      r.Cells.forEach((c, j) => {
        const col = cols[j] || [];
        if (c.ClassLessonID !== col[1] || c.ClassLessonScoreGroupID !== col[2]) errors.push(`grades: student ${r.PupilID} col ${j}: cell of another lesson or column`);
        const score = scoreText(c.Score, values);
        const flags = (c.IsAvailable ? "" : "x") + (c.IsMarkEditable ? "" : "r") + (c.IsAbsent ? "a" : "") + (c.IsCommentExist ? "c" : "");
        if (score !== null || c.ClassLessonPupilScoreID || flags) cells.push([j, score === null && c.ClassLessonPupilScoreID ? "?id" : score, flags]);
      });
      return { id: r.PupilID, name: (r.PupilFullName || "").replace(/\s+/g, " ").trim(), status: status(r), cells };
    });
    out = { page: "grades", collected_at: new Date().toISOString(), class: (m.ClassNames || []).join(","), group: m.SubgroupName,
      subject: m.DisciplineName, epy: m.EducationalPlanYearID, class_id: m.ClassID, current: m.CurrentDay, values, cols, students, errors };
  } else if (m && m.Rows && m.Header && "GlobalAbsenceTypeId" in m) {
    const cols = m.Header.map((h) => [String(h.Day).slice(0, 10), h.LessonID, !!h.IsLessonEditable]);
    const students = m.Rows.map((r) => {
      if (r.Cells.length !== cols.length) errors.push(`attendance: student ${r.PupilID} has ${r.Cells.length} cells for ${cols.length} dates`);
      const cells = [];
      r.Cells.forEach((c, j) => {
        if (c.ClassLessonID !== (cols[j] || [])[1]) errors.push(`attendance: student ${r.PupilID} col ${j}: cell of another lesson`);
        if (c.GlobalAbsenceTypeID || !c.IsAvailable) cells.push([j, c.GlobalAbsenceTypeID || null, c.ShortName || "", c.IsAvailable ? 1 : 0]);
      });
      return { id: r.PupilID, name: (r.PupilFullName || "").replace(/\s+/g, " ").trim(), status: status(r), cells };
    });
    out = { page: "attendance", collected_at: new Date().toISOString(), class: m.ClassName, subject: m.DisciplineName,
      epy: m.EducationalPlanYearID, class_id: m.ClassID, current: m.CurrentDay, absence_default: m.GlobalAbsenceTypeId, cols, students, errors };
  } else {
    await new Promise((r) => setTimeout(r, 500));
  }
}
if (!out) out = { page: null, errors: ["no journal data on this page (not loaded, or not a journal page)"] };
window.__jfill = JSON.stringify(out);
JSON.stringify({ page: out.page, class: out.class || null, students: (out.students || []).length, cols: (out.cols || []).length,
  errors: out.errors.length, length: window.__jfill.length, pages: Math.ceil(window.__jfill.length / 900) });
