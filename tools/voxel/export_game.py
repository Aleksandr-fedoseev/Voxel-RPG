"""Экспорт моделей и арены в формат игры: assets/game/*.json.

Модель: {"scale": м/воксель, "parts": [{"name", "parent", "pivot": [x,y,z], "voxels": [x,y,z,r,g,b,…]}]}
Координаты — воксельные (x вправо, y назад, z вверх, модель смотрит в −y; куб вокселя [x, x+1]).
Игра переводит их в Bevy: (x, z, −y) × scale. Pivot — точка вращения части (сустав).
Оружие у всех — в правой руке героя (x зеркалится, чтобы рука была анатомически правой).

python3 tools/voxel/export_game.py
"""
import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
import characters  # noqa: E402
import enemies as E  # noqa: E402
import hero as H  # noqa: E402
import starter_assets as SA  # noqa: E402
import troll as T  # noqa: E402
from voxlib import Model, hx, vnoise  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "assets", "game")


def bounds(vox):
    xs, ys, zs = zip(*vox)
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


def center_xy(vox):
    (x0, y0, _), (x1, y1, _) = bounds(vox)
    return (x0 + x1 + 1) / 2, (y0 + y1 + 1) / 2


def flat_rgb(vox):
    out = []
    for (x, y, z), c in vox.items():
        out += [x, y, z, *c]
    return out


def part(name, parent, pivot, vox):
    return {"name": name, "parent": parent, "pivot": [round(p, 3) for p in pivot], "voxels": flat_rgb(vox)}


def mirror(vox):
    """Зеркало по x вокруг центра вокселя 0 (куб [x, x+1] → [−x, −x+1])."""
    return {(-x, y, z): c for (x, y, z), c in vox.items()}


# ---------------------------------------------------------------- герой
def hero_model(race="human", sex="m", outfit="wanderer", hair="short", beard="short", weapon="sword", pal=None):
    R = H.dims(race, sex)
    rgb = {s: hx((pal or {}).get(s, H.DEFAULTS[s])) for s in H.SLOTS}

    def col(v):
        return {k: tuple(max(0, min(255, round(c * (1 + H.SHADE * sh)))) for c in rgb[s])
                for k, (s, sh) in v.items()}

    body = col(H.OUTFIT_FN[outfit](R).v)
    headv = {}
    for m in (H.head(R), H.hair(R, hair), H.beard(R, beard)):
        headv.update(col(m.v))
    wpn = col(H.weapon(R, weapon).v)
    c, hip, hz = R["c"], R["hip"], H.hand_z(R)
    groups = {"leg_l": {}, "leg_r": {}, "torso": {}, "hand_l": {}, "hand_r": {}}
    for (x, y, z), cc in body.items():
        if abs(x) >= c + 2 and hz <= z <= hz + 3:
            g = "hand_r" if x > 0 else "hand_l"
        elif z < hip:
            g = "leg_r" if x > 0 else "leg_l"   # после зеркала правая нога тоже окажется на −X
        else:
            g = "torso"
        groups[g][(x, y, z)] = cc
    # зеркалим: оружие в анатомически правой руке
    # исходная «hand_r» (x>0) держит оружие; после зеркала она на −X — анатомически правая
    groups = {k: mirror(v) for k, v in groups.items()}
    headv, wpn = mirror(headv), mirror(wpn)
    parts = []
    for leg in ("leg_l", "leg_r"):
        cx, cy = center_xy(groups[leg])
        parts.append(part(leg, "root", (cx, cy, hip), groups[leg]))
    parts.append(part("torso", "root", (0.5, 0.0, hip), groups["torso"]))
    parts.append(part("head", "torso", (0.5, 0.0, R["z0"]), headv))
    hand_piv = {}
    for hnd in ("hand_l", "hand_r"):
        cx, cy = center_xy(groups[hnd])
        hand_piv[hnd] = (cx, cy, hz + 2)
        parts.append(part(hnd, "torso", hand_piv[hnd], groups[hnd]))
    parts.append(part("weapon", "hand_r", hand_piv["hand_r"], wpn))
    return {"scale": H.HS, "parts": parts,
            "shoulder_r": [-(c + 1) + 0.5, 0.0, R["top"] - 1], "top": R["top"] + 10}


# ---------------------------------------------------------------- враги из «Char»
def char_model(ch, scale, hip_z):
    parts = []
    piv = {}
    for name in ("leg_l", "leg_r", "torso", "head", "hand_l", "hand_r", "weapon"):
        m = ch.parts.get(name)
        if not m or not m.v:
            continue
        (x0, y0, z0), (x1, y1, z1) = bounds(m.v)
        cx, cy = (x0 + x1 + 1) / 2, (y0 + y1 + 1) / 2
        if name.startswith("leg"):
            p, parent = (cx, cy, z1 + 1), "root"
        elif name == "torso":
            p, parent = (cx, cy, hip_z), "root"
        elif name == "head":
            p, parent = (cx, cy, z0), "torso"
        elif name.startswith("hand"):
            p, parent = (cx, cy, (z0 + z1 + 1) / 2), "torso"
        else:
            p, parent = piv["hand_r"], "hand_r"
        piv[name] = p
        parts.append(part(name, parent, p, m.v))
    return {"scale": scale, "parts": parts}


