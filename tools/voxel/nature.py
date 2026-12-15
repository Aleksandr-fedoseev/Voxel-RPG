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
SNOW_RAMP = ["#c8dff0", "#dcebf7", "#edf6fc", "#ffffff"]
DRY_BUSH_RAMP = ["#6b6e2c", "#838534", "#9c9b3d", "#b5b048", "#ccc358"]
DRY_GRASS_RAMP = ["#7c7432", "#988d3c", "#b5a748", "#d2c258", "#e8da6e"]
HAY_RAMP = ["#9c7628", "#b88f32", "#d4a93e", "#ecc24e", "#fad766"]
FERN_RAMP = ["#1e642b", "#2d7e34", "#3f993e", "#55b449", "#6ece56"]
CRYSTAL_RAMP = ["#2688d8", "#3ea8f2", "#68c8ff", "#9ce2ff", "#d8f5ff"]
DRIFTWOOD_RAMP = ["#7d776d", "#938d82", "#a8a297", "#bdb7ac"]
ALPINE_GRASS_RAMP = ["#2e6e58", "#3e876b", "#52a281", "#6bbd98"]
REED_STEM_RAMP = ["#2c6b2d", "#3e8636", "#53a140", "#6bbb4b"]
REED_HEAD_RAMP = ["#4a2b18", "#5f3920", "#75482a"]
LILY_RAMP = ["#267330", "#358d3b", "#47a847", "#5cc254"]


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


def draw_branch(m, p0, p1, pal, r=1.0, dark_fork=False):
    """Ступенчатая диагональная ветка (1–3 вокселя) без шума, с тёмным основанием в развилке."""
    steps = int(max(abs(p1[i] - p0[i]) for i in range(3)) * 2.2) + 1
    for s in range(steps + 1):
        u = s / max(1, steps)
        px = p0[0] + (p1[0] - p0[0]) * u
        py = p0[1] + (p1[1] - p0[1]) * u
        pz = p0[2] + (p1[2] - p0[2]) * u
        rad = max(0.55, r * (1.0 - 0.35 * u))
        c = hx(pal[0] if (dark_fork and u < 0.22) else pal[min(len(pal) - 1, 1 + int(u * (len(pal) - 2)))])
        if rad <= 0.75:
            m.v[(int(round(px)), int(round(py)), int(round(pz)))] = c
        else:
            lim = math.ceil(rad)
            ix, iy, iz = int(round(px)), int(round(py)), int(round(pz))
            for dx in range(-lim, lim + 1):
                for dy in range(-lim, lim + 1):
                    for dz in range(-lim, lim + 1):
                        if dx * dx + dy * dy + dz * dz <= rad * rad:
                            m.v[(ix + dx, iy + dy, iz + dz)] = c


def make_oak(name, seed, height_vox, n_blobs):
    rng = random.Random(seed)
    m = Model(name, seed)
    trunk_h = int(round(height_vox * 0.40))
    r_base = 4.4 if height_vox >= 60 else 3.8
    r_mid = r_base - 0.9

    # Коренастый мощный ствол с корнями и тенью под кроной
    for z in range(0, trunk_h + 6):
        r = r_base - (r_base - r_mid) * min(1.0, z / 8.0)
        if z >= trunk_h - 4:
            r += 0.45 * ((z - (trunk_h - 4)) / 6.0)
        for x in range(math.floor(-r - 1), math.ceil(r + 1) + 1):
            for y in range(math.floor(-r - 1), math.ceil(r + 1) + 1):
                if x * x + y * y <= r * r:
                    tb = 0.55 - 0.18 * (x / max(1.0, r)) - 0.18 * (y / max(1.0, r))
                    if z >= trunk_h - 3:
                        tb -= 0.22
                    m.v[(x, y, z)] = ramp_color(BARK_OAK, tb)

    # Корневые лапы на земле (z = 0..3)
    for k in range(5):
        ang = k * (math.tau / 5.0) + rng.uniform(-0.20, 0.20)
        rx, ry = math.cos(ang) * (r_base + 2.4), math.sin(ang) * (r_base + 2.4)
        m.line((0, 0, 3), (rx, ry, 0), hx(BARK_OAK[2]), r=1.4)
    m.clear(-20, -20, -5, 20, 20, -1)

    # Разводим 4–5 отдельных комков кроны с просветами, чтобы под ними и между ними читались ветки
    cz_main = trunk_h + (height_vox - trunk_h) * 0.50
    rz_main = (height_vox - trunk_h) * 0.30
    rx_main = rz_main * 1.38
    spheres = [(0.0, 0.0, cz_main + 2.0, rx_main * 0.86, rx_main * 0.86, rz_main * 0.88)]

    angles = [rng.uniform(0.0, math.tau) + i * (math.tau / (n_blobs - 1)) for i in range(n_blobs - 1)]
    branches = []
    for i, ang in enumerate(angles):
        dist = rx_main * rng.uniform(0.76, 0.94)
        bx = math.cos(ang) * dist
        by = math.sin(ang) * dist
        bz = cz_main + rng.uniform(-0.06, 0.22) * (height_vox - trunk_h)
        brx = rx_main * rng.uniform(0.64, 0.78)
        brz = rz_main * rng.uniform(0.68, 0.82)
        # Мощная видимая ветка от ствола НИЖЕ кроны (trunk_h - 6) в комок кроны
        z_fork = max(10, trunk_h - 6 + (i % 3) * 2)
        branches.append(((0, 0, z_fork), (bx * 0.88, by * 0.88, bz - brz * 0.25), 1.65))
        # Ответвление, слегка выступающее между пятнами листвы
        if i % 2 == 0:
            ang2 = ang + 0.42
            branches.append(((bx * 0.45, by * 0.45, (z_fork + bz) * 0.48),
                             (math.cos(ang2) * (dist + 3.5), math.sin(ang2) * (dist + 3.5), bz - brz * 0.65), 1.05))
        spheres.append((bx, by, bz, brx, brx, brz))

    # Верхняя макушечная сфера до нужной высоты дерева (5–7 м)
    top_rz = rz_main * 0.66
    top_cz = height_vox - top_rz
    spheres.append((rng.uniform(-1.5, 1.5), rng.uniform(-1.5, 1.5), top_cz, rx_main * 0.72, rx_main * 0.72, top_rz))

    # Сначала рисуем ветки, затем крону, и поверх прорисовываем видимые нижние развилки веток
    for p0, p1, br in branches:
        draw_branch(m, p0, p1, BARK_OAK, r=br)
    z_lo = min(cz - rz * 0.78 for _, _, cz, _, _, rz in spheres)
    add_foliage_spheres(m, spheres, OAK_RAMP, z_lo, height_vox)
    for p0, p1, br in branches:
        # Нижняя половина ветки (до входа в листву) всегда чётко видна
        pm = tuple(p0[k] + (p1[k] - p0[k]) * 0.62 for k in range(3))
        draw_branch(m, p0, pm, BARK_OAK, r=br)
    return recenter_ground(m)


