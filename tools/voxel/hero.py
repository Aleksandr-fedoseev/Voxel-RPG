"""Главный герой с редактором внешности (принцип Cube World: сменные части + слоты палитры).

Каждый воксель хранит не цвет, а (слот, оттенок): слот — skin/hair/eye/cloth1/…, оттенок —
целое число (−4…+3), цвет = цвет слота × (1 + SHADE × оттенок). Смена цвета волос или одежды —
это замена цвета слота, без новых моделей.

python3 tools/voxel/hero.py  ->  build/creator/hero.json (для creator.html),
                                 build/render/heroes.json (витрина пресетов для Blender),
                                 assets/vox/hero/*.vox (пресеты с цветами по умолчанию)
"""
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
from voxlib import Model, hx, write_scene, write_vox, scene_object  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HS = 0.06          # 1 воксель героя = 6 см: человек ~28 вокселей ≈ 1.7 м
SHADE = 0.085

SLOTS = ["skin", "hair", "eye", "cloth1", "cloth2", "leather", "metal",
         "white", "dark", "gold", "wood", "lip", "gem"]
SI = {s: i for i, s in enumerate(SLOTS)}
DEFAULTS = {"skin": "#d9a47c", "hair": "#4a3020", "eye": "#4f7fb0", "cloth1": "#6e3b2e",
            "cloth2": "#c9b48a", "leather": "#6b4a30", "metal": "#9aa3ab", "white": "#efe9df",
            "dark": "#1e1a1c", "gold": "#d4a23a", "wood": "#7a5232", "lip": "#b06a60", "gem": "#5fd0e0"}

PRESETS = {
    "skin": {
        "human": ["#f1d0b5", "#e2b48c", "#d9a47c", "#c98e62", "#a86d45", "#7a4a2e"],
        "elf": ["#f6e2d0", "#f0d2b4", "#e2c09c", "#c9b8c9", "#9fb0c8"],
        "dwarf": ["#f0c8a8", "#e0a882", "#c98e62", "#a86d45", "#8a5a3a"],
        "orc": ["#8fa65a", "#6f8f45", "#5a7a3a", "#7d8a6a", "#6a6f4a", "#8a6a4a"],
    },
    "hair": ["#1c1714", "#3a2a1e", "#5a3a22", "#8a5226", "#b5722f", "#d9b46a",
             "#e8e0cc", "#8a8f96", "#7a2a24", "#3a4a6e"],
    "eye": ["#4f7fb0", "#5a8f4a", "#6b4a2c", "#8a8f96", "#c79a2e", "#9a3030", "#6a4ab0"],
    "cloth": ["#6e3b2e", "#3f5e3a", "#34486e", "#5b4a6e", "#7a6a4a", "#3a3a3e",
              "#8a2f2f", "#c9b48a", "#2f5f5f", "#9a7a2a"],
    "leather": ["#6b4a30", "#4a3222", "#8a6a48", "#2e2a28", "#7a3a2a"],
    "metal": ["#9aa3ab", "#6e757c", "#b08d57", "#c9ced3", "#4a4e55"],
}

# Пропорции: ширины нечётные, ось симметрии x = 0, модель смотрит в −y.
RACES = {
    "human": dict(label="Человек", leg=5, torso=10, waist=9, chest=11, legw=3, ears="human"),
    "elf": dict(label="Эльф", leg=6, torso=10, waist=7, chest=9, legw=3, ears="elf"),
    "dwarf": dict(label="Дворф", leg=3, torso=9, waist=11, chest=13, legw=4, ears="human", nose="big"),
    "orc": dict(label="Орк", leg=5, torso=11, waist=11, chest=13, legw=4, ears="orc", face="orc", sink=1),
}
SEXES = {"m": "Мужской", "f": "Женский"}
OUTFITS = {"wanderer": "Странник", "mercenary": "Наёмник", "guard": "Латник"}
HAIRS = {"short": "Короткая", "long": "Длинные", "ponytail": "Хвост", "braids": "Косы",
         "mohawk": "Ирокез", "bald": "Лысый"}
BEARDS = {"none": "Нет", "stubble": "Щетина", "short": "Короткая", "full": "Окладистая",
          "mustache": "Усы", "goatee": "Эспаньолка"}
