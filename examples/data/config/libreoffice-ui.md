---
program: LibreOffice                 # як у таблиці classroom.md
version: 24.2.7                      # версія, з якої зроблено довідник; має починатися з версії в classroom.md
ui_language: uk
source: "libreoffice-l10n-uk 4:24.2.7-0ubuntu0.24.04.7, Ubuntu 24.04"
reference_dir: reference/libreoffice
generated: 2026-11-29
updated: 2026-11-29
---

# Довідник інтерфейсу LibreOffice

Меню й діалогові вікна LibreOffice мовою кабінету, витягнуті з файлів самої програми (структура меню й вікон) і її мовного пакета (написи). Це не звірені вчителем кроки (вони — у `menus.md`), а перелік назв, які справді є в програмі: за ним `lesson-practice` перевіряє кожну назву меню чи кнопки. Робить довідник `scripts/lo_ui.py dump` на Ubuntu з LibreOffice і мовним пакетом тієї ж версії, що в кабінеті; шукає й перевіряє — `lo_ui.py find` і `lo_ui.py check` (на будь-якому комп'ютері).

Інтерфейс — класичне меню. Форми Base в режимі дизайну відкриваються у вікні Writer.

## Вікна з меню

Ключ — модуль LibreOffice (папка `modules/<ключ>/menubar`), назва — програма (як у `menus.md`) і вікно через « / ».

| Ключ | Назва |
| --- | --- |
| swriter | LibreOffice Writer / основне вікно |
| scalc | LibreOffice Calc / основне вікно |
| simpress | LibreOffice Impress / основне вікно |
| sdraw | LibreOffice Draw / основне вікно |
| dbapp | LibreOffice Base / головне вікно бази даних |
| dbtable | LibreOffice Base / конструктор таблиці |
| dbtdata | LibreOffice Base / перегляд даних таблиці |
| dbquery | LibreOffice Base / конструктор запитів |
| dbrelation | LibreOffice Base / зв'язки |
| dbreport | LibreOffice Base / конструктор звітів |

## Групи діалогових вікон

Ключ — назва файлу `dialogs-<ключ>.md`, назва — заголовок файлу.

| Ключ | Назва |
| --- | --- |
| writer | Діалогові вікна Writer |
| calc | Діалогові вікна Calc |
| impress-draw | Діалогові вікна Impress і Draw |
| base | Діалогові вікна Base |
| chart | Діалогові вікна діаграм |
| shared | Спільні діалогові вікна (усі програми) |

## Назви в довіднику

Елементи вікон, заголовки колонок таблиць і інші слова довідника.

| Ключ | Назва |
| --- | --- |
| dialog | діалог |
| window | вікно |
| popover | спливне вікно |
| menu | меню |
| tab | вкладка |
| frame | рамка |
| expander | розгортання |
| label | напис |
| button | кнопка |
| toggle | кнопка-перемикач |
| check | прапорець |
| radio | перемикач |
| menubutton | кнопка-меню |
| menuitem | пункт меню |
| combo | список |
| option | варіант у списку |
| row | рядок списку |
| entry | поле |
| spin | лічильник |
| tool | інструмент |
| link | посилання |
| text | текст |
| column | стовпець |
| col_program | Програма |
| col_window | Вікно |
| col_path | Шлях |
| col_command | Команда |
| col_file | Файл |
| col_dialog | Діалог |
| col_place | Розташування |
| col_kind | Елемент |
| col_text | Напис |
| menus_title | Меню LibreOffice |
| no_title | без заголовка |
