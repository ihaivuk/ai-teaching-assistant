// The "new column" dialog of a Mriia journal grades page: where to click next and whether it is ready to save.
// Read only: no requests, no clicks, no key presses. Set T and run in the journal tab while the dialog is open.
//   T.option  - the column type label(s) of step 1, in order of preference: the first one the dialog has is used
//               (option of columns_to_add, from journal_thematic_option in data/config/mriia.md)
//   T.date    - the lesson date, YYYY-MM-DD; T.lesson - its LessonID from the plan (columns_to_add)
//   T.include - the label(s) of "count the grades in" of step 2, the first one present is used (include of columns_to_add);
//               [] for a semester or adjusted column (skill mriia-semester-grades): step 2 then must not ask for it
//   T.w       - screenshot width: coordinates are returned for the screenshot (CSS pixels * w / innerWidth)
// Returns {step, ...coordinates, ready, problems}. Step 1: option, forward. Step 2: dateInput, calendar (month,
// prev, next, day), include, forward (saves!), close. ready is true only on step 2 when the selected type, the
// lesson behind the chosen date, the date and the semester all match T; press forward only then.
const T = { option: [], date: "", lesson: 0, include: [], w: 0 };
const problems = [];
const K = T.w ? T.w / window.innerWidth : 1;
const pt = (el) => { const b = el.getBoundingClientRect(); return { x: Math.round((b.x + b.width / 2) * K), y: Math.round((b.y + b.height / 2) * K) }; };
const seen = (el) => !!el && !!el.offsetParent && el.getBoundingClientRect().width > 0;
const text = (el) => ((el && (el.innerText || el.textContent)) || "").replace(/\s+/g, " ").trim();
// Mriia writes semester numbers with Latin l / I ("l semestr", "ll semestr"): compare labels with them unified
const norm = (s) => s.replace(/[lI\u0406\u04c0]/g, "I");
const label = (i) => text(document.querySelector(`label[for="${i.id}"]`) || i.closest("label") || i.parentElement);
const alts = (v) => (Array.isArray(v) ? v : [v]).filter(Boolean);
// the first alternative that exactly one of the elements carries
const pick = (items, wanted, get) => { for (const w of alts(wanted)) { const hit = items.filter((e) => norm(get(e)) === norm(w)); if (hit.length) return { w, hit }; } return { w: null, hit: [] }; };
const dialog = [...document.querySelectorAll(".modal-dialog")].find((d) => seen(d) && d.querySelector("#btnForward"));
const out = { step: 0, ready: false, problems };
if (!dialog) problems.push("the new-column dialog is not open");
else {
  const fwd = dialog.querySelector("#btnForward");
  const close = [...dialog.querySelectorAll(".btn-close")].find(seen);
  out.forward = seen(fwd) ? { ...pt(fwd), text: text(fwd) } : null;
  out.close = close ? pt(close) : null;
  const types = [...dialog.querySelectorAll("input[type=radio][name=scoreType]")].filter(seen);
  const dateInput = dialog.querySelector("#Date");
  if (types.length) {
    out.step = 1;
    const { w, hit } = pick(types, T.option, label);
    if (hit.length !== 1) problems.push(`${hit.length} options labelled '${alts(T.option).join("' / '")}'`);
    else out.option = { ...pt(hit[0]), checked: hit[0].checked, label: w };
  } else if (seen(dateInput)) {
    out.step = 2;
    const val = (id) => (dialog.querySelector("#" + id) || { value: "" }).value;
    const [y, m, d] = T.date.split("-").map(Number);
    const want = `${String(d).padStart(2, "0")}.${String(m).padStart(2, "0")}.${y}`;
    const leaves = [...dialog.querySelectorAll(".modal-body *")].filter((e) => e.children.length === 0);
    const chosen = pick(leaves, T.option, text).hit[0];
    out.typeShown = chosen ? text(chosen) : null;
    out.date = dateInput.value;
    out.lessonOk = String(val("ClassLessonID")) === String(T.lesson);
    out.dateInput = pt(dateInput);
    const inc = [...dialog.querySelectorAll("input[type=radio][name=recommendation]")].filter(seen);
    const { w: incLabel, hit: mine } = pick(inc, T.include, label);
    out.includes = inc.map((i) => label(i) + (i.checked ? " *" : ""));
    if (!alts(T.include).length) { if (inc.length) problems.push("the dialog asks where to count the grades in, the plan has no answer"); }
    else if (mine.length !== 1) problems.push(`${mine.length} semester options labelled '${alts(T.include).join("' / '")}'`);
    else out.include = { ...pt(mine[0]), checked: mine[0].checked, label: incLabel };
    const cal = [...document.querySelectorAll(".datepicker-days")].find(seen);
    if (cal) {
      const target = Date.UTC(y, m - 1, d);
      const cur = [...cal.querySelectorAll("td.day")].filter((td) => !/old|new/.test(td.className)).map((td) => +td.dataset.date);
      const day = [...cal.querySelectorAll("td.day")].find((td) => +td.dataset.date === target && !/old|new/.test(td.className));
      out.calendar = {
        go: day ? "day" : target < Math.min(...cur) ? "prev" : "next",
        month: text(cal.querySelector(".datepicker-switch")),
        prev: pt(cal.querySelector("th.prev")), next: pt(cal.querySelector("th.next")),
        day: day ? { ...pt(day), enabled: !/disabled|old|new/.test(day.className) } : null,
      };
    }
    if (!chosen) problems.push(`step 2 does not show the type '${alts(T.option).join("' / '")}'`);
    if (out.date !== want) problems.push(`date field '${out.date}', expected '${want}'`);
    else if (!out.lessonOk) problems.push("the chosen date gives another lesson than the plan");
    if (out.include && !out.include.checked) problems.push(`'${out.include.label}' is not selected`);
    if (!out.forward) problems.push("no save button");
    out.ready = problems.length === 0;
  } else problems.push("unknown dialog step");
}
JSON.stringify(out);