def make_birch(name, seed, height_vox):
    rng = random.Random(seed)
    m = Model(name, seed)
    trunk_h = int(round(height_vox * 0.64))
    # Утолщённый ствол берёзы: внизу 5×5 (r=2.8), в середине 4×4 (r=2.1), к кроне 3×3 (r=1.55)
    r_base = 2.85

    for z in range(0, trunk_h + 6):
        u = z / max(1.0, trunk_h)
        if z < 4:
            r = r_base - 0.15 * z
        else:
            r = 2.25 - 0.70 * min(1.0, u)
        for x in range(math.floor(-r - 1), math.ceil(r + 1) + 1):
            for y in range(math.floor(-r - 1), math.ceil(r + 1) + 1):
                if x * x + y * y <= r * r:
                    if z <= 2:
                        m.v[(x, y, z)] = hx("#524d47" if z <= 1 else "#827d75")
                    else:
                        tb = 0.64 - 0.20 * (x / max(1.0, r)) - 0.20 * (y / max(1.0, r))
                        m.v[(x, y, z)] = ramp_color(BIRCH_BARK, tb)
        # Чёрные горизонтальные чечевички коры берёзы по всей окружности ствола
        if 4 <= z <= trunk_h - 1 and (z + seed) % 4 == 0:
            ang = ((z // 4) * 1.9 + seed) % math.tau
            for da in (-0.38, 0.0, 0.38):
                px = int(round(math.cos(ang + da) * r))
                py = int(round(math.sin(ang + da) * r))
                if (px, py, z) in m.v:
                    m.v[(px, py, z)] = hx(BIRCH_MARK)

    # 4 корневые лапы у основания берёзы
    for k in range(4):
        ang = k * (math.pi / 2.0) + rng.uniform(-0.25, 0.25)
        m.line((0, 0, 2), (math.cos(ang) * 4.0, math.sin(ang) * 4.0, 0), hx("#69645c"), r=1.0)
    m.clear(-15, -15, -4, 15, 15, -1)

    # 3–4 отдельных комка кроны с просветами + 4–5 видимых ступенчатых веток (часть торчит наружу!)
    crown_h = height_vox - trunk_h
    spheres = []
    branches = []
    n_puffs = 4
    base_ang = rng.uniform(0.0, math.tau)
    for i in range(n_puffs):
        ang = base_ang + i * (math.tau / n_puffs) + rng.uniform(-0.22, 0.22)
        z_fork = int(round(trunk_h * (0.48 + 0.14 * i)))
        cz = z_fork + rng.uniform(6.5, 9.5)
        dist = rng.uniform(6.0, 8.2) * (1.0 - 0.08 * i)
        bx, by = math.cos(ang) * dist, math.sin(ang) * dist
        rx = rng.uniform(6.8, 8.4)
        rz = rng.uniform(5.2, 6.4)
        # Видимая диагональная ветка 1–2 вокселя с тёмной развилкой, уходящая в комок кроны
        branches.append(((0, 0, z_fork), (bx * 0.92, by * 0.92, cz - 1.5), 1.15))
        # Короткая боковая веточка, торчащая наружу в просвете
        if i in (0, 2):
            ang2 = ang + 0.55
            branches.append(((bx * 0.40, by * 0.40, z_fork + 3.0),
                             (math.cos(ang2) * (dist * 0.95), math.sin(ang2) * (dist * 0.95), cz - 3.5), 0.72))
        spheres.append((bx, by, cz, rx, rx, rz))

    # Макушечный комок и ветка к нему
    top_rz = 6.2
    top_cz = height_vox - top_rz
    branches.append(((0, 0, trunk_h - 3), (0, 0, top_cz), 1.25))
    spheres.append((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), top_cz, 8.6, 8.6, top_rz))

    for p0, p1, br in branches:
        draw_branch(m, p0, p1, BIRCH_BARK, r=br, dark_fork=True)
    z_lo = min(cz - rz * 0.78 for _, _, cz, _, _, rz in spheres)
    add_foliage_spheres(m, spheres, BIRCH_RAMP, z_lo, height_vox)
    # Прорисовываем видимые участки веток в просветах и под комками листвы
    for p0, p1, br in branches:
        pm = tuple(p0[k] + (p1[k] - p0[k]) * 0.72 for k in range(3))
        draw_branch(m, p0, pm, BIRCH_BARK, r=br, dark_fork=True)
    return recenter_ground(m)


def make_pine(name, seed, height_vox):
    return make_pine_custom(name, seed, height_vox, n_tiers=5, snow=False, r_factor=0.20)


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
    "purple": ("#8f4ce8", "#b47aff", "#ffe14a"),
    "orange": ("#ea7828", "#ff9e4a", "#fff080"),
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


# ---------------------------------------------------------------- W6: биомные модели
def make_grass_tall(name, seed, max_h, n_blades, ramp=None):
    """Высокая трава 0.7–1.0 м с мягким дугообразным изгибом и светлыми кончиками."""
    rng = random.Random(seed)
    m = Model(name, seed)
    if ramp is None:
        ramp = ["#29782e", "#3b9438", "#52b243", "#70cf4e", "#94e85c"]
    used = set()
    for i in range(n_blades):
        ang = (i / n_blades) * math.tau + rng.uniform(-0.22, 0.22)
        rad = 0.0 if i == 0 else rng.uniform(1.5, 3.2)
        bx, by = int(round(math.cos(ang) * rad)), int(round(math.sin(ang) * rad))
        if (bx, by) in used:
            bx += 1 if bx >= 0 else -1
        used.add((bx, by))
        bh = max(5, max_h - (0 if i < 2 else rng.randint(0, 2)))
        dx = math.cos(ang)
        dy = math.sin(ang)
        for z in range(bh):
            u = z / max(1.0, bh - 1)
            bend = 0.0 if u < 0.45 else ((u - 0.45) / 0.55) * 2.1
            px = bx + int(round(dx * bend))
            py = by + int(round(dy * bend))
            m.v[(px, py, z)] = ramp_color(ramp, u)
    return recenter_ground(m)


def make_oak_big(name="oak_big", seed=110):
    """Одинокий огромный раскидистый луговой дуб (~8.4 м, 6 сфер кроны)."""
    rng = random.Random(seed)
    m = Model(name, seed)
    height_vox = 84
    trunk_h = 30
    r_base = 5.4
    r_mid = 4.0
    for z in range(0, trunk_h + 8):
        r = r_base - (r_base - r_mid) * min(1.0, z / 8.0)
        if z >= trunk_h - 5:
            r += 0.65 * ((z - (trunk_h - 5)) / 7.0)
        for x in range(math.floor(-r - 1), math.ceil(r + 1) + 1):
            for y in range(math.floor(-r - 1), math.ceil(r + 1) + 1):
                if x * x + y * y <= r * r:
                    tb = 0.55 - 0.18 * (x / max(1.0, r)) - 0.18 * (y / max(1.0, r))
                    if z >= trunk_h - 4:
                        tb -= 0.24
                    m.v[(x, y, z)] = ramp_color(BARK_OAK, tb)
    for k in range(6):
        ang = k * (math.tau / 6.0) + rng.uniform(-0.18, 0.18)
        m.line((0, 0, 4), (math.cos(ang) * (r_base + 3.4), math.sin(ang) * (r_base + 3.4), 0),
               hx(BARK_OAK[2]), r=1.6)
    m.clear(-25, -25, -5, 25, 25, -1)

    cz_main = trunk_h + (height_vox - trunk_h) * 0.46
    rz_main = (height_vox - trunk_h) * 0.28
    rx_main = rz_main * 1.45
    spheres = [(0.0, 0.0, cz_main + 2.0, rx_main * 0.85, rx_main * 0.85, rz_main * 0.85)]
    branches = []
    for i in range(5):
        ang = rng.uniform(0.0, math.tau) + i * (math.tau / 5.0)
        dist = rx_main * rng.uniform(0.75, 0.92)
        bx, by = math.cos(ang) * dist, math.sin(ang) * dist
        bz = cz_main + rng.uniform(-0.04, 0.20) * (height_vox - trunk_h)
        brx = rx_main * rng.uniform(0.62, 0.76)
        brz = rz_main * rng.uniform(0.66, 0.82)
        z_fork = trunk_h - 6 + (i % 3) * 2
        branches.append(((0, 0, z_fork), (bx * 0.88, by * 0.88, bz - brz * 0.25), 2.1))
        spheres.append((bx, by, bz, brx, brx, brz))
    top_rz = rz_main * 0.68
    spheres.append((0.0, 0.0, height_vox - top_rz, rx_main * 0.72, rx_main * 0.72, top_rz))
    for p0, p1, br in branches:
        draw_branch(m, p0, p1, BARK_OAK, r=br)
    z_lo = min(cz - rz * 0.78 for _, _, cz, _, _, rz in spheres)
    add_foliage_spheres(m, spheres, OAK_RAMP, z_lo, height_vox)
    for p0, p1, br in branches:
        pm = tuple(p0[k] + (p1[k] - p0[k]) * 0.65 for k in range(3))
        draw_branch(m, p0, pm, BARK_OAK, r=br)
    return recenter_ground(m)


def make_haystack(name="haystack", seed=610):
    """Округлый золотистый стог сена (~1.8 м) с перевязкой и торчащими пучками соломы."""
    rng = random.Random(seed)
    m = Model(name, seed)
    h = 18
    r_max = 10.5
    for z in range(h):
        u = z / max(1.0, h - 1)
        # Бочкообразный силуэт с куполообразным верхом
        if u < 0.25:
            r = r_max * (0.88 + 0.12 * (u / 0.25))
        else:
            r = r_max * math.sqrt(max(0.0, 1.0 - ((u - 0.25) / 0.78) ** 1.85))
        lim = math.ceil(r + 1)
        for x in range(-lim, lim + 1):
            for y in range(-lim, lim + 1):
                d = math.hypot(x, y)
                ang = math.atan2(y, x)
                wobble = 0.55 * math.sin(ang * 5.0 + z * 0.35)
                if d <= r + wobble:
                    t = 0.18 + 0.72 * u - 0.12 * ((x + y) / max(2.0, 2.0 * r_max))
                    m.v[(x, y, z)] = ramp_color(HAY_RAMP, t)
    # Верёвочный пояс у основания и несколько торчащих соломинок
    for ang_i in range(24):
        ang = (ang_i / 24.0) * math.tau
        px, py = int(round(math.cos(ang) * (r_max - 0.4))), int(round(math.sin(ang) * (r_max - 0.4)))
        if (px, py, 5) in m.v:
            m.v[(px, py, 5)] = hx("#6e4c23")
    for _ in range(8):
        ang = rng.uniform(0.0, math.tau)
        z0 = rng.randint(1, 3)
        rx, ry = int(round(math.cos(ang) * (r_max + 0.8))), int(round(math.sin(ang) * (r_max + 0.8)))
        m.v[(rx, ry, z0)] = hx(HAY_RAMP[3])
    return recenter_ground(m)


def make_fern(name, seed, n_fronds, span):
    """Лесной папоротник с дугообразными резными листьями-вайями (0.5–0.8 м)."""
    rng = random.Random(seed)
    m = Model(name, seed)
    base_ang = rng.uniform(0.0, math.tau)
    for i in range(n_fronds):
        ang = base_ang + i * (math.tau / n_fronds) + rng.uniform(-0.18, 0.18)
        ca, sa = math.cos(ang), math.sin(ang)
        pa, qa = -sa, ca
        length = span + rng.uniform(-0.8, 0.8)
        peak_z = max(3.5, length * 0.62)
        steps = int(round(length * 2.2))
        for s in range(steps + 1):
            u = s / max(1, steps)
            r = u * length
            z = int(round(math.sin(u * math.pi * 0.85) * peak_z))
            cx, cy = int(round(ca * r)), int(round(sa * r))
            c = ramp_color(FERN_RAMP, 0.15 + 0.85 * u)
            m.v[(cx, cy, max(0, z))] = c
            # Боковые зубцы вайи в средней части листа
            if 0.25 <= u <= 0.78 and s % 2 == 0:
                for side in (-1, 1):
                    lx = int(round(ca * r + pa * side * 1.1))
                    ly = int(round(sa * r + qa * side * 1.1))
                    m.v[(lx, ly, max(0, z))] = ramp_color(FERN_RAMP, 0.25 + 0.70 * u)
    return recenter_ground(m)


def make_mushroom(name, seed, red=False, count=2):
    """Лесные грибы: боровики (коричневая шляпка) или мухоморы (красная с белыми крапинками)."""
    rng = random.Random(seed)
    m = Model(name, seed)
    STEM = ["#c8bca8", "#ddd2be", "#efe6d5"]
    CAP_BROWN = ["#6e4223", "#85522c", "#9c6337", "#b37644"]
    CAP_RED = ["#a81f24", "#c92a2e", "#e63c3e", "#ff5959"]
    cap_ramp = CAP_RED if red else CAP_BROWN

    offsets = [(0, 0, 1.0)]
    if count >= 2:
        offsets.append((3, -2, 0.72))
    if count >= 3:
        offsets.append((-3, 2, 0.62))

    for ox, oy, sc in offsets:
        sh = max(2, int(round(4 * sc)))
        r_cap = max(1.6, 2.8 * sc)
        # Ножка
        for z in range(sh):
            m.v[(ox, oy, z)] = ramp_color(STEM, z / max(1, sh - 1))
            if sc > 0.85 and z <= 1:
                m.v[(ox + 1, oy, z)] = hx(STEM[0])
        # Куполообразная шляпка
        cz = sh
        cap_h = max(2, int(round(2.5 * sc)))
        for dz in range(cap_h):
            rr = r_cap * (1.0 - 0.45 * (dz / max(1, cap_h - 1)))
            lim = math.ceil(rr)
            for dx in range(-lim, lim + 1):
                for dy in range(-lim, lim + 1):
                    if dx * dx + dy * dy <= rr * rr:
                        t = 0.25 + 0.70 * (dz / max(1, cap_h - 1))
                        m.v[(ox + dx, oy + dy, cz + dz)] = ramp_color(cap_ramp, t)
        # Белые крапинки на мухоморе
        if red:
            spots = [(1, 0, 0), (-1, 1, 0), (0, -1, 1), (0, 0, cap_h - 1)]
            for dx, dy, dz in spots:
                k = (ox + dx, oy + dy, cz + dz)
                if k in m.v and (ox + dx, oy + dy, cz + dz + 1) not in m.v:
                    m.v[k] = hx("#f7f4ec")
    return recenter_ground(m)


def make_log_moss(name="log_moss", seed=811):
    """Старое мшистое лесное бревно с плотной шапкой мха и парой грибочков сбоку."""
    m = make_log(name, seed)
    # Густой мох по всему верху и свисающий по бокам
    top_map = {}
    for (x, y, z) in m.v:
        if z > top_map.get((x, y), -1):
            top_map[(x, y)] = z
    for (x, y), tz in top_map.items():
        if tz >= 3 and abs(x) <= 10:
            m.v[(x, y, tz)] = ramp_color(MOSS_RAMP, 0.55 if tz >= 4 else 0.30)
            if abs(x) <= 8 and (x + y) % 2 == 0:
                m.v[(x, y, tz + 1)] = ramp_color(MOSS_RAMP, 0.80)
    # Пара маленьких лесных грибочков у основания бревна
    for gx, gy in ((-4, -3), (-2, -3), (5, 3)):
        m.v[(gx, gy, 0)] = hx("#ddd2be")
        m.v[(gx, gy, 1)] = hx("#ddd2be")
        m.v[(gx, gy, 2)] = hx("#c92a2e")
        m.v[(gx + 1, gy, 2)] = hx("#e63c3e")
    return recenter_ground(m)


def make_stump_moss(name="stump_moss", seed=812):
    """Старый лесной пень с густым мхом и грибами."""
    m = make_stump(name, seed)
    top_map = {}
    for (x, y, z) in m.v:
        if z > top_map.get((x, y), -1):
            top_map[(x, y)] = z
    for (x, y), tz in top_map.items():
        if x <= 1 or tz <= 2:
            m.v[(x, y, tz)] = ramp_color(MOSS_RAMP, 0.65 if tz >= 4 else 0.35)
            if tz >= 5 and x <= 0 and (x + y) % 2 == 0:
                m.v[(x, y, tz + 1)] = ramp_color(MOSS_RAMP, 0.85)
    # Грибок сбоку пня
    m.v[(4, -2, 0)] = hx("#ddd2be")
    m.v[(4, -2, 1)] = hx("#ddd2be")
    m.v[(4, -2, 2)] = hx("#b37644")
    m.v[(5, -2, 2)] = hx("#9c6337")
    return recenter_ground(m)


def make_bush_berry(name="bush_berry", seed=410):
    """Лесной куст с яркими красными ягодами."""
    rng = random.Random(seed)
    m = make_bush(name, seed, 10)
    # Находим внешние верхне-боковые воксели и ставим на них редкие яркие ягоды
    surface = [
        (x, y, z) for (x, y, z) in m.v
        if z >= 3 and any((x + dx, y + dy, z + dz) not in m.v
                          for dx, dy, dz in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1)))
    ]
    rng.shuffle(surface)
    placed = []
    for p in surface:
        if len(placed) >= 18:
            break
        if all(abs(p[0] - q[0]) + abs(p[1] - q[1]) + abs(p[2] - q[2]) >= 4 for q in placed):
            m.v[p] = hx("#e52e3b" if len(placed) % 2 == 0 else "#ff4d5a")
            placed.append(p)
    return recenter_ground(m)