WEAPONS = {"sword": "Меч", "axe": "Топор", "staff": "Посох", "bow": "Лук", "none": "Без оружия"}


# ---------------------------------------------------------------- слотовая модель
class SM:
    def __init__(self, seed=0):
        self.v = {}
        self.rng = random.Random(seed)

    def set(self, x, y, z, slot, sh=0, j=0.0):
        if j and self.rng.random() < j:
            sh += self.rng.choice((-1, 1))
        self.v[(x, y, z)] = (slot, sh)

    def box(self, x0, y0, z0, x1, y1, z1, slot, sh=0, j=0.0, bevel=0, shf=None):
        """bevel: 0 — нет, 1 — вертикальные рёбра, 2 — все рёбра, 3 — только углы."""
        xa, xb = sorted((x0, x1))
        ya, yb = sorted((y0, y1))
        za, zb = sorted((z0, z1))
        for x in range(xa, xb + 1):
            for y in range(ya, yb + 1):
                for z in range(za, zb + 1):
                    e = (x in (xa, xb), y in (ya, yb), z in (za, zb))
                    if bevel == 1 and e[0] and e[1] and xa != xb and ya != yb:
                        continue
                    if bevel == 2 and sum(e) >= 2:
                        continue
                    if bevel == 3 and sum(e) == 3:
                        continue
                    self.set(x, y, z, slot, sh + (shf(x, y, z) if shf else 0), j)

    def sym(self, x0, y0, z0, x1, y1, z1, slot, sh=0, j=0.0, bevel=0, shf=None):
        self.box(x0, y0, z0, x1, y1, z1, slot, sh, j, bevel, shf)
        self.box(-x1, y0, z0, -x0, y1, z1, slot, sh, j, bevel,
                 (lambda x, y, z: shf(-x, y, z)) if shf else None)

    def sset(self, x, y, z, slot, sh=0):
        self.set(x, y, z, slot, sh)
        self.set(-x, y, z, slot, sh)

    def paint(self, pred, slot, sh=0, j=0.0):
        for k in list(self.v):
            if pred(*k):
                self.set(*k, slot, sh, j)

    def flat(self):
        out = []
        for (x, y, z), (s, sh) in self.v.items():
            out += [x, y, z, SI[s], sh]
        return out


def dims(race, sex):
    R = dict(RACES[race])
    if sex == "f":
        R["waist"] = max(7, R["waist"] - 2)
        R["chest"] = max(9, R["chest"] - 2)
    R["race"], R["sex"] = race, sex
    R["hip"] = 3 + R["leg"]                         # низ торса
    R["top"] = R["hip"] + R["torso"] - 1            # верх торса
    R["z0"] = R["top"] + 1 - R.get("sink", 0)       # низ головы
    R["ez"] = R["z0"] + 4                           # ряд глаз
    R["c"] = R["chest"] // 2
    R["w"] = R["waist"] // 2
    return R


# ---------------------------------------------------------------- тело и одежда
def base_body(R, m, leg_slot, leg_sh, torso_slot, torso_sh, boot_slot, boot_sh, boot_top=2,
              torso_j=0.0, torso_shf=None):
    lw, hip, top, c, w = R["legw"], R["hip"], R["top"], R["c"], R["w"]
    # ступни/сапоги: носок вперёд, подошва темнее, отворот светлее
    m.sym(1, -3, 0, lw, 1, boot_top, boot_slot, boot_sh, 0.15, bevel=3,
          shf=lambda x, y, z: -2 if z == 0 else (1 if z == boot_top else 0))
    m.sym(1, -2, boot_top + 1, lw, 1, hip - 1, leg_slot, leg_sh, 0.2, bevel=1)
    # таз и грудь: скруглённые рёбра
    m.box(-w, -3, hip, w, 2, hip + 2, torso_slot, torso_sh, torso_j, bevel=1, shf=torso_shf)
    m.box(-c, -3, hip + 3, c, 2, top, torso_slot, torso_sh, torso_j, bevel=2, shf=torso_shf)
    m.box(-c + 1, -3, top, c - 1, 2, top, torso_slot, torso_sh + 1, torso_j, bevel=1)


