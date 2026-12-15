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
    "skin": "#4d5e32",
    "skin_lt": "#627342",
    "jaw": "#829162",
    "ear_in": "#5d5239",
    "mouth": "#781b1b",
    "tooth": "#ece4cc",
    "socket": "#181d14",
    "eye_y": "#f5e238",
    "eye_y2": "#c4ae18",
    "eye_g": "#a6e635",
    "eye_g2": "#6ca820",
    "ginger": "#9e4418",
    "crest": "#941e1e",
    "bone": "#e0d4b6",
    "fur": "#664c35",
    "cloth1": "#4e3828",
    "cloth2": "#6e5c45",
    "leather": "#3f2c1e",
    "metal": "#6e757d",
    "dark": "#1d1a18",
    "wood": "#593b22",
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


# ---------------------------------------------------------------- гоблин-разбойник v5 (Veloren Ruffian, ~0.75 героя)
def goblin_spec():
    hip, top, z0 = 4, 9, 9
    zt = z0 + 9  # голова 9..18 (10 вокс — ~50% роста, огромная как в Veloren!)
    ez = z0 + 4  # глаза 2×2 на z = 13..14
    hz = top - 5

    # Короткие приземистые ноги с когтистыми стопами (как в Veloren)
    leg_l, leg_r = SM(101), SM(102)
    for m, xs in ((leg_l, (-4, -2)), (leg_r, (mx(-2), mx(-4)))):
        xa, xb = sorted(xs)
        m.box(xa, -2, 0, xb, 1, 1, "skin", -1, 0.0, bevel=1)
        m.set(xa, -3, 0, "jaw", 0)
        m.set(xb, -3, 0, "jaw", 0)
        m.box(xa, -2, 2, xb, 1, hip - 1, "skin", 0, 0.0, bevel=1)
        m.box(xa, -2, 2, xb, 1, 2, "leather", 0, 0.0)  # обмотки на голенях

    # Приземистое сгорбленное тело, меховая накидка, поясок с мешочком
    torso = SM(103)
    torso.box(-4, -3, hip, 3, 2, hip + 1, "cloth1", -1, 0.0, bevel=1)
    torso.box(-5, -3, hip + 2, 4, 2, top, "cloth1", 0, 0.0, bevel=2)
    # Меховая накидка из шкуры на плечах и спине с выразительной светлой меховой кромкой
    torso.box(-6, -3, top - 2, 5, 3, top, "fur", 0, 0.0, bevel=2,
              shf=lambda x, y, z: 2 if (z == top and y <= -2) else (1 if z == top else (-1 if y == 3 else 0)))
    torso.box(-5, 3, hip + 1, 4, 3, top - 1, "fur", -1, 0.0, bevel=1)
    torso.box(-2, -3, top - 1, 1, -3, top, "skin", 0)  # вырез у горла
    # Пояс, пряжка и мешочек
    torso.paint(lambda x, y, z: -5 <= x <= 4 and z == hip + 1, "leather", -1)
    torso.box(-1, -4, hip + 1, 0, -4, hip + 1, "metal", 1)
    torso.box(2, -4, hip, 3, -4, hip + 1, "cloth2", 0)
    torso.set(2, -4, hip + 1, "cloth2", 1)
    # Перевязь через грудь
    for i in range(4):
        z = hip + 2 + i
        x = -3 + i
        torso.set(x, -3, z, "leather", 1)

    # Крупные парящие кисти 4×4×4 с бинтами
    hand_l, hand_r = SM(104), SM(105)
    for m, xs in ((hand_l, (-10, -7)), (hand_r, (6, 9))):
        ha, hb = sorted(xs)
        m.box(ha, -2, hz, hb, 1, hz + 3, "skin_lt", 0, 0.0, bevel=3)
        m.box(ha, -2, hz + 2, hb, 1, hz + 3, "leather", 0, 0.0, bevel=3)
        m.box(ha, -2, hz + 3, hb, 1, hz + 3, "bone", -1, 0.0, bevel=3)

    # Огромная голова Veloren: выдвинута вперёд на 1 воксель (f = -5)
    head = SM(106)
    f = -5
    # Основной череп тёмно-оливковый (плавно без шума)
    head.box(-5, f, z0 + 2, 4, 3, zt, "skin", 0, 0.0, bevel=2,
             shf=lambda x, y, z: -1 if z >= zt - 1 else 0)
    # Светло-оливковый выступающий подбородок и нижняя челюсть (как в Veloren!)
    head.box(-5, f, z0, 4, 2, z0 + 1, "jaw", 0, 0.0, bevel=1,
             shf=lambda x, y, z: -1 if z == z0 else 0)
    head.box(-4, f - 1, z0, 3, f - 1, z0 + 1, "jaw", 1, 0.0, bevel=1)
    head.box(-3, f - 1, z0 - 1, 2, f, z0 - 1, "jaw", -1, 0.0)

    # Широкий красный оскал + раздельные зубы и 2 крупных боковых клыка (красная пасть хорошо видна!)
    head.box(-4, f, z0 + 2, 3, f, z0 + 2, "mouth", 0)
    head.box(-3, f, z0 + 3, 2, f, z0 + 3, "mouth", -1)
    for tx in (-2, 1):
        head.set(tx, f - 1, z0 + 3, "tooth", 0)            # верхние зубы
    for kx in (-4, 3):
        head.box(kx, f - 1, z0 + 1, kx, f - 1, z0 + 3, "tooth", 1)  # боковые клыки снизу
    for kx in (-2, 1):
        head.set(kx, f - 1, z0 + 1, "tooth", 0)            # нижние резцы

    # Курносый нос с двумя тёмными ноздрями между глазами
    head.box(-1, f - 1, ez, 0, f - 1, ez + 1, "skin_lt", 0)
    head.set(-1, f - 1, ez, "socket", 0)
    head.set(0, f - 1, ez, "socket", 0)

    # Крупные горящие жёлтые глаза 2×2 с тёмно-оливковой нависшей бровью (как в Veloren)
    for x_in, x_out in ((-2, -3), (1, 2)):
        head.set(x_in, f, ez, "eye_y2", 0)
        head.set(x_in, f, ez + 1, "eye_y", 0)
        head.set(x_out, f, ez, "eye_y2", 1)
        head.set(x_out, f, ez + 1, "eye_y", 1)
        head.set(x_in, f, ez + 2, "skin", -2)
        head.set(x_out, f, ez + 2, "skin", -2)
    head.set(-4, f, ez + 1, "socket", 0)
    head.set(3, f, ez + 1, "socket", 0)

    # Длинные острые уши далеко в стороны (5 вокселей в каждую сторону!)
    for x_base, step in ((-6, -1), (5, 1)):
        head.box(x_base, -2, ez - 1, x_base, 0, ez + 1, "skin", 0)
        head.set(x_base, -2, ez, "ear_in", 0)
        head.box(x_base + step, -2, ez - 1, x_base + step, 0, ez + 1, "skin", 0)
        head.set(x_base + step, -2, ez, "ear_in", -1)
        head.box(x_base + 2 * step, -1, ez, x_base + 2 * step, 0, ez + 1, "skin_lt", 0)
        head.box(x_base + 3 * step, -1, ez, x_base + 3 * step, 0, ez + 1, "skin_lt", 0)
        head.set(x_base + 4 * step, 0, ez + 1, "skin_lt", 1)

    # Живые растрёпанные рыжие лохмы (не «кирпич», с чёлкой-зубцами и вихрами как в Veloren Ruffian!)
    head.box(-5, f, zt - 1, 4, 3, zt, "ginger", 0, 0.0, bevel=1,
             shf=lambda x, y, z: -1 if (x + y) % 2 == 0 else 0)
    head.box(-4, f + 1, zt + 1, 3, 2, zt + 1, "ginger", 1, 0.0, bevel=1)
    # Торчащие рыжие вихры на макушке
    head.box(-2, -1, zt + 2, -1, 1, zt + 2, "ginger", 1)
    head.set(1, 0, zt + 2, "ginger", 1)
    # Рваная лохматая чёлка на лбу
    for cx, cz in ((-4, zt - 2), (-3, zt - 1), (-2, zt - 1), (0, zt - 2), (1, zt - 1), (3, zt - 2)):
        head.box(cx, f - 1, cz, cx, f - 1, zt, "ginger", 1 if cz == zt - 1 else 0)
    # Боковые лохматые пряди и затылок
    for sx in (-5, 4):
        head.box(sx, f + 1, z0 + 2, sx, 3, zt - 1, "ginger", -1, 0.0)
        head.set(sx, f, z0 + 3, "ginger", 0)
    head.box(-5, 4, z0 + 2, 4, 4, zt - 1, "ginger", -1, 0.0, bevel=1)

    # Грубый широкий зазубренный нож с костяной рукояткой
    weapon = SM(107)
    wx = 7
    weapon.box(wx, -1, hz - 2, wx, 0, hz - 2, "bone", 0)
    weapon.box(wx, -1, hz - 1, wx, 0, hz + 3, "leather", 0)
    weapon.box(wx, -2, hz + 4, wx, 1, hz + 4, "bone", -1)
    weapon.box(wx, -3, hz + 5, wx, 0, hz + 9, "metal", 0,
               shf=lambda a, y, z: 2 if y == -3 else (-1 if y == 0 else 0))
    weapon.v.pop((wx, -3, hz + 7), None)
    weapon.box(wx, -2, hz + 10, wx, -1, hz + 11, "metal", 1)
    weapon.set(wx, -2, hz + 12, "metal", 2)

    parts = resolve_parts(
        {"leg_l": leg_l, "leg_r": leg_r, "torso": torso, "head": head,
         "hand_l": hand_l, "hand_r": hand_r, "weapon": weapon},
        GOBLIN_PAL,
    )
    return dict(parts=parts, hip=hip, top=top, z0=z0, hz=hz, c=5)


