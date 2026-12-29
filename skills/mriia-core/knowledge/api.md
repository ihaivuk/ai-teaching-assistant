# Внутрішній API Мрії — лише читання (GET)

> **Неофіційно.** Працює з веб-інтерфейсом і недокументованими внутрішніми запитами school.mriia.gov.ua, які можуть змінитися будь-коли. Проєкт не пов'язаний із Мрією чи МОН і ними не схвалений. Використовуйте лише зі своїм обліковим записом вчителя й на власний ризик; запис у Мрію — лише після превʼю й «так» вчителя.

Знайдено під час дослідження сайту 04.11.2026, поля ДЗ і конспектів уточнено 15.11.2026. API неофіційний і може змінитися: якщо поле зникло — повідом вчителя, не вгадуй.
Усі запити — `fetch(url)` з вкладки `school.mriia.gov.ua` (сесія вчителя). Відповідь — JSON.

| Запит | Що повертає (ключові поля) |
| --- | --- |
| `/api/v2/profile/me` | профіль вчителя |
| `/api/v2/diary/teachers/me/subjects` | `items[]`: `educationalPlanYearId`, `classId`, `className`, `classGroupName`, `disciplineName`, `teachers[]`; список може бути **неповним**: журнал класу сімейної форми, який вчитель відкриває й редагує, тут відсутній (29.12.2026, `journal.md`, «Журнали сімейної форми») |
| `/api/v2/diary/teachers/me/substitutes` | заміни |
| `/api/v2/educational-plan-years/{epy}/navigation?classId={classId}` | `subjectJournals[]`, `specialJournals[]` (зауваження, БЖД, екскурсії) |
| `/api/v2/educational-plan-years/{epy}/info` | класи журналу |
| `/api/v2/lesson-planning/educational-plan-years/{epy}` | `items[]`: `lessonId`, `day`, `startTime`, `endTime`, `topics[]` (`lessonTopicId`, `name`), `homeworks[]` (`homeworkId`, `homework` — текст, `fileCount`; ДЗ, задані на цьому уроці), `summativeColumns[]`, `isEditable`, `isExpired` |
| `/api/v2/class-lessons/{lessonId}/details` | `day`, `lessonNumber`, `startTime`, `className`, `classGroupName`, `canEdit`, `isExpired`; формат уроку (28.11.2026): `isOnline` — підсумок, `generalLessonLink` — покликання на всі уроки журналу, `singleLessonLink` — на цей урок (важить більше), `isMarkedAsOffline` — «Провести цей урок офлайн» за загального покликання (скіл `mriia-online-lessons`) |
| `/api/v2/class-lessons/{lessonId}/topics` | теми уроку |
| `/api/v2/class-lessons/{lessonId}/columns` | колонки оцінювання (`name`, `isAutoCreated`, `hasScore`; 29.12.2026: `id`, `isSummative`, `recommendationTypeCode`, `recommendedToScoreTypeName` — куди йдуть оцінки колонки, `columns.md`) |
| `/api/v2/class-lessons/{lessonId}/homeworks` | `items[]`: `id`, `lessonDay`, `deadline`, `description`, `receivedCount`, `totalCount`, `completedCount`, `filesCount`, `isAssessed`; і ДЗ цього уроку (`lessonDay` = дата уроку), і ДЗ попередніх уроків із дедлайном на цю дату |
| `/api/v2/class-lessons/{lessonId}/homework-tests` | тести в ДЗ |
| `/api/v2/class-lessons/{lessonId}/materials` | `files[]` (`id`, `name`, `size` — рядок «0.20 MB», `fileSize` — байти, `fileUrl`, `showToPupil`, `lastModify`; `fileUrl` не виводь), `materials[]` (конспекти: `id`, `name`, `status` — `Published`, `lastModify`), `note`, `tests[]`, `lms[]` |
| `/api/SchoolDiaryApi/adjacent-lessons?educationPlanYearID={epy}&currentLessonId={id}` | сусідні уроки |
| `/api/v2/notifications/unread-status` | непрочитані сповіщення |

