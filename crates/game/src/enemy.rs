//! Враги для тренировочной арены: гоблины и тролль. Идут к герою и атакуют
//! (замах-телеграф → удар → восстановление), получают удары (вспышка, отброс, цифры урона),
//! при смерти разлетаются на свои воксели.

use bevy::prelude::*;

use crate::arena::Arena;
use crate::events::GameEvent;
use crate::fx::{damage_number, shockwave, sparks, spawn_cube, FxAssets, HitStop, Trauma};
use crate::hud::Combo;
use crate::model::{load_json, spawn_parts, vox_material, ModelAsset, ModelData, Part};
use crate::player::{HeroDamage, Player, Rig, Strike};
use crate::tuning::{EnemyAttack, Tuning};

pub fn plugin(app: &mut App) {
    app.init_resource::<Respawns>()
        .add_systems(Startup, setup)
        .add_systems(
            Update,
            (ai, attack, combat, animate, flash, respawn, hp_bars)
                .chain()
                .after(crate::player::PlayerSet),
        );
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Kind {
    Goblin,
    Troll,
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
}

/// Меши кругов-предупреждений.
#[derive(Resource)]
struct TelegraphAssets {
    disc: Handle<Mesh>,
    ring: Handle<Mesh>,
}

#[derive(Component)]
struct Telegraph {
    t: f32,
    dur: f32,
    radius: f32,
    ring: bool,
}

#[derive(Resource)]
struct EnemyAssets {
    goblin: ModelAsset,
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
    arena: Res<Arena>,
    tuning: Res<Tuning>,
) {
    let goblin = ModelAsset::new(load_json::<ModelData>("goblin.json"), &mut meshes);
    let troll = ModelAsset::new(load_json::<ModelData>("troll.json"), &mut meshes);
    let assets = EnemyAssets { goblin, troll };
    commands.insert_resource(TelegraphAssets {
        disc: meshes.add(Circle::new(1.0)),
        ring: meshes.add(Annulus::new(0.9, 1.0)),
    });
    for i in 0..tuning.goblin_count {
        let a = i as f32 / tuning.goblin_count as f32 * std::f32::consts::TAU;
        let p = Vec2::new(a.cos(), a.sin()) * (6.0 + (i % 2) as f32 * 2.5);
        spawn_enemy(&mut commands, &mut materials, &assets, &arena, &tuning, Kind::Goblin, p);
    }
    spawn_enemy(&mut commands, &mut materials, &assets, &arena, &tuning, Kind::Troll, Vec2::new(0.0, 10.0));
    commands.insert_resource(assets);
}

fn spawn_enemy(
    commands: &mut Commands,
    materials: &mut Assets<StandardMaterial>,
    assets: &EnemyAssets,
    arena: &Arena,
    tuning: &Tuning,
    kind: Kind,
    at: Vec2,
) -> Entity {
    let (asset, hp, radius, mass, speed) = match kind {
        Kind::Goblin => (&assets.goblin, tuning.goblin_hp, 0.45, 1.0, tuning.goblin_speed),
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
            atk_cd: 1.0 + fastrand::f32() * 1.5,
            atk_dir: Vec3::Z,
            atk_hit: false,
            atk_center: Vec3::ZERO,
            telegraph: Vec::new(),
        },
    ));
    e
}

fn ai(
    time: Res<Time>,
    arena: Res<Arena>,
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
        let to = pt.translation - t.translation;
        let flat = Vec3::new(to.x, 0.0, to.z);
        let dist = flat.length();
        en.stagger -= dt;
        let stop = en.radius + 1.0;
        if en.stagger <= 0.0 && en.on_ground && en.atk == Atk::Idle {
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
        en.phase += hs * dt * if en.kind == Kind::Troll { 1.2 } else { 3.2 };
    }
}

fn attack_cfg(tuning: &Tuning, kind: Kind) -> &EnemyAttack {
    match kind {
        Kind::Goblin => &tuning.goblin_attack,
        Kind::Troll => &tuning.troll_attack,
    }
}

fn clear_telegraph(commands: &mut Commands, en: &mut Enemy) {
    for e in en.telegraph.drain(..) {
        commands.entity(e).despawn();
    }
}