def make_pine_custom(name, seed, height_vox, n_tiers=5, snow=False, r_factor=0.20):
    """Ель с утолщённым стволом, видимыми нижними сучьями и опциональным снегом."""
    rng = random.Random(seed)
    m = Model(name, seed)
    trunk_top = int(round(height_vox * 0.80))
    r_tr_base = 3.8 if height_vox >= 95 else 3.0
    for z in range(0, trunk_top):
        r = r_tr_base if z < 5 else (r_tr_base - 0.55 if z < 20 else 1.85)
        lim = math.ceil(r + 1)
        for x in range(-lim, lim + 1):
            for y in range(-lim, lim + 1):
                if x * x + y * y <= r * r:
                    tb = 0.5 - 0.2 * (x / max(1.0, r)) - 0.2 * (y / max(1.0, r))
                    m.v[(x, y, z)] = ramp_color(BARK_PINE, tb)

    z_start = int(round(height_vox * 0.20))
    # 4 видимых сухих нижних сучка под первым ярусом хвои
    for k in range(4):
        ang = k * (math.pi / 2.0) + rng.uniform(-0.35, 0.35)
        zs = max(5, z_start - 5 + (k % 3) * 2)
        blen = r_tr_base + rng.uniform(3.2, 4.8)
        draw_branch(m, (0, 0, zs), (math.cos(ang) * blen, math.sin(ang) * blen, zs + 1.5), BARK_PINE, r=0.95)
    span = height_vox - z_start
    phase0 = rng.uniform(0.0, math.tau)
    foliage_cells = set()
    for ti in range(n_tiers):
        zb = z_start + int(round(span * (ti / n_tiers) * 0.82))
        zt = z_start + int(round(span * ((ti + 1.45) / (n_tiers + 0.45))))
        if ti == n_tiers - 1:
            zt = height_vox - 1
        h_tier = max(4, zt - zb)
        r_max = (height_vox * r_factor) * (1.0 - 0.70 * (ti / n_tiers)) + 2.2
        lobes = 6 if (height_vox >= 95 and ti < 4) else (5 if ti < 3 else 4)
        ph = phase0 + ti * 0.65
        for z in range(zb, zt + 1):
            u = (z - zb) / max(1.0, h_tier)
            r_ring = r_max * (1.0 - 0.86 * (u ** 0.92))
            lim = math.ceil(r_ring + 2)
            for x in range(-lim, lim + 1):
                for y in range(-lim, lim + 1):
                    d = math.hypot(x, y)
                    ang = math.atan2(y, x)
                    lobe = 1.0 + 0.11 * (1.0 - u) * math.cos(lobes * ang + ph)
                    if d <= r_ring * lobe:
                        tl = 0.18 + 0.52 * u + 0.30 * (z / height_vox) - 0.06 * ((x + y) / max(2.0, 2.0 * r_max))
                        m.v[(x, y, z)] = ramp_color(PINE_RAMP, tl)
                        foliage_cells.add((x, y, z))
    m.v[(0, 0, height_vox - 1)] = hx(PINE_RAMP[-1])

    if snow:
        # Снег лежит шапками на верхних частях ярусов, оставляя тёмно-зелёную хвою снизу
        for (x, y, z) in list(foliage_cells):
            if (x, y, z + 1) not in m.v and (x, y, z + 2) not in m.v:
                if z >= z_start + 5 and ((x + y) % 5 != 0 or z > height_vox * 0.72):
                    ts = 0.40 + 0.60 * (z / max(1.0, height_vox))
                    m.v[(x, y, z)] = ramp_color(SNOW_RAMP, ts)
    return recenter_ground(m)


