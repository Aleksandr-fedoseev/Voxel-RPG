//! Враги для тренировочной арены: гоблины и тролль. Идут к герою и атакуют
//! (замах-телеграф → удар → восстановление), получают удары (вспышка, отброс, цифры урона),
//! при смерти разлетаются на свои воксели.

use bevy::prelude::*;

use crate::world::Terrain;
use crate::events::GameEvent;
use crate::fx::{damage_number, shockwave, sparks, spawn_cube, world_label, FxAssets, HitStop, Trauma};
use crate::hud::Combo;
use crate::model::{load_json, spawn_parts, vox_material, ModelAsset, ModelData, Part};
use crate::player::{HeroDamage, Parried, Player, Rig, Strike};
use crate::tuning::{EnemyAttack, TrollMove, TrollMoves, Tuning};

pub fn plugin(app: &mut App) {
    app.init_resource::<Respawns>()
        .add_systems(Startup, setup)
        .add_systems(
            Update,
            (ai, attack, troll_attack, telegraphs, combat, parried, stun_fx, animate, flash, respawn, hp_bars)
                .chain()
                .after(crate::player::PlayerSet),
        );
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Kind {
    Goblin,
    /// Гоблин-громила: ИИ гоблина со своими параметрами (tuning.brute_*).
    Brute,
    Troll,
}

impl Kind {
    /// Гоблины (разбойник и громила) — общий ИИ, оглушение и позы.
    pub fn goblinoid(self) -> bool {
        matches!(self, Kind::Goblin | Kind::Brute)
    }
}

/// Приём тролля.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Move {
    Smash,
    Sweep,
    Spin,
    Leap,
}

impl Move {
    fn cfg(self, m: &TrollMoves) -> &TrollMove {
        match self {
            Move::Smash => &m.smash,
            Move::Sweep => &m.sweep,
            Move::Spin => &m.spin,
            Move::Leap => &m.leap,
        }
    }
}

/// Фаза атаки врага.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Atk {
    Idle,
    Windup,
    Strike,
    Recover,
}

#[derive(Component)]
pub struct Enemy {
    pub kind: Kind,
    pub hp: f32,
    pub max_hp: f32,
    pub vel: Vec3,
    pub stagger: f32,
    pub flash: f32,
    pub mat: Handle<StandardMaterial>,
    pub phase: f32,
    pub radius: f32,
    pub mass: f32,
    pub speed: f32,
    pub height: f32,
    pub yaw: f32,
    pub on_ground: bool,
    pub last_hit_dir: Vec3,
    pub bar: Option<Entity>,
    pub atk: Atk,
    pub atk_t: f32,
    pub atk_cd: f32,
    pub atk_dir: Vec3,
    pub atk_hit: bool,
    /// Центр зоны удара о землю (тролль).
    pub atk_center: Vec3,
    /// Круг-предупреждение на земле (тролль).
    pub telegraph: Vec<Entity>,
    /// Текущий приём тролля и откаты каждого приёма.
    pub mv: Move,
    pub move_cd: [f32; 4],
    pub spin_hit_cd: f32,
    /// Оглушён (тролль — после вертушки; любой — от булавы, толчка щитом, парирования), с.
    pub dizzy: f32,
    /// Метка последнего рывка героя, который задел врага (урон от одного рывка — один раз).
    pub hit_tag: u32,
    /// Открыт для урона (×vuln_mult), с.
    pub vuln: f32,
    pub leap_from: Vec3,
    pub leap_to: Vec3,
    pub fx_t: f32,
}

/// Меши кругов-предупреждений.
#[derive(Resource)]
struct TelegraphAssets {
    disc: Handle<Mesh>,
    ring: Handle<Mesh>,
}

/// Пятно-предупреждение на земле: заливка растёт к моменту удара, контур пульсирует.
#[derive(Component)]
struct Telegraph {
    t: f32,
    dur: f32,
    radius: f32,
    fill: bool,
    /// Следовать за врагом (кольцо вертушки).
    follow: Option<Entity>,
}

#[derive(Resource)]
struct EnemyAssets {
    goblin: ModelAsset,
    brute: ModelAsset,
    troll: ModelAsset,
}

#[derive(Resource, Default)]
struct Respawns(Vec<(f32, Kind)>);

#[derive(Component)]
struct HpBar {
    enemy: Entity,
    fill: Entity,
}

fn setup(
    mut commands: Commands,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    arena: Res<Terrain>,
    tuning: Res<Tuning>,
) {
    let goblin = ModelAsset::new(load_json::<ModelData>("goblin.json"), &mut meshes);
    let brute = ModelAsset::new(load_json::<ModelData>("goblin_brute.json"), &mut meshes);
    let troll = ModelAsset::new(load_json::<ModelData>("troll.json"), &mut meshes);
    let assets = EnemyAssets { goblin, brute, troll };
    commands.insert_resource(TelegraphAssets {
        disc: meshes.add(Circle::new(1.0)),
        ring: meshes.add(Annulus::new(0.9, 1.0)),
    });
    let troll_test = std::env::var("VOXEL_TROLLTEST").is_ok();
    let goblins = if troll_test { 0 } else { tuning.goblin_count };
    for i in 0..goblins {
        let a = i as f32 / tuning.goblin_count as f32 * std::f32::consts::TAU;
        let p = Vec2::new(a.cos(), a.sin()) * (6.0 + (i % 2) as f32 * 2.5);
        spawn_enemy(&mut commands, &mut materials, &assets, &arena, &tuning, Kind::Goblin, p);
    }
    let brutes = if troll_test { 0 } else { tuning.brute_count };
    for i in 0..brutes {
        let a = (i as f32 + 0.5) / brutes as f32 * std::f32::consts::TAU;
        spawn_enemy(&mut commands, &mut materials, &assets, &arena, &tuning, Kind::Brute, Vec2::new(a.cos(), a.sin()) * 9.0);
    }
    let troll_at = if troll_test {
        let far = std::env::var("VOXEL_TROLLMOVE").is_ok_and(|m| m == "leap");
        if std::env::var("VOXEL_TROLLSIDE").is_ok_and(|v| !v.is_empty()) {
            Vec2::new(2.4, 1.0) // наискосок от героя — видно дугу дубины
        } else {
            Vec2::new(0.0, if far { 7.5 } else { 2.0 })
        }
    } else {
        Vec2::new(0.0, 10.0)
    };
    spawn_enemy(&mut commands, &mut materials, &assets, &arena, &tuning, Kind::Troll, troll_at);
    commands.insert_resource(assets);
}

fn spawn_enemy(
    commands: &mut Commands,
    materials: &mut Assets<StandardMaterial>,
    assets: &EnemyAssets,
    arena: &Terrain,
    tuning: &Tuning,
    kind: Kind,
    at: Vec2,
) -> Entity {
    let (asset, hp, radius, mass, speed) = match kind {
        Kind::Goblin => (&assets.goblin, tuning.goblin_hp, 0.45, 1.0, tuning.goblin_speed),
        Kind::Brute => (&assets.brute, tuning.brute_hp, 0.6, 2.2, tuning.brute_speed),
        Kind::Troll => (&assets.troll, tuning.troll_hp, 1.4, 5.0, tuning.troll_speed),
    };
    let mat = vox_material(materials);
    let pos = Vec3::new(at.x, arena.ground(at.x, at.y), at.y);
    let e = commands
        .spawn((Transform::from_translation(pos), Visibility::default()))
        .id();
    let body = commands
        .spawn((
            Transform::IDENTITY,
            Visibility::default(),
            Part { name: "body", rest: Vec3::ZERO, index: usize::MAX },
            ChildOf(e),
        ))
        .id();
    let ents = spawn_parts(commands, asset, mat.clone(), body);
    let rig = Rig::from_parts(body, asset, &ents);
    commands.entity(e).insert((
        rig,
        Enemy {
            kind,
            hp,
            max_hp: hp,
            vel: Vec3::ZERO,
            stagger: 0.0,
            flash: 0.0,
            mat,
            phase: fastrand::f32() * 6.0,
            radius,
            mass,
            speed: speed * (0.85 + fastrand::f32() * 0.3),
            height: asset.height,
            yaw: fastrand::f32() * 6.28,
            on_ground: true,
            last_hit_dir: Vec3::Z,
            bar: None,
            atk: Atk::Idle,
            atk_t: 0.0,
            atk_cd: if std::env::var("VOXEL_TROLLTEST").is_ok() { 0.4 } else { 1.0 + fastrand::f32() * 1.5 },
            atk_dir: Vec3::Z,
            atk_hit: false,
            atk_center: Vec3::ZERO,
            telegraph: Vec::new(),
            mv: Move::Smash,
            move_cd: if std::env::var("VOXEL_TROLLTEST").is_ok() { [0.0; 4] } else { [0.0, 0.0, 2.0, 4.0] },
            spin_hit_cd: 0.0,
            dizzy: 0.0,
            hit_tag: 0,
            vuln: 0.0,
            leap_from: pos,
            leap_to: pos,
            fx_t: 0.0,
        },
    ));
    e
}

