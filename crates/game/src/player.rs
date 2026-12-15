//! Герой: движение относительно камеры, прыжок, кувырок, серия из трёх ударов
//! с процедурной анимацией частей модели и шлейфом клинка.

use bevy::input::mouse::{AccumulatedMouseMotion, AccumulatedMouseScroll};
use bevy::prelude::*;
use bevy::window::{CursorGrabMode, CursorOptions, PrimaryWindow};

use crate::arena::Arena;
use crate::events::GameEvent;
use crate::fx::{hurt_number, sparks, spawn_cube, world_label, FxAssets, SlowMo, Trail, Trauma};
use crate::model::{load_json, spawn_parts, v2b, vox_material, ModelAsset, ModelData, Part};
use crate::tuning::Tuning;

pub fn plugin(app: &mut App) {
    app.add_message::<Strike>()
        .add_message::<HeroDamage>()
        .init_resource::<HurtFlash>()
        .add_systems(Startup, setup)
        .add_systems(
            Update,
            (mouse_look, take_damage, control, animate, camera_follow).chain().in_set(PlayerSet),
        )
        .add_systems(
            PostUpdate,
            (sample_trail, dodge_fx).after(bevy::transform::TransformSystems::Propagate),
        );
}

#[derive(SystemSet, Debug, Clone, PartialEq, Eq, Hash)]
pub struct PlayerSet;

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum PState {
    Normal,
    Dodge,
    Attack,
}

#[derive(Component)]
pub struct Player {
    pub vel: Vec3,
    pub yaw: f32,
    pub on_ground: bool,
    pub state: PState,
    pub t: f32,
    pub combo: usize,
    pub queued: bool,
    pub hit_done: bool,
    pub since_attack: f32,
    pub dodge_cd: f32,
    pub dodge_dir: Vec3,
    pub phase: f32,
    pub speed01: f32,
    pub idle_t: f32,
    pub hp: f32,
    pub max_hp: f32,
    /// Неуязвимость после попадания (с).
    pub invuln: f32,
    /// Таймер позы «вздрогнул» после удара (с).
    pub hurt: f32,
    pub since_hurt: f32,
    /// >0 — герой мёртв, отсчёт до возрождения (с).
    pub dead: f32,
}

/// Удар врага по герою (пишет enemy.rs, применяет take_damage).
#[derive(Message, Clone)]
pub struct HeroDamage {
    pub amount: f32,
    pub dir: Vec3,
    pub knockback: f32,
    pub lift: f32,
    /// Низкий удар (размах тролля): если герой в прыжке выше полуметра — промах.
    pub jumpable: bool,
}

/// Красная вспышка по краям экрана при уроне (1 → 0), её рисует hud.rs.
#[derive(Resource, Default)]
pub struct HurtFlash(pub f32);

/// Воксели частей героя (локально) — для разлёта при смерти.
#[derive(Resource)]
struct HeroCubes(Vec<(Entity, Vec<(Vec3, [i32; 3])>)>);

/// Части модели по ролям (для героя и врагов).
#[derive(Component, Clone)]
pub struct Rig {
    pub body: Entity,
    pub torso: Entity,
    pub head: Option<Entity>,
    pub leg_l: Option<Entity>,
    pub leg_r: Option<Entity>,
    pub hand_l: Option<Entity>,
    pub hand_r: Option<Entity>,
    pub weapon: Option<Entity>,
}

impl Rig {
    pub fn from_parts(body: Entity, asset: &ModelAsset, ents: &[Entity]) -> Self {
        let find = |n: &str| asset.parts.iter().position(|p| p.name == n).map(|i| ents[i]);
        Rig {
            body,
            torso: find("torso").expect("torso"),
            head: find("head"),
            leg_l: find("leg_l"),
            leg_r: find("leg_r"),
            hand_l: find("hand_l").or_else(|| find("arm_l")),
            hand_r: find("hand_r").or_else(|| find("arm_r")),
            weapon: find("weapon"),
        }
    }
}

#[derive(Resource)]
pub struct HeroInfo {
    pub shoulder: Vec3,
    pub reach: f32,
    pub mat: Handle<StandardMaterial>,
}

#[derive(Resource)]
pub struct CamRig {
    pub yaw: f32,
    pub pitch: f32,
    pub dist: f32,
    pub focus: Vec3,
}

/// Автоатака для кадров самопроверки (VOXEL_AUTOATTACK).
#[derive(Resource)]
pub struct AutoAttack {
    pub every: f32,
    pub t: f32,
}

