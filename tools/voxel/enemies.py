"""Враги v3 в утверждённом стиле героя (Cube World / Trove + палитра «Готики»): гоблин и скелет.

Пропорции и приёмы из hero.py:
- масштаб 1 воксель = HS (0.07 м), SHADE = 0.085, bevel на всех объёмах;
- голова ~35–38% роста, рук нет — крупные парящие кисти 4×4×4 у груди под скруглённым плечом;
- модель смотрит в −y; части до зеркала собираются с оружием на +X (после mirror — в правой руке −X);
- гоблин ~0.8 роста героя (19 вокс ≈ 1.33 м) с длинным крючковатым носом, большими ушами и кинжалом;
- скелет в рост героя (23 вокс ≈ 1.61 м) без носа, с рёбрами, обрывками лат и ржавым зазубренным мечом.

python3 tools/voxel/enemies.py -> build/render/enemies_v3.json (сцена гоблин + герой + скелет для Blender).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import hero as H  # noqa: E402
from hero import HS, SHADE, SM  # noqa: E402
from voxlib import Model, hx, scene_object, write_scene  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

GOBLIN_PAL = {
    "skin": "#6e8444",
    "ear_in": "#7d684a",
    "hair": "#28221b",
    "eye": "#e8a828",
    "pupil": "#7a2418",
    "cloth1": "#5c4230",
    "cloth2": "#7c6c52",
    "leather": "#473122",
    "metal": "#7a8188",
    "white": "#ebe3ce",
    "dark": "#1c1819",
    "wood": "#6b482c",
}

SKELETON_PAL = {
    "bone": "#d8cfb8",
    "eye": "#6ad0de",
    "cloth1": "#542b27",
    "cloth2": "#3b3739",
    "leather": "#483324",
    "metal": "#737a82",
    "rust": "#6e5543",
    "dark": "#181518",
    "wood": "#593d27",
}


def resolve_parts(parts_sm, pal):
    rgb = {k: hx(v) for k, v in pal.items()}
    out = {}
    for name, sm in parts_sm.items():
        vox = {}
        for pos, (slot, sh) in sm.v.items():
            f = 1.0 + SHADE * sh
            vox[pos] = tuple(max(0, min(255, round(c * f))) for c in rgb[slot])
        out[name] = vox
    return out


def merged_model(name, parts_vox):
    m = Model(name)
    for vox in parts_vox.values():
        m.v.update(vox)
    return m


# ---------------------------------------------------------------- гоблин v3 (~0.8 героя)
def goblin_spec():
    # Тело: ноги 0..4 (hip=5), торс 5..10 (top=10, 6 вокс), голова 11..18 (8 вокс) -> 19 вокс (0.79× героя)
    hip, top, z0 = 5, 10, 11
    ez = z0 + 4
    c, w, lw = 4, 3, 3
    hz = top - 5  # 5..8

    leg_l, leg_r = SM(101), SM(102)
    for m, sx in ((leg_l, -1), (leg_r, 1)):
        xa, xb = sorted((sx * 1, sx * lw))
        m.box(xa, -3, 0, xb, 1, 1, "leather", 0, 0.15, bevel=3,
              shf=lambda x, y, z: -2 if z == 0 else 1)
        m.box(xa, -2, 2, xb, 1, hip - 1, "cloth2", -2, 0.15, bevel=1)
        m.box(xa, -2, hip - 1, xb, 1, hip - 1, "skin", -1, 0.1, bevel=1)

    torso = SM(103)
    torso.box(-w, -3, hip, w, 2, hip + 1, "cloth2", -1, 0.2, bevel=1)
    torso.box(-c, -3, hip + 2, c, 2, top, "cloth1", 0, 0.2, bevel=2)
    torso.box(-c - 1, -3, top - 2, c + 1, 2, top, "cloth1", 0, 0.2, bevel=2)
    torso.box(-c + 1, -3, top, c - 1, 2, top, "cloth1", 1, 0.15, bevel=1)
    # Вырез жилета на груди и перевязь
    torso.box(-1, -3, top - 1, 1, -3, top, "skin", 0)
    torso.set(0, -3, top - 2, "skin", -1)
    torso.paint(lambda x, y, z: abs(x) <= c and z == hip + 1, "leather", -1)
    torso.set(0, -4, hip + 1, "metal", 1)
    torso.box(w - 1, -4, hip, w, -4, hip + 1, "leather", 0)
    for i in range(4):
        z = hip + 2 + i
        x = -2 + i
        for y in (-3, 2):
            if (x, y, z) in torso.v:
                torso.set(x, y, z, "leather", 1)

    hand_l, hand_r = SM(104), SM(105)
    for m, sx in ((hand_l, -1), (hand_r, 1)):
        ha, hb = sorted((sx * (c + 2), sx * (c + 5)))
        m.box(ha, -2, hz, hb, 1, hz + 3, "skin", 0, 0.06, bevel=3)
        m.box(ha, -2, hz + 3, hb, 1, hz + 3, "leather", 0, 0.0, bevel=3)

    head = SM(106)
    zt = z0 + 7  # 11..18 (8 вокс)
    head.box(-4, -4, z0, 4, 3, zt, "skin", 0, 0.08, bevel=2,
             shf=lambda x, y, z: -1 if z <= z0 + 1 else 0)
    f = -4
    # Читаемые яркие гоблинские глаза на плоскости лица (брови не перекрывают свет сверху!)
    for sx in (-1, 1):
        head.set(sx * 3, f, ez, "eye", 1)
        head.set(sx * 2, f, ez, "pupil", 0)
        head.set(sx * 2, f, ez - 1, "skin", -1)
        # Нахмуренные брови в плоскости лица (как в hero.py)
        head.set(sx * 3, f, ez + 1, "hair", 0)
        head.set(sx * 2, f, ez + 1, "hair", -1)
    # Длинный крючковатый нос со светлой спинкой и нависающим кончиком
    head.set(0, f - 1, ez, "skin", 1)
    head.box(-1, f - 1, ez - 2, 1, f - 1, ez - 1, "skin", 0, bevel=1)
    head.set(0, f - 2, ez - 1, "skin", 1)
    head.set(0, f - 2, ez - 2, "skin", 0)
    head.set(0, f - 3, ez - 2, "skin", 0)
    head.set(0, f - 3, ez - 3, "skin", -1)
    # Широкая кривая ухмылка и острые нижние клыки по углам рта
    head.box(-1, f, z0 + 1, 1, f, z0 + 1, "dark", 1)
    head.set(-2, f, z0 + 1, "white", 0)
    head.set(2, f, z0 + 1, "white", -1)
    # Морщина на лбу
    head.box(-2, f, ez + 2, 1, f, ez + 2, "skin", -1)
    # Крупные острые уши в стороны (y = -2..0), хорошо читаемые в фас и 3/4
    for sx in (-1, 1):
        head.box(sx * 5, -2, ez - 1, sx * 5, 0, ez + 1, "skin", 0)
        head.set(sx * 5, -2, ez, "ear_in", 0)
        head.box(sx * 6, -2, ez, sx * 6, 0, ez + 1, "skin", 0)
        head.set(sx * 6, -2, ez, "ear_in", -1)
        head.box(sx * 7, -1, ez + 1, sx * 7, 0, ez + 2, "skin", 0)
        head.set(sx * 8, 0, ez + 2, "skin", 1)
    # Короткий рваный чуб-ирокез без лишней высоты (силуэт компактный ~0.8 героя)
    head.box(-2, -1, zt, 2, 3, zt, "hair", -2, 0.25, bevel=1)
    head.box(-1, -1, zt + 1, 1, 2, zt + 1, "hair", 0, 0.2, bevel=1)
    head.set(0, 1, zt + 2, "hair", 1)

    weapon = SM(107)
    wx = c + 3
    # Острый зазубренный гоблинский кинжал с сужающимся клинком
    weapon.set(wx, -1, hz - 2, "metal", -1)
    weapon.box(wx, -1, hz - 1, wx, 0, hz + 3, "wood", 0, 0.15)
    weapon.box(wx, -2, hz + 4, wx, 1, hz + 4, "metal", -1)
    weapon.box(wx, -2, hz + 5, wx, 0, hz + 8, "metal", 0,
               shf=lambda a, y, z: 2 if y == -2 else (-1 if y == 0 else 0))
    weapon.v.pop((wx, -2, hz + 7), None)  # боевая зазубрина
    weapon.box(wx, -2, hz + 9, wx, -1, hz + 10, "metal", 1,
               shf=lambda a, y, z: 1 if y == -2 else 0)
    weapon.set(wx, -2, hz + 11, "metal", 2)

    parts = resolve_parts(
        {"leg_l": leg_l, "leg_r": leg_r, "torso": torso, "head": head,
         "hand_l": hand_l, "hand_r": hand_r, "weapon": weapon},
        GOBLIN_PAL,
    )
    return dict(parts=parts, hip=hip, top=top, z0=z0, hz=hz, c=c)


# ---------------------------------------------------------------- скелет v3 (рост как у героя)
def skeleton_spec():
    # Рост как у героя (human m): ноги 0..5 (hip=6), торс 6..13 (top=13, 8 вокс), голова 14..22 (9 вокс -> 23 вокс)
    hip, top, z0 = 6, 13, 14
    ez = z0 + 4
    c, w, lw = 5, 4, 3
    hz = top - 6  # 7..10

    leg_l, leg_r = SM(201), SM(202)
    for m, sx in ((leg_l, -1), (leg_r, 1)):
        xa, xb = sorted((sx * 1, sx * lw))
        m.box(xa, -3, 0, xb, 1, 1, "leather", -1, 0.15, bevel=3,
              shf=lambda x, y, z: -2 if z == 0 else 0)
        bx = sx * 2
        m.box(bx, -1, 2, bx, 0, hip - 1, "bone", -1, 0.08)
        m.box(min(sx * 1, sx * 3), -2, 4, max(sx * 1, sx * 3), 0, 4, "bone", 0, bevel=1)

    torso = SM(203)
    # Таз + рваный ремень и потрёпанная набедренная ткань (талия hip+2 остаётся узким позвоночником!)
    torso.box(-w, -2, hip, w, 2, hip + 1, "bone", -1, 0.08, bevel=1)
    torso.paint(lambda x, y, z: abs(x) <= w and z == hip + 1, "leather", -1)
    torso.set(0, -3, hip + 1, "rust", 1)
    torso.box(-2, -3, hip - 1, 1, -3, hip + 1, "cloth1", 0, 0.15)
    torso.v.pop((1, -3, hip - 1), None)
    torso.box(-2, 2, hip - 1, 2, 2, hip + 1, "cloth1", -1, 0.15)

    # Позвоночник на всю высоту торса
    torso.box(-1, 1, hip + 2, 1, 2, top, "bone", -1, 0.08)
    torso.box(0, 2, hip + 2, 0, 2, top, "bone", 1)
    # Тёмная глубина внутри грудной клетки
    torso.box(-c + 1, -1, hip + 3, c - 1, 1, top - 1, "dark", 0, bevel=2)
    # Скруглённые дуги рёбер (3 яруса: hip+3, hip+5, top-1) — бока уходят глубже по y для цилиндрической формы
    for z, hw in ((hip + 3, c - 1), (hip + 5, c), (top - 1, c + 1)):
        for x in range(-hw, hw + 1):
            ax = abs(x)
            y_front = -3 if ax <= hw - 2 else -2
            for y in range(y_front, 3):
                if ax == hw and y in (y_front, 2):
                    continue
                on_shell = (y in (y_front, 2)) or (ax >= hw - 1)
                if on_shell:
                    torso.set(x, y, z, "bone", 0 if y < 0 else -1, 0.05)
    # Грудина спереди и скруглённые ключицы
    torso.box(0, -3, hip + 3, 0, -3, top, "bone", 1)
    torso.box(-c, -2, top, c, 2, top, "bone", 0, 0.06, bevel=2)
    # Остаток тёмного латного наплечника на левом плече
    torso.box(-c - 1, -3, top - 2, -c + 2, 2, top, "metal", -1, 0.12, bevel=2)
    torso.paint(lambda x, y, z: x <= -c + 1 and z == top - 2, "rust", 0, 0.15)

    hand_l, hand_r = SM(204), SM(205)
    for m, sx in ((hand_l, -1), (hand_r, 1)):
        ha, hb = sorted((sx * (c + 2), sx * (c + 5)))
        m.box(ha, -2, hz, hb, 1, hz + 3, "bone", 0, 0.06, bevel=3,
              shf=lambda x, y, z: -2 if (y == -2 and z == hz) else 0)
        m.box(ha, -2, hz + 3, hb, 1, hz + 3, "metal", -1, 0.08, bevel=3)

    head = SM(206)
    zt = z0 + 8  # 14..22 (9 вокс)
    head.box(-4, -4, z0 + 2, 4, 3, zt, "bone", 0, 0.06, bevel=2,
             shf=lambda x, y, z: 1 if z >= zt - 1 else 0)
    # Узкая нижняя челюсть + выраженные скулы по бокам (впалые щёки под скулами!)
    head.box(-3, -4, z0, 3, 1, z0 + 1, "bone", -1, 0.05, bevel=1)
    head.box(-3, -3, z0 + 2, 3, 2, z0 + 2, "bone", -1)
    head.sym(4, -3, z0 + 3, 4, 0, z0 + 4, "bone", 0)  # скуловая дуга
    f = -4
    # Глубокие глазницы (без носа — чистая гладкая переносица!)
    for sx in (-1, 1):
        head.box(min(sx * 2, sx * 3), f, ez - 1, max(sx * 2, sx * 3), f + 1, ez, "dark", 0)
        head.set(sx * 2, f, ez - 1, "eye", 1)
        head.box(min(sx * 2, sx * 3), f, ez + 1, max(sx * 2, sx * 3), f, ez + 1, "bone", 1)
    # Сжатые зубы черепа с вертикальными теневыми бороздками (без чёрных точек спереди)
    for x in range(-2, 3):
        head.set(x, f, z0 + 1, "bone", 1 if x % 2 == 0 else -3)
        head.set(x, f, z0, "bone", -1 if x % 2 == 0 else -3)
    head.sym(3, -3, z0 + 1, 3, -2, z0 + 1, "dark", 0)  # впадины щёк по бокам челюсти
    # Трещина на виске
    head.set(-2, -3, zt - 1, "bone", -3)
    head.set(-3, -3, zt - 2, "bone", -3)
    head.set(-3, -2, zt - 3, "bone", -2)

    weapon = SM(207)
    wx = c + 3
    # Старый потемневший меч с бурой патиной у гарды и одной чёткой боевой зазубриной
    weapon.box(wx, -1, hz - 2, wx, 0, hz - 2, "rust", -1)
    weapon.box(wx, -1, hz - 1, wx, 0, hz + 4, "wood", -1, 0.15)
    weapon.box(wx, -3, hz + 5, wx, 2, hz + 5, "rust", -1)
    weapon.v.pop((wx, 2, hz + 5), None)
    weapon.box(wx, -1, hz + 6, wx, 0, hz + 17, "metal", 0,
               shf=lambda a, y, z: 1 if y == -1 else -1)
    for rz, ry in ((hz + 6, 0), (hz + 7, 0), (hz + 8, 0), (hz + 7, -1), (hz + 13, 0)):
        weapon.set(wx, ry, rz, "rust", 0)
    weapon.v.pop((wx, -1, hz + 13), None)
    weapon.set(wx, -1, hz + 18, "metal", 1)

    parts = resolve_parts(
        {"leg_l": leg_l, "leg_r": leg_r, "torso": torso, "head": head,
         "hand_l": hand_l, "hand_r": hand_r, "weapon": weapon},
        SKELETON_PAL,
    )
    return dict(parts=parts, hip=hip, top=top, z0=z0, hz=hz, c=c)


def main():
    gob = goblin_spec()
    skel = skeleton_spec()
    m_gob = merged_model("goblin_v3", gob["parts"])
    m_hero = H.resolve(H.compose("human", "m", "wanderer", "short", "short", "sword"), {})
    m_hero.name = "hero_ref"
    m_skel = merged_model("skeleton_v3", skel["parts"])

    for m in (m_gob, m_hero, m_skel):
        (_, _, z0), (_, _, z1) = m.bounds()
        print(f"{m.name:12s} всего z={z1 - z0 + 1:2d} вокс ({(z1 - z0 + 1) * HS:.2f} м), вокселей={len(m.v)}")

    objs = [
        scene_object(m_gob, HS, (-1.35, 0.0, 0.0), rot=-18),
        scene_object(m_hero, HS, (0.0, 0.0, 0.0), rot=-18),
        scene_object(m_skel, HS, (1.45, 0.0, 0.0), rot=-18),
    ]
    out_dir = os.path.join(ROOT, "build", "render")
    os.makedirs(out_dir, exist_ok=True)
    scene_path = os.path.join(out_dir, "enemies_v3.json")
    write_scene(
        scene_path,
        objs,
        camera={"mode": "ortho", "az": 20, "el": 11, "zoom": 1.05},
        ground=True,
        bg="#4a5160",
    )
    print("Сцена записана:", scene_path)


if __name__ == "__main__":
    main()
