//! Сочность боя: хитстоп, тряска камеры, кубики-частицы, цифры урона, шлейф клинка, ударная волна.

use std::collections::{HashMap, VecDeque};

use bevy::asset::RenderAssetUsages;
use bevy::camera::visibility::NoFrustumCulling;
use bevy::mesh::{Indices, PrimitiveTopology};
use bevy::prelude::*;

use crate::world::Terrain;
use crate::model::srgb_lin;

pub fn plugin(app: &mut App) {
    app.init_resource::<HitStop>()
        .init_resource::<SlowMo>()
        .init_resource::<Trauma>()
        .add_systems(PreStartup, setup)
        .add_systems(First, apply_hitstop)
        .add_systems(Update, (particles, numbers, shockwaves, trail_mesh));
}

/// Заморозка кадра при попадании (секунды реального времени).
#[derive(Resource, Default)]
pub struct HitStop(pub f32);

/// Замедление времени (награда за уклонение): секунды реального времени и скорость.
#[derive(Resource, Default)]
pub struct SlowMo {
    pub time: f32,
    pub speed: f32,
}

/// «Травма» камеры: тряска ∝ травме², затухает.
#[derive(Resource, Default)]
pub struct Trauma(pub f32);

#[derive(Resource)]
pub struct FxAssets {
    pub cube: Handle<Mesh>,
    pub ring: Handle<Mesh>,
    pub ring_mat: Handle<StandardMaterial>,
    pub font: Handle<Font>,
    pub font_bold: Handle<Font>,
    mats: HashMap<[u8; 3], Handle<StandardMaterial>>,
    pub spark: Handle<StandardMaterial>,
    /// Брызги воды (плавание).
    pub splash: Handle<StandardMaterial>,
}

impl FxAssets {
    /// Материал под цвет вокселя (кэш с квантованием, чтобы не плодить тысячи материалов).
    pub fn color(&mut self, materials: &mut Assets<StandardMaterial>, c: [i32; 3]) -> Handle<StandardMaterial> {
        let key = [(c[0] / 12 * 12) as u8, (c[1] / 12 * 12) as u8, (c[2] / 12 * 12) as u8];
        self.mats
            .entry(key)
            .or_insert_with(|| {
                materials.add(StandardMaterial {
                    base_color: Color::LinearRgba(LinearRgba::rgb(
                        srgb_lin(key[0] as i32),
                        srgb_lin(key[1] as i32),
                        srgb_lin(key[2] as i32),
                    )),
                    perceptual_roughness: 0.9,
                    ..default()
                })
            })
            .clone()
    }
}

#[derive(Component)]
pub struct Trail {
    pub samples: VecDeque<(Vec3, Vec3, f32)>,
    pub mesh: Handle<Mesh>,
    pub active: bool,
    pub life: f32,
}

