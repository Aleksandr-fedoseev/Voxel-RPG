# Decisions

One line = one decision. `by`: user — the user decided; agent — the agent decided on its own
(the user chose "you decide" or the question wasn't worth their time). A cancelled
decision is not deleted: a new line says "replaces #N".

| # | date | phase | decision | options | by | why |
|---|---|---|---|---|---|---|
| 1 | 2026-12-15 | 0 | project folder: ~/Документы/GitHub/voxel-rpg, рабочее название Voxel RPG | — | agent | все проекты пользователя лежат в ~/Документы/GitHub; название сменим после концепта |
| 2 | 2026-12-15 | 1 | мир: гибрид — ручное сюжетное ядро (как Готика) + процедурные дикие регионы для гринда (как Cube World) | гибрид / ручной / процедурный | user | раунд 1 |
| 3 | 2026-12-15 | 1 | масштаб: сначала демо (1 зона, 30–60 мин); одиночная игра | — | user | раунд 1 |
| 4 | 2026-12-15 | 3 | движок: Bevy + своё воксельное ядро отдельным крейтом (чанки, генерация, мешинг) | Bevy+своё ядро / свой движок wgpu / Fyrox | user | пользователь знает Bevy по Skybound Corsairs; свой движок с нуля не даёт выигрыша в скорости, но стоит месяцев |
| 5 | 2026-12-15 | 5 | ассеты: воксельные модели собирает агент Python-скриптами (tools/voxel) → .vox (MagicaVoxel/Goxel), превью рендерит Blender headless; персонажи — из частей с парящими кистями, анимация в коде | — | agent | пробный набор из 12 моделей вышел за один заход, пользователь сможет править .vox руками |
