//! Процедурный генератор мира: рельеф по биомам (плавное смешивание), слои блоков, цвета,
//! расстановка природы. Всё — чистые функции координат и сида: любой чанк можно построить
//! в любом потоке, в любом порядке, и он совпадёт с соседями.

use std::path::Path;

use serde::Deserialize;

use crate::noise::{fbm2, hash2, value2};

/// Тип блока. 0 — воздух.
pub type Block = u8;
pub const AIR: Block = 0;
pub const GRASS: Block = 1;
pub const SOIL: Block = 2;
pub const STONE: Block = 3;
pub const PATH: Block = 4;
pub const SAND: Block = 5;
pub const SNOW: Block = 6;
/// Вода — не твёрдый блок: строится отдельным прозрачным мешем.
pub const WATER: Block = 7;

#[derive(Deserialize, Clone)]
pub struct BiomeCfg {
    pub name: String,
    /// Точка биома на карте «температура × влажность» (0…1).
    pub temp: f32,
    pub moist: f32,
    /// Амплитуда холмов, блоки.
    pub amp: f32,
    /// Размер холмов, блоки.
    pub scale: f32,
    /// Шкала травы от тёмной к сухой (4 цвета).
    pub grass: [String; 4],
    /// Растения и камни биома: каждый слой — своя сетка, плотность и варианты.
    #[serde(default)]
    pub flora: Vec<FloraCfg>,
    /// Уступы-плато (высота ступени, блоки; 0 — без уступов).
    #[serde(default)]
    pub terrace: f32,
    /// Скальные выходы: порог шума (0 — нет), чем меньше, тем больше скал.
    #[serde(default)]
    pub outcrops: f32,
    /// Тёплый песчаник на обрывах вместо серого камня.
    #[serde(default)]
    pub warm_stone: bool,
    /// Доля «гребней» в рельефе (0 — холмы, 1 — острые хребты гор).
    #[serde(default)]
    pub ridge: f32,
    /// Цвет биома на карте-плане.
    #[serde(default)]
    pub plan_color: Option<String>,
}

/// Карта-план: картинки биомов и крупного рельефа (1 пиксель = meters_per_px).
#[derive(Deserialize, Clone)]
pub struct PlanCfg {
    /// Пути от папки assets.
    pub biome: String,
    pub height: String,
    pub meters_per_px: f32,
    /// Пиксель, в котором мировая точка (0, 0).
    pub origin_px: [f32; 2],
    /// Яркость 0 и 255 → высота в блоках.
    pub height_min: f32,
    pub height_max: f32,
    /// Ширина плавного перехода между биомами, пиксели.
    pub blend_px: i32,
}

fn one() -> f32 {
    1.0
}

/// Слой растительности: сетка с разбросом внутри ячейки, по желанию — только «пятнами».
#[derive(Deserialize, Clone)]
pub struct FloraCfg {
    /// Варианты моделей (повтор = чаще).
    pub kinds: Vec<String>,
    /// Ячейка сетки, блоки (одна попытка на ячейку).
    pub cell: i32,
    pub chance: f32,
    /// Радиус препятствия, м (0 — сквозь проходят).
    #[serde(default)]
    pub radius: f32,
    /// Растёт только в пятнах: порог шума 0…1 (0 — везде).
    #[serde(default)]
    pub patch: f32,
    /// Размер пятен, блоки.
    #[serde(default = "one")]
    pub patch_scale: f32,
    /// Одна модель на всё пятно (поле цветов одного цвета).
    #[serde(default)]
    pub patch_kind: bool,
    /// Разброс размера [мин, макс].
    #[serde(default = "unit_scale")]
    pub scale: [f32; 2],
    /// Перекос размера: >1 — чаще мелкие, крупные редко (t = hash^bias).
    #[serde(default = "one")]
    pub scale_bias: f32,
    /// Высота над уровнем воды [мин, макс], блоки: берег (1…3), вода (<0 — модель на поверхности).
    /// Без него — только суша выше берега.
    #[serde(default)]
    pub above_sea: Option<[i32; 2]>,
}