/// Автокувырок для кадров самопроверки уклонения (VOXEL_AUTODODGE).
#[derive(Resource)]
pub struct AutoDodge {
    pub every: f32,
    pub t: f32,
}

/// Удар героя: момент попадания текущей атаки.
#[derive(Message, Clone)]
pub struct Strike {
    pub origin: Vec3,
    pub forward: Vec3,
    pub attack: usize,
}

fn setup(
    mut commands: Commands,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    arena: Res<Arena>,
    tuning: Res<Tuning>,
    mut window: Query<&mut CursorOptions, With<PrimaryWindow>>,
) {
    let data: ModelData = load_json("hero.json");
    let asset = ModelAsset::new(data, &mut meshes);
    let mat = vox_material(&mut materials);
    let start = spawn_point(&arena);
    let player = commands
        .spawn((
            Transform::from_translation(start),
            Visibility::default(),
            Player {
                vel: Vec3::ZERO,
                yaw: 0.0,
                on_ground: true,
                state: PState::Normal,
                t: 0.0,
                combo: 0,
                queued: false,
                hit_done: false,
                since_attack: 9.0,
                dodge_cd: 0.0,
                dodge_dir: Vec3::Z,
                phase: 0.0,
                speed01: 0.0,
                idle_t: 0.0,
                hp: tuning.hero_hp,
                max_hp: tuning.hero_hp,
                invuln: 0.0,
                hurt: 0.0,
                since_hurt: 99.0,
                dead: 0.0,
            },
        ))
        .id();
    let body = commands
        .spawn((
            Transform::IDENTITY,
            Visibility::default(),
            Part { name: "body", rest: Vec3::ZERO, index: usize::MAX },
            ChildOf(player),
        ))
        .id();
    let ents = spawn_parts(&mut commands, &asset, mat.clone(), body);
    commands.insert_resource(HeroCubes(
        asset.parts.iter().zip(&ents).map(|(p, e)| (*e, p.cubes.clone())).collect(),
    ));
    let rig = Rig::from_parts(body, &asset, &ents);
    commands.entity(player).insert(rig);

    let torso = asset.data.parts.iter().find(|p| p.name == "torso").unwrap();
    let sh = Vec3::from_array(asset.data.shoulder_r.unwrap_or([-6.5, 0.0, 12.0]));
    let shoulder = v2b((sh - Vec3::from_array(torso.pivot)) * asset.data.scale);
    let reach = asset.parts.iter().find(|p| p.name == "weapon").map(|p| p.reach).unwrap_or(1.0);
    commands.insert_resource(HeroInfo { shoulder, reach, mat });
    if std::env::var("VOXEL_AUTODODGE").is_ok() {
        commands.insert_resource(AutoDodge { every: 0.55, t: 2.0 });
    }
    let cam_yaw = std::env::var("VOXEL_CAMYAW").ok().and_then(|v| v.parse().ok()).unwrap_or(0.0);
    commands.insert_resource(CamRig { yaw: cam_yaw, pitch: 0.42, dist: tuning.cam_distance, focus: start });
    if let Ok(mut c) = window.single_mut() {
        c.grab_mode = CursorGrabMode::Locked;
        c.visible = false;
    }
}

fn spawn_point(arena: &Arena) -> Vec3 {
    Vec3::new(0.0, arena.ground(0.0, -3.0), -3.0)
}