fn setup(
    mut commands: Commands,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    assets: Res<AssetServer>,
) {
    let spark = materials.add(StandardMaterial {
        base_color: Color::LinearRgba(LinearRgba::rgb(6.0, 5.0, 2.6)),
        unlit: true,
        ..default()
    });
    let splash = materials.add(StandardMaterial {
        base_color: Color::srgba(0.85, 0.95, 1.0, 0.85),
        alpha_mode: AlphaMode::Blend,
        perceptual_roughness: 0.2,
        ..default()
    });
    let ring_mat = materials.add(StandardMaterial {
        base_color: Color::LinearRgba(LinearRgba::new(2.5, 2.2, 1.6, 0.8)),
        unlit: true,
        alpha_mode: AlphaMode::Blend,
        double_sided: true,
        cull_mode: None,
        ..default()
    });
    commands.insert_resource(FxAssets {
        cube: meshes.add(Cuboid::new(1.0, 1.0, 1.0)),
        ring: meshes.add(Annulus::new(0.86, 1.0)),
        ring_mat,
        font: assets.load("fonts/Rubik-Medium.ttf"),
        font_bold: assets.load("fonts/Rubik-ExtraBold.ttf"),
        mats: HashMap::new(),
        spark,
        splash,
    });
    // шлейф клинка: лента по последним положениям основания и острия
    let mut m = Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::default());
    m.insert_attribute(Mesh::ATTRIBUTE_POSITION, vec![[0.0f32; 3]; 3]);
    m.insert_attribute(Mesh::ATTRIBUTE_NORMAL, vec![[0.0f32, 1.0, 0.0]; 3]);
    m.insert_attribute(Mesh::ATTRIBUTE_COLOR, vec![[0.0f32; 4]; 3]);
    m.insert_indices(Indices::U32(vec![0, 1, 2]));
    let mesh = meshes.add(m);
    commands.spawn((
        Mesh3d(mesh.clone()),
        MeshMaterial3d(materials.add(StandardMaterial {
            base_color: Color::LinearRgba(LinearRgba::new(4.0, 4.6, 6.0, 1.0)),
            unlit: true,
            alpha_mode: AlphaMode::Add,
            double_sided: true,
            cull_mode: None,
            ..default()
        })),
        Transform::IDENTITY,
        NoFrustumCulling,
        Trail { samples: VecDeque::new(), mesh, active: false, life: 0.13 },
    ));
}

fn apply_hitstop(
    mut stop: ResMut<HitStop>,
    mut slow: ResMut<SlowMo>,
    real: Res<Time<Real>>,
    mut virt: ResMut<Time<Virtual>>,
) {
    let dt = real.delta_secs();
    if stop.0 > 0.0 {
        stop.0 -= dt;
        virt.set_relative_speed(0.04);
    } else if slow.time > 0.0 {
        slow.time -= dt;
        virt.set_relative_speed(slow.speed.clamp(0.05, 1.0));
    } else {
        virt.set_relative_speed(1.0);
    }
}

// ---------------------------------------------------------------- кубики

#[derive(Component)]
pub struct Particle {
    pub vel: Vec3,
    pub spin: Vec3,
    pub life: f32,
    pub max: f32,
    pub size: f32,
    pub bounce: bool,
}

pub fn spawn_cube(
    commands: &mut Commands,
    fx: &FxAssets,
    mat: Handle<StandardMaterial>,
    pos: Vec3,
    vel: Vec3,
    size: f32,
    life: f32,
    bounce: bool,
) {
    commands.spawn((
        Mesh3d(fx.cube.clone()),
        MeshMaterial3d(mat),
        Transform::from_translation(pos).with_scale(Vec3::splat(size)),
        Particle {
            vel,
            spin: Vec3::new(fastrand::f32() - 0.5, fastrand::f32() - 0.5, fastrand::f32() - 0.5) * 14.0,
            life,
            max: life,
            size,
            bounce,
        },
    ));
}

/// Искры при попадании: яркие кубики веером по направлению удара.
pub fn sparks(commands: &mut Commands, fx: &FxAssets, at: Vec3, dir: Vec3, n: usize, crit: bool) {
    for _ in 0..n {
        let r = Vec3::new(fastrand::f32() - 0.5, fastrand::f32() * 0.9, fastrand::f32() - 0.5);
        let v = (dir * 0.8 + r).normalize_or_zero() * (4.0 + fastrand::f32() * (if crit { 9.0 } else { 6.0 }));
        spawn_cube(commands, fx, fx.spark.clone(), at, v, 0.05 + fastrand::f32() * 0.05, 0.25 + fastrand::f32() * 0.25, false);
    }
}

