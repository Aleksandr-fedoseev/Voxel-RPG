"""Оружие героя → assets/game/weapons.json.

Модели строятся в локальных координатах кисти: куб [x, x+1] × [y, y+1] × [z, z+1], центр кисти — (0, 0, 0),
вверх — +z (вдоль клинка), вперёд — −y. Кисть героя занимает −2…1 по каждой оси.
"r" — в правой руке, "l" — в левой (зеркало по x).
Запуск: python3 tools/voxel/weapons.py
"""
import json
import os

import hero as H

OUT = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "game", "weapons.json")


def rgb(slot, shade=0):
    c = H.DEFAULTS[slot].lstrip("#")
    base = [int(c[i:i + 2], 16) for i in (0, 2, 4)]
    return tuple(max(0, min(255, round(v * (1 + H.SHADE * shade)))) for v in base)


class W:
    def __init__(self):
        self.v = {}

    def box(self, x0, y0, z0, x1, y1, z1, slot, shade=0):
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                for z in range(z0, z1 + 1):
                    self.v[(x, y, z)] = rgb(slot, shade)

    def set(self, x, y, z, slot, shade=0):
        self.v[(x, y, z)] = rgb(slot, shade)

    def flat(self):
        return [n for (x, y, z), c in self.v.items() for n in (x, y, z, *c)]

    def mirrored(self):
        m = W()
        m.v = {(-x - 1, y, z): c for (x, y, z), c in self.v.items()}
        return m


def sword():
    m = W()
    m.box(0, -1, -4, 0, 0, -4, "gold", 0)            # навершие
    m.box(0, -1, -3, 0, 0, 2, "leather", -1)          # рукоять
    m.box(0, -3, 3, 0, 2, 3, "metal", -1)             # гарда
    for z in range(4, 16):                            # клинок с гранью
        m.set(0, -1, z, "metal", 1)
        m.set(0, 0, z, "metal", -1)
    m.set(0, -1, 16, "metal", 1)
    return m


def mace():
    """Двуручная булава: длинная рукоять под две кисти, тяжёлая голова с перьями."""
    m = W()
    m.box(-1, -1, -7, 0, 0, -7, "gold", -1)           # навершие
    m.box(-1, -1, -6, 0, 0, 2, "leather", -1)         # рукоять на две руки
    m.box(-1, -1, 3, 0, 0, 7, "wood", 0)              # древко
    m.box(-1, -1, 8, 0, 0, 8, "metal", -2)            # обойма
    m.box(-2, -2, 9, 1, 1, 14, "metal", -3)           # тяжёлое тело головы
    for z in range(10, 14):                           # перья (фланцы) на четыре стороны
        sh = 2 if z in (11, 12) else 1
        m.box(-3, -1, z, -3, 0, z, "metal", sh)
        m.box(2, -1, z, 2, 0, z, "metal", sh)
        m.box(-1, -3, z, 0, -3, z, "metal", sh)
        m.box(-1, 2, z, 0, 2, z, "metal", sh)
    m.box(-1, -1, 15, 0, 0, 15, "metal", 1)           # шип сверху
    m.set(-1, -1, 16, "metal", 2)
    return m


def greatsword():
    m = W()
    m.box(0, -1, -7, 0, 0, -7, "gold", -1)            # навершие
    m.box(0, -1, -6, 0, 0, 3, "leather", -1)          # длинная рукоять на две руки
    m.box(0, -1, 4, 0, 0, 4, "metal", -2)             # рикассо
    m.box(-1, -5, 5, 1, 4, 5, "metal", -1)            # широкая гарда
    m.set(0, -6, 6, "metal", -1)
    m.set(0, 5, 6, "metal", -1)
    for z in range(6, 24):                            # клинок 4 вокселя, дол по центру
        w = 2 if z < 21 else 1
        for y in range(-w, w):
            edge = y in (-w, w - 1)
            m.set(0, y, z, "metal", 2 if edge else (-2 if z < 18 and y in (-1, 0) else 0))
    m.box(0, -1, 24, 0, 0, 24, "metal", 1)
    m.set(0, -1, 25, "metal", 2)
    return m


def shield():
    """Круглый щит перед кистью, лицевой стороной вперёд (−y)."""
    m = W()
    cx, cz, r = 0.0, 1.0, 5.6
    for x in range(-6, 6):
        for z in range(-5, 8):
            d = ((x + 0.5 - cx) ** 2 + (z + 0.5 - cz) ** 2) ** 0.5
            if d > r:
                continue
            if d > r - 1.1:
                m.set(x, -3, z, "metal", -1 if z < 1 else 0)        # обод
                m.set(x, -4, z, "metal", 1)
            else:
                m.set(x, -3, z, "wood", (x // 2) % 2 * 2 - 1)        # доски
                if abs(x + 0.5) < 0.6 or abs(z + 0.5 - cz) < 0.6:
                    m.set(x, -4, z, "cloth1", 0)                     # крест краской
    m.box(-1, -5, 0, 0, -5, 1, "metal", 2)                           # умбон
    m.box(-2, -4, -1, 1, -4, 2, "metal", -1)
    for (x, z) in ((-4, 1), (3, 1), (-1, -3), (-1, 5), (0, -3), (0, 5)):
        if (x, -4, z) in m.v:
            m.set(x, -4, z, "gold", 0)                               # заклёпки
    m.box(-1, -2, 0, 0, -2, 1, "leather", -1)                        # ремень к кисти
    return m


def main():
    sw = sword()
    data = {
        "scale": H.HS,
        "weapons": {
            "mace": {"r": mace().flat(), "l": []},
            "greatsword": {"r": greatsword().flat(), "l": []},
            "dual": {"r": sw.flat(), "l": sw.mirrored().flat()},
            "sword_shield": {"r": sw.flat(), "l": shield().mirrored().flat()},
        },
    }
    with open(OUT, "w") as f:
        json.dump(data, f, separators=(",", ":"))
    for k, w in data["weapons"].items():
        print(f"{k:13s} правая {len(w['r']) // 6:4d} вокс, левая {len(w['l']) // 6:4d}")


if __name__ == "__main__":
    main()