fn ai(
    time: Res<Time>,
    arena: Res<Terrain>,
    player: Query<(&Transform, &Player), Without<Enemy>>,
    mut q: Query<(Entity, &mut Enemy, &mut Transform)>,
) {
    let dt = time.delta_secs();
    if dt <= 0.0 {
        return;
    }
    let Ok((pt, pl)) = player.single() else { return };
    let hero_dead = pl.dead > 0.0;
    let positions: Vec<(Entity, Vec3, f32)> = q.iter().map(|(e, en, t)| (e, t.translation, en.radius)).collect();
    for (e, mut en, mut t) in &mut q {
        if en.kind == Kind::Troll && en.atk == Atk::Strike && en.mv == Move::Leap {
            continue; // в полёте положение задаёт troll_attack
        }
        let to = pt.translation - t.translation;
        let flat = Vec3::new(to.x, 0.0, to.z);
        let dist = flat.length();
        en.stagger -= dt;
        let stop = en.radius + 1.0;
        if en.stagger <= 0.0 && en.on_ground && en.atk == Atk::Idle && en.dizzy <= 0.0 {
            let want = if dist > stop && !hero_dead { flat / dist * en.speed } else { Vec3::ZERO };
            let cur = Vec3::new(en.vel.x, 0.0, en.vel.z);
            let nv = cur.lerp(want, (6.0 * dt).min(1.0));
            en.vel.x = nv.x;
            en.vel.z = nv.z;
            if dist > 0.1 {
                let target = flat.x.atan2(flat.z);
                let mut d = target - en.yaw;
                while d > std::f32::consts::PI {
                    d -= std::f32::consts::TAU;
                }
                while d < -std::f32::consts::PI {
                    d += std::f32::consts::TAU;
                }
                en.yaw += d * (6.0 * dt).min(1.0);
            }
        } else if en.on_ground && en.atk != Atk::Strike {
            let k = (1.0 - 7.0 * dt).max(0.0);
            en.vel.x *= k;
            en.vel.z *= k;
        }
        en.vel.y -= 24.0 * dt;
        let mut np = t.translation + en.vel * dt;
        // расталкиваемся с соседями
        for (o, op, or) in &positions {
            if *o == e {
                continue;
            }
            let d = Vec2::new(np.x - op.x, np.z - op.z);
            let min = en.radius + or;
            let l = d.length();
            if l < min && l > 1e-3 {
                let push = d / l * (min - l) * 0.5;
                np.x += push.x;
                np.z += push.y;
            }
        }
        arena.resolve(&mut np, en.radius);
        let g = arena.ground_smooth(np.x, np.z, 0.2);
        if np.y <= g {
            np.y = g;
            if en.vel.y < 0.0 {
                en.vel.y = 0.0;
            }
            en.on_ground = true;
        } else {
            en.on_ground = np.y < g + 0.05;
        }
        t.translation = np;
        t.rotation = Quat::from_rotation_y(en.yaw);
        let hs = Vec2::new(en.vel.x, en.vel.z).length();
        en.phase += hs * dt * match en.kind { Kind::Troll => 1.2, Kind::Brute => 2.3, Kind::Goblin => 3.2 };
    }
}

fn clear_telegraph(commands: &mut Commands, en: &mut Enemy) {
    for e in en.telegraph.drain(..) {
        commands.entity(e).despawn();
    }
}

/// Атаки гоблинов: замах с телеграфом → удар → восстановление. Удар по герою — сообщением HeroDamage.
fn attack(
    time: Res<Time>,
    tuning: Res<Tuning>,
    mut events: MessageWriter<GameEvent>,
    mut damage: MessageWriter<HeroDamage>,
    player: Query<(&Transform, &Player), Without<Enemy>>,
    mut q: Query<(Entity, &mut Enemy, &Transform)>,
) {
    let dt = time.delta_secs();
    let Ok((pt, pl)) = player.single() else { return };
    let hero_dead = pl.dead > 0.0;
    let hero = pt.translation;
    let mut attackers = q
        .iter()
        .filter(|(_, en, _)| en.kind.goblinoid() && matches!(en.atk, Atk::Windup | Atk::Strike))
        .count();
    for (e, mut en, t) in &mut q {
        if !en.kind.goblinoid() {
            continue;
        }
        let cfg = if en.kind == Kind::Brute { &tuning.brute_attack } else { &tuning.goblin_attack };
        en.atk_cd -= dt;
        en.dizzy -= dt;
        let to = hero - t.translation;
        let flat = Vec3::new(to.x, 0.0, to.z);
        let dist = flat.length();
        let dir_to = if dist > 1e-3 { flat / dist } else { en.atk_dir };
        match en.atk {
            Atk::Idle => {
                if !hero_dead
                    && attackers < tuning.goblin_max_attackers
                    && en.atk_cd <= 0.0
                    && en.stagger <= 0.0
                    && en.dizzy <= 0.0
                    && en.on_ground
                    && dist <= cfg.range
                {
                    en.atk = Atk::Windup;
                    en.atk_t = 0.0;
                    en.atk_dir = dir_to;
                    en.atk_hit = false;
                    attackers += 1;
                    events.write(GameEvent::EnemyWindup { kind: en.kind, pos: t.translation });
                }
            }
            Atk::Windup => {
                en.atk_t += dt;
                // гоблина можно сбить с замаха ударом — награда за напор
                if hero_dead || en.stagger > 0.0 || en.dizzy > 0.0 {
                    en.atk = Atk::Idle;
                    en.atk_cd = if hero_dead { 2.0 } else { cfg.cooldown * 0.6 };
                    continue;
                }
                let k = (3.0 * dt).min(1.0);
                en.atk_dir = en.atk_dir.lerp(dir_to, k).normalize_or_zero();
                en.yaw = en.atk_dir.x.atan2(en.atk_dir.z);
                if en.atk_t >= cfg.windup {
                    en.atk = Atk::Strike;
                    en.atk_t = 0.0;
                    events.write(GameEvent::EnemyStrike { kind: en.kind, pos: t.translation });
                    let v = en.atk_dir * cfg.lunge;
                    en.vel.x = v.x;
                    en.vel.z = v.z;
                }
            }
            Atk::Strike => {
                en.atk_t += dt;
                if !en.atk_hit && en.atk_t >= cfg.strike * 0.5 {
                    en.atk_hit = true;
                    let ok = dist <= cfg.range + 0.4
                        && dir_to.dot(en.atk_dir) >= (cfg.arc_deg.to_radians() * 0.5).cos();
                    if !hero_dead && ok {
                        damage.write(HeroDamage {
                            amount: cfg.damage * (0.9 + fastrand::f32() * 0.2),
                            dir: dir_to,
                            knockback: cfg.knockback,
                            lift: cfg.lift,
                            jumpable: false,
                            source: Some(e),
                        });
                    }
                }
                if en.atk_t >= cfg.strike {
                    en.atk = Atk::Recover;
                    en.atk_t = 0.0;
                }
            }
            Atk::Recover => {
                en.atk_t += dt;
                if en.atk_t >= cfg.recover {
                    en.atk = Atk::Idle;
                    en.atk_cd = cfg.cooldown * (0.8 + fastrand::f32() * 0.4);
                }
            }
        }
    }
}

// ---------------------------------------------------------------- тролль

