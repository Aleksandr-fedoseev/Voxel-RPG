"""Набор моделей природы в стиле Cube World (W4) -> assets/game/nature.json и сцена для Blender.

Правила стиля (по референсам refs/cubeworld/*.jpg):
- масштаб 1 воксель = 0.1 м, ось z вверх, каждая модель стоит на z = 0 с центром основания в (0, 0);
- цвета насыщенные и чистые, БЕЗ случайного шума: плавные переходы ступенями по 1 шагу;
- лиственные деревья — крупные округлые кроны-«облака» из нескольких сфер на плотных стволах;
- ели — ярусные конусы с мягкими лапами; берёзы — светлый ствол с чечевичками и золотисто-лаймовая крона;
- трава — отдельные длинные травинки 1×1 со светлыми кончиками; цветы — яркие пятна на стебельках;
- валуны — скруглённые камни со шапкой мха сверху; плюс пень и поваленное бревно.

python3 tools/voxel/nature.py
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

# Палитры с равномерным шагом оттенков (соседние воксели отличаются максимум на 1 ступень)
OAK_RAMP = ["#1e682b", "#2a7f33", "#39973b", "#4cb043", "#63c74a", "#7cdb52", "#93e85c"]
BIRCH_RAMP = ["#4da336", "#64ba3e", "#7dd046", "#98e24f", "#b2ee58", "#c7f566"]
PINE_RAMP = ["#174a35", "#205f42", "#2b7550", "#388c5f", "#48a46e", "#5ab97d"]
BUSH_RAMP = ["#1f6b2c", "#2e8435", "#409e3e", "#56b846", "#6fd04f", "#88e058"]
MOSS_RAMP = ["#2b7a32", "#3d943b", "#52ae44", "#69c74d", "#80da56"]
BARK_OAK = ["#4f301b", "#5e3a21", "#6d4428", "#7c4f30", "#8b5a38"]
BARK_PINE = ["#422819", "#51311f", "#603b26", "#6f452d"]
BIRCH_BARK = ["#b8b3a6", "#cac5b8", "#dcd7ca", "#eae6da"]
BIRCH_MARK = "#45413d"
HEARTWOOD = ["#9e7544", "#b58a54", "#c99f67", "#dab37b"]
STONE_RAMP = ["#555b63", "#666d76", "#777f89", "#89919c", "#9ba4b0"]


def ramp_color(ramp, t):
    """Выбор цвета из ступенчатой палитры по плавному параметру t in [0..1] без шума."""
    idx = int(round(max(0.0, min(1.0, t)) * (len(ramp) - 1)))
    return hx(ramp[idx])


def recenter_ground(m):
    """Гарантирует min(z) == 0 и центр основания в (0, 0)."""
    if not m.v:
        return m
    z_min = min(z for (_, _, z) in m.v)
    base_pts = [(x, y) for (x, y, z) in m.v if z <= z_min + 1]
    xs = [p[0] for p in base_pts]
    ys = [p[1] for p in base_pts]
    dx = -int(round((min(xs) + max(xs)) / 2.0))
    dy = -int(round((min(ys) + max(ys)) / 2.0))
    dz = -z_min
    if dx or dy or dz:
        m.v = {(x + dx, y + dy, z + dz): c for (x, y, z), c in m.v.items()}
    return m


def add_foliage_spheres(m, spheres, ramp, z_lo, z_hi):
    """Объединение нескольких округлых сфер-«облаков» с плавным световым градиентом Cube World."""
    x_min = min(math.floor(cx - rx) for cx, cy, cz, rx, ry, rz in spheres)
    x_max = max(math.ceil(cx + rx) for cx, cy, cz, rx, ry, rz in spheres)
    y_min = min(math.floor(cy - ry) for cx, cy, cz, rx, ry, rz in spheres)
    y_max = max(math.ceil(cy + ry) for cx, cy, cz, rx, ry, rz in spheres)
    z_min = max(0, min(math.floor(cz - rz) for cx, cy, cz, rx, ry, rz in spheres))
    z_max = max(math.ceil(cz + rz) for cx, cy, cz, rx, ry, rz in spheres)

    span_z = max(1.0, z_hi - z_lo)
    for x in range(x_min, x_max + 1):
        for y in range(y_min, y_max + 1):
            for z in range(z_min, z_max + 1):
                w_sum = 0.0
                ln_sum = 0.0
                for cx, cy, cz, rx, ry, rz in spheres:
                    # Слегка уплощённый низ кроны (как в Cube World)
                    dz = (z - cz) / (rz * (0.78 if z < cz else 1.0))
                    d2 = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 + dz * dz
                    if d2 <= 1.0:
                        w = (1.0 - d2) + 0.05
                        ln = 0.5 + 0.26 * dz - 0.05 * ((x - cx) / rx) - 0.05 * ((y - cy) / ry)
                        w_sum += w
                        ln_sum += w * ln
                if w_sum > 0.0:
                    tz = (z - z_lo) / span_z
                    t = 0.76 * tz + 0.24 * (ln_sum / w_sum)
                    m.v[(x, y, z)] = ramp_color(ramp, t)


def make_oak(name, seed, height_vox, n_blobs):
    rng = random.Random(seed)
    m = Model(name, seed)
    trunk_h = int(round(height_vox * 0.36))
    r_base = 4.3 if height_vox >= 60 else 3.7
    r_mid = r_base - 1.0

    # Коренастый ствол с корнями и тенью под кроной (силуэт Cube World)
    for z in range(0, trunk_h + 7):
        r = r_base - (r_base - r_mid) * min(1.0, z / 7.0)
        if z >= trunk_h - 4:
            r += 0.45 * ((z - (trunk_h - 4)) / 6.0)
        for x in range(math.floor(-r - 1), math.ceil(r + 1) + 1):
            for y in range(math.floor(-r - 1), math.ceil(r + 1) + 1):
                if x * x + y * y <= r * r:
                    tb = 0.55 - 0.18 * (x / max(1.0, r)) - 0.18 * (y / max(1.0, r))
                    if z >= trunk_h - 3:
                        tb -= 0.24
                    m.v[(x, y, z)] = ramp_color(BARK_OAK, tb)

    # Корневые лапы на земле (z = 0..3)
    for k in range(5):
        ang = k * (math.tau / 5.0) + rng.uniform(-0.20, 0.20)
        rx, ry = math.cos(ang) * (r_base + 2.3), math.sin(ang) * (r_base + 2.3)
        m.line((0, 0, 3), (rx, ry, 0), hx(BARK_OAK[2]), r=1.35)
    m.clear(-20, -20, -5, 20, 20, -1)

    # Крупные округлые сферы-«облака» кроны (3–5 сфер)
    cz_main = trunk_h + (height_vox - trunk_h) * 0.42
    rz_main = (height_vox - trunk_h) * 0.36
    rx_main = rz_main * 1.48
    spheres = [(0.0, 0.0, cz_main, rx_main, rx_main, rz_main)]

    angles = [rng.uniform(0.0, math.tau) + i * (math.tau / (n_blobs - 1)) for i in range(n_blobs - 1)]
    for i, ang in enumerate(angles):
        dist = rx_main * rng.uniform(0.56, 0.72)
        bx = math.cos(ang) * dist
        by = math.sin(ang) * dist
        bz = cz_main + rng.uniform(-0.10, 0.20) * (height_vox - trunk_h)
        brx = rx_main * rng.uniform(0.68, 0.82)
        brz = rz_main * rng.uniform(0.72, 0.86)
        # Видимые толстые сучья, расходящиеся под кроной
        m.line((0, 0, trunk_h - 4), (bx * 0.72, by * 0.72, bz - brz * 0.45), hx(BARK_OAK[1]), r=1.65)
        spheres.append((bx, by, bz, brx, brx, brz))

    # Верхняя макушечная сфера до нужной высоты дерева (5–7 м)
    top_rz = rz_main * 0.68
    top_cz = height_vox - top_rz
    spheres.append((rng.uniform(-1.5, 1.5), rng.uniform(-1.5, 1.5), top_cz, rx_main * 0.74, rx_main * 0.74, top_rz))

    z_lo = min(cz - rz * 0.78 for _, _, cz, _, _, rz in spheres)
    add_foliage_spheres(m, spheres, OAK_RAMP, z_lo, height_vox)
    return recenter_ground(m)


def make_birch(name, seed, height_vox):
    rng = random.Random(seed)
    m = Model(name, seed)
    trunk_h = int(round(height_vox * 0.54))
    r_base = 2.4

    for z in range(0, trunk_h + 6):
        r = r_base if z < 3 else (1.9 if z < trunk_h * 0.7 else 1.55)
        for x in range(math.floor(-r - 1), math.ceil(r + 1) + 1):
            for y in range(math.floor(-r - 1), math.ceil(r + 1) + 1):
                if x * x + y * y <= r * r:
                    if z <= 2:
                        m.v[(x, y, z)] = hx("#58534d" if z <= 1 else "#8a857c")
                    else:
                        tb = 0.64 - 0.20 * (x / max(1.0, r)) - 0.20 * (y / max(1.0, r))
                        m.v[(x, y, z)] = ramp_color(BIRCH_BARK, tb)
        # Чёрные горизонтальные чечевички коры берёзы по всей окружности ствола
        if 4 <= z <= trunk_h - 2 and (z + seed) % 4 == 0:
            ang = ((z // 4) * 1.9 + seed) % math.tau
            for da in (-0.35, 0.0, 0.35):
                px = int(round(math.cos(ang + da) * r))
                py = int(round(math.sin(ang + da) * r))
                if (px, py, z) in m.v:
                    m.v[(px, py, z)] = hx(BIRCH_MARK)

    # Лёгкая, но цельная округлая крона из перекрывающихся облачков
    crown_h = height_vox - trunk_h
    cz_mid = trunk_h + crown_h * 0.42
    spheres = [(0.0, 0.0, cz_mid, 10.5, 10.5, crown_h * 0.38)]
    base_ang = rng.uniform(0.0, math.tau)
    for i in range(4):
        ang = base_ang + i * (math.tau / 4.0) + rng.uniform(-0.22, 0.22)
        cz = trunk_h + crown_h * (0.20 + 0.16 * i)
        dist = rng.uniform(5.2, 7.0) * (1.0 - 0.10 * i)
        bx, by = math.cos(ang) * dist, math.sin(ang) * dist
        rx = rng.uniform(7.5, 9.2)
        rz = rng.uniform(5.2, 6.4)
        m.line((0, 0, int(cz - 4)), (bx * 0.72, by * 0.72, cz - 1), hx(BIRCH_BARK[1]), r=0.95)
        spheres.append((bx, by, cz, rx, rx, rz))

    top_rz = 6.2
    spheres.append((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), height_vox - top_rz, 9.2, 9.2, top_rz))
    z_lo = min(cz - rz * 0.78 for _, _, cz, _, _, rz in spheres)
    add_foliage_spheres(m, spheres, BIRCH_RAMP, z_lo, height_vox)
    return recenter_ground(m)


def make_pine(name, seed, height_vox):
    rng = random.Random(seed)
    m = Model(name, seed)
    trunk_top = int(round(height_vox * 0.78))
    for z in range(0, trunk_top):
        r = 2.6 if z < 3 else (2.1 if z < 14 else 1.5)
        for x in range(-3, 4):
            for y in range(-3, 4):
                if x * x + y * y <= r * r:
                    tb = 0.5 - 0.2 * (x / max(1.0, r)) - 0.2 * (y / max(1.0, r))
                    m.v[(x, y, z)] = ramp_color(BARK_PINE, tb)

    # 5 перекрывающихся конических ярусов с мягкими фестонами лап
    n_tiers = 5
    z_start = int(round(height_vox * 0.16))
    span = height_vox - z_start
    phase0 = rng.uniform(0.0, math.tau)
    for ti in range(n_tiers):
        zb = z_start + int(round(span * (ti / n_tiers) * 0.80))
        zt = z_start + int(round(span * ((ti + 1.45) / (n_tiers + 0.45))))
        if ti == n_tiers - 1:
            zt = height_vox - 1
        h_tier = max(4, zt - zb)
        r_max = (height_vox * 0.20) * (1.0 - 0.68 * (ti / n_tiers)) + 2.2
        lobes = 5 if ti < 3 else 4
        ph = phase0 + ti * 0.65
        for z in range(zb, zt + 1):
            u = (z - zb) / max(1.0, h_tier)
            r_ring = r_max * (1.0 - 0.86 * (u ** 0.92))
            lim = math.ceil(r_ring + 2)
            for x in range(-lim, lim + 1):
                for y in range(-lim, lim + 1):
                    d = math.hypot(x, y)
                    ang = math.atan2(y, x)
                    lobe = 1.0 + 0.10 * (1.0 - u) * math.cos(lobes * ang + ph)
                    if d <= r_ring * lobe:
                        # Низ каждого яруса в глубокой тени, верх освещён солнцем
                        tl = 0.20 + 0.52 * u + 0.28 * (z / height_vox) - 0.08 * ((x + y) / max(2.0, 2.0 * r_max))
                        m.v[(x, y, z)] = ramp_color(PINE_RAMP, tl)
    m.v[(0, 0, height_vox - 1)] = hx(PINE_RAMP[-1])
    return recenter_ground(m)


def make_bush(name, seed, height_vox):
    rng = random.Random(seed)
    m = Model(name, seed)
    rz = height_vox * 0.54
    rx = height_vox * 0.72
    spheres = [(0.0, 0.0, rz * 0.92, rx * 0.92, rx * 0.92, rz * 1.05)]
    for i in range(3):
        ang = rng.uniform(0.0, math.tau) + i * (math.tau / 3.0)
        d = rx * 0.56
        spheres.append((math.cos(ang) * d, math.sin(ang) * d, rz * rng.uniform(0.55, 0.78),
                        rx * rng.uniform(0.62, 0.76), rx * rng.uniform(0.62, 0.76), rz * rng.uniform(0.62, 0.80)))
    add_foliage_spheres(m, spheres, BUSH_RAMP, 0.0, height_vox)
    m.clear(-25, -25, -10, 25, 25, -1)
    return recenter_ground(m)


def make_grass(name, seed, max_h, n_blades):
    """Пучок из 5–9 отдельных длинных травинок толщиной 1 воксель со светлыми кончиками."""
    rng = random.Random(seed)
    m = Model(name, seed)
    GRASS_BLADE = ["#2d7f32", "#429c3c", "#5bb845", "#7ad44f", "#99ea5a"]
    used_bases = set()
    for i in range(n_blades):
        ang = (i / n_blades) * math.tau + rng.uniform(-0.25, 0.25)
        rad = 0.0 if i == 0 else rng.uniform(1.4, 2.8)
        bx, by = int(round(math.cos(ang) * rad)), int(round(math.sin(ang) * rad))
        if (bx, by) in used_bases:
            bx += 1 if bx >= 0 else -1
        used_bases.add((bx, by))
        bh = max(3, max_h - (0 if i < 2 else rng.randint(0, 2)))
        lean_dx = int(round(math.cos(ang))) if bh >= 3 else 0
        lean_dy = int(round(math.sin(ang))) if bh >= 3 else 0
        for z in range(bh):
            bend = 1 if (z >= bh - 2 and (lean_dx or lean_dy)) else 0
            px, py = bx + lean_dx * bend, by + lean_dy * bend
            m.v[(px, py, z)] = ramp_color(GRASS_BLADE, z / max(1.0, bh - 1))
    return recenter_ground(m)


FLOWER_PALETTES = {
    # (лепестки_осн, лепестки_свет, сердцевина)
    "yellow": ("#f4c425", "#ffe04d", "#c96e14"),
    "blue": ("#3a88ec", "#66b2ff", "#ffe14a"),
    "white": ("#e8eef2", "#ffffff", "#f5c52b"),
    "red": ("#df3939", "#ff5e5e", "#ffe04d"),
}


def make_flowers(name, seed, color_key, n_flowers):
    """3–6 цветов на зелёных стебельках с яркой розеткой лепестков (как в Cube World)."""
    rng = random.Random(seed)
    m = Model(name, seed)
    pet_lo, pet_hi, core = FLOWER_PALETTES[color_key]
    stem_lo, stem_hi = hx("#2f8333"), hx("#49a840")

    placed = []
    for i in range(n_flowers):
        # Расставляем стебли так, чтобы головки цветов не слипались в один ком
        for _ in range(25):
            ang = (i / n_flowers) * math.tau + rng.uniform(-0.35, 0.35)
            rad = 0.0 if (i == 0 and n_flowers >= 4) else rng.uniform(2.0, 4.2)
            bx, by = int(round(math.cos(ang) * rad)), int(round(math.sin(ang) * rad))
            if all(abs(bx - px) + abs(by - py) >= 3 for px, py in placed):
                break
        placed.append((bx, by))
        fh = rng.randint(3, 5)
        for z in range(fh):
            m.v[(bx, by, z)] = stem_lo if z < 2 else stem_hi
        # Маленький листок на стебле
        if fh >= 4:
            lx = 1 if bx >= 0 else -1
            m.v[(bx + lx, by, 1)] = stem_hi
        # Головка цветка: крест из 4 лепестков + яркая сердцевина сверху
        z_head = fh
        m.v[(bx, by, z_head)] = hx(core)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            c = hx(pet_hi if (dx + dy) <= 0 else pet_lo)
            m.v[(bx + dx, by + dy, z_head)] = c
    return recenter_ground(m)


def make_rock(name, seed, rx, ry, rz, moss=True):
    """Приземистый скруглённый валун 0.6–1.5 м с природным асимметричным силуэтом и мхом сверху."""
    rng = random.Random(seed)
    m = Model(name, seed)
    # Главный массив шире в основании и чуть приплюснут, плюс 2 смещённых уступа
    blobs = [(0.0, 0.0, rz * 0.36, rx * 1.15, ry * 1.10, rz * 0.66)]
    a0 = rng.uniform(0.0, math.tau)
    blobs.append((
        math.cos(a0) * rx * 0.52,
        math.sin(a0) * ry * 0.45,
        rz * 0.28,
        rx * 0.78,
        ry * 0.72,
        rz * 0.50,
    ))
    blobs.append((
        math.cos(a0 + 2.3) * rx * 0.44,
        math.sin(a0 + 2.3) * ry * 0.48,
        rz * 0.22,
        rx * 0.66,
        ry * 0.64,
        rz * 0.42,
    ))

    x_lo = min(math.floor(cx - a) for cx, _, _, a, _, _ in blobs)
    x_hi = max(math.ceil(cx + a) for cx, _, _, a, _, _ in blobs)
    y_lo = min(math.floor(cy - b) for _, cy, _, _, b, _ in blobs)
    y_hi = max(math.ceil(cy + b) for _, cy, _, _, b, _ in blobs)
    z_hi = max(math.ceil(cz + c) for _, _, cz, _, _, c in blobs)

    for x in range(x_lo, x_hi + 1):
        for y in range(y_lo, y_hi + 1):
            for z in range(0, z_hi + 1):
                val = 0.0
                for cx, cy, cz, a, b, c in blobs:
                    d2 = ((x - cx) / a) ** 2 + ((y - cy) / b) ** 2 + ((z - cz) / c) ** 2
                    if d2 < 1.25:
                        val += max(0.0, 1.0 - d2) ** 1.25
                if val >= 0.24:
                    t = 0.20 + 0.65 * (z / max(1.0, z_hi)) - 0.14 * (x / max(1.0, rx)) - 0.14 * (y / max(1.0, ry))
                    m.v[(x, y, z)] = ramp_color(STONE_RAMP, t)

    if moss and m.v:
        top_z = max(z for (_, _, z) in m.v)
        top_map = {}
        for (x, y, z) in m.v:
            if z > top_map.get((x, y), -1):
                top_map[(x, y)] = z
        # Органичное пятно мха на верхней и слегка смещённой стороне валуна
        for (x, y), tz in top_map.items():
            wave = 0.6 * math.sin(x * 0.55 + seed) + 0.6 * math.cos(y * 0.55 - seed)
            if tz >= top_z * 0.72 + wave - 0.35:
                tm = 0.30 + 0.60 * ((tz - top_z * 0.65) / max(1.0, top_z * 0.35))
                m.v[(x, y, tz)] = ramp_color(MOSS_RAMP, tm)
                if tz >= top_z - 1 and (x, y, tz - 1) in m.v and (x + y) % 2 == 0:
                    if any((x + dx, y + dy, tz) not in m.v for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                        m.v[(x, y, tz - 1)] = ramp_color(MOSS_RAMP, max(0.0, tm - 0.25))
    return recenter_ground(m)


def make_stump(name="stump", seed=41):
    """Пень с корневыми лапами и светлым годовым срезом сверху."""
    rng = random.Random(seed)
    m = Model(name, seed)
    h = 6
    r_base = 3.8
    r_top = 3.0
    for z in range(h):
        r = r_base - (r_base - r_top) * (z / max(1, h - 1))
        for x in range(-5, 6):
            for y in range(-5, 6):
                d = math.hypot(x, y)
                if d <= r:
                    if z == h - 1 and d <= r - 0.85:
                        # Светлая сердцевина с плавными годовыми кольцами
                        ring = 0.35 + 0.55 * (1.0 - d / max(1.0, r - 0.85))
                        if int(round(d)) % 2 == 1:
                            ring -= 0.18
                        m.v[(x, y, z)] = ramp_color(HEARTWOOD, ring)
                    else:
                        tb = 0.52 - 0.22 * (x / max(1.0, r)) - 0.22 * (y / max(1.0, r))
                        m.v[(x, y, z)] = ramp_color(BARK_OAK, tb)
    # 4 корневые лапы
    for k in range(4):
        ang = k * math.pi / 2.0 + rng.uniform(-0.22, 0.22)
        m.line((0, 0, 2), (math.cos(ang) * 5.2, math.sin(ang) * 5.2, 0), hx(BARK_OAK[2]), r=1.05)
    m.clear(-10, -10, -5, 10, 10, -1)
    # Немного мха у основания
    for (x, y, z) in list(m.v):
        if z <= 1 and x < 0 and (x, y, z + 1) not in m.v:
            m.v[(x, y, z)] = ramp_color(MOSS_RAMP, 0.45)
    return recenter_ground(m)


def make_log(name="log", seed=42):
    """Поваленное бревно длиной ~2.4 м со светлыми срезами и мхом сверху."""
    m = Model(name, seed)
    half_len = 12
    rad = 2.45
    for x in range(-half_len, half_len + 1):
        # Лёгкое сужение к одному концу
        r = rad - 0.25 * ((x + half_len) / (2.0 * half_len))
        for y in range(-4, 5):
            for z in range(0, 6):
                dy = y
                dz = z - 2.2
                d = math.hypot(dy, dz)
                if d <= r:
                    if abs(x) == half_len and d <= r - 0.7:
                        ring = 0.45 + 0.45 * (1.0 - d / max(1.0, r - 0.7))
                        m.v[(x, y, z)] = ramp_color(HEARTWOOD, ring)
                    else:
                        tb = 0.45 + 0.22 * (dz / max(1.0, r)) - 0.16 * (dy / max(1.0, r))
                        m.v[(x, y, z)] = ramp_color(BARK_OAK, tb)
    # Обломанные сучки
    m.line((-3, 1, 3), (-5, 3, 5), hx(BARK_OAK[3]), r=0.85)
    m.line((5, -1, 3), (7, -2, 4), hx(BARK_OAK[2]), r=0.7)
    # Органичное неровное пятно мха по верхней спинке и боку бревна
    for x in range(-9, 8):
        for y in range(-2, 3):
            for z in range(5, 2, -1):
                if (x, y, z) in m.v and (x, y, z + 1) not in m.v:
                    edge = 1.4 + 0.8 * math.sin(x * 0.65)
                    if abs(x + 1.5) <= 6.5 and abs(y - 0.3 * math.sin(x * 0.45)) <= edge:
                        m.v[(x, y, z)] = ramp_color(MOSS_RAMP, 0.58 if z >= 4 else 0.32)
                    break
    m.clear(-20, -10, -5, 20, 10, -1)
    return recenter_ground(m)


def build_w4_models():
    models = {}
    # Дубы (5–7 м, крона 3–5 сфер)
    models["oak_1"] = make_oak("oak_1", 101, 54, 4)
    models["oak_2"] = make_oak("oak_2", 102, 62, 5)
    models["oak_3"] = make_oak("oak_3", 103, 68, 5)
    # Берёзы (светлый ствол, лёгкая крона)
    models["birch_1"] = make_birch("birch_1", 201, 58)
    models["birch_2"] = make_birch("birch_2", 202, 65)
    # Ели (6–8 м, ярусы)
    models["pine_1"] = make_pine("pine_1", 301, 64)
    models["pine_2"] = make_pine("pine_2", 302, 76)
    # Кусты (0.6–1.2 м)
    models["bush_1"] = make_bush("bush_1", 401, 7)
    models["bush_2"] = make_bush("bush_2", 402, 9)
    models["bush_3"] = make_bush("bush_3", 403, 11)
    # Трава (0.3–0.6 м, 5–9 травинок)
    models["grass_1"] = make_grass("grass_1", 501, 4, 6)
    models["grass_2"] = make_grass("grass_2", 502, 5, 7)
    models["grass_3"] = make_grass("grass_3", 503, 6, 8)
    models["grass_4"] = make_grass("grass_4", 504, 5, 9)
    # Цветы (жёлтые, синие, белые, красные)
    models["flowers_1"] = make_flowers("flowers_1", 601, "yellow", 5)
    models["flowers_2"] = make_flowers("flowers_2", 602, "blue", 5)
    models["flowers_3"] = make_flowers("flowers_3", 603, "white", 4)
    models["flowers_4"] = make_flowers("flowers_4", 604, "red", 4)
    # Валуны (0.6–1.5 м, с мхом сверху)
    models["rock_1"] = make_rock("rock_1", 701, 4.5, 4.0, 6.5, moss=True)
    models["rock_2"] = make_rock("rock_2", 702, 6.5, 5.5, 10.0, moss=True)
    models["rock_3"] = make_rock("rock_3", 703, 9.0, 7.5, 14.0, moss=True)
    # Пень и бревно
    models["stump"] = make_stump("stump", 801)
    models["log"] = make_log("log", 802)
    return models


def load_hero_scene_obj(pos=(0.0, -2.5, 0.0), rot=0.0):
    hero_path = os.path.join(ROOT, "assets", "game", "hero.json")
    data = json.load(open(hero_path))
    vox = []
    for p in data["parts"]:
        vox.extend(p["voxels"])
    return {
        "name": "hero_scale",
        "scale": data["scale"],
        "pos": list(pos),
        "rot": rot,
        "center": True,
        "emit": 0.0,
        "voxels": vox,
    }


def make_meadow_pad(w=28, d=18):
    """Воксельная полянка Cube World для превью (без шума, чистый сочный луг)."""
    m = Model("meadow_pad", 1)
    for x in range(-w // 2, w // 2 + 1):
        for y in range(-d // 2, d // 2 + 1):
            # Мягкий градиент травы от края к центру
            dist = math.hypot(x / (w * 0.5), y / (d * 0.5))
            c = "#58be45" if dist < 0.65 else ("#4eb23e" if dist < 0.9 else "#45a438")
            m.v[(x, y, 0)] = hx(c)
            m.v[(x, y, -1)] = hx("#6e4c2e")
    return {
        "name": "meadow_pad",
        "scale": 1.0,
        "pos": [0.0, 1.5, -1.0],
        "rot": 0.0,
        "center": False,
        "emit": 0.0,
        "voxels": m.flat(),
    }


def obj_from_model(m, pos, rot=0.0):
    return {
        "name": m.name,
        "scale": SCALE,
        "pos": list(pos),
        "rot": rot,
        "center": False,
        "emit": 0.0,
        "voxels": m.flat(),
    }


def write_preview_w4(models, scene_path):
    objs = [make_meadow_pad(32, 20)]
    # Задний ряд — все деревья целиком в кадре (ели по краям, дубы и берёзы в центре)
    objs.append(obj_from_model(models["pine_1"], (-11.0, 4.0, 0.0), 20))
    objs.append(obj_from_model(models["oak_1"], (-6.8, 5.5, 0.0), 15))
    objs.append(obj_from_model(models["oak_2"], (-1.8, 6.2, 0.0), -25))
    objs.append(obj_from_model(models["oak_3"], (3.4, 6.2, 0.0), 40))
    objs.append(obj_from_model(models["birch_1"], (7.4, 5.0, 0.0), 10))
    objs.append(obj_from_model(models["birch_2"], (10.2, 3.2, 0.0), -30))
    objs.append(obj_from_model(models["pine_2"], (11.5, -0.5, 0.0), -15))

    # Средний ряд — валуны, пень, герой, бревно, кусты
    objs.append(obj_from_model(models["rock_3"], (-8.0, 0.2, 0.0), 18))
    objs.append(obj_from_model(models["rock_2"], (-5.3, -0.8, 0.0), -20))
    objs.append(obj_from_model(models["rock_1"], (-3.4, -1.6, 0.0), 35))
    objs.append(obj_from_model(models["stump"], (-1.8, -0.7, 0.0), 10))
    objs.append(obj_from_model(models["log"], (2.8, -0.2, 0.0), -18))
    objs.append(obj_from_model(models["bush_1"], (5.6, 0.1, 0.0), 0))
    objs.append(obj_from_model(models["bush_2"], (7.2, -0.7, 0.0), 40))
    objs.append(obj_from_model(models["bush_3"], (9.0, 0.5, 0.0), -25))

    # Герой для масштаба на передне-среднем плане
    objs.append(load_hero_scene_obj(pos=(0.0, -1.5, 0.0), rot=0.0))

    # Передний план — трава и цветы
    objs.append(obj_from_model(models["grass_1"], (-4.5, -3.5, 0.0), 10))
    objs.append(obj_from_model(models["grass_2"], (-3.2, -3.8, 0.0), -20))
    objs.append(obj_from_model(models["grass_3"], (-1.8, -3.6, 0.0), 35))
    objs.append(obj_from_model(models["grass_4"], (1.6, -3.6, 0.0), -15))
    objs.append(obj_from_model(models["flowers_1"], (-0.4, -4.0, 0.0), 0))
    objs.append(obj_from_model(models["flowers_2"], (1.0, -4.2, 0.0), 25))
    objs.append(obj_from_model(models["flowers_3"], (2.6, -3.9, 0.0), -20))
    objs.append(obj_from_model(models["flowers_4"], (4.2, -3.7, 0.0), 15))

    os.makedirs(os.path.dirname(scene_path), exist_ok=True)
    write_scene(
        scene_path,
        objs,
        bg="#74b6f0",
        ground=False,
        camera={"mode": "persp", "az": 4, "el": 22, "lens": 36, "target": [0.2, 1.5, 2.4], "dist": 28.5},
    )


def export_nature(models, out_path):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    payload = {"scale": SCALE, "models": {k: m.flat() for k, m in models.items()}}
    with open(out_path, "w") as f:
        json.dump(payload, f)


def print_summary(models):
    print(f"{'model':<14} {'height_m':>8} {'size_vox':>14} {'voxels':>8}")
    for k, m in models.items():
        (x0, y0, z0), (x1, y1, z1) = m.bounds()
        sx, sy, sz = x1 - x0 + 1, y1 - y0 + 1, z1 - z0 + 1
        print(f"{k:<14} {sz * SCALE:8.2f} {f'{sx}x{sy}x{sz}':>14} {len(m.v):8d}")


def main():
    models = build_w4_models()
    out_json = os.path.join(ROOT, "assets", "game", "nature.json")
    export_nature(models, out_json)
    scene_path = os.path.join(ROOT, "build", "render", "nature_v1.json")
    write_preview_w4(models, scene_path)
    print_summary(models)
    print(f"Wrote {out_json} and {scene_path}")


if __name__ == "__main__":
    main()
