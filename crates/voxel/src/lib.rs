//! Воксельное ядро мира Voxel RPG. Не зависит от движка: генерирует чанки и их меши
//! (позиции, нормали, цвета с AO, индексы), а игра только показывает результат.

pub mod worldgen;
pub mod noise;

pub use worldgen::{Block, Generator, Prop, WorldCfg};

/// Сторона чанка в блоках.
pub const CHUNK: i32 = 32;

/// Координаты чанка (в чанках).
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct ChunkPos {
    pub x: i32,
    pub y: i32,
    pub z: i32,
}

/// Готовый меш чанка: координаты в метрах относительно угла чанка.
#[derive(Default)]
pub struct MeshData {
    pub positions: Vec<[f32; 3]>,
    pub normals: Vec<[f32; 3]>,
    /// Линейный RGB (для GPU) с вершинным AO.
    pub colors: Vec<[f32; 4]>,
    pub indices: Vec<u32>,
}

/// Диапазон высот (в блоках) столбца чанков: какие чанки по вертикали вообще нужны.
pub fn column_range(g: &Generator, cx: i32, cz: i32) -> (i32, i32) {
    let (mut lo, mut hi) = (i32::MAX, i32::MIN);
    for z in -1..=CHUNK {
        for x in -1..=CHUNK {
            let h = g.height(cx * CHUNK + x, cz * CHUNK + z);
            lo = lo.min(h);
            hi = hi.max(h);
        }
    }
    // видимы только грани у поверхности: ниже самого низкого соседа на 1 блок ничего не нужно
    (lo - 1, hi.max(g.cfg.sea_level))
}

/// Поверхность воды в чанке: верхние грани над столбцами ниже уровня воды.
pub fn build_water(g: &Generator, pos: ChunkPos) -> MeshData {
    let mut m = MeshData::default();
    let sea = g.cfg.sea_level;
    if sea.div_euclid(CHUNK) != pos.y {
        return m;
    }
    let bs = g.cfg.block;
    let y = (sea - pos.y * CHUNK + 1) as f32 * bs - 0.12;
    let c = g.water.map(|v| srgb_lin(v as u8));
    for z in 0..CHUNK {
        for x in 0..CHUNK {
            if g.height(pos.x * CHUNK + x, pos.z * CHUNK + z) >= sea {
                continue;
            }
            let base = m.positions.len() as u32;
            for (dx, dz) in [(0, 0), (0, 1), (1, 1), (1, 0)] {
                m.positions.push([(x + dx) as f32 * bs, y, (z + dz) as f32 * bs]);
                m.normals.push([0.0, 1.0, 0.0]);
                m.colors.push([c[0], c[1], c[2], 1.0]);
            }
            m.indices.extend_from_slice(&[base, base + 1, base + 2, base, base + 2, base + 3]);
        }
    }
    m
}

const P: i32 = CHUNK + 2; // чанк с каймой в 1 блок — соседи для отсечения граней и AO

