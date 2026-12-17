# Вигадана коренева папка файлів

Коренева папка файлів для `examples/data` (`root_candidates: ["@repo/examples/files"]` у `examples/data/config/storage.md`) — замість справжньої папки iCloud. Так публічні evals і запуски з `ATA_DATA=examples/data` не бачать файлів учителя.

Майже порожня: `materials/`, за якою її знаходять скрипти, і вигаданий матеріал одного уроку — `lessons/2026-27-s1/base/grade-09/lesson-15/lesson.md` (9 клас, «Опрацювання списків»), для evals тестів з кодом. Цей файл додано в git примусово (`git add -f`); що скрипти чи evals запишуть сюди, у git не потрапляє (`.gitignore`).
