//! Небо и даль: градиентный купол (глубокий синий в зените → дымка у горизонта), море до
//! горизонта за подгруженными чанками, медленно плывущие облака из крупных вокселей.

use bevy::asset::RenderAssetUsages;
use bevy::light::NotShadowCaster;
use bevy::mesh::VertexAttributeValues;
use bevy::prelude::*;

use crate::model::build_mesh;

/// Цвет дымки у горизонта — его же берёт туман камеры.
pub const HORIZON: Color = Color::srgb(0.70, 0.84, 0.96);
const ZENITH: [f32; 3] = [0.16, 0.42, 0.86];
const HAZE: [f32; 3] = [0.70, 0.84, 0.96];
/// Море за пределами подгруженного мира (ниже морского дна, тает в дымке).
const FAR_SEA: Color = Color::srgb(0.2, 0.5, 0.78);

pub fn plugin(app: &mut App) {
    app.add_systems(Startup, setup).add_systems(PostUpdate, (drift, follow));
}

#[derive(Component)]
struct Clouds;

/// Небо, облака и море-горизонт едут за камерой по горизонтали: мир большой, а они «на бесконечности».
#[derive(Component)]
struct FollowCam;

fn srgb_to_lin(c: f32) -> f32 {
    if c <= 0.04045 { c / 12.92 } else { ((c + 0.055) / 1.055).powf(2.4) }
}

fn setup(mut commands: Commands, mut meshes: ResMut<Assets<Mesh>>, mut materials: ResMut<Assets<StandardMaterial>>) {
    // купол: цвет по высоте точки, без света и тумана
    let mut dome = Sphere::new(420.0).mesh().uv(48, 24);
    if let Some(VertexAttributeValues::Float32x3(pos)) = dome.attribute(Mesh::ATTRIBUTE_POSITION) {
        let cols: Vec<[f32; 4]> = pos
            .iter()
            .map(|p| {
                let k = (p[1] / 420.0).max(0.0).powf(0.55);
                let c = |i: usize| srgb_to_lin(HAZE[i] + (ZENITH[i] - HAZE[i]) * k);
                [c(0), c(1), c(2), 1.0]
            })
            .collect();
        dome.insert_attribute(Mesh::ATTRIBUTE_COLOR, cols);
    }
    commands.spawn((
        Mesh3d(meshes.add(dome)),
        MeshMaterial3d(materials.add(StandardMaterial {
            base_color: Color::WHITE,
            unlit: true,
            fog_enabled: false,
            cull_mode: None,
            ..default()
        })),
        Transform::IDENTITY,
        NotShadowCaster,
        FollowCam,
    ));
    // море до горизонта: остров окружён водой, дальше подгруженных чанков — эта плоскость
    commands.spawn((
        Mesh3d(meshes.add(Plane3d::default().mesh().size(5000.0, 5000.0))),
        MeshMaterial3d(materials.add(StandardMaterial {
            base_color: FAR_SEA,
            perceptual_roughness: 1.0,
            ..default()
        })),
        Transform::from_xyz(0.0, 0.45, 0.0),
        NotShadowCaster,
        FollowCam,
    ));
    // облака: несколько сплюснутых сфер из вокселей по 2 м, верх белый, низ голубовато-серый
    let mut vox: Vec<i32> = Vec::new();
    let mut seed = 7u32;
    let mut rnd = || {
        seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
        (seed >> 8) as f32 / (1u32 << 24) as f32
    };
    for i in 0..11 {
        let ang = i as f32 / 11.0 * std::f32::consts::TAU + rnd() * 0.4;
        let dist = 45.0 + rnd() * 45.0;
        let (cx, cy, cz) = (ang.cos() * dist, ang.sin() * dist, 24.0 + rnd() * 8.0);
        let blobs = 3 + (rnd() * 3.0) as i32;
        for b in 0..blobs {
            let (bx, by) = (cx + (b as f32 - blobs as f32 / 2.0) * 4.5 + rnd() * 2.0, cy + (rnd() - 0.5) * 6.0);
            let (rx, ry, rz) = (4.0 + rnd() * 3.0, 3.0 + rnd() * 2.5, 1.8 + rnd() * 1.2);
            let bz = cz + rnd() * 1.5;
            let s = 2.0;
            let (x0, x1) = (((bx - rx) / s).floor() as i32, ((bx + rx) / s).ceil() as i32);
            let (y0, y1) = (((by - ry) / s).floor() as i32, ((by + ry) / s).ceil() as i32);
            let (z0, z1) = (((bz - rz) / s).floor() as i32, ((bz + rz) / s).ceil() as i32);
            for x in x0..=x1 {
                for y in y0..=y1 {
                    for z in z0..=z1 {
                        let (px, py, pz) = ((x as f32 + 0.5) * s, (y as f32 + 0.5) * s, (z as f32 + 0.5) * s);
                        let d = ((px - bx) / rx).powi(2) + ((py - by) / ry).powi(2) + ((pz - bz) / rz).powi(2);
                        if d <= 1.0 {
                            let k = ((pz - (bz - rz)) / (2.0 * rz)).clamp(0.0, 1.0);
                            let c = |lo: f32, hi: f32| (lo + (hi - lo) * k).round() as i32;
                            vox.extend_from_slice(&[x, y, z, c(196.0, 255.0), c(210.0, 255.0), c(228.0, 255.0)]);
                        }
                    }
                }
            }
        }
    }
    let mut mesh = build_mesh(&vox, Vec3::ZERO, 2.0);
    mesh.asset_usage = RenderAssetUsages::default();
    commands.spawn((
        Mesh3d(meshes.add(mesh)),
        MeshMaterial3d(materials.add(StandardMaterial {
            base_color: Color::WHITE,
            unlit: true,
            fog_enabled: false,
            ..default()
        })),
        Transform::IDENTITY,
        NotShadowCaster,
        Clouds,
        FollowCam,
    ));
}

fn drift(time: Res<Time>, mut q: Query<&mut Transform, With<Clouds>>) {
    for mut t in &mut q {
        t.rotate_y(time.delta_secs() * 0.004);
    }
}

fn follow(cam: Query<&Transform, (With<Camera3d>, Without<FollowCam>)>, mut q: Query<&mut Transform, With<FollowCam>>) {
    let Ok(c) = cam.single() else { return };
    for mut t in &mut q {
        t.translation.x = c.translation.x;
        t.translation.z = c.translation.z;
    }
}
