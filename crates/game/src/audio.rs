//! Звук боя: подписка на GameEvent, проигрывание assets/sfx/*.wav с параметрами из mix.json.
//! F5 перечитывает mix.json на лету вместе с tuning.json.

use std::collections::HashMap;

use bevy::audio::{AudioPlayer, AudioSource, PlaybackSettings, Volume};
use bevy::prelude::*;
use serde::Deserialize;

use crate::enemy::Kind;
use crate::events::GameEvent;
use crate::player::Player;

const MIX_PATH: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/../../assets/sfx/mix.json");

const SFX_NAMES: &[&str] = &[
    "swing_1",
    "swing_2",
    "swing_3",
    "hit",
    "hit_crit",
    "slam",
    "kill",
    "dodge",
    "jump",
    "land",
    "enemy_windup",
    "enemy_strike",
    "hero_hurt",
    "evade",
    "hero_death",
    "spawn",
];

#[derive(Deserialize, Clone)]
pub struct SoundEntry {
    pub volume: f32,
    pub pitch: f32,
}

#[derive(Resource, Deserialize, Clone)]
pub struct SfxMix {
    pub master: f32,
    pub pitch_jitter: f32,
    pub volume_jitter: f32,
    pub dist_full: f32,
    pub dist_max: f32,
    pub dist_min_gain: f32,
    pub troll_pitch: f32,
    pub troll_volume: f32,
    pub hurt_ref_damage: f32,
    pub sounds: HashMap<String, SoundEntry>,
}

#[derive(Resource)]
struct SfxBank {
    clips: HashMap<&'static str, Handle<AudioSource>>,
}

pub fn plugin(app: &mut App) {
    app.insert_resource(load_mix())
        .add_systems(Startup, setup)
        .add_systems(Update, (reload_mix, play_events));
}

fn load_mix() -> SfxMix {
    let raw = std::fs::read_to_string(MIX_PATH).unwrap_or_else(|e| panic!("{MIX_PATH}: {e}"));
    serde_json::from_str(&raw).unwrap_or_else(|e| panic!("{MIX_PATH}: {e}"))
}

fn setup(mut commands: Commands, asset_server: Res<AssetServer>) {
    let mut clips = HashMap::with_capacity(SFX_NAMES.len());
    for &name in SFX_NAMES {
        clips.insert(name, asset_server.load(format!("sfx/{name}.wav")));
    }
    commands.insert_resource(SfxBank { clips });
}

fn reload_mix(keys: Res<ButtonInput<KeyCode>>, mut mix: ResMut<SfxMix>) {
    if keys.just_pressed(KeyCode::F5) {
        match std::fs::read_to_string(MIX_PATH).map(|s| serde_json::from_str::<SfxMix>(&s)) {
            Ok(Ok(m)) => {
                *mix = m;
                info!("mix.json перечитан");
            }
            Ok(Err(e)) => warn!("mix.json: {e}"),
            Err(e) => warn!("mix.json: {e}"),
        }
    }
}

fn play_events(
    mut commands: Commands,
    mut events: MessageReader<GameEvent>,
    bank: Res<SfxBank>,
    mix: Res<SfxMix>,
    hero_q: Query<&Transform, With<Player>>,
) {
    let listener = hero_q.iter().next().map(|t| t.translation).unwrap_or(Vec3::ZERO);

    for ev in events.read() {
        let (key, pos, vol_mul, pitch_mul) = match *ev {
            GameEvent::Swing { attack, pos } => {
                let k = match attack {
                    0 => "swing_1",
                    1 => "swing_2",
                    _ => "swing_3",
                };
                (k, pos, 1.0, 1.0)
            }
            GameEvent::Hit { kind, crit, pos } => {
                let k = if crit { "hit_crit" } else { "hit" };
                let pm = if kind == Kind::Troll { 0.90 } else { 1.0 };
                (k, pos, 1.0, pm)
            }
            GameEvent::Kill { kind, pos } => {
                let (vm, pm) = kind_scale(kind, &mix);
                ("kill", pos, vm, pm)
            }
            GameEvent::Slam { pos } => ("slam", pos, 1.0, 1.0),
            GameEvent::Dodge { pos } => ("dodge", pos, 1.0, 1.0),
            GameEvent::Jump { pos } => ("jump", pos, 1.0, 1.0),
            GameEvent::Land { pos } => ("land", pos, 1.0, 1.0),
            GameEvent::EnemyWindup { kind, pos } => {
                let (vm, pm) = kind_scale(kind, &mix);
                ("enemy_windup", pos, vm, pm)
            }
            GameEvent::EnemyStrike { kind, pos } => {
                let (vm, pm) = kind_scale(kind, &mix);
                ("enemy_strike", pos, vm, pm)
            }
            GameEvent::HeroHurt { amount, pos } => {
                let dmg_scale = (amount / mix.hurt_ref_damage.max(1.0)).clamp(0.80, 1.35);
                ("hero_hurt", pos, dmg_scale, 1.0)
            }
            GameEvent::Evaded { pos } => ("evade", pos, 1.0, 1.0),
            GameEvent::HeroDeath { pos } => ("hero_death", pos, 1.0, 1.0),
            GameEvent::Spawn { kind, pos } => {
                let (vm, pm) = kind_scale(kind, &mix);
                ("spawn", pos, vm, pm)
            }
        };

        let Some(handle) = bank.clips.get(key) else { continue };
        let (base_vol, base_pitch) = mix
            .sounds
            .get(key)
            .map(|e| (e.volume, e.pitch))
            .unwrap_or((0.7, 1.0));

        let d = pos.distance(listener);
        let atten = if d <= mix.dist_full {
            1.0
        } else {
            let span = (mix.dist_max - mix.dist_full).max(0.01);
            let t = ((d - mix.dist_full) / span).clamp(0.0, 1.0);
            1.0 - t * (1.0 - mix.dist_min_gain)
        };

        let pj = 1.0 + (fastrand::f32() * 2.0 - 1.0) * mix.pitch_jitter;
        let vj = 1.0 + (fastrand::f32() * 2.0 - 1.0) * mix.volume_jitter;
        let vol = (mix.master * base_vol * vol_mul * atten * vj).clamp(0.0, 2.0);
        let speed = (base_pitch * pitch_mul * pj).clamp(0.25, 3.0);

        commands.spawn((
            AudioPlayer::new(handle.clone()),
            PlaybackSettings::DESPAWN
                .with_volume(Volume::Linear(vol))
                .with_speed(speed),
        ));
    }
}

fn kind_scale(kind: Kind, mix: &SfxMix) -> (f32, f32) {
    match kind {
        Kind::Goblin => (1.0, 1.0),
        Kind::Brute => (1.15, 0.85),
        Kind::Troll => (mix.troll_volume, mix.troll_pitch),
    }
}