def enemy_v3_model(spec):
    groups = {k: mirror(v) for k, v in spec["parts"].items()}
    hip, top, z0, hz, c = spec["hip"], spec["top"], spec["z0"], spec["hz"], spec["c"]
    parts = []
    for leg in ("leg_l", "leg_r"):
        cx, cy = center_xy(groups[leg])
        parts.append(part(leg, "root", (cx, cy, hip), groups[leg]))
    parts.append(part("torso", "root", (0.5, 0.0, hip), groups["torso"]))
    parts.append(part("head", "torso", (0.5, 0.0, z0), groups["head"]))
    hand_piv = {}
    for hnd in ("hand_l", "hand_r"):
        cx, cy = center_xy(groups[hnd])
        hand_piv[hnd] = (cx, cy, hz + 2)
        parts.append(part(hnd, "torso", hand_piv[hnd], groups[hnd]))
    parts.append(part("weapon", "hand_r", hand_piv["hand_r"], groups["weapon"]))
    return {"scale": H.HS, "parts": parts,
            "shoulder_r": [-(c + 1) + 0.5, 0.0, top - 1], "top": top + 10}


def goblin_model():
    return enemy_v3_model(E.goblin_spec())


def goblin_brute_model():
    return enemy_v3_model(E.goblin_brute_spec())


def skeleton_model():
    return enemy_v3_model(E.skeleton_spec())


def troll_model():
    ms = T.build()
    parts = []
    piv = {}
    order = [("leg_l", "root"), ("leg_r", "root"), ("torso", "root"), ("head", "torso"),
             ("arm_l", "torso"), ("arm_r", "torso"), ("weapon", "arm_r")]
    for name, parent in order:
        m = ms.get(name)
        if m is None:
            continue
        (x0, y0, z0), (x1, y1, z1) = bounds(m.v)
        cx, cy = (x0 + x1 + 1) / 2, (y0 + y1 + 1) / 2
        if name.startswith("leg"):
            p = (cx, cy, z1 + 1)
        elif name == "torso":
            p = (cx, cy, z0)
        elif name == "head":
            p = (cx, cy, z0)
        elif name.startswith("arm"):
            p = (cx, cy, z1)
        else:
            p = piv["arm_r"]
        piv[name] = p
        parts.append(part(name, parent, p, m.v))
    return {"scale": T.VS, "parts": parts}


# ---------------------------------------------------------------- арена
W = D = 72
BLOCK = 0.5


def arena_height(x, y):
    cx, cy = W / 2, D / 2
    r = math.hypot(x - cx, y - cy)
    h = 4.0
    h += max(0.0, r - 15) * 0.45                                  # холмы по краю
    h += (vnoise(x / 7, y / 7, 3) - 0.5) * 2.2 * min(1.0, max(0.0, (r - 9) / 6))
    h += (vnoise(x / 3, y / 3, 8) - 0.5) * 0.8 * min(1.0, max(0.0, (r - 12) / 4))
    return max(2, min(14, round(h)))


# Палитра земли (как в Cube World: насыщенно, плавные зоны вместо шума между блоками).
G_DEEP, G_MID, G_LIGHT, G_DRY = "#3f8f2c", "#5bb337", "#86c941", "#b4c94e"
TRAMPLED, PATH_C, PATH_EDGE = "#8fae4a", "#c79b62", "#a9a35a"
SOIL, SOIL_D, ROCK_C = "#8a5b38", "#6e4630", "#7d7a78"


def lerp_c(a, b, t):
    a, b = hx(a), hx(b)
    t = max(0.0, min(1.0, t))
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def ramp(stops, t):
    """Цвет по шкале [(t, цвет), ...]."""
    t = max(stops[0][0], min(stops[-1][0], t))
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t <= t1:
            return lerp_c(c0, c1, (t - t0) / max(1e-6, t1 - t0))
    return hx(stops[-1][1])


def path_dist(x, y):
    """Расстояние до извилистой тропы: от края арены (снизу) к центральной поляне."""
    best = 1e9
    for i in range(0, 41):
        t = i / 40
        py = t * (D / 2 - 4) + 1
        px = W / 2 + math.sin(t * 3.2 + 0.6) * 9 * (1 - t) + (t ** 2) * 2
        best = min(best, math.hypot(x - px, y - py))
    return best


