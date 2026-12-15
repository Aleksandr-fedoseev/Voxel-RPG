"""Набор предметов мира для ручных мест (W8): деревня, лагерь, руины, логово.

Формат assets/game/props.json: {"scale": 0.1, "models": {"имя": [x,y,z,r,g,b,...]}}
Воксель 0.1 м, ось z вверх, модель стоит на z=0, центр основания в (0, 0).
Стиль Cube World: крупные понятные формы, тёплое дерево, серый камень с мхом, без шума.

python3 tools/voxel/props.py
"""
import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
from voxlib import Model, hx, write_scene  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SCALE = 0.1

# Чистые ступенчатые палитры без шума
WOOD_DARK = ["#4c2e19", "#5c3920", "#6e4628", "#805331"]
WOOD_WARM = ["#6d4524", "#82552e", "#98663a", "#ae7948", "#c28d59"]
WOOD_LIGHT = ["#987042", "#ae8451", "#c49963", "#d8ae76"]
STONE = ["#565c64", "#68707a", "#7a838e", "#8e97a3", "#a2abb7"]
STONE_DARK = ["#444950", "#555b63", "#676e77", "#79818b"]
MOSS = ["#2e7a34", "#40943d", "#56af46", "#6ec750"]
IRON = ["#3b4048", "#4d545e", "#616975", "#767f8c"]
CLOTH_BEIGE = ["#b5a484", "#c8b796", "#dbcaa8", "#ebe0c2"]
CLOTH_OLIVE = ["#4f5d38", "#617244", "#748752", "#889c62"]
CLOTH_RED = ["#8f2222", "#ad2b2b", "#cb3737", "#e54b4b"]
CLOTH_BLUE = ["#22488a", "#2d5ca8", "#3b72c8", "#508ae4"]
CLOTH_GREEN = ["#1f6e3f", "#2a874f", "#38a161", "#4aba75"]
GOLD = ["#b58620", "#d4a12c", "#f0be3c", "#ffda62"]
BONE = ["#bdb5a2", "#d2cab8", "#e5dfd0", "#f4f0e4"]
FIRE = ["#c93314", "#eb5a1c", "#ff8c24", "#ffc83d", "#fff294"]
ROOF_TILE = ["#6c3322", "#823f2a", "#994c34", "#b05c40"]


def ramp(pal, t):
    i = int(round(max(0.0, min(1.0, t)) * (len(pal) - 1)))
    return hx(pal[i])


def recenter_ground(m):
    if not m.v:
        return m
    z_min = min(z for (_, _, z) in m.v)
    base = [(x, y) for (x, y, z) in m.v if z <= z_min + 2]
    xs = [p[0] for p in base]
    ys = [p[1] for p in base]
    dx = -int(round((min(xs) + max(xs)) / 2.0))
    dy = -int(round((min(ys) + max(ys)) / 2.0))
    dz = -z_min
    if dx or dy or dz:
        m.v = {(x + dx, y + dy, z + dz): c for (x, y, z), c in m.v.items()}
    return m


def shaded_box(m, x0, y0, z0, x1, y1, z1, pal, lo=0.25, hi=0.85):
    ax0, ax1 = min(x0, x1), max(x0, x1)
    ay0, ay1 = min(y0, y1), max(y0, y1)
    az0, az1 = min(z0, z1), max(z0, z1)
    dz = max(1, az1 - az0)
    for x in range(ax0, ax1 + 1):
        for y in range(ay0, ay1 + 1):
            for z in range(az0, az1 + 1):
                t = lo + (hi - lo) * ((z - az0) / dz)
                if y == ay0:
                    t += 0.08
                elif y == ay1:
                    t -= 0.08
                m.v[(x, y, z)] = ramp(pal, t)


