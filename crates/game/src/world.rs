//! Мир на воксельном ядре (crates/voxel): столбцы чанков вокруг героя строятся в фоновых
//! потоках и подгружаются/выгружаются по мере движения; на чанках — природа; ручные места
//! (поляна с хижиной) ставятся отдельно. Для физики — высота земли и круглые препятствия.

use std::collections::{HashMap, HashSet};
use std::sync::Arc;

use bevy::asset::RenderAssetUsages;
use bevy::mesh::{Indices, PrimitiveTopology};
use bevy::prelude::*;
use bevy::tasks::{block_on, AsyncComputeTaskPool, Task};
use serde::Deserialize;
use voxel::{build_chunk, build_water, column_range, ChunkPos, Generator, MeshData, Prop, WorldCfg, CHUNK};

use crate::model::{build_mesh, load_json, vox_material};

pub fn plugin(app: &mut App) {
    app.add_systems(PreStartup, setup).add_systems(Update, (stream, sway, occlusion));
}

/// Дерево, которое может заслонить героя от камеры: вертикальный цилиндр (основание, высота, радиус).
#[derive(Component)]
struct Occluder {
    base: Vec3,
    height: f32,
    radius: f32,
    /// 0 — обычное, 1 — полупрозрачное (заслоняет героя), 2 — скрыто (камера внутри кроны).
    state: u8,
}

/// Размер модели природы (высота и полуширина, м) — для заслонения.
fn model_size(v: &[i32], scale: f32) -> (f32, f32) {
    let (mut x0, mut x1, mut y0, mut y1, mut z0, mut z1) = (i32::MAX, i32::MIN, i32::MAX, i32::MIN, i32::MAX, i32::MIN);
    for c in v.chunks_exact(6) {
        x0 = x0.min(c[0]);
        x1 = x1.max(c[0]);
        y0 = y0.min(c[1]);
        y1 = y1.max(c[1]);
        z0 = z0.min(c[2]);
        z1 = z1.max(c[2]);
    }
    ((z1 - z0 + 1) as f32 * scale, (x1 - x0 + 1).max(y1 - y0 + 1) as f32 * scale * 0.5)
}

/// Мир для физики и спавна: высота земли и препятствия (деревья, камни, хижина).
#[derive(Resource)]
pub struct Terrain {
    pub wgen: Arc<Generator>,
    block: f32,
    /// Препятствия по столбцам чанков: центр XZ и радиус.
    obstacles: HashMap<(i32, i32), Vec<(Vec2, f32)>>,
}

impl Terrain {
    fn col_of(&self, x: f32, z: f32) -> (i32, i32) {
        let s = CHUNK as f32 * self.block;
        ((x / s).floor() as i32, (z / s).floor() as i32)
    }

    /// Высота земли в мировой точке (x, z).
    pub fn ground(&self, x: f32, z: f32) -> f32 {
        let (bx, bz) = ((x / self.block).floor() as i32, (z / self.block).floor() as i32);
        (self.wgen.height(bx, bz) + 1) as f32 * self.block
    }

    /// Плавная высота (для персонажей): максимум соседних блоков в радиусе r.
    pub fn ground_smooth(&self, x: f32, z: f32, r: f32) -> f32 {
        let mut h = self.ground(x, z);
        for (dx, dz) in [(r, 0.0), (-r, 0.0), (0.0, r), (0.0, -r)] {
            h = h.max(self.ground(x + dx, z + dz) - self.block * 0.6);
        }
        h
    }

    /// Выталкивает точку из препятствий соседних столбцов.
    pub fn resolve(&self, p: &mut Vec3, radius: f32) {
        let (cx, cz) = self.col_of(p.x, p.z);
        for dz in -1..=1 {
            for dx in -1..=1 {
                let Some(list) = self.obstacles.get(&(cx + dx, cz + dz)) else { continue };
                for (c, r) in list {
                    let d = Vec2::new(p.x, p.z) - *c;
                    let min = r + radius;
                    let len = d.length();
                    if len < min && len > 1e-4 {
                        let push = d / len * (min - len);
                        p.x += push.x;
                        p.z += push.y;
                    }
                }
            }
        }
    }

    /// Высота поверхности воды (моря, озёр и реки — уровень один).
    pub fn water_level(&self) -> f32 {
        (self.wgen.cfg.sea_level + 1) as f32 * self.block - 0.12
    }