fn particles(
    mut commands: Commands,
    time: Res<Time>,
    arena: Res<Terrain>,
    mut q: Query<(Entity, &mut Particle, &mut Transform)>,
) {
    let dt = time.delta_secs();
    for (e, mut p, mut t) in &mut q {
        p.life -= dt;
        if p.life <= 0.0 {
            commands.entity(e).despawn();
            continue;
        }
        p.vel.y -= 22.0 * dt;
        t.translation += p.vel * dt;
        let g = arena.ground(t.translation.x, t.translation.z) + p.size * 0.5;
        if t.translation.y < g {
            t.translation.y = g;
            if p.bounce && p.vel.y < -1.5 {
                p.vel.y *= -0.35;
                p.vel.x *= 0.6;
                p.vel.z *= 0.6;
                p.spin *= 0.5;
            } else {
                p.vel = Vec3::ZERO;
                p.spin = Vec3::ZERO;
            }
        }
        let s = p.spin * dt;
        t.rotate(Quat::from_euler(EulerRot::XYZ, s.x, s.y, s.z));
        let k = (p.life / p.max * 3.0).min(1.0);
        t.scale = Vec3::splat(p.size * k);
    }
}

// ---------------------------------------------------------------- цифры урона

#[derive(Component)]
pub struct WorldNumber {
    pub pos: Vec3,
    pub vel: Vec3,
    pub life: f32,
    pub max: f32,
    pub size: f32,
}

/// Урон по герою: красная цифра.
pub fn hurt_number(commands: &mut Commands, fx: &FxAssets, pos: Vec3, value: i32) {
    spawn_number(commands, fx, pos, format!("-{value}"), Color::srgb(1.0, 0.25, 0.2), 34.0);
}

/// Надпись над героем («Уклон!»).
pub fn world_label(commands: &mut Commands, fx: &FxAssets, pos: Vec3, text: &str, color: Color) {
    spawn_number(commands, fx, pos, text.to_string(), color, 26.0);
}

pub fn damage_number(commands: &mut Commands, fx: &FxAssets, pos: Vec3, value: i32, crit: bool) {
    let (text, color, size) = if crit {
        (format!("{value}!"), Color::srgb(1.0, 0.62, 0.15), 46.0)
    } else {
        (format!("{value}"), Color::srgb(1.0, 0.97, 0.9), 30.0)
    };
    spawn_number(commands, fx, pos, text, color, size);
}

fn spawn_number(commands: &mut Commands, fx: &FxAssets, pos: Vec3, text: String, color: Color, size: f32) {
    let side = (fastrand::f32() - 0.5) * 2.0;
    commands.spawn((
        Text::new(text),
        TextFont { font: fx.font_bold.clone().into(), font_size: FontSize::Px(size), ..default() },
        TextColor(color),
        TextShadow { offset: Vec2::new(2.0, 3.0), color: Color::srgba(0.0, 0.0, 0.0, 0.75) },
        Node { position_type: PositionType::Absolute, ..default() },
        WorldNumber { pos, vel: Vec3::new(side * 1.2, 4.2, 0.0), life: 0.9, max: 0.9, size },
    ));
}

fn numbers(
    mut commands: Commands,
    time: Res<Time<Real>>,
    cam: Query<(&Camera, &GlobalTransform), With<Camera3d>>,
    mut q: Query<(Entity, &mut WorldNumber, &mut Node, &mut TextColor, &mut TextFont)>,
) {
    let Ok((camera, cam_t)) = cam.single() else { return };
    let dt = time.delta_secs();
    for (e, mut n, mut node, mut color, mut font) in &mut q {
        n.life -= dt;
        if n.life <= 0.0 {
            commands.entity(e).despawn();
            continue;
        }
        n.vel.y -= 9.0 * dt;
        let v = n.vel;
        n.pos += v * dt;
        // «вылет»: крупнее в начале, потом стабилизируется
        let age = n.max - n.life;
        let pop = if age < 0.08 { 1.0 + (0.08 - age) * 8.0 } else { 1.0 };
        font.font_size = FontSize::Px(n.size * pop);
        let a = (n.life / n.max * 2.5).min(1.0);
        color.0.set_alpha(a);
        if let Ok(p) = camera.world_to_viewport(cam_t, n.pos) {
            node.left = Val::Px(p.x - n.size * 0.6);
            node.top = Val::Px(p.y - n.size * 0.6);
        }
    }
}