Сторінки:
- журнал класу: `/Diary?educationalPlanYearID={epy}&classId={classId}` — відкривається на вкладці «Оцінки» зі списком учнів (заголовок: «клас Група N, Інформатика»); сам список приходить POST-запитом `get-diaries`, тож його читають зі сторінки, не через `fetch`. Адреса `/diaries/educational-plan-year/{epy}/…` 15.11.2026 показувала порожню сторінку
- урок: `/diaries/lessons/{lessonId}`
- оцінки й відвідування групи: дані лежать у `window.model` сторінок журналу (вкладки «Оцінки» й «Відвідування»), поля й поведінка запису — `journal.md`; читає `skills/mriia-journal-fill/scripts/collect.js`, без запитів
- редактор опорного конспекту: `/Timetable/ClassLessonMaterial` (параметри `lessonId`, для наявного конспекту ще `materialId`); список конспектів у `/materials` віддає лише назви, текст лежить у прихованому полі цієї сторінки. Формат — `notes-format.md`

## Самоперевірка

Перед роботою скілів, що читають Мрію, — чи на місці поля, на які вони спираються. `EPY` — будь-який `mriia_epy_id` з `teacher.yaml`. Результат: `{"ok":true}` або `{"ok":false,"problems":[…]}` (якого поля немає, який запит не вдався). Перевірено 15.11.2026: `ok`.

```js
const EPY = 0;  // any mriia_epy_id from teacher.yaml
const get = async u => { const r = await fetch(u); if (!r.ok) throw new Error(r.status + ' ' + u.split('?')[0]); return r.json(); };
const need = (name, obj, keys) => { const miss = obj ? keys.filter(k => !(k in obj)) : ['<no item>']; return miss.length ? [name + ': ' + miss.join(', ')] : []; };
let problems = [];
try {
  const subj = await get('/api/v2/diary/teachers/me/subjects');
  problems.push(...need('subjects.items[]', (subj.items || [])[0], ['educationalPlanYearId', 'classId', 'className', 'classGroupName']));
  const plan = await get(`/api/v2/lesson-planning/educational-plan-years/${EPY}`);
  const lesson = (plan.items || []).find(x => x.homeworks && x.homeworks.length) || (plan.items || [])[0];
  problems.push(...need('lesson-planning.items[]', lesson, ['lessonId', 'day', 'startTime', 'topics', 'homeworks', 'isEditable']));
  if (lesson) {
    const id = lesson.lessonId;
    problems.push(...need('details', await get(`/api/v2/class-lessons/${id}/details`), ['day', 'lessonNumber', 'startTime', 'className']));
    const mat = await get(`/api/v2/class-lessons/${id}/materials`);
    problems.push(...need('materials', mat, ['materials', 'files']));
    if ((mat.materials || []).length) problems.push(...need('materials.materials[]', mat.materials[0], ['id', 'name', 'status']));
    const hw = await get(`/api/v2/class-lessons/${id}/homeworks`);
    if ((hw.items || []).length) problems.push(...need('homeworks.items[]', hw.items[0], ['lessonDay', 'deadline', 'description', 'filesCount', 'receivedCount']));
  }
} catch (e) { problems.push('request failed: ' + e.message); }
JSON.stringify(problems.length ? {ok: false, problems} : {ok: true})
```

Нове поле, на яке спирається скіл, — додай його сюди.

## Шаблон для JS (скорочує відповідь)

```js
const epy = 0;  // mriia_epy_id of the class from teacher.yaml
const r = await (await fetch(`/api/v2/lesson-planning/educational-plan-years/${epy}`)).json();
JSON.stringify(r.items.map(x => ({id: x.lessonId, day: x.day.slice(0,10), t: x.startTime,
  topic: (x.topics[0]||{}).name, hw: x.homeworks.length})))
```

## Особливості

- Одразу після відкриття сторінки Мрії перший `fetch` може дати «Failed to fetch»: зачекати ~2 с і повторити раз; лише тоді вважати дані недоступними.
- Оцінки й відвідування через `/api/v2` не читаються: сторінки журналу отримують їх POST-запитом і тримають у `window.model` (`journal.md`).
- Інші запити Мрії, які бачили в мережі, але скіли не викликають (запис чи поза `/api/v2`), — у файлах сторінок: `journal.md` (`change-class`, `validate-teacher-edit-lesson`, `check-day-expired`, `scores/complex`, `DELETE scores`), `columns.md` (`column-auto-score`, `Score/Score`).
