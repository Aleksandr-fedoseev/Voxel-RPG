//! Воксельные модели: загрузка JSON из tools/voxel/export_game.py, мешинг с AO, иерархия частей.

use std::collections::HashMap;

use bevy::asset::RenderAssetUsages;
use bevy::mesh::{Indices, PrimitiveTopology};
use bevy::prelude::*;
use serde::Deserialize;

pub const ASSETS: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/../../assets/game/");

#[derive(Deserialize, Clone)]
pub struct PartData {
    pub name: String,
    pub parent: String,
    pub pivot: [f32; 3],
    pub voxels: Vec<i32>,
}

#[derive(Deserialize, Clone)]
pub struct ModelData {
    pub scale: f32,
    pub parts: Vec<PartData>,
    #[serde(default)]
    pub shoulder_r: Option<[f32; 3]>,
}

pub fn load_json<T: for<'de> Deserialize<'de>>(file: &str) -> T {
    let path = format!("{ASSETS}{file}");
    let s = std::fs::read_to_string(&path).unwrap_or_else(|e| panic!("{path}: {e}"));
    serde_json::from_str(&s).unwrap_or_else(|e| panic!("{path}: {e}"))
}

/// Воксельные оси (x вправо, y назад, z вверх) → Bevy (x, y вверх, z вперёд модели).
pub fn v2b(p: Vec3) -> Vec3 {
    Vec3::new(p.x, p.z, -p.y)
}

pub fn srgb_lin(c: i32) -> f32 {
    let v = c as f32 / 255.0;
    if v <= 0.04045 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) }
}

const FACES: [([i32; 3], [[i32; 3]; 4]); 6] = [
    ([1, 0, 0], [[1, 0, 0], [1, 1, 0], [1, 1, 1], [1, 0, 1]]),
    ([-1, 0, 0], [[0, 0, 0], [0, 0, 1], [0, 1, 1], [0, 1, 0]]),
    ([0, 1, 0], [[0, 1, 0], [0, 1, 1], [1, 1, 1], [1, 1, 0]]),
    ([0, -1, 0], [[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]]),
    ([0, 0, 1], [[0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]]),
    ([0, 0, -1], [[0, 0, 0], [0, 1, 0], [1, 1, 0], [1, 0, 0]]),
];
const AO: [f32; 4] = [0.45, 0.64, 0.82, 1.0];

/// Меш из вокселей [x,y,z,r,g,b,…] с отсечением скрытых граней и вершинным AO.
/// `origin` — точка в воксельных координатах, которая станет (0,0,0) меша.
pub fn build_mesh(vox: &[i32], origin: Vec3, scale: f32) -> Mesh {
    let mut occ: HashMap<IVec3, [i32; 3]> = HashMap::with_capacity(vox.len() / 6);
    for v in vox.chunks_exact(6) {
        occ.insert(IVec3::new(v[0], v[1], v[2]), [v[3], v[4], v[5]]);
    }
    let solid = |p: IVec3| occ.contains_key(&p);
    let mut pos = Vec::new();
    let mut nrm = Vec::new();
    let mut col = Vec::new();
    let mut idx: Vec<u32> = Vec::new();
    for (&p, c) in &occ {
        let lc = [srgb_lin(c[0]), srgb_lin(c[1]), srgb_lin(c[2])];
        for (n, corners) in FACES.iter() {
            let n = IVec3::from_array(*n);
            if solid(p + n) {
                continue;
            }
            let axes: Vec<usize> = (0..3).filter(|&a| n[a] == 0).collect();
            let base = pos.len() as u32;
            let mut ao = [3usize; 4];
            for (i, cr) in corners.iter().enumerate() {
                let cr = IVec3::from_array(*cr);
                let mut d1 = IVec3::ZERO;
                let mut d2 = IVec3::ZERO;
                d1[axes[0]] = if cr[axes[0]] == 1 { 1 } else { -1 };
                d2[axes[1]] = if cr[axes[1]] == 1 { 1 } else { -1 };
                let s1 = solid(p + n + d1) as usize;
                let s2 = solid(p + n + d2) as usize;
                let cc = solid(p + n + d1 + d2) as usize;
                ao[i] = if s1 == 1 && s2 == 1 { 0 } else { 3 - (s1 + s2 + cc) };
                let local = (p + cr).as_vec3() - origin;
                pos.push(v2b(local * scale).to_array());
                nrm.push(v2b(n.as_vec3()).to_array());
                let k = AO[ao[i]];
                col.push([lc[0] * k, lc[1] * k, lc[2] * k, 1.0]);
            }
            if ao[0] + ao[2] > ao[1] + ao[3] {
                idx.extend_from_slice(&[base, base + 1, base + 2, base, base + 2, base + 3]);
            } else {
                idx.extend_from_slice(&[base + 1, base + 2, base + 3, base + 1, base + 3, base]);
            }
        }
    }
    let mut mesh = Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::default());
    mesh.insert_attribute(Mesh::ATTRIBUTE_POSITION, pos);
    mesh.insert_attribute(Mesh::ATTRIBUTE_NORMAL, nrm);
    mesh.insert_attribute(Mesh::ATTRIBUTE_COLOR, col);
    mesh.insert_indices(Indices::U32(idx));
    mesh
}

