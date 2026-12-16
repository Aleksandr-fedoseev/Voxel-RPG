//! Параметры боя и движения из assets/game/tuning.json. F5 — перечитать на лету.

use bevy::prelude::*;
use serde::Deserialize;

use crate::model::load_json;

#[derive(Deserialize, Clone)]
pub struct Attack {
    /// Имя для человека, правящего tuning.json.
    #[allow(dead_code)]
    pub name: String,
    pub windup: f32,
    pub swing: f32,
    pub recover: f32,
    pub hit_at: f32,
    pub damage: f32,
    pub range: f32,
    pub arc_deg: f32,
    pub knockback: f32,
    pub lift: f32,
    pub hitstop: f32,
    pub shake: f32,
    pub lunge: f32,
    pub hop: f32,
    pub slam_radius: f32,
    pub dirs: [[f32; 3]; 3],
    pub twist: [f32; 2],
    pub lean: [f32; 2],
    /// Удар левой рукой (парные мечи, толчок щитом): траектория зеркалится.
    #[serde(default)]
    pub left: bool,
    /// Оглушение врагов, с.
    #[serde(default)]
    pub stun: f32,
}

/// Особый приём оружия на ПКМ. Поля, ненужные приёму, остаются нулями.
#[derive(Deserialize, Clone, Default)]
#[serde(default)]
pub struct Special {
    /// charge_slam | whirl | pierce | block
    pub kind: String,
    pub name: String,
    /// Мана за применение (у блока — за каждый принятый удар).
    pub cost: f32,
    /// Макс. заряд / длительность вихря / длительность рывка, с.
    pub time: f32,
    pub damage: f32,
    /// Урон при полном заряде.
    pub damage_max: f32,
    pub radius: f32,
    pub radius_max: f32,
    /// Оглушение (у блока — врага после парирования), с.
    pub stun: f32,
    /// Скорость движения в приёме, м/с.
    pub speed: f32,
    /// Интервал ударов вихря, с.
    pub tick: f32,
    pub knockback: f32,
    pub lift: f32,
    pub shake: f32,
    pub hitstop: f32,
    /// Доля урона, которую гасит блок.
    pub block: f32,
    /// Окно парирования от начала блока, с.
    pub parry: f32,
}

/// Комплект видимой брони героя.
#[derive(Deserialize, Clone)]
pub struct Outfit {
    pub name: String,
    pub items: Vec<String>,
}

/// Оружие: серия ударов на ЛКМ + особый приём на ПКМ. Модель — assets/game/weapons.json по id.
#[derive(Deserialize, Clone)]
pub struct Weapon {
    pub id: String,
    pub name: String,
    /// one | two (обе руки на рукояти) | dual | shield
    pub grip: String,
    pub arm_len: f32,
    pub crit_chance: f32,
    /// Оружие за спиной (правая/левая рука): [x, y, z — рукоять относительно торса, м;
    /// dx, dy, dz — куда смотрит клинок; поворот вокруг клинка, °].
    #[serde(default)]
    pub back_r: Vec<f32>,
    #[serde(default)]
    pub back_l: Vec<f32>,
    pub attacks: Vec<Attack>,
    pub special: Special,
}

impl Attack {
    pub fn total(&self) -> f32 {
        self.windup + self.swing + self.recover
    }
}

/// Атака врага: замах (телеграф) → удар → восстановление.
#[derive(Deserialize, Clone)]
pub struct EnemyAttack {
    pub range: f32,
    pub windup: f32,
    pub strike: f32,
    pub recover: f32,
    pub cooldown: f32,
    pub damage: f32,
    pub arc_deg: f32,
    pub lunge: f32,
    pub knockback: f32,
    pub lift: f32,
}