def make_bush_dry(name, seed, height_vox):
    """Сухой оливково-охристый куст для холмов."""
    rng = random.Random(seed)
    m = Model(name, seed)
    rz = height_vox * 0.52
    rx = height_vox * 0.74
    spheres = [(0.0, 0.0, rz * 0.88, rx * 0.90, rx * 0.90, rz * 1.0)]
    for i in range(3):
        ang = rng.uniform(0.0, math.tau) + i * (math.tau / 3.0)
        d = rx * 0.58
        spheres.append((math.cos(ang) * d, math.sin(ang) * d, rz * rng.uniform(0.50, 0.75),
                        rx * rng.uniform(0.60, 0.74), rx * rng.uniform(0.60, 0.74), rz * rng.uniform(0.58, 0.76)))
    add_foliage_spheres(m, spheres, DRY_BUSH_RAMP, 0.0, height_vox)
    m.clear(-25, -25, -10, 25, 25, -1)
    return recenter_ground(m)


def make_rock_flat(name, seed, rx, ry, rz):
    """Плоская каменная плита/уступ для холмов (0.4–0.7 м высотой, широкая)."""
    rng = random.Random(seed)
    m = Model(name, seed)
    blobs = [
        (0.0, 0.0, rz * 0.35, rx, ry, rz * 0.65),
        (rx * 0.45, ry * 0.20, rz * 0.25, rx * 0.68, ry * 0.72, rz * 0.50),
        (-rx * 0.38, -ry * 0.25, rz * 0.40, rx * 0.62, ry * 0.65, rz * 0.58),
    ]
    x_lo = min(math.floor(cx - a) for cx, _, _, a, _, _ in blobs)
    x_hi = max(math.ceil(cx + a) for cx, _, _, a, _, _ in blobs)
    y_lo = min(math.floor(cy - b) for _, cy, _, _, b, _ in blobs)
    y_hi = max(math.ceil(cy + b) for _, cy, _, _, b, _ in blobs)
    z_hi = int(round(rz))
    for x in range(x_lo, x_hi + 1):
        for y in range(y_lo, y_hi + 1):
            for z in range(0, z_hi + 1):
                val = 0.0
                for cx, cy, cz, a, b, c in blobs:
                    d2 = ((x - cx) / a) ** 2 + ((y - cy) / b) ** 2 + ((z - cz) / c) ** 2
                    if d2 < 1.25:
                        val += max(0.0, 1.0 - d2) ** 1.2
                if val >= 0.24:
                    t = 0.22 + 0.65 * (z / max(1.0, z_hi)) - 0.12 * (x / max(1.0, rx))
                    m.v[(x, y, z)] = ramp_color(STONE_RAMP, t)
    return recenter_ground(m)


