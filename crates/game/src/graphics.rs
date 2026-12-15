//! Качество картинки: пресеты (сглаживание, SSAO, тени), F6 — следующий пресет, F3 — счётчик кадров.
//! Параметры пресетов — assets/game/graphics.json. VOXEL_FPS=1 — печатать FPS в лог (замеры).

use bevy::anti_alias::smaa::{Smaa, SmaaPreset};
use bevy::anti_alias::taa::TemporalAntiAliasing;
use bevy::diagnostic::{DiagnosticsStore, FrameTimeDiagnosticsPlugin};
use bevy::light::{CascadeShadowConfigBuilder, ShadowFilteringMethod};
use bevy::pbr::ScreenSpaceAmbientOcclusion;
use bevy::prelude::*;
use serde::Deserialize;

use crate::fx::FxAssets;
use crate::model::load_json;

#[derive(Deserialize, Clone)]
pub struct Preset {
    pub name: String,
    /// smaa | taa | none
    pub aa: String,
    pub ssao: bool,
    /// Дальность теней, м.
    pub shadow_distance: f32,
    pub soft_shadows: bool,
}

#[derive(Resource, Deserialize, Clone)]
pub struct GraphicsCfg {
    pub presets: Vec<Preset>,
    pub start: usize,
}

#[derive(Resource)]
struct Current(usize);

#[derive(Component)]
struct FpsText;

pub fn plugin(app: &mut App) {
    let cfg: GraphicsCfg = load_json("graphics.json");
    let start = std::env::var("VOXEL_GFX").ok().and_then(|v| v.parse().ok()).unwrap_or(cfg.start);
    app.add_plugins(FrameTimeDiagnosticsPlugin::default())
        .insert_resource(Current(start.min(cfg.presets.len() - 1)))
        .insert_resource(cfg)
        .add_systems(Startup, fps_ui)
        .add_systems(PostStartup, apply)
        .add_systems(Update, (switch, fps));
}

fn fps_ui(mut commands: Commands, fx: Res<FxAssets>) {
    commands.spawn((
        Text::new(""),
        TextFont { font: fx.font_bold.clone().into(), font_size: FontSize::Px(15.0), ..default() },
        TextColor(Color::srgb(1.0, 1.0, 0.7)),
        TextShadow { offset: Vec2::new(1.0, 1.0), color: Color::srgba(0.0, 0.0, 0.0, 0.8) },
        Node { position_type: PositionType::Absolute, right: Val::Px(14.0), top: Val::Px(10.0), ..default() },
        Visibility::Hidden,
        FpsText,
    ));
}

/// Ставит на камеру и солнце компоненты пресета.
fn apply(
    mut commands: Commands,
    cfg: Res<GraphicsCfg>,
    cur: Res<Current>,
    cams: Query<Entity, With<Camera3d>>,
    suns: Query<(Entity, &DirectionalLight)>,
) {
    let p = &cfg.presets[cur.0];
    for cam in &cams {
        let mut e = commands.entity(cam);
        e.remove::<(Smaa, TemporalAntiAliasing, ScreenSpaceAmbientOcclusion)>();
        e.insert(Msaa::Off);
        match p.aa.as_str() {
            "smaa" => {
                e.insert(Smaa { preset: SmaaPreset::High });
            }
            "taa" => {
                e.insert(TemporalAntiAliasing::default());
            }
            _ => {}
        }
        if p.ssao {
            e.insert(ScreenSpaceAmbientOcclusion::default());
        }
        e.insert(if p.soft_shadows { ShadowFilteringMethod::Gaussian } else { ShadowFilteringMethod::Hardware2x2 });
    }
    for (sun, light) in &suns {
        if light.shadow_maps_enabled {
            commands.entity(sun).insert(
                CascadeShadowConfigBuilder {
                    num_cascades: 4,
                    maximum_distance: p.shadow_distance,
                    first_cascade_far_bound: (p.shadow_distance * 0.12).max(6.0),
                    ..default()
                }
                .build(),
            );
        }
    }
}

fn switch(
    keys: Res<ButtonInput<KeyCode>>,
    cfg: Res<GraphicsCfg>,
    mut cur: ResMut<Current>,
    mut commands: Commands,
    fx: Res<FxAssets>,
    player: Query<&Transform, With<crate::player::Player>>,
) {
    if keys.just_pressed(KeyCode::F6) {
        cur.0 = (cur.0 + 1) % cfg.presets.len();
        commands.run_system_cached(apply);
        if let Ok(t) = player.single() {
            let name = format!("Графика: {}", cfg.presets[cur.0].name);
            crate::fx::world_label(&mut commands, &fx, t.translation + Vec3::Y * 2.3, &name, Color::srgb(1.0, 1.0, 0.7));
        }
    }
}

fn fps(
    keys: Res<ButtonInput<KeyCode>>,
    time: Res<Time<Real>>,
    diag: Res<DiagnosticsStore>,
    cfg: Res<GraphicsCfg>,
    cur: Res<Current>,
    mut q: Query<(&mut Text, &mut Visibility), With<FpsText>>,
    mut log_t: Local<f32>,
) {
    let value = diag
        .get(&FrameTimeDiagnosticsPlugin::FPS)
        .and_then(|d| d.smoothed())
        .unwrap_or(0.0);
    if let Ok((mut t, mut v)) = q.single_mut() {
        if keys.just_pressed(KeyCode::F3) {
            *v = if *v == Visibility::Hidden { Visibility::Inherited } else { Visibility::Hidden };
        }
        t.0 = format!("{value:.0} FPS · {}", cfg.presets[cur.0].name);
    }
    if std::env::var("VOXEL_FPS").is_ok() {
        *log_t += time.delta_secs();
        if *log_t > 2.0 {
            *log_t = 0.0;
            info!("FPS {value:.1} ({})", cfg.presets[cur.0].name);
        }
    }
}