/// Выбор приёма: прыжок — издалека, вблизи — размах / вертушка / удар сверху.
/// VOXEL_TROLLMOVE=smash|sweep|spin|leap — только этот приём (для проверки).
fn choose_move(en: &Enemy, dist: f32, m: &TrollMoves) -> Option<Move> {
    let ready = |mv: Move| en.move_cd[mv as usize] <= 0.0;
    if let Ok(f) = std::env::var("VOXEL_TROLLMOVE") {
        let mv = match f.as_str() {
            "sweep" => Move::Sweep,
            "spin" => Move::Spin,
            "leap" => Move::Leap,
            _ => Move::Smash,
        };
        return (ready(mv) && dist < 18.0).then_some(mv);
    }
    if dist > m.leap.range && dist < 16.0 && ready(Move::Leap) {
        return Some(Move::Leap);
    }
    let mut opts: Vec<(Move, f32)> = Vec::new();
    if dist <= m.sweep.range && ready(Move::Sweep) {
        opts.push((Move::Sweep, 1.0));
    }
    if dist <= m.spin.range && ready(Move::Spin) {
        opts.push((Move::Spin, 0.8));
    }
    if dist <= m.smash.range && ready(Move::Smash) {
        opts.push((Move::Smash, 1.0));
    }
    let total: f32 = opts.iter().map(|o| o.1).sum();
    let mut r = fastrand::f32() * total;
    for (mv, w) in opts {
        if r <= w {
            return Some(mv);
        }
        r -= w;
    }
    None
}

fn tel_material(materials: &mut Assets<StandardMaterial>) -> Handle<StandardMaterial> {
    materials.add(StandardMaterial {
        base_color: Color::LinearRgba(LinearRgba::new(2.2, 0.25, 0.12, 0.0)),
        unlit: true,
        alpha_mode: AlphaMode::Blend,
        double_sided: true,
        cull_mode: None,
        ..default()
    })
}

/// Пятно-предупреждение на земле. Плоская фигура лежит в XY и «смотрит» вдоль +Y → после
/// поворота её ось указывает в сторону `yaw`.
#[allow(clippy::too_many_arguments)]
fn spawn_tel(
    commands: &mut Commands,
    materials: &mut Assets<StandardMaterial>,
    mesh: Handle<Mesh>,
    at: Vec3,
    yaw: f32,
    radius: f32,
    dur: f32,
    fill: bool,
    follow: Option<Entity>,
) -> Entity {
    let rot = Quat::from_rotation_y(yaw + std::f32::consts::PI) * Quat::from_rotation_x(-std::f32::consts::FRAC_PI_2);
    commands
        .spawn((
            Mesh3d(mesh),
            MeshMaterial3d(tel_material(materials)),
            Transform::from_translation(at + Vec3::Y * if fill { 0.04 } else { 0.06 })
                .with_rotation(rot)
                .with_scale(Vec3::splat(0.01)),
            Telegraph { t: 0.0, dur, radius, fill, follow },
        ))
        .id()
}

fn hit_hero(damage: &mut MessageWriter<HeroDamage>, cfg: &TrollMove, dir: Vec3, jumpable: bool, source: Entity) {
    damage.write(HeroDamage {
        amount: cfg.damage * (0.9 + fastrand::f32() * 0.2),
        dir,
        knockback: cfg.knockback,
        lift: cfg.lift,
        jumpable,
        source: Some(source),
    });
}

/// Удар о землю: две волны, пыль, камни, трещины, тряска (чем ближе герой — тем сильнее).
#[allow(clippy::too_many_arguments)]
fn ground_impact(
    commands: &mut Commands,
    fx: &mut FxAssets,
    materials: &mut Assets<StandardMaterial>,
    trauma: &mut Trauma,
    events: &mut MessageWriter<GameEvent>,
    c: Vec3,
    cfg: &TrollMove,
    hero: Vec3,
) {
    shockwave(commands, fx, materials, c, cfg.radius * 1.25);
    shockwave(commands, fx, materials, c, cfg.radius * 0.7);
    events.write(GameEvent::Slam { pos: c });
    let dust = fx.color(materials, [140, 110, 78]);
    let stone = fx.color(materials, [118, 118, 124]);
    let crack = fx.color(materials, [52, 40, 30]);
    for i in 0..44 {
        let ang = i as f32 / 44.0 * std::f32::consts::TAU + fastrand::f32() * 0.1;
        let d = Vec3::new(ang.cos(), 0.0, ang.sin());
        spawn_cube(commands, fx, dust.clone(), c + d * 0.9 + Vec3::Y * 0.1,
            d * (5.0 + fastrand::f32() * 5.0) + Vec3::Y * (3.0 + fastrand::f32() * 5.0),
            0.14 + fastrand::f32() * 0.14, 1.0, true);
    }
    for _ in 0..16 {
        let v = Vec3::new(fastrand::f32() - 0.5, 0.0, fastrand::f32() - 0.5).normalize_or_zero();
        spawn_cube(commands, fx, stone.clone(), c + Vec3::Y * 0.3,
            v * (2.0 + fastrand::f32() * 4.0) + Vec3::Y * (7.0 + fastrand::f32() * 5.0),
            0.2 + fastrand::f32() * 0.2, 1.6, true);
    }
    // трещины: тёмные плитки лучами от центра
    for ray in 0..7 {
        let ang = ray as f32 / 7.0 * std::f32::consts::TAU + fastrand::f32() * 0.5;
        let d = Vec3::new(ang.cos(), 0.0, ang.sin());
        let len = cfg.radius * (0.7 + fastrand::f32() * 0.4);
        let mut r = 0.3;
        while r < len {
            let side = Vec3::new(-d.z, 0.0, d.x) * (fastrand::f32() - 0.5) * 0.25;
            spawn_cube(commands, fx, crack.clone(), c + d * r + side - Vec3::Y * 0.06, Vec3::ZERO,
                0.2 - r / len * 0.08, 2.6, false);
            r += 0.22;
        }
    }
    let near = (1.25 - hero.distance(c) / 14.0).clamp(0.25, 1.0);
    trauma.0 = (trauma.0 + cfg.shake * near).min(1.0);
}