def make_boulder_snow(name, seed, rx, ry, rz):
    """Горный валун со снежной шапкой сверху."""
    m = make_rock(name, seed, rx, ry, rz, moss=False)
    top_z = max(z for (_, _, z) in m.v)
    top_map = {}
    for (x, y, z) in m.v:
        if z > top_map.get((x, y), -1):
            top_map[(x, y)] = z
    for (x, y), tz in top_map.items():
        wave = 0.55 * math.sin(x * 0.5 + seed) + 0.55 * math.cos(y * 0.5 - seed)
        if tz >= top_z * 0.64 + wave - 0.3:
            ts = 0.35 + 0.65 * ((tz - top_z * 0.55) / max(1.0, top_z * 0.45))
            m.v[(x, y, tz)] = ramp_color(SNOW_RAMP, ts)
            if tz >= top_z - 1:
                m.v[(x, y, tz + 1)] = ramp_color(SNOW_RAMP, min(1.0, ts + 0.15))
    return recenter_ground(m)


def make_crystal(name, seed, n_spikes, max_h):
    """Пучок ярких голубых кристаллов, растущих из серой скальной основы."""
    rng = random.Random(seed)
    m = make_rock(name, seed, 5.2, 4.8, 5.2, moss=False)
    # Главный кристалл + боковые отростки под углом
    spikes = [(0.0, 0.0, 0.12, -0.08, max_h, 2.0)]
    for i in range(n_spikes - 1):
        ang = (i / max(1, n_spikes - 1)) * math.tau + rng.uniform(-0.3, 0.3)
        ox, oy = math.cos(ang) * 2.2, math.sin(ang) * 2.2
        tx, ty = math.cos(ang) * 0.42, math.sin(ang) * 0.42
        sh = int(round(max_h * rng.uniform(0.55, 0.80)))
        sr = rng.uniform(1.3, 1.7)
        spikes.append((ox, oy, tx, ty, sh, sr))

    for ox, oy, tx, ty, sh, sr in spikes:
        for z in range(2, sh + 1):
            u = (z - 2) / max(1.0, sh - 2)
            # Гранёная призма с острой пирамидкой на кончике
            r = sr if u < 0.72 else sr * (1.0 - (u - 0.72) / 0.28)
            cx = ox + tx * (z - 2)
            cy = oy + ty * (z - 2)
            lim = math.ceil(r + 1)
            for dx in range(-lim, lim + 1):
                for dy in range(-lim, lim + 1):
                    # Ромбическое/восьмигранное сечение кристалла
                    if abs(dx) + abs(dy) <= r * 1.35 and max(abs(dx), abs(dy)) <= r + 0.15:
                        tc = 0.18 + 0.82 * u - 0.10 * (dx / max(1.0, sr))
                        m.v[(int(round(cx + dx)), int(round(cy + dy)), z)] = ramp_color(CRYSTAL_RAMP, tc)
    return recenter_ground(m)


def make_grass_alpine(name, seed, max_h, n_blades):
    """Низкая сизо-зелёная альпийская трава с парой мелких голубых/белых горных цветков."""
    m = make_grass_tall(name, seed, max_h, n_blades, ramp=ALPINE_GRASS_RAMP)
    # 2–3 ярких горных цветочка на кончиках
    rng = random.Random(seed + 7)
    tips = sorted(m.v.keys(), key=lambda p: -p[2])
    used = []
    for x, y, z in tips:
        if len(used) >= 3:
            break
        if all(abs(x - ux) + abs(y - uy) >= 3 for ux, uy in used):
            m.v[(x, y, z + 1)] = hx("#8ee0ff" if len(used) % 2 == 0 else "#f2f8ff")
            used.append((x, y))
    return recenter_ground(m)


