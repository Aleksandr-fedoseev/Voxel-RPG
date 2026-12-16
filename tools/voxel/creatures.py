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
from voxlib import Model, hx, mix, write_scene, scene_object, write_vox_parts  # noqa: E402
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


# ---------------------------------------------------------------- приёмы детализации (как в Veloren)
def plates(m, cx, cy, cz, cols, size=3):
    """Перья/чешуя внахлёст: поверхность делится на ряды пластин вдоль тела (y), ряды смещены по
    кругу через один; в пластине передний край тёмный, задний — светлый. cols — тёмный…светлый."""
    import math
    surf = [k for k in m.v if any((k[0] + dx, k[1] + dy, k[2] + dz) not in m.v
                                  for dx, dy, dz in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)))]
    for (x, y, z) in surf:
        band = int((math.atan2(z - cz, x - cx) + math.pi) / (math.pi / 5))
        off = (band % 2) * (size / 2)
        t = ((y - cy + off) % size) / (size - 1)
        m.v[(x, y, z)] = hx(cols[min(len(cols) - 1, int(t * len(cols)))])


def spike(m, p, d, n, cols):
    """Пучок-шип: n вокселей из точки p по направлению d (целые шаги), от тёмного основания к светлому кончику."""
    for i in range(n):
        q = (round(p[0] + d[0] * i), round(p[1] + d[1] * i), round(p[2] + d[2] * i))
        m.v[q] = hx(cols[min(len(cols) - 1, i * len(cols) // max(1, n))])


# ---------------------------------------------------------------- падальщик
def scavenger():
    """Падальщик v2 (как Axebeak в Veloren): пухлое горизонтальное тело в перьях внахлёст, короткая
    толстая шея с воротником-шипами, крупная голова, мощный крючковатый клюв, хохолок, хвост-веер,
    сильные ноги с крупными когтистыми ступнями. Рост ~1.7 м."""
    c = Creature("scavenger", 0.06)
    BODY = ["#6e3f24", "#8f5530", "#ad6c3c", "#c98c52"]        # тёмный → светлый (кончики)
    DARK = ["#4a2a1a", "#6e3f24", "#8f5530"]
    BELLY = ["#b98a5a", "#d3a974", "#e6c495"]
    TIP = ["#8f5530", "#c98c52", "#e9c07a"]
    LEG, LEG_D, CLAW = "#c9a65e", "#9c7d40", "#3c3430"
    BEAK, BEAK_D, BEAK_T = "#ead9ae", "#c4ad7c", "#6e5a44"
    EYE_W, EYE, GLINT = "#f2ead2", "#1a1416", "#ffffff"
    CREST = ["#9c2e22", "#c8402e", "#e8683e"]
    for s, name in ((1, "leg_l"), (-1, "leg_r")):
        x = s * 3
        leg = c.part(name, "root", (x + 0.5, 1.5, 11))
        leg.ellipsoid(x, 1.5, 10, 2.2, 2.6, 2.8, BODY[1])               # бедро в перьях
        plates(leg, x, 1.5, 10, DARK, 2)
        leg.box(x, 2, 4, x + s, 3, 8, LEG)                              # голень (колено назад)
        leg.box(x, 2, 4, x + s, 2, 8, LEG_D)                            # чешуйки спереди
        leg.box(x, 1, 2, x + s, 2, 3, LEG)
        for dx in (-1, 0, 1):                                           # три пальца вперёд
            leg.box(x + dx, -2, 0, x + dx, 2, 1, LEG)
            leg.set(x + dx, -2, 1, LEG_D)
            leg.box(x + dx, -3, 0, x + dx, -3, 0, CLAW)
        leg.box(x, 3, 0, x, 4, 0, LEG)                                  # задний палец
        leg.set(x, 5, 0, CLAW)
    body = c.part("torso", "root", (0.5, 1.5, 11))
    body.ellipsoid(0, 2, 15, 6.0, 8.0, 5.6, BODY[1])
    body.ellipsoid(0, -2, 13.5, 4.5, 4.5, 3.6, BELLY[1], keep=False)    # грудь
    plates(body, 0, 2, 15, BODY, 3)
    body.paint(lambda x, y, z: z <= 12 or (y <= -1 and z <= 15 and abs(x) <= 3), BELLY[1])
    plates_belly = {k: v for k, v in body.v.items() if v == hx(BELLY[1])}
    for (x, y, z) in plates_belly:                                      # пушистое брюхо — светлые пятнышки
        if (x + y * 2 + z) % 4 == 0:
            body.v[(x, y, z)] = hx(BELLY[2])
    for i, x in enumerate(range(-4, 5)):                                # хвост-веер из длинных перьев
        n = 7 - abs(x) // 2
        spike(body, (x, 9, 17), (x * 0.25, 0.6, 1.0), n, TIP)
    for x in (-5, 5):
        spike(body, (x, 6, 18), (x * 0.1, 0.8, 0.5), 3, TIP)
    for y in range(-3, 7, 2):                                           # гребень перьев по спине
        spike(body, (0, y, 20), (0, 0.6, 1.0), 2, DARK)
    for s, name in ((1, "hand_l"), (-1, "hand_r")):                     # крылья — пластины с перьями
        w = c.part(name, "torso", (s * 6 + 0.5, -1.5, 17))
        w.ellipsoid(s * 6.5, 2, 15.5, 1.3, 4.8, 3.0, DARK[1])
        plates(w, s * 6.5, 2, 15.5, DARK, 2)
        for k in range(3):
            spike(w, (s * 6.5, 5 + k, 14 + k), (0, 1, -0.3), 3, TIP)
    head = c.part("head", "torso", (0.5, -4.5, 18))
    head.line((0, -4, 17), (0, -7, 23), BODY[1], r=2.1)                 # толстая шея
    plates(head, 0, -5, 20, BODY, 2)
    for a in range(0, 360, 36):                                         # воротник-шипы
        import math
        dx, dz = math.cos(math.radians(a)), math.sin(math.radians(a))
        spike(head, (dx * 2.5, -4, 19 + dz * 2.5), (dx * 0.8, 0.8, dz * 0.8 + 0.2), 3, TIP)
    head.ellipsoid(0, -8.5, 25, 3.3, 3.8, 3.0, BODY[2])                 # крупная голова
    plates(head, 0, -8.5, 25, BODY[1:], 2)
    # мощный крючковатый клюв: высокий у основания, сужается и загибается вниз
    for y, (zlo, zhi, w) in zip(range(-12, -18, -1), ((22, 26, 2), (22, 26, 2), (22, 25, 1), (22, 25, 1), (21, 24, 1), (20, 23, 0))):
        head.box(-w, y, zlo, w, y, zhi, BEAK)
        head.box(-w, y, zlo, w, y, zlo, BEAK_D)                         # нижний край темнее
    head.box(0, -18, 19, 0, -18, 22, BEAK_T)                            # крюк
    head.set(0, -17, 19, BEAK_T)
    head.box(-1, -14, 23, 1, -12, 23, BEAK_D)                           # линия рта
    for s in (-1, 1):                                                   # глаза: светлое кольцо, зрачок, блик
        head.box(s * 3, -10, 25, s * 3, -9, 27, EYE_W)
        head.box(s * 3, -10, 25, s * 3, -10, 26, EYE)
        head.set(s * 3, -10, 26, GLINT)
        head.box(s * 3, -11, 27, s * 3, -9, 27, DARK[0])                # хмурая бровь
    for k, y in enumerate(range(-9, -3)):                               # хохолок назад
        spike(head, (0, y, 28), (0, 0.7, 1.0), 2 + (k % 3), CREST)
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