/// Удары врагов по герою: уклонение кувырком, урон, неуязвимость, смерть.
#[allow(clippy::too_many_arguments)]
fn take_damage(
    mut commands: Commands,
    time: Res<Time>,
    tuning: Res<Tuning>,
    hero: Res<HeroInfo>,
    cubes: Res<HeroCubes>,
    mut msgs: MessageReader<HeroDamage>,
    mut q: Query<(&mut Player, &Transform, &Rig)>,
    mut fx: ResMut<FxAssets>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    mut trauma: ResMut<Trauma>,
    mut slow: ResMut<SlowMo>,
    mut flash: ResMut<HurtFlash>,
    mut events: MessageWriter<GameEvent>,
    gts: Query<&GlobalTransform>,
    mut vis: Query<&mut Visibility>,
    arena: Res<Arena>,
) {
    let dt = time.delta_secs();
    let Ok((mut p, tr, rig)) = q.single_mut() else { return };
    let airborne = tr.translation.y - arena.ground_smooth(tr.translation.x, tr.translation.z, 0.15) > 0.55;
    p.invuln -= dt;
    p.hurt -= dt;
    p.since_hurt += dt;
    if p.dead <= 0.0 && p.since_hurt > tuning.regen_delay {
        p.hp = (p.hp + tuning.hero_regen * dt).min(p.max_hp);
    }
    let mut evaded = false;
    for m in msgs.read() {
        if p.dead > 0.0 {
            continue;
        }
        if p.state == PState::Dodge || (m.jumpable && airborne) {
            // кувырок = неуязвимость; награда — замедление времени
            if !evaded {
                evaded = true;
                events.write(GameEvent::Evaded { pos: tr.translation });
                world_label(&mut commands, &fx, tr.translation + Vec3::Y * 2.1, "Уклон!", Color::srgb(0.6, 0.9, 1.0));
                sparks(&mut commands, &fx, tr.translation + Vec3::Y * 0.8, Vec3::Y, 14, false);
                slow.time = tuning.evade_slowmo;
                slow.speed = tuning.evade_speed;
            }
            continue;
        }
        if p.invuln > 0.0 {
            continue;
        }
        p.hp -= m.amount;
        p.vel += m.dir * m.knockback + Vec3::Y * m.lift;
        p.on_ground = false;
        p.invuln = tuning.hurt_iframes;
        p.hurt = 0.3;
        p.since_hurt = 0.0;
        p.state = PState::Normal; // удар прерывает атаку героя
        p.queued = false;
        trauma.0 = (trauma.0 + 0.5).min(1.0);
        flash.0 = 1.0;
        hurt_number(&mut commands, &fx, tr.translation + Vec3::Y * 2.0, m.amount.round() as i32);
        events.write(GameEvent::HeroHurt { amount: m.amount, pos: tr.translation });
        if p.hp <= 0.0 {
            p.hp = 0.0;
            p.dead = tuning.hero_respawn;
            events.write(GameEvent::HeroDeath { pos: tr.translation });
            // герой разлетается на свои воксели
            let center = tr.translation + Vec3::Y * 0.9;
            for (e, list) in &cubes.0 {
                let Ok(gt) = gts.get(*e) else { continue };
                for (i, (local, c)) in list.iter().enumerate() {
                    if i % 2 != 0 {
                        continue;
                    }
                    let w = gt.transform_point(*local);
                    let v = (w - center).normalize_or_zero() * (1.5 + fastrand::f32() * 3.0)
                        + m.dir * (2.0 + fastrand::f32() * 3.0)
                        + Vec3::Y * (2.5 + fastrand::f32() * 4.0);
                    let mat = fx.color(&mut materials, *c);
                    spawn_cube(&mut commands, &fx, mat, w, v, 0.085, 2.0 + fastrand::f32() * 1.2, true);
                }
            }
            if let Ok(mut v) = vis.get_mut(rig.body) {
                *v = Visibility::Hidden;
            }
            trauma.0 = 1.0;
        }
    }
    // герой вспыхивает красным при попадании
    if let Some(mut m) = materials.get_mut(&hero.mat) {
        let k = (p.hurt / 0.3).clamp(0.0, 1.0);
        m.emissive = LinearRgba::rgb(0.9 * k, 0.06 * k, 0.04 * k);
    }
}

fn mouse_look(
    motion: Res<AccumulatedMouseMotion>,
    scroll: Res<AccumulatedMouseScroll>,
    keys: Res<ButtonInput<KeyCode>>,
    mouse: Res<ButtonInput<MouseButton>>,
    tuning: Res<Tuning>,
    mut cam: ResMut<CamRig>,
    mut window: Query<&mut CursorOptions, With<PrimaryWindow>>,
) {
    if std::env::var("VOXEL_CAPTURE").is_ok() {
        return; // кадры самопроверки не должна сбивать живая мышь
    }
    let Ok(mut cursor) = window.single_mut() else { return };
    if keys.just_pressed(KeyCode::Escape) {
        cursor.grab_mode = CursorGrabMode::None;
        cursor.visible = true;
    }
    if mouse.just_pressed(MouseButton::Left) && cursor.visible {
        cursor.grab_mode = CursorGrabMode::Locked;
        cursor.visible = false;
        return;
    }
    if cursor.visible {
        return;
    }
    cam.yaw -= motion.delta.x * tuning.cam_sens;
    cam.pitch = (cam.pitch + motion.delta.y * tuning.cam_sens).clamp(-0.25, 1.25);
    cam.dist = (cam.dist - scroll.delta.y * 0.5).clamp(3.0, 14.0);
}

