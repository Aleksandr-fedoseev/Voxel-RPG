"""Враги v4 в стиле Cube World / героя: доведённые лица гоблина и череп/меч скелета (W3).

python3 tools/voxel/enemies.py -> build/render/enemies_v4_full.json и enemies_v4_heads.json
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import hero as H  # noqa: E402
from hero import HS, SHADE, SM  # noqa: E402
from voxlib import Model, hx, scene_object, write_scene  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

GOBLIN_PAL = {
    "skin": "#738c46",
    "ear_in": "#806d4e",
    "hair": "#28221c",
    "eye": "#f7b728",
    "eye_dk": "#9e5c14",
    "eye_rim": "#261e18",
    "cloth1": "#5c4230",
    "cloth2": "#7c6c52",
    "leather": "#473122",
    "metal": "#7a8188",
    "white": "#ece5d2",
    "dark": "#241d1b",
    "wood": "#6b482c",
}

SKELETON_PAL = {
    "bone": "#dcd4be",
    "socket": "#14161a",
    "eye": "#2d6d80",
    "cloth1": "#542b27",
    "leather": "#483324",
    "metal": "#7c848c",
    "rust": "#7a4e33",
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


def mx(x):
    return -1 - x


# ---------------------------------------------------------------- гоблин v4 (~0.8 героя, чётная сетка под нос 2 вокс)
def goblin_spec():
    hip, top, z0 = 5, 10, 11
    zt = z0 + 8  # 11..19 (9 вокс голова — ~38% роста, просторное чистое лицо как в CW)
    ez = z0 + 4  # глаза 2×2 на z = 15..16
    hz = top - 5

    leg_l, leg_r = SM(101), SM(102)
    for m, xs in ((leg_l, (-4, -2)), (leg_r, (mx(-2), mx(-4)))):
        xa, xb = sorted(xs)
        m.box(xa, -3, 0, xb, 1, 1, "leather", 0, 0.08, bevel=3,
              shf=lambda x, y, z: -1 if z == 0 else 1)
        m.box(xa, -2, 2, xb, 1, hip - 1, "cloth2", -1, 0.08, bevel=1)
        m.box(xa, -2, hip - 1, xb, 1, hip - 1, "skin", -1, 0.0, bevel=1)

    torso = SM(103)
    torso.box(-4, -3, hip, 3, 2, hip + 1, "cloth2", -1, 0.1, bevel=1)
    torso.box(-5, -3, hip + 2, 4, 2, top, "cloth1", 0, 0.1, bevel=2)
    torso.box(-6, -3, top - 2, 5, 2, top, "cloth1", 0, 0.1, bevel=2)
    torso.box(-4, -3, top, 3, 2, top, "cloth1", 1, 0.08, bevel=1)
    torso.box(-2, -3, top - 1, 1, -3, top, "skin", 0)
    torso.box(-1, -3, top - 2, 0, -3, top - 2, "skin", -1)
    torso.paint(lambda x, y, z: -5 <= x <= 4 and z == hip + 1, "leather", -1)
    torso.box(-1, -4, hip + 1, 0, -4, hip + 1, "metal", 1)
    torso.box(2, -4, hip, 3, -4, hip + 1, "leather", 0)
    for i in range(4):
        z = hip + 2 + i
        x = -3 + i
        for y in (-3, 2):
            if (x, y, z) in torso.v:
                torso.set(x, y, z, "leather", 1)

    hand_l, hand_r = SM(104), SM(105)
    for m, xs in ((hand_l, (-10, -7)), (hand_r, (6, 9))):
        ha, hb = sorted(xs)
        m.box(ha, -2, hz, hb, 1, hz + 3, "skin", 0, 0.0, bevel=3)
        m.box(ha, -2, hz + 3, hb, 1, hz + 3, "leather", 0, 0.0, bevel=3)

    head = SM(106)
    # Чистая гладкая кожа без пятен (j=0.0, градация строго в пределах ±1 ступени)
    head.box(-5, -4, z0, 4, 3, zt, "skin", 0, 0.0, bevel=2,
             shf=lambda x, y, z: -1 if (z == z0 and y > -4) else 0)
    f = -4
    # Крупные глаза 2×2: цельный горящий янтарный глаз с тёмным внешним краем + брови на 1 ступень темнее кожи
    for x_in, x_out in ((-2, -3), (1, 2)):
        head.set(x_in, f, ez, "eye", 0)
        head.set(x_in, f, ez + 1, "eye", 1)
        head.set(x_out, f, ez, "eye_dk", 0)
        head.set(x_out, f, ez + 1, "eye_rim", 0)
        # Брови — ровно на 1 ступень темнее кожи (3 вокселя с лёгким наклоном к переносице)
        head.set(x_in, f, ez + 2, "skin", -1)
        head.set(x_out, f, ez + 2, "skin", -1)
    head.box(-1, f, ez + 1, 0, f, ez + 1, "skin", -1)

    # Цельный длинный нос шириной 2 вокселя (x = -1..0), весь на +1 ступень светлее щёк
    head.box(-1, f - 1, ez - 1, 0, f - 1, ez, "skin", 1)
    head.box(-1, f - 2, ez - 2, 0, f - 2, ez, "skin", 1)

    # Чистый рот одной линией под носом (без отдельных чёрных точек на щеках)
    head.box(-2, f, z0 + 1, 1, f, z0 + 1, "dark", 0)

    # Крупные острые уши и чуб
    for x_base, step in ((-6, -1), (5, 1)):
        head.box(x_base, -2, ez - 1, x_base, 0, ez + 1, "skin", 0)
        head.set(x_base, -2, ez, "ear_in", 0)
        head.box(x_base + step, -2, ez, x_base + step, 0, ez + 1, "skin", 0)
        head.set(x_base + step, -2, ez, "ear_in", -1)
        head.box(x_base + 2 * step, -1, ez + 1, x_base + 2 * step, 0, ez + 2, "skin", 0)
        head.set(x_base + 3 * step, 0, ez + 2, "skin", 1)

    head.box(-2, -1, zt, 1, 3, zt, "hair", -1, 0.1, bevel=1)
    head.box(-2, -1, zt + 1, 1, 2, zt + 1, "hair", 0, 0.1, bevel=1)
    head.box(-1, 1, zt + 2, 0, 1, zt + 2, "hair", 1)

    weapon = SM(107)
    wx = 7
    weapon.set(wx, -1, hz - 2, "metal", -1)
    weapon.box(wx, -1, hz - 1, wx, 0, hz + 3, "wood", 0, 0.1)
    weapon.box(wx, -2, hz + 4, wx, 1, hz + 4, "metal", -1)
    weapon.box(wx, -2, hz + 5, wx, 0, hz + 8, "metal", 0,
               shf=lambda a, y, z: 2 if y == -2 else (-1 if y == 0 else 0))
    weapon.v.pop((wx, -2, hz + 7), None)
    weapon.box(wx, -2, hz + 9, wx, -1, hz + 10, "metal", 1,
               shf=lambda a, y, z: 1 if y == -2 else 0)
    weapon.set(wx, -2, hz + 11, "metal", 2)

    parts = resolve_parts(
        {"leg_l": leg_l, "leg_r": leg_r, "torso": torso, "head": head,
         "hand_l": hand_l, "hand_r": hand_r, "weapon": weapon},
        GOBLIN_PAL,
    )
    return dict(parts=parts, hip=hip, top=top, z0=z0, hz=hz, c=4)


# ---------------------------------------------------------------- скелет v4 (череп CW + широкий ржавый меч)
def skeleton_spec():
    hip, top, z0 = 6, 13, 14
    c, w, lw = 5, 4, 3
    hz = top - 6

    leg_l, leg_r = SM(201), SM(202)
    for m, sx in ((leg_l, -1), (leg_r, 1)):
        xa, xb = sorted((sx * 1, sx * lw))
        m.box(xa, -3, 0, xb, 1, 1, "leather", -1, 0.08, bevel=3,
              shf=lambda x, y, z: -1 if z == 0 else 0)
        bx = sx * 2
        m.box(bx, -1, 2, bx, 0, hip - 1, "bone", -1, 0.0)
        m.box(min(sx * 1, sx * 3), -2, 4, max(sx * 1, sx * 3), 0, 4, "bone", 0, bevel=1)

    torso = SM(203)
    torso.box(-w, -2, hip, w, 2, hip + 1, "bone", -1, 0.0, bevel=1)
    torso.paint(lambda x, y, z: abs(x) <= w and z == hip + 1, "leather", -1)
    torso.set(0, -3, hip + 1, "rust", 1)
    torso.box(-2, -3, hip - 1, 1, -3, hip + 1, "cloth1", 0, 0.08)
    torso.v.pop((1, -3, hip - 1), None)
    torso.box(-2, 2, hip - 1, 2, 2, hip + 1, "cloth1", -1, 0.08)

    torso.box(-1, 1, hip + 2, 1, 2, top, "bone", -1, 0.0)
    torso.box(0, 2, hip + 2, 0, 2, top, "bone", 1)
    torso.box(-c + 1, -1, hip + 3, c - 1, 1, top - 1, "dark", 0, bevel=2)
    for z, hw in ((hip + 3, c - 1), (hip + 5, c), (top - 1, c + 1)):
        for x in range(-hw, hw + 1):
            ax = abs(x)
            y_front = -3 if ax <= hw - 2 else -2
            for y in range(y_front, 3):
                if ax == hw and y in (y_front, 2):
                    continue
                if (y in (y_front, 2)) or (ax >= hw - 1):
                    torso.set(x, y, z, "bone", 0 if y < 0 else -1, 0.0)
    torso.box(0, -3, hip + 3, 0, -3, top, "bone", 1)
    torso.box(-c, -2, top, c, 2, top, "bone", 0, 0.0, bevel=2)
    torso.box(-c - 1, -3, top - 2, -c + 2, 2, top, "metal", -1, 0.05, bevel=2)
    torso.paint(lambda x, y, z: x <= -c + 1 and z == top - 2, "rust", 0, 0.08)

    hand_l, hand_r = SM(204), SM(205)
    for m, sx in ((hand_l, -1), (hand_r, 1)):
        ha, hb = sorted((sx * (c + 2), sx * (c + 5)))
        m.box(ha, -2, hz, hb, 1, hz + 3, "bone", 0, 0.0, bevel=3,
              shf=lambda x, y, z: -1 if (y == -2 and z == hz) else 0)
        m.box(ha, -2, hz + 3, hb, 1, hz + 3, "metal", -1, 0.0, bevel=3)

    head = SM(206)
    # Череп по образцу Cube World Undead (z = 14..24, 11 вокс):
    # ровные скруглённые слои купола без «шестерёнки» и без провалов на висках,
    # высокий лоб, затылок (x = -5..5 на y = -1..3) шире лица (x = -4..4).
    head.box(-4, -4, z0 + 2, 4, 3, z0 + 8, "bone", 0, 0.0, bevel=2)
    # Бесшовный висок и плавное скруглённое расширение затылка до x = ±5 (шире лица без квадратной накладки)
    head.sym(4, -2, z0 + 4, 4, 2, z0 + 8, "bone", 0)
    for sx in (-1, 1):
        for y in range(0, 3):
            for z in range(z0 + 4, z0 + 8):
                if y in (0, 2) and z in (z0 + 4, z0 + 7):
                    continue
                head.set(sx * 5, y, z, "bone", 0)
    head.box(-4, 0, z0 + 3, 4, 4, z0 + 8, "bone", 0, 0.0, bevel=2,
             shf=lambda x, y, z: -1 if (z <= z0 + 3 and y >= 3) else 0)
    # Высокий скруглённый лоб и двухступенчатый гладкий купол черепа
    head.box(-4, -3, z0 + 9, 4, 3, z0 + 9, "bone", 1, 0.0, bevel=1)
    head.box(-3, -4, z0 + 8, 3, -3, z0 + 9, "bone", 1, 0.0, bevel=1)
    head.box(-3, -2, z0 + 10, 3, 2, z0 + 10, "bone", 1, 0.0, bevel=1)

    # Нижняя челюсть уже лица на 1 воксель с каждой стороны (x = -3..3):
    # подбородок z0 выступает вперёд, а один ряд зубов z0+1 чуть утоплен прикусом под верхнюю челюсть
    head.box(-3, -4, z0, 3, 0, z0, "bone", -1, 0.0, bevel=1)
    head.box(-3, -3, z0 + 1, 3, 0, z0 + 1, "bone", 1, 0.0, bevel=1)
    for x in range(-2, 3):
        head.set(x, -3, z0 + 1, "bone", 1 if x % 2 == 0 else -1)

    # Крупные глазницы 3×3 ровно посередине высоты черепа (z = 17..19, x = ±1..±3)
    for sx in (-1, 1):
        xa, xb = sorted((sx * 1, sx * 3))
        for x in range(xa, xb + 1):
            for z in range(z0 + 3, z0 + 6):
                head.v.pop((x, -4, z), None)
                head.set(x, -3, z, "socket", 0)
                head.set(x, -2, z, "socket", 0)
        for z in range(z0 + 3, z0 + 6):
            head.set(sx * 4, -3, z, "bone", 0)
        # Тусклый голубой огонёк 1×1 в глубине глазницы
        head.set(sx * 2, -3, z0 + 4, "eye", 0)

    # Гладкая переносица и скуловая дуга (без носа)
    head.box(0, -4, z0 + 3, 0, -4, z0 + 5, "bone", 0)
    head.box(-3, -4, z0 + 2, 3, -4, z0 + 2, "bone", 0)

    weapon = SM(207)
    wx = c + 3
    # Широкий ржавый меч: гарда 2×7, клинок 3 вокселя шириной, отдельные пятна ржавчины на стали
    weapon.box(wx, -1, hz - 2, wx, 0, hz - 2, "rust", -1)
    weapon.box(wx, -1, hz - 1, wx, 0, hz + 4, "wood", -1, 0.1)
    weapon.box(wx - 1, -4, hz + 5, wx + 1, 2, hz + 5, "metal", -1, bevel=1)
    weapon.box(wx, -2, hz + 6, wx, 0, hz + 16, "metal", 0,
               shf=lambda a, y, z: 1 if y == -2 else (-1 if y == 0 else 0))
    weapon.box(wx, -2, hz + 17, wx, -1, hz + 17, "metal", 1,
               shf=lambda a, y, z: 1 if y == -2 else 0)
    weapon.set(wx, -2, hz + 18, "metal", 1)
    # Отдельные пятна ржавчины (островками, не сливаясь в полосу)
    for rz, ry in ((hz + 6, 0), (hz + 7, -1), (hz + 11, -2), (hz + 11, -1), (hz + 15, 0), (hz + 15, -1)):
        weapon.set(wx, ry, rz, "rust", 0)
    weapon.v.pop((wx, -2, hz + 12), None)

    parts = resolve_parts(
        {"leg_l": leg_l, "leg_r": leg_r, "torso": torso, "head": head,
         "hand_l": hand_l, "hand_r": hand_r, "weapon": weapon},
        SKELETON_PAL,
    )
    return dict(parts=parts, hip=hip, top=top, z0=z0, hz=hz, c=c)


def head_only_model(name, parts_vox, z_cut):
    m = Model(name)
    for pname in ("head", "torso"):
        for (x, y, z), col in parts_vox[pname].items():
            if z >= z_cut:
                m.v[(x, y, z)] = col
    return m


def main():
    gob = goblin_spec()
    skel = skeleton_spec()
    m_gob = merged_model("goblin_v4", gob["parts"])
    m_hero = H.resolve(H.compose("human", "m", "wanderer", "short", "short", "sword"), {})
    m_hero.name = "hero_ref"
    m_skel = merged_model("skeleton_v4", skel["parts"])

    for m in (m_gob, m_hero, m_skel):
        (_, _, z0), (_, _, z1) = m.bounds()
        print(f"{m.name:12s} z={z1 - z0 + 1:2d} вокс ({(z1 - z0 + 1) * HS:.2f} м), вокселей={len(m.v)}")

    out_dir = os.path.join(ROOT, "build", "render")
    os.makedirs(out_dir, exist_ok=True)

    full_objs = [
        scene_object(m_gob, HS, (-1.35, 0.0, 0.0), rot=-16),
        scene_object(m_hero, HS, (0.0, 0.0, 0.0), rot=-16),
        scene_object(m_skel, HS, (1.45, 0.0, 0.0), rot=-16),
    ]
    write_scene(
        os.path.join(out_dir, "enemies_v4_full.json"),
        full_objs,
        camera={"mode": "ortho", "az": 18, "el": 10, "zoom": 1.04},
        ground=True,
        bg="#4a5160",
    )

    h_gob = head_only_model("gob_head", gob["parts"], gob["top"] - 1)
    h_hero = Model("hero_head")
    h_hero.v = {k: v for k, v in m_hero.v.items() if k[2] >= 12 and abs(k[0]) <= 6}
    h_skel = head_only_model("skel_head", skel["parts"], skel["top"] - 1)
    head_objs = [
        scene_object(h_gob, HS, (-0.95, 0.0, 0.0), rot=-14),
        scene_object(h_hero, HS, (0.0, 0.0, 0.0), rot=-14),
        scene_object(h_skel, HS, (0.95, 0.0, 0.0), rot=-14),
    ]
    write_scene(
        os.path.join(out_dir, "enemies_v4_heads.json"),
        head_objs,
        camera={"mode": "ortho", "az": 14, "el": 8, "zoom": 1.02},
        ground=True,
        bg="#424957",
    )


if __name__ == "__main__":
    main()