// ---------------------------------------------------------------- ударная волна

#[derive(Component)]
pub struct Shockwave {
    pub life: f32,
    pub max: f32,
    pub radius: f32,
}

pub fn shockwave(
    commands: &mut Commands,
    fx: &FxAssets,
    materials: &mut Assets<StandardMaterial>,
    at: Vec3,
    radius: f32,
) {
    let mat = materials.get(&fx.ring_mat).cloned().unwrap_or_default();
    commands.spawn((
        Mesh3d(fx.ring.clone()),
        MeshMaterial3d(materials.add(mat)),
        Transform::from_translation(at + Vec3::Y * 0.08)
            .with_rotation(Quat::from_rotation_x(-std::f32::consts::FRAC_PI_2))
            .with_scale(Vec3::splat(0.2)),
        Shockwave { life: 0.35, max: 0.35, radius },
    ));
}

fn shockwaves(
    mut commands: Commands,
    time: Res<Time>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    mut q: Query<(Entity, &mut Shockwave, &mut Transform, &MeshMaterial3d<StandardMaterial>)>,
) {
    for (e, mut s, mut t, mat) in &mut q {
        s.life -= time.delta_secs();
        if s.life <= 0.0 {
            materials.remove(&mat.0);
            commands.entity(e).despawn();
            continue;
        }
        let k = 1.0 - s.life / s.max;
        let r = s.radius * (1.0 - (1.0 - k).powi(3));
        t.scale = Vec3::new(r, r, 1.0);
        if let Some(mut m) = materials.get_mut(&mat.0) {
            let a = (1.0 - k) * (1.0 - k);
            m.base_color = Color::LinearRgba(LinearRgba::new(2.4, 2.1, 1.6, 0.85 * a));
        }
    }
}

// ---------------------------------------------------------------- шлейф

fn trail_mesh(time: Res<Time>, mut q: Query<&mut Trail>, mut meshes: ResMut<Assets<Mesh>>) {
    let dt = time.delta_secs();
    for mut tr in &mut q {
        let life = tr.life;
        for s in tr.samples.iter_mut() {
            s.2 += dt;
        }
        while tr.samples.front().is_some_and(|s| s.2 > life) {
            tr.samples.pop_front();
        }
        let Some(mut mesh) = meshes.get_mut(&tr.mesh) else { continue };
        let n = tr.samples.len();
        let mut pos = Vec::with_capacity(n * 2 + 3);
        let mut col = Vec::with_capacity(n * 2 + 3);
        let mut idx = Vec::new();
        for (i, (b, t, age)) in tr.samples.iter().enumerate() {
            let a = (1.0 - age / life).clamp(0.0, 1.0);
            let a = a * a;
            pos.push(b.to_array());
            pos.push(t.to_array());
            col.push([0.15 * a, 0.2 * a, 0.35 * a, a * 0.15]);
            col.push([a, a, a, a]);
            if i > 0 {
                let k = (i as u32) * 2;
                idx.extend_from_slice(&[k - 2, k - 1, k, k - 1, k + 1, k]);
            }
        }
        if idx.is_empty() {
            pos = vec![[0.0; 3]; 3];
            col = vec![[0.0; 4]; 3];
            idx = vec![0, 1, 2];
        }
        let normals = vec![[0.0f32, 1.0, 0.0]; pos.len()];
        mesh.insert_attribute(Mesh::ATTRIBUTE_POSITION, pos);
        mesh.insert_attribute(Mesh::ATTRIBUTE_NORMAL, normals);
        mesh.insert_attribute(Mesh::ATTRIBUTE_COLOR, col);
        mesh.insert_indices(Indices::U32(idx));
    }
}