def make_reeds(name, seed, max_h, n_stems):
    """Прибрежный камыш 1.0–1.5 м: длинные зелёные стебли с коричневыми початками."""
    rng = random.Random(seed)
    m = Model(name, seed)
    used = set()
    for i in range(n_stems):
        ang = (i / n_stems) * math.tau + rng.uniform(-0.25, 0.25)
        rad = 0.0 if i == 0 else rng.uniform(1.4, 3.0)
        bx, by = int(round(math.cos(ang) * rad)), int(round(math.sin(ang) * rad))
        if (bx, by) in used:
            bx += 1 if bx >= 0 else -1
        used.add((bx, by))
        sh = max(8, max_h - rng.randint(0, 3))
        has_head = (i % 2 == 0)
        for z in range(sh):
            u = z / max(1.0, sh - 1)
            if has_head and sh - 5 <= z <= sh - 2:
                m.v[(bx, by, z)] = ramp_color(REED_HEAD_RAMP, (z - (sh - 5)) / 3.0)
                # Чуть утолщаем початок на 1 воксель в средней части
                if z == sh - 3:
                    m.v[(bx + (1 if bx >= 0 else -1), by, z)] = hx(REED_HEAD_RAMP[1])
            else:
                m.v[(bx, by, z)] = ramp_color(REED_STEM_RAMP, u)
        # Листик камыша, отходящий в сторону
        lx, ly = int(round(math.cos(ang))), int(round(math.sin(ang)))
        if lx or ly:
            for k in range(1, 3):
                m.v[(bx + lx * k, by + ly * k, 2 + k)] = hx(REED_STEM_RAMP[2])
    return recenter_ground(m)


def make_lily(name, seed, with_flower=False):
    """Плоская кувшинка (1–2 вокселя высотой), лежит прямо на воде."""
    rng = random.Random(seed)
    m = Model(name, seed)
    r = 4.2 if with_flower else 3.8
    notch_ang = rng.uniform(0.0, math.tau)
    for x in range(-5, 6):
        for y in range(-5, 6):
            d = math.hypot(x, y)
            if d <= r:
                ang = math.atan2(y, x)
                da = abs((ang - notch_ang + math.pi) % math.tau - math.pi)
                if d > 1.2 and da < 0.36:
                    continue  # Характерный V-образный вырез листа кувшинки
                t = 0.25 + 0.70 * (1.0 - d / r)
                m.v[(x, y, 0)] = ramp_color(LILY_RAMP, t)
    if with_flower:
        # Нежный бело-розовый цветок лотоса/кувшинки в центре листа
        m.v[(0, 0, 1)] = hx("#ffe252")
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            m.v[(dx, dy, 1)] = hx("#ffd6e6")
        for dx, dy in ((1, 1), (-1, -1), (1, -1), (-1, 1)):
            m.v[(dx, dy, 1)] = hx("#fff4f8")
        m.v[(0, 0, 2)] = hx("#fff6a8")
    return recenter_ground(m)


def make_driftwood(name="driftwood", seed=820):
    """Выбеленная солнцем и водой прибрежная коряга-плавник (~2.2 м)."""
    m = Model(name, seed)
    # Изогнутый главный ствол
    pts = [(-10, -1, 1), (-4, 0, 2), (2, 1, 2), (9, 0, 1)]
    for a, b in zip(pts, pts[1:]):
        m.line(a, b, lambda x, y, z: ramp_color(DRIFTWOOD_RAMP, 0.25 + 0.55 * (z / 4.0)), r=1.45)
    # Пара сухих обломанных корней/сучьев
    m.line((-4, 0, 2), (-8, 3, 4), lambda x, y, z: ramp_color(DRIFTWOOD_RAMP, 0.45 + 0.40 * (z / 5.0)), r=0.9)
    m.line((3, 1, 2), (7, -3, 3), lambda x, y, z: ramp_color(DRIFTWOOD_RAMP, 0.40 + 0.40 * (z / 5.0)), r=0.85)
    m.clear(-15, -10, -5, 15, 10, -1)
    return recenter_ground(m)


def make_shell_rock(name="shell_rock", seed=821):
    """Прибрежный камень с кремовыми и розоватыми ракушками."""
    m = make_rock(name, seed, 6.0, 5.2, 7.5, moss=False)
    # Затемняем основание (мокрая ватерлиния)
    for (x, y, z) in list(m.v):
        if z <= 1:
            m.v[(x, y, z)] = hx("#434952")
    # Находим боковые/верхние точки и лепим 6 заметных ракушек (2–3 вокселя каждая)
    shells = [
        (3, -3, 3, "#f5ecd8", "#e0c8a8"),
        (-4, -2, 2, "#f7d4d8", "#e3a6b0"),
        (1, 3, 4, "#f5ecd8", "#d8bfa0"),
        (-2, -3, 5, "#fff7e8", "#e8cfa8"),
        (4, 1, 2, "#f0d8c8", "#d4b098"),
    ]
    for sx, sy, sz, c1, c2 in shells:
        # Ищем ближайший к (sx, sy, sz) свободный внешний сосед
        if (sx, sy, sz) in m.v:
            m.v[(sx, sy, sz)] = hx(c1)
            for dx, dy in ((1, 0), (0, 1)):
                if (sx + dx, sy + dy, sz) in m.v:
                    m.v[(sx + dx, sy + dy, sz)] = hx(c2)
        else:
            m.v[(sx, sy, sz)] = hx(c1)
    return recenter_ground(m)