    /// Точка внутри препятствия (ствол, камень) с запасом pad — для камеры.
    pub fn inside_obstacle(&self, p: Vec3, pad: f32) -> bool {
        let (cx, cz) = self.col_of(p.x, p.z);
        (-1..=1).any(|dz| {
            (-1..=1).any(|dx| {
                self.obstacles.get(&(cx + dx, cz + dz)).is_some_and(|list| {
                    list.iter().any(|(c, r)| Vec2::new(p.x, p.z).distance(*c) < r + pad)
                })
            })
        })
    }

    fn add_obstacle(&mut self, at: Vec2, r: f32) {
        let key = self.col_of(at.x, at.y);
        self.obstacles.entry(key).or_default().push((at, r));
    }
}

/// Модели построек (arena.json: хижина, костёр, старые дерево/ель/камень).
#[derive(Deserialize)]
struct PropFile {
    prop_scale: f32,
    models: HashMap<String, Vec<i32>>,
}

/// Набор природы (nature.json от воркера: oak_1, grass_2, flowers_3, …).
#[derive(Deserialize)]
struct NatureFile {
    scale: f32,
    models: HashMap<String, Vec<i32>>,
}

/// Качание на ветру: наклон вокруг основания (основание модели — в начале координат).
#[derive(Component)]
struct Sway {
    base: Quat,
    amp: f32,
    phase: f32,
}

/// Насколько гнётся вид на ветру (рад): трава и цветы сильно, кусты слабее, деревья чуть-чуть.
fn sway_amp(kind: &str) -> f32 {
    match kind.split('_').next().unwrap_or("") {
        "grass" | "flowers" | "fern" | "reeds" => 0.09,
        "bush" => 0.035,
        "oak" | "birch" | "pine" => 0.012,
        _ => 0.0,
    }
}

/// Крона лиственного дерева в осях модели: центр и радиус (м), материалы листьев (цвета из кроны).
struct Crown {
    center: Vec3,
    radius: f32,
    mats: Vec<Handle<StandardMaterial>>,
}

/// Лиственное дерево в мире — из его кроны падают листья (leaves.rs).
#[derive(Component)]
pub struct LeafTree {
    pub center: Vec3,
    pub radius: f32,
    pub mats: Vec<Handle<StandardMaterial>>,
}

/// Крона по вокселям листвы (зелёные/жёлто-зелёные) модели дуба или берёзы.
fn crown_of(v: &[i32], scale: f32, materials: &mut Assets<StandardMaterial>) -> Option<Crown> {
    let (mut x0, mut x1, mut y0, mut y1, mut z0) = (i32::MAX, i32::MIN, i32::MAX, i32::MIN, i32::MAX);
    for c in v.chunks_exact(6) {
        x0 = x0.min(c[0]);
        x1 = x1.max(c[0]);
        y0 = y0.min(c[1]);
        y1 = y1.max(c[1]);
        z0 = z0.min(c[2]);
    }
    let origin = Vec3::new((x0 + x1 + 1) as f32 / 2.0, (y0 + y1 + 1) as f32 / 2.0, z0 as f32);
    let leaf: Vec<&[i32]> = v.chunks_exact(6).filter(|c| c[4] as f32 >= c[3] as f32 * 0.9 && c[4] as f32 > c[5] as f32 * 1.2).collect();
    if leaf.len() < 30 {
        return None;
    }
    let (mut lo, mut hi, mut rgb) = (Vec3::splat(f32::MAX), Vec3::splat(f32::MIN), Vec3::ZERO);
    for c in &leaf {
        let p = Vec3::new(c[0] as f32, c[1] as f32, c[2] as f32);
        lo = lo.min(p);
        hi = hi.max(p);
        rgb += Vec3::new(c[3] as f32, c[4] as f32, c[5] as f32) / 255.0;
    }
    let rgb = rgb / leaf.len() as f32;
    let center = crate::model::v2b(((lo + hi + Vec3::ONE) * 0.5 - origin) * scale);
    let radius = (hi.x - lo.x).max(hi.y - lo.y) * 0.5 * scale;
    // три оттенка: как в кроне, светлее и с желтизной (осенний лист)
    let mats = [rgb, rgb * 1.2, Vec3::new(rgb.x * 1.35 + 0.08, rgb.y * 1.1, rgb.z * 0.6)]
        .into_iter()
        .map(|c| {
            materials.add(StandardMaterial {
                base_color: Color::srgb(c.x.min(1.0), c.y.min(1.0), c.z.min(1.0)),
                perceptual_roughness: 0.9,
                ..default()
            })
        })
        .collect();
    Some(Crown { center, radius, mats })
}