#[allow(clippy::too_many_arguments)]
fn troll_attack(
    mut commands: Commands,
    time: Res<Time>,
    tuning: Res<Tuning>,
    arena: Res<Terrain>,
    tel: Res<TelegraphAssets>,
    mut meshes: ResMut<Assets<Mesh>>,
    mut fx: ResMut<FxAssets>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    mut trauma: ResMut<Trauma>,
    mut events: MessageWriter<GameEvent>,
    mut damage: MessageWriter<HeroDamage>,
    player: Query<(&Transform, &Player), Without<Enemy>>,
    mut q: Query<(Entity, &mut Enemy, &mut Transform)>,
) {
    let dt = time.delta_secs();
    let Ok((pt, pl)) = player.single() else { return };
    let hero_dead = pl.dead > 0.0;
    let hero = pt.translation;
    let m = &tuning.troll_moves;
    let ground_at = |p: Vec3| Vec3::new(p.x, arena.ground(p.x, p.z), p.z);
    for (e, mut en, mut t) in &mut q {
        if en.kind != Kind::Troll {
            continue;
        }
        for c in en.move_cd.iter_mut() {
            *c -= dt;
        }
        en.atk_cd -= dt;
        en.dizzy -= dt;
        en.vuln -= dt;
        en.spin_hit_cd -= dt;
        en.fx_t -= dt;
        let to = hero - t.translation;
        let flat = Vec3::new(to.x, 0.0, to.z);
        let dist = flat.length();
        let dir_to = if dist > 1e-3 { flat / dist } else { en.atk_dir };
        let cfg = en.mv.cfg(m).clone();
        match en.atk {
            Atk::Idle => {
                if hero_dead || en.atk_cd > 0.0 || !en.on_ground || en.dizzy > 0.0 {
                    continue;
                }
                let Some(mv) = choose_move(&en, dist, m) else { continue };
                let cfg = mv.cfg(m).clone();
                en.mv = mv;
                en.atk = Atk::Windup;
                en.atk_t = 0.0;
                en.atk_hit = false;
                en.atk_dir = dir_to;
                en.yaw = dir_to.x.atan2(dir_to.z);
                en.vel.x = 0.0;
                en.vel.z = 0.0;
                events.write(GameEvent::EnemyWindup { kind: en.kind, pos: t.translation });
                let yaw = en.yaw;
                let (center, mesh, dur, follow) = match mv {
                    Move::Smash => (ground_at(t.translation + dir_to * cfg.ahead), None, cfg.windup, None),
                    Move::Sweep => {
                        let half = cfg.arc_deg.to_radians() * 0.5;
                        (ground_at(t.translation), Some(meshes.add(CircularSector::new(1.0, half))), cfg.windup, None)
                    }
                    Move::Spin => (ground_at(t.translation), None, cfg.windup, Some(e)),
                    Move::Leap => {
                        let mut target = Vec3::new(hero.x, 0.0, hero.z);
                        arena.resolve(&mut target, en.radius);
                        let target = ground_at(target);
                        en.leap_from = t.translation;
                        en.leap_to = target;
                        (target, None, cfg.windup + cfg.strike, None)
                    }
                };
                en.atk_center = center;
                for fill in [true, false] {
                    let shape = match &mesh {
                        Some(sector) => sector.clone(),
                        None if fill => tel.disc.clone(),
                        None => tel.ring.clone(),
                    };
                    let te = spawn_tel(&mut commands, &mut materials, shape, center, yaw, cfg.radius, dur, fill, follow);
                    en.telegraph.push(te);
                }
            }
            Atk::Windup => {
                en.atk_t += dt;
                if hero_dead {
                    en.atk = Atk::Idle;
                    en.atk_cd = 2.0;
                    clear_telegraph(&mut commands, &mut en);
                    continue;
                }
                if en.atk_t >= cfg.windup {
                    en.atk = Atk::Strike;
                    en.atk_t = 0.0;
                    if en.mv != Move::Spin {
                        events.write(GameEvent::EnemyStrike { kind: en.kind, pos: t.translation });
                    }
                    if en.mv == Move::Leap {
                        en.on_ground = false;
                    }
                }
            }
            Atk::Strike => {
                en.atk_t += dt;
                match en.mv {
                    Move::Smash => {
                        if !en.atk_hit && en.atk_t >= cfg.strike {
                            en.atk_hit = true;
                            let c = en.atk_center;
                            ground_impact(&mut commands, &mut fx, &mut materials, &mut trauma, &mut events, c, &cfg, hero);
                            clear_telegraph(&mut commands, &mut en);
                            let d = Vec2::new(hero.x - c.x, hero.z - c.z);
                            if !hero_dead && d.length() <= cfg.radius + 0.3 {
                                hit_hero(&mut damage, &cfg, Vec3::new(d.x, 0.0, d.y).normalize_or(en.atk_dir), false, e);
                            }
                        }
                    }
                    Move::Sweep => {
                        if !en.atk_hit && en.atk_t >= cfg.strike * 0.5 {
                            en.atk_hit = true;
                            let half = cfg.arc_deg.to_radians() * 0.5;
                            let inside = dist <= cfg.radius + 0.4 && (dist < 1.2 || dir_to.dot(en.atk_dir) >= half.cos());
                            if !hero_dead && inside {
                                let side = Vec3::new(en.atk_dir.z, 0.0, -en.atk_dir.x);
                                hit_hero(&mut damage, &cfg, (dir_to + side * 0.6).normalize_or(dir_to), true, e);
                            }
                            let near = (1.25 - dist / 14.0).clamp(0.25, 1.0);
                            trauma.0 = (trauma.0 + cfg.shake * near).min(1.0);
                            // пыль по дуге размаха
                            let dust = fx.color(&mut materials, [140, 110, 78]);
                            for i in 0..18 {
                                let a = en.yaw - half + i as f32 / 17.0 * half * 2.0;
                                let d = Vec3::new(a.sin(), 0.0, a.cos());
                                let p = ground_at(t.translation + d * cfg.radius * 0.8);
                                spawn_cube(&mut commands, &fx, dust.clone(), p + Vec3::Y * 0.15,
                                    d * 3.0 + Vec3::Y * (1.5 + fastrand::f32() * 2.0), 0.12, 0.7, true);
                            }
                        }
                        if en.atk_t >= cfg.strike {
                            clear_telegraph(&mut commands, &mut en);
                        }
                    }
                    Move::Spin => {
                        let speed = cfg.turns * std::f32::consts::TAU / cfg.strike;
                        en.yaw += speed * dt;
                        let v = dir_to * cfg.drift;
                        en.vel.x = v.x;
                        en.vel.z = v.z;
                        // обе руки вытянуты в стороны: удар, когда одна из них проходит через героя
                        let side = Quat::from_rotation_y(en.yaw) * Vec3::X;
                        let facing = side.dot(dir_to).abs();
                        if !hero_dead && en.spin_hit_cd <= 0.0 && dist <= cfg.radius + 0.3 && facing > 0.85 {
                            en.spin_hit_cd = 0.35;
                            hit_hero(&mut damage, &cfg, dir_to, false, e);
                            events.write(GameEvent::EnemyStrike { kind: en.kind, pos: t.translation });
                            trauma.0 = (trauma.0 + cfg.shake).min(1.0);
                        }
                        if en.fx_t <= 0.0 {
                            en.fx_t = 0.05;
                            let dust = fx.color(&mut materials, [140, 110, 78]);
                            for s in [-1.0, 1.0] {
                                let p = ground_at(t.translation + side * s * cfg.radius * 0.85);
                                let tangent = Vec3::new(-side.z, 0.0, side.x) * s;
                                spawn_cube(&mut commands, &fx, dust.clone(), p + Vec3::Y * 0.2,
                                    tangent * 4.0 + Vec3::Y * 2.5, 0.13, 0.6, true);
                            }
                        }
                    }
                    Move::Leap => {
                        let u = (en.atk_t / cfg.strike).clamp(0.0, 1.0);
                        let mut p = en.leap_from.lerp(en.leap_to, u);
                        p.y = en.leap_from.y + (en.leap_to.y - en.leap_from.y) * u + cfg.height * 4.0 * u * (1.0 - u);
                        let d = en.leap_to - en.leap_from;
                        if d.length() > 0.1 {
                            en.yaw = d.x.atan2(d.z);
                        }
                        t.translation = p;
                        t.rotation = Quat::from_rotation_y(en.yaw);
                        if u >= 1.0 && !en.atk_hit {
                            en.atk_hit = true;
                            en.on_ground = true;
                            en.vel = Vec3::ZERO;
                            let c = en.leap_to;
                            ground_impact(&mut commands, &mut fx, &mut materials, &mut trauma, &mut events, c, &cfg, hero);
                            clear_telegraph(&mut commands, &mut en);
                            let dd = Vec2::new(hero.x - c.x, hero.z - c.z);
                            if !hero_dead && dd.length() <= cfg.radius + 0.3 {
                                hit_hero(&mut damage, &cfg, Vec3::new(dd.x, 0.0, dd.y).normalize_or(en.atk_dir), false, e);
                            }
                        }
                    }
                }
                if en.atk_t >= cfg.strike {
                    en.atk = Atk::Recover;
                    en.atk_t = 0.0;
                    clear_telegraph(&mut commands, &mut en);
                    if matches!(en.mv, Move::Spin | Move::Leap) {
                        en.vel.x = 0.0;
                        en.vel.z = 0.0;
                        en.vuln = cfg.recover;
                        if en.mv == Move::Spin {
                            en.dizzy = cfg.recover;
                        }
                        let label = format!("×{}", m.vuln_mult);
                        world_label(&mut commands, &fx, t.translation + Vec3::Y * (en.height + 0.6), &label,
                            Color::srgb(1.0, 0.6, 0.15));
                    }
                }
            }
            Atk::Recover => {
                en.atk_t += dt;
                if en.dizzy > 0.0 && en.fx_t <= 0.0 {
                    // «звёздочки» кругом над головой
                    en.fx_t = 0.1;
                    let a = en.atk_t * 9.0;
                    let p = t.translation + Vec3::new(a.cos() * 0.7, en.height + 0.3, a.sin() * 0.7);
                    spawn_cube(&mut commands, &fx, fx.spark.clone(), p, Vec3::Y * 0.4, 0.1, 0.45, false);
                }
                if en.atk_t >= cfg.recover {
                    en.atk = Atk::Idle;
                    let i = en.mv as usize;
                    en.move_cd[i] = cfg.cooldown * (0.85 + fastrand::f32() * 0.3);
                    en.atk_cd = 0.5 + fastrand::f32() * 0.6;
                }
            }
        }
    }
}