/// Приём тролля: замах (телеграф на земле) → удар → восстановление.
#[derive(Deserialize, Clone)]
pub struct TrollMove {
    pub windup: f32,
    pub strike: f32,
    pub recover: f32,
    pub cooldown: f32,
    pub damage: f32,
    /// Дистанция до героя, с которой тролль выбирает этот приём (для прыжка — минимальная).
    pub range: f32,
    /// Радиус зоны поражения.
    pub radius: f32,
    pub knockback: f32,
    pub lift: f32,
    /// Тряска камеры у самого тролля (дальше — слабее).
    pub shake: f32,
    /// Центр круга впереди тролля (удар сверху).
    #[serde(default)]
    pub ahead: f32,
    /// Ширина сектора, градусы (размах).
    #[serde(default)]
    pub arc_deg: f32,
    /// Обороты (вертушка).
    #[serde(default)]
    pub turns: f32,
    /// Скорость сноса к герою во время вертушки, м/с.
    #[serde(default)]
    pub drift: f32,
    /// Высота дуги прыжка, м.
    #[serde(default)]
    pub height: f32,
}

#[derive(Deserialize, Clone)]
pub struct TrollMoves {
    pub smash: TrollMove,
    pub sweep: TrollMove,
    pub spin: TrollMove,
    pub leap: TrollMove,
    /// Множитель урона по троллю, пока он оглушён после вертушки или застрял после прыжка.
    pub vuln_mult: f32,
}

#[derive(Resource, Deserialize, Clone)]
pub struct Tuning {
    pub move_speed: f32,
    pub accel: f32,
    pub jump_vel: f32,
    pub gravity: f32,
    /// «dash» — рывок как в Trove (по умолчанию), «roll» — кувырок через голову.
    #[serde(default = "default_dodge_style")]
    pub dodge_style: String,
    pub dodge_speed: f32,
    pub dodge_time: f32,
    pub dodge_cooldown: f32,
    pub cam_distance: f32,
    pub cam_height: f32,
    pub cam_sens: f32,
    pub combo_window: f32,
    pub crit_mult: f32,
    pub trail_life: f32,
    pub hero_mana: f32,
    /// Плавание: глубина, с которой герой плывёт (м), скорость в воде (м/с).
    pub swim_depth: f32,
    /// Бег на Shift (м/с) и скорость погружения при нырянии на C (м/с).
    pub sprint_speed: f32,
    pub dive_speed: f32,
    pub swim_speed: f32,
    /// Через сколько секунд без боя герой сам убирает оружие за спину.
    pub sheathe_after: f32,
    pub mana_regen: f32,
    /// Оружие на клавишах 1…N (в арене — для сравнения; в игре задаст класс).
    pub weapons: Vec<Weapon>,
    /// Комплекты брони (предметы из equipment.json); C — следующий комплект.
    pub outfits: Vec<Outfit>,
    pub start_outfit: usize,
    pub start_weapon: usize,
    pub goblin_hp: f32,
    pub goblin_speed: f32,
    pub goblin_count: usize,
    pub troll_hp: f32,
    pub troll_speed: f32,
    pub respawn: f32,
    pub spark_count: usize,
    pub death_cubes_max: usize,
    pub hero_hp: f32,
    pub hero_regen: f32,
    pub regen_delay: f32,
    pub hurt_iframes: f32,
    pub hero_respawn: f32,
    pub evade_slowmo: f32,
    pub evade_speed: f32,
    pub goblin_max_attackers: usize,
    pub goblin_attack: EnemyAttack,
    /// Гоблин-громила: медленнее, крепче, бьёт тяжелее (ИИ — как у гоблина).
    pub brute_hp: f32,
    pub brute_speed: f32,
    pub brute_count: usize,
    pub brute_attack: EnemyAttack,
    pub troll_moves: TrollMoves,
}

pub fn plugin(app: &mut App) {
    app.insert_resource(load_json::<Tuning>("tuning.json")).add_systems(Update, reload);
}

fn reload(keys: Res<ButtonInput<KeyCode>>, mut tuning: ResMut<Tuning>) {
    if keys.just_pressed(KeyCode::F5) {
        let path = format!("{}tuning.json", crate::model::ASSETS);
        match std::fs::read_to_string(&path).map(|s| serde_json::from_str::<Tuning>(&s)) {
            Ok(Ok(t)) => {
                *tuning = t;
                info!("tuning.json перечитан");
            }
            Ok(Err(e)) => warn!("tuning.json: {e}"),
            Err(e) => warn!("tuning.json: {e}"),
        }
    }
}

fn default_dodge_style() -> String {
    "dash".into()
}
