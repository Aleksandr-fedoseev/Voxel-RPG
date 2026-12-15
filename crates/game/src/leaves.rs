//! Падающая листва: из крон дубов и берёз рядом с героем срываются листья, кружатся по ветру,
//! ложатся на землю и через несколько секунд тают. Параметры — world.json → leaves.

use bevy::light::NotShadowCaster;
use bevy::prelude::*;
use serde::Deserialize;

use crate::model::load_json;
use crate::world::{LeafTree, Terrain};

pub fn plugin(app: &mut App) {
    app.add_systems(Startup, setup).add_systems(Update, (spawn, fall).chain());
}

#[derive(Deserialize)]
struct LeavesCfg {
    rate: f32,
    max: usize,
    radius: f32,
    fall: f32,
    drift: f32,
    rest: f32,
}

#[derive(Deserialize)]
struct WorldFile {
    leaves: LeavesCfg,
}

#[derive(Resource)]
struct Leaves {
    cfg: LeavesCfg,
    mesh: Handle<Mesh>,
    budget: f32,
}

#[derive(Component)]
struct Leaf {
    phase: f32,
    spin: Vec3,
    /// Секунд на земле (None — ещё падает).
    landed: Option<f32>,
}

/// Направление ветра (то же, куда клонит траву sway в world.rs — вдоль +X с уклоном).
const WIND: Vec3 = Vec3::new(0.9, 0.0, 0.43);

fn setup(mut commands: Commands, mut meshes: ResMut<Assets<Mesh>>) {
    let wf: WorldFile = load_json("world.json");
    let mesh = meshes.add(Cuboid::new(0.17, 0.03, 0.13));
    commands.insert_resource(Leaves { cfg: wf.leaves, mesh, budget: 0.0 });
}

fn spawn(
    mut commands: Commands,
    time: Res<Time>,
    mut st: ResMut<Leaves>,
    player: Query<&Transform, With<crate::player::Player>>,
    trees: Query<&LeafTree>,
    leaves: Query<(), With<Leaf>>,
) {
    let Ok(pt) = player.single() else { return };
    st.budget += st.cfg.rate * time.delta_secs();
    if st.budget < 1.0 {
        return;
    }
    let n = st.budget as usize;
    st.budget -= n as f32;
    let room = st.cfg.max.saturating_sub(leaves.iter().count());
    if room == 0 {
        return;
    }
    let r2 = st.cfg.radius * st.cfg.radius;
    let near: Vec<&LeafTree> = trees.iter().filter(|t| t.center.distance_squared(pt.translation) < r2).collect();
    if near.is_empty() {
        return;
    }
    for _ in 0..n.min(room) {
        let t = near[fastrand::usize(..near.len())];
        // из нижней половины кроны, ближе к её краю
        let ang = fastrand::f32() * std::f32::consts::TAU;
        let d = t.radius * (0.4 + 0.5 * fastrand::f32());
        let pos = t.center + Vec3::new(ang.cos() * d, -t.radius * 0.5 * fastrand::f32(), ang.sin() * d);
        let rot = Quat::from_euler(EulerRot::XYZ, fastrand::f32() * 6.3, fastrand::f32() * 6.3, fastrand::f32() * 6.3);
        commands.spawn((
            Mesh3d(st.mesh.clone()),
            MeshMaterial3d(t.mats[fastrand::usize(..t.mats.len())].clone()),
            Transform::from_translation(pos).with_rotation(rot).with_scale(Vec3::splat(0.8 + 0.5 * fastrand::f32())),
            NotShadowCaster,
            Leaf {
                phase: fastrand::f32() * 6.3,
                spin: Vec3::new(fastrand::f32() - 0.5, fastrand::f32() - 0.5, fastrand::f32() - 0.5) * 5.0,
                landed: None,
            },
        ));
    }
}

fn fall(
    mut commands: Commands,
    time: Res<Time>,
    st: Res<Leaves>,
    terrain: Res<Terrain>,
    mut q: Query<(Entity, &mut Leaf, &mut Transform)>,
) {
    let dt = time.delta_secs();
    let t = time.elapsed_secs();
    let gust = 0.7 + 0.3 * (t * 0.31).sin();
    let wind = WIND.normalize() * st.cfg.drift * gust;
    for (e, mut leaf, mut tr) in &mut q {
        if let Some(lay) = leaf.landed.as_mut() {
            *lay += dt;
            let left = st.cfg.rest - *lay;
            if left <= 0.0 {
                commands.entity(e).despawn();
            } else if left < 0.6 {
                tr.scale = Vec3::splat(tr.scale.x.min(left / 0.6 * 1.3));
            }
            continue;
        }
        // лист планирует: падает неравномерно, раскачивается из стороны в сторону и вертится
        let ph = t * 2.3 + leaf.phase;
        let flutter = Vec3::new(ph.sin(), 0.0, (ph * 0.8).cos()) * 0.45;
        let vy = -st.cfg.fall * (0.75 + 0.45 * (ph * 2.0).sin().abs());
        tr.translation += (wind + flutter + Vec3::Y * vy) * dt;
        let spin = leaf.spin * dt;
        tr.rotate(Quat::from_euler(EulerRot::XYZ, spin.x, spin.y, spin.z));
        let g = terrain.ground(tr.translation.x, tr.translation.z);
        if tr.translation.y <= g + 0.012 {
            tr.translation.y = g + 0.012;
            let (yaw, _, _) = tr.rotation.to_euler(EulerRot::YXZ);
            tr.rotation = Quat::from_rotation_y(yaw);
            leaf.landed = Some(0.0);
        }
    }
}