/// Загруженный столбец чанков: меши и природа.
struct Column {
    ents: Vec<Entity>,
}

/// Результат фоновой задачи: меши чанков столбца и природа на нём.
struct ColumnBuild {
    /// Меши чанков: (позиция, твёрдое, вода).
    meshes: Vec<(ChunkPos, MeshData, MeshData)>,
    props: Vec<Prop>,
}

#[derive(Resource)]
struct Streamer {
    mat: Handle<StandardMaterial>,
    water: Handle<StandardMaterial>,
    props: HashMap<String, Handle<Mesh>>,
    crowns: HashMap<String, Crown>,
    /// Высокие модели (деревья): высота и полуширина — заслоняют героя, их делаем прозрачными.
    tall: HashMap<String, (f32, f32)>,
    /// Полупрозрачный вариант материала природы — для деревьев между камерой и героем.
    faded: Handle<StandardMaterial>,
    loaded: HashMap<(i32, i32), Column>,
    tasks: Vec<((i32, i32), Task<ColumnBuild>)>,
    view: i32,
}

/// Сколько столбцов строится одновременно.
const IN_FLIGHT: usize = 6;

fn setup(mut commands: Commands, mut meshes: ResMut<Assets<Mesh>>, mut materials: ResMut<Assets<StandardMaterial>>) {
    let cfg: WorldCfg = load_json("world.json");
    let view = cfg.view_chunks;
    let wgen = Arc::new(Generator::new(cfg, std::path::Path::new(concat!(env!("CARGO_MANIFEST_DIR"), "/../../assets"))));
    let mat = vox_material(&mut materials);
    let water = materials.add(StandardMaterial {
        base_color: Color::srgba(1.0, 1.0, 1.0, 0.72),
        alpha_mode: AlphaMode::Blend,
        perceptual_roughness: 0.08,
        reflectance: 0.6,
        ..default()
    });
    let faded = materials.add(StandardMaterial {
        base_color: Color::srgba(1.0, 1.0, 1.0, 0.28),
        alpha_mode: AlphaMode::Blend,
        perceptual_roughness: 0.88,
        reflectance: 0.15,
        ..default()
    });
    let pf: PropFile = load_json("arena.json");
    let mut props = HashMap::new();
    let mut crowns = HashMap::new();
    let mut tall = HashMap::new();
    for (name, v) in &pf.models {
        props.insert(name.clone(), meshes.add(prop_mesh(v, pf.prop_scale)));
    }
    if std::path::Path::new(&format!("{}nature.json", crate::model::ASSETS)).exists() {
        let nf: NatureFile = load_json("nature.json");
        for (name, v) in &nf.models {
            props.insert(name.clone(), meshes.add(prop_mesh(v, nf.scale)));
            let size = model_size(v, nf.scale);
            if size.0 > 3.0 {
                tall.insert(name.clone(), size);
            }
            if name.starts_with("oak") || name.starts_with("birch") {
                if let Some(c) = crown_of(v, nf.scale, &mut materials) {
                    crowns.insert(name.clone(), c);
                }
            }
        }
    }
    let mut terrain = Terrain { wgen: wgen.clone(), block: wgen.cfg.block, obstacles: HashMap::new() };
    // ручное место — поляна: хижина и костёр (позже — деревни и данжи из своих файлов)
    for (name, x, z, rot, r) in [("hut", 8.0, 7.0, 200.0f32, 2.6), ("fire", 4.5, 4.0, 0.0, 0.5)] {
        let Some(mesh) = props.get(name) else { continue };
        let pos = Vec3::new(x, terrain.ground(x, z) - 0.02, z);
        commands.spawn((
            Mesh3d(mesh.clone()),
            MeshMaterial3d(mat.clone()),
            Transform::from_translation(pos).with_rotation(Quat::from_rotation_y(rot.to_radians())),
        ));
        terrain.add_obstacle(Vec2::new(x, z), r);
        if name == "fire" {
            commands.spawn((
                PointLight { color: Color::srgb(1.0, 0.6, 0.3), intensity: 60_000.0, range: 9.0, ..default() },
                Transform::from_translation(pos + Vec3::Y * 0.6),
            ));
        }
    }
    commands.insert_resource(terrain);
    commands.insert_resource(Streamer { mat, water, props, crowns, tall, faded, loaded: HashMap::new(), tasks: Vec::new(), view });
}