def build_all_models():
    """Возвращает (models_dict, biome_map) для W4 + W6."""
    models = {}
    biomes = {}

    def add(name, model, biome):
        models[name] = model
        biomes[name] = biome

    # --- W4 базовые модели ---
    add("oak_1", make_oak("oak_1", 101, 54, 4), "луг / лес")
    add("oak_2", make_oak("oak_2", 102, 62, 5), "луг / лес")
    add("oak_3", make_oak("oak_3", 103, 68, 5), "луг / лес")
    add("birch_1", make_birch("birch_1", 201, 58), "холмы")
    add("birch_2", make_birch("birch_2", 202, 65), "холмы")
    add("pine_1", make_pine("pine_1", 301, 64), "лес")
    add("pine_2", make_pine("pine_2", 302, 76), "лес")
    add("bush_1", make_bush("bush_1", 401, 7), "луг / лес")
    add("bush_2", make_bush("bush_2", 402, 9), "луг / лес")
    add("bush_3", make_bush("bush_3", 403, 11), "луг / лес")
    add("grass_1", make_grass("grass_1", 501, 4, 6), "луг")
    add("grass_2", make_grass("grass_2", 502, 5, 7), "луг")
    add("grass_3", make_grass("grass_3", 503, 6, 8), "луг")
    add("grass_4", make_grass("grass_4", 504, 5, 9), "луг")
    add("flowers_1", make_flowers("flowers_1", 601, "yellow", 5), "луг")
    add("flowers_2", make_flowers("flowers_2", 602, "blue", 5), "луг")
    add("flowers_3", make_flowers("flowers_3", 603, "white", 4), "луг")
    add("flowers_4", make_flowers("flowers_4", 604, "red", 4), "луг")
    add("rock_1", make_rock("rock_1", 701, 4.5, 4.0, 6.5, moss=True), "луг / лес")
    add("rock_2", make_rock("rock_2", 702, 6.5, 5.5, 10.0, moss=True), "луг / лес")
    add("rock_3", make_rock("rock_3", 703, 9.0, 7.5, 14.0, moss=True), "луг / лес")
    add("stump", make_stump("stump", 801), "лес / луг")
    add("log", make_log("log", 802), "лес / луг")

    # --- W6: луг ---
    add("flowers_5", make_flowers("flowers_5", 605, "purple", 6), "луг")
    add("flowers_6", make_flowers("flowers_6", 606, "orange", 5), "луг")
    add("grass_tall_1", make_grass_tall("grass_tall_1", 511, 7, 7), "луг")
    add("grass_tall_2", make_grass_tall("grass_tall_2", 512, 9, 8), "луг")
    add("grass_tall_3", make_grass_tall("grass_tall_3", 513, 10, 9), "луг")
    add("oak_big", make_oak_big("oak_big", 110), "луг")
    add("haystack", make_haystack("haystack", 610), "луг")

    # --- W6: лес ---
    add("fern_1", make_fern("fern_1", 521, 5, 4.5), "лес")
    add("fern_2", make_fern("fern_2", 522, 6, 5.8), "лес")
    add("fern_3", make_fern("fern_3", 523, 7, 6.6), "лес")
    add("mushroom_1", make_mushroom("mushroom_1", 531, red=False, count=2), "лес")
    add("mushroom_2", make_mushroom("mushroom_2", 532, red=False, count=3), "лес")
    add("mushroom_3", make_mushroom("mushroom_3", 533, red=True, count=2), "лес")
    add("mushroom_4", make_mushroom("mushroom_4", 534, red=True, count=3), "лес")
    add("log_moss", make_log_moss("log_moss", 811), "лес")
    add("stump_moss", make_stump_moss("stump_moss", 812), "лес")
    add("bush_berry", make_bush_berry("bush_berry", 410), "лес")
    add("pine_old", make_pine_custom("pine_old", 310, 108, n_tiers=7, snow=False, r_factor=0.16), "лес")

    # --- W6: холмы ---
    add("birch_3", make_birch("birch_3", 203, 52), "холмы")
    add("bush_dry_1", make_bush_dry("bush_dry_1", 421, 8), "холмы")
    add("bush_dry_2", make_bush_dry("bush_dry_2", 422, 11), "холмы")
    add("rock_flat_1", make_rock_flat("rock_flat_1", 721, 7.5, 6.0, 4.5), "холмы")
    add("rock_flat_2", make_rock_flat("rock_flat_2", 722, 10.5, 8.2, 6.5), "холмы")
    add("grass_dry_1", make_grass_tall("grass_dry_1", 541, 6, 7, ramp=DRY_GRASS_RAMP), "холмы")
    add("grass_dry_2", make_grass_tall("grass_dry_2", 542, 8, 8, ramp=DRY_GRASS_RAMP), "холмы")

    # --- W6: горы ---
    add("pine_snow_1", make_pine_custom("pine_snow_1", 321, 66, n_tiers=5, snow=True), "горы")
    add("pine_snow_2", make_pine_custom("pine_snow_2", 322, 80, n_tiers=6, snow=True), "горы")
    add("boulder_snow_1", make_boulder_snow("boulder_snow_1", 731, 6.5, 5.5, 9.5), "горы")
    add("boulder_snow_2", make_boulder_snow("boulder_snow_2", 732, 9.0, 7.5, 13.5), "горы")
    add("crystal_1", make_crystal("crystal_1", 741, 4, 12), "горы")
    add("crystal_2", make_crystal("crystal_2", 742, 5, 16), "горы")
    add("grass_alpine_1", make_grass_alpine("grass_alpine_1", 551, 5, 7), "горы")
    add("grass_alpine_2", make_grass_alpine("grass_alpine_2", 552, 6, 8), "горы")

    # --- W6: берег/вода ---
    add("reeds_1", make_reeds("reeds_1", 561, 11, 6), "берег/вода")
    add("reeds_2", make_reeds("reeds_2", 562, 13, 7), "берег/вода")
    add("reeds_3", make_reeds("reeds_3", 563, 15, 8), "берег/вода")
    add("lily_1", make_lily("lily_1", 571, with_flower=False), "берег/вода")
    add("lily_2", make_lily("lily_2", 572, with_flower=True), "берег/вода")
    add("driftwood", make_driftwood("driftwood", 820), "берег/вода")
    add("shell_rock", make_shell_rock("shell_rock", 821), "берег/вода")

    return models, biomes


def make_biome_strips():
    """5 полос-полянок для превью биомов: луг, лес, холмы, горы, берег/вода."""
    m = Model("biome_strips", 2)
    # 5 полос вдоль X: каждая шириной 8 м (x: -20..+20), глубиной 14 м (y: -6..+8)
    strip_colors = [
        ("#58be45", "#4fb13e"),  # луг
        ("#357c32", "#2d6d2b"),  # лес
        ("#8ca844", "#7e993b"),  # холмы
        ("#9aa4ae", "#dce8f2"),  # горы (скала + снег)
        ("#dfc488", "#3a98d4"),  # берег (песок + вода в передней части)
    ]
    for si, (c_main, c_alt) in enumerate(strip_colors):
        x0 = -20 + si * 8
        for x in range(x0, x0 + 8):
            for y in range(-6, 9):
                if si == 4:
                    c = c_alt if y <= -1 else c_main
                elif si == 3:
                    c = c_alt if (y >= 2 or (x + y) % 3 == 0) else c_main
                else:
                    c = c_main if (x + y) % 2 == 0 else c_alt
                m.v[(x, y, 0)] = hx(c)
                m.v[(x, y, -1)] = hx("#634932")
    return {
        "name": "biome_strips",
        "scale": 1.0,
        "pos": [0.0, 0.0, -1.0],
        "rot": 0.0,
        "center": False,
        "emit": 0.0,
        "voxels": m.flat(),
    }


