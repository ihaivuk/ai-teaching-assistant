---
name: mriia-lesson-publish
description: Публікує в урок Мрії (school.mriia.gov.ua) з готової папки дня те, що дозволяє профіль класу, — опорний конспект, домашнє завдання й файли до матеріалів уроку (презентацію) — після превʼю й «так» вчителя для кожного уроку окремо, з перевіркою після запису й рядком у журналі дій. Не публікує неперевірений матеріал. Українською.
version: 2.5.1
---

# Публікація конспекту, ДЗ і файлів уроку в Мрію

Вхід: дата (і, за потреби, клас). Матеріали беруться лише з папки дня, яку зібрав `lesson-materials-pack`; самі файли тут не створюються й не правляться.

Спершу прочитай `mriia-core` (розділи 2, 4, 5, 6) і з бази знань про Мрію `skills/mriia-core/knowledge/lesson-page.md` (сторінка уроку, модалка ДЗ, файли) та `notes-format.md` (редактор конспекту). Працює через Claude in Chrome у вкладці Мрії, де вчитель уже увійшов.

## 1. Що можна публікувати

```bash
python3 scripts/publish_prep.py <date> [<class>] --json
```

Один запис на клас: `mriia_epy_id`, `slot`, `lesson`, `topic`, папка дня й її `state`, `study_notes` (`title`, `text_chars`, `path`), `homework` (`text`, `sentences`), `homework_file`, `lesson_files` (`artifact`, `title`, `path`, `kb`), `not_published`, `next_lesson` (очікувана дата здачі ДЗ), `blockers`.

**Що публікувати, задає профіль класу, а не цей скіл:** поле `publish_artifacts` (або `publish_artifacts_<semester>` на окремий семестр) у `data/profiles/` (`docs/FORMAT.md`). `study_notes` — опорний конспект (4.1), `homework` і `homework_file` — ДЗ (4.2), будь-який інший артефакт — файл у «Матеріали уроку» (4.3), він потрапляє в `lesson_files`. Чого профіль не дозволяє, того в записі немає, а в `not_published` — що з папки дня в Мрію не йде. Вчитель просить опублікувати щось із `not_published` → не публікуй, скажи, що це вирішує профіль, і запропонуй змінити його (рядок даних, з комітом).

**Урок із непорожнім `blockers` не публікуй.** Покажи вчителю, що заважає і що зробити:

| Блокер | Що робити |
| --- | --- |
| `not_reviewed` | Вчитель переглядає `lesson.md` (і, за бажанням, файли в `mriia/`). Лише після його прямих слів, що матеріал переглянуто, зміни в шапці `lesson.md` `status` на значення `rules.publish_requires_status` з `teacher.yaml` і знову запусти `publish_prep.py`. Сам статус не змінюй |
| `pack_stale` | Комплект зібрано з іншого `lesson.md` чи інших налаштувань: оновити (`lesson-materials-pack`) або, якщо вчитель лишає як є, `prepare_day.py record` |
| `pack_incomplete`, `pack_build`, `pack_copy`, `pack_no_material`, `pack_unrecorded` | Спершу `lesson-materials-pack` |
| `notes_*`, `homework_too_long` | Виправити файл скілом `mriia-study-notes` чи `mriia-homework-task` |
| `no_mriia_ids` | `mriia-core`, розділ 4.1 |
| `no_review_rule` | У `teacher.yaml` немає `rules.publish_requires_status`: дані зламано, зупинись |
| `no_publish_rule` | Жоден шар профілю не задає `publish_artifacts`: дані зламано (`validate.py` теж це покаже), зупинись |
| `nothing` | У папці дня немає нічого з дозволеного профілем |

Одна папка дня може служити кільком класам (`slot3+4+5_grade-06`): у Мрії це різні уроки, і кожен публікується й підтверджується окремо.

## 2. Урок у Мрії і що в ньому вже є

Для кожного класу без блокерів:

