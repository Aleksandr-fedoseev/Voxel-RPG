//! Карта мира сверху: цвет поверхности + тень от рельефа + точки природы.
//! cargo run --release -p voxel --example map -- assets/game/world.json out.ppm [размер_м] [шаг_блоков]
use voxel::{Generator, WorldCfg};

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let cfg: WorldCfg = serde_json::from_str(&std::fs::read_to_string(&a[1]).unwrap()).unwrap();
    let out = &a[2];
    let size_m: f32 = a.get(3).and_then(|v| v.parse().ok()).unwrap_or(1200.0);
    let step: i32 = a.get(4).and_then(|v| v.parse().ok()).unwrap_or(2);
    let g = Generator::new(cfg);
    let n = (size_m / g.cfg.block) as i32 / step;
    let half = n * step / 2;
    let mut img = vec![0u8; (n * n * 3) as usize];
    for j in 0..n {
        for i in 0..n {
            let (bx, bz) = (i * step - half, j * step - half);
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
    for pr in g.props(-half, -half, half, half) {
        let (i, j) = ((pr.pos[0] / g.cfg.block) as i32 + half, (pr.pos[2] / g.cfg.block) as i32 + half);
        let (i, j) = (i / step, j / step);
        if i < 0 || j < 0 || i >= n || j >= n {
            continue;
        }
        let p = ((j * n + i) * 3) as usize;
        let c = match pr.kind.as_str() {
            "pine" => [20, 70, 40],
            "oak" => [40, 110, 30],
            "rock" => [150, 150, 150],
            _ => continue,
        };
        img[p..p + 3].copy_from_slice(&c);
    }
    let mut f = format!("P6\n{n} {n}\n255\n").into_bytes();
    f.extend_from_slice(&img);
    std::fs::write(out, f).unwrap();
}
