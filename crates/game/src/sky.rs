//! Небо и даль: градиентный купол (зенит → дымка у горизонта), море до горизонта за подгруженными
//! чанками, облака из крупных вокселей; смена дня и ночи — солнце и луна по небу, цвета неба,
//! тумана, света и облаков по ключевым часам (assets/game/sky.json), звёзды ночью.

use bevy::asset::RenderAssetUsages;
use bevy::light::NotShadowCaster;
use bevy::mesh::VertexAttributeValues;
use bevy::prelude::*;

use serde::Deserialize;

use crate::model::{build_mesh, load_json};

/// Цвет дымки у горизонта — его же берёт туман камеры.
pub const HORIZON: Color = Color::srgb(0.70, 0.84, 0.96);
const ZENITH: [f32; 3] = [0.16, 0.42, 0.86];
const HAZE: [f32; 3] = [0.70, 0.84, 0.96];
/// Море за пределами подгруженного мира (ниже морского дна, тает в дымке).
const FAR_SEA: Color = Color::srgb(0.2, 0.5, 0.78);

pub fn plugin(app: &mut App) {
    app.add_systems(Startup, setup).add_systems(Update, day_night).add_systems(PostUpdate, (drift, follow));
}

/// Солнце (днём) / луна (ночью) — главный свет с тенями.
#[derive(Component)]
pub struct Sun;

/// Подсветка теней со стороны неба.
#[derive(Component)]
pub struct Fill;

#[derive(Component)]
struct Dome;

#[derive(Component)]
struct Stars;

/// Диск солнца (true) или луны (false) на небе.
#[derive(Component)]
struct Disc(bool);

#[derive(Component)]
struct FarSea;

#[derive(Deserialize, Clone)]
struct SkyKey {
    hour: f32,
    sun: [f32; 3],
    sun_lux: f32,
    fill: [f32; 3],
    fill_lux: f32,
    ambient: [f32; 3],
    ambient_bright: f32,
    zenith: [f32; 3],
    horizon: [f32; 3],
    clouds: [f32; 3],
    stars: f32,
}

#[derive(Deserialize)]
struct SkyFile {
    day_minutes: f32,
    start_hour: f32,
    keys: Vec<SkyKey>,
}

/// Игровое время суток (часы 0…24). Его же будут читать распорядок NPC и ночные мобы.
#[derive(Resource)]
pub struct DayClock {
    pub hour: f32,
    day_minutes: f32,
    keys: Vec<SkyKey>,
    /// Высота точек купола 0…1 (для пересчёта градиента).
    dome_k: Vec<f32>,
    dome: Handle<Mesh>,
    last: f32,
}

impl DayClock {
    /// Ночь — для ночных мобов и факелов.
    #[allow(dead_code)]
    pub fn night(&self) -> bool {
        !(6.0..20.0).contains(&self.hour)
    }

    fn sample(&self) -> SkyKey {
        let h = self.hour.rem_euclid(24.0);
        let i = self.keys.iter().rposition(|k| k.hour <= h).unwrap_or(0);
        let (a, b) = (&self.keys[i], &self.keys[(i + 1).min(self.keys.len() - 1)]);
        let t = if b.hour > a.hour { ((h - a.hour) / (b.hour - a.hour)).clamp(0.0, 1.0) } else { 0.0 };
        let t = t * t * (3.0 - 2.0 * t);
        let l3 = |x: [f32; 3], y: [f32; 3]| [x[0] + (y[0] - x[0]) * t, x[1] + (y[1] - x[1]) * t, x[2] + (y[2] - x[2]) * t];
        let l = |x: f32, y: f32| x + (y - x) * t;
        SkyKey {
            hour: h,
            sun: l3(a.sun, b.sun),
            sun_lux: l(a.sun_lux, b.sun_lux),
            fill: l3(a.fill, b.fill),
            fill_lux: l(a.fill_lux, b.fill_lux),
            ambient: l3(a.ambient, b.ambient),
            ambient_bright: l(a.ambient_bright, b.ambient_bright),
            zenith: l3(a.zenith, b.zenith),
            horizon: l3(a.horizon, b.horizon),
            clouds: l3(a.clouds, b.clouds),
            stars: l(a.stars, b.stars),
        }
    }
}