def arms(R, m, upper, upper_sh, lower, lower_sh, hand, hand_sh, cuff=None, cuff_sh=0):
    """Руки: плечо и предплечье 2×3 от плеча вниз, кисть 3×3×3 на конце (одна часть для анимации)."""
    c, hip, top = R["c"], R["hip"], R["top"]
    mid = (hip + 4 + top) // 2
    for s in (-1, 1):
        xa, xb = sorted((s * (c + 1), s * (c + 2)))
        m.box(xa, -1, mid, xb, 1, top - 1, upper, upper_sh, 0.2, bevel=1)
        m.box(xa, -1, hip + 4, xb, 1, mid - 1, lower, lower_sh, 0.1, bevel=1)
        if cuff:
            m.box(xa, -1, hip + 4, xb, 1, hip + 4, cuff, cuff_sh, 0, bevel=1)
        ha, hb = sorted((s * (c + 1), s * (c + 3)))
        m.box(ha, -1, hip + 1, hb, 1, hip + 3, hand, hand_sh, 0.05, bevel=3)


def outfit_wanderer(R):
    m = SM(11)
    hip, top, c, w = R["hip"], R["top"], R["c"], R["w"]
    base_body(R, m, "cloth2", -3, "cloth2", 0, "leather", 0)
    arms(R, m, "cloth2", 0, "skin", 0, "skin", 0, "leather", -1)
    # жилет поверх рубахи: открыт спереди по центру
    m.paint(lambda x, y, z: hip + 2 <= z <= top - 1 and not (y == -3 and abs(x) <= 1), "cloth1", 0, 0.2)
    m.paint(lambda x, y, z: z == hip + 2 and y == -3 and abs(x) >= 2, "cloth1", -1)
    m.box(-1, -3, top - 1, 1, -3, top, "skin", 0)              # вырез ворота
    m.set(0, -3, top - 2, "skin", -1)
    m.sset(2, -3, top, "cloth2", 1)
    # пояс, пряжка, сумка
    m.paint(lambda x, y, z: z == hip + 1, "leather", -1)
    m.set(0, -4, hip + 1, "gold", 0)
    m.box(w - 2, -4, hip, w - 1, -4, hip + 1, "leather", 0)
    m.box(w - 2, -4, hip + 1, w - 1, -4, hip + 1, "leather", 1)
    return m


def outfit_mercenary(R):
    m = SM(12)
    hip, top, c, w = R["hip"], R["top"], R["c"], R["w"]
    base_body(R, m, "cloth1", -2, "cloth1", 0, "leather", -1, boot_top=min(4, hip - 2),
              torso_shf=lambda x, y, z: -1 if (z - hip) % 2 else 0)   # стёганка
    arms(R, m, "cloth1", -1, "cloth1", -1, "leather", -1, "leather", 1)
    # кожаная перевязь через грудь (спереди и сзади)
    span = top - (hip + 2)
    for i in range(span + 1):
        z = hip + 2 + i
        x = round(-c + 1 + (2 * c - 2) * i / max(1, span))
        for y in (-3, 2):
            for dx in (0, 1):
                if (x + dx, y, z) in m.v:
                    m.set(x + dx, y, z, "leather", 0)
    m.paint(lambda x, y, z: z == hip + 1, "leather", -1)
    m.set(0, -4, hip + 1, "metal", 1)
    # набедренные щитки
    m.sym(1, -3, hip - 2, R["legw"], -3, hip, "leather", 0, 0.1)
    # большой левый наплечник с заклёпками, правое плечо — стёганое
    m.box(-c - 2, -3, top - 2, -c + 1, 2, top + 1, "leather", 0, 0.1, bevel=2)
    m.box(-c - 2, -3, top - 2, -c + 1, 2, top - 2, "leather", -2, 0, bevel=2)
    for y in (-2, 1):
        m.set(-c - 3, y, top - 1, "metal", 1)
    return m


