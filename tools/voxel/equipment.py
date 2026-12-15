"""Видимая экипировка героя (W5) -> assets/game/equipment.json и сцена превью hero_v6.json.

Формат assets/game/equipment.json:
{"scale": 0.07, "items": {"id": {"attach": "head|torso|hand_l|hand_r", "voxels": [x,y,z,r,g,b,...]}}}

Координаты вокселей заданы относительно точки сустава (pivot) части в hero.json:
- ось симметрии X проходит через центр вокселя x = 0 (как в hero.json, где pivot.x = 0.5);
- лицо/грудь смотрят в -Y, спина в +Y, ось Z вверх (z = 0 на уровне pivot.z части).

python3 tools/voxel/equipment.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import export_game as EG  # noqa: E402
import hero as H  # noqa: E402
from voxlib import Model, hx, write_scene  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SCALE = H.HS  # 0.07 м

# Чистые ступенчатые палитры в тоне «Готики» (как у hero.py)
LEATHER = ["#472f1e", "#5b3d27", "#6f4c32", "#845d3f", "#9a704f"]
IRON = ["#535a63", "#69727d", "#818b97", "#9ba6b3", "#b6c0cc"]
GOLD = ["#8f6a1c", "#b08426", "#d4a23a", "#f0c254"]
HOOD_CLOTH = ["#2d4732", "#3a5a3f", "#496f4e", "#5b8560"]
CLOAK_CLOTH = ["#4d2323", "#642e2e", "#7d3a3a", "#964848"]
CHAIN = ["#5c636c", "#747d87", "#8c96a1"]


def ramp(pal, t):
    i = int(round(max(0.0, min(1.0, t)) * (len(pal) - 1)))
    return hx(pal[i])


def box(m, x0, y0, z0, x1, y1, z1, pal, t0=0.3, t1=0.85, bevel=0):
    xa, xb = sorted((x0, x1))
    ya, yb = sorted((y0, y1))
    za, zb = sorted((z0, z1))
    dz = max(1, zb - za)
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
                t = t0 + (t1 - t0) * ((z - za) / dz)
                if y == ya:
                    t += 0.08
                elif y == yb:
                    t -= 0.08
                m.v[(x, y, z)] = ramp(pal, t)


# ================================================================ ШЛЕМЫ (attach: head)
# Локальные координаты головы: x in [-4..4], y in [-4..3], z in [0..8]; глаза: z=3..4, y=-4, x=±2..±3.
def make_helm_leather():
    m = Model("helm_leather", 1)
    # Купол шлема (полностью закрывает чёлку на y=-5, z=6..9, глаза на z=3..4 открыты)
    box(m, -5, -5, 6, 5, 4, 8, LEATHER, 0.25, 0.80, bevel=1)
    box(m, -4, -5, 9, 4, 4, 9, LEATHER, 0.55, 0.90, bevel=0)
    box(m, -3, -4, 10, 3, 3, 10, LEATHER, 0.70, 0.98, bevel=1)
    # Усиленная лобная полоса с медными клёпками (z=6, выше бровей z=5)
    box(m, -4, -5, 6, 4, -5, 6, LEATHER, 0.12, 0.22)
    for rx in (-3, 0, 3):
        m.v[(rx, -5, 6)] = hx(GOLD[2])
    # Защита щёк и затылка (накрывает объёмный затылок волос до y=5)
    for s in (-1, 1):
        box(m, s * 5, -2, 1, s * 5, 4, 6, LEATHER, 0.2, 0.7)
        m.v[(s * 5, -3, 2)] = hx(LEATHER[1])
        m.v[(s * 5, -3, 3)] = hx(LEATHER[2])
    box(m, -4, 4, 1, 4, 5, 8, LEATHER, 0.15, 0.65, bevel=1)
    # Центральный прошитый гребень по макушке
    box(m, 0, -4, 9, 0, 4, 10, LEATHER, 0.75, 1.0)
    return m


def make_helm_iron():
    m = Model("helm_iron", 2)
    # Стальной купол со скруглённым верхом (без просветов волос на лбу)
    box(m, -5, -5, 6, 5, 4, 8, IRON, 0.30, 0.85, bevel=1)
    box(m, -4, -5, 9, 4, 4, 9, IRON, 0.60, 0.92, bevel=0)
    box(m, -3, -4, 10, 3, 3, 10, IRON, 0.75, 0.98, bevel=1)
    # Золотой обод по лбу и вискам (z=6, глаза на z=3..4 полностью открыты!)
    box(m, -4, -5, 6, 4, -5, 6, GOLD, 0.50, 0.80)
    for s in (-1, 1):
        box(m, s * 5, -4, 6, s * 5, 4, 6, GOLD, 0.45, 0.75)
    # Короткий наносник по центру (x=0, y=-5, z=4..5 — глаза на x=±2..±3 свободно видны)
    box(m, 0, -5, 4, 0, -5, 6, IRON, 0.75, 1.0)
    # Стальные нащёчники и назатыльник (накрывает объёмный затылок волос до y=5)
    for s in (-1, 1):
        box(m, s * 5, -2, 1, s * 5, 4, 6, IRON, 0.25, 0.75)
        box(m, s * 4, -3, 1, s * 4, -3, 2, IRON, 0.45, 0.65)
    box(m, -4, 4, 1, 4, 5, 8, IRON, 0.20, 0.65, bevel=1)
    # Продольный стальной гребень сверху с золотой полосой
    box(m, 0, -3, 10, 0, 3, 11, IRON, 0.75, 1.0)
    box(m, 0, -2, 11, 0, 2, 11, GOLD, 0.75, 0.98)
    return m


def make_helm_hood():
    m = Model("helm_hood", 3)
    # Глубокий тканевый капюшон с отворотом вокруг лица (полностью закрывает волосы)
    box(m, -5, -5, 6, 5, 5, 8, HOOD_CLOTH, 0.25, 0.82, bevel=1)
    box(m, -4, -5, 9, 4, 5, 9, HOOD_CLOTH, 0.55, 0.92, bevel=0)
    box(m, -3, -4, 10, 3, 4, 10, HOOD_CLOTH, 0.70, 0.98, bevel=1)
    # Боковые стенки и затылок капюшона
    for s in (-1, 1):
        box(m, s * 5, -4, 0, s * 5, 4, 7, HOOD_CLOTH, 0.20, 0.75)
        # Отворот вдоль лица
        box(m, s * 5, -5, 1, s * 5, -5, 6, HOOD_CLOTH, 0.65, 0.95)
    box(m, -4, -5, 7, 4, -5, 7, HOOD_CLOTH, 0.78, 1.0)
    box(m, -5, 5, 0, 5, 5, 8, HOOD_CLOTH, 0.15, 0.65, bevel=1)
    # Заострённый кончик капюшона сзади
    box(m, -3, 6, 4, 3, 6, 8, HOOD_CLOTH, 0.25, 0.75, bevel=1)
    box(m, -2, 7, 5, 2, 7, 7, HOOD_CLOTH, 0.35, 0.75)
    # Воротник-оплечье внизу
    box(m, -5, -3, 0, 5, 4, 0, HOOD_CLOTH, 0.35, 0.65)
    m.clear(-3, -4, 0, 3, 2, 0)
    return m


# ================================================================ НАПЛЕЧНИКИ (attach: torso)
# Локальные координаты торса: x in [-6..6], y in [-3..2], z in [0..T] — T берётся из пропорций
# героя (hero.py), чтобы броня садилась на торс любой высоты.
_R = H.dims("human", "m")
T = _R["top"] - _R["hip"]          # верх торса над тазом (v6: 9)


def make_pauldrons_leather():
    m = Model("pauldrons_leather", 4)
    for s in (-1, 1):
        x0, x1 = sorted((s * 4, s * 7))
        box(m, x0, -4, T - 2, x1, 3, T + 1, LEATHER, 0.25, 0.90, bevel=2)
        # Тёмная нижняя кромка и золотые заклёпки
        box(m, x0, -4, T - 2, x1, 3, T - 2, LEATHER, 0.05, 0.20, bevel=1)
        m.v[(s * 6, -4, T - 1)] = hx(GOLD[2])
        m.v[(s * 6, 3, T - 1)] = hx(GOLD[1])
        m.v[(s * 7, -1, T)] = hx(GOLD[2])
    return m


def make_pauldrons_iron():
    m = Model("pauldrons_iron", 5)
    for s in (-1, 1):
        x0, x1 = sorted((s * 4, s * 8))
        # Нижний ярус пластины
        box(m, x0, -4, T - 2, x1, 3, T, IRON, 0.25, 0.75, bevel=2)
        # Верхний усиленный гребень наплечника
        x2, x3 = sorted((s * 4, s * 7))
        box(m, x2, -4, T, x3, 3, T + 2, IRON, 0.55, 1.0, bevel=2)
        # Золотая окантовка по краю
        box(m, x0, -4, T - 2, x1, 3, T - 2, GOLD, 0.45, 0.75, bevel=1)
        m.v[(s * 6, -4, T + 1)] = hx(GOLD[3])
    return m


# ================================================================ ПЛАЩ (attach: torso)
def make_cloak():
    m = Model("cloak", 6)
    # Застёжка на плечах
    box(m, -5, -4, T, -3, 3, T, CLOAK_CLOTH, 0.45, 0.80)
    box(m, 3, -4, T, 5, 3, T, CLOAK_CLOTH, 0.45, 0.80)
    m.v[(-4, -4, T)] = hx(GOLD[3])
    m.v[(4, -4, T)] = hx(GOLD[3])
    # Полотнище плаща за спиной (от плеч до середины бедра, мягко расширяется и отклоняется назад)
    bottom = -5
    for z in range(bottom, T + 1):
        u = (T - z) / float(T - bottom)  # 0 сверху, 1 снизу
        hw = 5 + int(round(u * 1.6))
        y = 3 + int(round(u * 2.2))
        for x in range(-hw, hw + 1):
            # Мягкие вертикальные складки плаща без шума
            fold = 0.14 if (abs(x) % 3 == 0) else -0.06
            t = 0.75 - 0.45 * u + fold
            c = ramp(CLOAK_CLOTH, t)
            if z == bottom:
                c = hx(GOLD[1])  # Золотая кайма по подолу
            m.v[(x, y, z)] = c
            # Толщина 1–2 вокселя, чтобы плащ не светился щелями при наклоне
            if z < T and u > 0.25 and y > 3:
                m.v[(x, y - 1, z)] = ramp(CLOAK_CLOTH, max(0.0, t - 0.15))
    return m


# ================================================================ НАГРУДНИКИ (attach: torso)
def make_chest_leather():
    m = Model("chest_leather", 7)
    # Кожаная бригантина поверх торса (чуть шире: y=-4..3)
    box(m, -5, -4, 2, 5, -4, T, LEATHER, 0.25, 0.85, bevel=1)
    box(m, -5, 3, 2, 5, 3, T, LEATHER, 0.15, 0.70, bevel=1)
    for s in (-1, 1):
        box(m, s * 6, -3, 3, s * 6, 2, T, LEATHER, 0.20, 0.75)
    # Объёмная диагональная перевязь и горизонтальный пояс с золотой пряжкой
    n = T - 1
    for i in range(n):
        x = -4 + int(round(i * 8 / max(1, n - 1)))
        z = 2 + i
        m.v[(x, -4, z)] = hx(LEATHER[0])
        if x + 1 <= 4:
            m.v[(x + 1, -4, z)] = hx(LEATHER[4])
    box(m, -5, -4, 1, 5, 3, 1, LEATHER, 0.05, 0.25)
    m.clear(-4, -3, 1, 4, 2, 1)
    box(m, -1, -5, 1, 1, -5, 1, GOLD, 0.65, 0.95)
    # Вырез у горла и металлические клёпки
    m.clear(-1, -4, T, 1, -4, T)
    for x in (-4, 4):
        for z in (3, T // 2 + 1, T - 2):
            m.v[(x, -4, z)] = hx(IRON[3])
    return m


def make_chest_chain():
    m = Model("chest_chain", 8)
    # Кольчужная рубаха поверх торса с характерной «шашечкой»
    for z in range(1, T + 1):
        for x in range(-5, 6):
            for y in (-4, 3):
                c = CHAIN[2 if (x + z) % 2 == 0 else 0]
                if z == T and y == -4 and abs(x) <= 1:
                    continue  # Вырез ворота
                m.v[(x, y, z)] = hx(c)
        for y in range(-3, 3):
            for s in (-1, 1):
                x = s * 6
                if z >= 3:
                    m.v[(x, y, z)] = hx(CHAIN[1 if (y + z) % 2 == 0 else 0])
    # Кожаный пояс со стальной пряжкой поверх кольчуги
    box(m, -5, -4, 1, 5, -4, 1, LEATHER, 0.2, 0.45)
    box(m, -5, 3, 1, 5, 3, 1, LEATHER, 0.15, 0.35)
    box(m, -1, -5, 1, 1, -5, 1, IRON, 0.75, 1.0)
    # Короткая кольчужная юбка-подол спереди/сзади
    for x in range(-4, 5):
        m.v[(x, -4, 0)] = hx(CHAIN[1 if x % 2 == 0 else 0])
        m.v[(x, 3, 0)] = hx(CHAIN[0 if x % 2 == 0 else 1])
    return m


def make_chest_plate():
    m = Model("chest_plate", 9)
    # Массивная латная кираса с выступающими грудными пластинами и золотой кромкой
    box(m, -5, -4, 2, 5, -4, T, IRON, 0.30, 0.90, bevel=1)
    box(m, -5, 3, 2, 5, 3, T, IRON, 0.20, 0.75, bevel=1)
    for s in (-1, 1):
        box(m, s * 6, -3, 3, s * 6, 2, T, IRON, 0.25, 0.80)
    # Выпуклая передняя пластина с центральным ребром жёсткости
    box(m, -3, -5, 3, 3, -5, T - 1, IRON, 0.55, 0.95, bevel=1)
    box(m, 0, -5, 3, 0, -5, T - 1, IRON, 0.95, 1.0)
    # Золотая кромка снизу кирасы и по горжету
    box(m, -5, -4, 2, 5, -4, 2, GOLD, 0.55, 0.85)
    box(m, -3, -4, T, 3, -4, T, GOLD, 0.65, 0.95)
    # Кожаный пояс с золотой пряжкой и короткий табард
    box(m, -5, -4, 1, 5, -4, 1, LEATHER, 0.15, 0.35)
    box(m, -1, -5, 1, 1, -5, 1, GOLD, 0.75, 1.0)
    box(m, -2, -4, -1, 2, -4, 0, CLOAK_CLOTH, 0.35, 0.75)
    box(m, -2, -4, -1, 2, -4, -1, GOLD, 0.6, 0.85)
    return m


def build_equipment():
    return {
        "helm_leather": ("head", make_helm_leather()),
        "helm_iron": ("head", make_helm_iron()),
        "helm_hood": ("head", make_helm_hood()),
        "pauldrons_leather": ("torso", make_pauldrons_leather()),
        "pauldrons_iron": ("torso", make_pauldrons_iron()),
        "cloak": ("torso", make_cloak()),
        "chest_leather": ("torso", make_chest_leather()),
        "chest_chain": ("torso", make_chest_chain()),
        "chest_plate": ("torso", make_chest_plate()),
    }


def export_equipment(items, out_path):
    payload = {
        "scale": SCALE,
        "items": {
            k: {"attach": attach, "voxels": m.flat()}
            for k, (attach, m) in items.items()
        },
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(payload, f)


def hero_with_equip(name, equip_ids, items, hero_data):
    """Собирает единую модель героя + надетые предметы для превью в Blender."""
    vox = {}
    pivots = {}
    for p in hero_data["parts"]:
        pivots[p["name"]] = p["pivot"]
        if p["name"] == "weapon":
            continue
        v = p["voxels"]
        for i in range(0, len(v), 6):
            vox[(v[i], v[i + 1], v[i + 2])] = (v[i + 3], v[i + 4], v[i + 5])
    for eid in equip_ids:
        attach, em = items[eid]
        pz = int(round(pivots[attach][2]))
        for (x, y, z), c in em.v.items():
            vox[(x, y, z + pz)] = c
    m = Model(name)
    m.v = vox
    return m


def write_hero_v6_preview(items, hero_data, scene_path, closeup_path):
    # Основная витрина: спереди / сбоку / сзади + 3 комплекта (кожа, кольчуга, латы)
    base = hero_with_equip("hero_base", [], items, hero_data)
    kit_leather = hero_with_equip("kit_leather", ["helm_leather", "chest_leather", "pauldrons_leather", "cloak"], items, hero_data)
    kit_chain = hero_with_equip("kit_chain", ["helm_hood", "chest_chain", "cloak"], items, hero_data)
    kit_plate = hero_with_equip("kit_plate", ["helm_iron", "chest_plate", "pauldrons_iron", "cloak"], items, hero_data)

    def sobj(m, pos, rot=0.0):
        return {"name": m.name, "scale": SCALE, "pos": list(pos), "rot": rot,
                "center": True, "emit": 0.0, "voxels": m.flat()}

    objs = [
        sobj(base, (-5.2, 0.0, 0.0), rot=0.0),           # спереди
        sobj(base, (-3.5, 0.0, 0.0), rot=85.0),          # сбоку
        sobj(base, (-1.8, 0.0, 0.0), rot=180.0),         # сзади
        sobj(kit_leather, (0.0, 0.0, 0.0), rot=-15.0),   # кожа
        sobj(kit_chain, (1.8, 0.0, 0.0), rot=-15.0),     # кольчуга + капюшон
        sobj(kit_plate, (3.6, 0.0, 0.0), rot=-15.0),     # латы
        sobj(kit_plate, (5.4, 0.0, 0.0), rot=160.0),     # латы + плащ сзади
    ]
    os.makedirs(os.path.dirname(scene_path), exist_ok=True)
    write_scene(
        scene_path,
        objs,
        ground=True,
        bg="#546072",
        camera={"mode": "ortho", "az": 0, "el": 10, "zoom": 1.08, "target": [0.0, 0.0, 0.95]},
    )

    # Крупный план лиц: герой (м), человек (ж), эльф (ж), дворф (м), орк (м) + 3 шлема
    c_objs = []
    # Головы 4 рас
    race_presets = [
        ("face_human_m", "human", "m", "short", "short", {}),
        ("face_human_f", "human", "f", "braids", "none", {"hair": "#b5722f", "skin": "#e8be98"}),
        ("face_elf_f", "elf", "f", "long", "none", {"hair": "#e8e0cc", "skin": "#f2d6ba", "eye": "#5a8f4a"}),
        ("face_dwarf_m", "dwarf", "m", "short", "full", {"hair": "#b5722f", "skin": "#e0a882"}),
        ("face_orc_m", "orc", "m", "mohawk", "none", {"hair": "#1c1714", "skin": "#6f8f45", "eye": "#c74030"}),
    ]
    for i, (nm, race, sex, hs, bs, pal) in enumerate(race_presets):
        R = H.dims(race, sex)
        vox = {}
        for part in (H.head(R), H.hair(R, hs), H.beard(R, bs)):
            vox.update(part.v)
        hm = H.resolve(vox, pal)
        hm.name = nm
        c_objs.append(sobj(hm, (-2.8 + i * 1.4, 0.6, 0.0), rot=-12.0))

    # Крупный план 3 шлемов на голове героя
    for i, eid in enumerate(("helm_leather", "helm_hood", "helm_iron")):
        R = H.dims("human", "m")
        vox = {}
        for part in (H.head(R), H.hair(R, "short"), H.beard(R, "short")):
            vox.update(part.v)
        hm = H.resolve(vox, {})
        hm.v = {(-x, y, z): c for (x, y, z), c in hm.v.items()}
        _, em = items[eid]
        for (x, y, z), c in em.v.items():
            hm.v[(x, y, z + R["z0"])] = c
        hm.name = f"closeup_{eid}"
        c_objs.append(sobj(hm, (-1.6 + i * 1.6, -2.0, 0.0), rot=-12.0))

    write_scene(
        closeup_path,
        c_objs,
        ground=True,
        bg="#546072",
        camera={"mode": "ortho", "az": 0, "el": 24, "zoom": 0.96, "target": [0.0, -0.6, 0.45]},
    )


def main():
    # Пересобираем hero.json через export_game.hero_model (не трогая arena и weapons!)
    hero_data = EG.hero_model()
    hero_path = os.path.join(ROOT, "assets", "game", "hero.json")
    with open(hero_path, "w") as f:
        json.dump(hero_data, f)
    print("hero.json updated:", hero_data["shoulder_r"], [(p["name"], p["pivot"]) for p in hero_data["parts"]])

    items = build_equipment()
    out_json = os.path.join(ROOT, "assets", "game", "equipment.json")
    export_equipment(items, out_json)
    print(f"{'item':<18} {'attach':<8} {'voxels':>8}")
    for k, (att, m) in items.items():
        print(f"{k:<18} {att:<8} {len(m.v):8d}")

    scene_path = os.path.join(ROOT, "build", "render", "hero_v6.json")
    closeup_path = os.path.join(ROOT, "build", "render", "hero_v6_faces.json")
    write_hero_v6_preview(items, hero_data, scene_path, closeup_path)
    print(f"Wrote {out_json}, {scene_path}, {closeup_path}")


if __name__ == "__main__":
    main()
