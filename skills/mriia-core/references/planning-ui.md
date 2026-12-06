# Lesson topics on the journal "Планування" page

What is known about changing the topic of a lesson and removing topics from the journal's plan (КТП) in Mriia. Explored 06.12.2026 on one journal: three lesson topics changed, two free topics removed, all checked by GET afterwards.

The topic of a lesson in Mriia is not free text: every lesson takes a topic from the journal's plan (imported by the teacher, skill `mriia-plan-builder`). To change it, pick another topic of the plan; the old one stays in the plan as a free topic.

## Page

- `https://school.mriia.gov.ua/LessonPlanning?educationalPlanYearID={epy}&classId={classId}` (IDs from `teacher.yaml`) redirects to `/diaries/educational-plan-year/{epy}/planning?classId={classId}`. It is also the "Планування" tab of the journal.
- Rows: №, date and time, "Тема" (a card), "ДЗ з цього уроку", arrow to the lesson page. Thematic rows ("Тематична") sit between lessons.
- The table is rendered inside a shadow DOM: `document.body.innerText` is empty and `read_page` / `find` see nothing. Use screenshots for clicks and GET for data (`/api/v2/lesson-planning/educational-plan-years/{epy}` → `items[].topics[].name`).
- The lesson page (`/diaries/lessons/{lessonId}`) shows the topic but cannot change it.

## Panel "Виберіть тему уроку"

A click on the topic card of a row opens a side panel (nothing is saved by opening it):
- header: class, group, date of the lesson, button "Конструктор КТП";
- search field "Шукайте тему..";
- a list with checkboxes: the topic(s) of this lesson, checked, then every **free** topic of the plan (not set on any lesson), unchecked. A topic set on another lesson is not listed: free it there first, so the order of changes matters (e.g. lesson A takes the topic of lesson B — change B first);
- topics with the same text are separate entries (a plan can hold duplicates);
- field "Додайте тему" with "+" — a new topic for the plan (not tried);
- "Зберегти" — disabled until something changes; cross in the corner — closes without saving.

## Changing the topic of a lesson

1. Click the topic card of the row (check the date in the panel header).
2. Uncheck the current topic, check the wanted one. Only one topic must stay checked.
3. "Зберегти": the panel closes and the row shows the new topic at once, no message. Homework, materials, grades and added columns (e.g. "Т", "Т.З.") belong to the lesson, not to the topic: they stay.
4. Check by GET: `topics[].name` of the lesson.

## Removing a topic from the plan

- Hovering a topic in the panel shows a bin icon on the right. A click removes the topic from the list at once, **without a confirmation dialog**; then "Зберегти" (after reload the topic was gone).
- The bin is shown for the checked topic too, so remove topics from the panel of a lesson whose own topic is not one of them: then every unchecked entry is a free topic, and the checked one stays.
- Free topics matter: Mriia's auto-planning in "Конструктор КТП" may put them on lessons again.
- Check: open the panel of any lesson after reload — no unchecked entries means no free topics left; GET — every lesson has exactly one topic.

## Rules

- Like any write to Mriia: preview (date, current and new topic, or the topics to remove) and the teacher's explicit "так" first (`SKILL.md`, section 5), a line in the action log after.
- Never press the bin next to a checked topic.