/// Генерирует чанк и строит его меш (с отсечением скрытых граней и AO по углам).
pub fn build_chunk(g: &Generator, pos: ChunkPos) -> MeshData {
    let (ox, oy, oz) = (pos.x * CHUNK, pos.y * CHUNK, pos.z * CHUNK);
    let mut heights = vec![0i32; (P * P) as usize];
    for z in 0..P {
        for x in 0..P {
            heights[(z * P + x) as usize] = g.height(ox + x - 1, oz + z - 1);
        }
    }
    let mut blocks = vec![worldgen::AIR; (P * P * P) as usize];
    let idx = |x: i32, y: i32, z: i32| ((y * P + z) * P + x) as usize;
    let mut any = false;
    for z in 0..P {
        for x in 0..P {
            let h = heights[(z * P + x) as usize];
            for y in 0..P {
                let b = g.block(ox + x - 1, oy + y - 1, oz + z - 1, h, 0);
                if b != worldgen::AIR && b != worldgen::WATER {
                    blocks[idx(x, y, z)] = b;
                    any = true;
                }
            }
        }
    }
    let mut m = MeshData::default();
    if !any {
        return m;
    }
    let solid = |x: i32, y: i32, z: i32| {
        if x < 0 || y < 0 || z < 0 || x >= P || y >= P || z >= P {
            false
        } else {
            blocks[idx(x, y, z)] != worldgen::AIR
        }
    };
    const AO: [f32; 4] = [0.5, 0.68, 0.85, 1.0];
    // грани: нормаль и 4 угла (против часовой, если смотреть снаружи); y — вверх
    const FACES: [([i32; 3], [[i32; 3]; 4]); 6] = [
        ([1, 0, 0], [[1, 0, 0], [1, 1, 0], [1, 1, 1], [1, 0, 1]]),
        ([-1, 0, 0], [[0, 0, 0], [0, 0, 1], [0, 1, 1], [0, 1, 0]]),
        ([0, 1, 0], [[0, 1, 0], [0, 1, 1], [1, 1, 1], [1, 1, 0]]),
        ([0, -1, 0], [[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]]),
        ([0, 0, 1], [[0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]]),
        ([0, 0, -1], [[0, 0, 0], [0, 1, 0], [1, 1, 0], [1, 0, 0]]),
    ];
    let bs = g.cfg.block;
    for y in 1..=CHUNK {
        for z in 1..=CHUNK {
            for x in 1..=CHUNK {
                let b = blocks[idx(x, y, z)];
                if b == worldgen::AIR {
                    continue;
                }
                let h = heights[(z * P + x) as usize];
                let (wx, wy, wz) = (ox + x - 1, oy + y - 1, oz + z - 1);
                // тип верхнего блока зависит от крутизны — уточняем по соседям из каймы
                let b = if wy == h {
                    let hh = |dx: i32, dz: i32| heights[((z + dz) * P + x + dx) as usize];
                    let slope = [hh(1, 0), hh(-1, 0), hh(0, 1), hh(0, -1)].iter().map(|n| (n - h).abs()).max().unwrap_or(0);
                    g.block(wx, wy, wz, h, slope)
                } else {
                    b
                };
                let c = g.color(b, wx, wy, wz, h);
                let lin = c.map(|v| srgb_lin(v));
                for (n, corners) in FACES.iter() {
                    if solid(x + n[0], y + n[1], z + n[2]) {
                        continue;
                    }
                    let axes: Vec<usize> = (0..3).filter(|&a| n[a] == 0).collect();
                    let base = m.positions.len() as u32;
                    let mut ao = [3usize; 4];
                    for (i, cr) in corners.iter().enumerate() {
                        let mut d1 = [0i32; 3];
                        let mut d2 = [0i32; 3];
                        d1[axes[0]] = if cr[axes[0]] == 1 { 1 } else { -1 };
                        d2[axes[1]] = if cr[axes[1]] == 1 { 1 } else { -1 };
                        let q = [x + n[0], y + n[1], z + n[2]];
                        let s1 = solid(q[0] + d1[0], q[1] + d1[1], q[2] + d1[2]) as usize;
                        let s2 = solid(q[0] + d2[0], q[1] + d2[1], q[2] + d2[2]) as usize;
                        let cc = solid(q[0] + d1[0] + d2[0], q[1] + d1[1] + d2[1], q[2] + d1[2] + d2[2]) as usize;
                        ao[i] = if s1 == 1 && s2 == 1 { 0 } else { 3 - (s1 + s2 + cc) };
                        m.positions.push([
                            (x - 1 + cr[0]) as f32 * bs,
                            (y - 1 + cr[1]) as f32 * bs,
                            (z - 1 + cr[2]) as f32 * bs,
                        ]);
                        m.normals.push([n[0] as f32, n[1] as f32, n[2] as f32]);
                        let k = AO[ao[i]];
                        m.colors.push([lin[0] * k, lin[1] * k, lin[2] * k, 1.0]);
                    }
                    if ao[0] + ao[2] > ao[1] + ao[3] {
                        m.indices.extend_from_slice(&[base, base + 1, base + 2, base, base + 2, base + 3]);
                    } else {
                        m.indices.extend_from_slice(&[base + 1, base + 2, base + 3, base + 1, base + 3, base]);
                    }
                }
            }
        }
    }
    m
}

fn srgb_lin(c: u8) -> f32 {
    let v = c as f32 / 255.0;
    if v <= 0.04045 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) }
}
