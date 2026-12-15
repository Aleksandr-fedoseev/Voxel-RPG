//! Стартовое меню, пауза (Esc) и настройки поверх живого мира.
//!
//! Заголовок и подзаголовок читаются из assets/game/game.json.
//! При VOXEL_CAPTURE меню скрыто (чтобы кадры самопроверки сразу видели игру),
//! но VOXEL_MENU=1|main|side|pause|settings принудительно открывает нужный экран.

use bevy::audio::{AudioPlayer, AudioSource, GlobalVolume, PlaybackSettings, Volume};
use bevy::picking::hover::Hovered;
use bevy::prelude::*;
use bevy::ui::{ColorStop, LinearGradient, RadialGradient, RadialGradientShape, UiPosition};
use bevy::window::{CursorGrabMode, CursorOptions, MonitorSelection, PrimaryWindow, WindowMode};
use serde::Deserialize;

use crate::fx::FxAssets;
use crate::model::load_json;
use crate::player::{InputBlocked, PlayerSet};

// Палитра «готичного» интерфейса: тёмный камень + тёплое золото
const COL_PANEL: Color = Color::srgba(0.06, 0.05, 0.045, 0.90);
const COL_BORDER: Color = Color::srgb(0.62, 0.49, 0.25);
const COL_BORDER_HI: Color = Color::srgb(0.95, 0.78, 0.40);
const COL_GOLD: Color = Color::srgb(0.95, 0.80, 0.44);
const COL_SUBTITLE: Color = Color::srgb(0.76, 0.70, 0.56);
const COL_TEXT: Color = Color::srgb(0.93, 0.89, 0.80);
const COL_TEXT_DIM: Color = Color::srgb(0.46, 0.44, 0.40);
const COL_BTN: Color = Color::srgba(0.13, 0.11, 0.09, 0.92);
const COL_BTN_HOVER: Color = Color::srgba(0.24, 0.19, 0.12, 0.96);
const COL_BTN_DISABLED: Color = Color::srgba(0.10, 0.095, 0.09, 0.55);
const COL_BAR_BG: Color = Color::srgba(0.04, 0.035, 0.03, 0.95);
const COL_BAR_FILL: Color = Color::srgb(0.84, 0.66, 0.30);

pub fn plugin(app: &mut App) {
    let info: GameInfo = load_json("game.json");
    let (initial, side_layout) = initial_mode();
    app.insert_resource(info)
        .init_resource::<Settings>()
        .insert_resource(MenuState {
            screen: initial,
            return_to: MenuScreen::Main,
            side_layout,
            dirty: true,
        })
        .add_systems(PostStartup, setup)
        .add_systems(
            Update,
            (toggle_escape, handle_buttons, rebuild_ui, sync_settings).chain().before(PlayerSet),
        );
}

#[derive(Resource, Deserialize, Clone)]
pub struct GameInfo {
    pub title: String,
    pub subtitle: String,
}

