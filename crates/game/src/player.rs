//! Герой: движение относительно камеры, прыжок, кувырок, оружие (серия ударов на ЛКМ,
//! особый приём за ману на ПКМ, смена на 1…4) с процедурной анимацией частей и шлейфом клинка.

use bevy::input::mouse::{AccumulatedMouseMotion, AccumulatedMouseScroll};
use bevy::prelude::*;
use bevy::window::{CursorGrabMode, CursorOptions, PrimaryWindow};
use serde::Deserialize;

use crate::world::Terrain;
use crate::events::GameEvent;
use crate::fx::{hurt_number, sparks, spawn_cube, world_label, FxAssets, SlowMo, Trail, Trauma};
use crate::model::{build_mesh, load_json, spawn_parts, v2b, vox_material, ModelAsset, ModelData, Part};
use crate::tuning::{Attack, Special, Tuning, Weapon};

pub fn plugin(app: &mut App) {
    app.add_message::<Strike>()
        .add_message::<HeroDamage>()
        .add_message::<Parried>()
        .init_resource::<HurtFlash>()
        .init_resource::<InputBlocked>()
        .add_systems(Startup, setup)
        .add_systems(
            Update,
            (mouse_look, take_damage, control, weapon_visuals, equip_visuals, animate, camera_follow).chain().in_set(PlayerSet),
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
    /// Особый приём оружия (ПКМ).
    Special,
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
    /// Индекс в tuning.weapons.
    pub weapon: usize,
    pub mana: f32,
    pub max_mana: f32,
    /// Фаза приёма: 0 — заряд/действие, 1 — удар после заряда.
    pub sp_phase: u8,
    /// Заряд 0…1 (заряженный удар).
    pub charge: f32,
    pub sp_tick: f32,
    pub sp_dir: Vec3,
    /// Метка рывка: каждый враг получает урон от одного рывка один раз.
    pub tag: u32,
    /// После парирования следующий удар — гарантированный крит.
    pub riposte: bool,
    /// Оружие в руках (иначе — за спиной).
    pub armed: bool,
    /// Секунд без боя (для автоматического «убрать за спину»).
    pub calm: f32,
    /// >0 — идёт движение «достать/убрать» (0…SWAP_TIME); в середине оружие переходит в руку/за спину.
    pub swap: f32,
    /// Индекс в tuning.outfits.
    pub outfit: usize,
    /// Плывёт (глубина больше tuning.swim_depth).
    pub swimming: bool,
    /// Ныряет (C в воде): уходит под воду, отпустил — всплывает.
    pub diving: bool,
    /// Бежит (Shift).
    pub sprint: bool,
}

/// Видимая броня героя: предметы из equipment.json, надетые на части модели.
#[derive(Resource)]
struct HeroEquip(Vec<(String, Entity)>);

#[derive(Deserialize)]
struct EquipItem {
    attach: String,
    voxels: Vec<i32>,
}

#[derive(Deserialize)]
struct EquipFile {
    scale: f32,
    items: std::collections::HashMap<String, EquipItem>,
}

/// Длительность движения «достать/убрать оружие», с.
const SWAP_TIME: f32 = 0.42;

/// Достать оружие сразу (удар или приём из положения «за спиной»).
fn draw_now(p: &mut Player) {
    p.armed = true;
    p.swap = 0.0;
    p.calm = 0.0;
}

impl Player {
    pub fn weapon<'a>(&self, tuning: &'a Tuning) -> &'a Weapon {
        &tuning.weapons[self.weapon.min(tuning.weapons.len() - 1)]
    }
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
    /// Кто ударил — его оглушит парирование.
    pub source: Option<Entity>,
}

/// Герой парировал удар щитом: враг оглушён (читает enemy.rs).
#[derive(Message, Clone)]
pub struct Parried {
    pub target: Entity,
    pub stun: f32,
}

/// Меши оружия в руках героя: по одному набору на оружие из tuning.weapons, видим текущий.
#[derive(Resource)]
pub struct HeroWeapons {
    /// (сущность, длина вдоль +Y) — правая и левая рука.
    pub r: Vec<(Entity, f32)>,
    pub l: Vec<Option<(Entity, f32)>>,
}

#[derive(Deserialize)]
struct WeaponSet {
    r: Vec<i32>,
    l: Vec<i32>,
}

#[derive(Deserialize)]
struct WeaponsFile {
    scale: f32,
    weapons: std::collections::HashMap<String, WeaponSet>,
}

/// Интерфейс поверх игры (меню, диалог) забрал ввод: мышь не захватывается, герой не слушает
/// клавиши. Ставит тот, кто открыл окно (например, menu.rs), и снимает при закрытии.
#[derive(Resource, Default)]
pub struct InputBlocked(pub bool);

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
    /// Насколько плечи и кисти модели выше/ниже, чем у героя v6, под которого подобраны позы (м):
    /// позы стойки, хватки и оружия за спиной сдвигаются на эти величины.
    pub lift_sh: f32,
    pub lift_hand: f32,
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

/// Автоприём на ПКМ для кадров самопроверки (VOXEL_AUTOSPECIAL): жмёт и держит.
#[derive(Resource)]
pub struct AutoSpecial {
    pub every: f32,
    pub t: f32,
    pub hold: f32,
    pub hold_time: f32,
}

/// Удар героя: момент попадания атаки или приёма.
#[derive(Message, Clone)]
pub struct Strike {
    /// Центр зоны поражения.
    pub center: Vec3,
    pub forward: Vec3,
    pub attack: Attack,
    pub crit_chance: f32,
    /// Гарантированный крит (ответ после парирования).
    pub crit: bool,
    /// 0 — без ограничений; иначе враг получает урон от ударов с этой меткой один раз.
    pub tag: u32,
    /// Удар о землю: ударная волна и пыль.
    pub ground_fx: bool,
}

/// Удар приёмом: круг радиуса `radius` вокруг центра.
fn sp_attack(sp: &Special, damage: f32, radius: f32, stun: f32, shake: f32) -> Attack {
    Attack {
        name: sp.name.clone(),
        windup: 0.0,
        swing: 0.0,
        recover: 0.0,
        hit_at: 0.0,
        damage,
        range: radius,
        arc_deg: 360.0,
        knockback: sp.knockback,
        lift: sp.lift,
        hitstop: sp.hitstop,
        shake,
        lunge: 0.0,
        hop: 0.0,
        slam_radius: radius,
        dirs: [[0.0; 3]; 3],
        twist: [0.0; 2],
        lean: [0.0; 2],
        left: false,
        stun,
    }
}

const SLAM_RISE: f32 = 0.16;
const SLAM_HIT: f32 = 0.24;
const SLAM_END: f32 = 0.62;

