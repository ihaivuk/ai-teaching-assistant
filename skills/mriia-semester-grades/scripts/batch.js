// Checks for typing a whole column of grades in one go on the grades page of a Mriia journal (skill mriia-semester-grades).
// Read only: no requests, no clicks, no key presses - it only looks at the page. Set T and run in the journal tab;
// the functions stay in window.__sg until the page is reloaded, so set T and run it again for every column.
//   T.group, T.lesson - the score column and its lesson (semester_grades.py steps)
//   T.window - accepted score windows: ScoreCalculated12 (thematic and semester columns), ScoreRegular12 (current grade)
//   T.w      - screenshot width: all coordinates are returned for the screenshot (CSS pixels * w / innerWidth)
// Returns {column, rows: [[row, student id, surname, x, y, shown, problem]]} for every row of the page (row from 1, as in steps).
//
// Every function below throws on a problem, so a browser_batch stops before the next click or key:
//   __sg.cell(student, shown = "")            the cell shows exactly this and no window is open -> x, y (scrolls only if hidden)
//   __sg.wait(student, shown = "", fx, fy)    waits for the score window of this very cell with this value in its field ->
//                                             field, close; with fx, fy the field must be where it is expected
//   __sg.focus(student, shown = "")           the same and the keyboard focus is in the field: only then type
//   __sg.typed(student, value)                the field shows exactly the typed grade: only then arrow down or the cross
//   __sg.clear(student, shown)                after the click into the field of a filled cell: the clear icon -> x, y
// The offer to put recommended grades (ScoreAutoConfirmation) is a problem too; the error has the cross to close it (close).
const T = { group: 0, lesson: 0, window: ["ScoreCalculated12"], w: 0 };
const K = T.w ? T.w / window.innerWidth : 1;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const mid = (el) => { const b = el.getBoundingClientRect(); return { x: Math.round((b.x + b.width / 2) * K), y: Math.round((b.y + b.height / 2) * K) }; };
const hits = (el) => { const b = el.getBoundingClientRect(); const u = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2); return !!u && (u === el || el.contains(u)); };
const big = (el) => !!el && el.getBoundingClientRect().width > 0;
const fail = (problems, more) => { throw new Error(JSON.stringify({ problems, ...more })); };
const ready = () => typeof model !== "undefined" && model && model.Rows;
const tdOf = (student) => document.querySelector(`td.table-td[data-pupilid="${student}"][data-classlessonscoregroupid="${T.group}"]`);
const inspect = (student, shown) => {
  const row = model.Rows.find((r) => r.PupilID === student);
  const cell = row && row.Cells.find((c) => c.ClassLessonScoreGroupID === T.group);
  const td = tdOf(student);
  if (!cell || !td) return ["no such student or score column"];
  const out = [];
  if (cell.ClassLessonID !== T.lesson) out.push("score column of another lesson");
  if (!cell.IsAvailable) out.push("the student is not listed in the group on this date");
  if (!cell.IsMarkEditable) out.push("the cell is not editable");
  // the text of the cell is current after a change, model is not
  if (td.innerText.trim() !== shown) out.push(`the cell shows '${td.innerText.trim()}', expected '${shown}'`);
  return out;
};
// the open window: {problems, offer, field, close}
const look = (student, shown) => {
  const m = document.querySelector(".mrmodal-content");
  if (!m) return { problems: ["no open score window"] };
  const block = m.closest(".mrmodal-block") || document;
  const kind = m.getAttribute("data-file");
  if (kind === "ScoreAutoConfirmation") {
    const x = block.querySelector(".mrmodal-close") || document.querySelector(".mrmodal-close");
    return { problems: ["the offer to put recommended grades is open: close it with its cross, never apply it"], offer: true, close: x ? mid(x) : null };
  }
  const problems = [];
  const hidden = [...m.querySelectorAll("input[type=hidden]")].map((e) => e.value);
  for (const v of [student, T.lesson, T.group]) if (!hidden.includes(String(v))) problems.push(`the window is not of ${v}`);
  if (!T.window.includes(kind)) problems.push("unexpected window type " + kind);
  const field = m.querySelector(".modal-points-item-select input");
  if (!field) problems.push("no score field");
  else if (field.value !== shown) problems.push(`score field shows '${field.value}', expected '${shown}'`);
  const name = (e) => `${(e.className || "").toString()} ${e.getAttribute("alt") || ""} ${e.getAttribute("aria-label") || ""}`;
  const close = [...block.querySelectorAll("button, img, span, div, a")].find((e) => /close|cross/i.test(name(e)) && !e.closest(".modal-points-item-select") && big(e));
  if (!close) problems.push("no close button found");
  return { problems, el: field, field: field ? mid(field) : null, close: close ? mid(close) : null };
};
const say = ({ el, problems, ...rest }) => JSON.stringify(rest);
window.__sg = {
  cell: async (student, shown = "") => {
    const problems = inspect(student, shown);
    if (document.querySelector(".mrmodal-content")) problems.push("a score window is already open");
    if (problems.length) fail(problems);
    const td = tdOf(student);
    if (!hits(td)) { td.scrollIntoView({ block: "center", inline: "center" }); await sleep(400); }
    if (!hits(td)) fail(["the cell is covered by something"]);
    return JSON.stringify(mid(td));
  },
  wait: async (student, shown = "", fx = null, fy = null) => {
    let o = look(student, shown);
    for (let i = 0; i < 16 && o.problems.length && !o.offer; i++) { await sleep(350); o = look(student, shown); }
    if (!o.problems.length) { await sleep(400); o = look(student, shown); } // the window may still be moving
    if (o.problems.length) fail(o.problems, { offer: !!o.offer, close: o.close });
    if (fx !== null && (Math.abs(o.field.x - fx) > 15 || Math.abs(o.field.y - fy) > 18)) fail(["the field is not where it was expected"], { field: o.field, close: o.close });
    return say(o);
  },
  focus: async (student, shown = "") => {
    await sleep(400);
    const o = look(student, shown);
    if (!o.problems.length && document.activeElement !== o.el) o.problems.push("the keyboard focus is not in the score field: do not type");
    if (o.problems.length) fail(o.problems, { field: o.field, close: o.close });
    return say(o);
  },
  typed: async (student, value) => {
    await sleep(400);
    const o = look(student, String(value));
    if (o.problems.length) fail(o.problems, { field: o.field, close: o.close });
    return say(o);
  },
  clear: async (student, shown) => {
    await sleep(400);
    const o = look(student, shown);
    const icon = document.querySelector(".mrmodal-content .modal-points-item-select .clear-icon");
    if (!big(icon)) o.problems.push("no clear icon: click into the field first");
    if (o.problems.length) fail(o.problems, { field: o.field, close: o.close });
    return JSON.stringify(mid(icon));
  },
};
for (let i = 0; i < 30 && !ready(); i++) await sleep(500);
if (!ready()) fail(["no page data (model)"]);
const head = model.Header.find((h) => h.ClassLessonScoreGroupID === T.group) || {};
JSON.stringify({
  column: head.Name || null,
  rows: model.Rows.map((r, i) => {
    const td = tdOf(r.PupilID);
    const p = td ? mid(td) : { x: null, y: null };
    const shown = td ? td.innerText.trim() : "";
    return [i + 1, r.PupilID, String(r.PupilFullName || "").split(" ")[0], p.x, p.y, shown, inspect(r.PupilID, shown).join("; ") || (td && !hits(td) ? "covered" : "")];
  }),
});