fn unit_scale() -> [f32; 2] {
    [1.0, 1.0]
}

/// Ручное место: ровная площадка (поляна, позже — деревня, вход в данж).
#[derive(Deserialize, Clone)]
pub struct PlaceCfg {
    pub name: String,
    pub x: f32,
    pub z: f32,
    pub radius: f32,
    /// Ширина плавного перехода к рельефу, м.
    pub blend: f32,
}

#[derive(Deserialize, Clone)]
pub struct WorldCfg {
    pub seed: u32,
    /// Карта-план; без неё мир бесконечный и целиком из шума.
    #[serde(default)]
    pub plan: Option<PlanCfg>,
    /// Размер блока, м.
    pub block: f32,
    /// Радиус подгрузки в чанках.
    pub view_chunks: i32,
    pub base_height: f32,
    /// Размер «пятен» биомов, блоки.
    pub biome_scale: f32,
    /// Резкость границ биомов (больше — резче).
    pub biome_sharpness: f32,
    pub biomes: Vec<BiomeCfg>,
    pub places: Vec<PlaceCfg>,
    pub soil: [String; 2],
    pub stone: [String; 2],
    pub path: String,
    pub sand: String,
    pub snow: String,
    pub water: String,
    /// Уровень воды (блоки): ниже — озёра.
    pub sea_level: i32,
    /// Выше — снег (блоки).
    pub snow_line: i32,
    /// Перепад с соседом (блоки), с которого верх — голый камень.
    pub cliff: i32,
    /// Озёра: размер пятен (блоки), порог шума (выше — реже), глубина (блоки).
    pub lake_scale: f32,
    pub lake_threshold: f32,
    pub lake_depth: f32,
    /// Тёплый камень (песчаник) — для биомов с warm_stone.
    pub stone_warm: [String; 2],
}

/// Объект природы: вид, место (мировые метры, y — земля), поворот, радиус препятствия.
#[derive(Clone, Debug)]
pub struct Prop {
    pub kind: String,
    pub pos: [f32; 3],
    pub rot: f32,
    pub radius: f32,
    pub scale: f32,
}

/// Загруженная карта-план: высота (блоки) и размытые веса биомов по пикселям.
struct Plan {
    n: usize,
    height: Vec<f32>,
    weights: Vec<f32>,
    nb: usize,
}

impl Plan {
    fn load(cfg: &PlanCfg, biomes: &[BiomeCfg], base: &Path) -> Result<Self, String> {
        let (bw, bh, brgb) = read_png(&base.join(&cfg.biome))?;
        let (hw, hh, hgray) = read_png(&base.join(&cfg.height))?;
        if (bw, bh) != (hw, hh) || bw != bh {
            return Err("карты биомов и высот должны быть квадратными и одного размера".into());
        }
        let n = bw;
        let cols: Vec<[f32; 3]> = biomes.iter().map(|b| hex(b.plan_color.as_deref().unwrap_or("#000000"))).collect();
        let nb = biomes.len();
        // каждому пикселю — ближайший по цвету биом, затем размытие весов (плавные границы)
        let mut w = vec![0.0f32; n * n * nb];
        for i in 0..n * n {
            let p = [brgb[i][0] as f32, brgb[i][1] as f32, brgb[i][2] as f32];
            let best = (0..nb)
                .min_by(|a, b| dist2(cols[*a], p).total_cmp(&dist2(cols[*b], p)))
                .unwrap_or(0);
            w[i * nb + best] = 1.0;
        }
        let r = cfg.blend_px.max(0) as isize;
        for pass in 0..2 {
            let mut out = vec![0.0f32; w.len()];
            for y in 0..n as isize {
                for x in 0..n as isize {
                    let mut acc = vec![0.0f32; nb];
                    let mut cnt = 0.0;
                    for d in -r..=r {
                        let (sx, sy) = if pass == 0 { (x + d, y) } else { (x, y + d) };
                        if sx < 0 || sy < 0 || sx >= n as isize || sy >= n as isize {
                            continue;
                        }
                        let j = (sy as usize * n + sx as usize) * nb;
                        for k in 0..nb {
                            acc[k] += w[j + k];
                        }
                        cnt += 1.0;
                    }
                    let j = (y as usize * n + x as usize) * nb;
                    for k in 0..nb {
                        out[j + k] = acc[k] / cnt;
                    }
                }
            }
            w = out;
        }
        let height = hgray
            .iter()
            .map(|c| cfg.height_min + c[0] as f32 / 255.0 * (cfg.height_max - cfg.height_min))
            .collect();
        Ok(Self { n, height, weights: w, nb })
    }