1. Урок за `mriia_epy_id` і датою — `mriia-core`, розділ 4.2 (якщо в день кілька уроків класу — за `startTime`). Не знайдено → скажи й пропусти клас.
2. `GET /api/v2/class-lessons/{lessonId}/materials` → `materials[]` (`id`, `name`, `status`, `lastModify`) — наявні конспекти; `files[]` (`name`, `fileSize`, `showToPupil`) — наявні файли.
3. `GET /api/v2/class-lessons/{lessonId}/homeworks` → `items[]` (`id`, `lessonDay`, `deadline`, `description`, `filesCount`, `receivedCount`, `completedCount`). ДЗ **цього уроку** — лише записи з `lessonDay` = дата уроку: решта — ДЗ попередніх уроків із дедлайном на цю дату.
4. Конспект із такою самою назвою вже є → не додавай другий; скажи вчителю. ДЗ уже є → не додавай друге без окремого рішення вчителя. Файл із такою самою назвою, як у `lesson_files`, уже є в `files[]` → не додавай другий.

## 3. Превʼю → «так»

Для кожного уроку окремо, одним повідомленням:

- клас, дата `ДД.ММ.РРРР`, № уроку в розкладі, урок КТП і тема;
- **конспект:** назва, кількість символів (`text_chars` / 15000), перші 2–3 рядки тексту;
- **ДЗ:** текст опису повністю; файл (назва, КБ) або «без файлу»; очікувана дата здачі — `next_lesson`;
- **файли до матеріалів уроку:** кожен із `lesson_files` — назва (`title`), ім'я файлу й КБ, або «вже опубліковано», якщо такий файл уже є в уроці; порожній список — «немає»;
- **не публікується (профіль класу):** назви з `not_published`, одним рядком, якщо список не порожній;
- що вже є в уроці (з кроку 2).

Чекай явного «так» для цього уроку (`mriia-core`, розділ 5). Вчитель може відповісти одним повідомленням на кілька уроків, але лише назвавши кожен («так для 9-А, 9-Г»). «Так» погоджує все з превʼю, зокрема файли до матеріалів уроку. Можна погодити лише частину: «тільки конспект», «без презентації».

## 4. Запис через інтерфейс

Будь-яка зміна — лише через UI. Як влаштована сторінка уроку й що в ній змінювалося — `skills/mriia-core/knowledge/lesson-page.md`. Після кожного відкриття модалки чи редактора зачекай ~2 с. Координати бери зі скріншоту, кліки групуй у `browser_batch`.

### 4.1. Опорний конспект

1. Сторінка уроку `https://school.mriia.gov.ua/diaries/lessons/{lessonId}` → «Опорний конспект» (блок «Матеріали уроку»). Редактор (`.note-editable`) може відкритися в новій вкладці (`knowledge/notes-format.md`).
2. HTML — вміст `study_notes.path` **без** першого рядка-коментаря з назвою. Щоб не зламати лапки, отримай рядок для JS так:
   ```bash
   python3 -c 'import json,re,sys; t=open(sys.argv[1],encoding="utf-8").read(); print(json.dumps(re.sub(r"^\s*<!--.*?-->\s*","",t,count=1,flags=re.S)))' "<path>"
   ```
3. Вставка синтетичною подією `paste` (вона лишає дозволені теги й прибирає решту — `knowledge/notes-format.md`):
   ```js
   const ed=document.querySelector('.note-editable'); ed.focus();
   const dt=new DataTransfer(); dt.setData('text/html',HTML); dt.setData('text/plain','');
   ed.dispatchEvent(new ClipboardEvent('paste',{clipboardData:dt,bubbles:true,cancelable:true}));
   ```
   Не використовуй `insertHTML`: вона пропускає й недозволену розмітку. Лічильник `N / 15000` трохи більший за `text_chars` — так і має бути (`knowledge/lesson-page.md`).
4. Поле назви (сірий напис «Новий конспект» угорі) → надрукуй `study_notes.title` («Опублікувати» активна лише з назвою).
5. «Опублікувати». Конспект з'являється в «Матеріали уроку» з позначкою «Конспект для учнів».

### 4.2. Домашнє завдання

