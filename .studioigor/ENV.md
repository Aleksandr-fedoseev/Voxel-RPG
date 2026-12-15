# Environment — Voxel RPG

<!-- Phase 4 (references/environment.md). Commands verified by a real run.
VERIFIED is switched only by `studio.py verify`. CAPTURE writes images to
.studioigor/captures/. -->
VERIFIED: no

## Installed
| tool | version | why |
|---|---|---|
| Rust | 1.99.1 | язык игры |
| Bevy | 0.20.1 (зафиксирована) | движок |
| Blender | 5.2.3 | превью воксельных моделей (headless) |
| yt-dlp | 2026.12.12 (uv tool) | кадры референсов |

## Agent integrations
- Blender headless: tools/voxel/render_blender.py; веб-просмотр: tools/voxel/viewer.html, creator.html (python -m http.server 8765)

## Commands
RUN: cargo run --release
TEST: cargo build
BUILD: cargo build --release
CAPTURE: VOXEL_AUTOATTACK=1 VOXEL_CAPTURE=$PWD/.studioigor/captures/gym/cap.png VOXEL_CAPTURE_AT=2.6,2.7 cargo run -q
EDITOR: python3 tools/voxel/export_game.py  # пересобрать модели → assets/game (оружие: tools/voxel/weapons.py)
MAP: cargo run --release -p voxel --example map -- assets/game/world.json /tmp/map.ppm 2100 2 0 -590  # карта острова сверху, 1 px = 1 м (размер, шаг, центр x z)
PLAN: python3 tools/world/plan.py  # набросок карты-плана → assets/world/plan_*.png (дальше править руками)
CAPTURE-ENV: VOXEL_START="x,z" (старт), VOXEL_ORBIT=<рад> (камера сбоку), VOXEL_PITCH, VOXEL_DIST, VOXEL_WEAPON=0..3, VOXEL_AUTOSPECIAL=1, VOXEL_TONEMAP; мир подгружается ~3 с — кадры не раньше 4 с

## Pitfalls
- Первая сборка Bevy ~8 минут; dev-профиль с opt-level 3 для зависимостей.
- niri растягивает окно по колонке — кадры CAPTURE ~936 px шириной.
