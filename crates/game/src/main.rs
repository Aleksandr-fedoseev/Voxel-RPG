//! Voxel RPG — тренировочная арена ближнего боя (гимн M01: серия ударов мечом).
//!
//! Модели и арена — из tools/voxel/export_game.py (assets/game/*.json), параметры — tuning.json.
//! VOXEL_CAPTURE=<png> [VOXEL_CAPTURE_AT=<сек>] — снять кадр и выйти;
//! VOXEL_AUTOATTACK=1 — герой сам бьёт серию (для кадров боя).

mod audio;
mod enemy;
mod events;
mod fx;
mod hud;
mod menu;
mod model;
mod player;
mod sky;
mod tuning;
mod world;

use bevy::light::CascadeShadowConfigBuilder;
use bevy::pbr::DistanceFog;
use bevy::post_process::bloom::Bloom;
use bevy::core_pipeline::tonemapping::Tonemapping;
use bevy::prelude::*;
use bevy::render::view::{ColorGrading, ColorGradingGlobal};
use bevy::render::view::screenshot::{save_to_disk, Screenshot};

fn main() {
    App::new()
        .add_plugins(
            DefaultPlugins
                .set(WindowPlugin {
                    primary_window: Some(Window {
                        title: "Voxel RPG — арена".into(),
                        resolution: (1600u32, 900u32).into(),
                        ..default()
                    }),
                    ..default()
                })
                .set(AssetPlugin {
                    file_path: concat!(env!("CARGO_MANIFEST_DIR"), "/../../assets").into(),
                    ..default()
                }),
        )
        .insert_resource(ClearColor(sky::HORIZON))
        .insert_resource(GlobalAmbientLight {
            color: Color::srgb(0.72, 0.82, 1.0),
            brightness: 380.0,
            ..default()
        })
        .add_plugins((tuning::plugin, events::plugin, audio::plugin, sky::plugin, fx::plugin, world::plugin, player::plugin, enemy::plugin, hud::plugin, menu::plugin))
        .add_systems(Startup, setup)
        .add_systems(Update, capture)
        .run();
}

/// Тонмаппинг: VOXEL_TONEMAP=aces|agx|tony|blender|none — для сравнения кадров.
fn tonemap() -> Tonemapping {
    match std::env::var("VOXEL_TONEMAP").as_deref() {
        Ok("agx") => Tonemapping::AgX,
        Ok("tony") => Tonemapping::TonyMcMapface,
        Ok("blender") => Tonemapping::BlenderFilmic,
        Ok("none") => Tonemapping::None,
        _ => Tonemapping::AcesFitted,
    }
}

fn setup(mut commands: Commands) {
    commands.spawn((
        Camera3d::default(),
        Transform::from_xyz(0.0, 5.0, -10.0).looking_at(Vec3::ZERO, Vec3::Y),
        Bloom { intensity: 0.1, ..Bloom::NATURAL },
        DistanceFog {
            color: sky::HORIZON,
            falloff: FogFalloff::Linear { start: 30.0, end: 110.0 },
            ..default()
        },
        tonemap(),
        ColorGrading {
            global: ColorGradingGlobal { post_saturation: 1.12, ..default() },
            ..default()
        },
    ));
    commands.spawn((
        DirectionalLight {
            color: Color::srgb(1.0, 0.95, 0.86),
            illuminance: 8_500.0,
            shadow_maps_enabled: true,
            ..default()
        },
        Transform::from_xyz(-6.0, 12.0, -8.0).looking_at(Vec3::ZERO, Vec3::Y),
        CascadeShadowConfigBuilder { maximum_distance: 45.0, first_cascade_far_bound: 10.0, ..default() }.build(),
    ));
    // подсветка неба с обратной стороны: тени цветные и светлые, как в Cube World, а не чёрные
    commands.spawn((
        DirectionalLight {
            color: Color::srgb(0.62, 0.74, 1.0),
            illuminance: 2_600.0,
            shadow_maps_enabled: false,
            ..default()
        },
        Transform::from_xyz(6.0, 7.0, 8.0).looking_at(Vec3::ZERO, Vec3::Y),
    ));
    if std::env::var("VOXEL_AUTOATTACK").is_ok() {
        commands.insert_resource(player::AutoAttack { every: 0.33, t: 1.2 });
    }
}

/// Кадры для самопроверки: VOXEL_CAPTURE_AT="2.0,2.2" — снимки в эти секунды, затем выход.
fn capture(mut commands: Commands, time: Res<Time<Real>>, mut done: Local<usize>, mut exit: MessageWriter<AppExit>) {
    let Ok(path) = std::env::var("VOXEL_CAPTURE") else { return };
    let at: Vec<f32> = std::env::var("VOXEL_CAPTURE_AT")
        .unwrap_or_else(|_| "4".into())
        .split(',')
        .filter_map(|s| s.trim().parse().ok())
        .collect();
    let t = time.elapsed_secs();
    if let Some(&when) = at.get(*done) {
        if t >= when {
            let p = if at.len() > 1 { path.replace(".png", &format!("_{:02}.png", *done)) } else { path.clone() };
            commands.spawn(Screenshot::primary_window()).observe(save_to_disk(p));
            *done += 1;
        }
    } else if t >= at.last().copied().unwrap_or(0.0) + 1.0 {
        exit.write(AppExit::Success);
    }
}
