//! Интерфейс тренировочной арены: подсказка по управлению, счётчик комбо,
//! здоровье героя (с «призрачной» полосой), мана, текущее оружие и красная вспышка по краям
//! экрана при уроне.

use bevy::prelude::*;
use bevy::ui::{ColorStop, RadialGradient, RadialGradientShape, UiPosition};

use crate::fx::FxAssets;
use crate::player::{HurtFlash, Player};
use crate::tuning::Tuning;

pub fn plugin(app: &mut App) {
    app.init_resource::<Combo>()
        .add_systems(Startup, setup)
        .add_systems(Update, (combo_text, hp_bar, mana_bar, vignette));
}

#[derive(Component)]
struct HpFill;

#[derive(Component)]
struct HpGhost {
    value: f32,
    hold: f32,
    last: f32,
}

#[derive(Component)]
struct HpText;

#[derive(Component)]
struct ManaFill;

#[derive(Component)]
struct WeaponText;

#[derive(Component)]
struct Vignette;

fn vignette_gradient(a: f32) -> BackgroundGradient {
    BackgroundGradient(vec![
        RadialGradient::new(
            UiPosition::CENTER,
            RadialGradientShape::FarthestCorner,
            vec![
                ColorStop::new(Color::srgba(0.75, 0.02, 0.02, 0.0), Val::Percent(68.0)),
                ColorStop::new(Color::srgba(0.7, 0.02, 0.02, 0.6 * a), Val::Percent(100.0)),
            ],
        )
        .into(),
    ])
}

#[derive(Resource, Default)]
pub struct Combo {
    pub count: u32,
    pub timer: f32,
    pub pop: f32,
}

impl Combo {
    pub fn hit(&mut self) {
        self.count += 1;
        self.timer = 2.2;
        self.pop = 0.15;
    }
}

#[derive(Component)]
struct ComboText;

fn setup(mut commands: Commands, fx: Res<FxAssets>) {
    // вспышка урона — во весь экран, под остальным интерфейсом
    commands.spawn((
        Node {
            position_type: PositionType::Absolute,
            left: Val::Px(0.0),
            top: Val::Px(0.0),
            width: Val::Percent(100.0),
            height: Val::Percent(100.0),
            ..default()
        },
        vignette_gradient(0.0),
        GlobalZIndex(-1),
        Vignette,
    ));
    // здоровье героя внизу по центру
    commands
        .spawn(Node {
            position_type: PositionType::Absolute,
            bottom: Val::Px(28.0),
            width: Val::Percent(100.0),
            justify_content: JustifyContent::Center,
            ..default()
        })
        .with_children(|row| {
            row.spawn((
                Node {
                    width: Val::Px(360.0),
                    height: Val::Px(20.0),
                    padding: UiRect::all(Val::Px(3.0)),
                    border: UiRect::all(Val::Px(2.0)),
                    ..default()
                },
                BackgroundColor(Color::srgba(0.06, 0.05, 0.06, 0.85)),
                BorderColor::all(Color::srgb(0.55, 0.45, 0.3)),
            ))
            .with_children(|frame| {
                frame.spawn((
                    Node {
                        position_type: PositionType::Absolute,
                        left: Val::Px(3.0),
                        top: Val::Px(3.0),
                        bottom: Val::Px(3.0),
                        width: Val::Percent(100.0),
                        ..default()
                    },
                    BackgroundColor(Color::srgb(1.0, 0.85, 0.55)),
                    HpGhost { value: 1.0, hold: 0.0, last: 1.0 },
                ));
                frame.spawn((
                    Node { width: Val::Percent(100.0), height: Val::Percent(100.0), ..default() },
                    BackgroundColor(Color::srgb(0.78, 0.13, 0.12)),
                    HpFill,
                ));
                frame.spawn((
                    Text::new("100"),
                    TextFont { font: fx.font_bold.clone().into(), font_size: FontSize::Px(13.0), ..default() },
                    TextColor(Color::WHITE),
                    TextShadow { offset: Vec2::new(1.0, 1.0), color: Color::srgba(0.0, 0.0, 0.0, 0.8) },
                    Node { position_type: PositionType::Absolute, left: Val::Px(150.0), top: Val::Px(0.0), ..default() },
                    HpText,
                ));
            });
        });
    // мана — тонкая полоска под здоровьем; над ними — текущее оружие и его приём
    commands
        .spawn(Node {
            position_type: PositionType::Absolute,
            bottom: Val::Px(12.0),
            width: Val::Percent(100.0),
            justify_content: JustifyContent::Center,
            ..default()
        })
        .with_children(|row| {
            row.spawn((
                Node {
                    width: Val::Px(360.0),
                    height: Val::Px(11.0),
                    padding: UiRect::all(Val::Px(2.0)),
                    border: UiRect::all(Val::Px(1.0)),
                    ..default()
                },
                BackgroundColor(Color::srgba(0.05, 0.05, 0.08, 0.85)),
                BorderColor::all(Color::srgb(0.35, 0.4, 0.55)),
            ))
            .with_children(|frame| {
                frame.spawn((
                    Node { width: Val::Percent(100.0), height: Val::Percent(100.0), ..default() },
                    BackgroundColor(Color::srgb(0.25, 0.5, 1.0)),
                    ManaFill,
                ));
            });
        });
    commands
        .spawn(Node {
            position_type: PositionType::Absolute,
            bottom: Val::Px(56.0),
            width: Val::Percent(100.0),
            justify_content: JustifyContent::Center,
            ..default()
        })
        .with_children(|row| {
            row.spawn((
                Text::new(""),
                TextFont { font: fx.font_bold.clone().into(), font_size: FontSize::Px(17.0), ..default() },
                TextColor(Color::srgb(1.0, 0.92, 0.75)),
                TextShadow { offset: Vec2::new(1.0, 2.0), color: Color::srgba(0.0, 0.0, 0.0, 0.8) },
                WeaponText,
            ));
        });
    commands.spawn((
        Text::new(
            "WASD — ходьба · Shift — бег · Пробел — прыжок · Alt — кувырок · C — нырнуть\n\
             ЛКМ — серия ударов · ПКМ — приём оружия (тратит ману)\n\
             1 булава · 2 двуручный меч · 3 два меча · 4 меч и щит · X — достать/убрать оружие · B — броня\n\
             Колесо — камера · Esc — отпустить мышь · R — вернуть врагов · F5 — перечитать tuning.json",
        ),
        TextFont { font: fx.font.clone().into(), font_size: FontSize::Px(16.0), ..default() },
        TextColor(Color::srgba(1.0, 1.0, 1.0, 0.85)),
        TextShadow { offset: Vec2::new(1.0, 2.0), color: Color::srgba(0.0, 0.0, 0.0, 0.7) },
        Node { position_type: PositionType::Absolute, left: Val::Px(16.0), top: Val::Px(12.0), ..default() },
    ));
    commands.spawn((
        Text::new(""),
        TextFont { font: fx.font_bold.clone().into(), font_size: FontSize::Px(44.0), ..default() },
        TextColor(Color::srgb(1.0, 0.85, 0.35)),
        TextShadow { offset: Vec2::new(2.0, 3.0), color: Color::srgba(0.0, 0.0, 0.0, 0.75) },
        Node { position_type: PositionType::Absolute, right: Val::Px(48.0), top: Val::Percent(38.0), ..default() },
        ComboText,
    ));
}