/// Пользовательские настройки игры (громкость применяется к GlobalVolume, остальные хранятся здесь).
#[derive(Resource, Clone)]
pub struct Settings {
    pub volume: f32,
    pub mouse_sens: f32,
    pub fullscreen: bool,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            volume: 1.0,
            mouse_sens: 1.0,
            fullscreen: false,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum MenuScreen {
    Hidden,
    Main,
    Pause,
    Settings,
}

#[derive(Resource)]
struct MenuState {
    screen: MenuScreen,
    return_to: MenuScreen,
    /// Альтернативная раскладка главного меню (боковая панель слева) — для сравнения в отчёте.
    side_layout: bool,
    dirty: bool,
}

#[derive(Resource)]
struct MenuSfx {
    click: Handle<AudioSource>,
}

#[derive(Component)]
struct MenuRoot;

#[derive(Component, Clone, Copy)]
enum MenuAction {
    NewGame,
    Resume,
    OpenSettings,
    BackFromSettings,
    ToMainMenu,
    Quit,
    VolDown,
    VolUp,
    SensDown,
    SensUp,
    ToggleFullscreen,
    Disabled,
}

#[derive(Component)]
struct VolLabel;

#[derive(Component)]
struct VolBar;

#[derive(Component)]
struct SensLabel;

#[derive(Component)]
struct SensBar;

#[derive(Component)]
struct FullscreenLabel;

fn font(h: &Handle<Font>, px: f32) -> TextFont {
    TextFont {
        font: h.clone().into(),
        font_size: FontSize::Px(px),
        ..default()
    }
}

fn initial_mode() -> (MenuScreen, bool) {
    if let Ok(v) = std::env::var("VOXEL_MENU") {
        let s = v.trim().to_ascii_lowercase();
        return match s.as_str() {
            "0" | "off" | "false" => (MenuScreen::Hidden, false),
            "side" | "2" => (MenuScreen::Main, true),
            "pause" => (MenuScreen::Pause, false),
            "settings" => (MenuScreen::Settings, false),
            _ => (MenuScreen::Main, false),
        };
    }
    if std::env::var("VOXEL_CAPTURE").is_ok() {
        (MenuScreen::Hidden, false)
    } else {
        (MenuScreen::Main, false)
    }
}

fn setup(
    mut commands: Commands,
    assets: Res<AssetServer>,
    state: Res<MenuState>,
    mut blocked: ResMut<InputBlocked>,
    mut vtime: ResMut<Time<Virtual>>,
    mut cursor_q: Query<&mut CursorOptions, With<PrimaryWindow>>,
) {
    commands.insert_resource(MenuSfx {
        click: assets.load("sfx/ui_click.wav"),
    });
    apply_pause_state(state.screen != MenuScreen::Hidden, &mut blocked, &mut vtime, &mut cursor_q);
}

fn apply_pause_state(
    open: bool,
    blocked: &mut InputBlocked,
    vtime: &mut Time<Virtual>,
    cursor_q: &mut Query<&mut CursorOptions, With<PrimaryWindow>>,
) {
    blocked.0 = open;
    if open {
        vtime.pause();
        if let Ok(mut c) = cursor_q.single_mut() {
            c.grab_mode = CursorGrabMode::None;
            c.visible = true;
        }
    } else {
        vtime.unpause();
        if let Ok(mut c) = cursor_q.single_mut() {
            c.grab_mode = CursorGrabMode::Locked;
            c.visible = false;
        }
    }
}

fn play_click(commands: &mut Commands, sfx: &MenuSfx) {
    commands.spawn((
        AudioPlayer::new(sfx.click.clone()),
        PlaybackSettings::DESPAWN.with_volume(Volume::Linear(0.85)),
    ));
}

fn toggle_escape(
    mut commands: Commands,
    keys: Res<ButtonInput<KeyCode>>,
    mut state: ResMut<MenuState>,
    mut blocked: ResMut<InputBlocked>,
    mut vtime: ResMut<Time<Virtual>>,
    mut cursor_q: Query<&mut CursorOptions, With<PrimaryWindow>>,
    sfx: Option<Res<MenuSfx>>,
) {
    if !keys.just_pressed(KeyCode::Escape) {
        return;
    }
    match state.screen {
        MenuScreen::Hidden => {
            state.screen = MenuScreen::Pause;
            state.dirty = true;
            apply_pause_state(true, &mut blocked, &mut vtime, &mut cursor_q);
        }
        MenuScreen::Pause => {
            state.screen = MenuScreen::Hidden;
            state.dirty = true;
            apply_pause_state(false, &mut blocked, &mut vtime, &mut cursor_q);
        }
        MenuScreen::Settings => {
            state.screen = state.return_to;
            state.dirty = true;
        }
        MenuScreen::Main => return,
    }
    if let Some(sfx) = sfx {
        play_click(&mut commands, &sfx);
    }
}

fn handle_buttons(
    mut commands: Commands,
    mut mouse: ResMut<ButtonInput<MouseButton>>,
    mut q: Query<(&Hovered, &MenuAction, &mut BackgroundColor, &mut BorderColor)>,
    mut state: ResMut<MenuState>,
    mut settings: ResMut<Settings>,
    mut blocked: ResMut<InputBlocked>,
    mut vtime: ResMut<Time<Virtual>>,
    mut cursor_q: Query<&mut CursorOptions, With<PrimaryWindow>>,
    mut window_q: Query<&mut Window, With<PrimaryWindow>>,
    mut exit: MessageWriter<AppExit>,
    sfx: Option<Res<MenuSfx>>,
) {
    let clicked = mouse.just_pressed(MouseButton::Left);
    for (hovered, &action, mut bg, mut border) in &mut q {
        if matches!(action, MenuAction::Disabled) {
            continue;
        }
        let is_hov = hovered.get();
        if is_hov {
            *bg = BackgroundColor(COL_BTN_HOVER);
            *border = BorderColor::all(COL_BORDER_HI);
        } else {
            *bg = BackgroundColor(COL_BTN);
            *border = BorderColor::all(COL_BORDER);
        }
        if !is_hov || !clicked {
            continue;
        }
        mouse.clear_just_pressed(MouseButton::Left);
        if let Some(sfx) = &sfx {
            play_click(&mut commands, sfx);
        }
        match action {
            MenuAction::NewGame | MenuAction::Resume => {
                state.screen = MenuScreen::Hidden;
                state.dirty = true;
                apply_pause_state(false, &mut blocked, &mut vtime, &mut cursor_q);
            }
            MenuAction::OpenSettings => {
                state.return_to = state.screen;
                state.screen = MenuScreen::Settings;
                state.dirty = true;
            }
            MenuAction::BackFromSettings => {
                state.screen = state.return_to;
                state.dirty = true;
            }
            MenuAction::ToMainMenu => {
                state.screen = MenuScreen::Main;
                state.dirty = true;
                apply_pause_state(true, &mut blocked, &mut vtime, &mut cursor_q);
            }
            MenuAction::Quit => {
                exit.write(AppExit::Success);
            }
            MenuAction::VolDown => {
                settings.volume = ((settings.volume * 10.0).round() - 1.0).clamp(0.0, 10.0) / 10.0;
            }
            MenuAction::VolUp => {
                settings.volume = ((settings.volume * 10.0).round() + 1.0).clamp(0.0, 10.0) / 10.0;
            }
            MenuAction::SensDown => {
                settings.mouse_sens = ((settings.mouse_sens * 10.0).round() - 1.0).clamp(2.0, 25.0) / 10.0;
            }
            MenuAction::SensUp => {
                settings.mouse_sens = ((settings.mouse_sens * 10.0).round() + 1.0).clamp(2.0, 25.0) / 10.0;
            }
            MenuAction::ToggleFullscreen => {
                settings.fullscreen = !settings.fullscreen;
                if let Ok(mut win) = window_q.single_mut() {
                    win.mode = if settings.fullscreen {
                        WindowMode::BorderlessFullscreen(MonitorSelection::Current)
                    } else {
                        WindowMode::Windowed
                    };
                }
            }
            MenuAction::Disabled => {}
        }
    }
}

fn sync_settings(
    settings: Res<Settings>,
    mut global_vol: ResMut<GlobalVolume>,
    mut texts: ParamSet<(
        Query<&mut Text, With<VolLabel>>,
        Query<&mut Text, With<SensLabel>>,
        Query<&mut Text, With<FullscreenLabel>>,
    )>,
    mut bars: ParamSet<(
        Query<&mut Node, With<VolBar>>,
        Query<&mut Node, With<SensBar>>,
    )>,
) {
    global_vol.volume = Volume::Linear(settings.volume);
    for mut t in &mut texts.p0() {
        **t = format!("{}%", (settings.volume * 100.0).round() as i32);
    }
    for mut t in &mut texts.p1() {
        **t = format!("{:.1}×", settings.mouse_sens);
    }
    for mut t in &mut texts.p2() {
        **t = if settings.fullscreen { "Вкл".into() } else { "Выкл".into() };
    }
    for mut n in &mut bars.p0() {
        n.width = Val::Percent((settings.volume * 100.0).clamp(0.0, 100.0));
    }
    for mut n in &mut bars.p1() {
        let pct = ((settings.mouse_sens - 0.2) / 2.3 * 100.0).clamp(0.0, 100.0);
        n.width = Val::Percent(pct);
    }
}

fn rebuild_ui(
    mut commands: Commands,
    mut state: ResMut<MenuState>,
    existing: Query<Entity, With<MenuRoot>>,
    fx: Res<FxAssets>,
    info: Res<GameInfo>,
    settings: Res<Settings>,
) {
    if !state.dirty {
        return;
    }
    state.dirty = false;
    for e in &existing {
        commands.entity(e).despawn();
    }
    if state.screen == MenuScreen::Hidden {
        return;
    }

    let side = state.side_layout && state.screen == MenuScreen::Main;
    let backdrop = if side {
        BackgroundGradient(vec![
            LinearGradient::new(
                90.0_f32.to_radians(),
                vec![
                    ColorStop::new(Color::srgba(0.03, 0.025, 0.02, 0.90), Val::Percent(0.0)),
                    ColorStop::new(Color::srgba(0.03, 0.025, 0.02, 0.72), Val::Percent(38.0)),
                    ColorStop::new(Color::srgba(0.03, 0.025, 0.02, 0.12), Val::Percent(72.0)),
                    ColorStop::new(Color::srgba(0.03, 0.025, 0.02, 0.0), Val::Percent(100.0)),
                ],
            )
            .into(),
        ])
    } else {
        BackgroundGradient(vec![
            RadialGradient::new(
                UiPosition::CENTER,
                RadialGradientShape::FarthestCorner,
                vec![
                    ColorStop::new(Color::srgba(0.04, 0.035, 0.03, 0.36), Val::Percent(10.0)),
                    ColorStop::new(Color::srgba(0.02, 0.02, 0.025, 0.76), Val::Percent(100.0)),
                ],
            )
            .into(),
        ])
    };

    commands
        .spawn((
            Node {
                position_type: PositionType::Absolute,
                left: Val::Px(0.0),
                top: Val::Px(0.0),
                width: Val::Percent(100.0),
                height: Val::Percent(100.0),
                justify_content: if side { JustifyContent::FlexStart } else { JustifyContent::Center },
                align_items: AlignItems::Center,
                padding: if side { UiRect::left(Val::Px(72.0)) } else { UiRect::ZERO },
                ..default()
            },
            backdrop,
            GlobalZIndex(100),
            MenuRoot,
        ))
        .with_children(|root| {
            // Основная «готичная» панель с двойной золотой рамкой
            root.spawn((
                Node {
                    width: Val::Px(if state.screen == MenuScreen::Settings { 520.0 } else { 420.0 }),
                    flex_direction: FlexDirection::Column,
                    align_items: AlignItems::Stretch,
                    padding: UiRect::all(Val::Px(8.0)),
                    border: UiRect::all(Val::Px(2.0)),
                    ..default()
                },
                BackgroundColor(COL_PANEL),
                BorderColor::all(COL_BORDER),
            ))
            .with_children(|outer| {
                outer
                    .spawn((
                        Node {
                            width: Val::Percent(100.0),
                            flex_direction: FlexDirection::Column,
                            align_items: AlignItems::Center,
                            row_gap: Val::Px(14.0),
                            padding: UiRect::axes(Val::Px(30.0), Val::Px(28.0)),
                            border: UiRect::all(Val::Px(1.0)),
                            ..default()
                        },
                        BorderColor::all(Color::srgba(0.62, 0.49, 0.25, 0.45)),
                    ))
                    .with_children(|panel| {
                        let (title, subtitle) = match state.screen {
                            MenuScreen::Main => (info.title.as_str(), info.subtitle.as_str()),
                            MenuScreen::Pause => ("ПАУЗА", info.title.as_str()),
                            MenuScreen::Settings => ("НАСТРОЙКИ", info.title.as_str()),
                            MenuScreen::Hidden => ("", ""),
                        };
                        panel.spawn((
                            Text::new(title),
                            font(&fx.font_bold, 42.0),
                            TextColor(COL_GOLD),
                            TextShadow { offset: Vec2::new(2.0, 2.0), color: Color::srgba(0.0, 0.0, 0.0, 0.85) },
                        ));
                        panel.spawn((
                            Text::new(subtitle),
                            font(&fx.font, 16.0),
                            TextColor(COL_SUBTITLE),
                        ));
                        // Золотая разделительная черта
                        panel.spawn((
                            Node {
                                width: Val::Percent(85.0),
                                height: Val::Px(2.0),
                                margin: UiRect::vertical(Val::Px(6.0)),
                                ..default()
                            },
                            BackgroundColor(COL_BORDER),
                        ));

                        match state.screen {
                            MenuScreen::Main => {
                                spawn_button(panel, &fx, "Новая игра", MenuAction::NewGame, true);
                                spawn_button(panel, &fx, "Продолжить", MenuAction::Disabled, false);
                                spawn_button(panel, &fx, "Настройки", MenuAction::OpenSettings, true);
                                spawn_button(panel, &fx, "Выход", MenuAction::Quit, true);
                            }
                            MenuScreen::Pause => {
                                spawn_button(panel, &fx, "Продолжить", MenuAction::Resume, true);
                                spawn_button(panel, &fx, "Настройки", MenuAction::OpenSettings, true);
                                spawn_button(panel, &fx, "В главное меню", MenuAction::ToMainMenu, true);
                                spawn_button(panel, &fx, "Выход", MenuAction::Quit, true);
                            }
                            MenuScreen::Settings => {
                                spawn_slider_row(
                                    panel,
                                    &fx,
                                    "Громкость",
                                    format!("{}%", (settings.volume * 100.0).round() as i32),
                                    (settings.volume * 100.0).clamp(0.0, 100.0),
                                    MenuAction::VolDown,
                                    MenuAction::VolUp,
                                    VolLabel,
                                    VolBar,
                                );
                                spawn_slider_row(
                                    panel,
                                    &fx,
                                    "Чувствительность",
                                    format!("{:.1}×", settings.mouse_sens),
                                    ((settings.mouse_sens - 0.2) / 2.3 * 100.0).clamp(0.0, 100.0),
                                    MenuAction::SensDown,
                                    MenuAction::SensUp,
                                    SensLabel,
                                    SensBar,
                                );
                                // Переключатель полноэкранного режима
                                panel
                                    .spawn(Node {
                                        width: Val::Percent(100.0),
                                        justify_content: JustifyContent::SpaceBetween,
                                        align_items: AlignItems::Center,
                                        margin: UiRect::vertical(Val::Px(4.0)),
                                        ..default()
                                    })
                                    .with_children(|row| {
                                        row.spawn((
                                            Text::new("Полный экран"),
                                            font(&fx.font, 18.0),
                                            TextColor(COL_TEXT),
                                        ));
                                        row.spawn((
                                            Hovered::default(),
                                            MenuAction::ToggleFullscreen,
                                            Node {
                                                width: Val::Px(120.0),
                                                height: Val::Px(38.0),
                                                justify_content: JustifyContent::Center,
                                                align_items: AlignItems::Center,
                                                border: UiRect::all(Val::Px(1.5)),
                                                ..default()
                                            },
                                            BackgroundColor(COL_BTN),
                                            BorderColor::all(COL_BORDER),
                                        ))
                                        .with_children(|b| {
                                            b.spawn((
                                                Text::new(if settings.fullscreen { "Вкл" } else { "Выкл" }),
                                                font(&fx.font_bold, 17.0),
                                                TextColor(COL_GOLD),
                                                Pickable::IGNORE,
                                                FullscreenLabel,
                                            ));
                                        });
                                    });
                                panel.spawn(Node { height: Val::Px(6.0), ..default() });
                                spawn_button(panel, &fx, "Назад", MenuAction::BackFromSettings, true);
                            }
                            MenuScreen::Hidden => {}
                        }
                    });
            });
        });
}

fn spawn_button(parent: &mut ChildSpawnerCommands, fx: &FxAssets, label: &str, action: MenuAction, enabled: bool) {
    parent
        .spawn((
            Hovered::default(),
            action,
            Node {
                width: Val::Percent(100.0),
                height: Val::Px(48.0),
                justify_content: JustifyContent::Center,
                align_items: AlignItems::Center,
                border: UiRect::all(Val::Px(1.5)),
                ..default()
            },
            BackgroundColor(if enabled { COL_BTN } else { COL_BTN_DISABLED }),
            BorderColor::all(if enabled { COL_BORDER } else { Color::srgba(0.35, 0.33, 0.30, 0.45) }),
        ))
        .with_children(|b| {
            b.spawn((
                Text::new(label),
                font(&fx.font_bold, 20.0),
                TextColor(if enabled { COL_TEXT } else { COL_TEXT_DIM }),
                Pickable::IGNORE,
            ));
        });
}

fn spawn_slider_row<L: Component, B: Component>(
    parent: &mut ChildSpawnerCommands,
    fx: &FxAssets,
    label: &str,
    value_text: String,
    pct: f32,
    minus: MenuAction,
    plus: MenuAction,
    label_marker: L,
    bar_marker: B,
) {
    parent
        .spawn(Node {
            width: Val::Percent(100.0),
            flex_direction: FlexDirection::Column,
            row_gap: Val::Px(6.0),
            ..default()
        })
        .with_children(|col| {
            col.spawn(Node {
                width: Val::Percent(100.0),
                justify_content: JustifyContent::SpaceBetween,
                align_items: AlignItems::Center,
                ..default()
            })
            .with_children(|hdr| {
                hdr.spawn((Text::new(label), font(&fx.font, 18.0), TextColor(COL_TEXT)));
                hdr.spawn((Text::new(value_text), font(&fx.font_bold, 18.0), TextColor(COL_GOLD), label_marker));
            });

            col.spawn(Node {
                width: Val::Percent(100.0),
                align_items: AlignItems::Center,
                column_gap: Val::Px(10.0),
                ..default()
            })
            .with_children(|ctrl| {
                spawn_step_btn(ctrl, fx, "−", minus);
                ctrl.spawn((
                    Node {
                        flex_grow: 1.0,
                        height: Val::Px(14.0),
                        border: UiRect::all(Val::Px(1.0)),
                        ..default()
                    },
                    BackgroundColor(COL_BAR_BG),
                    BorderColor::all(COL_BORDER),
                ))
                .with_children(|track| {
                    track.spawn((
                        Node {
                            width: Val::Percent(pct),
                            height: Val::Percent(100.0),
                            ..default()
                        },
                        BackgroundColor(COL_BAR_FILL),
                        bar_marker,
                    ));
                });
                spawn_step_btn(ctrl, fx, "+", plus);
            });
        });
}

fn spawn_step_btn(parent: &mut ChildSpawnerCommands, fx: &FxAssets, sym: &str, action: MenuAction) {
    parent
        .spawn((
            Hovered::default(),
            action,
            Node {
                width: Val::Px(36.0),
                height: Val::Px(34.0),
                justify_content: JustifyContent::Center,
                align_items: AlignItems::Center,
                border: UiRect::all(Val::Px(1.5)),
                ..default()
            },
            BackgroundColor(COL_BTN),
            BorderColor::all(COL_BORDER),
        ))
        .with_children(|b| {
            b.spawn((Text::new(sym), font(&fx.font_bold, 20.0), TextColor(COL_GOLD), Pickable::IGNORE));
        });
}
