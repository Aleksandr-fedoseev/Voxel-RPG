"""Тролль v3: массы из скошенных ящиков (SDF, фаски вместо прямых углов), запечённые в воксели
с 3-тоновой раскраской по нормали (светлый верх, тёмный низ), мхом, бородавками, клоками волос.

python3 tools/voxel/troll.py -> assets/vox/chars/troll_v3/<часть>.vox,
                                build/render/troll.json, build/render/troll_turn.json
Воксель 0.06 м, модель смотрит в -y, z вверх, симметрия относительно x = 0, _r = +x (как в v2).
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
from voxlib import Model, hx, mix, scene_object, shade, vnoise, write_scene, write_vox  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "assets", "vox", "chars", "troll_v3")
BUILD = os.path.join(ROOT, "build", "render")
VS = 0.06

# ---------------------------------------------------------------- палитра: (тень, основной, свет)
PAL = {
    "skin":    ("#5b6352", "#767e69", "#8e957f"),
    "belly":   ("#807d66", "#9a967b", "#aca88c"),
    "crease":  ("#4d5444", "#535a49", "#5c6351"),
    "moss":    ("#414a2a", "#525e30", "#66713e"),
    "wart":    ("#5e644f", "#686e58", "#757a63"),
    "mottle":  ("#555d4c", "#6b7360", "#818873"),
    "knuckle": ("#6f7662", "#878e78", "#9da38c"),
    "nail":    ("#9c9478", "#b8af90", "#cbc3a5"),
    "hair":    ("#2b2722", "#38332c", "#4a443a"),
    "tusk":    ("#a99e80", "#cbc09f", "#ddd4b6"),
    "mouth":   ("#2a1a17", "#3b2420", "#3b2420"),
    "eye":     ("#e8bf48", "#f4d060", "#f4d060"),
    "socket":  ("#1e1c19", "#24211d", "#24211d"),
    "leather": ("#3e2b1e", "#58402b", "#6c4f35"),
    "hide":    ("#5c4b38", "#77644b", "#8e7a5e"),
    "rope":    ("#6c5a3c", "#8a7550", "#a08a62"),
    "bone":    ("#b5aa8c", "#d6cdb0", "#e8e1c9"),
    "wood":    ("#4c3523", "#654731", "#7b5a3d"),
    "bark":    ("#3a291c", "#4c3625", "#5d4330"),
    "woodcut": ("#957853", "#ad8f66", "#bea077"),
    "iron":    ("#4d5053", "#6a6e72", "#8e9398"),
    "stone":   ("#666664", "#80807d", "#9a9a96"),
    "stick":   ("#8a8a8a", "#9a9a9a", "#aaaaaa"),
}


# ---------------------------------------------------------------- SDF
def length(*a):
    return math.sqrt(sum(v * v for v in a))


def cb(c, h, ch=2.0):
    """Ящик с полуразмерами h и фасками ch на рёбрах и углах (воксельный «бевел»)."""
    s2, s3 = math.sqrt(2), math.sqrt(3)

    def f(x, y, z):
        a = (abs(x - c[0]), abs(y - c[1]), abs(z - c[2]))
        q = [a[i] - h[i] for i in range(3)]
        d = length(*(max(v, 0) for v in q)) + min(max(q), 0)
        for i, j in ((0, 1), (1, 2), (0, 2)):
            d = max(d, (a[i] + a[j] - (h[i] + h[j] - ch)) / s2)
        return max(d, (a[0] + a[1] + a[2] - (h[0] + h[1] + h[2] - 1.7 * ch)) / s3)
    return f


def cone(a, b, ra, rb):
    """Капсула с разными радиусами на концах."""
    ba = [b[i] - a[i] for i in range(3)]
    bb = sum(v * v for v in ba)

    def f(x, y, z):
        pa = (x - a[0], y - a[1], z - a[2])
        t = max(0.0, min(1.0, sum(pa[i] * ba[i] for i in range(3)) / bb))
        return length(*(pa[i] - ba[i] * t for i in range(3))) - (ra + (rb - ra) * t)
    return f


def smin(k, *fs):
    def f(x, y, z):
        d = fs[0](x, y, z)
        for g in fs[1:]:
            e = g(x, y, z)
            h = max(k - abs(d - e), 0.0) / k
            d = min(d, e) - h * h * k * 0.25
        return d
    return f


def union(*fs):
    return lambda x, y, z: min(g(x, y, z) for g in fs)


def mirror(f):
    """Симметрия по x: описываем правую половину (x>0), левая отражается."""
    return lambda x, y, z: f(abs(x), y, z)


# ---------------------------------------------------------------- часть = воксели с материалами
N6 = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


class Part:
    def __init__(self, name, seed):
        self.name, self.m, self.f, self.rng = name, {}, {}, random.Random(seed)

    def fill(self, f, lo, hi, mat, cond=None):
        lo, hi = ([math.floor(min(a, b)) for a, b in zip(lo, hi)], [math.ceil(max(a, b)) for a, b in zip(lo, hi)])
        for x in range(lo[0], hi[0] + 1):
            for y in range(lo[1], hi[1] + 1):
                for z in range(max(0, lo[2]), hi[2] + 1):
                    if (cond is None or cond(x, y, z)) and f(x, y, z) <= 0:
                        self.m[(x, y, z)] = mat
                        self.f[(x, y, z)] = f

    def set(self, p, mat):
        p = tuple(p)
        if p[2] >= 0:
            self.m[p] = mat
            self.f.pop(p, None)

    def nb(self, p):
        return sum((p[0] + d[0], p[1] + d[1], p[2] + d[2]) in self.m for d in N6)

    def clean(self):
        """Убрать торчащие одиночные воксели и залить однвоксельные ямки: меньше «грязи» на гранях."""
        for _ in range(2):
            for p in [p for p in self.m if self.nb(p) <= 1]:
                del self.m[p]
                self.f.pop(p, None)
            holes = {}
            for p in self.m:
                for d in N6:
                    q = (p[0] + d[0], p[1] + d[1], p[2] + d[2])
                    if q not in self.m and q[2] >= 0 and self.nb(q) >= 5:
                        holes[q] = p
            for q, p in holes.items():
                self.m[q] = self.m[p]
                if p in self.f:
                    self.f[q] = self.f[p]

    def surface(self):
        return [p for p in self.m if self.nb(p) < 6]

    def normal(self, p, r=2):
        f = self.f.get(p)
        if f is not None:      # градиент SDF: гладкая нормаль без ступенек
            x, y, z = p
            e = 0.5
            g = (f(x + e, y, z) - f(x - e, y, z), f(x, y + e, z) - f(x, y - e, z), f(x, y, z + e) - f(x, y, z - e))
            n = length(*g)
            if n > 1e-6:
                return g[0] / n, g[1] / n, g[2] / n
        nx = ny = nz = 0.0
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                for dz in range(-r, r + 1):
                    if (p[0] + dx, p[1] + dy, p[2] + dz) not in self.m:
                        nx, ny, nz = nx + dx, ny + dy, nz + dz
        n = length(nx, ny, nz) or 1.0
        return nx / n, ny / n, nz / n

    def paint(self, pred, mat):
        for p in self.surface():
            if pred(p):
                self.m[p] = mat

    def front(self, x, z, y0=-40, y1=40):
        """Первый занятый воксель со стороны лица (-y) в колонке (x, z)."""
        for y in range(y0, y1):
            if (x, y, z) in self.m:
                return y
        return None

    def back(self, x, z, y0=40, y1=-40):
        for y in range(y0, y1, -1):
            if (x, y, z) in self.m:
                return y
        return None

    def bake(self, seed=0, tones=True):
        """Материалы -> цвета: свет сверху, тень снизу, мягкий шум и затемнение к земле."""
        model = Model(self.name, seed)
        surf = set(self.surface())
        for p, mat in self.m.items():
            d, b, l = PAL[mat]
            c = b
            if p in surf and tones:
                nz = self.normal(p)[2]
                c = l if nz > 0.45 else mix(b, d, 0.65) if nz < -0.4 else b
            n = vnoise(p[0] * 0.18 + p[2] * 0.05, p[1] * 0.18 + p[2] * 0.15, seed)
            ground = 0.88 + 0.12 * min(1.0, p[2] / 26) if tones else 1.0
            c = shade(c, ground * (0.97 + 0.06 * n + self.rng.choice((-1, 0, 0, 0, 1)) * 0.02))
            model.v[p] = hx(c)
        return model


# ---------------------------------------------------------------- детали поверхности
def warts(part, mats, n, region, seed, r=1.2):
    """Бородавки: маленькие бугры по нормали."""
    rng = random.Random(seed)
    cand = [p for p in part.surface() if part.m[p] in mats and region(p)]
    rng.shuffle(cand)
    placed = []
    for p in cand:
        if len(placed) >= n:
            break
        if any(abs(p[0] - q[0]) + abs(p[1] - q[1]) + abs(p[2] - q[2]) < 8 for q in placed):
            continue
        nx, ny, nz = part.normal(p)
        # неровная гроздь из 2–4 бугорков разного размера
        for k in range(rng.choice((2, 3, 4))):
            o = [rng.uniform(-1.2, 1.2) for _ in range(3)]
            c = (p[0] + nx * 0.7 + o[0], p[1] + ny * 0.7 + o[1], p[2] + nz * 0.7 + o[2])
            rr = r * rng.choice((0.6, 0.8, 1.0))
            for x in range(math.floor(c[0] - rr), math.ceil(c[0] + rr) + 1):
                for y in range(math.floor(c[1] - rr), math.ceil(c[1] + rr) + 1):
                    for z in range(math.floor(c[2] - rr), math.ceil(c[2] + rr) + 1):
                        if length(x - c[0], y - c[1], z - c[2]) <= rr and (x, y, z) not in part.m:
                            if any((x + d[0], y + d[1], z + d[2]) in part.m for d in N6):
                                part.set((x, y, z), "wart")
        placed.append(p)


def mottle(part, seed, thresh=0.66, freq=0.2):
    """Пятнистость кожи на крупных гранях: тёмные «каменные» разводы."""
    for p in part.surface():
        if part.m[p] == "skin" and vnoise(p[0] * freq + p[2] * 0.07, p[1] * freq + p[2] * freq, seed) > thresh:
            part.m[p] = "mottle"


def moss(part, region, seed, thresh=0.6, tufts=0.2, freq=0.16, nmin=0.3):
    """Крупные пятна мха на обращённых вверх поверхностях, с редкими кочками."""
    rng = random.Random(seed)
    for p in part.surface():
        if part.m[p] not in ("skin", "wart") or not region(p):
            continue
        nz = part.normal(p)[2]
        v = vnoise(p[0] * freq, p[1] * freq + p[2] * 0.1, seed) + (nz - 0.5) * 0.3
        if nz > nmin and v > thresh:
            part.m[p] = "moss"
            q = (p[0], p[1], p[2] + 1)
            if v > thresh + 0.12 and rng.random() < tufts and q not in part.m:
                part.set(q, "moss")


# ---------------------------------------------------------------- тролль
def build_torso():
    t = Part("troll_torso", 11)
    body = smin(
        2.5,
        cb((0, 0, 18), (9.5, 7, 4), 2.5),                  # таз
        cb((0, -6, 22.5), (10.5, 9.5, 7.5), 5.5),          # брюхо, нависает над поясом
        cb((0, -2.5, 33.5), (12, 8, 6.5), 3),              # грудь
        cb((0, 4.5, 39), (9, 7, 5), 3),                    # горб: верх спины выпирает назад
        mirror(cb((14, -0.5, 35), (6.5, 6.5, 6.5), 3)),    # дельты
        mirror(cb((5, -9.5, 32.5), (4.5, 1.5, 3.5), 1.5)),  # грудные мышцы
    )
    t.fill(body, (-22, -16, 12), (22, 14, 46), "skin")
    t.clean()
    # светлое брюхо и грудь спереди, складки
    for p in t.surface():
        if t.normal(p)[1] < -0.3 and abs(p[0]) <= 8 + (p[2] - 16) * 0.1 and 18 <= p[2] <= 36:
            t.m[p] = "belly"
    for z, w in ((21, 6), (27, 7)):
        t.paint(lambda p: t.m[p] == "belly" and p[2] == z and abs(p[0]) <= w and t.normal(p)[1] < -0.6, "crease")
    t.paint(lambda p: p[0] == 0 and p[2] == 24 and t.normal(p)[1] < -0.9, "crease")      # пупок
    t.paint(lambda p: 2 <= abs(p[0]) <= 9 and p[2] == 29 and t.normal(p)[1] < -0.5, "crease")  # под грудью
    mottle(t, 31)
    moss(t, lambda p: p[2] >= 36, 21, thresh=0.62)
    warts(t, ("skin", "belly"), 7, lambda p: 20 < p[2] < 31 or (p[1] > 6 and p[2] > 30), 3)
    for z in (42, 39, 36, 33):                               # костяные шишки по хребту
        y = t.back(0, z)
        t.fill(cb((0, y + 0.5, z), (1.5, 1.2, 1.0), 0.8), (-2, y - 1, z - 2), (2, y + 3, z + 2), "knuckle")
    shell = lambda x, y, z: body(x, y, z) - 1.0  # noqa: E731  оболочка на 1 воксель над кожей
    # пояс: приподнятая полоса кожи вокруг таза с верёвкой
    t.fill(shell, (-14, -16, 15), (14, 12, 17), "leather", cond=lambda x, y, z: body(x, y, z) > -1.5)
    t.fill(shell, (-14, -16, 14), (14, 12, 14), "rope", cond=lambda x, y, z: body(x, y, z) > -1.5)
    # набедренник спереди и сзади: шкура с рваным краем
    rng = random.Random(5)
    for side in (-1, 1):
        for x in range(-4, 5):
            bottom = 8 + rng.choice((0, 0, 1, 2)) - (1 if abs(x) < 2 else 0) + (side > 0) * 2
            yb = t.front(x, 16) if side < 0 else t.back(x, 16)
            for z in range(bottom, 16):
                y = yb + side * (1 + (z < 12))
                mat = "leather" if z == bottom or abs(x) == 4 else "hide"
                t.set((x, y, z), mat)
                t.set((x, y - side, z), mat)
    # ремень через плечо: от левого плеча к правому бедру
    def on_strap(x, y, z):
        return abs((x + 12) * 0.74 + (z - 41) * 0.67) < 1.3 and z >= 19
    t.fill(shell, (-22, -16, 19), (22, 14, 46), "leather", cond=lambda x, y, z: on_strap(x, y, z) and
           body(x, y, z) > -1.5)
    # трофеи на ремне: клыки и пряжка-кость
    for x, z in ((-8, 36), (-5, 33)):
        y = t.front(x, z)
        t.set((x, y - 1, z), "bone")
        t.set((x, y - 1, z - 1), "bone")
    y = t.front(0, 27) - 1                                   # пряжка: поперечная кость
    for x in range(-2, 3):
        t.set((x, y, 27), "bone")
    for x in (-2, 2):
        t.set((x, y, 26), "bone")
        t.set((x, y, 28), "bone")
    # череп-трофей на поясе (слева спереди)
    sx, sz = -8, 13
    sy = t.front(sx, 18) - 2
    t.fill(union(cb((sx, sy, sz + 1), (1.9, 1.7, 1.8), 1.0), cb((sx, sy - 0.2, sz - 1.2), (1.2, 1.2, 0.9), 0.5)),
           (sx - 3, sy - 3, sz - 3), (sx + 3, sy + 3, sz + 4), "bone")
    fy = t.front(sx, sz + 1)
    for ex in (sx - 1, sx + 1):
        t.set((ex, fy, sz + 1), "socket")
    t.set((sx, t.front(sx, sz - 1), sz - 1), "socket")
    for z in (sz + 3, sz + 4):
        t.set((sx, sy, z), "rope")
    # бедренная кость, заткнутая за пояс справа
    y = t.front(8, 18) - 1
    for i in range(10):
        t.set((7 + i // 4, y, 22 - i), "bone")
    for p in ((6, y, 22), (8, y, 23), (8, y, 13), (10, y, 13)):
        t.set(p, "bone")
    return t


HEAD = (0, -13, 33)


def build_head():
    h = Part("troll_head", 22)
    _, cy, cz = HEAD
    skull = smin(
        1.5,
        cb((0, cy + 1, cz + 2), (6.0, 5.8, 4.8), 2.5),          # черепная коробка
        cb((0, cy - 1.5, cz - 3.5), (7.2, 4.8, 2.6), 1.6),       # массивная нижняя челюсть
        cb((0, cy - 4.5, cz + 3.2), (6.0, 1.3, 1.1), 0.8),       # надбровная дуга
        mirror(cb((4.5, cy - 3.5, cz + 0.5), (2.2, 1.5, 1.5), 1.0)),  # скулы
    )
    h.fill(skull, (-10, cy - 10, cz - 9), (10, cy + 9, cz + 10), "skin")
    h.clean()
    # рот: тёмная щель между верхней губой и выдвинутой челюстью
    mz = cz - 2
    for x in range(-5, 6):
        h.m[(x, h.front(x, mz), mz)] = "mouth"
    # клыки снизу вверх, перед верхней губой
    for sx in (-1, 1):
        x = sx * 5
        y = h.front(x, mz - 1)
        for z in range(mz, mz + 2):                              # широкое основание
            h.set((x, y, z), "tusk")
            h.set((x - sx, y, z), "tusk")
        h.set((x, y, mz + 2), "tusk")                            # острие чуть наружу
        h.set((x + sx, y, mz + 2), "tusk")
        h.set((sx * 2, y, mz), "tusk")                              # мелкий нижний зуб
    # нос: крупный, свисающий картошкой
    nose = union(cb((0, cy - 6, cz + 1.5), (1.4, 1.5, 2), 0.8), cb((0, cy - 6.8, cz + 0.3), (2.1, 1.4, 1.3), 0.9))
    h.fill(nose, (-3, cy - 10, cz - 2), (3, cy - 3, cz + 5), "skin")
    for x in (-1, 1):
        h.set((x, h.front(x, cz - 1, cy - 10) if h.front(x, cz - 1, cy - 10) else cy - 7, cz - 1), "socket")
    # глаза: маленькие, глубоко под бровью
    ez = cz + 2
    for sx in (-1, 1):
        for x in (sx * 2, sx * 3, sx * 4):
            y = h.front(x, ez)
            h.m[(x, y, ez)] = "eye" if x == sx * 3 else "socket"
    # уши: маленькие, острые, назад-в стороны
    for sx in (-1, 1):
        for i, (dx, dy, dz) in enumerate(((6, 0, 0), (7, 1, 0), (8, 2, 1), (9, 3, 2))):
            for yy in (0, 1):
                h.set((sx * dx, cy + 1 + dy + yy, cz + 1 + dz), "skin")
            if i < 2:
                h.set((sx * dx, cy + 1 + dy, cz + dz), "skin")
        h.set((sx * 7, cy + 3, cz + 1), "crease")
    # волосы: несколько клоков на макушке и затылке
    top = lambda x, y: max(p[2] for p in h.m if p[0] == x and p[1] == y)  # noqa: E731
    # шапка жёстких волос: косая линия роста (высокий лоб, низкий затылок), рваная кромка
    rng = random.Random(4)
    edge = {(x, y): rng.choice((-1, 0, 0, 1)) for x in range(-9, 10) for y in range(cy - 9, cy + 10)}

    def covered(x, y, z):
        return z + 0.9 * (y - cy) >= cz + 3.5 + edge.get((x, y), 0) - 0.15 * abs(x) and abs(x) <= 6
    h.fill(lambda x, y, z: skull(x, y, z) - 1.0, (-8, cy - 8, cz - 4), (8, cy + 9, cz + 9), "hair",
           cond=lambda x, y, z: skull(x, y, z) > -1.2 and covered(x, y, z))
    for x, y, hgt in ((-2, cy - 1, 2), (1, cy, 3), (-1, cy + 2, 2), (3, cy + 2, 2), (-4, cy + 1, 1)):
        z0 = top(x, y)                                        # торчащие клоки на макушке
        for z in range(z0 + 1, z0 + 1 + hgt):
            h.set((x, y + (z - z0 > 1), z), "hair")
            h.set((x + 1, y, z - 1), "hair")
    for x in (-3, -1, 2, 4):                                  # пряди на затылке
        y = h.back(x, cz)
        for z in range(cz - 3 - (x % 2), cz + 1):
            h.set((x, y + 1, z), "hair")
    warts(h, ("skin",), 3, lambda p: p[1] < cy - 2 and abs(p[2] - ez) > 1 and abs(p[0]) > 2, 7, r=0.9)
    return h


def build_arm(side):
    s = side
    a = Part(f"troll_arm_{'r' if s > 0 else 'l'}", 33 + s)
    fx = s * 19.5
    arm = mirror(smin(
        2.0,
        cb((18.5, 1.5, 23.5), (3.8, 3.8, 4), 2),          # предплечье сверху
        cb((19, -0.5, 17), (4.6, 4.6, 3.5), 2),           # тяжёлое запястье
        cb((19.5, -2.5, 10), (5, 5.2, 4.5), 2),           # кулак
        cb((18.8, 4.6, 24), (2, 1.4, 2), 1),              # локтевая шишка
    ))
    a.fill(arm, (fx - 8, -10, 4), (fx + 8, 8, 28), "skin", cond=lambda x, y, z: x * s > 0)
    a.clean()
    # кулак: три пальца (костяшки сверху, щели между ними) и большой палец поперёк
    fy = a.front(s * 20, 10)
    for k in ((17, 18), (20, 21), (23,)):
        for x in k:
            for z in (11, 12):
                a.set((s * x, fy - 1, z), "knuckle")
    for x in (19, 22):
        for z in range(6, 13):
            if (s * x, fy, z) in a.m:
                a.m[(s * x, fy, z)] = "crease"
    for x in range(14, 19):
        for z in (8, 9):
            a.set((s * x, fy - 1, z), "skin")
    a.set((s * 19, fy - 1, 9), "nail")
    a.set((s * 19, fy - 1, 8), "nail")
    mottle(a, 41 + s)
    moss(a, lambda p: p[2] > 26, 40 + s, thresh=0.62, tufts=0.0)
    warts(a, ("skin",), 3, lambda p: p[2] > 15 and p[0] * s > 18, 50 + s)
    return a


def build_leg(side):
    s = side
    g = Part(f"troll_leg_{'r' if s > 0 else 'l'}", 44 + s)
    leg = mirror(smin(
        2.0,
        cb((6.5, 1, 14.5), (4.6, 4.6, 3.2), 2),           # бедро
        cb((8.5, -0.5, 8), (4.3, 4.3, 3.8), 2),           # голень: колено наружу, «колесом»
        cb((8.5, -3, 2.2), (5, 6.8, 2.3), 1.5),           # ступня
    ))
    g.fill(leg, (0, -12, 0) if s > 0 else (-16, -12, 0), (16, 8, 19) if s > 0 else (0, 8, 19), "skin",
           cond=lambda x, y, z: x * s > 0)
    g.clean()
    # пальцы ног с когтями
    for x in (6, 9, 12):
        xx = s * x
        g.fill(cb((xx, -10.5, 1.5), (1.2, 1.4, 1.5), 0.6), (xx - 2, -13, 0), (xx + 2, -8, 4), "skin")
        g.set((xx, -12, 0), "nail")
        g.set((xx, -12, 1), "nail")
    g.paint(lambda p: p[2] == 0, "crease")
    # коленная чашечка
    g.fill(cb((s * 8.5, -5, 10), (2, 0.8, 1.5), 0.7), (s * 8.5 - 3, -7, 8), (s * 8.5 + 3, -3, 12), "knuckle")
    warts(g, ("skin",), 3, lambda p: 5 < p[2] < 15, 60 + s)
    moss(g, lambda p: p[2] >= 3, 70 + s, thresh=0.7, tufts=0.0)
    return g


class Frame:
    """Локальная система вдоль оси: lx, ly (вдоль оси), lz (вверх-поперёк)."""
    def __init__(self, o, u):
        n = length(*u)
        self.o, self.u = o, [v / n for v in u]
        self.p1 = [1.0, 0.0, 0.0]
        uu = self.u
        p2 = [self.p1[1] * uu[2] - self.p1[2] * uu[1], self.p1[2] * uu[0] - self.p1[0] * uu[2],
              self.p1[0] * uu[1] - self.p1[1] * uu[0]]
        n2 = length(*p2)
        self.p2 = [v / n2 * (1 if p2[2] >= 0 else -1) for v in p2]

    def local(self, x, y, z):
        d = (x - self.o[0], y - self.o[1], z - self.o[2])
        return (sum(d[i] * self.p1[i] for i in range(3)), sum(d[i] * self.u[i] for i in range(3)),
                sum(d[i] * self.p2[i] for i in range(3)))

    def world(self, lx, ly, lz):
        return tuple(self.o[i] + lx * self.p1[i] + ly * self.u[i] + lz * self.p2[i] for i in range(3))

    def wrap(self, f):
        return lambda x, y, z: f(*self.local(x, y, z))


def build_club():
    """Дубина: восьмигранное бревно, рукоять в правом кулаке, навершие упирается в землю."""
    c = Part("troll_weapon", 77)
    a, b = (20.5, 5.0, 14.0), (21.5, -25.0, 4.5)
    fr = Frame(a, [b[i] - a[i] for i in range(3)])
    ln = length(*(b[i] - a[i] for i in range(3)))
    log = fr.wrap(smin(
        1.5,
        cb((0, 0.4, 0), (2.1, 0.9, 2.1), 0.9),               # набалдашник
        cb((0, 5.5, 0), (1.6, 5.5, 1.6), 1.0),               # рукоять
        cb((0, 14, 0), (2.4, 4.5, 2.4), 1.3),                # утолщение
        cb((0, ln - 5.5, 0), (4.4, 5.6, 4.4), 2.4),          # навершие-чурбак
    ))
    c.fill(log, (12, -34, 0), (30, 10, 22), "wood")
    knot = cone(fr.world(0, 19, 2), fr.world(-2.5, 16.5, 5.5), 1.4, 0.9)        # обломанный сук
    c.fill(knot, (12, -20, 4), (26, 0, 20), "bark")
    c.clean()
    for p in c.surface():
        lx, ly, lz = fr.local(*p)
        if c.m[p] != "wood":
            continue
        if ly > ln - 0.9:
            c.m[p] = "woodcut"                                # свежий спил
        elif abs(lx) > 1.2 and abs(lz) > 1.2 and ly > 3:      # грани-фаски темнее: волокна вдоль бревна
            c.m[p] = "bark"
    # обмотка рукояти верёвкой
    for t0 in (2.0, 3.0, 9.0):
        c.fill(fr.wrap(cb((0, t0, 0), (2.3, 0.45, 2.3), 1.2)), (14, -10, 4), (26, 10, 20), "rope")
    # гвозди: по граням навершия, торчат на 2 вокселя
    for k, (lx, ly, lz) in enumerate(((5, ln - 3, 1), (5, ln - 8, -1.5), (-5, ln - 4, 0), (-5, ln - 8.5, 2),
                                      (1.5, ln - 6, 5), (-2, ln - 2.5, 5), (2, ln - 9.5, 5))):
        for e in (0.0, 1.0, 2.0):
            dx = e if lx > 0 else -e if lx < 0 else 0
            dz = e if lz >= 5 else 0
            c.set([round(v) for v in fr.world(lx + dx, ly, lz + dz)], "iron")
    # камень, примотанный к навершию сбоку
    q = fr.world(3.6, ln - 5.5, 3.6)
    c.fill(cb(q, (1.8, 2.2, 1.6), 0.9), [v - 3 for v in q], [v + 3 for v in q], "stone")
    for ly in (ln - 6.5, ln - 4.5):
        c.fill(fr.wrap(cb((0, ly, 0), (4.9, 0.45, 4.9), 2.6)), (12, -34, 0), (30, 0, 22), "rope")
    return c


def build():
    parts = {
        "leg_l": build_leg(-1), "leg_r": build_leg(1),
        "torso": build_torso(),
        "arm_l": build_arm(-1), "arm_r": build_arm(1),
        "head": build_head(),
        "weapon": build_club(),
    }
    return {k: p.bake(seed=i) for i, (k, p) in enumerate(parts.items())}


def stick():
    s = Part("scale_stick", 1)
    s.fill(cb((0, 0, 13.5), (2, 2, 14), 0.01), (-3, -3, 0), (3, 3, 27), "stick")
    return s.bake(tones=False)


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(BUILD, exist_ok=True)
    models = build()
    troll = Model("troll_v3")
    for name, m in models.items():
        n, pal = write_vox(m, os.path.join(OUT, name + ".vox"))
        troll.merge(m)
        print(f"{name:7s} {n:6d} вокс, {pal:3d} цветов")
    (x0, y0, z0), (x1, y1, z1) = troll.bounds()
    print(f"тролль: {len(troll.v)} вокс, рост {z1 - z0 + 1} = {(z1 - z0 + 1) * VS:.2f} м, "
          f"габарит {x1 - x0 + 1}x{y1 - y0 + 1}")
    cam = {"mode": "ortho", "az": 25, "el": 12, "zoom": 1.05}
    write_scene(os.path.join(BUILD, "troll.json"),
                [scene_object(troll, VS, (0, 0, 0), rot=-25), scene_object(stick(), VS, (-2.0, 0.6, 0))],
                camera=cam, ground=True, bg="#4a5160")
    w = (x1 - x0 + 1) * VS + 0.6
    write_scene(os.path.join(BUILD, "troll_turn.json"),
                [scene_object(troll, VS, (i * w, 0, 0), rot=r) for i, r in enumerate((0, 90, 180, 270))],
                camera=cam, ground=True, bg="#4a5160")


if __name__ == "__main__":
    main()
