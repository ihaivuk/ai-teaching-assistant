# Вигадана коренева папка файлів

Коренева папка файлів для `examples/data` (`root_candidates: ["@repo/examples/files"]` у `examples/data/config/storage.md`) — замість справжньої папки iCloud. Так публічні evals і запуски з `ATA_DATA=examples/data` не бачать файлів учителя.

Порожня: лише `materials/`, за якою її знаходять скрипти. Що скрипти чи evals запишуть сюди, у git не потрапляє (`.gitignore`).
