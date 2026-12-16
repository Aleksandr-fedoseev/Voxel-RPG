"""Звери и монстры мира (стиль Cube World: крупные гладкие формы, чистые ступенчатые оттенки,
большие читаемые глаза). Каждая модель — части для анимации (как у героя и врагов):
torso, head, leg_l/leg_r (передние или единственные ноги), leg_bl/leg_br (задние), hand_l/hand_r
(крылья), tail.

python3 tools/voxel/creatures.py  ->  assets/models/<имя>.vox (части — объекты сцены MagicaVoxel)
                                     + assets/models/<имя>.rig.json (суставы и иерархия),
                                     build/render/creatures.json (превью).
Скрипт даёт ОСНОВУ модели. Если модель потом доработана руками в Goxel/MagicaVoxel, её .vox —
исходник: скрипт для неё больше не запускать (или запускать с --only другим именем).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from voxlib import Model, mix, write_scene, scene_object, write_vox_parts  # noqa: E402
import export_game as EG  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class Creature:
    """Набор частей: имя -> (родитель, сустав, модель). Координаты вокселей — общие для всей модели."""

    def __init__(self, name, scale):
        self.name, self.scale = name, scale
        self.parts = {}

    def part(self, name, parent, pivot):
        m = Model(f"{self.name}_{name}")
        self.parts[name] = (parent, pivot, m)
        return m

    def merged(self):
        m = Model(self.name)
        for _, _, p in self.parts.values():
            m.merge(p)
        return m

    def save(self, folder):
        """.vox со всеми частями + .rig.json: масштаб, порядок частей (родитель раньше ребёнка), суставы."""
        write_vox_parts([(n, m) for n, (_, _, m) in self.parts.items()], os.path.join(folder, f"{self.name}.vox"))
        (_, _, _), (_, _, z1) = self.merged().bounds()
        rig = {"scale": self.scale, "top": z1 + 1,
               "parts": [{"name": n, "parent": par, "pivot": [round(v, 3) for v in piv]}
                         for n, (par, piv, _) in self.parts.items()]}
        with open(os.path.join(folder, f"{self.name}.rig.json"), "w") as f:
            json.dump(rig, f, ensure_ascii=False, indent=1)


def grad(lo, hi, z0, z1):
    """Цвет по высоте: снизу lo, сверху hi — 4 чистые ступени, без шума."""
    def f(x, y, z):
        t = (z - z0) / max(1, z1 - z0)
        return mix(lo, hi, round(t * 3) / 3)
    return f


# ---------------------------------------------------------------- падальщик
def scavenger():
    """Падальщик — крупная нелетающая птица (как «равнинный бегун» в MMO): яйцевидное тело,
    длинная шея, крепкий клюв, красный гребень, сильные ноги с коленом назад, хвост-веер."""
    c = Creature("scavenger", 0.06)
    FEATHER, FEATHER_D, BELLY = "#8f6a45", "#5e4330", "#d8c09a"
    LEG, CLAW, BEAK, BEAK_D = "#e0a842", "#6b5030", "#f0b840", "#b87a28"
    CREST, EYE_W, EYE = "#c8402e", "#f4efe4", "#1d1a1c"
    for s, name in ((1, "leg_l"), (-1, "leg_r")):
        x = s * 3
        leg = c.part(name, "root", (x + 0.5, 0.5, 11))
        leg.ellipsoid(x, 0.5, 10, 1.6, 1.8, 2.2, FEATHER)                 # бедро в перьях
        leg.box(x, 1, 3, x + (1 if s > 0 else -1), 2, 8, LEG)            # голень (колено назад)
        leg.box(x, 0, 2, x + (1 if s > 0 else -1), 1, 2, LEG)
        for dx in (-1, 0, 1):                                            # три пальца вперёд
            leg.box(x + dx, -3, 0, x + dx, 1, 0, LEG)
            leg.set(x + dx, -4, 0, CLAW)
        leg.box(x, 2, 0, x, 3, 0, LEG)                                   # задний палец
    body = c.part("torso", "root", (0.5, 0.5, 11))
    body.ellipsoid(0, 1, 15, 5.5, 7.5, 5.2, FEATHER)
    body.paint(lambda x, y, z: z <= 14 and y <= 3 and abs(x) <= 4, BELLY)  # светлое брюхо
    body.paint(lambda x, y, z: z >= 19 and y >= -2, FEATHER_D)            # тёмная спина
    for i, x in enumerate(range(-3, 4)):                                  # хвост-веер
        h = 6 - abs(x)
        for z in range(16, 16 + h):
            body.set(x, 8 + (z - 16) // 3, z, FEATHER_D if z < 15 + h else BELLY)
    for s, name in ((1, "hand_l"), (-1, "hand_r")):                      # короткие крылья
        w = c.part(name, "torso", (s * 5 + 0.5, -1.5, 17))
        w.ellipsoid(s * 6, 1.5, 15.5, 1.2, 4.2, 2.8, FEATHER_D)
        w.box(s * 6, 4, 14, s * 6, 5, 14, BELLY)
    head = c.part("head", "torso", (0.5, -4.5, 18))
    head.ellipsoid(0, -5, 18.5, 3.6, 3.2, 2.8, BELLY)                     # пушистый воротник
    head.line((0, -6, 19), (0, -8, 26), BELLY, r=1.3)                     # шея
    head.ellipsoid(0, -8.5, 28, 2.6, 3.2, 2.4, FEATHER)                   # голова
    head.box(-1, -14, 27, 1, -11, 28, BEAK)                              # клюв
    head.box(-1, -14, 27, 1, -12, 27, BEAK_D)
    head.set(0, -15, 27, BEAK_D)                                         # крючок
    for s in (-1, 1):                                                    # большие глаза по бокам
        head.box(s * 3, -10, 28, s * 3, -9, 29, EYE_W)
        head.set(s * 3, -10, 28, EYE)
        head.set(s * 3, -10, 29, EYE)
    for y, h in ((-9, 3), (-8, 4), (-7, 3), (-6, 2)):                    # гребень
        head.box(0, y, 30, 0, y, 30 + h - 1, CREST)
    return c


# ---------------------------------------------------------------- кабан
def boar():
    """Кабан — коренастый, с горбом и щетиной по хребту, крупная клиновидная голова с пятачком
    и клыками; короткие толстые ноги под телом. Бьёт тараном с разбега."""
    c = Creature("boar", 0.06)
    FUR, FUR_D, BELLY = "#6e4a33", "#41291d", "#93704f"
    HOOF, SNOUT, NOSE, TUSK = "#2e2626", "#c48c76", "#4a2a26", "#f2ead8"
    EYE, EAR = "#1a1416", "#4e3224"
    for (sx, sy, name) in ((1, -5, "leg_l"), (-1, -5, "leg_r"), (1, 6, "leg_bl"), (-1, 6, "leg_br")):
        x0, x1 = sorted((sx * 1, sx * 4))
        leg = c.part(name, "root", ((x0 + x1 + 1) / 2, sy + 0.5, 5))
        leg.box(x0, sy - 1, 2, x1, sy + 2, 5, FUR_D)
        leg.box(x0, sy - 1, 0, x1, sy + 2, 1, HOOF)
    body = c.part("torso", "root", (0.5, 0.5, 5))
    body.ellipsoid(0, 1, 10, 6.0, 9.5, 5.0, FUR)
    body.ellipsoid(0, -3, 12, 5.8, 6.0, 5.2, FUR, keep=True)             # горб на плечах
    body.paint(lambda x, y, z: z <= 7, BELLY)                           # светлое брюхо
    body.paint(lambda x, y, z: z >= 15, FUR_D)                          # тёмный хребет
    for y in range(-7, 8):                                               # щетина по хребту
        top = max(z for (x, yy, z) in body.v if x == 0 and yy == y)
        body.set(0, y, top + 1, FUR_D)
        if y % 2 == 0 and y < 3:
            body.set(0, y, top + 2, FUR_D)
    body.line((0, 10, 11), (0, 11, 13), FUR_D)                           # хвостик
    body.set(1, 11, 13, FUR_D)
    head = c.part("head", "torso", (0.5, -8.5, 10))
    head.ellipsoid(0, -12, 10, 4.8, 4.8, 4.6, FUR)
    head.box(-4, -16, 6, 4, -13, 10, FUR)                               # клин морды
    head.paint(lambda x, y, z: z >= 13, FUR_D)
    head.box(-3, -19, 6, 3, -17, 9, SNOUT)                               # пятачок
    head.box(-2, -19, 8, -1, -19, 8, NOSE)
    head.box(1, -19, 8, 2, -19, 8, NOSE)
    for s in (-1, 1):
        head.box(s * 4, -18, 7, s * 4, -18, 8, TUSK)                    # клыки вверх и наружу
        head.set(s * 5, -18, 9, TUSK)
        head.set(s * 5, -17, 10, TUSK)
        head.box(s * 3, -15, 11, s * 3, -15, 12, EYE)                   # глаза
        head.set(s * 3, -15, 12, "#e8d8c0")                              # блик
        head.box(s * 4, -11, 14, s * 4, -9, 15, EAR)                     # уши торчком назад
        head.set(s * 4, -9, 16, EAR)
    return c


def main():
    out = os.path.join(ROOT, "assets", "models")
    os.makedirs(out, exist_ok=True)
    creatures = [scavenger(), boar()]
    objs, x = [], 0.0
    hero = EG.hero_model()
    hm = Model("hero")
    for p in hero["parts"]:
        if p["name"] == "weapon":
            continue
        v = p["voxels"]
        for i in range(0, len(v), 6):
            hm.v[(v[i], v[i + 1], v[i + 2])] = tuple(v[i + 3:i + 6])
    objs.append(scene_object(hm, hero["scale"], (x, 0, 0), rot=-25))
    x += 1.6
    for cr in creatures:
        cr.save(out)
        m = cr.merged()
        (x0, _, z0), (x1, _, z1) = m.bounds()
        w = (x1 - x0 + 1) * cr.scale
        objs.append(scene_object(m, cr.scale, (x + w / 2, 0, 0), rot=-35))
        x += w + 0.9
        print(f"{cr.name:10s} высота {(z1 - z0 + 1) * cr.scale:.2f} м, {len(m.v)} вокс")
    write_scene(os.path.join(ROOT, "build", "render", "creatures.json"), objs,
                camera={"mode": "ortho", "az": 30, "el": 12, "zoom": 1.0}, ground=True, bg="#4a5160")


if __name__ == "__main__":
    main()
