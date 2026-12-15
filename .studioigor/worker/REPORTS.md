# Отчёты воркера

Воркер дописывает сюда отчёт после каждой задачи (см. TEAM.md, п. 6).

## W1. Звук боя (`0e514d9`)
- **Сделано:** процедурный генератор `tools/sfx/make_sfx.py` создаёт 16 WAV-звуков (16 бит, 44.1 кГц, моно, 0.16–0.56 с, пик 0.92, края = 0 без щелчков). Плагин `crates/game/src/audio.rs` слушает все 13 вариантов `GameEvent` (предупреждения в `events.rs` ушли), задаёт разброс высоты ±8% и громкости ±10%, затухание по дистанции, масштаб урона в `HeroHurt`, пониженный тон (×0.66) и усиление (×1.35) для огра (`Kind::Troll`). Перезагрузка `mix.json` на лету по `F5`.
- **Файлы:** `tools/sfx/make_sfx.py`, `assets/sfx/*.wav`, `assets/sfx/mix.json`, `crates/game/src/audio.rs`, `crates/game/src/main.rs`, `crates/game/Cargo.toml`, `Cargo.lock`.
- **Проверка:** `python3 tools/sfx/make_sfx.py` (таблица длительностей, пиков и краёв), `cargo build` без новых предупреждений, прогон с `VOXEL_AUTOATTACK=1` — ошибок загрузки нет, все боевые события триггерят спавн `AudioPlayer`.
- **Что послушать:** баланс серии `swing_1..3` относительно `hit`/`hit_crit` (металлический звон крита), глухой удар `slam`, рассыпание кубиков `kill`, рык и удары огра, лёгкий свист уклонения `evade`. Подкрутить уровни можно прямо в бою через `assets/sfx/mix.json` + `F5`.

## W2. Гоблин и скелет v3 в стиле героя (`9006207`)
- **Сделано:** создан `tools/voxel/enemies.py` на приёмах `hero.py` (`SM`, `HS=0.07`, `SHADE=0.085`, bevel-скосы, голова ~35–38%, парящие кисти 4×4×4 с манжетами, приглушённая палитра «Готики»). Гоблин (~0.8 роста героя, 21 вокс с чубом): крючковатый нос, большие уши в стороны, янтарные глаза, клыки и зазубренный кинжал. Скелет (в рост героя, 26 вокс с мечом): череп без носа с трещиной и сжатыми зубами, скруглённые дуги рёбер с пустой талией-позвоночником, латный наплечник и потемневший меч с патиной ржавчины и щербиной. Проведено 4 рендера / 3 цикла критики в Blender (`.studioigor/captures/lookdev/enemies_v3.png`). В `export_game.py` добавлены `enemy_v3_model`, `goblin_model` и `skeleton_model` (`hero/troll/arena` не затронуты).
- **Файлы:** `tools/voxel/enemies.py`, `tools/voxel/export_game.py`, `assets/game/goblin.json`, `assets/game/skeleton.json`.
- **Проверка:** превью Blender `.studioigor/captures/lookdev/enemies_v3.png` (гоблин, герой, скелет рядом) и игровые кадры `VOXEL_AUTOATTACK=1 VOXEL_CAPTURE=.../w2_goblins.png VOXEL_CAPTURE_AT=1.8,2.6 cargo run -q` — новые гоблины в бою, замах, шаги и удары кинжалом анимируются штатно.
- **Что осталось:** по условию задачи скелет экспортирован в `assets/game/skeleton.json`, в игру не подключён (ждёт менеджера). Новых задач в `TEAM.md` нет — задач нет.