/// Направление на солнце в час h: восход на востоке (−X), закат на западе, дуга чуть к югу.
fn sun_dir(h: f32) -> Vec3 {
    let a = (h - 6.0) / 12.0 * std::f32::consts::PI;
    Vec3::new(-a.cos(), a.sin(), 0.45).normalize()
}

fn rgb(c: [f32; 3]) -> Color {
    Color::srgb(c[0], c[1], c[2])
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
    let mut dome_k = Vec::new();
    if let Some(VertexAttributeValues::Float32x3(pos)) = dome.attribute(Mesh::ATTRIBUTE_POSITION) {
        dome_k = pos.iter().map(|p| (p[1] / 420.0).max(0.0).powf(0.55)).collect();
        let cols: Vec<[f32; 4]> = dome_k
            .iter()
            .map(|&k| {
                let c = |i: usize| srgb_to_lin(HAZE[i] + (ZENITH[i] - HAZE[i]) * k);
                [c(0), c(1), c(2), 1.0]
            })
            .collect();
        dome.insert_attribute(Mesh::ATTRIBUTE_COLOR, cols);
    }
    dome.asset_usage = RenderAssetUsages::default();
    let dome = meshes.add(dome);
    let sky: SkyFile = load_json("sky.json");
    let start = std::env::var("VOXEL_HOUR").ok().and_then(|v| v.parse().ok()).unwrap_or(sky.start_hour);
    commands.insert_resource(DayClock {
        hour: start,
        day_minutes: sky.day_minutes,
        keys: sky.keys,
        dome_k,
        dome: dome.clone(),
        last: -99.0,
    });
    // звёзды: мелкие воксели по верхней полусфере, видны только ночью
    let mut star_vox: Vec<i32> = Vec::new();
    let mut st = 91u32;
    let mut srnd = || {
        st = st.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
        (st >> 8) as f32 / (1u32 << 24) as f32
    };
    for _ in 0..420 {
        let (u, v) = (srnd() * std::f32::consts::TAU, 0.08 + srnd() * 0.92);
        let r = (1.0 - v * v).sqrt();
        let p = Vec3::new(u.cos() * r, v, u.sin() * r) * 250.0;
        let b = 190 + (srnd() * 65.0) as i32;
        star_vox.extend_from_slice(&[p.x as i32, -p.z as i32, p.y as i32, b, b, (b + 20).min(255)]);
    }
    commands.spawn((
        Mesh3d(meshes.add(build_mesh(&star_vox, Vec3::ZERO, 1.5))),
        MeshMaterial3d(materials.add(StandardMaterial {
            base_color: Color::srgba(1.0, 1.0, 1.0, 0.0),
            unlit: true,
            fog_enabled: false,
            alpha_mode: AlphaMode::Blend,
            ..default()
        })),
        Transform::IDENTITY,
        NotShadowCaster,
        Stars,
        FollowCam,
    ));
    // диски солнца и луны — плоские квадраты, как в Cube World
    for sun in [true, false] {
        let (size, col) = if sun { (26.0, Color::srgb(4.0, 3.4, 2.2)) } else { (18.0, Color::srgb(1.6, 1.7, 2.0)) };
        commands.spawn((
            Mesh3d(meshes.add(Cuboid::new(size, size, 1.0))),
            MeshMaterial3d(materials.add(StandardMaterial {
                base_color: col,
                unlit: true,
                fog_enabled: false,
                ..default()
            })),
            Transform::IDENTITY,
            NotShadowCaster,
            Disc(sun),
        ));
    }
    commands.spawn((
        Mesh3d(dome),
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
        Dome,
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
        FarSea,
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

/// Ход времени и всё, что от него зависит: свет, небо, туман, облака, звёзды, солнце и луна.
#[allow(clippy::too_many_arguments)]
fn day_night(
    time: Res<Time>,
    keys: Res<ButtonInput<KeyCode>>,
    mut clock: ResMut<DayClock>,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    mut ambient: ResMut<GlobalAmbientLight>,
    mut clear: ResMut<ClearColor>,
    mut sun: Query<(&mut DirectionalLight, &mut Transform), (With<Sun>, Without<Fill>)>,
    mut fill: Query<(&mut DirectionalLight, &mut Transform), (With<Fill>, Without<Sun>)>,
    mut fog: Query<&mut DistanceFog>,
    cam: Query<&Transform, (With<Camera3d>, Without<Sun>, Without<Fill>, Without<Disc>)>,
    mut discs: Query<(&Disc, &mut Transform), (Without<Sun>, Without<Fill>, Without<Camera3d>)>,
    mats: Query<(&MeshMaterial3d<StandardMaterial>, Option<&Clouds>, Option<&Stars>, Option<&FarSea>)>,
) {
    clock.hour = (clock.hour + time.delta_secs() * 24.0 / (clock.day_minutes * 60.0)).rem_euclid(24.0);
    if keys.just_pressed(KeyCode::F7) {
        clock.hour = (clock.hour + 3.0).rem_euclid(24.0);
    }
    let k = clock.sample();
    let sd = sun_dir(clock.hour);
    // ночью главный свет — луна напротив солнца; не ниже 9° над горизонтом, чтобы тени не тянулись в бесконечность
    let day = sd.y > 0.0;
    let mut ld = if day { sd } else { Vec3::new(-sd.x, -sd.y, sd.z * 0.6).normalize() };
    ld.y = ld.y.max(0.16);
    let ld = ld.normalize();
    if let Ok((mut l, mut t)) = sun.single_mut() {
        l.color = rgb(k.sun);
        l.illuminance = k.sun_lux;
        *t = Transform::from_translation(ld * 20.0).looking_at(Vec3::ZERO, Vec3::Y);
    }
    if let Ok((mut l, mut t)) = fill.single_mut() {
        l.color = rgb(k.fill);
        l.illuminance = k.fill_lux;
        *t = Transform::from_translation(Vec3::new(-ld.x, 0.6, -ld.z) * 20.0).looking_at(Vec3::ZERO, Vec3::Y);
    }
    ambient.color = rgb(k.ambient);
    ambient.brightness = k.ambient_bright;
    clear.0 = rgb(k.horizon);
    for mut f in &mut fog {
        f.color = rgb(k.horizon);
    }
    if let Ok(c) = cam.single() {
        for (d, mut t) in &mut discs {
            let dir = if d.0 { sd } else { -sd };
            t.translation = c.translation + dir * 360.0;
            t.look_at(c.translation, Vec3::Y);
        }
    }
    for (m, clouds, stars, sea) in &mats {
        let Some(mut mat) = materials.get_mut(&m.0) else { continue };
        if clouds.is_some() {
            mat.base_color = rgb(k.clouds);
        } else if stars.is_some() {
            mat.base_color = Color::srgba(1.0, 1.0, 1.0, k.stars);
        } else if sea.is_some() {
            let b = (k.ambient_bright / 380.0).clamp(0.2, 1.0);
            mat.base_color = Color::srgb(0.2 * b, 0.5 * b, 0.78 * b);
        }
    }
    // градиент купола — пересчитываем, когда время заметно сдвинулось
    if (clock.hour - clock.last).abs() > 0.02 {
        clock.last = clock.hour;
        let cols: Vec<[f32; 4]> = clock
            .dome_k
            .iter()
            .map(|&t| {
                let c = |i: usize| srgb_to_lin(k.horizon[i] + (k.zenith[i] - k.horizon[i]) * t);
                [c(0), c(1), c(2), 1.0]
            })
            .collect();
        if let Some(mut mesh) = meshes.get_mut(&clock.dome) {
            mesh.insert_attribute(Mesh::ATTRIBUTE_COLOR, cols);
        }
    }
}