fn setup(
    mut commands: Commands,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    arena: Res<Terrain>,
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
                weapon: std::env::var("VOXEL_WEAPON")
                    .ok()
                    .and_then(|v| v.parse().ok())
                    .unwrap_or(tuning.start_weapon)
                    .min(tuning.weapons.len() - 1),
                mana: tuning.hero_mana,
                max_mana: tuning.hero_mana,
                sp_phase: 0,
                charge: 0.0,
                sp_tick: 0.0,
                sp_dir: Vec3::Z,
                tag: 1,
                riposte: false,
                armed: false,
                calm: 0.0,
                swap: 0.0,
                swimming: false,
                diving: false,
                sprint: false,
                // VOXEL_OUTFIT=<n> — комплект брони для кадров самопроверки
                outfit: std::env::var("VOXEL_OUTFIT")
                    .ok()
                    .and_then(|v| v.parse().ok())
                    .unwrap_or(tuning.start_outfit)
                    .min(tuning.outfits.len().saturating_sub(1)),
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
        asset.parts.iter().zip(&ents).filter(|(p, _)| p.name != "weapon").map(|(p, e)| (*e, p.cubes.clone())).collect(),
    ));
    let rig = Rig::from_parts(body, &asset, &ents);
    // меч из hero.json не нужен: оружие — отдельные меши из weapons.json
    if let Some(w) = rig.weapon {
        commands.entity(w).insert(Visibility::Hidden);
    }
    let wf: WeaponsFile = load_json("weapons.json");
    let reach_of = |v: &[i32]| v.chunks_exact(6).map(|c| (c[2] + 1) as f32).fold(0.0, f32::max) * wf.scale;
    let mut hw = HeroWeapons { r: Vec::new(), l: Vec::new() };
    for w in &tuning.weapons {
        let set = wf.weapons.get(&w.id).unwrap_or_else(|| panic!("weapons.json: нет оружия {}", w.id));
        let mut spawn = |vox: &[i32], hand: Entity| {
            commands
                .spawn((
                    Mesh3d(meshes.add(build_mesh(vox, Vec3::ZERO, wf.scale))),
                    MeshMaterial3d(mat.clone()),
                    Transform::IDENTITY,
                    Visibility::Hidden,
                    ChildOf(hand),
                ))
                .id()
        };
        hw.r.push((spawn(&set.r, rig.hand_r.expect("hand_r")), reach_of(&set.r)));
        hw.l.push(if set.l.is_empty() { None } else { Some((spawn(&set.l, rig.hand_l.expect("hand_l")), reach_of(&set.l))) });
    }
    commands.insert_resource(hw);
    // броня: координаты предметов — от сустава части, x = 0 — центр вокселя на оси симметрии
    let ef: EquipFile = load_json("equipment.json");
    let mut equip = Vec::new();
    for (id, it) in &ef.items {
        let parent = match it.attach.as_str() {
            "head" => rig.head,
            "hand_l" => rig.hand_l,
            "hand_r" => rig.hand_r,
            _ => Some(rig.torso),
        };
        let Some(parent) = parent else { continue };
        let e = commands
            .spawn((
                Mesh3d(meshes.add(build_mesh(&it.voxels, Vec3::new(0.5, 0.0, 0.0), ef.scale))),
                MeshMaterial3d(mat.clone()),
                Transform::IDENTITY,
                Visibility::Hidden,
                ChildOf(parent),
            ))
            .id();
        equip.push((id.clone(), e));
    }
    commands.insert_resource(HeroEquip(equip));
    commands.entity(player).insert(rig);

    let torso = asset.data.parts.iter().find(|p| p.name == "torso").unwrap();
    let sh = Vec3::from_array(asset.data.shoulder_r.unwrap_or([-6.5, 0.0, 12.0]));
    let shoulder = v2b((sh - Vec3::from_array(torso.pivot)) * asset.data.scale);
    let hand_rest = asset.parts.iter().find(|p| p.name == "hand_r").map(|p| p.rest.y).unwrap_or(0.35);
    commands.insert_resource(HeroInfo { shoulder, lift_sh: shoulder.y - 0.56, lift_hand: hand_rest - 0.35, mat });
    if std::env::var("VOXEL_AUTODODGE").is_ok() {
        commands.insert_resource(AutoDodge { every: 0.55, t: 2.0 });
    }
    if std::env::var("VOXEL_AUTOSPECIAL").is_ok() {
        commands.insert_resource(AutoSpecial { every: 2.4, t: 1.0, hold: 0.0, hold_time: 0.8 });
    }
    let cam_yaw = std::env::var("VOXEL_CAMYAW").ok().and_then(|v| v.parse().ok()).unwrap_or(0.0);
    let env = |k: &str| std::env::var(k).ok().and_then(|v| v.parse::<f32>().ok());
    commands.insert_resource(CamRig {
        yaw: cam_yaw,
        pitch: env("VOXEL_PITCH").unwrap_or(0.42),
        dist: env("VOXEL_DIST").unwrap_or(tuning.cam_distance),
        focus: start,
    });
    if let Ok(mut c) = window.single_mut() {
        c.grab_mode = CursorGrabMode::Locked;
        c.visible = false;
    }
}

