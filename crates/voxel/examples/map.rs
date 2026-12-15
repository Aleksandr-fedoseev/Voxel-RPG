//! Карта мира сверху: цвет поверхности + тень от рельефа + точки природы.
//! cargo run --release -p voxel --example map -- assets/game/world.json out.ppm [размер_м] [шаг_блоков]
use voxel::{Generator, WorldCfg};

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let cfg: WorldCfg = serde_json::from_str(&std::fs::read_to_string(&a[1]).unwrap()).unwrap();
    let out = &a[2];
    let size_m: f32 = a.get(3).and_then(|v| v.parse().ok()).unwrap_or(1200.0);
    let step: i32 = a.get(4).and_then(|v| v.parse().ok()).unwrap_or(2);
    // центр карты в мировых метрах (по умолчанию — 0, 0)
    let cx: f32 = a.get(5).and_then(|v| v.parse().ok()).unwrap_or(0.0);
    let cz: f32 = a.get(6).and_then(|v| v.parse().ok()).unwrap_or(0.0);
    let base = std::path::Path::new(&a[1]).parent().and_then(|p| p.parent()).unwrap_or(std::path::Path::new("."));
    let g = Generator::new(cfg, base);
    let n = (size_m / g.cfg.block) as i32 / step;
    let half = n * step / 2;
    let mut img = vec![0u8; (n * n * 3) as usize];
    for j in 0..n {
        for i in 0..n {
            let (bx, bz) = (i * step - half + (cx / g.cfg.block) as i32, j * step - half + (cz / g.cfg.block) as i32);
            let h = g.height(bx, bz);
            let top = g.block(bx, h, bz, h, g.slope(bx, bz, h));
            let c = if h < g.cfg.sea_level { g.water.map(|v| v as u8) } else { g.color(top, bx, h, bz, h) };
            // освещение с северо-запада по разнице высот
            let d = (g.height(bx - step, bz - step) - h) as f32;
            let k = (1.0 - d * 0.12).clamp(0.6, 1.3);
            let p = ((j * n + i) * 3) as usize;
            for c_i in 0..3 {
                img[p + c_i] = (c[c_i] as f32 * k).clamp(0.0, 255.0) as u8;
            }
        }
    }
    let (ox, oz) = ((cx / g.cfg.block) as i32, (cz / g.cfg.block) as i32);
    for pr in g.props(ox - half, oz - half, ox + half, oz + half) {
        let (i, j) = ((pr.pos[0] / g.cfg.block) as i32 + half - ox, (pr.pos[2] / g.cfg.block) as i32 + half - oz);
        let (i, j) = (i / step, j / step);
        if i < 0 || j < 0 || i >= n || j >= n {
            continue;
        }
        let p = ((j * n + i) * 3) as usize;
        let k = pr.kind.split('_').next().unwrap_or("");
        let c = match k {
            "pine" => [20, 70, 40],
            "oak" => [40, 110, 30],
            "birch" => [220, 220, 200],
            "rock" => [150, 150, 150],
            "flowers" => [240, 80, 160],
            _ => continue,
        };
        img[p..p + 3].copy_from_slice(&c);
    }
    let mut f = format!("P6\n{n} {n}\n255\n").into_bytes();
    f.extend_from_slice(&img);
    std::fs::write(out, f).unwrap();
}
