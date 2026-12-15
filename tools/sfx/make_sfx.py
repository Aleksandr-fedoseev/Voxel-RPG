#!/usr/bin/env python3
"""Процедурный генератор боевых звуков Voxel RPG -> assets/sfx/*.wav (16 бит, 44.1 кГц, моно)."""

from __future__ import annotations
import math
import pathlib
import wave
import numpy as np

SR = 44100
OUT_DIR = pathlib.Path(__file__).resolve().parents[2] / "assets" / "sfx"


def t_grid(dur: float) -> np.ndarray:
    return np.arange(int(round(dur * SR)), dtype=np.float64) / SR


def chirp(t: np.ndarray, f0: float, f1: float, curve: float = 1.0) -> np.ndarray:
    u = np.linspace(0.0, 1.0, len(t)) ** curve
    f = f0 + (f1 - f0) * u
    phase = 2.0 * math.pi * np.cumsum(f) / SR
    return np.sin(phase)


def env_ad(t: np.ndarray, atk: float, decay: float) -> np.ndarray:
    a = np.clip(t / max(atk, 1e-4), 0.0, 1.0)
    d = np.exp(-np.maximum(0.0, t - atk) / max(decay, 1e-4))
    return a * d


def svf_sweep(x: np.ndarray, f_arr: np.ndarray, q: float = 1.4, mode: str = "bp") -> np.ndarray:
    """Блочный 2-полюсный фильтр (Chamberlin/Cytomic SVF) с плавной развёрткой частоты."""
    n = len(x)
    y = np.empty(n, dtype=np.float64)
    ic1 = 0.0
    ic2 = 0.0
    k = 1.0 / max(q, 0.2)
    step = 32
    for i in range(0, n, step):
        j = min(n, i + step)
        fc = float(np.clip(f_arr[i], 30.0, SR * 0.42))
        g = math.tan(math.pi * fc / SR)
        a1 = 1.0 / (1.0 + g * (g + k))
        a2 = g * a1
        a3 = g * a2
        for s in range(i, j):
            v0 = float(x[s])
            v3 = v0 - ic2
            v1 = a1 * ic1 + a2 * v3
            v2 = ic2 + a2 * ic1 + a3 * v3
            ic1 = 2.0 * v1 - ic1
            ic2 = 2.0 * v2 - ic2
            if mode == "lp":
                y[s] = v2
            elif mode == "hp":
                y[s] = v0 - k * v1 - v2
            else:
                y[s] = v1
    return y


def finalize(sig: np.ndarray, fade_in: float = 0.005, fade_out: float = 0.018, peak: float = 0.92) -> np.ndarray:
    s = sig.astype(np.float64).copy()
    s -= np.mean(s)
    fi = max(4, int(round(fade_in * SR)))
    fo = max(8, int(round(fade_out * SR)))
    s[:fi] *= 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, fi)))
    s[-fo:] *= 0.5 * (1.0 + np.cos(np.linspace(0.0, math.pi, fo)))
    s[0] = 0.0
    s[-1] = 0.0
    mx = float(np.max(np.abs(s)))
    if mx > 1e-8:
        s *= peak / mx
    s[0] = 0.0
    s[-1] = 0.0
    return s


def make_swing(rng: np.random.Generator, dur: float, f_hi: float, f_lo: float, heavy: float) -> np.ndarray:
    t = t_grid(dur)
    u = np.linspace(0.0, 1.0, len(t))
    f_curve = f_lo + (f_hi - f_lo) * np.sin(np.clip(u * 1.15, 0.0, 1.0) * math.pi * 0.85)
    noise = rng.standard_normal(len(t))
    whoosh = svf_sweep(noise, f_curve, q=1.8, mode="bp")
    edge = svf_sweep(noise, f_curve * 2.1, q=2.6, mode="bp") * 0.35
    body = chirp(t, f_hi * 0.22, f_lo * 0.25, 1.3) * heavy
    bell = np.sin(u * math.pi) ** 1.35
    return finalize((whoosh + edge + body) * bell, 0.006, 0.022)


def make_hit(rng: np.random.Generator, crit: bool) -> np.ndarray:
    dur = 0.34 if crit else 0.18
    t = t_grid(dur)
    punch = chirp(t, 175.0, 48.0, 0.55) * env_ad(t, 0.002, 0.055)
    crunch = svf_sweep(rng.standard_normal(len(t)), np.linspace(2200.0, 420.0, len(t)), q=1.2, mode="bp")
    crunch *= env_ad(t, 0.001, 0.038) * 0.75
    sig = np.tanh((punch * 1.4 + crunch) * 1.6)
    if crit:
        ring = np.zeros_like(t)
        for f, amp, dec in [(1760.0, 0.42, 0.14), (2690.0, 0.32, 0.11), (3980.0, 0.22, 0.08)]:
            ring += np.sin(2.0 * math.pi * f * t) * env_ad(t, 0.001, dec) * amp
        sig = sig * 0.85 + ring
    return finalize(sig, 0.003, 0.020)