/// Пятна-предупреждения: заливка растёт к удару, контур пульсирует всё чаще;
/// кольцо вертушки следует за троллем и держится, пока он крутится.
fn telegraphs(
    time: Res<Time>,
    arena: Res<Terrain>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    enemies: Query<(&Transform, &Enemy), Without<Telegraph>>,
    mut tels: Query<(&mut Telegraph, &mut Transform, &MeshMaterial3d<StandardMaterial>)>,
) {
    let dt = time.delta_secs();
    for (mut tg, mut tr, mat) in &mut tels {
        tg.t += dt;
        let mut spinning = false;
        if let Some((f, en)) = tg.follow.and_then(|e| enemies.get(e).ok()) {
            let p = f.translation;
            tr.translation = Vec3::new(p.x, arena.ground(p.x, p.z) + if tg.fill { 0.04 } else { 0.06 }, p.z);
            spinning = en.atk == Atk::Strike;
        }
        let k = (tg.t / tg.dur).clamp(0.0, 1.0);
        let pulse = 0.5 + 0.5 * (tg.t * (10.0 + 16.0 * k)).sin();
        let (r, a) = if !tg.fill {
            (tg.radius, 0.5 + 0.4 * pulse)
        } else if spinning {
            (tg.radius, 0.24 + 0.1 * pulse)
        } else {
            (tg.radius * (0.1 + 0.9 * k), 0.14 + 0.2 * k + 0.08 * pulse)
        };
        tr.scale = Vec3::new(r, r, 1.0);
        if let Some(mut m) = materials.get_mut(&mat.0) {
            m.base_color = Color::LinearRgba(LinearRgba::new(2.4, 0.25, 0.1, a));
        }
    }
}

#[allow(clippy::too_many_arguments)]
fn combat(
    mut commands: Commands,
    mut strikes: MessageReader<Strike>,
    tuning: Res<Tuning>,
    assets: Res<EnemyAssets>,
    mut fx: ResMut<FxAssets>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    mut stop: ResMut<HitStop>,
    mut trauma: ResMut<Trauma>,
    mut combo: ResMut<Combo>,
    mut respawns: ResMut<Respawns>,
    mut q: Query<(Entity, &mut Enemy, &Transform, &Rig)>,
    gts: Query<&GlobalTransform>,
    parts: Query<&Part>,
    arena: Res<Terrain>,
    mut events: MessageWriter<GameEvent>,
) {
    for s in strikes.read() {
        let a = &s.attack;
        let slam = a.slam_radius > 0.0;
        let center = s.center;
        if s.ground_fx {
            let g = Vec3::new(center.x, arena.ground(center.x, center.z), center.z);
            shockwave(&mut commands, &fx, &mut materials, g, a.slam_radius);
            events.write(GameEvent::Slam { pos: g });
            let dust = fx.color(&mut materials, [150, 118, 80]);
            for i in 0..26 {
                let ang = i as f32 / 26.0 * std::f32::consts::TAU;
                let d = Vec3::new(ang.cos(), 0.0, ang.sin());
                spawn_cube(&mut commands, &fx, dust.clone(), g + d * 0.6 + Vec3::Y * 0.1,
                    d * (5.0 + fastrand::f32() * 3.0) + Vec3::Y * (2.0 + fastrand::f32() * 3.0),
                    0.12 + fastrand::f32() * 0.1, 0.7, true);
            }
            trauma.0 = (trauma.0 + a.shake).min(1.0);
        }
        let mut hits = 0;
        for (e, mut en, t, rig) in &mut q {
            if en.hp <= 0.0 {
                continue;
            }
            let to = t.translation - center;
            let flat = Vec3::new(to.x, 0.0, to.z);
            let dist = flat.length();
            let reach = (if slam { a.slam_radius } else { a.range }) + en.radius;
            if dist > reach {
                continue;
            }
            if s.tag != 0 {
                if en.hit_tag == s.tag {
                    continue;
                }
                en.hit_tag = s.tag;
            }
            let dir = if dist > 1e-3 { flat / dist } else { s.forward };
            if !slam && dist > 0.6 {
                let cos = dir.dot(s.forward);
                if cos < (a.arc_deg.to_radians() * 0.5).cos() {
                    continue;
                }
            }
            hits += 1;
            let crit = s.crit || fastrand::f32() < s.crit_chance;
            let vuln = if en.vuln > 0.0 { tuning.troll_moves.vuln_mult } else { 1.0 };
            let dmg = a.damage * (if crit { tuning.crit_mult } else { 1.0 }) * vuln * (0.9 + fastrand::f32() * 0.2);
            en.hp -= dmg;
            let kb = a.knockback * (if crit { 1.4 } else { 1.0 }) / en.mass;
            let lift = Vec3::Y * a.lift / en.mass.sqrt();
            // тролль в приёме не сдвигается с места — он босс
            if !(en.kind == Kind::Troll && en.atk != Atk::Idle) {
                en.vel += dir * kb + lift;
                en.on_ground = false;
            }
            en.stagger = match en.kind { Kind::Troll => 0.15, Kind::Brute => 0.28, Kind::Goblin => 0.45 };
            if a.stun > 0.0 {
                stun(&mut commands, &fx, &mut en, t, a.stun);
            }
            en.flash = 0.12;
            en.last_hit_dir = dir;
            let hit_at = t.translation + Vec3::Y * en.height * 0.55 - dir * en.radius * 0.6;
            sparks(&mut commands, &fx, hit_at, dir, tuning.spark_count + if crit { 10 } else { 0 }, crit);
            let tint = assets_color(&assets, en.kind);
            let m = fx.color(&mut materials, tint);
            for _ in 0..6 {
                let r = Vec3::new(fastrand::f32() - 0.5, fastrand::f32(), fastrand::f32() - 0.5);
                spawn_cube(&mut commands, &fx, m.clone(), hit_at, (dir + r).normalize_or_zero() * 4.0,
                    0.07, 0.9, true);
            }
            damage_number(&mut commands, &fx, t.translation + Vec3::Y * (en.height + 0.2), dmg.round() as i32, crit);
            stop.0 = stop.0.max(a.hitstop * if crit { 1.6 } else { 1.0 });
            trauma.0 = (trauma.0 + a.shake * if crit { 1.5 } else { 1.0 }).min(1.0);
            combo.hit();
            events.write(GameEvent::Hit { kind: en.kind, crit, pos: hit_at });
            if en.hp <= 0.0 {
                explode(&mut commands, &mut fx, &mut materials, &assets, &en, t, rig, &gts, &parts, tuning.death_cubes_max);
                stop.0 = stop.0.max(0.12);
                trauma.0 = (trauma.0 + 0.45).min(1.0);
                if let Some(b) = en.bar.take() {
                    commands.entity(b).despawn();
                }
                clear_telegraph(&mut commands, &mut en);
                commands.entity(e).despawn();
                respawns.0.push((tuning.respawn, en.kind));
                events.write(GameEvent::Kill { kind: en.kind, pos: t.translation });
            }
        }
        let _ = hits;
    }
}

/// Оглушение: гоблин стоит и качается; тролль — только между приёмами и вдвое короче
/// (он босс), зато открыт для урона.
fn stun(commands: &mut Commands, fx: &FxAssets, en: &mut Enemy, t: &Transform, time: f32) {
    let fresh = en.dizzy <= 0.0;
    match en.kind {
        Kind::Goblin | Kind::Brute => {
            en.dizzy = en.dizzy.max(time);
            en.atk = if en.atk == Atk::Strike { Atk::Strike } else { Atk::Idle };
        }
        Kind::Troll => {
            if !matches!(en.atk, Atk::Idle | Atk::Recover) {
                return;
            }
            en.dizzy = en.dizzy.max(time * 0.5);
            en.vuln = en.vuln.max(time * 0.5);
        }
    }
    if fresh {
        world_label(commands, fx, t.translation + Vec3::Y * (en.height + 0.5), "Оглушён", Color::srgb(1.0, 0.95, 0.5));
    }
}