def add_top_moss(m, seed=1, ratio=0.45, z_min_moss=4):
    """Кладёт органичные пятна мха на открытые верхние грани камня."""
    top = {}
    for (x, y, z) in m.v:
        if z > top.get((x, y), -1):
            top[(x, y)] = z
    for (x, y), tz in top.items():
        if tz >= z_min_moss:
            w = 0.5 + 0.5 * math.sin(x * 0.45 + seed) * math.cos(y * 0.45 - seed)
            if w > 1.0 - ratio:
                m.v[(x, y, tz)] = ramp(MOSS, 0.35 + 0.55 * w)
                if (x, y, tz - 1) in m.v and w > 1.0 - ratio * 0.55:
                    if any((x + dx, y + dy, tz) not in m.v for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                        m.v[(x, y, tz - 1)] = ramp(MOSS, 0.25)


# ================================================================ ДЕРЕВНЯ
def make_fence_1():
    """Секция деревянного забора с двумя горизонтальными жердями (2.0 × 1.1 м)."""
    m = Model("fence_1", 1)
    for px in (-9, 0, 9):
        shaded_box(m, px - 1, -1, 0, px + 1, 1, 10, WOOD_DARK, 0.2, 0.85)
        m.v[(px, 0, 11)] = hx(WOOD_DARK[-1])
    for rz in (3, 7):
        shaded_box(m, -9, 0, rz, 9, 0, rz + 1, WOOD_WARM, 0.35, 0.8)
    return recenter_ground(m)


def make_fence_2():
    """Секция штакетника (2.0 × 1.1 м)."""
    m = Model("fence_2", 2)
    for px in (-9, 9):
        shaded_box(m, px - 1, -1, 0, px + 1, 1, 10, WOOD_DARK, 0.2, 0.8)
    for rz in (3, 7):
        shaded_box(m, -9, 0, rz, 9, 0, rz, WOOD_DARK, 0.4, 0.7)
    for sx in range(-7, 8, 2):
        h = 9 + (sx % 3 == 0)
        shaded_box(m, sx, -1, 0, sx, -1, h, WOOD_WARM, 0.3, 0.9)
    return recenter_ground(m)


def make_gate():
    """Деревянные деревенские ворота с перекладиной и козырьком (2.6 × 2.6 м)."""
    m = Model("gate", 3)
    for sx in (-11, 11):
        shaded_box(m, sx - 1, -1, 0, sx + 1, 1, 22, WOOD_DARK, 0.2, 0.85)
        # Каменное основание столба
        shaded_box(m, sx - 2, -2, 0, sx + 2, 2, 3, STONE, 0.2, 0.7)
    # Верхняя балка + укосины
    shaded_box(m, -13, -1, 21, 13, 1, 23, WOOD_DARK, 0.3, 0.9)
    m.line((-10, 0, 16), (-5, 0, 21), hx(WOOD_DARK[2]), r=0.8)
    m.line((10, 0, 16), (5, 0, 21), hx(WOOD_DARK[2]), r=0.8)
    # Маленькая двускатная крыша над перекладиной
    for z in range(3):
        shaded_box(m, -14, -3 + z, 24 + z, 14, 3 - z, 24 + z, ROOF_TILE, 0.3 + z * 0.25, 0.4 + z * 0.25)
    # Приоткрытые створки ворот
    for side in (-1, 1):
        for x in range(1, 8):
            gx = side * (10 - x)
            gy = -int(round(x * 0.35))
            shaded_box(m, gx, gy, 1, gx, gy, 13, WOOD_WARM, 0.3, 0.85)
        # Железные петли
        for hz in (3, 11):
            m.box(side * 9, -1, hz, side * 7, 0, hz, hx(IRON[1]))
    return recenter_ground(m)


def make_well():
    """Каменный колодец с деревянным навесом, воротом и ведром (2.7 м)."""
    m = Model("well", 4)
    # Круглая каменная кладка
    for z in range(0, 9):
        for x in range(-7, 8):
            for y in range(-7, 8):
                d = math.hypot(x, y)
                if 4.2 <= d <= 6.8:
                    t = 0.20 + 0.65 * (z / 8.0) + (0.08 if (x + y + z) % 3 == 0 else 0.0)
                    m.v[(x, y, z)] = ramp(STONE, t)
                elif d < 4.2 and z == 2:
                    m.v[(x, y, z)] = hx("#2c6fa8")  # Вода в глубине колодца
    add_top_moss(m, seed=4, ratio=0.35, z_min_moss=8)
    # Два деревянных столба по бокам
    for sx in (-6, 6):
        shaded_box(m, sx, -1, 8, sx + (1 if sx < 0 else -1), 1, 21, WOOD_DARK, 0.25, 0.8)
    # Ворот с рукояткой и верёвкой + ведро
    shaded_box(m, -6, 0, 15, 6, 0, 15, WOOD_LIGHT, 0.5, 0.8)
    m.box(7, 0, 15, 8, 0, 15, hx(IRON[2]))
    m.box(8, 0, 15, 8, -2, 13, hx(IRON[2]))
    for z in range(10, 15):
        m.v[(0, 0, z)] = hx(CLOTH_BEIGE[1])
    shaded_box(m, -1, -1, 8, 1, 1, 10, WOOD_WARM, 0.4, 0.8)
    m.box(-1, -1, 9, 1, 1, 9, hx(IRON[1]))
    # Двускатная черепичная крыша
    for step in range(7):
        z = 20 + step
        w = 8 - step
        shaded_box(m, -9, -w, z, 9, w, z, ROOF_TILE, 0.25 + step * 0.11, 0.35 + step * 0.11)
        if step < 6:
            m.clear(-7, -(w - 2), z, 7, w - 2, z)
    return recenter_ground(m)


def make_cart():
    """Деревянная телега на двух больших колёсах с оглоблями и мешками (2.4 м)."""
    m = Model("cart", 5)
    # Кузов
    shaded_box(m, -7, -6, 5, 7, 6, 6, WOOD_WARM, 0.3, 0.7)
    # Борта (передний, задний и боковые решётчатые)
    shaded_box(m, -7, -6, 7, -7, 6, 11, WOOD_WARM, 0.35, 0.85)
    shaded_box(m, 7, -6, 7, 7, 6, 11, WOOD_WARM, 0.35, 0.85)
    for sy in (-6, 6):
        for sx in (-7, -3, 1, 5, 7):
            shaded_box(m, sx, sy, 7, sx, sy, 11, WOOD_DARK, 0.3, 0.8)
        shaded_box(m, -7, sy, 8, 7, sy, 8, WOOD_WARM, 0.4, 0.8)
        shaded_box(m, -7, sy, 11, 7, sy, 11, WOOD_WARM, 0.5, 0.9)
    # Оглобли вперёд (-X)
    for sy in (-4, 4):
        m.line((-7, sy, 5), (-16, sy, 4), hx(WOOD_DARK[2]), r=0.6)
    # Ось и 2 больших колеса со спицами
    shaded_box(m, 0, -8, 4, 0, 8, 4, WOOD_DARK, 0.3, 0.6)
    for sy in (-8, 8):
        for dx in range(-4, 5):
            for dz in range(-4, 5):
                d = math.hypot(dx, dz)
                if 3.2 <= d <= 4.3:
                    m.v[(dx, sy, 4 + dz)] = hx(WOOD_DARK[2] if (dx + dz) % 2 == 0 else IRON[1])
                elif d < 3.2 and (dx == 0 or dz == 0):
                    m.v[(dx, sy, 4 + dz)] = hx(WOOD_WARM[2])
        m.v[(0, sy, 4)] = hx(IRON[2])
    # Груз: два мешка и ящик внутри
    shaded_box(m, -5, -4, 7, 0, 0, 11, WOOD_LIGHT, 0.3, 0.85)
    m.ellipsoid(3, -2, 9, 3.0, 2.5, 2.4, lambda x, y, z: ramp(CLOTH_BEIGE, (z - 6) / 5.0))
    m.ellipsoid(2, 3, 9, 2.8, 2.4, 2.2, lambda x, y, z: ramp(CLOTH_BEIGE, (z - 6) / 5.0))
    return recenter_ground(m)


def make_barrel():
    """Деревянная бочка с двумя железными обручами (0.9 м)."""
    m = Model("barrel", 6)
    for z in range(0, 9):
        u = (z - 4.0) / 4.0
        r = 3.6 - 0.55 * (u * u)
        for x in range(-4, 5):
            for y in range(-4, 5):
                d = math.hypot(x, y)
                if d <= r:
                    if z in (2, 6) and d >= r - 0.9:
                        m.v[(x, y, z)] = ramp(IRON, 0.35 + 0.3 * (y < 0))
                    elif z == 8 and d <= r - 0.8:
                        m.v[(x, y, z)] = hx(WOOD_DARK[1])
                    else:
                        plank = 0.08 if (x % 2 == 0) else -0.06
                        m.v[(x, y, z)] = ramp(WOOD_WARM, 0.35 + 0.4 * (z / 8.0) + plank)
    return recenter_ground(m)


def make_crate(name, size):
    """Деревянный ящик с внешней рамой и диагональной рейкой."""
    m = Model(name, 7)
    h = size // 2
    s0, s1 = -h, -h + size - 1
    shaded_box(m, s0, s0, 0, s1, s1, size - 1, WOOD_LIGHT, 0.35, 0.85)
    # Тёмная внешняя рама по рёбрам и диагональ
    for x in range(s0, s1 + 1):
        for y in range(s0, s1 + 1):
            for z in range(0, size):
                ex = x in (s0, s1)
                ey = y in (s0, s1)
                ez = z in (0, size - 1)
                if (ex and ey) or (ex and ez) or (ey and ez):
                    m.v[(x, y, z)] = ramp(WOOD_DARK, 0.35 + 0.45 * (z / max(1, size - 1)))
                elif (ey and abs((x - s0) - z) <= 0) or (ex and abs((y - s0) - z) <= 0):
                    m.v[(x, y, z)] = hx(WOOD_WARM[2])
    return recenter_ground(m)


def make_sack():
    """Полный мешок с перевязанной горловиной (0.8 м)."""
    m = Model("sack", 8)
    m.ellipsoid(0, 0, 3.2, 3.6, 3.2, 3.4, lambda x, y, z: ramp(CLOTH_BEIGE, 0.25 + 0.65 * (z / 7.0)))
    m.clear(-5, -5, -4, 5, 5, -1)
    # Перевязка верёвкой и верхняя «юбочка» мешка
    m.disc(0, 0, 6, 1.8, hx(WOOD_DARK[2]))
    m.disc(0, 0, 7, 2.3, hx(CLOTH_BEIGE[3]))
    m.v[(0, 0, 7)] = hx(CLOTH_BEIGE[0])
    return recenter_ground(m)


def make_bench():
    """Деревянная скамья (1.6 × 0.5 × 0.5 м)."""
    m = Model("bench", 9)
    shaded_box(m, -8, -2, 4, 8, 2, 4, WOOD_WARM, 0.5, 0.9)
    for sx in (-6, 6):
        shaded_box(m, sx - 1, -2, 0, sx, 2, 3, WOOD_DARK, 0.25, 0.7)
    shaded_box(m, -6, 0, 1, 6, 0, 1, WOOD_DARK, 0.35, 0.6)
    return recenter_ground(m)


def make_table():
    """Деревянный стол (1.6 × 0.9 × 0.8 м)."""
    m = Model("table", 10)
    shaded_box(m, -8, -4, 7, 8, 4, 7, WOOD_WARM, 0.5, 0.9)
    shaded_box(m, -7, -3, 6, 7, 3, 6, WOOD_DARK, 0.35, 0.6)
    for sx in (-7, 7):
        for sy in (-3, 3):
            shaded_box(m, sx, sy, 0, sx, sy, 6, WOOD_DARK, 0.25, 0.7)
    return recenter_ground(m)


def make_lantern_post():
    """Фонарный столб 3.0 м с кованым кронштейном и тёплым жёлтым фонарём."""
    m = Model("lantern_post", 11)
    shaded_box(m, -2, -2, 0, 2, 2, 3, STONE, 0.25, 0.7)
    shaded_box(m, -1, -1, 3, 1, 1, 28, WOOD_DARK, 0.25, 0.85)
    # Кронштейн вперёд (-Y)
    shaded_box(m, 0, -7, 27, 0, -1, 28, IRON, 0.3, 0.8)
    m.line((0, -1, 22), (0, -5, 27), hx(IRON[1]), r=0.5)
    # Подвес и фонарь с тёплым свечением
    m.v[(0, -6, 26)] = hx(IRON[2])
    shaded_box(m, -1, -7, 25, 1, -5, 25, IRON, 0.4, 0.8)
    shaded_box(m, -1, -7, 21, 1, -5, 21, IRON, 0.3, 0.7)
    shaded_box(m, -1, -7, 22, 1, -5, 24, FIRE, 0.65, 1.0)
    # Тёмные уголки фонаря
    for dx in (-1, 1):
        for dy in (-7, -5):
            for z in (22, 23, 24):
                m.v[(dx, dy, z)] = hx(IRON[0])
    return recenter_ground(m)


def make_signpost():
    """Дорожный указатель 2.4 м с двумя табличками-стрелками."""
    m = Model("signpost", 12)
    shaded_box(m, -1, -1, 0, 1, 1, 23, WOOD_DARK, 0.25, 0.8)
    # Верхняя стрелка вправо (+X)
    shaded_box(m, -2, -2, 18, 8, -2, 20, WOOD_LIGHT, 0.4, 0.9)
    m.v[(9, -2, 19)] = hx(WOOD_LIGHT[-1])
    # Нижняя стрелка влево (-X)
    shaded_box(m, -8, 2, 14, 2, 2, 16, WOOD_LIGHT, 0.35, 0.85)
    m.v[(-9, 2, 15)] = hx(WOOD_LIGHT[-1])
    return recenter_ground(m)


def make_market_stall():
    """Рыночный прилавок с полосатым красно-кремовым тентом и товарами (2.6 × 1.6 × 2.5 м)."""
    m = Model("market_stall", 13)
    # Прилавок
    shaded_box(m, -12, -6, 0, 12, 4, 8, WOOD_WARM, 0.25, 0.8)
    shaded_box(m, -13, -7, 9, 13, 5, 9, WOOD_LIGHT, 0.5, 0.9)
    # 4 стойки
    for sx in (-12, 12):
        shaded_box(m, sx, -6, 0, sx, -6, 22, WOOD_DARK, 0.25, 0.8)
        shaded_box(m, sx, 5, 0, sx, 5, 24, WOOD_DARK, 0.25, 0.8)
    # Полосатый наклонный тент
    for x in range(-13, 14):
        stripe = CLOTH_RED if ((x + 13) // 3) % 2 == 0 else CLOTH_BEIGE
        for y in range(-8, 7):
            z = 21 + int(round((y + 8) * 0.28))
            m.v[(x, y, z)] = ramp(stripe, 0.45 + 0.45 * ((y + 8) / 14.0))
        # Свисающая бахрома спереди
        m.v[(x, -8, 20)] = hx(stripe[1])
    # Товары на прилавке: яблоки, хлеб, кувшин
    for dx in range(-9, -4):
        for dy in range(-4, 0):
            m.v[(dx, dy, 10)] = hx("#d9382e" if (dx + dy) % 2 == 0 else "#f2553a")
    shaded_box(m, -1, -4, 10, 3, 0, 11, HAY_PAL := ["#b88332", "#d49c42", "#ebb554"], 0.4, 0.9)
    shaded_box(m, 6, -3, 10, 9, 0, 12, CLOTH_BLUE, 0.3, 0.85)
    return recenter_ground(m)


def make_anvil():
    """Кузнечная наковальня на массивном деревянном чурбаке (1.0 м)."""
    m = Model("anvil", 14)
    # Деревянный чурбак
    for z in range(0, 6):
        for x in range(-4, 5):
            for y in range(-4, 5):
                if math.hypot(x, y) <= 3.6:
                    m.v[(x, y, z)] = ramp(WOOD_DARK, 0.3 + 0.5 * (z / 5.0))
    # Основание, шейка, массивная верхняя площадка и рог наковальни
    shaded_box(m, -4, -2, 6, 4, 2, 6, IRON, 0.2, 0.5)
    shaded_box(m, -2, -1, 7, 2, 1, 8, IRON, 0.25, 0.55)
    shaded_box(m, -5, -2, 9, 4, 2, 10, IRON, 0.45, 0.95)
    # Конический рог вправо (+X)
    shaded_box(m, 5, -1, 9, 6, 1, 10, IRON, 0.5, 0.9)
    m.box(7, 0, 10, 8, 0, 10, hx(IRON[-1]))
    return recenter_ground(m)


def make_firewood_pile():
    """Поленница дров (1.5 × 0.8 × 0.9 м)."""
    m = Model("firewood_pile", 15)
    rows = [(0, 6), (2, 5), (4, 5), (6, 4), (8, 3)]
    for z0, cnt in rows:
        x_start = -(cnt * 2) // 2
        for i in range(cnt):
            cx = x_start + i * 2 + (z0 // 2 % 2)
            shaded_box(m, cx, -4, z0, cx + 1, 4, z0 + 1, WOOD_DARK, 0.3, 0.75)
            # Светлые торцы поленьев
            for sy in (-4, 4):
                m.box(cx, sy, z0, cx + 1, sy, z0 + 1, hx(WOOD_LIGHT[2 if i % 2 == 0 else 3]))
    return recenter_ground(m)


# ================================================================ ЛАГЕРЬ
def make_tent_1():
    """Треугольная палатка-шалаш бежевой парусины (2.4 × 2.2 × 1.8 м)."""
    m = Model("tent_1", 21)
    h = 18
    for z in range(0, h):
        half_w = int(round(11 * (1.0 - z / h)))
        for y in range(-11, 12):
            for x in (-half_w, half_w):
                m.v[(x, y, z)] = ramp(CLOTH_BEIGE, 0.25 + 0.70 * (z / h))
            # Задняя стенка закрыта
            if y == 11:
                for x in range(-half_w, half_w + 1):
                    m.v[(x, y, z)] = ramp(CLOTH_BEIGE, 0.20 + 0.60 * (z / h))
    # Центральная балка и стойки
    shaded_box(m, 0, -12, h - 1, 0, 12, h - 1, WOOD_DARK, 0.4, 0.8)
    for sy in (-11, 11):
        shaded_box(m, 0, sy, 0, 0, sy, h - 1, WOOD_DARK, 0.3, 0.7)
    return recenter_ground(m)


def make_tent_2():
    """Большой лагерный шатёр оливкового цвета со стенками (3.0 × 2.6 × 2.2 м)."""
    m = Model("tent_2", 22)
    wall_h = 10
    roof_h = 12
    # Стенки (вход спереди -Y шириной 8)
    for z in range(0, wall_h):
        for x in range(-14, 15):
            m.v[(x, 12, z)] = ramp(CLOTH_OLIVE, 0.25 + 0.45 * (z / wall_h))
            if abs(x) >= 5:
                m.v[(x, -12, z)] = ramp(CLOTH_OLIVE, 0.30 + 0.45 * (z / wall_h))
        for y in range(-12, 13):
            for x in (-14, 14):
                m.v[(x, y, z)] = ramp(CLOTH_OLIVE, 0.25 + 0.45 * (z / wall_h))
    # Двускатная крыша
    for dz in range(0, roof_h):
        z = wall_h + dz
        hw = int(round(15 * (1.0 - dz / roof_h)))
        for y in range(-13, 14):
            for x in (-hw, hw):
                m.v[(x, y, z)] = ramp(CLOTH_OLIVE, 0.45 + 0.55 * (dz / roof_h))
            if y in (-13, 13):
                for x in range(-hw, hw + 1):
                    m.v[(x, y, z)] = ramp(CLOTH_OLIVE, 0.35 + 0.50 * (dz / roof_h))
    # Колья и верёвки
    for sx in (-14, 14):
        for sy in (-12, 12):
            shaded_box(m, sx, sy, 0, sx, sy, wall_h, WOOD_DARK, 0.3, 0.7)
    return recenter_ground(m)


def make_campfire_big():
    """Большой лагерный костёр в кольце камней с поленьями и пламенем (1.6 × 1.6 × 1.2 м)."""
    m = Model("campfire_big", 23)
    # Кольцо из 10 камней
    for i in range(10):
        ang = (i / 10.0) * math.tau
        cx, cy = math.cos(ang) * 6.5, math.sin(ang) * 6.5
        m.ellipsoid(cx, cy, 1.0, 1.8, 1.8, 1.4, lambda x, y, z: ramp(STONE, 0.25 + 0.55 * (z / 3.0)))
    m.clear(-12, -12, -5, 12, 12, -1)
    # Угли в центре
    m.disc(0, 0, 0, 5.0, hx("#2c2420"))
    m.disc(0, 0, 1, 3.6, hx("#9c2810"))
    # Скрещённые поленья
    for ang in (0.2, 1.2, 2.3):
        dx, dy = math.cos(ang) * 5.0, math.sin(ang) * 5.0
        m.line((-dx, -dy, 1), (dx, dy, 3), hx(WOOD_DARK[1]), r=0.95)
    # Языки яркого пламени (ступенчатый градиент от красного к бело-жёлтому)
    for z in range(2, 12):
        u = (z - 2) / 9.0
        r = 3.2 * (1.0 - 0.85 * u)
        for x in range(-4, 5):
            for y in range(-4, 5):
                if math.hypot(x, y) <= r:
                    m.v[(x, y, z)] = ramp(FIRE, 0.2 + 0.8 * u)
    m.v[(1, -1, 9)] = hx(FIRE[3])
    m.v[(-1, 1, 8)] = hx(FIRE[2])
    return recenter_ground(m)


def make_palisade():
    """Секция остроконечного частокола (2.1 × 0.5 × 2.5 м)."""
    m = Model("palisade", 24)
    heights = [23, 25, 22, 24, 25, 23, 24]
    for i, h in enumerate(heights):
        cx = -9 + i * 3
        shaded_box(m, cx - 1, -1, 0, cx + 1, 1, h - 3, WOOD_DARK, 0.2, 0.8)
        shaded_box(m, cx, -1, h - 2, cx, 1, h - 1, WOOD_LIGHT, 0.45, 0.85)
        m.v[(cx, 0, h)] = hx(WOOD_LIGHT[-1])
    # Две горизонтальные стяжки сзади
    for rz in (6, 16):
        shaded_box(m, -10, 2, rz, 10, 2, rz + 1, WOOD_WARM, 0.35, 0.75)
    return recenter_ground(m)


def make_watchtower():
    """Деревянная дозорная вышка 5.6 м: столбы, раскосы, помост с парапетом, лестница, крыша."""
    m = Model("watchtower", 25)
    # 4 мощных столба до высоты 5.0 м
    for sx in (-9, 9):
        for sy in (-9, 9):
            shaded_box(m, sx - 1, sy - 1, 0, sx + 1, sy + 1, 48, WOOD_DARK, 0.2, 0.8)
    # Раскосы в нижней части (z = 2..28)
    for sy in (-9, 9):
        m.line((-9, sy, 2), (9, sy, 28), hx(WOOD_DARK[2]), r=0.8)
        m.line((9, sy, 2), (-9, sy, 28), hx(WOOD_DARK[2]), r=0.8)
    for sx in (-9, 9):
        m.line((sx, -9, 2), (sx, 9, 28), hx(WOOD_DARK[2]), r=0.8)
    # Помост на высоте z = 29..30
    shaded_box(m, -11, -11, 29, 11, 11, 30, WOOD_WARM, 0.4, 0.85)
    # Парапет по периметру (высота 9 вокселей, с проёмом спереди для лестницы)
    for z in range(31, 39):
        for x in range(-11, 12):
            m.v[(x, 11, z)] = ramp(WOOD_WARM, 0.35 + 0.5 * ((z - 31) / 8.0))
            if abs(x) >= 4:
                m.v[(x, -11, z)] = ramp(WOOD_WARM, 0.35 + 0.5 * ((z - 31) / 8.0))
        for y in range(-11, 12):
            for x in (-11, 11):
                m.v[(x, y, z)] = ramp(WOOD_WARM, 0.35 + 0.5 * ((z - 31) / 8.0))
    # Приставная лестница спереди (-Y)
    for lx in (-2, 2):
        shaded_box(m, lx, -12, 0, lx, -12, 31, WOOD_LIGHT, 0.35, 0.85)
    for lz in range(3, 30, 3):
        shaded_box(m, -2, -12, lz, 2, -12, lz, WOOD_LIGHT, 0.5, 0.9)
    # Пирамидальная крыша (z = 48..56)
    for step in range(9):
        z = 48 + step
        w = 13 - step * 1.4
        wi = max(0, int(round(w)))
        shaded_box(m, -wi, -wi, z, wi, wi, z, ROOF_TILE, 0.25 + step * 0.09, 0.35 + step * 0.09)
        if wi >= 3 and step < 8:
            m.clear(-(wi - 2), -(wi - 2), z, wi - 2, wi - 2, z)
    return recenter_ground(m)


def make_banner(name, seed, pal):
    """Фракционное знамя на древке с перекладиной и золотым навершием (3.0 м)."""
    m = Model(name, seed)
    shaded_box(m, -2, -2, 0, 2, 2, 2, STONE, 0.3, 0.7)
    shaded_box(m, 0, 0, 2, 0, 0, 28, WOOD_DARK, 0.3, 0.8)
    m.box(0, 0, 29, 0, 0, 30, hx(GOLD[-1]))
    # Перекладина
    shaded_box(m, -5, -1, 26, 5, -1, 26, WOOD_WARM, 0.5, 0.85)
    # Полотнище с вырезом «ласточкин хвост» и золотой каймой/эмблемой
    for z in range(11, 26):
        wave_y = -1 - int(round(0.7 * math.sin((26 - z) * 0.45)))
        for x in range(-4, 5):
            if z < 14 and abs(x) < (14 - z):
                continue
            c = ramp(pal, 0.35 + 0.55 * ((z - 11) / 14.0))
            if abs(x) == 4 or z == 25:
                c = hx(GOLD[2])
            elif abs(x) + abs(z - 20) <= 2:
                c = hx(GOLD[-1])
            m.v[(x, wave_y, z)] = c
    return recenter_ground(m)


# ================================================================ РУИНЫ
def make_ruin_wall(name, seed, width, height, broken_profile):
    """Секция каменной стены руин с рваным обломанным верхом и мхом."""
    m = Model(name, seed)
    hw = width // 2
    for x in range(-hw, hw + 1):
        u = (x + hw) / max(1.0, width)
        h_local = int(round(height * broken_profile(u)))
        for y in range(-2, 3):
            for z in range(0, h_local):
                # Небольшой цоколь внизу
                if z <= 2 and abs(y) == 2:
                    t = 0.20 + 0.25 * (z / 2.0)
                else:
                    block = 0.08 if ((x // 4 + z // 3) % 2 == 0) else -0.06
                    t = 0.25 + 0.55 * (z / max(1.0, height)) + block
                m.v[(x, y, z)] = ramp(STONE, t)
        # Цокольный выступ
        for y in (-3, 3):
            for z in range(0, 3):
                m.v[(x, y, z)] = ramp(STONE_DARK, 0.25 + 0.35 * (z / 2.0))
    add_top_moss(m, seed=seed, ratio=0.55, z_min_moss=5)
    return recenter_ground(m)


def make_ruin_arch():
    """Древняя каменная арка руин с замковым камнем и мхом (3.0 × 3.2 м)."""
    m = Model("ruin_arch", 34)
    # Две колонны-опоры
    for sx in (-12, 12):
        shaded_box(m, sx - 3, -3, 0, sx + 3, 3, 4, STONE_DARK, 0.25, 0.65)
        shaded_box(m, sx - 2, -2, 4, sx + 2, 2, 20, STONE, 0.25, 0.75)
    # Полукруглая арка сверху (центр (0, 0, 18), радиус 9..14)
    for x in range(-15, 16):
        for z in range(18, 32):
            d = math.hypot(x, z - 18)
            if 9.2 <= d <= 14.2:
                # Чуть обломанный правый верхний край для эффекта руин
                if x > 9 and z > 27:
                    continue
                for y in range(-2, 3):
                    block = 0.08 if ((x // 3 + z // 3) % 2 == 0) else -0.06
                    m.v[(x, y, z)] = ramp(STONE, 0.35 + 0.50 * ((z - 18) / 14.0) + block)
    add_top_moss(m, seed=34, ratio=0.55, z_min_moss=18)
    return recenter_ground(m)


def make_ruin_pillar(name, seed, height, broken=False):
    """Каменная колонна: целая с капителью или обломанная со сколом."""
    m = Model(name, seed)
    # База колонны
    shaded_box(m, -4, -4, 0, 4, 4, 2, STONE_DARK, 0.25, 0.65)
    shaded_box(m, -3, -3, 3, 3, 3, 4, STONE, 0.35, 0.75)
    # Ствол колонны (восьмигранный)
    top_z = height - (0 if broken else 5)
    for z in range(5, top_z):
        for x in range(-3, 4):
            for y in range(-3, 4):
                if abs(x) == 3 and abs(y) == 3:
                    continue
                if broken and z > top_z - 5 and (x + y) > (top_z - z - 1):
                    continue
                flute = -0.08 if (x == 0 or y == 0) else 0.05
                m.v[(x, y, z)] = ramp(STONE, 0.30 + 0.50 * (z / max(1.0, height)) + flute)
    if not broken:
        # Капитель
        shaded_box(m, -4, -4, top_z, 4, 4, top_z + 1, STONE, 0.5, 0.85)
        shaded_box(m, -5, -5, top_z + 2, 5, 5, height - 1, STONE, 0.6, 0.95)
    add_top_moss(m, seed=seed, ratio=0.50, z_min_moss=12)
    return recenter_ground(m)


def make_statue_broken():
    """Обломанная каменная статуя стража на постаменте с мхом (2.6 м)."""
    m = Model("statue_broken", 37)
    # Постамент
    shaded_box(m, -6, -6, 0, 6, 6, 3, STONE_DARK, 0.25, 0.65)
    shaded_box(m, -5, -5, 4, 5, 5, 9, STONE, 0.30, 0.75)
    shaded_box(m, -6, -6, 10, 6, 6, 10, STONE, 0.55, 0.85)
    # Ноги, туника и торс статуи (одна рука и половина головы отбиты)
    shaded_box(m, -4, -3, 11, 4, 3, 17, STONE, 0.35, 0.75)
    shaded_box(m, -5, -3, 18, 5, 3, 23, STONE, 0.45, 0.85)
    # Опущенный каменный меч спереди
    shaded_box(m, -1, -4, 11, 1, -4, 21, STONE_DARK, 0.4, 0.85)
    shaded_box(m, -3, -4, 19, 3, -4, 19, STONE_DARK, 0.5, 0.85)
    # Сохранившееся левое плечо и обломанный скол шеи
    shaded_box(m, -6, -2, 18, -5, 2, 22, STONE, 0.45, 0.8)
    shaded_box(m, -2, -2, 24, 1, 2, 25, STONE, 0.55, 0.9)
    add_top_moss(m, seed=37, ratio=0.48, z_min_moss=10)
    return recenter_ground(m)


def make_altar():
    """Древний каменный алтарь со ступенями и светящейся голубой руной (1.5 м)."""
    m = Model("altar", 38)
    # Две ступени
    shaded_box(m, -10, -8, 0, 10, 8, 1, STONE_DARK, 0.25, 0.6)
    shaded_box(m, -8, -6, 2, 8, 6, 3, STONE, 0.30, 0.7)
    # Стол алтаря
    shaded_box(m, -6, -4, 4, 6, 4, 10, STONE_DARK, 0.30, 0.7)
    shaded_box(m, -7, -5, 11, 7, 5, 12, STONE, 0.55, 0.9)
    # Чаша / рунический камень сверху
    shaded_box(m, -2, -2, 13, 2, 2, 14, STONE_DARK, 0.4, 0.8)
    m.box(-1, -1, 14, 1, 1, 14, hx("#5cc8ff"))
    m.v[(0, 0, 15)] = hx("#c4f0ff")
    # Руна на передней стенке
    for rz in (6, 7, 8):
        m.v[(0, -4, rz)] = hx("#4cb4f0")
    m.v[(-1, -4, 7)] = hx("#4cb4f0")
    m.v[(1, -4, 7)] = hx("#4cb4f0")
    add_top_moss(m, seed=38, ratio=0.38, z_min_moss=11)
    return recenter_ground(m)


def make_stairs_stone():
    """Каменная лестница из 5 ступеней с бортиками (2.0 × 1.8 × 1.5 м)."""
    m = Model("stairs_stone", 39)
    for step in range(5):
        y0 = -9 + step * 3
        z1 = (step + 1) * 3 - 1
        shaded_box(m, -9, y0, 0, 9, 8, z1, STONE, 0.25 + step * 0.08, 0.75 + step * 0.05)
    # Боковые каменные парапеты
    for sx in (-10, 10):
        for step in range(5):
            y0 = -9 + step * 3
            z1 = (step + 1) * 3 + 1
            shaded_box(m, sx, y0, 0, sx, y0 + 2, z1, STONE_DARK, 0.3, 0.8)
    add_top_moss(m, seed=39, ratio=0.40, z_min_moss=4)
    return recenter_ground(m)


# ================================================================ ЛОГОВО
def make_bones_1():
    """Груда костей с черепом (0.6 м)."""
    m = Model("bones_1", 41)
    # Разбросанные кости
    m.line((-6, -3, 0), (4, 2, 1), hx(BONE[1]), r=0.7)
    m.line((-4, 4, 0), (5, -2, 1), hx(BONE[2]), r=0.7)
    m.line((0, -5, 0), (2, 4, 2), hx(BONE[0]), r=0.65)
    # Череп сверху
    shaded_box(m, -2, -2, 2, 2, 2, 5, BONE, 0.45, 0.95)
    m.v[(-1, -2, 3)] = hx("#262220")
    m.v[(1, -2, 3)] = hx("#262220")
    m.clear(-10, -10, -4, 10, 10, -1)
    return recenter_ground(m)


def make_bones_2():
    """Крупная грудная клетка зверя с изогнутыми рёбрами (0.9 м)."""
    m = Model("bones_2", 42)
    # Позвоночник на земле
    shaded_box(m, -7, 0, 0, 7, 1, 1, BONE, 0.3, 0.7)
    # 4 пары изогнутых рёбер
    for rx in (-5, -2, 1, 4):
        for side in (-1, 1):
            for s in range(10):
                u = s / 9.0
                ang = u * math.pi * 0.78
                y = int(round(side * math.sin(ang) * 5.2))
                z = int(round((1.0 - math.cos(ang)) * 4.5))
                m.v[(rx, y, z)] = ramp(BONE, 0.35 + 0.60 * (z / 8.0))
    return recenter_ground(m)


def make_nest():
    """Гигантское гнездо из веток с тремя крупными пятнистыми яйцами (1.8 × 1.8 × 0.8 м)."""
    m = Model("nest", 43)
    # Чаша гнезда из переплетённых веток
    for z in range(0, 6):
        r_out = 7.5 + z * 0.45
        r_in = 4.5 + z * 0.35 if z >= 2 else 0.0
        for x in range(-10, 11):
            for y in range(-10, 11):
                d = math.hypot(x, y)
                wob = 0.55 * math.sin(math.atan2(y, x) * 7.0 + z)
                if r_in <= d <= r_out + wob:
                    m.v[(x, y, z)] = ramp(WOOD_DARK if (x + y + z) % 2 == 0 else WOOD_WARM, 0.25 + 0.6 * (z / 5.0))
    # Три крупных яйца внутри гнезда
    for (ex, ey, ez) in ((-2.2, -1.5, 4.2), (2.4, -1.0, 4.0), (0.0, 2.2, 4.4)):
        m.ellipsoid(ex, ey, ez, 2.1, 2.1, 2.8, lambda x, y, z: ramp(CLOTH_BEIGE, 0.45 + 0.55 * ((z - 2) / 5.0)))
        m.v[(int(round(ex + 1)), int(round(ey - 1)), int(round(ez + 1)))] = hx("#6e7e4c")
        m.v[(int(round(ex - 1)), int(round(ey)), int(round(ez)))] = hx("#6e7e4c")
    return recenter_ground(m)


def make_spikes():
    """Заострённые оборонительные колья-рогатка (1.8 × 1.0 × 1.4 м)."""
    m = Model("spikes", 44)
    # Массивное бревно-основание
    shaded_box(m, -8, -1, 0, 8, 2, 2, WOOD_DARK, 0.25, 0.7)
    # 5 заострённых кольев под углом вперёд (-Y)
    for i, sx in enumerate((-7, -3, 0, 4, 7)):
        h = 13 + (i % 2)
        m.line((sx, 2, 1), (sx, -6, h), lambda x, y, z: ramp(WOOD_LIGHT if z > h - 4 else WOOD_WARM, z / h), r=0.85)
        m.v[(sx, -6, h)] = hx(WOOD_LIGHT[-1])
    m.clear(-12, -12, -4, 12, 12, -1)
    return recenter_ground(m)


def make_cage():
    """Железная клетка логова с прутьями и цепью сверху (1.4 × 1.4 × 2.0 м)."""
    m = Model("cage", 45)
    # Дно и верхняя рама
    shaded_box(m, -6, -6, 0, 6, 6, 1, IRON, 0.25, 0.6)
    shaded_box(m, -6, -6, 15, 6, 6, 16, IRON, 0.35, 0.8)
    # Прутья по периметру (каждые 3 вокселя)
    for x in range(-6, 7, 3):
        for y in (-6, 6):
            shaded_box(m, x, y, 2, x, y, 14, IRON, 0.3, 0.8)
    for y in range(-6, 7, 3):
        for x in (-6, 6):
            shaded_box(m, x, y, 2, x, y, 14, IRON, 0.3, 0.8)
    # Кольцо и звенья цепи сверху
    shaded_box(m, -2, -2, 17, 2, 2, 17, IRON, 0.45, 0.85)
    for z in range(18, 21):
        m.v[(0, 0, z)] = hx(IRON[2 if z % 2 == 0 else 1])
    # Косточка внутри клетки
    m.line((-3, -2, 2), (2, 2, 2), hx(BONE[2]), r=0.5)
    return recenter_ground(m)


def build_all_props():
    models = {}
    groups = {}

    def add(name, model, grp):
        models[name] = model
        groups[name] = grp

    # Деревня (16)
    add("fence_1", make_fence_1(), "деревня")
    add("fence_2", make_fence_2(), "деревня")
    add("gate", make_gate(), "деревня")
    add("well", make_well(), "деревня")
    add("cart", make_cart(), "деревня")
    add("barrel", make_barrel(), "деревня")
    add("crate_1", make_crate("crate_1", 8), "деревня")
    add("crate_2", make_crate("crate_2", 10), "деревня")
    add("sack", make_sack(), "деревня")
    add("bench", make_bench(), "деревня")
    add("table", make_table(), "деревня")
    add("lantern_post", make_lantern_post(), "деревня")
    add("signpost", make_signpost(), "деревня")
    add("market_stall", make_market_stall(), "деревня")
    add("anvil", make_anvil(), "деревня")
    add("firewood_pile", make_firewood_pile(), "деревня")

    # Лагерь (8)
    add("tent_1", make_tent_1(), "лагерь")
    add("tent_2", make_tent_2(), "лагерь")
    add("campfire_big", make_campfire_big(), "лагерь")
    add("palisade", make_palisade(), "лагерь")
    add("watchtower", make_watchtower(), "лагерь")
    add("banner_1", make_banner("banner_1", 26, CLOTH_RED), "лагерь")
    add("banner_2", make_banner("banner_2", 27, CLOTH_BLUE), "лагерь")
    add("banner_3", make_banner("banner_3", 28, CLOTH_GREEN), "лагерь")

    # Руины (9)
    add("ruin_wall_1", make_ruin_wall("ruin_wall_1", 31, 26, 22, lambda u: 0.72 + 0.28 * math.sin(u * math.pi)), "руины")
    add("ruin_wall_2", make_ruin_wall("ruin_wall_2", 32, 26, 24, lambda u: 0.95 - 0.50 * u), "руины")
    add("ruin_wall_3", make_ruin_wall("ruin_wall_3", 33, 24, 18, lambda u: 0.55 + 0.45 * math.cos((u - 0.3) * 3.5)), "руины")
    add("ruin_arch", make_ruin_arch(), "руины")
    add("ruin_pillar_1", make_ruin_pillar("ruin_pillar_1", 35, 34, broken=False), "руины")
    add("ruin_pillar_2", make_ruin_pillar("ruin_pillar_2", 36, 20, broken=True), "руины")
    add("statue_broken", make_statue_broken(), "руины")
    add("altar", make_altar(), "руины")
    add("stairs_stone", make_stairs_stone(), "руины")

    # Логово (5)
    add("bones_1", make_bones_1(), "логово")
    add("bones_2", make_bones_2(), "логово")
    add("nest", make_nest(), "логово")
    add("spikes", make_spikes(), "логово")
    add("cage", make_cage(), "логово")

    return models, groups


def load_hero_obj(pos=(0.0, 0.0, 0.0)):
    data = json.load(open(os.path.join(ROOT, "assets", "game", "hero.json")))
    vox = []
    for p in data["parts"]:
        vox.extend(p["voxels"])
    return {"name": "hero_scale", "scale": data["scale"], "pos": list(pos), "rot": 0.0,
            "center": True, "emit": 0.0, "voxels": vox}


def obj_from(m, pos, rot=0.0):
    return {"name": m.name, "scale": SCALE, "pos": list(pos), "rot": rot,
            "center": False, "emit": 0.0, "voxels": m.flat()}


def make_group_pads():
    """4 цветных площадки для превью 4 групп предметов: деревня, лагерь, руины, логово."""
    m = Model("props_pads", 1)
    pads = [
        (-16, -2, -1, 10, "#9e865e", "#8e7752"),   # деревня (земля/площадь)
        (2, 16, -1, 10, "#688e42", "#5d803a"),     # лагерь (поляна)
        (-16, -2, -12, -2, "#7c8578", "#6f786b"),  # руины (мох/камень)
        (2, 16, -12, -2, "#594b42", "#4e4139"),    # логово (тёмная земля)
        (-1, 1, -4, 0, "#a89878", "#968668"),      # площадка под героем
    ]
    for x0, x1, y0, y1, c1, c2 in pads:
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                m.v[(x, y, 0)] = hx(c1 if (x + y) % 2 == 0 else c2)
                m.v[(x, y, -1)] = hx("#3e342c")
    return {"name": "props_pads", "scale": 1.0, "pos": [0.0, 0.0, -1.0], "rot": 0.0,
            "center": False, "emit": 0.0, "voxels": m.flat()}


def write_preview(models, scene_path):
    objs = [make_group_pads(), load_hero_obj((0.0, -2.0, 0.0))]

    # 1. ДЕРЕВНЯ (левый задний квадрат: x in -15..-3, y in 0..9)
    objs.append(obj_from(models["gate"], (-13.5, 7.5, 0.0), 0))
    objs.append(obj_from(models["market_stall"], (-8.5, 7.5, 0.0), 0))
    objs.append(obj_from(models["well"], (-4.2, 7.0, 0.0), 15))
    objs.append(obj_from(models["lantern_post"], (-14.5, 4.0, 0.0), 0))
    objs.append(obj_from(models["signpost"], (-12.5, 4.0, 0.0), -10))
    objs.append(obj_from(models["cart"], (-9.5, 3.8, 0.0), 15))
    objs.append(obj_from(models["anvil"], (-6.0, 4.2, 0.0), 0))
    objs.append(obj_from(models["firewood_pile"], (-3.8, 3.8, 0.0), 0))
    objs.append(obj_from(models["fence_1"], (-13.8, 1.0, 0.0), 0))
    objs.append(obj_from(models["fence_2"], (-11.2, 1.0, 0.0), 0))
    objs.append(obj_from(models["table"], (-8.2, 1.0, 0.0), 0))
    objs.append(obj_from(models["bench"], (-8.2, -0.2, 0.0), 0))
    objs.append(obj_from(models["barrel"], (-5.8, 1.0, 0.0), 0))
    objs.append(obj_from(models["crate_1"], (-4.6, 1.0, 0.0), 10))
    objs.append(obj_from(models["crate_2"], (-3.4, 1.0, 0.0), -10))
    objs.append(obj_from(models["sack"], (-5.2, -0.2, 0.0), 0))

    # 2. ЛАГЕРЬ (правый задний квадрат: x in 3..15, y in 0..9)
    objs.append(obj_from(models["watchtower"], (13.0, 7.2, 0.0), 0))
    objs.append(obj_from(models["tent_2"], (8.2, 7.2, 0.0), 0))
    objs.append(obj_from(models["tent_1"], (4.5, 7.2, 0.0), 10))
    objs.append(obj_from(models["palisade"], (4.8, 1.8, 0.0), 0))
    objs.append(obj_from(models["campfire_big"], (8.2, 2.8, 0.0), 0))
    objs.append(obj_from(models["banner_1"], (11.2, 2.5, 0.0), 0))
    objs.append(obj_from(models["banner_2"], (12.8, 2.5, 0.0), 0))
    objs.append(obj_from(models["banner_3"], (14.4, 2.5, 0.0), 0))

    # 3. РУИНЫ (левый передний квадрат: x in -15..-3, y in -11..-3)
    objs.append(obj_from(models["ruin_arch"], (-13.0, -4.5, 0.0), 0))
    objs.append(obj_from(models["ruin_wall_1"], (-9.0, -4.2, 0.0), 0))
    objs.append(obj_from(models["ruin_wall_2"], (-5.5, -4.2, 0.0), 0))
    objs.append(obj_from(models["ruin_pillar_1"], (-14.2, -8.0, 0.0), 0))
    objs.append(obj_from(models["ruin_pillar_2"], (-12.0, -8.2, 0.0), 15))
    objs.append(obj_from(models["statue_broken"], (-9.5, -8.0, 0.0), 0))
    objs.append(obj_from(models["altar"], (-6.5, -8.0, 0.0), 0))
    objs.append(obj_from(models["stairs_stone"], (-3.8, -8.0, 0.0), 0))
    objs.append(obj_from(models["ruin_wall_3"], (-10.5, -10.5, 0.0), 0))

    # 4. ЛОГОВО (правый передний квадрат: x in 3..15, y in -11..-3)
    objs.append(obj_from(models["cage"], (5.2, -5.0, 0.0), 15))
    objs.append(obj_from(models["nest"], (9.2, -5.2, 0.0), 0))
    objs.append(obj_from(models["spikes"], (13.0, -5.2, 0.0), -10))
    objs.append(obj_from(models["bones_2"], (6.5, -9.0, 0.0), 20))
    objs.append(obj_from(models["bones_1"], (10.5, -9.0, 0.0), -15))

    os.makedirs(os.path.dirname(scene_path), exist_ok=True)
    write_scene(
        scene_path,
        objs,
        bg="#7cb8ec",
        ground=False,
        camera={"mode": "persp", "az": 0, "el": 30, "lens": 36, "target": [0.0, -1.0, 1.5], "dist": 38.0},
    )


def main():
    models, groups = build_all_props()
    out_json = os.path.join(ROOT, "assets", "game", "props.json")
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json, "w") as f:
        json.dump({"scale": SCALE, "models": {k: m.flat() for k, m in models.items()}}, f)
    scene_path = os.path.join(ROOT, "build", "render", "props_v1.json")
    write_preview(models, scene_path)
    print(f"{'model':<16} {'group':<10} {'height_m':>8} {'size_vox':>14} {'voxels':>8}")
    for k, m in models.items():
        (x0, y0, z0), (x1, y1, z1) = m.bounds()
        sx, sy, sz = x1 - x0 + 1, y1 - y0 + 1, z1 - z0 + 1
        print(f"{k:<16} {groups[k]:<10} {sz * SCALE:8.2f} {f'{sx}x{sy}x{sz}':>14} {len(m.v):8d}")
    print(f"Total props: {len(models)} -> {out_json}")


if __name__ == "__main__":
    main()