fn flat_forward(yaw: f32) -> Vec3 {
    Vec3::new(yaw.sin(), 0.0, yaw.cos())
}

fn angle_lerp(a: f32, b: f32, k: f32) -> f32 {
    let mut d = (b - a) % std::f32::consts::TAU;
    if d > std::f32::consts::PI {
        d -= std::f32::consts::TAU;
    }
    if d < -std::f32::consts::PI {
        d += std::f32::consts::TAU;
    }
    a + d * k
}

#[allow(clippy::too_many_arguments)]
fn control(
    mut commands: Commands,
    time: Res<Time>,
    keys: Res<ButtonInput<KeyCode>>,
    mouse: Res<ButtonInput<MouseButton>>,
    tuning: Res<Tuning>,
    arena: Res<Arena>,
    cam: Res<CamRig>,
    mut strikes: MessageWriter<Strike>,
    mut q: Query<(&mut Player, &mut Transform)>,
    window: Query<&CursorOptions, With<PrimaryWindow>>,
    mut auto: Option<ResMut<AutoAttack>>,
    mut auto_dodge: Option<ResMut<AutoDodge>>,
    mut events: MessageWriter<GameEvent>,
    fx: Res<FxAssets>,
    rigs: Query<&Rig, With<Player>>,
    mut vis: Query<&mut Visibility>,
) {
    let dt = time.delta_secs();
    if dt <= 0.0 {
        return;
    }
    let captured = window.single().map(|c| !c.visible).unwrap_or(true);
    let Ok((mut p, mut tr)) = q.single_mut() else { return };
    if p.dead > 0.0 {
        // мёртв: ждём возрождения в центре арены
        p.dead -= dt;
        p.vel = Vec3::ZERO;
        if p.dead <= 0.0 {
            p.dead = 0.0;
            p.hp = p.max_hp;
            p.invuln = 1.5;
            p.state = PState::Normal;
            tr.translation = spawn_point(&arena);
            if let Some(v) = rigs.single().ok().and_then(|r| vis.get_mut(r.body).ok()) {
                let mut v = v;
                *v = Visibility::Inherited;
            }
            for _ in 0..24 {
                let v = Vec3::new(fastrand::f32() - 0.5, fastrand::f32() * 1.6, fastrand::f32() - 0.5) * 5.0;
                spawn_cube(&mut commands, &fx, fx.spark.clone(), tr.translation + Vec3::Y * 0.6, v, 0.08, 0.6, false);
            }
        }
        return;
    }
    let fwd = flat_forward(cam.yaw);
    let right = Vec3::new(-cam.yaw.cos(), 0.0, cam.yaw.sin());
    let mut input = Vec3::ZERO;
    if keys.pressed(KeyCode::KeyW) {
        input += fwd;
    }
    if keys.pressed(KeyCode::KeyS) {
        input -= fwd;
    }
    if keys.pressed(KeyCode::KeyD) {
        input += right;
    }
    if keys.pressed(KeyCode::KeyA) {
        input -= right;
    }
    let input = input.normalize_or_zero();
    p.dodge_cd -= dt;
    p.since_attack += dt;

    let mut dodge = keys.just_pressed(KeyCode::ShiftLeft);
    if let Some(a) = auto_dodge.as_mut() {
        a.t -= dt;
        if a.t <= 0.0 {
            a.t = a.every;
            dodge = true;
        }
    }
    // кувырок отменяет удар — для отзывчивости
    if dodge && p.dodge_cd <= 0.0 && p.state != PState::Dodge {
        let dir = if input != Vec3::ZERO { input } else { flat_forward(p.yaw) };
        p.state = PState::Dodge;
        p.t = 0.0;
        p.dodge_dir = dir;
        p.yaw = dir.x.atan2(dir.z);
        p.dodge_cd = tuning.dodge_cooldown + tuning.dodge_time;
        p.queued = false;
        events.write(GameEvent::Dodge { pos: tr.translation });
    }

    let mut click = captured && mouse.just_pressed(MouseButton::Left);
    if let Some(a) = auto.as_mut() {
        a.t -= dt;
        if a.t <= 0.0 {
            a.t = a.every;
            click = true;
        }
    }
    match p.state {
        PState::Normal => {
            if click {
                let next = if p.since_attack < tuning.combo_window && p.combo < tuning.attacks.len() - 1 {
                    p.combo + 1
                } else {
                    0
                };
                start_attack(&mut p, next, &tuning, cam.yaw);
                events.write(GameEvent::Swing { attack: next, pos: tr.translation });
            } else {
                let target = input * tuning.move_speed;
                let cur = Vec3::new(p.vel.x, 0.0, p.vel.z);
                let k = (tuning.accel * dt / tuning.move_speed.max(0.1)).min(1.0);
                let nv = cur.lerp(target, k);
                p.vel.x = nv.x;
                p.vel.z = nv.z;
                if input != Vec3::ZERO {
                    let want = input.x.atan2(input.z);
                    p.yaw = angle_lerp(p.yaw, want, (14.0 * dt).min(1.0));
                }
                if keys.just_pressed(KeyCode::Space) && p.on_ground {
                    p.vel.y = tuning.jump_vel;
                    p.on_ground = false;
                    events.write(GameEvent::Jump { pos: tr.translation });
                }
            }
        }
        PState::Dodge => {
            p.t += dt;
            let u = (p.t / tuning.dodge_time).clamp(0.0, 1.0);
            let k = 1.0 - 0.65 * u * u;
            let v = p.dodge_dir * tuning.dodge_speed * k;
            p.vel.x = v.x;
            p.vel.z = v.z;
            if p.t >= tuning.dodge_time {
                p.state = PState::Normal;
                p.vel.x *= 0.35;
                p.vel.z *= 0.35;
            }
        }
        PState::Attack => {
            if click {
                p.queued = true;
            }
            let a = tuning.attacks[p.combo].clone();
            p.t += dt;
            let fwd_p = flat_forward(p.yaw);
            let swing_t = p.t - a.windup;
            // выпад вперёд во время удара, иначе гасим скорость
            let lunge = if (0.0..a.swing).contains(&swing_t) { a.lunge } else { 0.0 };
            let target = fwd_p * lunge;
            let cur = Vec3::new(p.vel.x, 0.0, p.vel.z);
            let nv = cur.lerp(target, (25.0 * dt).min(1.0));
            p.vel.x = nv.x;
            p.vel.z = nv.z;
            if a.hop > 0.0 && (0.0..dt * 1.5).contains(&swing_t) {
                p.vel.y = -16.0; // со всего маху вниз
            }
            if !p.hit_done && swing_t >= a.swing * a.hit_at {
                p.hit_done = true;
                strikes.write(Strike { origin: tr.translation, forward: fwd_p, attack: p.combo });
            }
            let can_chain = p.combo < tuning.attacks.len() - 1;
            if p.queued && can_chain && swing_t >= a.swing * 0.9 {
                let next = p.combo + 1;
                start_attack(&mut p, next, &tuning, cam.yaw);
                events.write(GameEvent::Swing { attack: next, pos: tr.translation });
            } else if p.t >= a.total() {
                p.state = PState::Normal;
                p.since_attack = 0.0;
                p.queued = false;
            }
        }
    }

    // физика: гравитация, земля, препятствия
    p.vel.y -= tuning.gravity * dt;
    let old = tr.translation;
    let mut np = old + p.vel * dt;
    arena.resolve(&mut np, 0.35);
    let g_new = arena.ground_smooth(np.x, np.z, 0.15);
    if g_new - old.y > 0.55 {
        np.x = old.x; // стена выше полублока — не заходим
        np.z = old.z;
    }
    let g = arena.ground_smooth(np.x, np.z, 0.15);
    if np.y <= g {
        np.y = g;
        if p.vel.y < -6.0 && !p.on_ground {
            events.write(GameEvent::Land { pos: np });
        }
        if p.vel.y < 0.0 {
            p.vel.y = 0.0;
        }
        p.on_ground = true;
    } else if np.y > g + 0.05 {
        p.on_ground = false;
    }
    tr.translation = np;
    tr.rotation = Quat::from_rotation_y(p.yaw);

    let hspeed = Vec2::new(p.vel.x, p.vel.z).length();
    p.speed01 = (hspeed / tuning.move_speed).min(1.2);
    p.phase += hspeed * dt * 2.1;
    p.idle_t += dt;
}