/// Парирование щитом: ударивший враг оглушён.
fn parried(
    mut commands: Commands,
    fx: Res<FxAssets>,
    mut msgs: MessageReader<Parried>,
    mut q: Query<(&mut Enemy, &Transform)>,
) {
    for m in msgs.read() {
        let Ok((mut en, t)) = q.get_mut(m.target) else { continue };
        if en.kind.goblinoid() {
            en.atk = Atk::Idle;
            en.atk_cd = 1.0;
            en.stagger = en.stagger.max(0.3);
            stun(&mut commands, &fx, &mut en, t, m.stun);
        } else {
            // тролля посреди приёма не остановить, но после парирования он открыт
            en.vuln = en.vuln.max(m.stun);
            world_label(&mut commands, &fx, t.translation + Vec3::Y * (en.height + 0.5), "Открыт!", Color::srgb(1.0, 0.6, 0.15));
        }
    }
}

/// «Звёздочки» над головой оглушённых (у тролля в восстановлении их рисует troll_attack).
fn stun_fx(
    mut commands: Commands,
    time: Res<Time>,
    fx: Res<FxAssets>,
    q: Query<(&Enemy, &Transform)>,
    mut every: Local<f32>,
) {
    *every -= time.delta_secs();
    if *every > 0.0 {
        return;
    }
    *every = 0.09;
    let now = time.elapsed_secs();
    for (en, t) in &q {
        let show = en.dizzy > 0.0 && (en.kind.goblinoid() || en.atk == Atk::Idle);
        if !show {
            continue;
        }
        let a = now * 8.0 + en.phase;
        let r = en.radius * 0.8 + 0.15;
        let p = t.translation + Vec3::new(a.cos() * r, en.height + 0.25, a.sin() * r);
        spawn_cube(&mut commands, &fx, fx.spark.clone(), p, Vec3::Y * 0.3, 0.08, 0.4, false);
    }
}

fn assets_color(_assets: &EnemyAssets, kind: Kind) -> [i32; 3] {
    match kind {
        Kind::Goblin => [138, 154, 60],
        Kind::Brute => [96, 128, 52],
        Kind::Troll => [120, 135, 110],
    }
}

/// Смерть: враг разлетается на собственные воксели.
#[allow(clippy::too_many_arguments)]
fn explode(
    commands: &mut Commands,
    fx: &mut FxAssets,
    materials: &mut Assets<StandardMaterial>,
    assets: &EnemyAssets,
    en: &Enemy,
    t: &Transform,
    rig: &Rig,
    gts: &Query<&GlobalTransform>,
    parts: &Query<&Part>,
    max: usize,
) {
    let asset = match en.kind {
        Kind::Goblin => &assets.goblin,
        Kind::Brute => &assets.brute,
        Kind::Troll => &assets.troll,
    };
    let total: usize = asset.parts.iter().map(|p| p.cubes.len()).sum();
    let stride = (total / max.max(1)).max(1);
    let size = asset.data.scale * (stride as f32).cbrt() * 1.05;
    let center = t.translation + Vec3::Y * en.height * 0.5;
    let mut ents = vec![rig.torso];
    ents.extend([rig.head, rig.leg_l, rig.leg_r, rig.hand_l, rig.hand_r, rig.weapon].into_iter().flatten());
    let mut n = 0usize;
    for e in ents {
        let (Ok(gt), Ok(part)) = (gts.get(e), parts.get(e)) else { continue };
        let Some(pa) = asset.parts.get(part.index) else { continue };
        for (local, c) in pa.cubes.iter() {
            n += 1;
            if n % stride != 0 {
                continue;
            }
            let w = gt.transform_point(*local);
            let out = (w - center).normalize_or_zero();
            let vel = out * (1.5 + fastrand::f32() * 3.5)
                + en.last_hit_dir * (2.0 + fastrand::f32() * 3.5)
                + Vec3::Y * (2.0 + fastrand::f32() * 4.5);
            let m = fx.color(materials, *c);
            spawn_cube(commands, fx, m, w, vel, size, 2.2 + fastrand::f32() * 1.6, true);
        }
    }
    sparks(commands, fx, center, en.last_hit_dir, 30, true);
}

/// Поза атаки гоблина: (наклон тела, смещение и поворот правой кисти).
fn goblin_pose(en: &Enemy, cfg: &EnemyAttack) -> Option<(f32, Vec3, f32)> {
    let sm = |u: f32| {
        let u = u.clamp(0.0, 1.0);
        u * u * (3.0 - 2.0 * u)
    };
    let (wind_lean, wind_off, wind_rot) = (-0.35, Vec3::new(0.0, 0.22, -0.12), -1.3);
    let (hit_lean, hit_off, hit_rot) = (0.4, Vec3::new(0.0, 0.05, 0.38), 1.5);
    let lerp = |a: f32, b: f32, u: f32| a + (b - a) * u;
    match en.atk {
        Atk::Idle => None,
        Atk::Windup => {
            let u = sm(en.atk_t / cfg.windup);
            // мелкая дрожь в конце замаха — «сейчас ударит»
            let shake = if u > 0.7 { (en.atk_t * 60.0).sin() * 0.03 } else { 0.0 };
            Some((wind_lean * u, wind_off * u, wind_rot * u + shake))
        }
        Atk::Strike => {
            let u = (en.atk_t / cfg.strike).clamp(0.0, 1.0);
            let u = u * u * 0.6 + u * 0.4;
            Some((lerp(wind_lean, hit_lean, u), wind_off.lerp(hit_off, u), lerp(wind_rot, hit_rot, u)))
        }
        Atk::Recover => {
            let u = sm(en.atk_t / cfg.recover);
            Some((hit_lean * (1.0 - u), hit_off * (1.0 - u), hit_rot * (1.0 - u)))
        }
    }
}

/// Поза тролля в приёме.
struct TrollPose {
    lean: f32,
    twist: f32,
    roll: f32,
    lift: f32,
    arm_r: Quat,
    arm_l: Quat,
    legs: (Quat, Quat),
    head: Quat,
}

/// Поворот руки тролля вокруг плеча в вертикальной плоскости. Дубина в модели лежит в кулаке
/// «вперёд», поэтому её направление = (0, −sin a, cos a): a = −2.3 — рука вперёд-вверх, дубина
/// над головой назад; a = 0.35 — дубина вперёд-вниз, в землю.
fn arm_up(a: f32) -> Quat {
    Quat::from_rotation_x(a)
}

/// Дубина горизонтально в направлении ψ (0 — вперёд, ±π/2 — в стороны), рука чуть отведена наружу.
fn club_out(side: f32, psi: f32, raise: f32) -> Quat {
    Quat::from_rotation_y(psi) * Quat::from_rotation_z(side * raise)
}

/// Рука вытянута горизонтально в свою сторону (side = ±1 — где плечо по X), затем повёрнута вокруг
/// вертикали на `yaw`; `droop` — насколько ниже горизонта.
fn arm_out(side: f32, yaw: f32, droop: f32) -> Quat {
    Quat::from_rotation_y(yaw) * Quat::from_rotation_z(side * (std::f32::consts::FRAC_PI_2 - droop))
}