    /// Билинейная выборка (координаты в пикселях); за краем — край карты.
    fn sample<const K: usize>(&self, px: f32, py: f32, f: impl Fn(usize) -> [f32; K]) -> [f32; K] {
        let m = (self.n - 1) as f32;
        let (x, y) = (px.clamp(0.0, m), py.clamp(0.0, m));
        let (x0, y0) = (x.floor() as usize, y.floor() as usize);
        let (x1, y1) = ((x0 + 1).min(self.n - 1), (y0 + 1).min(self.n - 1));
        let (tx, ty) = (x - x0 as f32, y - y0 as f32);
        let (a, b, c, d) = (f(y0 * self.n + x0), f(y0 * self.n + x1), f(y1 * self.n + x0), f(y1 * self.n + x1));
        let mut out = [0.0f32; K];
        for k in 0..K {
            let top = a[k] + (b[k] - a[k]) * tx;
            let bot = c[k] + (d[k] - c[k]) * tx;
            out[k] = top + (bot - top) * ty;
        }
        out
    }
}

fn dist2(a: [f32; 3], b: [f32; 3]) -> f32 {
    (a[0] - b[0]).powi(2) + (a[1] - b[1]).powi(2) + (a[2] - b[2]).powi(2)
}

/// PNG → (ширина, высота, пиксели RGB).
fn read_png(path: &Path) -> Result<(usize, usize, Vec<[u8; 3]>), String> {
    let f = std::fs::File::open(path).map_err(|e| format!("{}: {e}", path.display()))?;
    let mut dec = png::Decoder::new(f);
    dec.set_transformations(png::Transformations::EXPAND | png::Transformations::STRIP_16);
    let mut r = dec.read_info().map_err(|e| format!("{}: {e}", path.display()))?;
    let mut buf = vec![0; r.output_buffer_size()];
    let info = r.next_frame(&mut buf).map_err(|e| format!("{}: {e}", path.display()))?;
    let ch = info.color_type.samples();
    let px = buf[..info.buffer_size()]
        .chunks_exact(ch)
        .map(|c| if ch >= 3 { [c[0], c[1], c[2]] } else { [c[0], c[0], c[0]] })
        .collect();
    Ok((info.width as usize, info.height as usize, px))
}

pub struct Generator {
    pub cfg: WorldCfg,
    plan: Option<Plan>,
    /// Высота площадки каждого ручного места (блоки).
    place_h: Vec<f32>,
    grass: Vec<[[f32; 3]; 4]>,
    soil: [[f32; 3]; 2],
    stone: [[f32; 3]; 2],
    stone_warm: [[f32; 3]; 2],
    path: [f32; 3],
    sand: [f32; 3],
    snow: [f32; 3],
    pub water: [f32; 3],
}

fn hex(s: &str) -> [f32; 3] {
    let s = s.trim_start_matches('#');
    let v = |i: usize| u8::from_str_radix(&s[i..i + 2], 16).unwrap_or(255) as f32;
    [v(0), v(2), v(4)]
}

fn mix(a: [f32; 3], b: [f32; 3], t: f32) -> [f32; 3] {
    let t = t.clamp(0.0, 1.0);
    [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t]
}