/// Готовая к спавну модель: меши частей и их положение относительно родителя.
pub struct ModelAsset {
    pub data: ModelData,
    #[allow(dead_code)]
    pub root_origin: Vec3,
    pub parts: Vec<PartAsset>,
    /// Максимальная высота модели в метрах (для полосок HP, цифр урона).
    pub height: f32,
}

pub struct PartAsset {
    pub name: String,
    pub parent: Option<usize>,
    pub mesh: Handle<Mesh>,
    pub rest: Vec3,
    /// Локальные (относительно сустава) координаты вокселей в метрах и их цвета — для разлёта при смерти.
    pub cubes: Vec<(Vec3, [i32; 3])>,
    /// Длина оружия вдоль +Y.
    #[allow(dead_code)]
    pub reach: f32,
}

impl ModelAsset {
    pub fn new(data: ModelData, meshes: &mut Assets<Mesh>) -> Self {
        let torso = data.parts.iter().find(|p| p.name == "torso").expect("нет torso");
        let root_origin = Vec3::new(torso.pivot[0], torso.pivot[1], 0.0);
        let s = data.scale;
        let mut parts: Vec<PartAsset> = Vec::new();
        let mut zmax = 0i32;
        for p in &data.parts {
            let pivot = Vec3::from_array(p.pivot);
            let parent = parts.iter().position(|q| q.name == p.parent);
            let parent_pivot = parent
                .map(|i| Vec3::from_array(data.parts[i].pivot))
                .unwrap_or(root_origin);
            let mut cubes = Vec::new();
            let mut reach: f32 = 0.0;
            for v in p.voxels.chunks_exact(6) {
                zmax = zmax.max(v[2] + 1);
                let c = Vec3::new(v[0] as f32 + 0.5, v[1] as f32 + 0.5, v[2] as f32 + 0.5);
                let local = v2b((c - pivot) * s);
                reach = reach.max(local.y);
                cubes.push((local, [v[3], v[4], v[5]]));
            }
            parts.push(PartAsset {
                name: p.name.clone(),
                parent,
                mesh: meshes.add(build_mesh(&p.voxels, pivot, s)),
                rest: v2b((pivot - parent_pivot) * s),
                cubes,
                reach,
            });
        }
        let height = zmax as f32 * s;
        Self { data, root_origin, parts, height }
    }
}

/// Часть модели (сустав) с позой покоя.
#[derive(Component)]
pub struct Part {
    #[allow(dead_code)]
    pub name: &'static str,
    pub rest: Vec3,
    pub index: usize,
}

fn intern(name: &str) -> &'static str {
    match name {
        "torso" => "torso",
        "head" => "head",
        "leg_l" => "leg_l",
        "leg_r" => "leg_r",
        "hand_l" => "hand_l",
        "hand_r" => "hand_r",
        "arm_l" => "hand_l",
        "arm_r" => "hand_r",
        "weapon" => "weapon",
        _ => "other",
    }
}

/// Спавнит части модели под `body`. Возвращает сущности частей по индексу.
pub fn spawn_parts(
    commands: &mut Commands,
    asset: &ModelAsset,
    material: Handle<StandardMaterial>,
    body: Entity,
) -> Vec<Entity> {
    let mut ents: Vec<Entity> = Vec::with_capacity(asset.parts.len());
    for (i, p) in asset.parts.iter().enumerate() {
        let parent = p.parent.map(|j| ents[j]).unwrap_or(body);
        let e = commands
            .spawn((
                Mesh3d(p.mesh.clone()),
                MeshMaterial3d(material.clone()),
                Transform::from_translation(p.rest),
                Part { name: intern(&p.name), rest: p.rest, index: i },
                ChildOf(parent),
            ))
            .id();
        ents.push(e);
    }
    ents
}

pub fn vox_material(materials: &mut Assets<StandardMaterial>) -> Handle<StandardMaterial> {
    materials.add(StandardMaterial {
        base_color: Color::WHITE,
        perceptual_roughness: 0.88,
        reflectance: 0.15,
        ..default()
    })
}