## W3. Доводка лиц гоблина и черепа скелета (`5663e57`)
- **Сделано:** изучены референсы `refs/cubeworld/*.jpg` и `refs/cw_races/*.jpg`, проведено 4 рендера / 3 цикла критики в Blender с общим и крупным планом голов (`.studioigor/captures/lookdev/enemies_v4.png`). У гоблина убраны все тёмные пятна и шум на лице (кожа строго в пределах ±1 ступени), сделаны крупные глаза 2×2 (яркий янтарный зрачок + тёмный край), брови на 1 ступень темнее кожи, цельный длинный нос шириной 2 вокселя (+1 ступень светлее щёк) отдельно от линии рта; чуб и уши сохранены. У скелета череп скруглён по куполу и углам, лоб поднят выше, затылок расширен относительно лица с бесшовными висками, посередине высоты вырезаны глубокие почти чёрные глазницы 3×3 с тусклым голубым огоньком 1×1 внутри, нижняя челюсть сужена на 1 воксель с каждой стороны с одним чистым рядом зубов; меч расширен до 3 вокселей с массивной гардой и отдельными пятнами ржавчины.
- **Файлы:** `tools/voxel/enemies.py`, `assets/game/goblin.json`, `assets/game/skeleton.json`.
- **Проверка:** превью Blender `.studioigor/captures/lookdev/enemies_v4.png` (общий план + крупные портреты голов рядом с героем) и игровой кадр `.studioigor/captures/gym/w3_goblins.png`.
- **Что осталось:** по плану перехожу к W4 (набор природы).

## W4. Набор природы в стиле Cube World (`9cadfc0`)
- **Сделано:** написан `tools/voxel/nature.py` и экспортирован `assets/game/nature.json` (scale 0.1 м, z вверх, min z=0, центр основания (0,0), ступенчатые чистые палитры без шума). Проведено 3 итерации рендера/критики в Blender (`.studioigor/captures/lookdev/nature_v1.png`) в сравнении с референсами Cube World: уплотнены стволы и кроны дубов, сглажен градиент сфер, добавлены чечевички берёз по всей окружности, переделаны силуэты валунов и органичный мох на бревне.
- **Модели (высота м / вокселей):** `oak_1` 5.4 / 26299, `oak_2` 6.2 / 44522, `oak_3` 6.8 / 55524; `birch_1` 5.8 / 7461, `birch_2` 6.5 / 8262; `pine_1` 6.4 / 12065, `pine_2` 7.6 / 18949; `bush_1` 0.7 / 431, `bush_2` 0.9 / 907, `bush_3` 1.1 / 1759; `grass_1` 0.4 / 20, `grass_2` 0.5 / 31, `grass_3` 0.6 / 41, `grass_4` 0.5 / 38; `flowers_1` 0.6 / 50 (жёлт.), `flowers_2` 0.6 / 47 (син.), `flowers_3` 0.6 / 41 (бел.), `flowers_4` 0.6 / 42 (красн.); `rock_1` 0.6 / 244, `rock_2` 1.0 / 729, `rock_3` 1.3 / 1951; `stump` 0.6 / 253, `log` 0.6 / 468.
- **Файлы:** `tools/voxel/nature.py`, `assets/game/nature.json`.
- **Проверка:** `python3 tools/voxel/nature.py`, превью Blender `.studioigor/captures/lookdev/nature_v1.png` (все 23 модели на поляне рядом с героем).
- **Что осталось:** перехожу к W6 (природа по биомам).

## W6. Природа по биомам (`f908083`)
- **Сделано:** `tools/voxel/nature.py` дополнен 40 новыми биомными моделями (всего 63 в `assets/game/nature.json`, scale 0.1 м, z=0, чистые палитры Cube World). Превью 5 полос-биомов с героем: `.studioigor/captures/lookdev/nature_biomes.png` (2 итерации: утончены снежные шапки на `pine_snow_*` для контраста с хвоёй, уплотнена крона `oak_big`).
- **Таблица новых моделей (модель → биом → высота м → вокселей):**
  - **Луг:** `flowers_5` 0.6/59, `flowers_6` 0.5/46, `grass_tall_1` 0.7/43, `grass_tall_2` 0.9/66, `grass_tall_3` 1.0/84, `oak_big` 8.4/74452, `haystack` 1.8/4428 (+ W4 `flowers_1..4`, `grass_1..4`, `oak_1..3`).
  - **Лес:** `fern_1` 0.4/54, `fern_2` 0.5/84, `fern_3` 0.5/108, `mushroom_1` 0.6/57, `mushroom_2` 0.6/69, `mushroom_3` 0.6/57, `mushroom_4` 0.6/69, `log_moss` 0.7/524, `stump_moss` 0.7/269, `bush_berry` 1.0/1159, `pine_old` 10.8/33240 (+ W4 `pine_1..2`, `stump`, `log`).
  - **Холмы:** `birch_3` 5.2/7055, `bush_dry_1` 0.7/557, `bush_dry_2` 1.1/1723, `rock_flat_1` 0.5/375, `rock_flat_2` 0.6/1033, `grass_dry_1` 0.6/39, `grass_dry_2` 0.8/58 (+ W4 `birch_1..2`).
  - **Горы:** `pine_snow_1` 6.6/12981, `pine_snow_2` 8.0/21555, `boulder_snow_1` 1.0/753, `boulder_snow_2` 1.4/1900, `crystal_1` 1.3/423, `crystal_2` 1.7/570, `grass_alpine_1` 0.6/38, `grass_alpine_2` 0.7/47.
  - **Берег/вода:** `reeds_1` 1.0/69, `reeds_2` 1.3/97, `reeds_3` 1.5/127, `lily_1` 0.1/40, `lily_2` 0.3/60, `driftwood` 0.5/168, `shell_rock` 0.7/501.
