---
name: lesson-slides
description: Створює до уроку інформатики презентацію, флеш-картки, паперові картки для друку й короткий текст для презентера лише з матеріалу lesson.md, у стилі за профілем класу. Українською.
version: 0.1.0
---

# Слайди й картки

Спершу прочитай `lesson-core`. Потрібен `lesson.md` (`lesson-content`). Усе, що зʼявляється на слайдах, має бути в `lesson.md`. Правила — `rules.presentation`, `rules.flashcards`, `rules.print_cards`, `rules.presenter_notes`, `rules.general`.

Працюй у тимчасовій папці; готове клади у файли `days[].files` (`lesson-core`, розділ 4).

## Презентація

Де можливо, замість тексту використовуй схеми й інфографіку (`flow`, `hub`, `timeline`, `tree`, `array`, `array_ops`, `pipeline`). Склади `slides.json` за `lesson.md` і збери:

```bash
node "$REPO/skills/lesson-slides/scripts/build_deck.js" slides.json out.pptx
```

Шапка JSON: `title`, `theme` (`bright` — якщо профіль просить яскраві кольори, `calm` — стриманий стиль), `mascot` (чи потрібен персонаж), `slides[]`. У кожного слайда: `type`, `title`, `section`, `notes` (текст для доповідача).

| `type` | Поля |
| --- | --- |
| `title` | `subtitle` |
| `message` | `sender`, `text`, `question`, `options[]` (проблемна ситуація) |
| `columns` | `items[]` {`n`, `head`, `body`}, `footer` |
| `tiles` | `items[]` {`icon`, `head`, `body`, `example_label`, `example`}: 1–2 — великі, з прикладом; 3–6 — сітка |
| `panels` | 2 `items[]`, `callout` {`value`, `text`} |
| `flow` | `term`, `definition`, `nodes[]` {`icon`, `label`}, `footer`, `arrows` (`false` — без стрілок, якщо це не послідовність) |
| `rows` | `term`, `definition`, `items[]` {`icon`, `text`} (до 5) |
| `spotlight` | `icon`, `term`, `definition`, `caption`, `box_title`, `box_items[]` |
| `stats` | `items[]` {`value`, `text`} («Цікаво знати») |
| `table` | `headers[]`, `rows[][]` |
| `code` | `code[]` (рядки програми), `points[]` (пояснення), `code_size` |
| `hub` | `center`, `nodes[]` {`icon`, `label`, `text`} (до 6): ідея в центрі, навколо картки |
| `timeline` | `items[]` {`value`, `text`}, `dark` |
| `tree` | `root`, `children[]` {`head`, `text` або `items[]`} |
| `array` | `name`, `values[]`, `index_label`, `points[]`: масив із індексами |
| `array_ops` | `rows[]` {`code`, `before[]`, `after[]`, `gone[]`, `mark[]`}: як змінюється масив |
| `pipeline` | `steps[]` {`title`, `text`, `value`, `icon`, `code`}, `footer`, `footer_code` |
| `numbered` | `items[]` (до 6, гра) |
| `steps` | `steps[]` (до 6), `note_title`, `note_lines[]`, `note_accent` |
| `summary` | `left_title`, `left_items[]`, `right_title`, `right_items[]` |
| `closing` | `tasks[]`, `thanks` |

Значки — назви з `react-icons/fa` (`FaEnvelope`, `FaUsers`…).

## Флеш-картки й паперові картки

Один спільний `cards.json`: `title`, `theme`, `mascot`, `counter` (рядок із `{n}` і `{total}`), `header_lines`, `cards[]` {`q`, `a`}. Картки беруться з банку запитань `lesson.md`.

```bash
node "$REPO/skills/lesson-slides/scripts/build_cards.js" cards.json flash.pptx
node "$REPO/skills/lesson-slides/scripts/build_print_cards.js" cards.json print.docx
```

## Текст для презентера

Спершу відрендери презентацію в `slide-NN.jpg` (`lesson-core`, розділ 8). Потім `notes.json`: `header_lines`, `title`, `columns[]` (дві назви), `key_title`, `key_points[]` (що мають засвоїти учні), `rows[]` — по одному тексту на слайд: речення, які вчитель скаже класу, розгорнуто.

```bash
node "$REPO/skills/lesson-slides/scripts/build_presenter.js" notes.json thumbs_dir out.docx
```

## Перевірка

Відрендери все й подивись кожен слайд і сторінку. Виправ переповнення, перекриття, низький контраст.
