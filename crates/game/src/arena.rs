//! Тестовая арена: воксельный ландшафт, деревья, камни, хижина, костёр. Высоты — для физики.

use std::collections::HashMap;

use bevy::prelude::*;
use serde::Deserialize;

use crate::model::{build_mesh, load_json, v2b, vox_material};

#[derive(Deserialize)]
struct ArenaData {
    block: f32,
    w: usize,
    d: usize,
    heights: Vec<i32>,
    voxels: Vec<i32>,
    prop_scale: f32,
    models: HashMap<String, Vec<i32>>,
    props: Vec<PropData>,
}

#[derive(Deserialize)]
struct PropData {
    model: String,
    pos: [f32; 3],
    rot: f32,
}

#[derive(Resource)]
pub struct Arena {
    block: f32,
    w: usize,
    d: usize,
    heights: Vec<i32>,
    /// Круглые препятствия (деревья, камни, хижина): центр XZ и радиус.
    pub obstacles: Vec<(Vec2, f32)>,
    pub half: Vec2,
}

impl Arena {
    /// Высота земли в мировой точке (x, z).
    pub fn ground(&self, x: f32, z: f32) -> f32 {
        let vx = ((x + self.half.x) / self.block).floor() as i64;
        let vy = ((self.half.y - z) / self.block).floor() as i64;
        let vx = vx.clamp(0, self.w as i64 - 1) as usize;
        let vy = vy.clamp(0, self.d as i64 - 1) as usize;
        (self.heights[vy * self.w + vx] + 1) as f32 * self.block
    }

    /// Плавная высота (для персонажей): берём максимум соседних блоков в радиусе r.
    pub fn ground_smooth(&self, x: f32, z: f32, r: f32) -> f32 {
        let mut h = self.ground(x, z);
        for (dx, dz) in [(r, 0.0), (-r, 0.0), (0.0, r), (0.0, -r)] {
            h = h.max(self.ground(x + dx, z + dz) - self.block * 0.6);
        }
        h
    }

    /// Выталкивает точку из препятствий и не выпускает за край арены.
    pub fn resolve(&self, p: &mut Vec3, radius: f32) {
        for (c, r) in &self.obstacles {
            let d = Vec2::new(p.x, p.z) - *c;
            let min = r + radius;
            let len = d.length();
            if len < min && len > 1e-4 {
                let push = d / len * (min - len);
                p.x += push.x;
                p.z += push.y;
            }
        }
        let lim = self.half - Vec2::splat(2.0);
        p.x = p.x.clamp(-lim.x, lim.x);
        p.z = p.z.clamp(-lim.y, lim.y);
    }
}

pub fn plugin(app: &mut App) {
    app.add_systems(PreStartup, setup);
}

fn setup(
    mut commands: Commands,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
) {
    let a: ArenaData = load_json("arena.json");
    let half = Vec2::new(a.w as f32 * a.block / 2.0, a.d as f32 * a.block / 2.0);
    let mat = vox_material(&mut materials);
    // ландшафт: воксели арены, начало координат — угол, сдвигаем в центр
    commands.spawn((
        Mesh3d(meshes.add(build_mesh(&a.voxels, Vec3::ZERO, a.block))),
        MeshMaterial3d(mat.clone()),
        Transform::from_xyz(-half.x, 0.0, half.y),
    ));
    let mut obstacles = Vec::new();
    let mut cache: HashMap<String, (Handle<Mesh>, f32)> = HashMap::new();
    for p in &a.props {
        let (mesh, radius) = cache
            .entry(p.model.clone())
            .or_insert_with(|| {
                let v = &a.models[&p.model];
                let (mut x0, mut x1, mut y0, mut y1, mut z0) = (i32::MAX, i32::MIN, i32::MAX, i32::MIN, i32::MAX);
                for c in v.chunks_exact(6) {
                    x0 = x0.min(c[0]);
                    x1 = x1.max(c[0]);
                    y0 = y0.min(c[1]);
                    y1 = y1.max(c[1]);
                    z0 = z0.min(c[2]);
                }
                let origin = Vec3::new((x0 + x1 + 1) as f32 / 2.0, (y0 + y1 + 1) as f32 / 2.0, z0 as f32);
                let w = ((x1 - x0 + 1).min(y1 - y0 + 1)) as f32 * a.prop_scale;
                let r = match p.model.as_str() {
                    "oak" | "pine" => 0.45,
                    "hut" => w * 0.5,
                    "fire" => 0.5,
                    _ => w * 0.4,
                };
                (meshes.add(build_mesh(v, origin, a.prop_scale)), r)
            })
            .clone();
        let world = Vec3::new(p.pos[0] - half.x, p.pos[2] - 0.02, half.y - p.pos[1]);
        commands.spawn((
            Mesh3d(mesh),
            MeshMaterial3d(mat.clone()),
            Transform::from_translation(world).with_rotation(Quat::from_rotation_y(p.rot.to_radians())),
        ));
        obstacles.push((Vec2::new(world.x, world.z), radius));
        if p.model == "fire" {
            commands.spawn((
                PointLight { color: Color::srgb(1.0, 0.6, 0.3), intensity: 60_000.0, range: 9.0, ..default() },
                Transform::from_translation(world + Vec3::Y * 0.6),
            ));
        }
    }
    let _ = v2b(Vec3::ZERO);
    commands.insert_resource(Arena { block: a.block, w: a.w, d: a.d, heights: a.heights, obstacles, half });
}