fn spawn_point(arena: &Terrain) -> Vec3 {
    // VOXEL_START="x,z" — старт в другой точке мира (для кадров самопроверки)
    let (x, z) = std::env::var("VOXEL_START")
        .ok()
        .and_then(|v| v.split_once(',').and_then(|(a, b)| Some((a.trim().parse().ok()?, b.trim().parse().ok()?))))
        .unwrap_or((0.0, -3.0));
    Vec3::new(x, arena.ground(x, z), z)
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
    (mut trauma, mut slow, mut flash): (ResMut<Trauma>, ResMut<SlowMo>, ResMut<HurtFlash>),
    mut events: MessageWriter<GameEvent>,
    mut parried: MessageWriter<Parried>,
    gts: Query<&GlobalTransform>,
    mut vis: Query<&mut Visibility>,
    arena: Res<Terrain>,
) {
    let dt = time.delta_secs();
    let Ok((mut p, tr, rig)) = q.single_mut() else { return };
    let sp = p.weapon(&tuning).special.clone();
    let special = p.state == PState::Special;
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
        if p.state == PState::Dodge || (special && sp.kind == "pierce") || (m.jumpable && airborne) {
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
        let (mut amount, mut kb, mut lift) = (m.amount, m.knockback, m.lift);
        let mut blocked = false;
        // блок щитом: держит удары спереди; в первые мгновения блока — парирование
        let front = flat_forward(p.yaw);
        if p.state == PState::Special && sp.kind == "block" && (-m.dir).dot(front) > 0.3 {
            let at = tr.translation + Vec3::Y * 1.0 + front * 0.5;
            if p.t <= sp.parry {
                if let Some(src) = m.source {
                    parried.write(Parried { target: src, stun: sp.stun });
                }
                p.riposte = true;
                p.invuln = 0.2;
                world_label(&mut commands, &fx, tr.translation + Vec3::Y * 2.1, "Парирование!", Color::srgb(1.0, 0.85, 0.3));
                sparks(&mut commands, &fx, at, front, 26, true);
                slow.time = 0.2;
                slow.speed = 0.25;
                trauma.0 = (trauma.0 + 0.35).min(1.0);
                events.write(GameEvent::Evaded { pos: tr.translation });
                continue;
            }
            if p.mana >= sp.cost {
                p.mana -= sp.cost;
                amount *= 1.0 - sp.block;
                kb *= 0.35;
                lift = 0.0;
                blocked = true;
                sparks(&mut commands, &fx, at, front, 12, false);
            } else {
                p.state = PState::Normal;
                world_label(&mut commands, &fx, tr.translation + Vec3::Y * 2.1, "Блок пробит", Color::srgb(0.6, 0.7, 1.0));
            }
        }
        p.hp -= amount;
        p.vel += m.dir * kb + Vec3::Y * lift;
        if lift > 0.0 {
            p.on_ground = false;
        }
        p.since_hurt = 0.0;
        if blocked {
            p.invuln = tuning.hurt_iframes * 0.5;
            p.hurt = 0.08;
            trauma.0 = (trauma.0 + 0.25).min(1.0);
        } else {
            p.invuln = tuning.hurt_iframes;
            p.hurt = 0.3;
            p.state = PState::Normal; // удар прерывает атаку героя
            p.queued = false;
            trauma.0 = (trauma.0 + 0.5).min(1.0);
            flash.0 = 1.0;
        }
        hurt_number(&mut commands, &fx, tr.translation + Vec3::Y * 2.0, amount.round() as i32);
        events.write(GameEvent::HeroHurt { amount, pos: tr.translation });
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
    blocked: Res<InputBlocked>,
) {
    if std::env::var("VOXEL_CAPTURE").is_ok() || blocked.0 {
        return; // кадры самопроверки не должна сбивать живая мышь; меню забрало ввод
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
    arena: Res<Terrain>,
    cam: Res<CamRig>,
    mut strikes: MessageWriter<Strike>,
    mut q: Query<(&mut Player, &mut Transform)>,
    window: Query<&CursorOptions, With<PrimaryWindow>>,
    (mut auto, mut auto_dodge, mut auto_sp): (
        Option<ResMut<AutoAttack>>,
        Option<ResMut<AutoDodge>>,
        Option<ResMut<AutoSpecial>>,
    ),
    mut events: MessageWriter<GameEvent>,
    fx: Res<FxAssets>,
    rigs: Query<&Rig, With<Player>>,
    mut vis: Query<&mut Visibility>,
    blocked: Res<InputBlocked>,
) {
    let dt = time.delta_secs();
    if dt <= 0.0 {
        return;
    }
    let captured = window.single().map(|c| !c.visible).unwrap_or(true) && !blocked.0;
    let Ok((mut p, mut tr)) = q.single_mut() else { return };
    if p.dead > 0.0 {
        // мёртв: ждём возрождения в центре арены
        p.dead -= dt;
        p.vel = Vec3::ZERO;
        if p.dead <= 0.0 {
            p.dead = 0.0;
            p.hp = p.max_hp;
            p.mana = p.max_mana;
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
    // VOXEL_AUTORUN=1 — для кадров самопроверки герой бежит вперёд от камеры
    if std::env::var("VOXEL_AUTORUN").is_ok() {
        input = fwd;
    }
    let input = input.normalize_or_zero();
    p.dodge_cd -= dt;
    p.since_attack += dt;

    // смена оружия 1…4 (в арене — чтобы сравнивать; в игре оружие задаст класс)
    const KEYS: [KeyCode; 4] = [KeyCode::Digit1, KeyCode::Digit2, KeyCode::Digit3, KeyCode::Digit4];
    if p.state == PState::Normal {
        for (i, k) in KEYS.iter().enumerate() {
            if i < tuning.weapons.len() && i != p.weapon && keys.just_pressed(*k) {
                p.weapon = i;
                p.combo = 0;
                p.since_attack = 9.0;
                p.riposte = false;
                world_label(&mut commands, &fx, tr.translation + Vec3::Y * 2.2, &tuning.weapons[i].name,
                    Color::srgb(1.0, 0.9, 0.65));
            }
        }
    }
    // оружие за спиной (как в Cube World): X — достать/убрать, удар и приём достают сразу,
    // без боя герой сам убирает оружие через sheathe_after секунд
    p.calm = if p.state == PState::Normal { p.calm + dt } else { 0.0 };
    if p.swap > 0.0 {
        let before = p.swap;
        p.swap += dt;
        if before < SWAP_TIME * 0.5 && p.swap >= SWAP_TIME * 0.5 {
            p.armed = !p.armed;
        }
        if p.swap >= SWAP_TIME {
            p.swap = 0.0;
        }
    }
    // B — следующий комплект брони (пока нет инвентаря)
    if captured && keys.just_pressed(KeyCode::KeyB) && !tuning.outfits.is_empty() {
        p.outfit = (p.outfit + 1) % tuning.outfits.len();
        world_label(&mut commands, &fx, tr.translation + Vec3::Y * 2.4, &tuning.outfits[p.outfit].name,
            Color::srgb(0.8, 0.9, 1.0));
    }
    let toggle = captured && keys.just_pressed(KeyCode::KeyX);
    let auto_sheathe = p.armed && p.calm > tuning.sheathe_after && auto.is_none() && auto_sp.is_none();
    if (toggle || auto_sheathe) && p.swap == 0.0 && p.state == PState::Normal {
        p.swap = 1e-4;
        p.calm = 0.0;
    }

    let w = p.weapon(&tuning).clone();
    let sp = &w.special;
    if p.state != PState::Special {
        p.mana = (p.mana + tuning.mana_regen * dt).min(p.max_mana);
    }

    let mut dodge = (keys.just_pressed(KeyCode::AltLeft) || keys.just_pressed(KeyCode::AltRight)) && !p.swimming;
    // Shift — бег (в воде и в бою — нет)
    p.sprint = captured && keys.pressed(KeyCode::ShiftLeft) && !p.swimming && input != Vec3::ZERO;
    if std::env::var("VOXEL_AUTOSPRINT").is_ok() {
        p.sprint = input != Vec3::ZERO;
    }
    p.diving = p.swimming && captured && keys.pressed(KeyCode::KeyC);
    if let Some(a) = auto_dodge.as_mut() {
        a.t -= dt;
        if a.t <= 0.0 {
            a.t = a.every;
            dodge = true;
        }
    }
    // кувырок отменяет удар и приём (кроме рывка) — для отзывчивости
    let dashing = p.state == PState::Special && sp.kind == "pierce";
    if dodge && p.dodge_cd <= 0.0 && p.state != PState::Dodge && !dashing {
        let dir = if input != Vec3::ZERO { input } else { flat_forward(p.yaw) };
        p.state = PState::Dodge;
        p.t = 0.0;
        p.dodge_dir = dir;
        p.yaw = dir.x.atan2(dir.z);
        p.dodge_cd = tuning.dodge_cooldown + tuning.dodge_time;
        p.queued = false;
        events.write(GameEvent::Dodge { pos: tr.translation });
    }

    let mut click = captured && mouse.just_pressed(MouseButton::Left) && !p.swimming;
    if let Some(a) = auto.as_mut() {
        a.t -= dt;
        if a.t <= 0.0 {
            a.t = a.every;
            click = true;
        }
    }
    let mut rmb_down = captured && mouse.just_pressed(MouseButton::Right) && !p.swimming;
    let mut rmb_held = captured && mouse.pressed(MouseButton::Right);
    if let Some(a) = auto_sp.as_mut() {
        a.t -= dt;
        if a.t <= 0.0 {
            a.t = a.every;
            a.hold = a.hold_time;
            rmb_down = true;
        }
        if a.hold > 0.0 {
            a.hold -= dt;
            rmb_held = true;
        }
    }

    // особый приём: из стойки или после попадания удара (отмена восстановления)
    let can_special = match p.state {
        PState::Normal => true,
        PState::Attack => p.hit_done,
        _ => false,
    };
    if rmb_down && can_special {
        if p.mana >= sp.cost {
            if sp.kind != "block" {
                p.mana -= sp.cost; // блок платит за каждый принятый удар
            }
            draw_now(&mut p);
            p.state = PState::Special;
            p.t = 0.0;
            p.sp_phase = 0;
            p.charge = 0.0;
            p.hit_done = false;
            p.queued = false;
            p.sp_tick = sp.tick * 0.4;
            p.yaw = cam.yaw;
            p.tag = p.tag.wrapping_add(1).max(1);
            p.sp_dir = if sp.kind == "pierce" && input != Vec3::ZERO { input } else { fwd };
            if sp.kind == "pierce" {
                p.yaw = p.sp_dir.x.atan2(p.sp_dir.z);
                events.write(GameEvent::Dodge { pos: tr.translation });
            }
        } else {
            world_label(&mut commands, &fx, tr.translation + Vec3::Y * 2.2, "Мало маны", Color::srgb(0.45, 0.65, 1.0));
        }
    }

    match p.state {
        PState::Normal => {
            if click {
                let next = if p.since_attack < tuning.combo_window && p.combo + 1 < w.attacks.len() {
                    p.combo + 1
                } else {
                    0
                };
                start_attack(&mut p, next, &w.attacks[next], cam.yaw);
                events.write(GameEvent::Swing { attack: next, pos: tr.translation });
            } else {
                let speed = if p.swimming {
                    tuning.swim_speed
                } else if p.sprint {
                    tuning.sprint_speed
                } else {
                    tuning.move_speed
                };
                let target = input * speed;
                let cur = Vec3::new(p.vel.x, 0.0, p.vel.z);
                let k = (tuning.accel * dt / tuning.move_speed.max(0.1)).min(1.0);
                let nv = cur.lerp(target, k);
                p.vel.x = nv.x;
                p.vel.z = nv.z;
                if input != Vec3::ZERO {
                    let want = input.x.atan2(input.z);
                    p.yaw = angle_lerp(p.yaw, want, (14.0 * dt).min(1.0));
                }
                if keys.just_pressed(KeyCode::Space) && (p.on_ground || p.swimming) {
                    p.vel.y = tuning.jump_vel * if p.swimming { 0.75 } else { 1.0 };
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
            let a = w.attacks[p.combo.min(w.attacks.len() - 1)].clone();
            p.t += dt;
            let fwd_p = flat_forward(p.yaw);
            let swing_t = p.t - a.windup;
            // выпад вперёд во время удара, иначе гасим скорость
            let lunge = if (0.0..a.swing).contains(&swing_t) { a.lunge } else { 0.0 };
            steer(&mut p, fwd_p * lunge, 25.0 * dt);
            if a.hop > 0.0 && (0.0..dt * 1.5).contains(&swing_t) {
                p.vel.y = -16.0; // со всего маху вниз
            }
            if !p.hit_done && swing_t >= a.swing * a.hit_at {
                p.hit_done = true;
                let slam = a.slam_radius > 0.0;
                let center = if slam { tr.translation + fwd_p * 1.2 } else { tr.translation };
                strikes.write(Strike {
                    center,
                    forward: fwd_p,
                    attack: a.clone(),
                    crit_chance: w.crit_chance,
                    crit: p.riposte,
                    tag: 0,
                    ground_fx: slam,
                });
                p.riposte = false;
            }
            let can_chain = p.combo + 1 < w.attacks.len();
            if p.queued && can_chain && swing_t >= a.swing * 0.9 {
                let next = p.combo + 1;
                start_attack(&mut p, next, &w.attacks[next], cam.yaw);
                events.write(GameEvent::Swing { attack: next, pos: tr.translation });
            } else if p.t >= a.total() {
                p.state = PState::Normal;
                p.since_attack = 0.0;
                p.queued = false;
            }
        }
        PState::Special => {
            p.t += dt;
            let fwd_p = flat_forward(p.yaw);
            match sp.kind.as_str() {
                // булава: держи ПКМ — заряд (стоишь), отпусти — прыжок и удар о землю волной
                "charge_slam" => {
                    steer(&mut p, Vec3::ZERO, 12.0 * dt);
                    if p.sp_phase == 0 {
                        p.charge = (p.t / sp.time.max(0.01)).min(1.0);
                        if !rmb_held || p.t >= sp.time {
                            p.sp_phase = 1;
                            p.t = 0.0;
                            p.vel.y = 4.5;
                            p.on_ground = false;
                            events.write(GameEvent::Swing { attack: 2, pos: tr.translation });
                        }
                    } else {
                        if p.t >= SLAM_RISE && p.t - dt < SLAM_RISE {
                            p.vel.y = -16.0;
                        }
                        if !p.hit_done && p.t >= SLAM_HIT {
                            p.hit_done = true;
                            let c = p.charge;
                            let atk = sp_attack(
                                sp,
                                sp.damage + (sp.damage_max - sp.damage) * c,
                                sp.radius + (sp.radius_max - sp.radius) * c,
                                sp.stun * (0.5 + 0.5 * c),
                                sp.shake * (0.6 + 0.4 * c),
                            );
                            strikes.write(Strike {
                                center: tr.translation + fwd_p * 1.0,
                                forward: fwd_p,
                                attack: atk,
                                crit_chance: w.crit_chance,
                                crit: std::mem::take(&mut p.riposte),
                                tag: 0,
                                ground_fx: true,
                            });
                        }
                        if p.t >= SLAM_END {
                            p.state = PState::Normal;
                            p.since_attack = 9.0;
                        }
                    }
                }
                // двуручный меч: вихрь — крутишься и медленно идёшь, удары по кругу
                "whirl" => {
                    steer(&mut p, input * sp.speed, 10.0 * dt);
                    p.sp_tick -= dt;
                    if p.sp_tick <= 0.0 {
                        p.sp_tick += sp.tick;
                        strikes.write(Strike {
                            center: tr.translation,
                            forward: fwd_p,
                            attack: sp_attack(sp, sp.damage, sp.radius, 0.0, sp.shake),
                            crit_chance: w.crit_chance,
                            crit: std::mem::take(&mut p.riposte),
                            tag: 0,
                            ground_fx: false,
                        });
                        events.write(GameEvent::Swing { attack: 0, pos: tr.translation });
                    }
                    if p.t >= sp.time {
                        p.state = PState::Normal;
                        p.since_attack = 9.0;
                        p.vel.x *= 0.4;
                        p.vel.z *= 0.4;
                    }
                }
                // два меча: рывок сквозь врагов, неуязвим, каждый задет один раз
                "pierce" => {
                    let v = p.sp_dir * sp.speed;
                    p.vel.x = v.x;
                    p.vel.z = v.z;
                    strikes.write(Strike {
                        center: tr.translation + p.sp_dir * 0.4,
                        forward: p.sp_dir,
                        attack: sp_attack(sp, sp.damage, sp.radius, 0.0, sp.shake),
                        crit_chance: w.crit_chance,
                        crit: p.riposte,
                        tag: p.tag,
                        ground_fx: false,
                    });
                    if p.t >= sp.time {
                        p.state = PState::Normal;
                        p.riposte = false;
                        p.since_attack = 9.0;
                        p.vel.x *= 0.25;
                        p.vel.z *= 0.25;
                    }
                }
                // меч и щит: держи ПКМ — блок спереди, медленный шаг; см. take_damage
                _ => {
                    steer(&mut p, input * sp.speed, 12.0 * dt);
                    p.yaw = angle_lerp(p.yaw, cam.yaw, (16.0 * dt).min(1.0));
                    if !rmb_held {
                        p.state = PState::Normal;
                    }
                }
            }
        }
    }

    // плавание: глубже swim_depth герой держится у поверхности (вода по грудь), оружие — за спину
    let water = arena.water_level();
    let depth = water - arena.ground_smooth(tr.translation.x, tr.translation.z, 0.15);
    let was_swimming = p.swimming;
    p.swimming = depth > tuning.swim_depth && p.dead <= 0.0;
    if p.swimming {
        if !was_swimming {
            events.write(GameEvent::Land { pos: tr.translation });
            p.armed = false;
            p.swap = 0.0;
            if p.state == PState::Attack || p.state == PState::Special {
                p.state = PState::Normal;
            }
        }
        let float_y = water - 0.85 + 0.03 * (p.idle_t * 2.2).sin();
        let bottom = arena.ground(tr.translation.x, tr.translation.z) + 0.15;
        if p.diving {
            // ныряет: уходит вниз до дна
            p.vel.y = if tr.translation.y > bottom { -tuning.dive_speed } else { 0.0 };
        } else if p.vel.y <= 0.0 || tr.translation.y < float_y {
            // всплывает плавно из глубины, у поверхности держится
            let k = if tr.translation.y < float_y - 0.3 { 2.5 } else { 6.0 };
            p.vel.y = ((float_y - tr.translation.y) * k).min(3.0);
        }
    }

    // физика: гравитация, земля, препятствия
    if !p.swimming || (!p.diving && tr.translation.y > water - 0.6) {
        p.vel.y -= tuning.gravity * dt;
    }
    let old = tr.translation;
    let mut np = old + p.vel * dt;
    arena.resolve(&mut np, 0.35);
    let g_new = arena.ground_smooth(np.x, np.z, 0.15);
    // из воды на берег можно выбраться: ступень до метра
    let step = if p.swimming { 1.1 } else { 0.55 };
    if g_new - old.y > step {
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

    // брызги на воде, пока плывёт
    if p.swimming && np.y > water - 1.0 {
        let moving = Vec2::new(p.vel.x, p.vel.z).length() > 0.5;
        let n = if moving { 2 } else { usize::from(fastrand::f32() < 0.15) };
        if fastrand::f32() < 0.5 {
            let fwd = flat_forward(p.yaw);
            for _ in 0..n {
                let side = Vec3::new(fastrand::f32() - 0.5, 0.0, fastrand::f32() - 0.5) * 0.6;
                let at = Vec3::new(np.x, water + 0.02, np.z) + fwd * 0.35 + side;
                let v = Vec3::new(side.x * 2.0, 1.2 + fastrand::f32() * 1.4, side.z * 2.0) - fwd * 0.6;
                spawn_cube(&mut commands, &fx, fx.splash.clone(), at, v, 0.06 + fastrand::f32() * 0.04, 0.45, false);
            }
        }
    }

    let hspeed = Vec2::new(p.vel.x, p.vel.z).length();
    p.speed01 = (hspeed / tuning.move_speed).min(1.5);
    p.phase += hspeed * dt * 1.8; // шаг под длинные ноги v6
    p.idle_t += dt;
}

/// Плавно ведёт горизонтальную скорость к цели.
fn steer(p: &mut Player, target: Vec3, k: f32) {
    let cur = Vec3::new(p.vel.x, 0.0, p.vel.z);
    let nv = cur.lerp(Vec3::new(target.x, 0.0, target.z), k.min(1.0));
    p.vel.x = nv.x;
    p.vel.z = nv.z;
}

fn start_attack(p: &mut Player, i: usize, a: &Attack, cam_yaw: f32) {
    draw_now(p);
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

/// Показывает оружие, выбранное у героя, и прячет остальное; держит его в руках или за спиной.
fn weapon_visuals(
    mut commands: Commands,
    tuning: Res<Tuning>,
    hero: Res<HeroInfo>,
    q: Query<(&Player, &Rig)>,
    hw: Res<HeroWeapons>,
    mut vis: Query<&mut Visibility>,
    mut last: Local<Option<(usize, bool)>>,
) {
    let Ok((p, rig)) = q.single() else { return };
    if *last == Some((p.weapon, p.armed)) {
        return;
    }
    *last = Some((p.weapon, p.armed));
    let w = p.weapon(&tuning);
    let place = |commands: &mut Commands, e: Entity, hand: Option<Entity>, back: &[f32]| {
        if p.armed || back.len() < 7 {
            if let Some(h) = hand {
                commands.entity(e).insert((ChildOf(h), Transform::IDENTITY));
            }
        } else {
            let mut tf = back_transform(back);
            tf.translation.y += hero.lift_sh;
            commands.entity(e).insert((ChildOf(rig.torso), tf));
        }
    };
    for (i, &(e, _)) in hw.r.iter().enumerate() {
        if let Ok(mut v) = vis.get_mut(e) {
            *v = if i == p.weapon { Visibility::Inherited } else { Visibility::Hidden };
        }
        if i == p.weapon {
            place(&mut commands, e, rig.hand_r, &w.back_r);
        }
    }
    for (i, l) in hw.l.iter().enumerate() {
        let Some((e, _)) = *l else { continue };
        if let Ok(mut v) = vis.get_mut(e) {
            *v = if i == p.weapon { Visibility::Inherited } else { Visibility::Hidden };
        }
        if i == p.weapon {
            place(&mut commands, e, rig.hand_l, &w.back_l);
        }
    }
}

/// Показывает предметы брони из текущего комплекта.
fn equip_visuals(
    tuning: Res<Tuning>,
    q: Query<&Player>,
    equip: Res<HeroEquip>,
    mut vis: Query<&mut Visibility>,
    mut last: Local<Option<usize>>,
) {
    let Ok(p) = q.single() else { return };
    if *last == Some(p.outfit) {
        return;
    }
    *last = Some(p.outfit);
    let on = tuning.outfits.get(p.outfit).map(|o| o.items.as_slice()).unwrap_or(&[]);
    for (id, e) in &equip.0 {
        if let Ok(mut v) = vis.get_mut(*e) {
            *v = if on.contains(id) { Visibility::Inherited } else { Visibility::Hidden };
        }
    }
}

/// Положение оружия за спиной (в осях торса) из tuning: рукоять, направление клинка, поворот.
fn back_transform(b: &[f32]) -> Transform {
    let dir = Vec3::new(b[3], b[4], b[5]).normalize_or(Vec3::Y);
    Transform::from_xyz(b[0], b[1], b[2])
        .with_rotation(Quat::from_rotation_arc(Vec3::Y, dir) * Quat::from_rotation_y(b[6].to_radians()))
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

/// Отражение по x (левая рука повторяет траектории правой зеркально).
fn mir(v: Vec3, left: bool) -> Vec3 {
    if left { Vec3::new(-v.x, v.y, v.z) } else { v }
}

/// Двуручная хватка (как в Veloren/Cube World): опора — перед грудью у центра тела, а не у плеча;
/// в стойке оружие направлено вверх-вперёд, правая кисть у гарды, левая ниже на рукояти.
const TWO_PIVOT: Vec3 = Vec3::new(-0.04, 0.38, 0.08);
const GUARD_POS: Vec3 = Vec3::new(-0.06, 0.26, 0.3);
const GUARD_DIR: Vec3 = Vec3::new(0.18, 0.85, 0.5);
const GRIP_SPAN: f32 = 0.17;
/// Стойка с двумя мечами (как в Veloren/Cube World): обе кисти перед грудью, клинки смотрят
/// вперёд-вверх и чуть врозь; левая — зеркально и чуть ниже.
const DUAL_POS: Vec3 = Vec3::new(-0.4, 0.36, 0.22);
const DUAL_DIR: Vec3 = Vec3::new(-0.22, 0.75, 0.62);

fn dual_guard(left: bool, lift: Vec3) -> (Vec3, Quat) {
    let pos = lift + if left { mir(DUAL_POS, true) - Vec3::new(0.0, 0.04, 0.03) } else { DUAL_POS };
    let dir = if left { mir(Vec3::new(-0.22, 0.62, 0.75), true) } else { DUAL_DIR };
    (pos, blade_rot(dir.normalize()))
}

/// Куда тянется правая кисть, доставая оружие из-за спины (над правым плечом).
const REACH_BACK: Vec3 = Vec3::new(-0.2, 0.74, -0.1);

fn guard_rot() -> Quat {
    blade_rot(GUARD_DIR.normalize())
}

/// Поза ударной кисти в атаке: (положение у торса, поворот, скрутка корпуса, наклон).
fn attack_pose(a: &Attack, t: f32, sh: Vec3, rest: Vec3, rest_rot: Quat, arm: f32) -> (Vec3, Quat, f32, f32) {
    let d = a.dirs.map(|v| mir(Vec3::from_array(v), a.left).normalize());
    let at = |dir: Vec3| sh + dir * arm;
    let sgn = if a.left { -1.0 } else { 1.0 };
    let (tw0, tw1) = (a.twist[0] * sgn, a.twist[1] * sgn);
    if t < a.windup {
        let u = ease_out(t / a.windup);
        (rest.lerp(at(d[0]), u), rest_rot.slerp(blade_rot(d[0]), u), tw0 * u, a.lean[0] * u)
    } else if t < a.windup + a.swing {
        let u = ease_out((t - a.windup) / a.swing);
        let dir = path(&d, u);
        (at(dir), blade_rot(dir), tw0 + (tw1 - tw0) * u, a.lean[0] + (a.lean[1] - a.lean[0]) * u)
    } else {
        let u = smooth((t - a.windup - a.swing) / a.recover);
        (at(d[2]).lerp(rest, u), blade_rot(d[2]).slerp(rest_rot, u), tw1 * (1.0 - u), a.lean[1] * (1.0 - u))
    }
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
    let w = p.weapon(&tuning);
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
    let rest_of = |parts: &Query<(&Part, &mut Transform)>, e: Option<Entity>| {
        e.and_then(|e| parts.get(e).ok()).map(|(pt, _)| pt.rest).unwrap_or(Vec3::ZERO)
    };
    // позы подобраны под героя v6 — сдвигаем их под плечи и кисти текущей модели
    let lift_h = Vec3::Y * hero.lift_hand;
    let guard_pos = GUARD_POS + lift_h;
    let two_pivot = TWO_PIVOT + Vec3::Y * hero.lift_sh;
    let reach_back = REACH_BACK + Vec3::Y * hero.lift_sh;
    let rest_r = rest_of(&parts, rig.hand_r);
    let rest_l = rest_of(&parts, rig.hand_l);
    let s = p.speed01;
    let sw = p.phase.sin();
    let cw = p.phase.cos();
    let breathe = (p.idle_t * 2.4).sin() * 0.012;
    let a = *air;

    // бег (как в Cube World/Veloren): тело наклонено вперёд и покачивается, плечи скручиваются
    // навстречу бёдрам, нога, идущая вперёд, подтягивается вверх, кисти машут навстречу ногам
    // и поднимаются, уходя вперёд; голова смотрит прямо
    let run = s * (1.0 - a);
    let mut body_off = Vec3::Y * ((sw.abs() * 0.06 - 0.025) * run + breathe);
    let mut body_rot = Quat::from_rotation_x(0.1 * run) * Quat::from_rotation_z(0.035 * sw * run);
    let mut torso_rot = Quat::from_rotation_y(0.12 * sw * run) * Quat::from_rotation_x(0.08 * s);
    let mut leg = 0.8 * sw * run;
    let mut leg_l = Quat::from_rotation_x(-leg - 0.55 * a);
    let mut leg_r = Quat::from_rotation_x(leg + 0.3 * a);
    let mut hand_l_off = Vec3::new(0.0, breathe + 0.07 * run * (-sw).max(0.0), -0.2 * sw * run);
    let mut hand_r_off = Vec3::new(0.0, breathe + 0.07 * run * sw.max(0.0), 0.2 * sw * run);
    let mut hand_r_rot = if p.armed { Quat::from_rotation_x(0.25 * s) } else { Quat::from_rotation_x(-0.5 * sw * run) };
    let mut hand_l_rot = if p.armed { Quat::IDENTITY } else { Quat::from_rotation_x(0.5 * sw * run) };
    let mut hand_r_abs: Option<Vec3> = None;
    let mut hand_l_abs: Option<Vec3> = None;
    let mut head_rot = Quat::from_rotation_y(-0.1 * sw * run) * Quat::from_rotation_x(-0.1 * s);
    let mut head_off = Vec3::ZERO;
    let mut torso_off = Vec3::ZERO;
    let mut leg_off = Vec3::ZERO;
    let (mut lift_l, mut lift_r) = (Vec3::Y * 0.06 * run * cw.max(0.0), Vec3::Y * 0.06 * run * (-cw).max(0.0));
    if w.grip == "shield" && p.armed {
        hand_l_off += Vec3::new(-0.04, 0.05, 0.12); // щит чуть впереди, наготове
    }
    // за спиной двуручное не держат: кисти свободны
    let two = w.grip == "two" && p.armed;
    // у двуручного «покой» кисти — стойка перед грудью
    let (rest_main, rest_main_rot) = if two { (guard_pos, guard_rot()) } else { (rest_r, Quat::IDENTITY) };
    if two {
        let bob = Vec3::new(0.0, 0.025 * sw.abs() * s + breathe, -0.04 * s);
        hand_r_abs = Some(guard_pos + bob);
        hand_r_rot = Quat::from_rotation_x(0.2 * s) * guard_rot();
    }
    // два меча в руках: обе кисти в стойке, при беге лишь покачиваются, а не машут
    let dual = w.grip == "dual" && p.armed;
    if dual {
        let bob = Vec3::new(0.0, 0.025 * sw.abs() * s + breathe, -0.03 * s);
        let (pr, rr) = dual_guard(false, lift_h);
        let (pl, rl) = dual_guard(true, lift_h);
        hand_r_abs = Some(pr + bob);
        hand_r_rot = Quat::from_rotation_x(0.15 * s) * rr;
        hand_l_abs = Some(pl + bob);
        hand_l_rot = Quat::from_rotation_x(0.15 * s) * rl;
    }
    if p.state != PState::Normal {
        lift_l = Vec3::ZERO;
        lift_r = Vec3::ZERO;
        head_rot = Quat::IDENTITY;
    }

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
                let c = Vec3::new(0.0, 0.56 + hero.lift_sh * 0.6, 0.05); // центр сжатого кома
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
                if two {
                    // двуручное прижато к груди, клинок вдоль спины кома
                    hand_r_abs = Some(guard_pos.lerp(Vec3::new(-0.04, 0.0, 0.22), tuck));
                    hand_r_rot = guard_rot().slerp(Quat::from_rotation_x(-0.6), tuck);
                }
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
                if two {
                    hand_r_abs = Some(guard_pos + Vec3::new(0.0, -0.04, -0.1) * crouch);
                    hand_r_rot = Quat::from_rotation_x(-0.7 * crouch) * guard_rot();
                }
            }
        }
        PState::Attack => {
            if let Some(atk) = w.attacks.get(p.combo) {
                let left = atk.left;
                let sh = if two { two_pivot } else { mir(hero.shoulder, left) };
                let (rest, rest_rot) = if dual {
                    dual_guard(left, lift_h)
                } else if left {
                    (rest_l, Quat::IDENTITY)
                } else {
                    (rest_main, rest_main_rot)
                };
                let (pos, rot, tw, ln) = attack_pose(atk, p.t, sh, rest, rest_rot, w.arm_len);
                // щит в толчке смотрит лицом вперёд, не поворачивается «клинком»
                let rot = if left && w.grip == "shield" { Quat::IDENTITY } else { rot };
                if left {
                    hand_l_abs = Some(pos);
                    hand_l_rot = rot;
                    if dual {
                        // вторая кисть остаётся в стойке, а не уходит назад
                        let (gp, gr) = dual_guard(false, lift_h);
                        hand_r_abs = Some(gp);
                        hand_r_rot = gr;
                    } else {
                        hand_r_abs = None;
                        hand_r_off = Vec3::new(0.06 * tw.abs().min(1.0), 0.04, -0.14);
                        hand_r_rot = Quat::IDENTITY;
                    }
                } else {
                    hand_r_abs = Some(pos);
                    hand_r_rot = rot;
                    if dual {
                        let (gp, gr) = dual_guard(true, lift_h);
                        hand_l_abs = Some(gp);
                        hand_l_rot = gr;
                    } else {
                        hand_l_off = if w.grip == "shield" {
                            Vec3::new(-0.08, 0.06, 0.14)
                        } else {
                            Vec3::new(-0.06 * tw.signum() * tw.abs().min(1.0), 0.04, -0.14)
                        };
                    }
                }
                torso_rot = Quat::from_rotation_y(tw) * Quat::from_rotation_x(ln);
                head_rot = Quat::from_rotation_y(-tw * 0.6);
                leg = 0.4;
                leg_l = Quat::from_rotation_x(-leg);
                leg_r = Quat::from_rotation_x(leg * 0.8);
                body_off = Vec3::Y * breathe - Vec3::Y * 0.03;
            }
        }
        PState::Special => {
            let sp = &w.special;
            let sh = if two { two_pivot } else { hero.shoulder };
            let at = |dir: Vec3| sh + dir.normalize() * w.arm_len;
            match sp.kind.as_str() {
                "charge_slam" => {
                    let up = Vec3::new(-0.15, 1.0, -0.55).normalize();
                    let down = Vec3::new(-0.05, -0.7, 0.85).normalize();
                    let (pos, rot, ln) = if p.sp_phase == 0 {
                        // заряд: булава над головой обеими руками, присед, дрожь растёт с зарядом
                        let u = ease_out((p.t / 0.25).min(1.0));
                        let tremble = Vec3::X * p.charge * 0.02 * (p.t * 55.0).sin();
                        body_off = Vec3::Y * (-0.1 * p.charge * u);
                        (rest_main.lerp(at(up), u) + tremble, rest_main_rot.slerp(blade_rot(up), u), -0.35 * u)
                    } else if p.t < SLAM_RISE {
                        (at(up), blade_rot(up), -0.45)
                    } else if p.t < SLAM_HIT {
                        let u = ease_out((p.t - SLAM_RISE) / (SLAM_HIT - SLAM_RISE));
                        let dir = slerp_dir(up, down, u);
                        (at(dir), blade_rot(dir), -0.45 + 1.05 * u)
                    } else {
                        let u = smooth((p.t - SLAM_HIT) / (SLAM_END - SLAM_HIT));
                        (at(down).lerp(rest_main, u), blade_rot(down).slerp(rest_main_rot, u), 0.6 * (1.0 - u))
                    };
                    hand_r_abs = Some(pos);
                    hand_r_rot = rot;
                    torso_rot = Quat::from_rotation_x(ln);
                    head_rot = Quat::from_rotation_x(-ln * 0.4);
                    leg_l = Quat::from_rotation_x(-0.45);
                    leg_r = Quat::from_rotation_x(0.35);
                }
                "whirl" => {
                    // вихрь: всё тело вращается, клинок вытянут вбок горизонтально
                    let spin = p.t * std::f32::consts::TAU * 2.4;
                    body_rot = Quat::from_rotation_y(-spin);
                    let side = Vec3::new(-1.0, 0.05, 0.3);
                    hand_r_abs = Some(at(side));
                    hand_r_rot = blade_rot(side.normalize());
                    torso_rot = Quat::from_rotation_x(0.15) * Quat::from_rotation_y(0.3);
                    leg_l = Quat::from_rotation_x(-0.35);
                    leg_r = Quat::from_rotation_x(0.35);
                    body_off = Vec3::Y * (-0.05);
                }
                "pierce" => {
                    // рывок-выпад: корпус вперёд, клинки направлены по ходу
                    let fr = Vec3::new(-0.2, 0.0, 1.0).normalize();
                    hand_r_abs = Some(sh + fr * w.arm_len);
                    hand_r_rot = blade_rot(fr);
                    let fl = mir(fr, true);
                    hand_l_abs = Some(mir(sh, true) + fl * w.arm_len);
                    hand_l_rot = blade_rot(fl);
                    body_rot = Quat::from_rotation_x(0.22);
                    torso_rot = Quat::from_rotation_x(0.1);
                    body_off = Vec3::Y * (-0.06);
                    head_rot = Quat::from_rotation_x(-0.35);
                    leg_l = Quat::from_rotation_x(-0.9);
                    leg_r = Quat::from_rotation_x(0.7);
                }
                _ => {
                    // блок: щит перед грудью, меч отведён назад, низкая стойка
                    let u = ease_out((p.t / 0.08).min(1.0));
                    hand_l_abs = Some((rest_l + hand_l_off).lerp(Vec3::new(0.1, 0.36, 0.3), u));
                    hand_r_off = Vec3::new(0.02, 0.1, -0.12) * u;
                    hand_r_rot = Quat::from_rotation_x(-0.5 * u);
                    torso_rot = Quat::from_rotation_x(0.12 * u) * Quat::from_rotation_y(-0.2 * u);
                    body_off = Vec3::Y * (-0.06 * u + breathe);
                    leg_l = Quat::from_rotation_x(-0.35 * u + -0.4 * sw * s);
                    leg_r = Quat::from_rotation_x(0.3 * u + 0.4 * sw * s);
                }
            }
        }
        PState::Normal => {}
    }

    // плавание: на ходу тело почти горизонтально (брасс) — руки гребут вперёд-в стороны,
    // ноги работают; на месте держится вертикально и подгребает
    if p.swimming && p.state == PState::Normal {
        let mv = s.min(1.0);
        let ph = p.idle_t * if mv > 0.2 { 5.5 } else { 3.0 };
        let stroke = ph.sin();
        body_rot = Quat::from_rotation_x(0.15 + 0.95 * mv + if p.diving { 0.5 } else { 0.0 });
        body_off = Vec3::new(0.0, 0.42 * mv + 0.02 * stroke, -0.55 * mv);
        torso_rot = Quat::IDENTITY;
        head_rot = Quat::from_rotation_x(-0.85 * mv);
        lift_l = Vec3::ZERO;
        lift_r = Vec3::ZERO;
        let kick = (p.idle_t * 9.0).sin() * (0.25 + 0.35 * mv);
        leg_l = Quat::from_rotation_x(kick + 0.2 * mv);
        leg_r = Quat::from_rotation_x(-kick + 0.2 * mv);
        // кисть описывает круг: вперёд → в сторону → назад к груди
        let reach = Vec3::new(-0.12 * (ph.cos() * 0.5 + 0.5), 0.06 * ph.cos(), 0.12 + 0.2 * (stroke * 0.5 + 0.5));
        hand_r_abs = Some(rest_r + reach * (0.5 + mv));
        hand_l_abs = Some(rest_l + mir(reach, true) * (0.5 + mv));
        hand_r_rot = Quat::from_rotation_x(-0.6 * mv);
        hand_l_rot = hand_r_rot;
    }

    // достать/убрать оружие: кисть тянется за плечо (к рукояти за спиной) и возвращается;
    // оружие переходит в руку или за спину в середине движения (control)
    if p.swap > 0.0 && p.state == PState::Normal {
        let k = (p.swap / SWAP_TIME * std::f32::consts::PI).sin();
        let reach = reach_back;
        hand_r_abs = Some(hand_r_abs.unwrap_or(rest_r + hand_r_off).lerp(reach, k));
        hand_r_rot = hand_r_rot.slerp(Quat::from_rotation_x(-1.4), k);
        if w.grip == "dual" || w.grip == "shield" {
            hand_l_abs = Some((rest_l + hand_l_off).lerp(mir(reach, true), k));
            hand_l_rot = hand_l_rot.slerp(Quat::from_rotation_x(-1.4), k);
        }
        head_rot = Quat::from_rotation_y(0.25 * k) * head_rot;
        torso_rot = Quat::from_rotation_x(-0.08 * k) * torso_rot;
    }

    if p.hurt > 0.0 {
        let k = (p.hurt / 0.3).clamp(0.0, 1.0);
        torso_rot = Quat::from_rotation_x(-0.5 * k) * torso_rot;
        head_rot = Quat::from_rotation_x(-0.35 * k) * head_rot;
        hand_l_off += Vec3::new(0.0, 0.12 * k, 0.08 * k);
    }
    // двуручник: левая кисть всегда на рукояти ниже правой
    let pos_r = hand_r_abs.unwrap_or(rest_r + hand_r_off);
    if two && hand_l_abs.is_none() {
        hand_l_abs = Some(pos_r + hand_r_rot * Vec3::new(0.0, -GRIP_SPAN, 0.0));
        hand_l_rot = hand_r_rot;
    }
    if let Ok((_, mut t)) = parts.get_mut(rig.body) {
        t.translation = body_off;
        t.rotation = body_rot;
    }
    set(&mut parts, Some(rig.torso), torso_off, torso_rot);
    set(&mut parts, rig.head, head_off, head_rot);
    set(&mut parts, rig.leg_l, leg_off + lift_l, leg_l);
    set(&mut parts, rig.leg_r, leg_off + lift_r, leg_r);
    if let Some(e) = rig.hand_l {
        if let Ok((_, mut t)) = parts.get_mut(e) {
            t.translation = hand_l_abs.unwrap_or(rest_l + hand_l_off);
            t.rotation = hand_l_rot;
        }
    }
    if let Some(e) = rig.hand_r {
        if let Ok((_, mut t)) = parts.get_mut(e) {
            t.translation = pos_r;
            t.rotation = hand_r_rot;
        }
    }
}

fn sample_trail(
    tuning: Res<Tuning>,
    hw: Res<HeroWeapons>,
    q: Query<&Player>,
    gts: Query<&GlobalTransform>,
    mut trail: Query<&mut Trail>,
) {
    let Ok(p) = q.single() else { return };
    let Ok(mut tr) = trail.single_mut() else { return };
    tr.life = tuning.trail_life;
    let w = p.weapon(&tuning);
    let (active, left) = match p.state {
        PState::Attack => w
            .attacks
            .get(p.combo)
            .map(|a| {
                let on = p.t > a.windup * 0.7 && p.t < a.windup + a.swing + a.recover * 0.3;
                (on && !(a.left && w.grip == "shield"), a.left)
            })
            .unwrap_or((false, false)),
        PState::Special => match w.special.kind.as_str() {
            "whirl" | "pierce" => (true, false),
            "charge_slam" => (p.sp_phase == 1 && p.t > SLAM_RISE * 0.6 && p.t < SLAM_HIT + 0.1, false),
            _ => (false, false),
        },
        _ => (false, false),
    };
    tr.active = active;
    if !active {
        return;
    }
    let i = p.weapon.min(hw.r.len() - 1);
    let Some((e, reach)) = (if left { hw.l[i] } else { Some(hw.r[i]) }) else { return };
    let Ok(gt) = gts.get(e) else { return };
    let base = gt.transform_point(Vec3::Y * reach * 0.3);
    let tip = gt.transform_point(Vec3::Y * reach * 1.08);
    tr.samples.push_back((base, tip, 0.0));
}

fn camera_follow(
    time: Res<Time<Real>>,
    tuning: Res<Tuning>,
    arena: Res<Terrain>,
    mut cam: ResMut<CamRig>,
    mut trauma: ResMut<Trauma>,
    player: Query<&Transform, (With<Player>, Without<Camera3d>)>,
    mut camera: Query<&mut Transform, With<Camera3d>>,
    enemies: Query<(&Transform, &crate::enemy::Enemy), (Without<Player>, Without<Camera3d>)>,
    mut orbit: Local<Option<f32>>,
) {
    let Ok(pt) = player.single() else { return };
    let Ok(mut ct) = camera.single_mut() else { return };
    let dt = time.delta_secs();
    let target = pt.translation + Vec3::Y * tuning.cam_height;
    cam.focus = cam.focus.lerp(target, 1.0 - (-14.0 * dt).exp());
    // VOXEL_ORBIT=<рад> — для кадров самопроверки камера смотрит сбоку, герой — как обычно
    let orbit = *orbit.get_or_insert_with(|| std::env::var("VOXEL_ORBIT").ok().and_then(|v| v.parse().ok()).unwrap_or(0.0));
    let f = flat_forward(cam.yaw + orbit);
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
    // не залезаем в стволы и камни: подтягиваем камеру к герою
    for _ in 0..16 {
        if pos.y > cam.focus.y + 2.5 || !arena.inside_obstacle(pos, 0.3) {
            break;
        }
        pos = pos.lerp(cam.focus, 0.15);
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