1. «+ Додати ДЗ» під «На наступний урок», коли ДЗ ще немає; інакше кнопка «+» праворуч від заголовка «Домашні завдання» (ліва колонка сторінки уроку). Відкриється модалка «Домашнє завдання»: поля, обмеження файлів і вікно «Ви справді хочете вийти?» після «Скасувати» — `knowledge/lesson-page.md`, «Домашнє завдання».
2. **Дата здачі.** Порівняй дату в модалці з `next_lesson`. Інша дата, або вона вже минула → зупинись, закрий модалку кнопкою «Скасувати» (→ «Вийти», якщо Мрія питає) і перевір GET, що записів із `lessonDay` = дата уроку не додалося; спитай вчителя. Дату сам не змінюй. Чому дата буває іншою — `knowledge/lesson-page.md`; щоб пояснити різницю, покажи вчителю уроки класу між датою уроку й `next_lesson` з `lesson-planning/educational-plan-years/{epy}` (буває, що в розкладі Мрії є урок, якого немає в розкладі репозиторію).
3. **Модалка в shadow DOM** (`knowledge/lesson-page.md`) — обхід:
   ```js
   const walk=(root,f)=>root.querySelectorAll('*').forEach(e=>{f(e); if(e.shadowRoot) walk(e.shadowRoot,f)});
   ```
4. **Опис** — `homework.text`. Не друкуй через `computer type` (губляться символи). На сторінці **дві** textarea — нотатка «Доступно тільки вчителю» й опис ДЗ (`knowledge/lesson-page.md`): бери лише ту, що всередині модалки, — перша видима є нотаткою. Після вставки перевір, що нотатка лишилася порожньою:
   ```js
   const inDialog=(e)=>{for(let n=e;n;n=n.parentElement||(n.getRootNode&&n.getRootNode().host)) if(n.matches&&n.matches('[role=dialog], .modal, dialog')) return true; return false};  // crosses shadow roots
   let tas=[]; walk(document,e=>{if(e.tagName==='TEXTAREA')tas.push(e)});
   const inside=tas.filter(inDialog), outside=tas.filter(x=>!inDialog(x));
   if(inside.length!==1||outside.length!==1) throw new Error(`textareas: ${inside.length} in the window, ${outside.length} outside - stop`);
   const t=inside[0]; t.focus();
   Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(t,TXT);
   t.setSelectionRange(TXT.length,TXT.length);
   t.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText'}));
   JSON.stringify({hw: t.value===TXT, note: outside[0].value.length})  // note must be 0
   ```
5. **Файл** (лише якщо є `homework_file`). «Додати» викликає `.click()` на прихованому файловому інпуті в shadow root (`knowledge/lesson-page.md`):
   a. Перехопи click і запам'ятай батька інпута:
   ```js
   window.__origClick=window.__origClick||HTMLInputElement.prototype.click;
   HTMLInputElement.prototype.click=function(){ if(this.type==='file'){ window.__fi=this; window.__fiParent=this.parentNode; this.setAttribute('aria-label','claude hw file'); this.style.cssText='position:fixed;top:5px;left:5px;z-index:99999;display:block;opacity:1;width:200px;height:30px'; document.body.appendChild(this); return;} return window.__origClick.call(this); };
   ```
   b. Клікни «Додати», потім `read_page` (filter all, depth 3): з'явиться `button "claude hw file"` [ref]. `file_upload` з цим ref і `homework_file.path`.
   c. Поверни інпут у shadow DOM, інакше React не побачить файл:
   ```js
   HTMLInputElement.prototype.click=window.__origClick;
   const c=window.__fi; c.style.cssText='display:none';
   (window.__fiParent||(()=>{let h;walk(document,e=>{if(!e.children.length&&e.textContent.trim()==='Додати')h=e});return h.closest('div').parentElement})()).appendChild(c);
   c.dispatchEvent(new Event('change',{bubbles:true}));
   ```
   d. Скріншот: картка файлу з назвою й розміром, кнопка «Додати ще».
6. «Надіслати завдання».

### 4.2а. Файл до вже опублікованого ДЗ

«⋯» на картці ДЗ у розділі «На наступний урок» → «Редагувати» відкриває ту саму модалку з поточним описом і датами. Далі — кроки 4.2.4 (новий опис, якщо його змінено разом із файлом) і 4.2.5, потім «Надіслати завдання». Меню «⋯» відкривається над карткою, і поруч є «Видалити»: перед кліком звір пункт на скріншоті. Перевірка: записів із `lessonDay` = дата уроку стільки ж, як до правки, `filesCount` = 1, `deadline` без змін. Журнал: «Дія» — `виправлення ДЗ: + файл «<назва>»`.