/// Меш модели природы: основание по центру, низ — на земле.
fn prop_mesh(v: &[i32], scale: f32) -> Mesh {
    let (mut x0, mut x1, mut y0, mut y1, mut z0) = (i32::MAX, i32::MIN, i32::MAX, i32::MIN, i32::MAX);
    for c in v.chunks_exact(6) {
        x0 = x0.min(c[0]);
        x1 = x1.max(c[0]);
        y0 = y0.min(c[1]);
        y1 = y1.max(c[1]);
        z0 = z0.min(c[2]);
    }
    let origin = Vec3::new((x0 + x1 + 1) as f32 / 2.0, (y0 + y1 + 1) as f32 / 2.0, z0 as f32);
    build_mesh(v, origin, scale)
}

fn to_mesh(m: MeshData) -> Mesh {
    let mut mesh = Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::RENDER_WORLD);
    mesh.insert_attribute(Mesh::ATTRIBUTE_POSITION, m.positions);
    mesh.insert_attribute(Mesh::ATTRIBUTE_NORMAL, m.normals);
    mesh.insert_attribute(Mesh::ATTRIBUTE_COLOR, m.colors);
    mesh.insert_indices(Indices::U32(m.indices));
    mesh
}

/// Подгрузка столбцов вокруг героя (ближние — первыми) и выгрузка дальних.
fn stream(
    mut commands: Commands,
    mut meshes: ResMut<Assets<Mesh>>,
    mut st: ResMut<Streamer>,
    mut terrain: ResMut<Terrain>,
    player: Query<&Transform, With<crate::player::Player>>,
) {
    let Ok(pt) = player.single() else { return };
    let bs = terrain.block;
    let side = CHUNK as f32 * bs;
    let (pcx, pcz) = ((pt.translation.x / side).floor() as i32, (pt.translation.z / side).floor() as i32);
    let r = st.view;

    // готовые столбцы → сущности
    let mut done = Vec::new();
    let mut i = 0;
    while i < st.tasks.len() {
        if st.tasks[i].1.is_finished() {
            let (key, task) = st.tasks.swap_remove(i);
            done.push((key, block_on(task)));
        } else {
            i += 1;
        }
    }
    for (key, build) in done {
        let mut ents = Vec::new();
        for (cp, md, wd) in build.meshes {
            let origin = Vec3::new(cp.x as f32, cp.y as f32, cp.z as f32) * side;
            for (data, mat) in [(md, st.mat.clone()), (wd, st.water.clone())] {
                if data.indices.is_empty() {
                    continue;
                }
                ents.push(
                    commands
                        .spawn((Mesh3d(meshes.add(to_mesh(data))), MeshMaterial3d(mat), Transform::from_translation(origin)))
                        .id(),
                );
            }
        }
        for p in build.props {
            // нет модели (набор природы ещё не готов) — берём старую по началу имени: oak_2 → oak
            let base = p.kind.split('_').next().unwrap_or("");
            let Some(mesh) = st.props.get(&p.kind).or_else(|| st.props.get(base)) else { continue };
            let rot = Quat::from_rotation_y(p.rot.to_radians());
            let amp = sway_amp(&p.kind);
            let pos = Vec3::new(p.pos[0], p.pos[1] - 0.02, p.pos[2]);
            let mut e = commands.spawn((
                Mesh3d(mesh.clone()),
                MeshMaterial3d(st.mat.clone()),
                Transform::from_translation(pos).with_rotation(rot).with_scale(Vec3::splat(p.scale)),
                Sway { base: rot, amp, phase: p.pos[0] * 0.37 + p.pos[2] * 0.21 },
            ));
            if let Some(&(h, r)) = st.tall.get(&p.kind) {
                e.insert(Occluder { base: pos, height: h * p.scale, radius: r * p.scale * 0.8, state: 0 });
            }
            if let Some(c) = st.crowns.get(&p.kind) {
                e.insert(LeafTree { center: pos + rot * c.center * p.scale, radius: c.radius * p.scale, mats: c.mats.clone() });
            }
            ents.push(e.id());
            if p.radius > 0.0 {
                terrain.add_obstacle(Vec2::new(pos.x, pos.z), p.radius);
            }
        }
        st.loaded.insert(key, Column { ents });
    }

    // выгрузка дальних (с запасом, чтобы не мигало на границе)
    let far: Vec<(i32, i32)> = st
        .loaded
        .keys()
        .filter(|(x, z)| (x - pcx).pow(2) + (z - pcz).pow(2) > (r + 1).pow(2))
        .copied()
        .collect();
    for key in far {
        if let Some(col) = st.loaded.remove(&key) {
            for e in col.ents {
                commands.entity(e).despawn();
            }
        }
        terrain.obstacles.remove(&key);
    }

    // новые столбцы: ближние первыми
    if st.tasks.len() >= IN_FLIGHT {
        return;
    }
    let busy: HashSet<(i32, i32)> = st.tasks.iter().map(|(k, _)| *k).collect();
    let mut want: Vec<(i32, (i32, i32))> = Vec::new();
    for dz in -r..=r {
        for dx in -r..=r {
            let d2 = dx * dx + dz * dz;
            let key = (pcx + dx, pcz + dz);
            if d2 <= r * r && !st.loaded.contains_key(&key) && !busy.contains(&key) {
                want.push((d2, key));
            }
        }
    }
    want.sort_unstable();
    let pool = AsyncComputeTaskPool::get();
    for (_, key) in want.into_iter().take(IN_FLIGHT - st.tasks.len()) {
        let wgen = terrain.wgen.clone();
        let task = pool.spawn(async move {
            let (lo, hi) = column_range(&wgen, key.0, key.1);
            let mut meshes = Vec::new();
            for cy in lo.div_euclid(CHUNK)..=hi.div_euclid(CHUNK) {
                let cp = ChunkPos { x: key.0, y: cy, z: key.1 };
                meshes.push((cp, build_chunk(&wgen, cp), build_water(&wgen, cp)));
            }
            let (x0, z0) = (key.0 * CHUNK, key.1 * CHUNK);
            let props = wgen.props(x0, z0, x0 + CHUNK, z0 + CHUNK);
            ColumnBuild { meshes, props }
        });
        st.tasks.push((key, task));
    }
}

