//! Интерфейс тренировочной арены: подсказка по управлению и счётчик комбо.

use bevy::prelude::*;

use crate::fx::FxAssets;

pub fn plugin(app: &mut App) {
    app.init_resource::<Combo>()
        .add_systems(Startup, setup)
        .add_systems(Update, combo_text);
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
    commands.spawn((
        Text::new(
            "WASD — бег · Пробел — прыжок · Shift — кувырок\n\
             ЛКМ — серия из трёх ударов (третий — прыжок с ударом о землю)\n\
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