- **Файлы:** `tools/voxel/nature.py`, `assets/game/nature.json`.
- **Проверка:** `python3 tools/voxel/nature.py`, превью Blender `.studioigor/captures/lookdev/nature_biomes.png`.
- **Что осталось:** перехожу к W7 (стартовое меню и пауза).

## W7. Стартовое меню, пауза и настройки (`eb15145`)
- **Сделано:** создан `crates/game/src/menu.rs` (подключён в `main.rs`) и `assets/game/game.json` (`title`/`subtitle`). При запуске поверх живого мира на паузе (`Time<Virtual>` на паузе, `InputBlocked(true)`, курсор освобождён) открывается главное меню в тёмно-золотом «готичном» стиле с двойной рамкой, шрифтами `FxAssets.font`/`font_bold`, подсветкой кнопок при наведении (`Hovered`) и звуком клика `assets/sfx/ui_click.wav` (добавлен в `tools/sfx/make_sfx.py`). Кнопки: Новая игра, Продолжить (серая неактивная), Настройки (громкость → `Settings.volume` + `GlobalVolume`, чувствительность → `Settings.mouse_sens`, полный экран → `WindowMode::BorderlessFullscreen`/`Windowed`, Назад), Выход. По `Esc` в игре открывается меню паузы (Продолжить, Настройки, В главное меню, Выход); при закрытии снимаются пауза и `InputBlocked(false)`, курсор захватывается, клик ЛКМ очищается чтобы не триггерить удар. При `VOXEL_CAPTURE` меню скрыто; для кадров добавлен `VOXEL_MENU=1|side|settings|pause`.
- **2 варианта главного меню (кадры):** центр `.studioigor/captures/gym/w7_menu_center.png` (выбран по умолчанию) и боковая панель слева `.studioigor/captures/gym/w7_menu_side.png` (открывает мир справа); также сняты `w7_menu_settings.png`, `w7_menu_pause.png` и `w7_gameplay.png`.
- **Файлы:** `crates/game/src/menu.rs`, `crates/game/src/main.rs`, `assets/game/game.json`, `tools/sfx/make_sfx.py`, `assets/sfx/ui_click.wav`.
- **Проверка:** `cargo build` без ошибок и предупреждений; все 5 кадров просмотрены глазами.
- **Замечание менеджеру:** в `player.rs` можно при желании умножить `tuning.cam_sens` на `settings.mouse_sens` из `crate::menu::Settings` (чужой файл не правил). Перехожу к W8 (предметы мира для мест).