def outfit_guard(R):
    m = SM(13)
    hip, top, c, lw = R["hip"], R["top"], R["c"], R["legw"]
    chk = lambda x, y, z: -1 if (x + z) % 2 else -2          # кольчужная «шашечка»
    base_body(R, m, "metal", 0, "metal", 0, "metal", -1, torso_shf=chk)
    arms(R, m, "metal", -2, "metal", 0, "metal", 0, "metal", -1)
    m.paint(lambda x, y, z: 3 <= z < hip, "metal", 0)
    for k in list(m.v):
        x, y, z = k
        if 3 <= z < hip:
            m.set(x, y, z, "metal", chk(x, y, z))
    kz = 3 + R["leg"] // 2
    m.sym(1, -3, kz, lw, -3, kz, "metal", 1)                 # наколенники
    # кираса с рёбром жёсткости
    m.box(-c + 1, -4, hip + 3, c - 1, -4, top - 1, "metal", 0, 0, bevel=1)
    m.box(0, -4, hip + 3, 0, -4, top - 1, "metal", 1)
    m.box(-c + 1, 2, hip + 3, c - 1, 2, top - 1, "metal", -1)
    m.box(-c + 1, -3, top, c - 1, 2, top, "metal", 1, 0, bevel=1)   # горжет
    # пояс и табард
    m.paint(lambda x, y, z: z == hip + 1 or z == hip + 2 and y in (-3, 2), "leather", -1)
    m.set(0, -4, hip + 1, "gold", 0)
    for y in (-4, 3):
        m.box(-2, y, hip - 3, 2, y, hip + 2, "cloth1", 0, 0.15)
        m.box(-2, y, hip - 3, 2, y, hip - 3, "gold", -1)
    m.box(-1, -5, hip + 4, 1, -5, hip + 6, "cloth1", 0)       # герб на кирасе
    m.set(0, -5, hip + 5, "gold", 0)
    # наплечники
    for s in (-1, 1):
        x0, x1 = sorted((s * (c - 1), s * (c + 2)))
        m.box(x0, -3, top - 2, x1, 2, top + 1, "metal", 0, 0, bevel=2)
        m.box(x0, -3, top - 2, x1, 2, top - 2, "metal", -2, 0, bevel=2)
        m.box(x0, -3, top + 1, x1, 2, top + 1, "metal", 1, 0, bevel=2)
    return m


OUTFIT_FN = {"wanderer": outfit_wanderer, "mercenary": outfit_mercenary, "guard": outfit_guard}


# ---------------------------------------------------------------- голова
def head(R):
    m = SM(21)
    z0, ez = R["z0"], R["ez"]
    zt = z0 + 8
    m.box(-4, -4, z0, 4, 3, zt, "skin", 0, 0.08, bevel=2,
          shf=lambda x, y, z: -1 if z <= z0 + 1 else 0)
    f = -4
    # глаза: белок снаружи, радужка к переносице, бровь над глазом
    for s in (-1, 1):
        m.set(s * 3, f, ez, "white", 0)
        m.set(s * 2, f, ez, "eye", 0)
        m.set(s * 2, f, ez - 1, "skin", -1)                   # тень под глазом
        m.box(min(s * 2, s * 3), f, ez + 1, max(s * 2, s * 3), f, ez + 1, "hair", -1)
        if R["sex"] == "f":
            m.set(s * 3, f, ez + 1, "dark", 1)
    # нос
    m.set(0, f, ez, "skin", 0)
    if R.get("nose") == "big":
        m.box(-1, f - 1, ez - 2, 1, f - 1, ez - 1, "skin", 0, 0, bevel=3)
        m.set(0, f - 2, ez - 1, "skin", 0)
        m.box(-1, f - 1, ez - 2, 1, f - 1, ez - 2, "skin", -1, 0, bevel=3)
    else:
        m.set(0, f - 1, ez - 1, "skin", 0)
        m.set(0, f - 1, ez - 2, "skin", -1)
    # рот
    if R["sex"] == "f":
        m.box(-1, f, z0 + 1, 1, f, z0 + 1, "lip", 0)
    else:
        m.box(-1, f, z0 + 1, 1, f, z0 + 1, "skin", -3)
    # уши
    ears = R["ears"]
    for s in (-1, 1):
        if ears == "human":
            m.box(s * 5, -1, ez - 1, s * 5, 0, ez, "skin", 0)
            m.set(s * 5, -1, ez - 1, "skin", -1)
        elif ears == "elf":
            m.box(s * 5, -1, ez - 1, s * 5, 0, ez, "skin", 0)
            m.box(s * 6, 0, ez, s * 6, 1, ez + 1, "skin", 0)
            m.set(s * 7, 1, ez + 2, "skin", 0)
            m.set(s * 7, 2, ez + 3, "skin", 1)
        elif ears == "orc":
            m.box(s * 5, -1, ez - 1, s * 5, 0, ez + 1, "skin", 0)
            m.set(s * 6, 0, ez + 1, "skin", 0)
            m.set(s * 7, 0, ez + 2, "skin", -1)
    if R.get("face") == "orc":
        m.box(-3, f - 1, ez + 1, 3, f - 1, ez + 1, "skin", -1)      # надбровная дуга
        m.box(-3, f - 1, z0, 3, f - 1, z0 + 1, "skin", 0, 0, bevel=1)  # выдвинутая челюсть
        m.box(-1, f - 1, z0 + 1, 1, f - 1, z0 + 1, "skin", -3)
        for s in (-1, 1):
            m.box(s * 2, f - 2, z0 + 1, s * 2, f - 2, z0 + 2, "white", 0)   # клыки
        m.set(0, f - 1, ez - 1, "skin", -1)
    return m