def make_slam(rng: np.random.Generator) -> np.ndarray:
    t = t_grid(0.45)
    sub = chirp(t, 125.0, 32.0, 0.5) * env_ad(t, 0.004, 0.16) * 1.3
    rumble = svf_sweep(rng.standard_normal(len(t)), np.linspace(520.0, 95.0, len(t)), q=1.0, mode="lp")
    rumble *= env_ad(t, 0.003, 0.19) * 1.1
    grit = svf_sweep(rng.standard_normal(len(t)), np.linspace(2600.0, 700.0, len(t)), q=1.6, mode="bp")
    grit *= env_ad(t, 0.002, 0.05) * 0.45
    return finalize(np.tanh((sub + rumble + grit) * 1.4), 0.004, 0.030)


def make_clatter(rng: np.random.Generator, dur: float, count: int, low: bool = False) -> np.ndarray:
    t = t_grid(dur)
    sig = chirp(t, 150.0 if low else 210.0, 45.0, 0.6) * env_ad(t, 0.002, 0.09 if low else 0.06)
    sig += svf_sweep(rng.standard_normal(len(t)), np.linspace(1800.0, 350.0, len(t)), 1.3, "bp") * env_ad(t, 0.002, 0.05) * 0.7
    for k in range(count):
        onset = int((0.025 + (dur - 0.13) * (k / max(count, 1)) + rng.uniform(0.0, 0.018)) * SR)
        ln = min(int(0.065 * SR), len(t) - onset)
        if ln <= 16:
            continue
        lt = np.arange(ln, dtype=np.float64) / SR
        f0 = float(rng.uniform(420.0, 1350.0) * (0.72 if low else 1.0))
        amp = (0.55 if k < 3 else 0.36) * (0.86 ** k)
        grain = (np.sin(2.0 * math.pi * f0 * lt) + 0.5 * np.sin(2.0 * math.pi * f0 * 1.58 * lt)) * env_ad(lt, 0.001, 0.018)
        grain += rng.standard_normal(ln) * env_ad(lt, 0.0008, 0.006) * 0.35
        sig[onset : onset + ln] += grain * amp
    return finalize(np.tanh(sig * 1.25), 0.004, 0.028)


def make_dodge(rng: np.random.Generator) -> np.ndarray:
    t = t_grid(0.24)
    u = np.linspace(0.0, 1.0, len(t))
    n = rng.standard_normal(len(t))
    cloth = svf_sweep(n, 700.0 + 950.0 * np.sin(u * math.pi), q=1.1, mode="bp")
    step_thud = chirp(t, 140.0, 58.0, 0.7) * env_ad(t, 0.004, 0.045) * 0.45
    return finalize(cloth * (np.sin(u * math.pi) ** 1.1) + step_thud, 0.006, 0.024)


def make_jump(rng: np.random.Generator) -> np.ndarray:
    t = t_grid(0.16)
    push = chirp(t, 125.0, 290.0, 0.8) * env_ad(t, 0.004, 0.065) * 0.75
    air = svf_sweep(rng.standard_normal(len(t)), np.linspace(550.0, 1450.0, len(t)), q=1.5, mode="bp")
    air *= env_ad(t, 0.005, 0.07) * 0.55
    return finalize(push + air, 0.004, 0.018)


def make_land(rng: np.random.Generator) -> np.ndarray:
    t = t_grid(0.16)
    thud = chirp(t, 138.0, 46.0, 0.55) * env_ad(t, 0.002, 0.048) * 1.1
    dust = svf_sweep(rng.standard_normal(len(t)), np.linspace(1500.0, 420.0, len(t)), q=1.2, mode="lp")
    dust *= env_ad(t, 0.002, 0.042) * 0.55
    return finalize(np.tanh((thud + dust) * 1.25), 0.003, 0.018)


def make_enemy_windup(rng: np.random.Generator) -> np.ndarray:
    t = t_grid(0.28)
    u = np.linspace(0.0, 1.0, len(t))
    f0 = 135.0 + 48.0 * np.sin(u * math.pi * 0.9) - 25.0 * u
    vib = 1.0 + 0.045 * np.sin(2.0 * math.pi * 26.0 * t)
    ph = 2.0 * math.pi * np.cumsum(f0 * vib) / SR
    raw_voice = np.tanh((np.sin(ph) + 0.55 * np.sin(2.0 * ph) + 0.35 * np.sin(3.0 * ph)) * 1.8)
    growl = svf_sweep(raw_voice + rng.standard_normal(len(t)) * 0.35, 520.0 + 380.0 * np.sin(u * math.pi), q=2.0, mode="bp")
    rasp = svf_sweep(rng.standard_normal(len(t)), np.linspace(900.0, 1650.0, len(t)), q=1.7, mode="bp") * 0.35
    return finalize((growl + rasp) * (np.sin(u * math.pi) ** 0.85), 0.008, 0.026)


