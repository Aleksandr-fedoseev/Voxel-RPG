"""Персонажи v2: пропорции ближе к Trove / Cube World — голова ~30% роста, широкие плечи,
отдельные ноги, крупные парящие кисти. Каждая часть — своя модель (для анимации в игре).

python3 tools/voxel/characters.py -> assets/vox/chars/<раса>/<часть>.vox, build/render/races.json
Масштаб: 1 воксель = CS метров. Модель смотрит в -y, ось симметрии x = -0.5.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from voxlib import Model, mix, scene_object, write_scene, write_vox  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "assets", "vox", "chars")
BUILD = os.path.join(ROOT, "build", "render")
CS = 0.065

STEEL, STEEL_D, STEEL_L = "#8d949c", "#626970", "#c4ccd3"
GOLD = "#d9a83a"
WOOD, WOOD_D = "#7a5232", "#553820"
LEATHER, LEATHER_D = "#6b4a30", "#4a3222"
BONE, BONE_D = "#e0d8c0", "#b9af96"
DARK = "#1c1a1c"
WHITE = "#f4f1ea"


class Char:
    def __init__(self, name, seed):
        self.name, self.seed, self.parts = name, seed, {}

    def p(self, part):
        if part not in self.parts:
            self.parts[part] = Model(f"{self.name}_{part}", seed=self.seed + 7 * len(self.parts))
        return self.parts[part]

    def merged(self):
        m = Model(self.name, self.seed)
        for pm in self.parts.values():
            m.merge(pm)
        return m


def cbox(m, w, d, z, h, c, j=0.0, x=0, y=0):
    """Ящик w×d×h, симметричный относительно x=-0.5 (+сдвиг x, y)."""
    x0, y0 = -(w // 2) + x, -(d // 2) + y
    m.box(x0, y0, z, x0 + w - 1, y0 + d - 1, z + h - 1, c, j)


def mx(x):
    return -1 - x


def sym(m, x0, y0, z0, x1, y1, z1, c, j=0.0):
    m.box(x0, y0, z0, x1, y1, z1, c, j)
    m.box(mx(x1), y0, z0, mx(x0), y1, z1, c, j)


def sym_set(m, x, y, z, c):
    m.set(x, y, z, c)
    m.set(mx(x), y, z, c)


def body(ch, P):
    """Ступни, ноги, торс, голова, кисти по пропорциям P. Возвращает якоря."""
    bw, bd, bh = P["boot"]
    lw, ld, lh = P["leg"]
    tw, td, th = P["torso"]
    hw, hd, hh = P["head"]
    hs = P["hand"]
    g = P.get("gap", 0)
    for part, side in (("leg_l", -1), ("leg_r", 1)):
        m = ch.p(part)
        x0, x1 = -g - lw, -g - 1
        bx0 = x0 - (bw - lw + 1) // 2
        bx1 = bx0 + bw - 1
        if side > 0:
            x0, x1, bx0, bx1 = mx(x1), mx(x0), mx(bx1), mx(bx0)
        m.box(bx0, -(bd // 2) - 1, 0, bx1, -(bd // 2) - 2 + bd, bh - 1, P["c_boot"], 0.06)
        m.box(x0, -(ld // 2), bh, x1, -(ld // 2) + ld - 1, bh + lh - 1, P["c_leg"], 0.05)
    t0 = bh + lh
    cbox(ch.p("torso"), tw, td, t0, th, P["c_torso"], 0.06, y=P.get("torso_y", 0))
    h0 = t0 + th - P.get("sink", 0)
    hy = P.get("head_y", 0)
    cbox(ch.p("head"), hw, hd, h0, hh, P["c_skin"], 0.03, y=hy)
    ch.p("head").box(-(hw // 2), -(hd // 2) + hy, h0, -(hw // 2) + hw - 1, -(hd // 2) + hy + hd - 1, h0,
                     P.get("c_skin_d", P["c_skin"]), 0.02)
    hz = P.get("hand_z", t0 + 1)
    hx1 = -(tw // 2) - P.get("hand_gap", 1) - 1
    for part, side in (("hand_l", -1), ("hand_r", 1)):
        x0, x1 = hx1 - hs + 1, hx1
        if side > 0:
            x0, x1 = mx(x1), mx(x0)
        ch.p(part).box(x0, -(hs // 2), hz, x1, -(hs // 2) + hs - 1, hz + hs - 1, P["c_hand"], 0.04)
    return {"t0": t0, "h0": h0, "hf": -(hd // 2) + hy, "top": h0 + hh - 1, "hz": hz, "hx1": hx1,
            "tf": -(td // 2) + P.get("torso_y", 0), "tw": tw, "hw": hw, "hd": hd, "hy": hy}


def eyes(m, A, z, iris, pupil=DARK, gap=1):
    """Глаза: радужка снаружи, зрачок к центру. gap — половина расстояния между ними."""
    f = A["hf"]
    m.set(-gap - 2, f, z, iris)
    m.set(-gap - 1, f, z, pupil)
    m.set(mx(-gap - 2), f, z, iris)
    m.set(mx(-gap - 1), f, z, pupil)


# ---------------------------------------------------------------- расы
def human():
    ch = Char("human", 100)
    skin, skin_d, hair = "#e2b48c", "#c48f68", "#3b2a1e"
    A = body(ch, dict(boot=(5, 6, 2), leg=(4, 4, 6), torso=(10, 6, 10), head=(8, 8, 8), hand=4,
                      c_boot=LEATHER_D, c_leg="#5a4632", c_torso=STEEL, c_skin=skin, c_skin_d=skin_d,
                      c_hand=LEATHER))
    t, h, f, t0, h0 = ch.p("torso"), ch.p("head"), A["hf"], A["t0"], A["h0"]
    tf = A["tf"]
    for y in (tf, tf + 5):                                   # табард
        t.box(-3, y, t0, 2, y, t0 + 8, "#7a2e2a", 0.05)
    t.box(-1, tf, t0 + 5, 0, tf, t0 + 6, GOLD)
    t.box(-5, tf, t0 + 2, 4, tf + 5, t0 + 2, LEATHER_D)      # пояс
    t.box(-1, tf - 1, t0 + 2, 0, tf - 1, t0 + 2, GOLD)
    sym(t, -8, tf, t0 + 7, -5, tf + 5, t0 + 9, STEEL_L, 0.06)  # наплечники
    sym(t, -8, tf, t0 + 7, -5, tf + 5, t0 + 7, STEEL_D)
    top = A["top"]
    h.box(-5, f, top + 1, 4, f + 8, top + 1, hair, 0.08)     # волосы
    h.box(-4, f, top, 3, f, top, hair, 0.08)
    h.box(-5, f + 7, h0 + 2, 4, f + 8, top, hair, 0.08)
    sym(h, -5, f + 3, h0 + 3, -5, f + 7, top, hair, 0.08)
    sym_set(h, -5, f + 3, h0 + 3, skin)                       # ухо
    z = h0 + 4
    eyes(h, A, z, WHITE, "#4b3a2a")
    sym(h, -4, f, z + 1, -2, f, z + 1, hair)                  # брови
    h.box(-1, f - 1, z - 1, 0, f - 1, z - 1, skin_d)          # нос
    h.box(-4, f, h0, 3, f + 2, h0 + 1, "#4a3426", 0.06)       # короткая борода
    sym(h, -4, f, h0 + 2, -4, f + 2, z - 1, "#4a3426", 0.06)
    h.box(-1, f, h0 + 1, 0, f, h0 + 1, "#7a4b3c")             # рот
    w = ch.p("weapon")                                        # длинный меч в правой руке
    hx = mx(A["hx1"]) + 2
    hz = A["hz"]
    w.box(hx, -1, hz - 2, hx, 0, hz + 4, LEATHER_D)
    w.box(hx, -1, hz - 3, hx, 0, hz - 3, GOLD)
    w.box(hx, -3, hz + 5, hx, 2, hz + 5, STEEL_D)
    w.box(hx, -1, hz + 6, hx, 0, hz + 21, STEEL_L, 0.03)
    w.set(hx, -1, hz + 22, STEEL_L)
    return ch


def elf():
    ch = Char("elf", 200)
    skin, hair = "#f0d2b4", "#e6dcae"
    A = body(ch, dict(boot=(4, 5, 2), leg=(3, 4, 8), torso=(8, 6, 10), head=(8, 8, 8), hand=3,
                      c_boot="#4a3a2a", c_leg="#4b4a36", c_torso="#3d5e3a", c_skin=skin, c_skin_d="#d8b494",
                      c_hand=LEATHER))
    t, h, f, t0, h0, top = ch.p("torso"), ch.p("head"), A["hf"], A["t0"], A["h0"], A["top"]
    tf = A["tf"]
    t.box(-4, tf, t0 + 4, 3, tf, t0 + 9, LEATHER, 0.05)       # кожаный жилет
    t.box(-1, tf, t0 + 4, 0, tf, t0 + 9, "#3d5e3a")
    t.box(-4, tf, t0 + 2, 3, tf + 5, t0 + 2, LEATHER_D)
    sym(t, -6, tf + 1, t0 + 7, -5, tf + 4, t0 + 9, "#2f4a2e", 0.05)  # плечи плаща
    t.box(-4, tf + 6, t0 - 2, 3, tf + 6, t0 + 9, "#2f4a2e", 0.06)    # плащ за спиной
    h.box(-4, f, top + 1, 3, f + 7, top + 1, hair, 0.06)      # длинные волосы
    sym(h, -5, f + 2, h0 + 1, -5, f + 7, top, hair, 0.06)
    h.box(-4, f + 7, h0 - 6, 3, f + 8, top, hair, 0.06)
    h.box(-4, f, top, -1, f, top, hair)
    for x, y, z in ((-5, f + 3, h0 + 4), (-6, f + 4, h0 + 5), (-7, f + 5, h0 + 6), (-8, f + 6, h0 + 7)):
        sym_set(h, x, y, z, skin)                             # острые уши
    z = h0 + 4
    eyes(h, A, z, "#4fb070")
    sym(h, -4, f, z + 1, -2, f, z + 1, "#c9bd8e")
    h.set(-1, f - 1, z - 1, "#d8b494")
    h.box(-1, f, h0 + 1, 0, f, h0 + 1, "#b77b6b")
    w = ch.p("weapon")                                        # лук в левой руке
    bx = A["hx1"] - 1
    hz = A["hz"] + 1
    for z in range(hz - 11, hz + 12):
        tt = (z - (hz - 11)) / 22
        w.set(bx, -1 - round(4 * math.sin(math.pi * tt)), z, WOOD)
        if hz - 10 < z < hz + 11:
            w.set(bx, 0, z, "#e8e2d0")
    return ch


def dwarf():
    ch = Char("dwarf", 300)
    skin, beard = "#e0a882", "#b8572a"
    A = body(ch, dict(boot=(5, 7, 2), leg=(5, 5, 3), torso=(12, 8, 9), head=(8, 8, 8), hand=4,
                      c_boot=LEATHER_D, c_leg="#5a4632", c_torso=STEEL, c_skin=skin, c_skin_d="#c48f68",
                      c_hand=LEATHER))
    t, h, f, t0, h0, top = ch.p("torso"), ch.p("head"), A["hf"], A["t0"], A["h0"], A["top"]
    tf = A["tf"]
    t.box(-6, tf, t0 + 2, 5, tf + 7, t0 + 3, LEATHER_D)       # широкий пояс
    t.box(-2, tf - 1, t0 + 2, 1, tf - 1, t0 + 3, GOLD)
    sym(t, -8, tf, t0 + 6, -6, tf + 7, t0 + 8, STEEL_L, 0.05)
    z = h0 + 5
    h.box(-4, f - 1, h0, 3, f - 1, z - 2, beard, 0.07)        # борода на лице
    sym(h, -4, f, h0, -4, f + 3, z, beard, 0.07)
    t.box(-3, tf - 1, t0 + 4, 2, tf - 1, h0 - 1, beard, 0.07)  # борода на груди
    t.box(-2, tf - 1, t0 + 1, 1, tf - 1, t0 + 3, beard, 0.07)
    h.box(-3, f - 2, z - 2, 2, f - 2, z - 2, "#d06a35")      # усы
    h.box(-1, f - 1, z - 1, 0, f - 2, z, "#c48f68")           # нос картошкой
    eyes(h, A, z + 1, "#6aa0d0", gap=1)
    h.box(-5, f - 1, top, 4, f + 8, top, STEEL_D, 0.04)       # шлем
    h.box(-4, f, top + 1, 3, f + 7, top + 2, STEEL, 0.05)
    h.box(-2, f + 2, top + 3, 1, f + 5, top + 3, STEEL_L)
    h.box(-1, f - 1, top - 2, 0, f - 1, top, STEEL_D)         # наносник
    w = ch.p("weapon")                                        # топор
    hx = mx(A["hx1"]) + 2
    hz = A["hz"]
    w.box(hx, 0, hz - 5, hx, 1, hz + 12, WOOD, 0.06)
    w.box(hx, -5, hz + 7, hx, -1, hz + 12, STEEL, 0.04)
    w.box(hx, -6, hz + 6, hx, -6, hz + 13, STEEL_L)
    return ch


def orc():
    ch = Char("orc", 400)
    skin, skin_d = "#6f8f45", "#55703a"
    A = body(ch, dict(boot=(6, 7, 2), leg=(5, 6, 6), torso=(12, 8, 10), head=(8, 8, 8), hand=5, sink=1,
                      c_boot=LEATHER_D, c_leg="#4a3a2c", c_torso="#4a3426", c_skin=skin, c_skin_d=skin_d,
                      c_hand=skin))
    t, h, f, t0, h0, top = ch.p("torso"), ch.p("head"), A["hf"], A["t0"], A["h0"], A["top"]
    tf = A["tf"]
    t.box(-3, tf, t0 + 3, 2, tf, t0 + 8, skin, 0.05)          # голая грудь в вырезе
    t.box(-6, tf, t0 + 1, 5, tf + 7, t0 + 2, LEATHER_D)
    t.box(-1, tf - 1, t0 + 1, 0, tf - 1, t0 + 2, BONE)
    t.box(-2, tf - 1, t0 - 3, 1, tf - 1, t0, "#7a2e2a", 0.05)  # набедренник
    fur = "#8c7a5e"
    sym(t, -9, tf - 1, t0 + 7, -5, tf + 8, t0 + 10, fur, 0.15)  # меховые наплечники
    z = h0 + 4
    h.box(-4, f - 1, z + 1, 3, f - 1, z + 1, skin_d)          # надбровье
    eyes(h, A, z, "#e0442a", "#7a1c10")
    h.box(-1, f - 1, z - 1, 0, f - 1, z - 1, skin_d)          # нос
    h.box(-3, f - 1, h0, 2, f - 1, h0 + 1, skin, 0.04)        # выдвинутая челюсть
    h.box(-2, f - 1, h0 + 1, 1, f - 1, h0 + 1, "#3a2a20")
    for x in (-3, 2):
        h.box(x, f - 2, h0 + 1, x, f - 2, h0 + 3, WHITE)      # клыки
    for x, y, z2 in ((-5, f + 3, h0 + 4), (-6, f + 4, h0 + 5)):
        sym_set(h, x, y, z2, skin)
    h.box(-1, f + 1, top + 1, 0, f + 7, top + 2, DARK, 0.05)  # хохол
    h.box(-1, f + 8, h0 + 1, 0, f + 8, top + 1, DARK, 0.05)
    w = ch.p("weapon")                                        # тесак
    hx = mx(A["hx1"]) + 2
    hz = A["hz"]
    w.box(hx, -1, hz - 1, hx, 0, hz + 6, LEATHER_D)
    w.box(hx, -4, hz + 7, hx, 1, hz + 20, "#7d848a", 0.08)
    w.box(hx, -4, hz + 7, hx, -4, hz + 20, STEEL_L)
    w.box(hx, -3, hz + 21, hx, 1, hz + 21, "#7d848a")
    return ch


def goblin():
    ch = Char("goblin", 500)
    skin, skin_d = "#8a9a3c", "#6c7a2e"
    A = body(ch, dict(boot=(3, 4, 1), leg=(2, 3, 4), gap=1, torso=(8, 6, 6), head=(8, 8, 7), hand=3,
                      head_y=-1, c_boot=skin_d, c_leg="#5b4a30", c_torso="#6b5636", c_skin=skin,
                      c_skin_d=skin_d, c_hand=skin))
    t, h, f, t0, h0, top = ch.p("torso"), ch.p("head"), A["hf"], A["t0"], A["h0"], A["top"]
    tf = A["tf"]
    for x in range(-4, 4, 2):                                 # рваный край рубахи
        t.set(x, tf, t0 - 1, "#6b5636")
    t.box(-4, tf, t0 + 1, 3, tf + 5, t0 + 1, LEATHER_D)
    for i, (x, z) in enumerate(((-5, 3), (-6, 3), (-7, 4), (-8, 5), (-9, 6))):   # уши в стороны
        sym(h, x, f + 3, h0 + z - (1 if i < 2 else 0), x, f + 4, h0 + z, skin, 0.03)
    sym_set(h, -6, f + 3, h0 + 3, "#b56a6a")
    z = h0 + 4
    eyes(h, A, z, "#f0d040")
    sym(h, -4, f, z + 1, -2, f, z + 1, skin_d)
    h.box(-1, f - 1, z - 1, 0, f - 2, z - 1, skin, 0.03)      # длинный нос
    h.box(-1, f - 3, z - 2, 0, f - 3, z - 2, skin_d)
    h.box(-3, f, h0 + 1, 2, f, h0 + 1, DARK)                  # ухмылка
    for x in (-2, 1):
        h.set(x, f, h0 + 1, WHITE)
    h.set(-1, f, top + 1, DARK)
    h.set(1, f + 2, top + 1, DARK)
    w = ch.p("weapon")                                        # кинжал
    hx = mx(A["hx1"]) + 1
    hz = A["hz"]
    w.box(hx, 0, hz - 1, hx, 0, hz + 3, LEATHER_D)
    w.box(hx, -1, hz + 3, hx, 1, hz + 3, "#7d848a")
    w.box(hx, 0, hz + 4, hx, 0, hz + 9, STEEL_L)
    return ch


def troll():
    ch = Char("troll", 600)
    skin, skin_d = "#7f8f8a", "#5f6d69"
    A = body(ch, dict(boot=(8, 9, 3), leg=(7, 7, 13), torso=(18, 12, 18), head=(10, 10, 9), hand=7,
                      sink=6, head_y=-5, hand_z=11, hand_gap=1, c_boot=skin_d, c_leg=skin, c_torso=skin,
                      c_skin=skin, c_skin_d=skin_d, c_hand=skin))
    t, h, f, t0, h0, top = ch.p("torso"), ch.p("head"), A["hf"], A["t0"], A["h0"], A["top"]
    tf = A["tf"]
    t.paint(lambda x, y, z: y == tf and z < t0 + 9 and -6 <= x <= 5, "#93a29c", 0.05)  # светлое брюхо
    t.paint(lambda x, y, z: z >= t0 + 15 and t.rng.random() < 0.45, "#5d7a3a", 0.1)     # мох на плечах
    t.box(-9, tf, t0, 8, tf + 11, t0 + 2, LEATHER_D, 0.06)    # набедренная повязка
    t.box(-3, tf - 1, t0 - 6, 2, tf - 1, t0 + 1, LEATHER, 0.08)
    z = h0 + 5
    h.box(-5, f - 1, z + 1, 4, f - 1, z + 1, skin_d)          # надбровье
    eyes(h, A, z, "#d6c060", gap=1)
    h.box(-1, f - 2, z - 2, 0, f - 1, z, skin_d)              # нос
    h.box(-4, f - 1, h0, 3, f - 1, h0 + 1, skin, 0.04)
    h.box(-3, f - 1, h0 + 1, 2, f - 1, h0 + 1, DARK)
    for x in (-4, 3):
        h.box(x, f - 2, h0 + 1, x, f - 2, h0 + 3, WHITE)
    h.paint(lambda x, y, zz: zz == top and h.rng.random() < 0.5, "#4f6a34", 0.1)
    w = ch.p("weapon")                                        # дубина
    hx = mx(A["hx1"]) + 3
    hz = A["hz"]
    w.line((hx, -1, hz - 3), (hx + 2, -5, hz + 22), WOOD, 1.4, 0.08)
    w.line((hx + 2, -5, hz + 16), (hx + 3, -6, hz + 25), WOOD_D, 2.4, 0.08)
    for dz in (17, 20, 23):
        w.set(hx + 5, -6, hz + dz, STEEL_L)
    return ch


def skeleton():
    ch = Char("skeleton", 700)
    A = body(ch, dict(boot=(3, 4, 1), leg=(2, 2, 8), gap=1, torso=(2, 2, 1), head=(8, 8, 8), hand=3,
                      c_boot=BONE, c_leg=BONE, c_torso=BONE, c_skin=BONE, c_skin_d=BONE_D, c_hand=BONE))
    t, h, f, h0, top = ch.p("torso"), ch.p("head"), A["hf"], A["h0"], A["top"]
    t.v.clear()
    p0 = 9
    t.box(-4, -2, p0, 3, 1, p0 + 1, BONE, 0.05)               # таз
    t.box(-1, 1, p0, 0, 2, p0 + 11, BONE_D)                   # позвоночник
    for z in range(p0 + 4, p0 + 11, 2):                       # рёбра
        t.box(-4, -3, z, 3, -3, z, BONE, 0.04)
        sym(t, -4, -3, z, -4, 2, z, BONE, 0.04)
        t.box(-4, 2, z, 3, 2, z, BONE, 0.04)
    t.box(-1, -3, p0 + 4, 0, -3, p0 + 10, BONE_D)            # грудина
    t.box(-6, -1, p0 + 11, 5, 0, p0 + 11, BONE)               # ключицы
    h.v = {(x, y, z + p0 + 12 - h0): c for (x, y, z), c in h.v.items()}
    h0 = p0 + 12
    top = h0 + 7
    h.box(-4, f, h0, 3, f + 7, h0 + 1, BONE_D)
    h.clear(-4, f, h0, -4, f + 7, h0 + 1)
    h.clear(3, f, h0, 3, f + 7, h0 + 1)
    for x in range(-3, 3):                                    # зубы
        h.set(x, f, h0 + 1, BONE if x % 2 else DARK)
    for ex in (-3, 1):                                        # глазницы
        h.box(ex, f, h0 + 4, ex + 1, f + 1, h0 + 5, DARK)
        h.set(ex + (1 if ex < 0 else 0), f, h0 + 4, "#7fe0ff")
    h.box(-1, f, h0 + 3, 0, f, h0 + 3, DARK)
    for hand in ("hand_l", "hand_r"):                         # кисти выше, к уровню таза
        m = ch.p(hand)
        m.v = {(x, y, z + 2): c for (x, y, z), c in m.v.items()}
    w = ch.p("weapon")                                        # ржавый меч
    hx = mx(A["hx1"]) + 1
    hz = A["hz"] + 2
    w.box(hx, 0, hz - 1, hx, 0, hz + 3, LEATHER_D)
    w.box(hx, -2, hz + 4, hx, 2, hz + 4, "#6a5a48")
    w.box(hx, -1, hz + 5, hx, 0, hz + 17, "#8a6e52", 0.12)
    t.box(-4, -2, p0 - 1, 3, 1, p0 - 1, "#4a3a32", 0.1)      # обрывки ткани
    for x in range(-4, 4, 2):
        t.set(x, -2, p0 - 2, "#4a3a32")
    return ch


RACES = [human, elf, dwarf, orc, goblin, troll, skeleton]


def main():
    os.makedirs(BUILD, exist_ok=True)
    objs, x = [], 0.0
    for fn in RACES:
        ch = fn()
        d = os.path.join(OUT, ch.name)
        os.makedirs(d, exist_ok=True)
        for part, m in ch.parts.items():
            if m.v:
                write_vox(m, os.path.join(d, part + ".vox"))
        m = ch.merged()
        (x0, _, z0), (x1, _, z1) = m.bounds()
        w = (x1 - x0 + 1) * CS
        x += w / 2
        objs.append(scene_object(m, CS, (x, 0, 0), rot=-20))
        print(f"{ch.name:9s} рост {z1 - z0 + 1:2d} вокс = {(z1 - z0 + 1) * CS:.2f} м, частей {len(ch.parts)}")
        x += w / 2 + 0.5
    write_scene(os.path.join(BUILD, "races.json"), objs,
                camera={"mode": "ortho", "az": 25, "el": 12, "zoom": 1.02}, ground=True, bg="#4a5160")


if __name__ == "__main__":
    main()