## W8. Предметы мира для мест (`5cfab29`)
- **Сделано:** создан `tools/voxel/props.py` → `assets/game/props.json` (scale 0.1 м, z=0, центр основания (0,0), стиль Cube World без шума, 38 моделей в 4 группах).
  - **Деревня (16):** `fence_1` (1.2м/348), `fence_2` (1.1м/310), `gate` (2.7м/1394), `well` (2.7м/1774), `cart` (1.2м/994), `barrel` (0.9м/317), `crate_1` (0.8м/512), `crate_2` (1.0м/1000), `sack` (0.8м/186), `bench` (0.5м/175), `table` (0.8м/282), `lantern_post` (2.9м/389), `signpost` (2.4м/284), `market_stall` (2.6м/3448), `anvil` (1.1м/411), `firewood_pile` (1.0м/828).
  - **Лагерь (8):** `tent_1` (1.8м/1061), `tent_2` (2.2м/1966), `campfire_big` (1.2м/480), `palisade` (2.6м/1501), `watchtower` (5.7м/4694), `banner_1..3` (3.1м/236, красный/синий/зелёный).
  - **Руины (9):** `ruin_wall_1..3` (1.8–2.3м/1800–2812), `ruin_arch` (3.2м/2065), `ruin_pillar_1` (3.4м/1946), `ruin_pillar_2` (2.0м/968), `statue_broken` (2.6м/2576), `altar` (1.6м/2356), `stairs_stone` (1.7м/3750).
  - **Логово (5):** `bones_1` (0.6м/142), `bones_2` (0.9м/128), `nest` (0.8м/1146), `spikes` (1.5м/319), `cage` (2.1м/920).
- **Файлы:** `tools/voxel/props.py`, `assets/game/props.json`.
- **Проверка:** `python3 tools/voxel/props.py`, превью Blender `.studioigor/captures/lookdev/props_v1.png` (4 группы + герой в центре для масштаба).
- **Что осталось:** перехожу к W5 (герой v6 и видимая экипировка).

## W5 (частично: экипировка `1d9131e`, откат `hero.py`/`hero.json` к main `acc48f8`)
- **Сделано:** до обновления TEAM.md был создан `tools/voxel/equipment.py` → `assets/game/equipment.json` (scale 0.07, 9 предметов: `helm_leather`, `helm_iron`, `helm_hood`, `pauldrons_leather`, `pauldrons_iron`, `cloak`, `chest_leather`, `chest_chain`, `chest_plate`, координаты в сетке `hero.json` относительно `pivot.z`, `origin = Vec3::new(0.5, 0.0, 0.0)`). После `git merge main` увидел, что W5 забрал менеджер — откатил `tools/voxel/hero.py` и `assets/game/hero.json` к `main`, чтобы не было конфликтов; `equipment.py` и `equipment.json` оставил (превью `.studioigor/captures/lookdev/hero_v6.png`).

## W9. Гоблины v5 в стиле Veloren, 2 вида (`aa72f61`)
- **Сделано:** изучены референсы `refs/veloren_goblins/*.png`, проведено 3 итерации рендера/критики в Blender (`.studioigor/captures/lookdev/goblins_v5.png`). Оба вида имеют огромную голову (~45–50% роста), тёмно-оливковую кожу с плавными ступенями без шума, светло-оливковый выступающий подбородок, широкий красный оскал с раздельными зубами и клыками, крупные горящие глаза 2×2 с нависшими бровями и длинные острые уши в стороны.
  - **Разбойник (`goblin.json`):** 1.47 м (21 вокс, ~0.77 героя, 1659 вокс), растрёпанные рыжие лохмы с чёлкой, меховая накидка из шкуры, пояс с мешочком, бинтованные кисти 4×4×4, зазубренный нож.
  - **Громила (`goblin_brute.json`):** 1.75 м (25 вокс, ~0.95 героя, 2135 вокс), широкое сутулое тело, кость поперёк головы + красный гребень до лба, жёлто-зелёные глаза, кожаный наплечник с костяным шипом, кулаки 5×4×4, тяжёлая шипастая дубина.
- **Файлы:** `tools/voxel/enemies.py`, `tools/voxel/export_game.py`, `assets/game/goblin.json`, `assets/game/goblin_brute.json`.
- **Проверка:** превью Blender `.studioigor/captures/lookdev/goblins_v5.png` и игровой кадр `.studioigor/captures/gym/w9_goblins_v5.png` (новые гоблины-разбойники в бою, анимации и удары штатные).
- **Что осталось:** `goblin_brute.json` готов к подключению менеджером. Перехожу к W10 (деревья: толще стволы, видимые ветки).