def write_preview_biomes(models, scene_path):
    """Превью 5 полос-биомов с героем для масштаба."""
    objs = [make_biome_strips()]

    # Полоса 0: ЛУГ (x in -20..-12, центр -16)
    objs.append(obj_from_model(models["oak_big"], (-16.0, 4.5, 0.0), 15))
    objs.append(obj_from_model(models["haystack"], (-17.5, -0.5, 0.0), 0))
    objs.append(obj_from_model(models["grass_tall_1"], (-14.5, -1.5, 0.0), 10))
    objs.append(obj_from_model(models["grass_tall_2"], (-13.5, -2.5, 0.0), -20))
    objs.append(obj_from_model(models["grass_tall_3"], (-15.5, -3.5, 0.0), 25))
    objs.append(obj_from_model(models["flowers_1"], (-18.0, -3.6, 0.0), 0))
    objs.append(obj_from_model(models["flowers_5"], (-16.8, -4.4, 0.0), 20))
    objs.append(obj_from_model(models["flowers_6"], (-14.2, -4.4, 0.0), -15))

    # Полоса 1: ЛЕС (x in -12..-4, центр -8)
    objs.append(obj_from_model(models["pine_old"], (-8.2, 4.8, 0.0), 10))
    objs.append(obj_from_model(models["bush_berry"], (-10.2, 0.2, 0.0), 20))
    objs.append(obj_from_model(models["stump_moss"], (-6.0, 0.2, 0.0), -15))
    objs.append(obj_from_model(models["log_moss"], (-8.0, -1.8, 0.0), 12))
    objs.append(obj_from_model(models["fern_1"], (-10.5, -3.2, 0.0), 0))
    objs.append(obj_from_model(models["fern_2"], (-8.5, -3.8, 0.0), 30))
    objs.append(obj_from_model(models["fern_3"], (-6.2, -3.4, 0.0), -25))
    objs.append(obj_from_model(models["mushroom_1"], (-10.2, -4.8, 0.0), 0))
    objs.append(obj_from_model(models["mushroom_2"], (-8.8, -4.9, 0.0), 15))
    objs.append(obj_from_model(models["mushroom_3"], (-7.2, -4.8, 0.0), -10))
    objs.append(obj_from_model(models["mushroom_4"], (-5.6, -4.8, 0.0), 20))

    # Полоса 2: ХОЛМЫ (x in -4..+4, центр 0) + герой в центре для масштаба
    objs.append(obj_from_model(models["birch_1"], (-2.0, 4.8, 0.0), 15))
    objs.append(obj_from_model(models["birch_3"], (2.0, 4.2, 0.0), -20))
    objs.append(obj_from_model(models["rock_flat_2"], (-1.6, 0.4, 0.0), 12))
    objs.append(obj_from_model(models["rock_flat_1"], (2.0, -0.4, 0.0), -25))
    objs.append(obj_from_model(models["bush_dry_1"], (-2.6, -2.0, 0.0), 0))
    objs.append(obj_from_model(models["bush_dry_2"], (2.4, -2.2, 0.0), 30))
    objs.append(obj_from_model(models["grass_dry_1"], (-1.6, -4.0, 0.0), 10))
    objs.append(obj_from_model(models["grass_dry_2"], (1.6, -4.0, 0.0), -15))
    objs.append(load_hero_scene_obj(pos=(0.0, -3.2, 0.0), rot=0.0))

    # Полоса 3: ГОРЫ (x in +4..+12, центр +8)
    objs.append(obj_from_model(models["pine_snow_2"], (6.5, 4.8, 0.0), 10))
    objs.append(obj_from_model(models["pine_snow_1"], (10.4, 3.8, 0.0), -20))
    objs.append(obj_from_model(models["boulder_snow_2"], (6.2, 0.0, 0.0), 15))
    objs.append(obj_from_model(models["boulder_snow_1"], (9.8, -0.6, 0.0), -10))
    objs.append(obj_from_model(models["crystal_2"], (7.2, -2.8, 0.0), 20))
    objs.append(obj_from_model(models["crystal_1"], (9.8, -3.0, 0.0), -15))
    objs.append(obj_from_model(models["grass_alpine_1"], (6.2, -4.5, 0.0), 0))
    objs.append(obj_from_model(models["grass_alpine_2"], (9.4, -4.5, 0.0), 25))

    # Полоса 4: БЕРЕГ / ВОДА (x in +12..+20, центр +16)
    objs.append(obj_from_model(models["driftwood"], (15.8, 3.2, 0.0), -15))
    objs.append(obj_from_model(models["shell_rock"], (17.5, 0.8, 0.0), 20))
    objs.append(obj_from_model(models["reeds_1"], (13.6, 0.6, 0.0), 0))
    objs.append(obj_from_model(models["reeds_2"], (15.0, 0.2, 0.0), 25))
    objs.append(obj_from_model(models["reeds_3"], (16.4, -0.2, 0.0), -20))
    objs.append(obj_from_model(models["lily_1"], (14.2, -3.2, 0.0), 15))
    objs.append(obj_from_model(models["lily_2"], (17.0, -3.6, 0.0), -25))

    os.makedirs(os.path.dirname(scene_path), exist_ok=True)
    write_scene(
        scene_path,
        objs,
        bg="#74b6f0",
        ground=False,
        camera={"mode": "persp", "az": 0, "el": 24, "lens": 36, "target": [0.0, 0.2, 2.8], "dist": 41.0},
    )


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


def print_summary(models, biomes=None):
    print(f"{'model':<16} {'biome':<12} {'height_m':>8} {'size_vox':>14} {'voxels':>8}")
    for k, m in models.items():
        (x0, y0, z0), (x1, y1, z1) = m.bounds()
        sx, sy, sz = x1 - x0 + 1, y1 - y0 + 1, z1 - z0 + 1
        b = biomes.get(k, "-") if biomes else "-"
        print(f"{k:<16} {b:<12} {sz * SCALE:8.2f} {f'{sx}x{sy}x{sz}':>14} {len(m.v):8d}")


def write_preview_trees_v2(models, scene_path):
    """Превью до/после (W10): слева старые берёза/дуб/ель, в центре герой, справа новые с ветками."""
    objs = [make_meadow_pad(36, 16), load_hero_scene_obj(pos=(0.0, -3.0, 0.0), rot=0.0)]
    before_path = os.path.join(ROOT, "build", "render", "trees_before.json")
    if os.path.exists(before_path):
        before = json.load(open(before_path))
        for nm, pos in (("birch_1", (-13.5, 1.5, 0.0)), ("oak_2", (-8.5, 2.2, 0.0)), ("pine_1", (-3.5, 1.5, 0.0))):
            if nm in before:
                objs.append({
                    "name": f"before_{nm}", "scale": SCALE, "pos": list(pos),
                    "rot": 0.0, "center": False, "emit": 0.0, "voxels": before[nm],
                })
    # Справа — обновлённые деревья с утолщёнными стволами и видимыми ветками
    objs.append(obj_from_model(models["birch_1"], (3.5, 1.5, 0.0), 10))
    objs.append(obj_from_model(models["birch_2"], (7.2, 0.5, 0.0), -25))
    objs.append(obj_from_model(models["oak_2"], (11.5, 2.2, 0.0), -15))
    objs.append(obj_from_model(models["pine_1"], (15.8, 1.0, 0.0), 15))
    os.makedirs(os.path.dirname(scene_path), exist_ok=True)
    write_scene(
        scene_path,
        objs,
        bg="#74b6f0",
        ground=False,
        camera={"mode": "persp", "az": 0, "el": 16, "lens": 36, "target": [1.0, 1.0, 2.8], "dist": 35.0},
    )


def main():
    models, biomes = build_all_models()
    out_json = os.path.join(ROOT, "assets", "game", "nature.json")
    export_nature(models, out_json)
    scene_v1 = os.path.join(ROOT, "build", "render", "nature_v1.json")
    write_preview_w4(models, scene_v1)
    scene_biomes = os.path.join(ROOT, "build", "render", "nature_biomes.json")
    write_preview_biomes(models, scene_biomes)
    scene_trees = os.path.join(ROOT, "build", "render", "trees_v2.json")
    write_preview_trees_v2(models, scene_trees)
    print_summary(models, biomes)
    print(f"Total models: {len(models)}")
    print(f"Wrote {out_json}, {scene_trees}")


if __name__ == "__main__":
    main()