def ground_color(x, y, h):
    """Верх блока: зоны травы (крупный шум), светлее на высоте, вытоптанная поляна, тропа."""
    zone = vnoise(x / 13, y / 13, 21) * 0.75 + vnoise(x / 5, y / 5, 22) * 0.25
    c = ramp([(0.15, G_DEEP), (0.45, G_MID), (0.7, G_LIGHT), (0.9, G_DRY)], zone + (h - 4) * 0.035)
    r = math.hypot(x - W / 2, y - D / 2)
    worn = max(0.0, 1 - (r - 3.5) / 4.5) * (0.75 + 0.35 * vnoise(x / 2.2, y / 2.2, 4))
    if worn > 0:
        c = tuple(round(a + (b - a) * min(1, worn)) for a, b in zip(c, hx(TRAMPLED)))
    d = path_dist(x, y) + (vnoise(x / 2, y / 2, 9) - 0.5) * 1.4
    if d < 1.4:
        c = hx(PATH_C) if r > 5 or d < 0.9 else lerp_c(PATH_C, TRAMPLED, 0.4)
    elif d < 2.3:
        c = lerp_c(PATH_EDGE, "#%02x%02x%02x" % c, (d - 1.4) / 0.9)
    # едва заметная плавная рябь (не случайный шум между соседями)
    k = 1 + (vnoise(x / 1.7, y / 1.7, 31) - 0.5) * 0.06
    return tuple(max(0, min(255, round(v * k))) for v in c)


def arena():
    hm = [[arena_height(x, y) for x in range(W)] for y in range(D)]
    vox = {}
    for y in range(D):
        for x in range(W):
            h = hm[y][x]
            lo = min([h] + [hm[yy][xx] for xx, yy in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                            if 0 <= xx < W and 0 <= yy < D])
            for z in range(max(0, lo - 1), h + 1):
                if z == h:
                    cc = ground_color(x, y, h)
                elif z >= h - 2:
                    cc = lerp_c(SOIL, SOIL_D, (h - z) / 2)    # слой земли под дёрном
                else:
                    cc = lerp_c(ROCK_C, SOIL_D, vnoise(x / 3, z / 2, 17) * 0.5)
                vox[(x, y, z)] = cc
    rng = random.Random(5)
    props_models = {"oak": SA.oak(), "pine": SA.pine(), "rock": SA.rock(31), "hut": SA.hut(),
                    "fire": SA.campfire()[0]}
    props = []

    def top(bx, by):
        return [(bx + 0.5) * BLOCK, (by + 0.5) * BLOCK, (hm[by][bx] + 1) * BLOCK]

    for i in range(46):
        a = rng.uniform(0, math.tau)
        r = rng.uniform(16, 33)
        bx, by = int(W / 2 + math.cos(a) * r), int(D / 2 + math.sin(a) * r)
        if 1 <= bx < W - 1 and 1 <= by < D - 1 and path_dist(bx, by) > 3:
            props.append({"model": rng.choice(["pine", "pine", "oak", "rock"]), "pos": top(bx, by),
                          "rot": rng.uniform(0, 360)})
    props.append({"model": "hut", "pos": top(W // 2 + 10, D // 2 + 13), "rot": 200})
    props.append({"model": "fire", "pos": top(W // 2 + 6, D // 2 + 8), "rot": 0})
    for i in range(10):
        a = rng.uniform(0, math.tau)
        r = rng.uniform(8, 14)
        bx, by = int(W / 2 + math.cos(a) * r), int(D / 2 + math.sin(a) * r)
        if path_dist(bx, by) < 2.5:
            continue
        props.append({"model": "rock", "pos": top(bx, by), "rot": rng.uniform(0, 360)})
    return {"block": BLOCK, "w": W, "d": D, "heights": [h for row in hm for h in row],
            "voxels": flat_rgb(vox),
            "prop_scale": SA.S,
            "models": {k: flat_rgb(m.v) for k, m in props_models.items()},
            "props": props}


def main():
    os.makedirs(OUT, exist_ok=True)
    data = {"hero": hero_model(), "goblin": goblin_model(), "goblin_brute": goblin_brute_model(),
            "skeleton": skeleton_model(), "troll": troll_model()}
    for name, m in data.items():
        with open(os.path.join(OUT, name + ".json"), "w") as f:
            json.dump(m, f, separators=(",", ":"))
        n = sum(len(p["voxels"]) // 6 for p in m["parts"])
        print(f"{name:7s} частей {len(m['parts'])}, вокселей {n}")
    a = arena()
    with open(os.path.join(OUT, "arena.json"), "w") as f:
        json.dump(a, f, separators=(",", ":"))
    print(f"арена {W}×{D} блоков, вокселей {len(a['voxels']) // 6}, пропсов {len(a['props'])}")


if __name__ == "__main__":
    main()