fn start_attack(p: &mut Player, i: usize, tuning: &Tuning, cam_yaw: f32) {
    let a = &tuning.attacks[i];
    p.state = PState::Attack;
    p.t = 0.0;
    p.combo = i;
    p.hit_done = false;
    p.queued = false;
    p.yaw = cam_yaw;
    if a.hop > 0.0 {
        p.vel.y = a.hop;
        p.on_ground = false;
    }
}

// ---------------------------------------------------------------- анимация

fn ease_out(u: f32) -> f32 {
    1.0 - (1.0 - u.clamp(0.0, 1.0)).powf(2.6)
}

fn smooth(u: f32) -> f32 {
    let u = u.clamp(0.0, 1.0);
    u * u * (3.0 - 2.0 * u)
}

fn slerp_dir(a: Vec3, b: Vec3, t: f32) -> Vec3 {
    Quat::IDENTITY.slerp(Quat::from_rotation_arc(a, b), t) * a
}

fn path(d: &[Vec3; 3], u: f32) -> Vec3 {
    if u < 0.5 { slerp_dir(d[0], d[1], u * 2.0) } else { slerp_dir(d[1], d[2], u * 2.0 - 1.0) }
}

/// Поворот кисти так, чтобы клинок смотрел вдоль dir (плоскостью по ходу удара).
fn blade_rot(dir: Vec3) -> Quat {
    Quat::from_rotation_arc(Vec3::Y, dir)
}