fn combo_text(
    time: Res<Time<Real>>,
    mut combo: ResMut<Combo>,
    mut q: Query<(&mut Text, &mut TextFont, &mut TextColor), With<ComboText>>,
) {
    let dt = time.delta_secs();
    combo.timer -= dt;
    combo.pop = (combo.pop - dt).max(0.0);
    if combo.timer <= 0.0 {
        combo.count = 0;
    }
    let Ok((mut text, mut font, mut color)) = q.single_mut() else { return };
    if combo.count >= 2 {
        let n = combo.count;
        let word = match (n % 10, n % 100) {
            (1, m) if m != 11 => "удар",
            (2..=4, m) if !(12..=14).contains(&m) => "удара",
            _ => "ударов",
        };
        text.0 = format!("{n} {word}");
        font.font_size = FontSize::Px(40.0 + combo.pop * 120.0 + (combo.count.min(30) as f32));
        color.0.set_alpha((combo.timer / 0.5).min(1.0));
    } else {
        text.0.clear();
    }
}

fn hp_bar(
    time: Res<Time<Real>>,
    player: Query<&Player>,
    mut fill: Query<&mut Node, (With<HpFill>, Without<HpGhost>)>,
    mut ghost: Query<(&mut Node, &mut HpGhost), Without<HpFill>>,
    mut text: Query<&mut Text, With<HpText>>,
) {
    let Ok(p) = player.single() else { return };
    let frac = (p.hp / p.max_hp).clamp(0.0, 1.0);
    if let Ok(mut n) = fill.single_mut() {
        n.width = Val::Percent(frac * 100.0);
    }
    if let Ok((mut n, mut g)) = ghost.single_mut() {
        let dt = time.delta_secs();
        if frac < g.last {
            g.hold = 0.45; // после удара призрак держится, потом стекает
        }
        g.last = frac;
        if frac > g.value {
            g.value = frac;
        } else if g.hold > 0.0 {
            g.hold -= dt;
        } else {
            g.value = (g.value - dt * 0.6).max(frac);
        }
        n.width = Val::Px((360.0 - 10.0) * g.value);
    }
    if let Ok(mut t) = text.single_mut() {
        t.0 = format!("{} / {}", p.hp.ceil() as i32, p.max_hp as i32);
    }
}

fn mana_bar(
    tuning: Res<Tuning>,
    player: Query<&Player>,
    mut fill: Query<&mut Node, With<ManaFill>>,
    mut text: Query<&mut Text, With<WeaponText>>,
) {
    let Ok(p) = player.single() else { return };
    let w = p.weapon(&tuning);
    if let Ok(mut n) = fill.single_mut() {
        n.width = Val::Percent((p.mana / p.max_mana).clamp(0.0, 1.0) * 100.0);
    }
    if let Ok(mut t) = text.single_mut() {
        let s = format!("[{}] {} · ПКМ — {} ({} маны)", p.weapon + 1, w.name, w.special.name, w.special.cost as i32);
        if t.0 != s {
            t.0 = s;
        }
    }
}

fn vignette(
    time: Res<Time<Real>>,
    mut flash: ResMut<HurtFlash>,
    player: Query<&Player>,
    mut q: Query<&mut BackgroundGradient, With<Vignette>>,
) {
    flash.0 = (flash.0 - time.delta_secs() * 2.2).max(0.0);
    // на низком здоровье края экрана слегка пульсируют
    let low = player
        .single()
        .map(|p| if p.dead <= 0.0 && p.hp / p.max_hp < 0.3 { 0.18 + 0.1 * (time.elapsed_secs() * 5.0).sin() } else { 0.0 })
        .unwrap_or(0.0);
    let a = flash.0.max(low);
    if let Ok(mut g) = q.single_mut() {
        *g = vignette_gradient(a);
    }
}