# ---------------------------------------------------------------- гоблин-громила v5 (Veloren Thug, ~0.95 героя)
def goblin_brute_spec():
    hip, top, z0 = 5, 12, 11
    zt = z0 + 10  # голова 11..21 (11 вокс + гребень до 24 — ~0.95 роста героя!)
    ez = z0 + 5   # глаза 2×2 на z = 16..17
    hz = top - 6

    # Широкие массивные ноги с когтями
    leg_l, leg_r = SM(111), SM(112)
    for m, xs in ((leg_l, (-5, -2)), (leg_r, (mx(-2), mx(-5)))):
        xa, xb = sorted(xs)
        m.box(xa, -3, 0, xb, 1, 1, "skin", -1, 0.0, bevel=1)
        m.set(xa, -4, 0, "jaw", 0)
        m.set(xb, -4, 0, "jaw", 0)
        m.box(xa, -2, 2, xb, 1, hip - 1, "skin", 0, 0.0, bevel=1)
        m.box(xa, -2, 2, xb, 1, 3, "leather", -1, 0.0)

    # Широкое сутулое туловище, кожаный наплечник с шипом на левом плече, ремни
    torso = SM(113)
    torso.box(-5, -3, hip, 4, 2, hip + 2, "cloth1", -1, 0.0, bevel=1)
    torso.box(-6, -3, hip + 3, 5, 3, top, "skin", -1, 0.0, bevel=2)
    torso.box(-5, -3, hip + 3, 4, -3, top - 1, "skin_lt", 0, 0.0)  # голая мускулистая грудь
    # Кожаные ремни крест-накрест
    for i in range(6):
        z = hip + 2 + i
        x1 = -4 + int(round(i * 1.4))
        x2 = 3 - int(round(i * 1.4))
        for y in (-4, 3):
            torso.set(x1, y, z, "leather", 0)
            torso.set(x2, y, z, "leather", -1)
    # Массивный пояс с костяной пряжкой
    torso.box(-6, -4, hip + 1, 5, 3, hip + 1, "leather", -1, 0.0, bevel=1)
    torso.box(-1, -4, hip + 1, 0, -4, hip + 2, "bone", 1)
    # Кожаный наплечник с костяным шипом на одном плече (x = -7..-3)
    torso.box(-7, -4, top - 3, -3, 3, top, "leather", 0, 0.0, bevel=2)
    torso.box(-7, -4, top - 3, -3, 3, top - 3, "leather", -2, 0.0, bevel=1)
    torso.box(-6, -1, top + 1, -5, 0, top + 2, "bone", 1)  # шип на наплечнике

    # Крупные парящие кулаки 5×4×4 с кожаными наручами
    hand_l, hand_r = SM(114), SM(115)
    for m, xs in ((hand_l, (-12, -8)), (hand_r, (7, 11))):
        ha, hb = sorted(xs)
        m.box(ha, -2, hz, hb, 1, hz + 3, "skin_lt", 0, 0.0, bevel=3)
        m.box(ha, -2, hz + 2, hb, 1, hz + 3, "leather", -1, 0.0, bevel=3)
        m.box(ha, -2, hz + 3, hb, 1, hz + 3, "metal", 0, 0.0, bevel=3)

    # Огромная сутулая голова с костью поперёк и красным гребнем (Veloren Thug!)
    head = SM(116)
    f = -5
    head.box(-5, f, z0 + 2, 4, 3, zt, "skin", 0, 0.0, bevel=2,
             shf=lambda x, y, z: -1 if z >= zt - 1 else 0)
    # Мощная светло-оливковая челюсть
    head.box(-5, f, z0, 4, 2, z0 + 1, "jaw", 0, 0.0, bevel=1)
    head.box(-4, f - 1, z0, 3, f - 1, z0 + 2, "jaw", 1, 0.0, bevel=1)
    head.box(-3, f - 1, z0 - 1, 2, f, z0 - 1, "jaw", -1, 0.0)

    # Широкий красный оскал + выразительные раздельные клыки (красная пасть отлично читается!)
    head.box(-4, f, z0 + 2, 3, f, z0 + 3, "mouth", 0)
    head.box(-3, f, z0 + 3, 2, f, z0 + 3, "mouth", -1)
    for tx in (-2, 1):
        head.set(tx, f - 1, z0 + 3, "tooth", 0)            # верхние зубы
    for kx in (-4, 3):
        head.box(kx, f - 1, z0 + 1, kx, f - 1, z0 + 3, "tooth", 1)  # мощные боковые клыки
    for kx in (-2, 1):
        head.set(kx, f - 1, z0 + 1, "tooth", 1)            # короткие нижние зубы

    # Нос с тёмными ноздрями
    head.box(-1, f - 1, ez, 0, f - 1, ez + 1, "skin_lt", 0)
    head.set(-1, f - 1, ez, "socket", 0)
    head.set(0, f - 1, ez, "socket", 0)

    # Крупные светящиеся жёлто-зелёные глаза 2×2 с тёмно-оливковой нависшей бровью
    for x_in, x_out in ((-2, -3), (1, 2)):
        head.set(x_in, f, ez, "eye_g2", 0)
        head.set(x_in, f, ez + 1, "eye_g", 0)
        head.set(x_out, f, ez, "eye_g2", 1)
        head.set(x_out, f, ez + 1, "eye_g", 1)
        head.set(x_in, f, ez + 2, "skin", -2)
        head.set(x_out, f, ez + 2, "skin", -2)
    head.set(-4, f, ez + 1, "socket", 0)
    head.set(3, f, ez + 1, "socket", 0)

    # Длинные мощные уши в стороны
    for x_base, step in ((-6, -1), (5, 1)):
        head.box(x_base, -2, ez - 1, x_base, 0, ez + 1, "skin", 0)
        head.set(x_base, -2, ez, "ear_in", 0)
        head.box(x_base + step, -2, ez - 1, x_base + step, 0, ez + 1, "skin", 0)
        head.box(x_base + 2 * step, -1, ez, x_base + 2 * step, 0, ez + 1, "skin_lt", 0)
        head.box(x_base + 3 * step, -1, ez, x_base + 3 * step, 0, ez + 1, "skin_lt", 0)
        head.set(x_base + 4 * step, 0, ez + 1, "skin_lt", 1)

    # Нахмуренная надбровная дуга Громилы (выступает на 1 воксель вперёд, как в Veloren Thug)
    head.box(-4, f - 1, ez + 2, -2, f - 1, ez + 2, "skin", -1)
    head.box(1, f - 1, ez + 2, 3, f - 1, ez + 2, "skin", -1)
    head.box(-1, f, ez + 2, 0, f, ez + 2, "socket", 0)

    # Костяной головной убор: крупная кость поперёк головы + высокий красный гребень (Veloren Thug!)
    head.box(-6, -1, zt + 1, 5, 0, zt + 1, "bone", 0)
    for bx in (-6, 5):
        head.box(bx, -2, zt + 1, bx, 1, zt + 2, "bone", 1)  # утолщённые концы кости
    # Красный перьевой/ирокезный гребень вдоль головы до самого лба
    for y in range(-4, 4):
        gh = 3 if -2 <= y <= 1 else 2
        head.box(-1, y, zt + 1, 0, y, zt + gh, "crest", 1 if gh == 3 else 0)
    head.box(-1, 4, zt - 2, 0, 4, zt + 1, "crest", -1)

    # Грубая массивная дубина с железными обручами и костяным шипом
    weapon = SM(117)
    wx = 9
    weapon.box(wx - 1, -1, hz - 3, wx, 0, hz + 5, "wood", -1, 0.0)
    weapon.box(wx - 1, -1, hz + 4, wx, 0, hz + 4, "leather", 0)
    # Утолщённая ударная часть дубины
    weapon.box(wx - 2, -2, hz + 6, wx + 1, 1, hz + 14, "wood", 0, 0.0, bevel=1,
               shf=lambda x, y, z: 1 if z >= hz + 11 else (-1 if z <= hz + 7 else 0))
    # Железные обручи на дубине
    for oz in (hz + 7, hz + 12):
        weapon.box(wx - 2, -2, oz, wx + 1, 1, oz, "metal", 0, 0.0, bevel=1)
    # Костяные шипы, пробивающие дубину
    weapon.box(wx - 3, -1, hz + 10, wx + 2, 0, hz + 10, "bone", 1)
    weapon.box(wx - 1, -3, hz + 11, wx, 2, hz + 11, "bone", 1)
    weapon.box(wx - 1, -1, hz + 15, wx, 0, hz + 16, "bone", 1)

    parts = resolve_parts(
        {"leg_l": leg_l, "leg_r": leg_r, "torso": torso, "head": head,
         "hand_l": hand_l, "hand_r": hand_r, "weapon": weapon},
        GOBLIN_PAL,
    )
    return dict(parts=parts, hip=hip, top=top, z0=z0, hz=hz, c=6)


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
    brute = goblin_brute_spec()
    m_gob = merged_model("goblin_v5", gob["parts"])
    m_brute = merged_model("goblin_brute_v5", brute["parts"])
    m_hero = H.resolve(H.compose("human", "m", "wanderer", "short", "short", "sword"), {})
    m_hero.name = "hero_ref"

    for m in (m_gob, m_hero, m_brute):
        (_, _, z0), (_, _, z1) = m.bounds()
        print(f"{m.name:16s} z={z1 - z0 + 1:2d} вокс ({(z1 - z0 + 1) * HS:.2f} м), вокселей={len(m.v)}")

    out_dir = os.path.join(ROOT, "build", "render")
    os.makedirs(out_dir, exist_ok=True)

    # Общая витрина goblins_v5.json: Разбойник (спереди + сбоку), Герой, Громила (спереди + сбоку)
    # + крупные планы голов на переднем плане
    h_gob = head_only_model("gob_head", gob["parts"], gob["z0"] - 1)
    h_brute = head_only_model("brute_head", brute["parts"], brute["z0"] - 1)
    objs = [
        scene_object(m_gob, HS, (-2.8, 0.8, 0.0), rot=-12),
        scene_object(m_gob, HS, (-1.4, 0.8, 0.0), rot=65),
        scene_object(m_hero, HS, (0.0, 0.8, 0.0), rot=-12),
        scene_object(m_brute, HS, (1.6, 0.8, 0.0), rot=-12),
        scene_object(m_brute, HS, (3.2, 0.8, 0.0), rot=-65),
        # Крупные планы голов спереди (×1.45 масштаб, без перекрытия заднего ряда)
        scene_object(h_gob, HS * 1.45, (-1.4, -2.3, 0.0), rot=-10),
        scene_object(h_brute, HS * 1.45, (1.4, -2.3, 0.0), rot=-10),
    ]
    write_scene(
        os.path.join(out_dir, "goblins_v5.json"),
        objs,
        camera={"mode": "ortho", "az": 0, "el": 22, "zoom": 1.04, "target": [0.1, -0.3, 0.72]},
        ground=True,
        bg="#3d4654",
    )


if __name__ == "__main__":
    main()