fn troll_pose(en: &Enemy, m: &TrollMoves, side_r: f32, time: f32) -> Option<TrollPose> {
    let sm = |u: f32| {
        let u = u.clamp(0.0, 1.0);
        u * u * (3.0 - 2.0 * u)
    };
    let cfg = en.mv.cfg(m);
    let side_l = -side_r;
    let brace = (Quat::from_rotation_x(-0.3) * Quat::from_rotation_z(-0.12), Quat::from_rotation_x(0.25) * Quat::from_rotation_z(0.12));
    let id = Quat::IDENTITY;
    let rest = TrollPose { lean: 0.0, twist: 0.0, roll: 0.0, lift: 0.0, arm_r: id, arm_l: id, legs: (id, id), head: id };
    if en.atk == Atk::Idle {
        return None;
    }
    let (u, phase) = match en.atk {
        Atk::Windup => (en.atk_t / cfg.windup, 0),
        Atk::Strike => (en.atk_t / cfg.strike, 1),
        _ => (en.atk_t / cfg.recover, 2),
    };
    let u = u.clamp(0.0, 1.0);
    // дрожь перед ударом
    let tremble = if phase == 0 && u > 0.75 { (en.atk_t * 55.0).sin() * 0.04 } else { 0.0 };
    let p = match en.mv {
        Move::Smash => {
            // дубина высоко над головой → со всего маху в землю
            let (up_wind, up_hit) = (-2.3, 0.4);
            match phase {
                0 => {
                    let k = sm(u);
                    TrollPose {
                        lean: -0.35 * k,
                        lift: 0.06 * k,
                        // угол больше π — интерполируем сам угол, не кватернион (иначе рука уйдёт назад)
                        arm_r: arm_up((up_wind + tremble) * k),
                        arm_l: arm_up((up_wind + 0.25) * k),
                        legs: brace,
                        head: Quat::from_rotation_x(-0.2 * k),
                        ..rest
                    }
                }
                1 => {
                    let k = u * u;
                    TrollPose {
                        lean: -0.35 + 0.9 * k,
                        lift: 0.06 - 0.3 * k,
                        arm_r: arm_up(up_wind + (up_hit - up_wind) * k),
                        arm_l: arm_up(up_wind + 0.25 + (up_hit - up_wind - 0.15) * k),
                        legs: brace,
                        ..rest
                    }
                }
                _ => {
                    // дубина лежит на земле, потом тролль медленно выпрямляется
                    let k = sm((u - 0.45) / 0.55);
                    TrollPose {
                        lean: 0.55 * (1.0 - k),
                        lift: -0.24 * (1.0 - k),
                        arm_r: arm_up(up_hit).slerp(id, k),
                        arm_l: arm_up(up_hit + 0.15).slerp(id, k),
                        legs: brace,
                        ..rest
                    }
                }
            }
        }
        Move::Sweep => {
            // низкий размах: дубина заведена далеко назад-вбок → проходит дугой перед собой
            let back = side_r * (std::f32::consts::FRAC_PI_2 + 0.9);
            let end = -side_r * (std::f32::consts::FRAC_PI_2 + 0.6);
            let droop = 0.35;
            match phase {
                0 => {
                    let k = sm(u);
                    TrollPose {
                        twist: side_r * 0.55 * k,
                        lean: 0.15 * k,
                        lift: -0.12 * k,
                        arm_r: club_out(side_r, (back + tremble) * k, droop * k),
                        arm_l: id.slerp(arm_up(-0.6), k),
                        legs: brace,
                        ..rest
                    }
                }
                1 => {
                    let k = 1.0 - (1.0 - u).powi(2);
                    TrollPose {
                        twist: side_r * 0.55 + (-side_r * 0.7 - side_r * 0.55) * k,
                        lean: 0.15 + 0.1 * k,
                        lift: -0.12,
                        arm_r: club_out(side_r, back + (end - back) * k, droop),
                        arm_l: arm_up(-0.6),
                        legs: brace,
                        ..rest
                    }
                }
                _ => {
                    let k = sm(u);
                    TrollPose {
                        twist: -side_r * 0.7 * (1.0 - k),
                        lean: 0.25 * (1.0 - k),
                        lift: -0.12 * (1.0 - k),
                        arm_r: club_out(side_r, end, droop).slerp(id, k),
                        arm_l: arm_up(-0.6).slerp(id, k),
                        legs: brace,
                        ..rest
                    }
                }
            }
        }
        Move::Spin => match phase {
            0 => {
                // присел, корпус и дубина заведены назад
                let k = sm(u);
                TrollPose {
                    twist: side_r * 0.9 * k,
                    lean: 0.2 * k,
                    lift: -0.22 * k,
                    arm_r: club_out(side_r, side_r * (std::f32::consts::FRAC_PI_2 + 0.9) * k + tremble, 0.4 * k),
                    arm_l: id.slerp(arm_out(side_l, side_r * 0.5, 0.3), k),
                    legs: brace,
                    ..rest
                }
            }
            1 => {
                // руки в стороны, тело наклонено наружу от скорости
                let k = sm(u * 6.0);
                TrollPose {
                    twist: side_r * 0.9 * (1.0 - k),
                    lean: 0.1,
                    roll: 0.08 * (time * 9.0).sin(),
                    lift: -0.1,
                    arm_r: club_out(side_r, side_r * std::f32::consts::FRAC_PI_2, 0.6),
                    arm_l: arm_out(side_l, 0.0, 0.2),
                    legs: (Quat::from_rotation_z(-0.25), Quat::from_rotation_z(0.25)),
                    head: Quat::from_rotation_x(-0.15),
                    ..rest
                }
            }
            _ => {
                // голова кругом: качается, руки болтаются
                let w = (1.0 - sm(u)).max(0.0);
                let s = (time * 6.5).sin();
                TrollPose {
                    lean: 0.12 * (time * 4.0).sin() * w + 0.15 * w,
                    roll: 0.2 * s * w,
                    arm_r: Quat::from_rotation_z(0.35 * s * w) * arm_up(-0.2 * w),
                    arm_l: Quat::from_rotation_z(-0.35 * s * w),
                    legs: (Quat::from_rotation_z(-0.15 * w), Quat::from_rotation_z(0.15 * w)),
                    head: Quat::from_rotation_z(0.35 * (time * 5.0).cos() * w) * Quat::from_rotation_x(0.3 * w),
                    ..rest
                }
            }
        },
        Move::Leap => match phase {
            0 => {
                let k = sm(u);
                TrollPose {
                    lean: 0.45 * k,
                    lift: -0.4 * k,
                    arm_r: id.slerp(arm_up(0.9 + tremble), k),
                    arm_l: id.slerp(arm_up(0.9), k),
                    legs: (Quat::from_rotation_x(-0.6 * k), Quat::from_rotation_x(-0.5 * k)),
                    ..rest
                }
            }
            1 => {
                // в полёте дубина над головой; в последней трети — удар вниз
                let slam = sm((u - 0.72) / 0.28);
                let up = -2.3 + (2.3 + 0.4) * slam;
                TrollPose {
                    lean: -0.25 + 0.8 * slam,
                    arm_r: arm_up(up),
                    arm_l: arm_up(up + 0.25),
                    legs: (Quat::from_rotation_x(-0.7 + 0.5 * slam), Quat::from_rotation_x(0.5 - 0.3 * slam)),
                    ..rest
                }
            }
            _ => {
                // застрял: дубина в земле, выдёргивает
                let k = sm((u - 0.5) / 0.5);
                TrollPose {
                    lean: 0.55 * (1.0 - k),
                    lift: -0.3 * (1.0 - k),
                    arm_r: arm_up(0.4 + 0.15 * (en.atk_t * 12.0).sin() * (1.0 - k)).slerp(id, k),
                    arm_l: arm_up(0.3).slerp(id, k),
                    legs: brace,
                    ..rest
                }
            }
        },
    };
    Some(p)
}