fn smooth(t: f32) -> f32 {
    let t = t.clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

impl Generator {
    /// `base` — папка assets (от неё пути карты-плана).
    pub fn new(cfg: WorldCfg, base: &Path) -> Self {
        let plan = cfg.plan.as_ref().map(|p| Plan::load(p, &cfg.biomes, base).unwrap_or_else(|e| panic!("карта-план: {e}")));
        let grass = cfg.biomes.iter().map(|b| b.grass.each_ref().map(|c| hex(c))).collect();
        let soil = cfg.soil.each_ref().map(|c| hex(c));
        let stone = cfg.stone.each_ref().map(|c| hex(c));
        let stone_warm = cfg.stone_warm.each_ref().map(|c| hex(c));
        let path = hex(&cfg.path);
        let (sand, snow, water) = (hex(&cfg.sand), hex(&cfg.snow), hex(&cfg.water));
        let mut g = Self { cfg, plan, place_h: Vec::new(), grass, soil, stone, stone_warm, path, sand, snow, water };
        let bs = g.cfg.block;
        g.place_h = g.cfg.places.iter().map(|p| g.raw_height((p.x / bs) as i32, (p.z / bs) as i32)).collect();
        g
    }

    /// Мировой блок → пиксель карты-плана.
    fn plan_px(&self, bx: i32, bz: i32) -> Option<(&Plan, f32, f32)> {
        let p = self.plan.as_ref()?;
        let c = self.cfg.plan.as_ref()?;
        let k = self.cfg.block / c.meters_per_px;
        Some((p, (bx as f32 + 0.5) * k + c.origin_px[0] - 0.5, (bz as f32 + 0.5) * k + c.origin_px[1] - 0.5))
    }

    /// Веса биомов в столбце (сумма = 1): мягкий выбор ближайшего по «температуре × влажности».
    pub fn biome_weights(&self, bx: i32, bz: i32) -> Vec<f32> {
        if let Some((p, x, y)) = self.plan_px(bx, bz) {
            let nb = p.nb;
            let mut out = vec![0.0f32; nb];
            // билинейно по 4 пикселям (биомов не больше 8)
            let w = p.sample::<8>(x, y, |i| {
                let mut a = [0.0f32; 8];
                a[..nb.min(8)].copy_from_slice(&p.weights[i * nb..i * nb + nb.min(8)]);
                a
            });
            out.copy_from_slice(&w[..nb]);
            return out;
        }
        let s = self.cfg.seed;
        let k = 1.0 / self.cfg.biome_scale;
        let t = fbm2(bx as f32 * k, bz as f32 * k, s ^ 0x7e3, 3);
        let m = fbm2(bx as f32 * k + 31.7, bz as f32 * k - 12.3, s ^ 0x41c, 3);
        let sh = self.cfg.biome_sharpness;
        let mut w: Vec<f32> = self
            .cfg
            .biomes
            .iter()
            .map(|b| {
                let d2 = (t - b.temp).powi(2) + (m - b.moist).powi(2);
                (-d2 * sh).exp()
            })
            .collect();
        let sum: f32 = w.iter().sum::<f32>().max(1e-6);
        for x in &mut w {
            *x /= sum;
        }
        w
    }

    /// Главный биом столбца (для природы).
    pub fn biome(&self, bx: i32, bz: i32) -> usize {
        let w = self.biome_weights(bx, bz);
        (0..w.len()).max_by(|a, b| w[*a].total_cmp(&w[*b])).unwrap_or(0)
    }

    /// Насколько столбец внутри ручного места: (1 — площадка, 0 — снаружи; доля радиуса; номер места).
    fn place_at(&self, bx: i32, bz: i32) -> (f32, f32, usize) {
        let (x, z) = ((bx as f32 + 0.5) * self.cfg.block, (bz as f32 + 0.5) * self.cfg.block);
        let mut best = (0.0f32, 0.0f32, 0usize);
        for (i, p) in self.cfg.places.iter().enumerate() {
            let d = ((x - p.x).powi(2) + (z - p.z).powi(2)).sqrt();
            let k = 1.0 - smooth((d - p.radius) / p.blend.max(0.01));
            if k > best.0 {
                best = (k, d / p.radius.max(0.01), i);
            }
        }
        best
    }

    fn place_mask(&self, bx: i32, bz: i32) -> (f32, f32) {
        let (k, d, _) = self.place_at(bx, bz);
        (k, d)
    }

    /// Рельеф без ручных мест, блоки (дробное).
    fn raw_height(&self, bx: i32, bz: i32) -> f32 {
        let s = self.cfg.seed;
        let w = self.biome_weights(bx, bz);
        let planned = self.plan_px(bx, bz).map(|(p, x, y)| p.sample::<1>(x, y, |i| [p.height[i]])[0]);
        let mut h = planned.unwrap_or(self.cfg.base_height);
        // в море и у берега детали гаснут: дно ровное, береговая линия — как на карте
        let sea = self.cfg.sea_level as f32;
        let detail = planned.map(|ph| smooth((ph - sea) / 5.0)).unwrap_or(1.0);
        for (b, wi) in self.cfg.biomes.iter().zip(&w) {
            if *wi < 0.01 {
                continue;
            }
            let k = 1.0 / b.scale;
            let n = fbm2(bx as f32 * k, bz as f32 * k, s ^ 0x9a1, 5);
            // гребни: 1 − |2n − 1| даёт острые хребты вместо круглых холмов
            let r = 1.0 - (2.0 * fbm2(bx as f32 * k * 0.7, bz as f32 * k * 0.7, s ^ 0x3b7, 4) - 1.0).abs();
            let n = n + (r * r - n) * b.ridge;
            h += (n - 0.35) * b.amp * wi * detail;
        }
        // уступы-плато: ровные площадки и крутые ступени между ними (холмы как в Cube World)
        for (b, wi) in self.cfg.biomes.iter().zip(&w) {
            if b.terrace > 0.0 && *wi > 0.01 {
                let t = h / b.terrace;
                let f = t - t.floor();
                let stepped = (t.floor() + smooth((f - 0.65) / 0.35)) * b.terrace;
                h += (stepped - h) * wi * detail;
            }
        }
        if planned.is_some() {
            return h; // озёра и реки нарисованы на карте-плане
        }
        // низины с озёрами: редкие пятна крупного шума продавливают рельеф ниже уровня воды
        let l = fbm2(bx as f32 / self.cfg.lake_scale, bz as f32 / self.cfg.lake_scale, s ^ 0x55, 3);
        h - smooth((l - self.cfg.lake_threshold) / 0.1) * self.cfg.lake_depth
    }

    /// Высота верхнего блока столбца (целая, в блоках).
    pub fn height(&self, bx: i32, bz: i32) -> i32 {
        let raw = self.raw_height(bx, bz);
        let (k, _, i) = self.place_at(bx, bz);
        if k <= 0.0 {
            return raw.round() as i32;
        }
        let flat = self.place_h.get(i).copied().unwrap_or(self.cfg.base_height);
        (raw + (flat - raw) * k).round() as i32
    }

    /// Наибольший перепад высоты с 4 соседями (блоки) — крутизна склона.
    pub fn slope(&self, bx: i32, bz: i32, h: i32) -> i32 {
        [(1, 0), (-1, 0), (0, 1), (0, -1)]
            .iter()
            .map(|(dx, dz)| (self.height(bx + dx, bz + dz) - h).abs())
            .max()
            .unwrap_or(0)
    }

    /// Блок в точке; h — высота столбца, slope — крутизна (см. slope).
    pub fn block(&self, bx: i32, by: i32, bz: i32, h: i32, slope: i32) -> Block {
        if by > h {
            if by <= self.cfg.sea_level { WATER } else { AIR }
        } else if by == h {
            let (k, d) = self.place_mask(bx, bz);
            if k > 0.95 && d < 0.28 + (value2(bx as f32 / 3.0, bz as f32 / 3.0, self.cfg.seed) - 0.5) * 0.25 {
                PATH
            } else if h <= self.cfg.sea_level + 1 {
                SAND
            } else if h >= self.cfg.snow_line + (value2(bx as f32 / 6.0, bz as f32 / 6.0, self.cfg.seed ^ 77) * 6.0) as i32 {
                SNOW
            } else if slope >= self.cfg.cliff || self.outcrop(bx, bz) {
                STONE
            } else {
                GRASS
            }
        } else if by >= h - 2 {
            SOIL
        } else {
            STONE
        }
    }

    /// Скальный выход на поверхности (порог шума задаёт биом).
    fn outcrop(&self, bx: i32, bz: i32) -> bool {
        let b = &self.cfg.biomes[self.biome(bx, bz)];
        b.outcrops > 0.0 && fbm2(bx as f32 / 9.0, bz as f32 / 9.0, self.cfg.seed ^ 0x0c4, 3) > b.outcrops
    }

    /// Цвет блока (sRGB 0…255): плавные зоны, без шума между соседями.
    pub fn color(&self, block: Block, bx: i32, by: i32, bz: i32, h: i32) -> [u8; 3] {
        let s = self.cfg.seed;
        let (fx, fz) = (bx as f32, bz as f32);
        let c = match block {
            GRASS => {
                let zone = value2(fx / 13.0, fz / 13.0, s ^ 21) * 0.75 + value2(fx / 5.0, fz / 5.0, s ^ 22) * 0.25;
                let t = zone + ((h as f32 - self.cfg.base_height) * 0.02).clamp(-0.1, 0.15);
                let w = self.biome_weights(bx, bz);
                let mut acc = [0.0f32; 3];
                for (g, wi) in self.grass.iter().zip(&w) {
                    let c = ramp4(g, t);
                    for i in 0..3 {
                        acc[i] += c[i] * wi;
                    }
                }
                // у края ручной площадки трава вытоптана
                let (k, _) = self.place_mask(bx, bz);
                mix(acc, mix(acc, self.path, 0.3), k * smooth(1.0 - self.place_mask(bx, bz).1 * 0.9))
            }
            PATH => mix(self.path, mix(self.path, self.soil[0], 0.4), value2(fx / 2.5, fz / 2.5, s ^ 5)),
            SAND => mix(self.sand, mix(self.sand, self.soil[0], 0.25), value2(fx / 4.0, fz / 4.0, s ^ 6)),
            SNOW => mix(self.snow, [205.0, 220.0, 240.0], value2(fx / 3.0, fz / 3.0, s ^ 8) * 0.6),
            SOIL => mix(self.soil[0], self.soil[1], (h - by) as f32 / 2.0),
            _ => {
                // слои породы: полосы по высоте со сдвигом шумом — обрывы «полосатые», как срез
                let band = ((by as f32 + value2(fx / 7.0, fz / 7.0, s ^ 18) * 3.0) / 2.0).floor() as i32;
                // песчаник — только в стенах обрывов; скальные выходы сверху серые, иначе выглядят заплатками
                let st = if by < h && self.cfg.biomes[self.biome(bx, bz)].warm_stone { &self.stone_warm } else { &self.stone };
                let k = if band.rem_euclid(3) == 0 { 0.85 } else { 0.25 * value2(fx / 4.0, fz / 4.0, s ^ 17) };
                mix(st[0], st[1], k)
            }
        };
        // едва заметная плавная рябь
        let k = 1.0 + (value2(fx / 1.7, fz / 1.7, s ^ 31) - 0.5) * 0.06;
        c.map(|v| (v * k).clamp(0.0, 255.0) as u8)
    }

    /// Природа в прямоугольнике блоков [x0, x1) × [z0, z1): у каждого биома свои слои (деревья,
    /// кусты, трава, цветы, камни) на сетках со случайным сдвигом внутри ячейки — не слипаются и
    /// не стоят рядами; часть слоёв растёт только пятнами (полянки цветов одного цвета).
    pub fn props(&self, x0: i32, z0: i32, x1: i32, z1: i32) -> Vec<Prop> {
        let mut out = Vec::new();
        let bs = self.cfg.block;
        for (bi, biome) in self.cfg.biomes.iter().enumerate() {
            for (li, f) in biome.flora.iter().enumerate() {
                if f.kinds.is_empty() || f.cell <= 0 {
                    continue;
                }
                let salt = self.cfg.seed ^ ((bi as u32 + 1) * 0x9e37) ^ ((li as u32 + 1) * 0x85eb);
                let cell = f.cell;
                for cz in z0.div_euclid(cell)..=(z1 - 1).div_euclid(cell) {
                    for cx in x0.div_euclid(cell)..=(x1 - 1).div_euclid(cell) {
                        if hash2(cx, cz, salt ^ 3) >= f.chance {
                            continue;
                        }
                        let bx = cx * cell + (hash2(cx, cz, salt ^ 1) * cell as f32) as i32;
                        let bz = cz * cell + (hash2(cx, cz, salt ^ 2) * cell as f32) as i32;
                        if bx < x0 || bx >= x1 || bz < z0 || bz >= z1 || self.biome(bx, bz) != bi {
                            continue;
                        }
                        let pn = value2(bx as f32 / f.patch_scale, bz as f32 / f.patch_scale, salt ^ 9);
                        if f.patch > 0.0 && pn < f.patch {
                            continue;
                        }
                        if self.place_mask(bx, bz).0 > 0.05 {
                            continue; // ручные места расставляются вручную
                        }
                        let h = self.height(bx, bz);
                        let sea = self.cfg.sea_level;
                        let rocky = f.radius > 0.0 && f.kinds.iter().all(|k| k.starts_with("rock") || k.starts_with("boulder"));
                        let level_ok = match f.above_sea {
                            Some([lo, hi]) => (lo..=hi).contains(&(h - sea)),
                            None => h > sea + 1,
                        };
                        let on_water = h <= sea;
                        if !level_ok
                            || h >= self.cfg.snow_line
                            || (!rocky && !on_water && (self.slope(bx, bz, h) >= self.cfg.cliff || self.outcrop(bx, bz)))
                        {
                            continue;
                        }
                        // поле одного цвета: модель выбирает пятно, а не ячейка
                        let pick = if f.patch_kind {
                            let px = (bx as f32 / f.patch_scale).floor() as i32;
                            let pz = (bz as f32 / f.patch_scale).floor() as i32;
                            hash2(px, pz, salt ^ 4)
                        } else {
                            hash2(cx, cz, salt ^ 4)
                        };
                        let kind = &f.kinds[(pick * f.kinds.len() as f32) as usize % f.kinds.len()];
                        let sc = f.scale[0] + (f.scale[1] - f.scale[0]) * hash2(cx, cz, salt ^ 6).powf(f.scale_bias);
                        // на воде модель лежит на поверхности (кувшинки), на суше — на земле
                        let y = if on_water { (sea + 1) as f32 * bs - 0.1 } else { (h + 1) as f32 * bs };
                        out.push(Prop {
                            kind: kind.clone(),
                            pos: [(bx as f32 + 0.5) * bs, y, (bz as f32 + 0.5) * bs],
                            rot: hash2(cx, cz, salt ^ 5) * 360.0,
                            radius: f.radius * sc,
                            scale: sc,
                        });
                    }
                }
            }
        }
        out
    }
}

fn ramp4(c: &[[f32; 3]; 4], t: f32) -> [f32; 3] {
    let stops = [0.15, 0.45, 0.7, 0.9];
    let t = t.clamp(stops[0], stops[3]);
    for i in 0..3 {
        if t <= stops[i + 1] {
            return mix(c[i], c[i + 1], (t - stops[i]) / (stops[i + 1] - stops[i]));
        }
    }
    c[3]
}