/// Атаки врагов: замах с телеграфом → удар → восстановление. Удар по герою — сообщением HeroDamage.
#[allow(clippy::too_many_arguments)]
fn attack(
    mut commands: Commands,
    time: Res<Time>,
    tuning: Res<Tuning>,
    arena: Res<Arena>,
    tel: Res<TelegraphAssets>,
    mut fx: ResMut<FxAssets>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    mut trauma: ResMut<Trauma>,
    mut events: MessageWriter<GameEvent>,
    mut damage: MessageWriter<HeroDamage>,
    player: Query<(&Transform, &Player), Without<Enemy>>,
    mut q: Query<(&mut Enemy, &Transform)>,
    mut tels: Query<(&mut Telegraph, &mut Transform, &MeshMaterial3d<StandardMaterial>), (Without<Enemy>, Without<Player>)>,
) {
    let dt = time.delta_secs();
    let Ok((pt, pl)) = player.single() else { return };
    let hero_dead = pl.dead > 0.0;
    let hero = pt.translation;
    let mut attackers = q
        .iter()
        .filter(|(en, _)| en.kind == Kind::Goblin && matches!(en.atk, Atk::Windup | Atk::Strike))
        .count();
    for (mut en, t) in &mut q {
        let cfg = attack_cfg(&tuning, en.kind).clone();
        en.atk_cd -= dt;
        let to = hero - t.translation;
        let flat = Vec3::new(to.x, 0.0, to.z);
        let dist = flat.length();
        let dir_to = if dist > 1e-3 { flat / dist } else { en.atk_dir };
        let goblin = en.kind == Kind::Goblin;
        match en.atk {
            Atk::Idle => {
                let slot = !goblin || attackers < tuning.goblin_max_attackers;
                if !hero_dead && slot && en.atk_cd <= 0.0 && en.stagger <= 0.0 && en.on_ground && dist <= cfg.range {
                    en.atk = Atk::Windup;
                    en.atk_t = 0.0;
                    en.atk_dir = dir_to;
                    en.atk_hit = false;
                    if goblin {
                        attackers += 1;
                    }
                    events.write(GameEvent::EnemyWindup { kind: en.kind, pos: t.translation });
                    if cfg.radius > 0.0 {
                        // круг-предупреждение там, куда придётся удар
                        let c = t.translation + dir_to * cfg.ahead;
                        let c = Vec3::new(c.x, arena.ground(c.x, c.z) + 0.04, c.z);
                        en.atk_center = c;
                        for ring in [false, true] {
                            let mat = materials.add(StandardMaterial {
                                base_color: Color::LinearRgba(LinearRgba::new(2.2, 0.25, 0.12, 0.0)),
                                unlit: true,
                                alpha_mode: AlphaMode::Blend,
                                double_sided: true,
                                cull_mode: None,
                                ..default()
                            });
                            let e = commands
                                .spawn((
                                    Mesh3d(if ring { tel.ring.clone() } else { tel.disc.clone() }),
                                    MeshMaterial3d(mat),
                                    Transform::from_translation(c + Vec3::Y * if ring { 0.02 } else { 0.0 })
                                        .with_rotation(Quat::from_rotation_x(-std::f32::consts::FRAC_PI_2))
                                        .with_scale(Vec3::splat(0.01)),
                                    Telegraph { t: 0.0, dur: cfg.windup, radius: cfg.radius, ring },
                                ))
                                .id();
                            en.telegraph.push(e);
                        }
                    }
                }
            }
            Atk::Windup => {
                en.atk_t += dt;
                // гоблина можно сбить с замаха ударом — награда за напор
                if hero_dead || (goblin && en.stagger > 0.0) {
                    en.atk = Atk::Idle;
                    en.atk_cd = if hero_dead { 2.0 } else { cfg.cooldown * 0.6 };
                    clear_telegraph(&mut commands, &mut en);
                    continue;
                }
                if goblin {
                    let k = (3.0 * dt).min(1.0);
                    en.atk_dir = en.atk_dir.lerp(dir_to, k).normalize_or_zero();
                    en.yaw = en.atk_dir.x.atan2(en.atk_dir.z);
                }
                if en.atk_t >= cfg.windup {
                    en.atk = Atk::Strike;
                    en.atk_t = 0.0;
                    events.write(GameEvent::EnemyStrike { kind: en.kind, pos: t.translation });
                    if cfg.lunge > 0.0 {
                        let v = en.atk_dir * cfg.lunge;
                        en.vel.x = v.x;
                        en.vel.z = v.z;
                    }
                }
            }
            Atk::Strike => {
                en.atk_t += dt;
                let hit_at = if goblin { cfg.strike * 0.5 } else { cfg.strike };
                if !en.atk_hit && en.atk_t >= hit_at {
                    en.atk_hit = true;
                    if cfg.radius > 0.0 {
                        // тролль: дубина о землю
                        let c = en.atk_center;
                        shockwave(&mut commands, &fx, &mut materials, c, cfg.radius * 1.15);
                        events.write(GameEvent::Slam { pos: c });
                        let dust = fx.color(&mut materials, [140, 110, 78]);
                        for i in 0..34 {
                            let ang = i as f32 / 34.0 * std::f32::consts::TAU;
                            let d = Vec3::new(ang.cos(), 0.0, ang.sin());
                            spawn_cube(&mut commands, &fx, dust.clone(), c + d * 0.8 + Vec3::Y * 0.1,
                                d * (5.0 + fastrand::f32() * 4.0) + Vec3::Y * (3.0 + fastrand::f32() * 4.0),
                                0.14 + fastrand::f32() * 0.12, 0.9, true);
                        }
                        trauma.0 = (trauma.0 + 0.75).min(1.0);
                        clear_telegraph(&mut commands, &mut en);
                        let d = Vec2::new(hero.x - c.x, hero.z - c.z);
                        if !hero_dead && d.length() <= cfg.radius + 0.3 {
                            let dir = Vec3::new(d.x, 0.0, d.y).normalize_or(en.atk_dir);
                            damage.write(HeroDamage {
                                amount: cfg.damage * (0.9 + fastrand::f32() * 0.2),
                                dir,
                                knockback: cfg.knockback,
                                lift: cfg.lift,
                            });
                        }
                    } else {
                        let ok = dist <= cfg.range + 0.4
                            && dir_to.dot(en.atk_dir) >= (cfg.arc_deg.to_radians() * 0.5).cos();
                        if !hero_dead && ok {
                            damage.write(HeroDamage {
                                amount: cfg.damage * (0.9 + fastrand::f32() * 0.2),
                                dir: dir_to,
                                knockback: cfg.knockback,
                                lift: cfg.lift,
                            });
                        }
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
    // круги-предупреждения: растут к моменту удара и пульсируют
    for (mut tg, mut tr, mat) in &mut tels {
        tg.t += dt;
        let k = (tg.t / tg.dur).clamp(0.0, 1.0);
        let pulse = 0.5 + 0.5 * (tg.t * 16.0).sin();
        let (r, a) = if tg.ring {
            (tg.radius, 0.55 + 0.35 * pulse)
        } else {
            (tg.radius * (0.15 + 0.85 * k), 0.16 + 0.16 * k + 0.08 * pulse)
        };
        tr.scale = Vec3::new(r, r, 1.0);
        if let Some(mut m) = materials.get_mut(&mat.0) {
            m.base_color = Color::LinearRgba(LinearRgba::new(2.2, 0.25, 0.12, a));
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
    arena: Res<Arena>,
    mut events: MessageWriter<GameEvent>,
) {
    for s in strikes.read() {
        let a = &tuning.attacks[s.attack];
        let slam = a.slam_radius > 0.0;
        let center = if slam { s.origin + s.forward * 1.2 } else { s.origin };
        if slam {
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
            let dir = if dist > 1e-3 { flat / dist } else { s.forward };
            if !slam && dist > 0.6 {
                let cos = dir.dot(s.forward);
                if cos < (a.arc_deg.to_radians() * 0.5).cos() {
                    continue;
                }
            }
            hits += 1;
            let crit = fastrand::f32() < tuning.crit_chance;
            let dmg = a.damage * (if crit { tuning.crit_mult } else { 1.0 }) * (0.9 + fastrand::f32() * 0.2);
            en.hp -= dmg;
            let kb = a.knockback * (if crit { 1.4 } else { 1.0 }) / en.mass;
            let lift = Vec3::Y * a.lift / en.mass.sqrt();
            en.vel += dir * kb + lift;
            en.on_ground = false;
            en.stagger = if en.kind == Kind::Troll { 0.15 } else { 0.45 };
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

fn assets_color(_assets: &EnemyAssets, kind: Kind) -> [i32; 3] {
    match kind {
        Kind::Goblin => [138, 154, 60],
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

/// Поза атаки: (наклон тела, смещение и поворот правой руки, поворот левой руки).
fn attack_pose(en: &Enemy, cfg: &EnemyAttack) -> Option<(f32, Vec3, f32, f32)> {
    let sm = |u: f32| {
        let u = u.clamp(0.0, 1.0);
        u * u * (3.0 - 2.0 * u)
    };
    let troll = en.kind == Kind::Troll;
    // ключевые позы: замах и удар
    let (wind_lean, wind_off, wind_rot, wind_l) = if troll {
        (-0.25, Vec3::new(0.0, 0.05, 0.0), 2.6, 2.2)
    } else {
        (-0.35, Vec3::new(0.0, 0.22, -0.12), -1.3, 0.0)
    };
    let (hit_lean, hit_off, hit_rot, hit_l) = if troll {
        (0.35, Vec3::new(0.0, -0.05, 0.1), -0.9, -0.7)
    } else {
        (0.4, Vec3::new(0.0, 0.05, 0.38), 1.5, 0.0)
    };
    let lerp = |a: f32, b: f32, u: f32| a + (b - a) * u;
    match en.atk {
        Atk::Idle => None,
        Atk::Windup => {
            let u = sm(en.atk_t / cfg.windup);
            // мелкая дрожь в конце замаха — «сейчас ударит»
            let shake = if u > 0.7 { (en.atk_t * 60.0).sin() * 0.03 } else { 0.0 };
            Some((wind_lean * u, wind_off * u, wind_rot * u + shake, wind_l * u))
        }
        Atk::Strike => {
            let u = (en.atk_t / cfg.strike).clamp(0.0, 1.0);
            let u = if troll { u * u } else { u * u * 0.6 + u * 0.4 };
            Some((lerp(wind_lean, hit_lean, u), wind_off.lerp(hit_off, u), lerp(wind_rot, hit_rot, u), lerp(wind_l, hit_l, u)))
        }
        Atk::Recover => {
            let u = sm(en.atk_t / cfg.recover);
            Some((hit_lean * (1.0 - u), hit_off * (1.0 - u), hit_rot * (1.0 - u), hit_l * (1.0 - u)))
        }
    }
}

fn animate(tuning: Res<Tuning>, q: Query<(&Enemy, &Rig)>, mut parts: Query<(&Part, &mut Transform)>) {
    for (en, rig) in &q {
        let pose = attack_pose(en, attack_cfg(&tuning, en.kind));
        let s = (Vec2::new(en.vel.x, en.vel.z).length() / en.speed.max(0.1)).min(1.3);
        let sw = en.phase.sin();
        let troll = en.kind == Kind::Troll;
        let amp = if troll { 0.35 } else { 0.8 };
        let st = en.stagger.max(0.0);
        let mut set = |e: Option<Entity>, off: Vec3, rot: Quat| {
            if let Some(e) = e {
                if let Ok((part, mut t)) = parts.get_mut(e) {
                    t.translation = part.rest + off;
                    t.rotation = rot;
                }
            }
        };
        let bob = sw.abs() * if troll { 0.12 } else { 0.06 } * s;
        let lean = pose.map(|p| p.0).unwrap_or(0.0);
        set(
            Some(rig.body),
            Vec3::Y * bob,
            Quat::from_rotation_x(lean - st * 0.9) * Quat::from_rotation_z(sw * 0.05 * s),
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
            Some((_, off, rot, lrot)) => {
                if troll {
                    set(rig.hand_l, Vec3::ZERO, Quat::from_rotation_x(lrot));
                } else {
                    set(rig.hand_l, Vec3::new(0.0, 0.05, 0.1), Quat::IDENTITY);
                }
                set(rig.hand_r, off, Quat::from_rotation_x(rot));
            }
            None => {
                set(rig.hand_l, Vec3::new(0.0, st * 0.3, -hs * sw * s), Quat::IDENTITY);
                set(rig.hand_r, Vec3::new(0.0, st * 0.3, hs * sw * s), Quat::IDENTITY);
            }
        }
        set(rig.head, Vec3::ZERO, Quat::from_rotation_x(-st * 0.6));
    }
}

fn flash(q: Query<&Enemy>, mut materials: ResMut<Assets<StandardMaterial>>) {
    for en in &q {
        if let Some(mut m) = materials.get_mut(&en.mat) {
            let k = (en.flash / 0.12).clamp(0.0, 1.0);
            // замах подсвечивается тёплым мерцанием — игрок читает «сейчас ударит»
            let w = if en.atk == Atk::Windup { 0.55 + 0.45 * (en.atk_t * 28.0).sin() } else { 0.0 };
            let (wr, wg, wb) = if en.kind == Kind::Troll { (0.28, 0.07, 0.01) } else { (1.4, 1.0, 0.08) };
            m.emissive = LinearRgba::rgb(5.0 * k + wr * w, 5.0 * k + wg * w, 5.0 * k + wb * w);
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
    arena: Res<Arena>,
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
        let p = p.clamp(-arena.half + Vec2::splat(6.0), arena.half - Vec2::splat(6.0));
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
            let w = if en.kind == Kind::Troll { 120.0 } else { 56.0 };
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
        let w = if en.kind == Kind::Troll { 120.0 } else { 56.0 };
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