fn animate(
    tuning: Res<Tuning>,
    time: Res<Time>,
    q: Query<(&Enemy, &Rig)>,
    mut parts: Query<(&Part, &mut Transform)>,
) {
    let now = time.elapsed_secs();
    for (en, rig) in &q {
        let s = (Vec2::new(en.vel.x, en.vel.z).length() / en.speed.max(0.1)).min(1.3);
        let sw = en.phase.sin();
        let troll = en.kind == Kind::Troll;
        let amp = if troll { 0.35 } else { 0.8 };
        let st = en.stagger.clamp(0.0, 0.45);
        // оглушённый гоблин качается из стороны в сторону
        let wob = if !troll && en.dizzy > 0.0 { (now * 7.0 + en.phase).sin() * 0.22 } else { 0.0 };
        let side_r = rig
            .hand_r
            .and_then(|e| parts.get(e).ok())
            .map(|(p, _)| p.rest.x.signum())
            .unwrap_or(-1.0);
        let mut set = |e: Option<Entity>, off: Vec3, rot: Quat| {
            if let Some(e) = e {
                if let Ok((part, mut t)) = parts.get_mut(e) {
                    t.translation = part.rest + off;
                    t.rotation = rot;
                }
            }
        };
        let bob = sw.abs() * if troll { 0.12 } else { 0.06 } * s;
        if troll {
            if let Some(p) = troll_pose(en, &tuning.troll_moves, side_r, now) {
                set(
                    Some(rig.body),
                    Vec3::Y * p.lift,
                    Quat::from_rotation_y(p.twist) * Quat::from_rotation_x(p.lean - st * 0.3) * Quat::from_rotation_z(p.roll),
                );
                set(rig.leg_l, Vec3::ZERO, p.legs.0);
                set(rig.leg_r, Vec3::ZERO, p.legs.1);
                // предплечье крутится вокруг плеча (выше его верхушки), а не вокруг локтя
                let sh = Vec3::Y * 0.6;
                set(rig.hand_r, sh - p.arm_r * sh, p.arm_r);
                set(rig.hand_l, sh - p.arm_l * sh, p.arm_l);
                set(rig.head, Vec3::ZERO, p.head);
                continue;
            }
        }
        let cfg = if en.kind == Kind::Brute { &tuning.brute_attack } else { &tuning.goblin_attack };
        let pose = if troll { None } else { goblin_pose(en, cfg) };
        let lean = pose.map(|p| p.0).unwrap_or(0.0);
        set(
            Some(rig.body),
            Vec3::Y * bob,
            Quat::from_rotation_x(lean - st * 0.9) * Quat::from_rotation_z(sw * 0.05 * s + wob),
        );
        if pose.is_some() {
            // стойка: ноги врозь
            set(rig.leg_l, Vec3::ZERO, Quat::from_rotation_x(-0.35));
            set(rig.leg_r, Vec3::ZERO, Quat::from_rotation_x(0.3));
        } else {
            set(rig.leg_l, Vec3::ZERO, Quat::from_rotation_x(-amp * sw * s));
            set(rig.leg_r, Vec3::ZERO, Quat::from_rotation_x(amp * sw * s));
        }
        let hs = if troll { 0.25 } else { 0.12 };
        match pose {
            Some((_, off, rot)) => {
                set(rig.hand_l, Vec3::new(0.0, 0.05, 0.1), Quat::IDENTITY);
                set(rig.hand_r, off, Quat::from_rotation_x(rot));
            }
            None => {
                set(rig.hand_l, Vec3::new(0.0, st * 0.3, -hs * sw * s), Quat::IDENTITY);
                set(rig.hand_r, Vec3::new(0.0, st * 0.3, hs * sw * s), Quat::IDENTITY);
            }
        }
        set(rig.head, Vec3::ZERO, Quat::from_rotation_x(-st * 0.6) * Quat::from_rotation_z(wob * 1.4));
    }
}

fn flash(q: Query<&Enemy>, time: Res<Time>, mut materials: ResMut<Assets<StandardMaterial>>) {
    let now = time.elapsed_secs();
    for en in &q {
        if let Some(mut m) = materials.get_mut(&en.mat) {
            let k = (en.flash / 0.12).clamp(0.0, 1.0);
            // замах подсвечивается тёплым мерцанием — игрок читает «сейчас ударит»
            let w = if en.atk == Atk::Windup { 0.55 + 0.45 * (en.atk_t * 28.0).sin() } else { 0.0 };
            let (wr, wg, wb) = if en.kind == Kind::Troll { (0.35, 0.08, 0.01) } else { (1.4, 1.0, 0.08) };
            // открыт для урона — мягкое оранжевое мерцание
            let v = if en.vuln > 0.0 { 0.25 + 0.2 * (now * 10.0).sin() } else { 0.0 };
            m.emissive = LinearRgba::rgb(
                5.0 * k + wr * w + 0.9 * v,
                5.0 * k + wg * w + 0.45 * v,
                5.0 * k + wb * w + 0.05 * v,
            );
        }
    }
}

#[allow(clippy::too_many_arguments)]
fn respawn(
    mut commands: Commands,
    time: Res<Time>,
    keys: Res<ButtonInput<KeyCode>>,
    mut respawns: ResMut<Respawns>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    assets: Res<EnemyAssets>,
    arena: Res<Terrain>,
    tuning: Res<Tuning>,
    fx: Res<FxAssets>,
    player: Query<&Transform, With<Player>>,
    mut enemies: Query<&mut Enemy>,
    mut events: MessageWriter<GameEvent>,
) {
    let dt = time.delta_secs();
    for mut en in &mut enemies {
        en.flash -= dt;
    }
    let ppos = player.single().map(|t| t.translation).unwrap_or(Vec3::ZERO);
    if keys.just_pressed(KeyCode::KeyR) {
        for r in respawns.0.iter_mut() {
            r.0 = 0.0;
        }
    }
    let mut ready = Vec::new();
    respawns.0.retain_mut(|(t, k)| {
        *t -= dt;
        if *t <= 0.0 {
            ready.push(*k);
            false
        } else {
            true
        }
    });
    for k in ready {
        let a = fastrand::f32() * std::f32::consts::TAU;
        let r = if k == Kind::Troll { 10.0 } else { 7.0 + fastrand::f32() * 3.0 };
        let p = Vec2::new(ppos.x, ppos.z) + Vec2::new(a.cos(), a.sin()) * r;
        spawn_enemy(&mut commands, &mut materials, &assets, &arena, &tuning, k, p);
        let g = Vec3::new(p.x, arena.ground(p.x, p.y), p.y);
        events.write(GameEvent::Spawn { kind: k, pos: g });
        let white = fx.spark.clone();
        for _ in 0..18 {
            let v = Vec3::new(fastrand::f32() - 0.5, fastrand::f32() * 1.5, fastrand::f32() - 0.5) * 5.0;
            spawn_cube(&mut commands, &fx, white.clone(), g + Vec3::Y * 0.4, v, 0.08, 0.5, false);
        }
    }
}

fn hp_bars(
    mut commands: Commands,
    cam: Query<(&Camera, &GlobalTransform), With<Camera3d>>,
    mut enemies: Query<(Entity, &mut Enemy, &Transform)>,
    mut bars: Query<(Entity, &HpBar, &mut Node), Without<HpFill>>,
    mut fills: Query<&mut Node, With<HpFill>>,
) {
    let Ok((camera, cam_t)) = cam.single() else { return };
    for (e, mut en, _) in &mut enemies {
        if en.bar.is_none() && en.hp < en.max_hp {
            let w = match en.kind { Kind::Troll => 120.0, Kind::Brute => 80.0, Kind::Goblin => 56.0 };
            let fill = commands
                .spawn((
                    Node { width: Val::Percent(100.0), height: Val::Percent(100.0), ..default() },
                    BackgroundColor(Color::srgb(0.85, 0.2, 0.18)),
                    HpFill,
                ))
                .id();
            let bar = commands
                .spawn((
                    Node {
                        position_type: PositionType::Absolute,
                        width: Val::Px(w),
                        height: Val::Px(7.0),
                        padding: UiRect::all(Val::Px(1.0)),
                        ..default()
                    },
                    BackgroundColor(Color::srgba(0.05, 0.05, 0.07, 0.8)),
                    HpBar { enemy: e, fill },
                ))
                .add_child(fill)
                .id();
            en.bar = Some(bar);
        }
    }
    for (b, bar, mut node) in &mut bars {
        let Ok((_, en, t)) = enemies.get(bar.enemy) else {
            commands.entity(b).despawn();
            continue;
        };
        let w = match en.kind { Kind::Troll => 120.0, Kind::Brute => 80.0, Kind::Goblin => 56.0 };
        if let Ok(p) = camera.world_to_viewport(cam_t, t.translation + Vec3::Y * (en.height + 0.35)) {
            node.left = Val::Px(p.x - w * 0.5);
            node.top = Val::Px(p.y);
        }
        if let Ok(mut f) = fills.get_mut(bar.fill) {
            f.width = Val::Percent((en.hp / en.max_hp * 100.0).max(0.0));
        }
    }
}

#[derive(Component)]
struct HpFill;