def make_enemy_strike(rng: np.random.Generator) -> np.ndarray:
    t = t_grid(0.22)
    u = np.linspace(0.0, 1.0, len(t))
    f_curve = np.linspace(1550.0, 320.0, len(t))
    slash = svf_sweep(rng.standard_normal(len(t)), f_curve, q=1.9, mode="bp")
    snap = chirp(t, 260.0, 72.0, 0.65) * env_ad(t, 0.002, 0.05) * 0.7
    return finalize(slash * (np.sin(u * math.pi) ** 1.2) + snap, 0.004, 0.020)


def make_hero_hurt(rng: np.random.Generator) -> np.ndarray:
    t = t_grid(0.24)
    impact = chirp(t, 165.0, 44.0, 0.5) * env_ad(t, 0.002, 0.075) * 1.25
    breath = svf_sweep(rng.standard_normal(len(t)), np.linspace(1100.0, 460.0, len(t)), q=1.5, mode="bp")
    breath *= env_ad(t, 0.005, 0.085) * 0.75
    return finalize(np.tanh((impact + breath) * 1.35), 0.003, 0.022)


def make_evade(rng: np.random.Generator) -> np.ndarray:
    t = t_grid(0.26)
    u = np.linspace(0.0, 1.0, len(t))
    silk = svf_sweep(rng.standard_normal(len(t)), 900.0 + 1700.0 * np.sin(u * math.pi), q=2.8, mode="bp")
    shimmer = chirp(t, 540.0, 920.0, 0.75) * env_ad(t, 0.012, 0.09) * 0.28
    return finalize(silk * (np.sin(u * math.pi) ** 1.15) + shimmer, 0.006, 0.025)


def make_spawn(rng: np.random.Generator) -> np.ndarray:
    t = t_grid(0.16)
    pop = chirp(t, 185.0, 430.0, 0.65) * env_ad(t, 0.003, 0.045) * 0.9
    puff = svf_sweep(rng.standard_normal(len(t)), np.linspace(700.0, 1300.0, len(t)), q=1.4, mode="bp")
    puff *= env_ad(t, 0.004, 0.05) * 0.35
    return finalize(pop + puff, 0.003, 0.018)


def make_ui_click(rng: np.random.Generator) -> np.ndarray:
    """Короткий тёплый клик кнопки в «готичном» стиле (дерево + лёгкий звон)."""
    t = t_grid(0.075)
    body = chirp(t, 520.0, 220.0, 0.7) * env_ad(t, 0.0015, 0.018) * 0.75
    ping = np.sin(2.0 * math.pi * 1480.0 * t) * env_ad(t, 0.001, 0.014) * 0.28
    tap = svf_sweep(rng.standard_normal(len(t)), np.full(len(t), 1800.0), 1.6, "bp")
    tap *= env_ad(t, 0.001, 0.009) * 0.35
    return finalize(body + ping + tap, 0.001, 0.010, peak=0.72)


def write_wav(path: pathlib.Path, sig: np.ndarray) -> tuple[float, float, int, int, int]:
    pcm = np.clip(np.round(sig * 32767.0), -32767, 32767).astype(np.int16)
    pcm[0] = 0
    pcm[-1] = 0
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    dur = len(pcm) / SR
    peak = float(np.max(np.abs(pcm))) / 32767.0
    edge_max = int(max(np.max(np.abs(pcm[:8])), np.max(np.abs(pcm[-8:]))))
    return dur, peak, int(pcm[0]), int(pcm[-1]), edge_max


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261215)
    bank: dict[str, np.ndarray] = {
        "swing_1": make_swing(rng, 0.18, 1350.0, 460.0, 0.16),
        "swing_2": make_swing(rng, 0.20, 1580.0, 520.0, 0.20),
        "swing_3": make_swing(rng, 0.30, 920.0, 230.0, 0.42),
        "hit": make_hit(rng, crit=False),
        "hit_crit": make_hit(rng, crit=True),
        "slam": make_slam(rng),
        "kill": make_clatter(rng, 0.50, count=10, low=False),
        "dodge": make_dodge(rng),
        "jump": make_jump(rng),
        "land": make_land(rng),
        "enemy_windup": make_enemy_windup(rng),
        "enemy_strike": make_enemy_strike(rng),
        "hero_hurt": make_hero_hurt(rng),
        "evade": make_evade(rng),
        "hero_death": make_clatter(rng, 0.56, count=12, low=True),
        "spawn": make_spawn(rng),
        "ui_click": make_ui_click(rng),
    }
    print(f"{'file':<18} {'dur(s)':>7} {'peak':>7} {'s[0]':>6} {'s[-1]':>6} {'edge8':>7}")
    for name, sig in bank.items():
        p = OUT_DIR / f"{name}.wav"
        dur, peak, s0, s1, edge8 = write_wav(p, sig)
        print(f"{p.name:<18} {dur:>7.3f} {peak:>7.3f} {s0:>6d} {s1:>6d} {edge8:>7d}")


if __name__ == "__main__":
    main()
