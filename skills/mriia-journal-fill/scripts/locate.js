// Find one planned cell of a Mriia journal page before a click, or check the open score window after it.
// Read only: no requests, no clicks, no key presses. Set T and run in the journal tab.
//   T.mode "cell"  - grades page: the score cell of T.student in score column T.group (lesson T.lesson) must be empty;
//                    attendance page: the cell of T.student at lesson T.lesson must have no absence. Empty both in the
//                    page data and on the page: a mark put after the page was loaded is only seen in the cell.
//   T.mode "modal" - grades page, after the click: the open score window must be of T.student, T.lesson, T.group,
//                    its score field empty (or equal to T.value after typing); returns the field and the close button.
//                    T.window - accepted window types: ScoreRegular12 for the current grade (default), ScoreCalculated12
//                    for a thematic column. A thematic column may first show the offer to put recommended grades
//                    (ScoreAutoConfirmation): then offer is true and close is its cross - close it, never apply.
//   T.mode "focus" - grades page, after the click into the score field and before typing: the same checks as
//                    "modal" plus the keyboard focus is in the score field of this window. Type only when ok:
//                    keys typed anywhere else go to the journal table, which saves or deletes grades at once.
//   T.w            - screenshot width: x, y are returned for the screenshot (CSS pixels * w / innerWidth);
//                    without it x, y are CSS pixels of the viewport.
// Returns {ok, problems, ...}. Click only when ok is true and problems is empty.
const T = { mode: "cell", page: "grades", student: 0, lesson: 0, group: 0, value: "", window: ["ScoreRegular12"], w: 0 };
const problems = [];
const K = T.w ? T.w / window.innerWidth : 1;
const center = (el) => { const b = el.getBoundingClientRect(); return { x: Math.round((b.x + b.width / 2) * K), y: Math.round((b.y + b.height / 2) * K), w: Math.round(b.width * K), h: Math.round(b.height * K) }; };
const hits = (el) => { const b = el.getBoundingClientRect(); const u = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2); return !!u && (u === el || el.contains(u)); };
for (let i = 0; i < 30 && !(typeof model !== "undefined" && model && model.Rows); i++) await new Promise((r) => setTimeout(r, 500));
let out = { ok: false, problems, iw: window.innerWidth, scale: K };
if (typeof model === "undefined" || !model || !model.Rows) problems.push("no page data (model)");
else if (T.mode === "cell" && T.page === "grades") {
  const row = model.Rows.find((r) => r.PupilID === T.student);
  const cell = row && row.Cells.find((c) => c.ClassLessonScoreGroupID === T.group);
  if (!row || !cell) problems.push("no such student or score column on this page");
  else {
    if (cell.ClassLessonID !== T.lesson) problems.push("score column belongs to another lesson");
    if (cell.Score !== null || cell.ClassLessonPupilScoreID) problems.push("the cell already has a score");
    if (cell.IsAbsent) problems.push("the student is absent on this lesson");
    if (!cell.IsAvailable) problems.push("the student is not listed in the group on this date");
    if (!cell.IsMarkEditable) problems.push("the cell is not editable");
    if (document.querySelector(".mrmodal-content")) problems.push("a score window is already open");
    const td = document.querySelector(`td.table-td[data-pupilid="${T.student}"][data-classlessonscoregroupid="${T.group}"]`);
    if (!td) problems.push("no table cell");
    else {
      td.scrollIntoView({ block: "center", inline: "center" });
      await new Promise((r) => setTimeout(r, 400));
      const p = center(td);
      if (!hits(td)) problems.push("the cell is covered by something");
      if (td.innerText.trim()) problems.push("the cell shows a mark on the page");
      out = { ...out, ...p, name: row.PupilFullName, date: String(cell.LessonDate).slice(0, 10), type: cell.ScoreTypeName };
    }
  }
} else if (T.mode === "cell" && T.page === "attendance") {
  const i = model.Rows.findIndex((r) => r.PupilID === T.student);
  const j = model.Header.findIndex((h) => h.LessonID === T.lesson);
  const cell = i >= 0 && j >= 0 ? model.Rows[i].Cells[j] : null;
  if (!cell) problems.push("no such student or lesson on this page");
  else {
    if (cell.ClassLessonID !== T.lesson) problems.push("cell of another lesson");
    if (cell.GlobalAbsenceTypeID) problems.push("the cell already has an absence: a click would REMOVE it");
    if (!cell.IsAvailable) problems.push("the student is not listed in the group on this date");
    if (!model.Header[j].IsLessonEditable) problems.push("the lesson is not editable");
    const td = [...document.querySelectorAll("td[onclick]")].find((t) => t.getAttribute("onclick").replace(/\s+/g, "") === `dbClick(event,${i},${j})`);
    if (!td) problems.push("no table cell");
    else {
      td.scrollIntoView({ block: "center", inline: "center" });
      await new Promise((r) => setTimeout(r, 400));
      const p = center(td);
      if (!hits(td)) problems.push("the cell is covered by something");
      if (td.innerText.trim()) problems.push("the cell shows a mark on the page");
      out = { ...out, ...p, name: model.Rows[i].PupilFullName, date: String(model.Header[j].Day).slice(0, 10) };
    }
  }
} else if (T.mode === "modal" || T.mode === "focus") {
  const m = document.querySelector(".mrmodal-content");
  const kinds = Array.isArray(T.window) ? T.window : [T.window || "ScoreRegular12"];
  if (!m) problems.push("no open score window");
  else if (m.getAttribute("data-file") === "ScoreAutoConfirmation") {
    const block = m.closest(".mrmodal-block") || document;
    const close = block.querySelector(".mrmodal-close") || document.querySelector(".mrmodal-close");
    problems.push("the offer to put recommended grades is open: close it with its cross, never apply it");
    out = { ...out, offer: true, close: close ? center(close) : null };
  } else {
    const hidden = [...m.querySelectorAll("input[type=hidden]")].map((e) => e.value);
    for (const v of [T.student, T.lesson, T.group]) if (!hidden.includes(String(v))) problems.push(`the window is not of ${v}`);
    if (!kinds.includes(m.getAttribute("data-file"))) problems.push("unexpected window type " + m.getAttribute("data-file"));
    const field = m.querySelector(".modal-points-item-select input");
    if (!field) problems.push("no score field");
    else if (field.value !== (T.value || "")) problems.push(`score field shows '${field.value}', expected '${T.value || ""}'`);
    const block = m.closest(".mrmodal-block") || document;
    const close = [...block.querySelectorAll("button, img, span, div, a")].find((e) => /close|cross/i.test((e.className || "").toString() + " " + (e.getAttribute("alt") || "") + " " + (e.getAttribute("aria-label") || "")) && !e.closest(".modal-points-item-select") && e.getBoundingClientRect().width > 0);
    if (!close) problems.push("no close button found");
    const pencil = m.querySelector("input[type=checkbox]");
    if (T.mode === "focus" && field && document.activeElement !== field) {
      const a = document.activeElement;
      problems.push("the keyboard focus is not in the score field (it is on " + (a ? a.tagName.toLowerCase() + (a.className ? "." + String(a.className).split(/\s+/)[0] : "") : "nothing") + "): do not type");
    }
    out = { ...out, field: field ? center(field) : null, close: close ? center(close) : null, pencil: pencil ? pencil.checked : null, focused: !!field && document.activeElement === field };
  }
} else problems.push("unknown T.mode / T.page");
out.ok = problems.length === 0;
JSON.stringify(out);