def hair(R, style):
    m = SM(31)
    z0, ez = R["z0"], R["ez"]
    zt = z0 + 8
    if style == "bald":
        return m
    strand = lambda x, y, z: 0 if (x + z) % 2 else -1        # пряди
    if style == "mohawk":
        m.box(-3, -3, zt, 3, 3, zt, "hair", -3, 0.3, bevel=1)   # бритая макушка
        m.sym(4, -2, ez + 1, 4, 2, zt - 1, "hair", -3, 0.3)   # бритые виски
        for y in range(-3, 5):                                  # гребень с шипами
            hgt = 2 + (y % 2 == 0) + (-1 <= y <= 2)
            m.box(0, y, zt + 1, 0, y, zt + hgt, "hair", 0, 0.15)
            m.sset(1, y, zt + 1, "hair", -1)
        m.box(-1, 4, ez, 1, 4, zt, "hair", -1, 0.2)
        return m
    # общая «шапка» волос
    slick = style == "ponytail"
    m.box(-4, -4, zt + 1, 4, 3, zt + 1, "hair", 1, 0.25, bevel=1)
    m.box(-4, -4, zt, 4, 3, zt, "hair", 0, 0.25, bevel=1)
    m.sym(5, -1, ez + 1, 5, 3, zt - 1, "hair", -1, 0.2, shf=strand)
    m.sym(5, -2, ez + 2, 5, -2, zt - 1, "hair", -1, 0.2)
    m.box(-4, 4, ez, 4, 4, zt, "hair", -1, 0.2, bevel=1, shf=strand)
    if not slick:
        m.box(-4, -5, zt, 4, -5, zt, "hair", 0, 0.2, bevel=1)
        m.box(-4, -5, zt - 1, -1, -5, zt - 1, "hair", -1, 0.2)   # косая чёлка
        m.set(-4, -5, zt - 2, "hair", -1)
        m.set(4, -5, zt - 1, "hair", -1)
    else:
        m.box(-3, -5, zt, 3, -5, zt, "hair", 0, 0.1)
    if style == "long":
        rng = random.Random(7)
        for x in range(-4, 5):
            bottom = z0 - 6 + rng.randint(0, 2) + (abs(x) // 3)
            m.box(x, 4, bottom, x, 4, ez - 1, "hair", -1, 0.2, shf=strand)
            m.box(x, 5, bottom + 2, x, 5, zt - 1, "hair", -2, 0.2, shf=strand)
            m.box(x, 3, bottom + 1, x, 3, z0 - 1, "hair", -2, 0.2)
        m.sym(5, -2, z0 + 1, 5, 3, ez, "hair", -1, 0.2, shf=strand)
        m.sym(5, -3, z0 + 2, 5, -3, ez + 3, "hair", 0, 0.2)
    elif style == "ponytail":
        m.box(-1, 5, ez + 2, 1, 5, ez + 3, "leather", 0)
        m.box(-1, 5, z0 - 3, 1, 6, ez + 1, "hair", -1, 0.25, bevel=1, shf=strand)
        m.box(0, 5, z0 - 5, 0, 6, z0 - 4, "hair", -1, 0.2)
    elif style == "braids":
        for s in (-1, 1):
            m.box(s * 5, -3, ez - 1, s * 5, -1, ez, "hair", 0, 0.2)
            for z in range(z0 - 6, ez - 1):
                m.set(s * 4, -4, z, "hair", 1 if z % 2 else -1)
            m.set(s * 4, -4, z0 - 7, "leather", 0)
            m.set(s * 4, -4, z0 - 8, "hair", 0)
    return m


def beard(R, style):
    m = SM(41)
    z0, ez = R["z0"], R["ez"]
    f = -4
    if style == "none":
        return m
    if style == "stubble":
        for x in range(-3, 4):
            for z in range(z0, z0 + 3):
                if not (abs(x) <= 1 and z == z0 + 1) and m.rng.random() < 0.55:
                    m.set(x, f, z, "hair", 0, 0.3)
        for y in range(-3, 0):
            for z in range(z0, ez):
                if m.rng.random() < 0.5:
                    m.sset(4, y, z, "hair", 0)
        return m
    if style in ("short", "full"):
        m.box(-2, f - 1, z0 - 1, 2, f - 1, z0 - 1, "hair", -1, 0.2)
        m.box(-3, f - 1, z0, 3, f - 1, z0 + 1, "hair", 0, 0.2)
        m.sym(2, f - 1, z0 + 2, 3, f - 1, z0 + 2, "hair", 0, 0.2)
        m.box(-1, f - 1, z0 + 1, 1, f - 1, z0 + 1, "skin", -3)   # рот в бороде
        m.box(-2, f - 1, z0 + 2, 2, f - 1, z0 + 2, "hair", 1)    # усы
        m.sym(4, -3, z0, 4, -1, ez - 1, "hair", -1, 0.2)         # бакенбарды
        m.sym(3, -4, z0, 3, -4, z0 + 2, "hair", -1, 0.2)
    if style == "full":
        for z, half in ((z0 - 2, 3), (z0 - 3, 3), (z0 - 4, 2), (z0 - 5, 2), (z0 - 6, 1)):
            m.box(-half, f - 1, z, half, f, z, "hair", 0, 0.2, shf=lambda x, y, zz: 0 if x % 2 else -1)
        m.box(-3, f - 1, z0 - 1, 3, f - 1, z0 - 1, "hair", 0, 0.2)
    if style == "mustache":
        m.box(-3, f - 1, z0 + 2, 3, f - 1, z0 + 2, "hair", 0, 0.1)
        m.sset(3, f - 1, z0 + 1, "hair", -1)
    if style == "goatee":
        m.box(-1, f - 1, z0 - 1, 1, f - 1, z0, "hair", 0, 0.2)
        m.box(-2, f - 1, z0 + 2, 2, f - 1, z0 + 2, "hair", 0)
    return m


def weapon(R, kind):
    m = SM(51)
    hip, c = R["hip"], R["c"]
    x = c + 2
    if kind == "sword":
        m.box(x, 0, hip - 1, x, 0, hip - 1, "gold", 0)
        m.box(x, 0, hip, x, 0, hip + 4, "leather", -1)
        m.box(x, -2, hip + 5, x, 2, hip + 5, "metal", -1)
        m.box(x, -1, hip + 6, x, 0, hip + 18, "metal", 1, shf=lambda a, y, z: 1 if y == -1 else -1)
        m.set(x, -1, hip + 19, "metal", 1)
    elif kind == "axe":
        m.box(x, 0, hip - 1, x, 0, hip + 10, "wood", 0, 0.2)
        m.box(x, -4, hip + 6, x, -1, hip + 9, "metal", 0, 0, bevel=1)
        m.box(x, -5, hip + 5, x, -5, hip + 10, "metal", 2)
        m.box(x, 1, hip + 7, x, 2, hip + 8, "metal", -1)
    elif kind == "staff":
        m.box(x, 0, hip - 7, x, 0, hip + 16, "wood", 0, 0.2)
        m.box(x, -1, hip + 16, x, 1, hip + 16, "gold", -1)
        for dy in (-1, 1):
            m.box(x, dy, hip + 17, x, dy, hip + 19, "gold", 0)
        m.box(x, 0, hip + 18, x, 0, hip + 19, "gem", 1)
    elif kind == "bow":
        for i in range(-12, 13):
            y = -1 - round(4 * (1 - (i / 12) ** 2))
            m.set(x, y, hip + 2 + i, "wood", 0)
            if abs(i) < 12:
                m.set(x, 0, hip + 2 + i, "white", -1)
    return m


# ---------------------------------------------------------------- сборка
def compose(race, sex, outfit, hair_style, beard_style, weapon_kind):
    R = dims(race, sex)
    out = {}
    for part in (OUTFIT_FN[outfit](R), head(R), hair(R, hair_style), beard(R, beard_style),
                 weapon(R, weapon_kind)):
        out.update(part.v)
    return out


def resolve(vox, pal):
    rgb = {s: hx(pal.get(s, DEFAULTS[s])) for s in SLOTS}
    m = Model("hero")
    for k, (s, sh) in vox.items():
        f = 1 + SHADE * sh
        m.v[k] = tuple(max(0, min(255, round(c * f))) for c in rgb[s])
    return m


SHOWCASE = [  # (имя, раса, пол, одежда, волосы, борода, оружие, палитра)
    ("human_wanderer", "human", "m", "wanderer", "short", "stubble", "sword", {}),
    ("human_guard_f", "human", "f", "guard", "braids", "none", "sword",
     {"hair": "#b5722f", "cloth1": "#34486e", "skin": "#e2b48c"}),
    ("elf_ranger", "elf", "f", "mercenary", "long", "none", "bow",
     {"hair": "#e8e0cc", "cloth1": "#3f5e3a", "skin": "#f0d2b4", "eye": "#5a8f4a"}),
    ("dwarf_guard", "dwarf", "m", "guard", "short", "full", "axe",
     {"hair": "#b5722f", "cloth1": "#8a2f2f", "skin": "#e0a882"}),
    ("orc_mercenary", "orc", "m", "mercenary", "mohawk", "none", "axe",
     {"hair": "#1c1714", "cloth1": "#5a4632", "skin": "#6f8f45", "eye": "#9a3030", "leather": "#4a3222"}),
    ("human_mage", "human", "m", "wanderer", "ponytail", "goatee", "staff",
     {"hair": "#e8e0cc", "cloth1": "#5b4a6e", "cloth2": "#7a6a4a", "skin": "#c98e62"}),
]


def main():
    data = {"slots": SLOTS, "defaults": DEFAULTS, "shade": SHADE, "scale": HS, "presets": PRESETS,
            "races": {k: v["label"] for k, v in RACES.items()}, "sexes": SEXES, "outfits": OUTFITS,
            "hairs": HAIRS, "beards": BEARDS, "weapons": WEAPONS, "parts": {}}
    P = data["parts"]
    for race in RACES:
        for sex in SEXES:
            R = dims(race, sex)
            key = f"{race}_{sex}"
            P[f"head/{key}"] = head(R).flat()
            for o, fn in OUTFIT_FN.items():
                P[f"body/{key}/{o}"] = fn(R).flat()
            for h in HAIRS:
                P[f"hair/{key}/{h}"] = hair(R, h).flat()
            for b in BEARDS:
                P[f"beard/{key}/{b}"] = beard(R, b).flat()
            for wpn in WEAPONS:
                P[f"weapon/{key}/{wpn}"] = weapon(R, wpn).flat()
    os.makedirs(os.path.join(ROOT, "build", "creator"), exist_ok=True)
    with open(os.path.join(ROOT, "build", "creator", "hero.json"), "w") as f:
        json.dump(data, f, separators=(",", ":"))

    vdir = os.path.join(ROOT, "assets", "vox", "hero")
    os.makedirs(vdir, exist_ok=True)
    objs, x = [], 0.0
    for name, race, sex, outfit, hs, bs, wk, pal in SHOWCASE:
        m = resolve(compose(race, sex, outfit, hs, bs, wk), pal)
        m.name = name
        write_vox(m, os.path.join(vdir, name + ".vox"))
        (x0, _, z0), (x1, _, z1) = m.bounds()
        w = (x1 - x0 + 1) * HS
        x += w / 2
        objs.append(scene_object(m, HS, (x, 0, 0), rot=-20))
        x += w / 2 + 0.35
        print(f"{name:16s} рост {z1 - z0 + 1} вокс ≈ {(z1 - z0 + 1) * HS:.2f} м, {len(m.v)} вокс")
    write_scene(os.path.join(ROOT, "build", "render", "heroes.json"), objs,
                camera={"mode": "ortho", "az": 25, "el": 10, "zoom": 0.98}, ground=True, bg="#4a5160")
    print("частей в редакторе:", len(P))


if __name__ == "__main__":
    main()