### 4.3. Файли до матеріалів уроку (`lesson_files`)

Кожен файл із `lesson_files` завжди пропонується в превʼю (крок 3) і публікується після «так», як конспект і ДЗ. Файл — `path`. Які саме — задає профіль класу (`publish_artifacts`): зазвичай презентація (`Презентація_*.pptx` у `class/` папки дня), для деяких паралелей чи семестрів — нічого.


- Браузер завантажує лише файли з папок сесії: папка `lessons/` з iCloud має бути в `permissions.additionalDirectories` (`.claude/settings.local.json`) або підключена в Cowork.
- Як працюють кнопка «Файл» і зона «Перетягніть або додайте файли» (файл публікується одразу після `change`, без «Зберегти»; на сторінці буває два файлові інпути) — `knowledge/lesson-page.md`, «Файли до «Матеріали уроку»». Не шукай інпут сам — бери той, на якому кнопка «Файл» викликала `.click()` (перехоплення нижче).
- Кроки ті самі, що в 4.2.5 (перехоплення `click`, `file_upload` за ref, повернення інпута й `change`), з двома відмінностями: запам'ятай і `nextSibling`, щоб повернути інпут на його місце (`insertBefore`); перед поверненням перевір GET, що `files[]` не змінився з кроку 2 (ті самі записи, нового файлу ще немає; в уроці вже можуть бути інші файли), — дубля не буде (`knowledge/lesson-page.md`). Новий запис уже є — інпут не повертай і `change` не викликай: файл опубліковано, переходь до перевірки.
- Перевірка: у `/materials` → `files[]` на один запис більше; новий має `name` = назва файлу, `fileSize` = розмір у байтах, `showToPupil: true`.
- Журнал: у рядку уроку (розділ 6); якщо файл публікують окремо від конспекту й ДЗ — «Дія» `файл «<назва>» (<КБ>)`.

## 5. Перевірка після запису

Через GET, не за скріншотом:

- конспект: у `/api/v2/class-lessons/{lessonId}/materials` → `materials[]` є запис із `name` = `study_notes.title` і `status: Published`;
- ДЗ: у `/api/v2/class-lessons/{lessonId}/homeworks` записів із `lessonDay` = дата уроку на один більше, ніж у кроці 2; у новому `description` починається з `homework.text`, `deadline` — погоджена дата здачі, `filesCount` = 1, якщо був файл (інакше 0);
- файли до матеріалів уроку: як у 4.3.

Не збігається → зупинись, опиши стан уроку вчителю, не повторюй запис навмання (можна отримати дубль).

## 6. Журнал дій

Один рядок на урок — `mriia-core`, розділ 6. «Урок» — `<урок КТП> (ДД.ММ.РРРР)`; «Дія» — `конспект «<назва>» + ДЗ (<текст|1 файл>, здача ДД.ММ.РРРР) + файл «<назва>» (<КБ>)` для кожного з `lesson_files`; «Результат» — `опубліковано, перевірено` або що пішло не так; «Дані» — коміт із `mriia-core`, розділ 2. Відхилення (інша дата здачі за рішенням вчителя, лише конспект, без файлу) — у «Дія».

## 7. Звіт

Таблиця: клас, дата, що опубліковано, дата здачі ДЗ, результат перевірки. Окремо — уроки, які не публікувалися, і чому (блокери, немає уроку в Мрії, вчитель не погодив).

## Помилково опубліковане: виправлення й відкат

Сам не починай. Що й як виправляти чи прибирати (меню «⋯» карток уроку, що видаляється без підтвердження, чого не робити з ДЗ, яке вже здають) — `skills/mriia-lesson-publish/references/fix-and-undo.md`; прочитай його перед будь-якою такою дією. Протокол той самий: превʼю → «так» → дія → перевірка через GET → рядок у журналі з дією «виправлення: …» або «відкат: …».

## Пілот

Перевір це на самому початку роботи, бо тоді ж треба запам'ятати час (`date +%H:%M`). Є `data/notes/PILOT.md` (журнал пілоту в приватному репозиторії даних), класи запиту — у його шапці (`classes`), дата — між `start` і `end`: наприкінці роботи допиши рядок у його таблицю «Журнал» за правилом над нею (етап «публікація»). Інакше нічого не роби.
