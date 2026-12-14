"""Пробный набор ассетов: персонажи двух рас, зверь, растения, постройка, предметы, ландшафт.

python3 tools/voxel/starter_assets.py  ->  assets/vox/*.vox и build/render/*.json для рендера.
Масштаб: 1 воксель модели = 0.1 м, 1 блок ландшафта = BLOCK м.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from voxlib import Model, mix, scene_object, vnoise, write_scene, write_vox  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
VOX = os.path.join(ROOT, "assets", "vox")
BUILD = os.path.join(ROOT, "build", "render")
S = 0.1       # размер вокселя модели
BLOCK = 0.7   # размер блока ландшафта

# ---------------------------------------------------------------- палитра
SKIN, SKIN_D = "#f2c38f", "#d99c6a"
HAIR = "#6b3a22"
EYE, WHITE = "#1d1b2a", "#ffffff"
TUNIC, TUNIC_D = "#3c7d4a", "#2c5e38"
BELT, GOLD = "#5a3820", "#e8b84a"
PANTS, BOOTS = "#46506e", "#4a2c1c"
FUR, FUR_L, FUR_D = "#8b919c", "#dcd6c8", "#5d636e"
AMBER, PINK = "#f2a930", "#d98a8a"
LEATHER = "#86522c"
STEEL, STEEL_L = "#b9c3cc", "#e6edf2"
WOOD, WOOD_D, WOOD_L = "#8a5a35", "#5e3c22", "#a8744a"
STONE, STONE_D = "#8e8f93", "#6a6b70"
THATCH, THATCH_D = "#d2aa52", "#a9833a"
LEAF_D, LEAF_L = "#2d6a33", "#86c64f"
PINE, PINE_D = "#2f6e4c", "#1f4b36"
GRASS, GRASS_L = "#5fa83f", "#7cc24c"
DIRT, DIRT_D = "#8b5e3c", "#6b4530"
PATH = "#b08b5a"
WATER, WATER_L = "#3f8fc9", "#6fb6e3"


# ---------------------------------------------------------------- персонажи
def body(m, tunic, tunic_d, pants, boots, hands):
    """Общий низ гуманоида: ступни, ноги, торс, пояс, парящие кисти. Высота 0..10."""
    for x0 in (-4, 1):
        m.box(x0, -2, 0, x0 + 2, 1, 1, boots, 0.06)
    m.box(-3, -1, 2, -2, 0, 3, pants, 0.05)
    m.box(1, -1, 2, 2, 0, 3, pants, 0.05)
    m.box(-4, -2, 4, 3, 1, 10, tunic, 0.06)
    m.box(-4, -2, 4, 3, 1, 4, tunic_d, 0.04)       # подол
    m.box(-4, -2, 6, 3, 1, 6, BELT, 0.04)
    m.box(-1, -3, 6, 0, -3, 6, GOLD)
    m.box(-8, -1, 5, -6, 1, 7, hands, 0.03)
    m.box(5, -1, 5, 7, 1, 7, hands, 0.03)


def sword():
    m = Model("item_sword", seed=11)
    m.box(0, -1, 0, 0, 1, 0, GOLD)                  # навершие
    m.box(0, 0, 1, 0, 0, 4, LEATHER, 0.08)          # рукоять
    m.box(0, -3, 5, 0, 3, 5, GOLD)                  # гарда
    m.box(0, -1, 6, 0, 1, 19, STEEL, 0.03)          # клинок
    m.box(0, 0, 6, 0, 0, 19, STEEL_L)               # дол
    m.set(0, 0, 20, STEEL_L)
    return m


def hero_human():
    m = Model("char_human", seed=1)
    body(m, TUNIC, TUNIC_D, PANTS, BOOTS, SKIN)
    m.box(-5, -4, 11, 4, 4, 19, SKIN, 0.02)          # голова
    m.box(-5, -4, 11, 4, 4, 11, SKIN_D)              # тень под подбородком
    m.box(-6, -5, 19, 5, 5, 20, HAIR, 0.07)          # волосы: макушка
    m.box(-6, 2, 12, 5, 5, 18, HAIR, 0.07)           # затылок
    for x in (-6, 5):
        m.box(x, -3, 14, x, 1, 18, HAIR, 0.07)       # виски
    for x in range(-6, 6):
        if x not in (-2, 3):
            m.set(x, -5, 18, HAIR, 0.07)             # чёлка
    m.set(-6, -5, 17, HAIR)
    m.set(5, -5, 17, HAIR)
    for ex in (-3, 1):                               # глаза
        m.box(ex, -4, 14, ex + 1, -4, 15, EYE)
        m.set(ex, -4, 15, WHITE)
    m.set(-4, -4, 13, PINK)
    m.set(3, -4, 13, PINK)
    m.box(-1, -5, 13, 0, -5, 13, SKIN_D)             # нос
    m.merge(sword(), 6, 0, 3, overwrite=False)
    m.box(5, -1, 5, 7, 1, 7, SKIN, 0.03)             # кисть поверх рукояти
    return m


def hero_wolfkin():
    m = Model("char_wolfkin", seed=2)
    body(m, LEATHER, "#6a4022", "#5b4a3a", BOOTS, FUR)
    m.box(-4, -2, 7, 3, -2, 10, FUR_L, 0.05)         # мех на груди из-под жилета
    m.box(-5, -4, 11, 4, 4, 19, FUR, 0.06)           # голова
    m.box(-3, -4, 11, 2, -4, 13, FUR_L, 0.04)        # светлая нижняя часть морды
    m.box(-2, -7, 11, 1, -5, 13, FUR_L, 0.04)        # морда
    m.box(-2, -7, 14, 1, -5, 14, FUR, 0.05)          # спинка носа
    m.box(-1, -8, 13, 0, -8, 14, EYE)                # нос
    m.box(-2, -7, 11, 1, -7, 11, "#a59f92")          # нижняя челюсть
    for ex in (-4, 2):                               # глаза
        m.box(ex, -4, 15, ex + 1, -4, 16, AMBER)
        m.set(ex + (1 if ex < 0 else 0), -4, 15, EYE)
        m.box(ex, -4, 17, ex + 1, -4, 17, FUR_D)     # брови
    m.box(-5, -3, 19, 4, 4, 19, FUR_D, 0.05)         # тёмная макушка
    for ex, step in ((-5, 1), (4, -1)):              # высокие острые уши
        for k, (w, z0, z1) in enumerate(((3, 20, 21), (2, 22, 23), (1, 24, 25))):
            x0 = ex if step > 0 else ex - w + 1
            m.box(x0, -1, z0, x0 + w - 1, 1 if k == 0 else 0, z1, FUR_D, 0.05)
        m.box(ex + step, -2, 20, ex + step, -2, 22, PINK)
    m.box(-1, 2, 5, 0, 4, 7, FUR, 0.06)              # хвост
    m.box(-1, 5, 6, 0, 6, 9, FUR, 0.06)
    m.box(-1, 6, 10, 0, 6, 11, FUR_L)
    return m


def boar():
    m = Model("mob_boar", seed=3)
    BR, BR_L, BR_D = "#6e4a2f", "#8c6444", "#3a281b"
    m.ellipsoid(-0.5, 0, 9, 6.5, 10, 6, BR, 0.08)                 # туловище
    for x in (-2, -1, 0, 1):                                      # грива щёткой по хребту
        for y in range(-8, 7):
            top = max((z for (xx, yy, z) in m.v if xx == x and yy == y), default=None)
            if top is not None:
                m.box(x, y, top + 1, x, y, top + (2 if x in (-1, 0) else 1), BR_D, 0.08)
    m.paint(lambda x, y, z: z <= 5, BR_L, 0.05)                   # светлое брюхо
    m.ellipsoid(-0.5, -11, 9, 4.6, 4.5, 4.6, BR, 0.07)            # голова
    m.box(-2, -17, 5, 1, -15, 8, "#c4917a", 0.04)                 # пятак
    m.box(-2, -18, 6, 1, -18, 8, "#c4917a")
    m.set(-2, -18, 7, BR_D)
    m.set(1, -18, 7, BR_D)
    for tx in (-3, 2):                                            # клыки
        m.set(tx, -16, 5, WHITE)
        m.set(tx, -16, 6, WHITE)
        m.set(tx, -17, 7, WHITE)
    for ex in (-5, 4):
        m.box(ex, -13, 10, ex, -12, 10, EYE)                      # глаза
    for ex in (-4, 2):
        m.box(ex, -10, 13, ex + 1, -9, 15, BR_D)                  # уши
    for lx in (-5, 3):
        for ly in (-6, 5):
            m.box(lx, ly, 0, lx + 2, ly + 2, 4, BR_D, 0.05)       # ноги
    m.box(-1, 10, 10, 0, 11, 11, BR_D)                            # хвостик
    return m


# ---------------------------------------------------------------- природа и постройки
def oak():
    m = Model("tree_oak", seed=4)
    for z in range(0, 24):
        r = 4.4 if z < 3 else (3.6 if z < 6 else 3.1)
        m.disc(0, 0, z, r, WOOD_D if z % 5 == 0 else WOOD, 0.08)
    for dx, dy in ((6, 0), (-6, 1), (1, 6), (0, -6)):
        m.line((0, 0, 1), (dx, dy, 0), WOOD_D, 1.0)
    for p in ((-11, 3, 27), (10, -4, 28), (3, 10, 31), (-4, -9, 31)):
        m.line((0, 0, 18), p, WOOD, 1.4)

    def leaf(x, y, z):
        # крупные пятна света и тени вместо гладкого градиента
        t = (z - 22) / 22 + (vnoise(x / 6, y / 6 + z / 6, 7) - 0.5) * 0.6
        return LEAF_D if t < 0.3 else ("#4c9a3c" if t < 0.6 else LEAF_L)

    for cx, cy, cz, r, rz in ((0, 0, 33, 16, 9), (-12, 4, 29, 9, 6), (11, -5, 30, 10, 7),
                              (4, 11, 34, 10, 7), (-5, -10, 35, 10, 6), (1, 1, 41, 10, 5)):
        m.ellipsoid(cx, cy, cz, r, r, rz, leaf, 0.06)
    return m


def pine():
    m = Model("tree_pine", seed=5)
    m.cylinder(0, 0, 0, 12, 1.6, WOOD_D, 0.08)
    for zb, R in ((8, 11), (18, 9), (27, 7), (35, 4.5)):
        h = 12
        for z in range(zb, zb + h):
            r = R * (1 - (z - zb) / h) + 0.6

            def col(x, y, zz, zb=zb):
                return mix(PINE_D, PINE, (zz - zb) / 10 + vnoise(x / 3, y / 3, 9) * 0.3)
            m.disc(0, 0, z, r, col, 0.06)
    m.box(0, 0, 47, 0, 0, 48, PINE)
    return m


def hut():
    m = Model("build_hut", seed=6)
    m.box(-22, -16, 0, 21, 15, 2, STONE, 0.1)                     # фундамент
    for z in range(3, 25):                                        # бревенчатые стены
        c = WOOD if (z // 3) % 2 == 0 else "#7a4d2c"
        m.box(-20, -14, z, 19, -13, z, c, 0.05)
        m.box(-20, 12, z, 19, 13, z, c, 0.05)
        m.box(-20, -14, z, -19, 13, z, c, 0.05)
        m.box(18, -14, z, 19, 13, z, c, 0.05)
    for cx in (-21, 18):                                          # угловые столбы
        for cy in (-15, 12):
            m.box(cx, cy, 3, cx + 2, cy + 2, 25, WOOD_D, 0.05)
    m.clear(-3, -14, 3, 2, -13, 18)                               # дверь
    for x in range(-3, 3):
        m.box(x, -13, 3, x, -13, 18, WOOD_D if x % 2 else "#6e4628", 0.04)
    m.box(-4, -15, 19, 3, -14, 19, WOOD_D)                        # притолока
    m.set(1, -14, 10, GOLD)
    for wx in (8, -15):                                           # окна
        m.clear(wx, -14, 10, wx + 5, -13, 15)
        m.box(wx, -13, 10, wx + 5, -13, 15, "#f6d58a")            # тёплый свет внутри
        m.box(wx - 1, -15, 9, wx + 6, -15, 9, WOOD_D)
        m.box(wx + 2, -14, 10, wx + 3, -14, 15, WOOD_D)
    for k in range(0, 19):                                        # двускатная крыша
        z = 25 + k
        c = THATCH_D if k % 3 == 0 else THATCH
        for y0, y1 in ((-19 + k, -18 + k), (17 - k, 18 - k)):
            m.box(-24, y0, z, 23, y1, z, c, 0.06)
        if 14 - k >= -14 + k:                                     # фронтоны
            for gx in (-20, 19):
                m.box(gx, -14 + k, z, gx, 13 - k, z, WOOD if k % 2 else "#7a4d2c", 0.05)
    m.box(-24, -1, 43, 23, 0, 44, THATCH_D, 0.05)                 # конёк
    m.box(10, 3, 32, 14, 7, 49, STONE, 0.12)                      # труба
    m.box(10, 3, 49, 14, 7, 49, STONE_D)
    return m


def chest():
    m = Model("prop_chest", seed=7)
    m.box(-6, -4, 0, 5, 3, 6, WOOD, 0.06)
    m.box(-6, -4, 7, 5, 3, 8, WOOD_L, 0.06)
    m.box(-6, -3, 9, 5, 2, 9, WOOD_L, 0.06)
    for bx in (-5, 4):
        m.paint(lambda x, y, z, bx=bx: x == bx, "#5c5f66")
    m.box(-6, -4, 6, 5, 3, 6, "#5c5f66")
    m.box(-1, -5, 5, 0, -5, 7, GOLD)
    return m


def shield():
    m = Model("item_shield", seed=8)
    for x in range(-7, 8):
        for z in range(-7, 8):
            d = math.hypot(x, z)
            if d <= 7.3:
                c = "#5c5f66" if d > 6.2 else (WOOD if (x + 7) // 3 % 2 else WOOD_L)
                m.box(x, 0, z + 8, x, 1, z + 8, c, 0.05)
    m.ellipsoid(0, -0.5, 8, 2.2, 1.5, 2.2, GOLD)
    return m


def rock(seed):
    m = Model(f"prop_rock_{seed}", seed=seed)
    m.ellipsoid(0, 0, 2, 6, 5, 4.5, lambda x, y, z: mix(STONE_D, STONE, z / 6), 0.1)
    m.ellipsoid(3, 2, 1, 3, 3, 3, STONE_D, 0.1)
    m.clear(-8, -8, -6, 8, 8, -1)
    return m


def campfire():
    base = Model("prop_campfire", seed=9)
    for a in range(0, 360, 36):
        x, y = round(5 * math.cos(math.radians(a))), round(5 * math.sin(math.radians(a)))
        base.box(x, y, 0, x + 1, y + 1, 1, STONE, 0.12)
    base.line((-4, -1, 1), (4, 1, 2), WOOD_D, 0.8)
    base.line((-1, 4, 1), (1, -4, 2), WOOD, 0.8)
    fire = Model("prop_campfire_fire", seed=10)
    for z in range(2, 10):
        r = 2.6 * (1 - (z - 2) / 9)
        fire.disc(0.5, 0.5, z, r, lambda x, y, zz: mix("#ff5a1f", "#ffe066", (zz - 2) / 6), 0.05)
    return base, fire


def flower(seed, color):
    m = Model(f"deco_flower_{seed}", seed=seed)
    m.box(0, 0, 0, 0, 0, 2, "#3f8a34")
    m.set(0, 0, 3, "#ffe36b")
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        m.set(dx, dy, 3, color)
    return m


def tuft(seed):
    m = Model(f"deco_grass_{seed}", seed=seed)
    for _ in range(6):
        x, y = m.rng.randint(-2, 2), m.rng.randint(-2, 2)
        m.box(x, y, 0, x, y, m.rng.randint(1, 4), GRASS_L, 0.1)
    return m


# ---------------------------------------------------------------- ландшафт
W, D = 44, 32
POND = (9, 7)
PATH_PTS = [(14, 21), (15, 16), (18, 11), (20, 5), (21, 0)]


def near_path(x, y):
    for (ax, ay), (bx, by) in zip(PATH_PTS, PATH_PTS[1:]):
        dx, dy = bx - ax, by - ay
        t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
        if math.hypot(x - ax - t * dx, y - ay - t * dy) < 1.3:
            return True
    return False


def height(x, y):
    h = 3 + 4.5 * math.exp(-((x - 38) ** 2 + (y - 28) ** 2) / 70) + 2.5 * math.exp(-((x - 2) ** 2 + (y - 30) ** 2) / 40)
    h += (vnoise(x / 6, y / 6, 21) - 0.5) * 1.6
    if (x - POND[0]) ** 2 + (y - POND[1]) ** 2 < 14:
        return 1
    if 8 <= x <= 21 and 18 <= y <= 27:                           # площадка под хижину
        return 3
    return max(2, round(h))


def terrain():
    m = Model("terrain_demo", seed=20)
    for x in range(W):
        for y in range(D):
            h = height(x, y)
            for z in range(0, h + 1):
                if z == h:
                    c = PATH if near_path(x, y) else (GRASS_L if vnoise(x / 3, y / 3, 5) > 0.6 else GRASS)
                    if h == 1:
                        c = "#c9b27c"                               # песок у пруда
                elif z >= h - 2:
                    c = DIRT
                else:
                    c = STONE if z < h - 3 else DIRT_D
                m.set(x, y, z, c, 0.06)
            if h == 1:
                m.set(x, y, 2, WATER_L if (x + y) % 5 == 0 else WATER, 0.03)
    return m


def at(bx, by):
    """Мировые координаты верха блока ландшафта."""
    return ((bx + 0.5) * BLOCK - W * BLOCK / 2, (by + 0.5) * BLOCK - D * BLOCK / 2,
            (height(bx, by) + 1) * BLOCK)


# ---------------------------------------------------------------- сборка
def main():
    os.makedirs(VOX, exist_ok=True)
    os.makedirs(BUILD, exist_ok=True)
    human, wolf, pig = hero_human(), hero_wolfkin(), boar()
    oak_m, pine_m, hut_m, chest_m = oak(), pine(), hut(), chest()
    sword_m, shield_m = sword(), shield()
    fire_base, fire = campfire()
    rocks = [rock(31), rock(32)]
    for mdl in (human, wolf, pig, oak_m, pine_m, hut_m, chest_m, sword_m, shield_m, fire_base, fire, *rocks):
        n, p = write_vox(mdl, os.path.join(VOX, mdl.name + ".vox"))
        print(f"{mdl.name:22s} {n:6d} вокселей, {p:3d} цветов")

    # 1) персонажи и предметы в ряд
    row = [(human, 0), (wolf, 2.2), (pig, 4.8), (sword_m, 6.8), (shield_m, 8.0), (chest_m, 9.6)]
    objs = [scene_object(m, S, (x, 0, 0), rot=-20) for m, x in row]
    write_scene(os.path.join(BUILD, "lineup_chars.json"), objs,
                camera={"mode": "ortho", "az": 25, "el": 14, "zoom": 1.08}, ground=True, bg="#4a5160")

    # 2) природа и постройки в ряд
    row = [(pine_m, 0), (oak_m, 4.6), (hut_m, 10.6), (fire_base, 14.6), (rocks[0], 16.2)]
    objs = [scene_object(m, S, (x, 0, 0), rot=-20) for m, x in row]
    objs.append(scene_object(fire, S, (14.6, 0, 0), rot=25, emit=4.0))
    write_scene(os.path.join(BUILD, "lineup_props.json"), objs,
                camera={"mode": "ortho", "az": 25, "el": 16, "zoom": 1.05}, ground=True, bg="#4a5160")

    # 3) диорама — «так может выглядеть игра»
    objs = [scene_object(terrain(), BLOCK, (-W * BLOCK / 2, -D * BLOCK / 2, 0), center=False)]
    place = [(hut_m, 14, 23, 0), (oak_m, 33, 21, 10), (pine_m, 5, 16, 0), (pine_m, 40, 9, 0),
             (pine_m, 2, 27, 30), (pine_m, 27, 29, 0), (chest_m, 20, 20, -20),
             (human, 22, 10, 20), (wolf, 26, 12, 50), (pig, 33, 6, -55),
             (fire_base, 25, 15, 0), (rocks[0], 30, 14, 20), (rocks[1], 12, 12, 70)]
    for m, bx, by, r in place:
        objs.append(scene_object(m, S, at(bx, by), rot=r))
    objs.append(scene_object(fire, S, at(25, 15), emit=6.0))
    rng = human.rng
    rng.seed(42)
    busy = {(bx, by) for _, bx, by, _ in place}
    colors = ["#e85d75", "#f2f2f2", "#8f7ae6", "#ffb347"]
    for i in range(70):
        bx, by = rng.randint(1, W - 2), rng.randint(1, D - 2)
        if near_path(bx, by) or height(bx, by) <= 1 or (bx, by) in busy or (8 <= bx <= 21 and 18 <= by <= 27):
            continue
        x, y, z = at(bx, by)
        x += rng.uniform(-0.25, 0.25)
        y += rng.uniform(-0.25, 0.25)
        deco = flower(100 + i, rng.choice(colors)) if i % 3 == 0 else tuft(200 + i)
        objs.append(scene_object(deco, S, (x, y, z), rot=rng.randint(0, 90)))
    write_scene(os.path.join(BUILD, "diorama.json"), objs,
                camera={"mode": "persp", "az": 28, "el": 34, "lens": 38, "zoom": 0.78,
                        "target": [1.0, -1.5, 2.2]}, ground=False, bg="#9fcbe8")
    # 4) вид из игры: камера за спиной героя
    hx_, hy_, hz_ = at(22, 10)
    for o in objs:
        if o["name"] == "char_human":
            o["rot"] = 160
    write_scene(os.path.join(BUILD, "gameplay.json"), objs,
                camera={"mode": "persp", "az": -8, "el": 24, "lens": 30, "dist": 9.5,
                        "target": [hx_ + 0.6, hy_ + 2.8, hz_ + 1.0]}, ground=False, bg="#9fcbe8")
    print("сцены:", sorted(os.listdir(BUILD)))


if __name__ == "__main__":
    main()