/// Ветер: порывы бегут волной по миру (фаза зависит от места), качаем только то, что рядом с камерой.
fn sway(time: Res<Time>, cam: Query<&Transform, (With<Camera3d>, Without<Sway>)>, mut q: Query<(&Sway, &mut Transform)>) {
    let Ok(c) = cam.single() else { return };
    let t = time.elapsed_secs();
    let gust = 0.7 + 0.3 * (t * 0.31).sin();
    for (s, mut tr) in &mut q {
        if s.amp <= 0.0 || tr.translation.distance_squared(c.translation) > 60.0 * 60.0 {
            continue;
        }
        let a = s.amp * gust * ((t * 1.7 + s.phase).sin() + 0.35 * (t * 3.1 + s.phase * 1.3).sin());
        tr.rotation = Quat::from_rotation_x(a) * Quat::from_rotation_z(a * 0.4) * s.base;
    }
}

/// Деревья между камерой и героем становятся полупрозрачными (как в Cube World), чтобы в лесу было
/// видно героя; возвращаются, когда перестают заслонять.
fn occlusion(
    st: Res<Streamer>,
    cam: Query<&Transform, (With<Camera3d>, Without<Occluder>)>,
    player: Query<&Transform, (With<crate::player::Player>, Without<Occluder>)>,
    mut q: Query<(&mut Occluder, &mut MeshMaterial3d<StandardMaterial>, &mut Visibility)>,
) {
    let (Ok(c), Ok(p)) = (cam.single(), player.single()) else { return };
    let a = c.translation;
    let b = p.translation + Vec3::Y * 0.9;
    let (a2, b2) = (Vec2::new(a.x, a.z), Vec2::new(b.x, b.z));
    let ab = b2 - a2;
    let len2 = ab.length_squared().max(1e-4);
    let reach = a.distance(b) + 12.0;
    for (mut o, mut mat, mut vis) in &mut q {
        let o2 = Vec2::new(o.base.x, o.base.z);
        // камера внутри кроны — прозрачная крона залила бы весь кадр, прячем дерево целиком
        let inside = o2.distance(a2) < o.radius * 1.1 && a.y > o.base.y + o.height * 0.3 && a.y < o.base.y + o.height + 0.5;
        let block = if o2.distance_squared(a2) > reach * reach {
            false
        } else {
            // ближайшая к оси дерева точка отрезка камера→герой (в плане) и её высота
            let t = ((o2 - a2).dot(ab) / len2).clamp(0.0, 1.0);
            let y = a.y + (b.y - a.y) * t;
            (a2 + ab * t).distance(o2) < o.radius && y > o.base.y && y < o.base.y + o.height && t < 0.97
        };
        let state = if inside { 2 } else { u8::from(block) };
        if state != o.state {
            o.state = state;
            mat.0 = if state == 1 { st.faded.clone() } else { st.mat.clone() };
            *vis = if state == 2 { Visibility::Hidden } else { Visibility::Inherited };
        }
    }
}

