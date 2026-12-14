"""Минимальная библиотека воксельных моделей: примитивы, цвета, запись .vox (MagicaVoxel).

Координаты: x вправо, y вглубь (модель смотрит в -y), z вверх. Цвет — '#rrggbb',
кортеж (r, g, b) или функция (x, y, z) -> цвет.
"""
import json
import math
import random
import struct


def hx(c):
    if isinstance(c, str):
        c = c.lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    return tuple(c)


def shade(c, f):
    return tuple(max(0, min(255, int(round(v * f)))) for v in hx(c))


def mix(a, b, t):
    a, b = hx(a), hx(b)
    t = max(0.0, min(1.0, t))
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


# ---------------------------------------------------------------- шум
def _h(ix, iy, seed):
    n = (ix * 374761393 + iy * 668265263 + seed * 982451653) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n ^= n >> 16
    return (n & 0xFFFF) / 0xFFFF


def vnoise(x, y, seed=0):
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    sx, sy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = _h(ix, iy, seed), _h(ix + 1, iy, seed)
    c, d = _h(ix, iy + 1, seed), _h(ix + 1, iy + 1, seed)
    return a + (b - a) * sx + (c - a) * sy + (a - b - c + d) * sx * sy


# ---------------------------------------------------------------- модель
class Model:
    def __init__(self, name, seed=0):
        self.name = name
        self.v = {}
        self.rng = random.Random(seed)

    def _c(self, c, x, y, z, jitter):
        if callable(c):
            c = c(x, y, z)
        c = hx(c)
        if jitter:
            c = shade(c, 1 + self.rng.choice((-1, 0, 0, 1)) * jitter)
        return c

    def set(self, x, y, z, c, jitter=0.0):
        self.v[(x, y, z)] = self._c(c, x, y, z, jitter)

    def box(self, x0, y0, z0, x1, y1, z1, c, jitter=0.0):
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                for z in range(min(z0, z1), max(z0, z1) + 1):
                    self.set(x, y, z, c, jitter)

    def clear(self, x0, y0, z0, x1, y1, z1):
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                for z in range(min(z0, z1), max(z0, z1) + 1):
                    self.v.pop((x, y, z), None)

    def ellipsoid(self, cx, cy, cz, rx, ry, rz, c, jitter=0.0, keep=False):
        for x in range(math.floor(cx - rx), math.ceil(cx + rx) + 1):
            for y in range(math.floor(cy - ry), math.ceil(cy + ry) + 1):
                for z in range(math.floor(cz - rz), math.ceil(cz + rz) + 1):
                    d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 + ((z - cz) / rz) ** 2
                    if d <= 1.0 and not (keep and (x, y, z) in self.v):
                        self.set(x, y, z, c, jitter)

    def disc(self, cx, cy, z, r, c, jitter=0.0):
        """Горизонтальный круг на высоте z."""
        for x in range(math.floor(cx - r), math.ceil(cx + r) + 1):
            for y in range(math.floor(cy - r), math.ceil(cy + r) + 1):
                if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                    self.set(x, y, z, c, jitter)

    def cylinder(self, cx, cy, z0, z1, r, c, jitter=0.0):
        for z in range(z0, z1 + 1):
            self.disc(cx, cy, z, r, c, jitter)

    def line(self, p0, p1, c, r=0.0, jitter=0.0):
        """Отрезок толщиной r (0 — один воксель)."""
        steps = int(max(abs(p1[i] - p0[i]) for i in range(3)) * 2) + 1
        for s in range(steps + 1):
            t = s / steps
            p = [p0[i] + (p1[i] - p0[i]) * t for i in range(3)]
            if r <= 0:
                self.set(round(p[0]), round(p[1]), round(p[2]), c, jitter)
            else:
                self.ellipsoid(p[0], p[1], p[2], r, r, r, c, jitter)

    def paint(self, pred, c, jitter=0.0):
        for (x, y, z) in list(self.v):
            if pred(x, y, z):
                self.set(x, y, z, c, jitter)

    def merge(self, other, dx=0, dy=0, dz=0, overwrite=True):
        for (x, y, z), c in other.v.items():
            k = (x + dx, y + dy, z + dz)
            if overwrite or k not in self.v:
                self.v[k] = c

    def bounds(self):
        xs, ys, zs = zip(*self.v)
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))

    def flat(self):
        out = []
        for (x, y, z), (r, g, b) in self.v.items():
            out += [x, y, z, r, g, b]
        return out


# ---------------------------------------------------------------- .vox
def _chunk(cid, content, children=b""):
    return cid + struct.pack("<II", len(content), len(children)) + content + children


def write_vox(model, path):
    """MagicaVoxel .vox (версия 150): SIZE + XYZI + RGBA, до 255 цветов, до 256 по оси."""
    (x0, y0, z0), (x1, y1, z1) = model.bounds()
    size = (x1 - x0 + 1, y1 - y0 + 1, z1 - z0 + 1)
    if max(size) > 256:
        raise ValueError(f"{model.name}: {size} больше 256 по оси")
    vox = dict(model.v)
    q = 1
    while len(set(vox.values())) > 255:   # квантуем палитру, пока не влезет
        q *= 2
        vox = {k: tuple(min(255, (v // q) * q + q // 2) for v in c) for k, c in model.v.items()}
    pal = sorted(set(vox.values()))
    idx = {c: i + 1 for i, c in enumerate(pal)}
    xyzi = struct.pack("<I", len(vox)) + b"".join(
        struct.pack("BBBB", x - x0, y - y0, z - z0, idx[c]) for (x, y, z), c in vox.items())
    rgba = b"".join(struct.pack("BBBB", *c, 255) for c in pal)
    rgba += b"\x00\x00\x00\xff" * (256 - len(pal))
    body = _chunk(b"SIZE", struct.pack("<III", *size)) + _chunk(b"XYZI", xyzi) + _chunk(b"RGBA", rgba)
    with open(path, "wb") as f:
        f.write(b"VOX " + struct.pack("<I", 150) + _chunk(b"MAIN", b"", body))
    return len(vox), len(pal)


def scene_object(model, scale, pos=(0, 0, 0), rot=0.0, center=True, emit=0.0):
    return {"name": model.name, "scale": scale, "pos": list(pos), "rot": rot,
            "center": center, "emit": emit, "voxels": model.flat()}


def write_scene(path, objects, **settings):
    with open(path, "w") as f:
        json.dump(dict(settings, objects=objects), f)
