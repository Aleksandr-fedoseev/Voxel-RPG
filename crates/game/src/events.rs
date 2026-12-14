//! События игры для звука, интерфейса и эффектов. Геймплей только пишет их,
//! слушатели (audio.rs и др.) только читают — так модули не зависят друг от друга.

use bevy::prelude::*;

use crate::enemy::Kind;

#[derive(Message, Clone, Debug)]
pub enum GameEvent {
    /// Герой начал удар серии (0, 1, 2 — третий с прыжком).
    Swing { attack: usize, pos: Vec3 },
    /// Удар героя попал во врага.
    Hit { kind: Kind, crit: bool, pos: Vec3 },
    /// Враг погиб и разлетелся на воксели.
    Kill { kind: Kind, pos: Vec3 },
    /// Третий удар серии ударил о землю.
    Slam { pos: Vec3 },
    Dodge { pos: Vec3 },
    Jump { pos: Vec3 },
    Land { pos: Vec3 },
    /// Враг замахнулся (предупреждение игроку).
    EnemyWindup { kind: Kind, pos: Vec3 },
    /// Удар врага прошёл (попал или нет).
    EnemyStrike { kind: Kind, pos: Vec3 },
    /// Герой получил урон.
    HeroHurt { amount: f32, pos: Vec3 },
    /// Герой увернулся кувырком от удара.
    Evaded { pos: Vec3 },
    HeroDeath { pos: Vec3 },
    /// Враг появился (респаун).
    Spawn { kind: Kind, pos: Vec3 },
}

pub fn plugin(app: &mut App) {
    app.add_message::<GameEvent>();
}
