"""Первый набросок карты-плана острова → assets/world/plan_biome.png и plan_height.png.

1 пиксель = 4 м, 512×512 → 2×2 км. Мировая точка (0, 0) — пиксель ORIGIN (стартовая долина).
Дальше карты правятся руками в любом редакторе: цвет биома — из world.json (plan_color),
яркость высоты — крупный рельеф (0 — дно моря, 255 — пики), мелкие детали достроит генератор.
Запуск: python3 tools/world/plan.py
"""
import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter

N = 512
ORIGIN = (256, 404)
OUT = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "world")
BIOME = {"луг": (143, 209, 79), "лес": (46, 125, 50), "холмы": (192, 202, 51), "горы": (141, 110, 99)}

rnd = random.Random(11)


def vnoise(x, y, seed):
    def h(ix, iy):
        return random.Random(ix * 73856093 ^ iy * 19349663 ^ seed).random()
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    sx, sy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b, c, d = h(ix, iy), h(ix + 1, iy), h(ix, iy + 1), h(ix + 1, iy + 1)
    return a + (b - a) * sx + (c - a) * sy + (a - b - c + d) * sx * sy


def fbm(x, y, seed, o=4):
    s, a, f, n = 0.0, 1.0, 1.0, 0.0
    for i in range(o):
        s += vnoise(x * f, y * f, seed + i) * a
        n += a
        a *= 0.5
        f *= 2.0
    return s / n


def main():
    os.makedirs(OUT, exist_ok=True)
    hmap = [[0.0] * N for _ in range(N)]
    biome = Image.new("RGB", (N, N), BIOME["луг"])
    bd = ImageDraw.Draw(biome)
    # биомы по областям (край каждой области шумный — нарисованы «кистью»)
    for y in range(N):
        for x in range(N):
            n1 = (fbm(x / 55, y / 55, 5) - 0.5) * 140
            n2 = (fbm(x / 45, y / 45, 15) - 0.5) * 140
            if y + n1 < 150:
                c = "горы"
            elif (x - 400) ** 2 / 1.0 + (y - 270) ** 2 / 1.6 < (95 + n2) ** 2:
                c = "холмы"
            elif y + n1 * 0.8 < 320 - 25 * math.sin(x / 45):
                c = "лес"
            elif (x - 120) ** 2 + (y - 300) ** 2 < (55 + n2 * 0.6) ** 2:
                c = "лес"          # перелесок у реки
            else:
                c = "луг"
            biome.putpixel((x, y), BIOME[c])

    # рельеф: остров (берег шумный), горы на севере, холмы на востоке, долина на юге
    for y in range(N):
        for x in range(N):
            dx, dy = (x - 256) / 236, (y - 262) / 236
            r = math.hypot(dx, dy) + (fbm(x / 50, y / 50, 9) - 0.5) * 0.35
            land = max(0.0, min(1.0, (1.0 - r) / 0.12))       # 0 — море, 1 — суша
            h = 0.02 + land * 0.16                             # дно → берег → равнина
            north = max(0.0, (170 - y) / 150)                  # горная гряда
            h += land * north ** 1.3 * (0.55 + 0.25 * fbm(x / 30, y / 30, 3))
            east = max(0.0, (x - 330) / 150) * max(0.0, 1 - abs(y - 270) / 120)
            h += land * east * 0.16 * fbm(x / 25, y / 25, 4)
            h += land * 0.05 * (fbm(x / 20, y / 20, 6) - 0.5)
            hmap[y][x] = h

    def carve(points, width, depth):
        """Русло: углубляем вдоль ломаной с плавными краями."""
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            steps = int(math.hypot(x1 - x0, y1 - y0))
            for i in range(steps + 1):
                cx, cy = x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps
                for yy in range(int(cy - width - 3), int(cy + width + 4)):
                    for xx in range(int(cx - width - 3), int(cx + width + 4)):
                        if 0 <= xx < N and 0 <= yy < N:
                            d = math.hypot(xx - cx, yy - cy)
                            k = max(0.0, 1 - d / (width + 3))
                            hmap[yy][xx] = min(hmap[yy][xx], hmap[yy][xx] * (1 - k) + depth * k)

    # река с гор через лес к юго-западному берегу, озеро в холмах на востоке
    river = [(250, 150), (232, 200), (210, 245), (196, 290), (170, 330), (120, 372), (70, 410), (30, 440)]
    carve(river, 3, 0.045)
    carve([(395, 255), (405, 262), (398, 275), (388, 268), (395, 255)], 9, 0.04)
    # стартовая долина: мягко выравниваем вокруг ORIGIN
    for y in range(N):
        for x in range(N):
            d = math.hypot(x - ORIGIN[0], y - ORIGIN[1])
            k = max(0.0, 1 - d / 40)
            hmap[y][x] = hmap[y][x] * (1 - k) + 0.19 * k

    hi = Image.new("L", (N, N))
    for y in range(N):
        for x in range(N):
            hi.putpixel((x, y), max(0, min(255, round(hmap[y][x] * 255))))
    hi = hi.filter(ImageFilter.GaussianBlur(1.2))
    hi.save(os.path.join(OUT, "plan_height.png"))
    biome.save(os.path.join(OUT, "plan_biome.png"))
    print("готово:", OUT, "origin", ORIGIN)


if __name__ == "__main__":
    main()