fn animate(
    time: Res<Time>,
    tuning: Res<Tuning>,
    hero: Res<HeroInfo>,
    q: Query<(&Player, &Rig)>,
    mut parts: Query<(&Part, &mut Transform)>,
    mut air: Local<f32>,
) {
    let Ok((p, rig)) = q.single() else { return };
    // поза полёта включается плавно, а не рывком
    let want_air = if !p.on_ground && p.state == PState::Normal { 1.0 } else { 0.0 };
    *air += (want_air - *air) * (1.0 - (-10.0 * time.delta_secs()).exp());
    let set = |parts: &mut Query<(&Part, &mut Transform)>, e: Option<Entity>, off: Vec3, rot: Quat| {
        if let Some(e) = e {
            if let Ok((part, mut t)) = parts.get_mut(e) {
                t.translation = part.rest + off;
                t.rotation = rot;
            }
        }
    };
    let s = p.speed01;
    let sw = p.phase.sin();
    let breathe = (p.idle_t * 2.4).sin() * 0.012;

    // базовая поза: бег, дыхание, полёт
    let mut body_off = Vec3::Y * ((p.phase.sin().abs()) * 0.07 * s + breathe);
    let mut body_rot = Quat::IDENTITY;
    let mut torso_rot = Quat::from_rotation_x(0.16 * s);
    let a = *air;
    let mut leg = 0.75 * sw * s * (1.0 - a);
    let mut leg_l = Quat::from_rotation_x(-leg - 0.55 * a);
    let mut leg_r = Quat::from_rotation_x(leg + 0.3 * a);
    let mut hand_l_off = Vec3::new(0.0, breathe, -0.16 * sw * s);
    let mut hand_r_off = Vec3::new(0.0, breathe, 0.16 * sw * s);
    let mut hand_r_rot = Quat::from_rotation_x(0.25 * s);
    let mut hand_r_abs: Option<Vec3> = None;
    let mut head_rot = Quat::IDENTITY;
    let mut head_off = Vec3::ZERO;
    let mut torso_off = Vec3::ZERO;
    let mut leg_off = Vec3::ZERO;

    match p.state {
        PState::Dodge => {
            let k = (p.t / tuning.dodge_time).clamp(0.0, 1.0);
            let ease = |x: f32| 0.5 - 0.5 * (x.clamp(0.0, 1.0) * std::f32::consts::PI).cos();
            if tuning.dodge_style == "roll" {
                // кувырок (приём Veloren): сначала тело сжимается в ком — грудь к поясу, голова
                // в плечи, ноги под себя; потом ровный оборот с постоянной скоростью; потом раскрытие
                let tuck = if k < 0.18 { ease(k / 0.18) } else if k > 0.8 { 1.0 - ease((k - 0.8) / 0.2) } else { 1.0 };
                let spin = ((k - 0.18) / 0.62).clamp(0.0, 1.0); // линейно: катится, а не мелькает
                body_rot = Quat::from_rotation_x(0.45 * tuck + spin * std::f32::consts::TAU);
                let c = Vec3::new(0.0, 0.46, 0.05); // центр сжатого кома
                body_off = c - body_rot * c - Vec3::Y * 0.12 * tuck;
                torso_off = Vec3::new(0.0, -0.1, 0.03) * tuck;
                torso_rot = Quat::from_rotation_x(0.55 * tuck);
                head_off = Vec3::new(0.0, -0.2, 0.07) * tuck;
                head_rot = Quat::from_rotation_x(0.35 * tuck);
                leg_off = Vec3::new(0.0, 0.12, 0.08) * tuck;
                leg_l = Quat::from_rotation_x(-1.45 * tuck);
                leg_r = Quat::from_rotation_x(-1.25 * tuck);
                hand_l_off = Vec3::new(-0.08, -0.1, 0.16) * tuck;
                hand_r_off = Vec3::new(0.08, -0.1, 0.16) * tuck;
                hand_r_rot = Quat::from_rotation_x(-1.3 * tuck);
            } else {
                // рывок как в Trove: присед → низкий прыжок-выпад вперёд → приземление;
                // голова остаётся сверху и смотрит вперёд
                let crouch = if k < 0.15 { ease(k / 0.15) } else if k > 0.8 { 1.0 - ease((k - 0.8) / 0.2) } else { 1.0 };
                let hop = (((k - 0.12) / 0.68).clamp(0.0, 1.0) * std::f32::consts::PI).sin();
                let land = if k > 0.78 { (((k - 0.78) / 0.22) * std::f32::consts::PI).sin() } else { 0.0 };
                body_off = Vec3::Y * (-0.12 * crouch + 0.16 * hop - 0.08 * land);
                body_rot = Quat::from_rotation_x(0.35 * crouch);
                torso_rot = Quat::from_rotation_x(0.25 * crouch);
                head_rot = Quat::from_rotation_x(-0.45 * crouch);
                leg_l = Quat::from_rotation_x(-1.1 * crouch);
                leg_r = Quat::from_rotation_x(0.9 * crouch);
                hand_l_off = Vec3::new(0.0, 0.06, -0.22) * crouch;
                hand_r_off = Vec3::new(0.0, 0.06, -0.22) * crouch;
                hand_r_rot = Quat::from_rotation_x(-0.9 * crouch);
            }
        }
        PState::Attack => {
            let a = &tuning.attacks[p.combo];
            let d = a.dirs.map(|v| Vec3::from_array(v).normalize());
            let sh = hero.shoulder;
            let rest = parts.get(rig.hand_r.unwrap()).map(|(pt, _)| pt.rest).unwrap_or(Vec3::ZERO);
            let at = |dir: Vec3| sh + dir * tuning.arm_len;
            let (pos, rot, tw, ln) = if p.t < a.windup {
                let u = ease_out(p.t / a.windup);
                (rest.lerp(at(d[0]), u), Quat::IDENTITY.slerp(blade_rot(d[0]), u), a.twist[0] * u, a.lean[0] * u)
            } else if p.t < a.windup + a.swing {
                let u = ease_out((p.t - a.windup) / a.swing);
                let dir = path(&d, u);
                (at(dir), blade_rot(dir), a.twist[0] + (a.twist[1] - a.twist[0]) * u, a.lean[0] + (a.lean[1] - a.lean[0]) * u)
            } else {
                let u = smooth((p.t - a.windup - a.swing) / a.recover);
                (at(d[2]).lerp(rest, u), blade_rot(d[2]).slerp(Quat::IDENTITY, u), a.twist[1] * (1.0 - u), a.lean[1] * (1.0 - u))
            };
            hand_r_abs = Some(pos);
            hand_r_rot = rot;
            torso_rot = Quat::from_rotation_y(tw) * Quat::from_rotation_x(ln);
            head_rot = Quat::from_rotation_y(-tw * 0.6);
            hand_l_off = Vec3::new(-0.06 * tw.signum() * tw.abs().min(1.0), 0.04, -0.14);
            leg = 0.4;
            leg_l = Quat::from_rotation_x(-leg);
            leg_r = Quat::from_rotation_x(leg * 0.8);
            body_off = Vec3::Y * breathe - Vec3::Y * 0.03;
        }
        PState::Normal => {}
    }

    if p.hurt > 0.0 {
        let k = (p.hurt / 0.3).clamp(0.0, 1.0);
        torso_rot = Quat::from_rotation_x(-0.5 * k) * torso_rot;
        head_rot = Quat::from_rotation_x(-0.35 * k) * head_rot;
        hand_l_off += Vec3::new(0.0, 0.12 * k, 0.08 * k);
    }
    if let Ok((_, mut t)) = parts.get_mut(rig.body) {
        t.translation = body_off;
        t.rotation = body_rot;
    }
    set(&mut parts, Some(rig.torso), torso_off, torso_rot);
    set(&mut parts, rig.head, head_off, head_rot);
    set(&mut parts, rig.leg_l, leg_off, leg_l);
    set(&mut parts, rig.leg_r, leg_off, leg_r);
    set(&mut parts, rig.hand_l, hand_l_off, Quat::IDENTITY);
    if let Some(e) = rig.hand_r {
        if let Ok((part, mut t)) = parts.get_mut(e) {
            t.translation = hand_r_abs.unwrap_or(part.rest + hand_r_off);
            t.rotation = hand_r_rot;
        }
    }
}

fn sample_trail(
    tuning: Res<Tuning>,
    hero: Res<HeroInfo>,
    q: Query<(&Player, &Rig)>,
    gts: Query<&GlobalTransform>,
    mut trail: Query<&mut Trail>,
) {
    let Ok((p, rig)) = q.single() else { return };
    let Ok(mut tr) = trail.single_mut() else { return };
    tr.life = tuning.trail_life;
    let active = p.state == PState::Attack && {
        let a = &tuning.attacks[p.combo];
        p.t > a.windup * 0.7 && p.t < a.windup + a.swing + a.recover * 0.3
    };
    tr.active = active;
    if !active {
        return;
    }
    let Some(w) = rig.weapon else { return };
    let Ok(gt) = gts.get(w) else { return };
    let base = gt.transform_point(Vec3::Y * hero.reach * 0.3);
    let tip = gt.transform_point(Vec3::Y * hero.reach * 1.08);
    tr.samples.push_back((base, tip, 0.0));
}

fn camera_follow(
    time: Res<Time<Real>>,
    tuning: Res<Tuning>,
    arena: Res<Arena>,
    mut cam: ResMut<CamRig>,
    mut trauma: ResMut<Trauma>,
    player: Query<&Transform, (With<Player>, Without<Camera3d>)>,
    mut camera: Query<&mut Transform, With<Camera3d>>,
    enemies: Query<(&Transform, &crate::enemy::Enemy), (Without<Player>, Without<Camera3d>)>,
) {
    let Ok(pt) = player.single() else { return };
    let Ok(mut ct) = camera.single_mut() else { return };
    let dt = time.delta_secs();
    let target = pt.translation + Vec3::Y * tuning.cam_height;
    cam.focus = cam.focus.lerp(target, 1.0 - (-14.0 * dt).exp());
    let f = flat_forward(cam.yaw);
    let mut pos = cam.focus - f * cam.dist * cam.pitch.cos() + Vec3::Y * cam.dist * cam.pitch.sin();
    // не залезаем внутрь крупных врагов: подтягиваем камеру к герою
    for (et, en) in &enemies {
        if en.radius < 1.0 {
            continue;
        }
        let c = et.translation + Vec3::Y * en.height * 0.5;
        let r = (en.radius + 0.5).max(en.height * 0.5);
        for _ in 0..14 {
            if pos.distance(c) >= r {
                break;
            }
            pos = pos.lerp(cam.focus, 0.18);
        }
    }
    let g = arena.ground(pos.x, pos.z) + 0.35;
    if pos.y < g {
        pos.y = g;
    }
    // тряска ∝ травме², затухает за ~0.5 с
    trauma.0 = (trauma.0 - dt * 1.8).max(0.0);
    let k = trauma.0 * trauma.0;
    let t = time.elapsed_secs();
    let shake = Vec3::new((t * 61.0).sin(), (t * 73.0 + 1.3).sin(), (t * 53.0 + 2.1).sin()) * 0.22 * k;
    ct.translation = pos + shake;
    ct.look_at(cam.focus + shake * 0.5, Vec3::Y);
    let roll = (t * 47.0).sin() * 0.03 * k;
    ct.rotate_local_z(roll);
}


// ---------------------------------------------------------------- кувырок: пыль из-под ног

fn dodge_fx(
    mut commands: Commands,
    mut fx: ResMut<FxAssets>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    q: Query<(&Player, &Transform)>,
    mut was: Local<bool>,
) {
    let Ok((p, tr)) = q.single() else { return };
    let now = p.state == PState::Dodge;
    if now && !*was {
        let dust = fx.color(&mut materials, [168, 140, 100]);
        let back = -p.dodge_dir;
        for i in 0..6 {
            let a = (i as f32 / 6.0 - 0.5) * 2.0;
            let d = Quat::from_rotation_y(a) * back;
            spawn_cube(&mut commands, &fx, dust.clone(), tr.translation + Vec3::Y * 0.1 + d * 0.3,
                d * (1.5 + fastrand::f32() * 2.0) + Vec3::Y * (1.0 + fastrand::f32() * 1.5),
                0.07 + fastrand::f32() * 0.06, 0.45, false);
        }
    }
    *was = now;
}
