#!/usr/bin/env python3
"""Synthesises every sound Lockdown plays into Assets/Sounds, as 16-bit mono WAV.

    uv run --with numpy --with scipy python3 projects/Lockdown/Tools/make_sounds.py

Nothing is recorded: each sound is built from noise, resonances and envelopes,
then placed in the yard with a reverb made of the walls' early reflections and
a decaying tail. A seed per sound makes every run write the same files.
"""

import os
import wave

import numpy as np
from scipy import signal

RATE = 44100
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Assets", "Sounds")


# ── building blocks ──────────────────────────────────────────────────────────

def t(seconds):
    return np.arange(int(seconds * RATE)) / RATE


def noise(rng, seconds):
    return rng.standard_normal(int(seconds * RATE))


def band(x, low=None, high=None, order=2):
    """Butterworth filter: high-pass above `low`, low-pass below `high`, band-pass with both."""
    if low and high:
        sos = signal.butter(order, [low, high], "bandpass", fs=RATE, output="sos")
    elif low:
        sos = signal.butter(order, low, "highpass", fs=RATE, output="sos")
    else:
        sos = signal.butter(order, high, "lowpass", fs=RATE, output="sos")
    return signal.sosfilt(sos, x)


def decay(seconds, tau, attack=0.0005):
    tt = t(seconds)
    return np.minimum(1.0, tt / attack) * np.exp(-tt / tau)


def sweep(f0, f1, seconds, tau=None):
    """A sine whose pitch falls exponentially from f0 to f1."""
    tt = t(seconds)
    k = tau or seconds / 3
    freq = f1 + (f0 - f1) * np.exp(-tt / k)
    return np.sin(2 * np.pi * np.cumsum(freq) / RATE)


def modes(rng, freqs, taus, seconds, spread=0.0):
    """Struck metal: inharmonic partials, each ringing away at its own rate."""
    tt = t(seconds)
    out = np.zeros_like(tt)
    for f, tau in zip(freqs, taus):
        f *= 1 + spread * rng.uniform(-1, 1)
        out += np.sin(2 * np.pi * f * tt + rng.uniform(0, 2 * np.pi)) * np.exp(-tt / tau) / len(freqs)
    return out


def at(x, seconds, length):
    """`x` placed `seconds` into a buffer `length` seconds long."""
    out = np.zeros(int(length * RATE))
    start = int(seconds * RATE)
    end = min(len(out), start + len(x))
    out[start:end] += x[:end - start]
    return out


def mix(*parts):
    n = max(len(p) for p in parts)
    out = np.zeros(n)
    for p in parts:
        out[:len(p)] += p
    return out


def yard(rng, x, wet=0.35, tail=1.4, slaps=((0.045, 0.5), (0.11, 0.35), (0.19, 0.25), (0.42, 0.12))):
    """The yard's acoustics: discrete echoes off walls and buildings, then a diffuse tail."""
    ir = np.zeros(int((tail + 0.5) * RATE))
    ir[0] = 1.0
    for delay, gain in slaps:
        i = int(delay * RATE)
        ir[i:i + 200] += wet * gain * band(rng.standard_normal(200), high=3000) * np.hanning(200) * 0.4
    diffuse = band(rng.standard_normal(len(ir)), high=2500) * np.exp(-np.arange(len(ir)) / RATE / (tail / 6.9))
    diffuse[:int(0.03 * RATE)] *= np.linspace(0, 1, int(0.03 * RATE))
    ir += wet * 0.04 * diffuse
    return signal.fftconvolve(x, ir)[:len(x) + len(ir) - 1]


def finish(x, peak=0.9, saturate=1.0):
    """Soft-clips (the punch of a gunshot is a little distortion), trims silence and normalises."""
    if saturate > 1.0:
        x = np.tanh(x / np.max(np.abs(x)) * saturate)
    x = x / np.max(np.abs(x)) * peak
    loud = np.nonzero(np.abs(x) > 1e-4)[0]
    x = x[:loud[-1] + 1] if len(loud) else x
    fade = min(len(x), int(0.01 * RATE))
    x[-fade:] *= np.linspace(1, 0, fade)
    return x


def loop(x, crossfade):
    """Makes `x` loop seamlessly by folding its last `crossfade` seconds over its start."""
    n = int(crossfade * RATE)
    head, body, tail = x[:n], x[n:-n], x[-n:]
    ramp = np.linspace(0, 1, n)
    return np.concatenate([head * ramp + tail * (1 - ramp), body])


def write(name, x):
    os.makedirs(OUT, exist_ok=True)
    data = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(data.tobytes())
    print(f"{name:18s} {len(x) / RATE:5.2f} s", flush=True)


def clack(rng, low=1800, high=7000, tau=0.012, body=None):
    """A metal part hitting its stop: a hard transient and a short ring."""
    x = band(noise(rng, 0.08), low, high) * decay(0.08, tau)
    ring = modes(rng, body or [2300, 3700, 5200], [0.02, 0.015, 0.01], 0.08, spread=0.08)
    return x * 0.6 + ring * 0.8


# ── weapons ──────────────────────────────────────────────────────────────────

def gunshot(seed, thump, crack, body_tau, tail, slaps):
    rng = np.random.default_rng(seed)
    n = 0.6
    snap = band(noise(rng, n), 2500) * decay(n, 0.0025)
    blast = band(noise(rng, n), 150, 4500) * decay(n, body_tau)
    boom = sweep(thump[0], thump[1], n, 0.03) * decay(n, body_tau * 2.2, 0.002)
    mech = at(clack(rng, 2500, 9000, 0.006), 0.018, n) * 0.25
    dry = crack * snap + blast * 1.1 + boom * 1.6 + mech
    return finish(yard(rng, dry, wet=0.6, tail=tail, slaps=slaps), saturate=3.5)


def reload_magazine(seed, release, seat, rack=None):
    rng = np.random.default_rng(seed)
    n = (rack or seat) + 0.35
    parts = [at(clack(rng, 2000, 8000, 0.01), release, n) * 0.6,
             at(band(noise(rng, 0.18), 1500, 6000) * np.hanning(int(0.18 * RATE)) * 0.25, release + 0.03, n),
             at(clack(rng, 600, 5000, 0.02, [900, 1700, 2900]), seat, n),
             at(band(noise(rng, 0.05), 100, 1200) * decay(0.05, 0.01), seat + 0.04, n) * 0.6]
    if rack:
        parts.extend([at(clack(rng, 1500, 7000, 0.008), rack, n) * 0.7,
                      at(clack(rng, 1200, 6000, 0.018, [1500, 2600, 4100]), rack + 0.12, n)])
    return finish(yard(rng, mix(*parts), wet=0.15, tail=0.5))


def reload_rifle():
    rng = np.random.default_rng(22)
    n = 2.4
    parts = [at(clack(rng, 1200, 6000, 0.012), 0.05, n) * 0.8,                    # bolt handle up
             at(band(noise(rng, 0.14), 900, 5000) * np.hanning(int(0.14 * RATE)) * 0.4, 0.12, n),  # bolt back
             at(clack(rng, 1500, 7000, 0.01), 0.27, n)]                          # bolt stop
    for i, when in enumerate((0.6, 0.85, 1.1, 1.35, 1.6)):                       # rounds pressed in
        parts.append(at(clack(rng, 2200, 8000, 0.006, [3100, 4700, 6100]), when + rng.uniform(-0.03, 0.03), n)
                     * (0.5 + 0.1 * i))
    parts += [at(band(noise(rng, 0.12), 900, 5000) * np.hanning(int(0.12 * RATE)) * 0.4, 1.86, n),  # forward
              at(clack(rng, 1000, 6000, 0.02, [1400, 2400, 3900]), 1.98, n),     # home
              at(clack(rng, 1500, 7000, 0.012), 2.1, n) * 0.8]                   # handle down
    return finish(yard(rng, mix(*parts), wet=0.15, tail=0.5))


def bolt_cycle():
    """Working the rifle's bolt between shots: up, back, forward, down."""
    rng = np.random.default_rng(25)
    n = 0.7
    parts = [at(clack(rng, 1200, 6000, 0.012), 0.0, n) * 0.7,
             at(band(noise(rng, 0.1), 900, 5000) * np.hanning(int(0.1 * RATE)) * 0.35, 0.06, n),
             at(clack(rng, 1500, 7000, 0.01), 0.17, n),
             at(band(noise(rng, 0.1), 900, 5000) * np.hanning(int(0.1 * RATE)) * 0.35, 0.27, n),
             at(clack(rng, 1000, 6000, 0.02, [1400, 2400, 3900]), 0.38, n),
             at(clack(rng, 1500, 7000, 0.012), 0.48, n) * 0.7]
    return finish(yard(rng, mix(*parts), wet=0.15, tail=0.5), peak=0.8)


def mag_drop():
    """An empty magazine landing on asphalt: a light, hollow clatter."""
    rng = np.random.default_rng(26)
    n = 0.6
    hit = modes(rng, [1900, 3100, 4700], [0.04, 0.03, 0.02], n, spread=0.05)
    bounce = at(modes(rng, [2100, 3400], [0.03, 0.02], 0.2, spread=0.05), 0.11, n) * 0.4
    return finish(yard(rng, hit + bounce + band(noise(rng, n), 1500) * decay(n, 0.005), wet=0.2, tail=0.5),
                  peak=0.55)


def dry_fire():
    rng = np.random.default_rng(23)
    return finish(mix(clack(rng, 2500, 9000, 0.004), at(clack(rng, 2000, 8000, 0.006), 0.03, 0.12) * 0.5))


def casing(seed):
    rng = np.random.default_rng(seed)
    n = 0.7
    parts = []
    when, level = 0.0, 1.0
    for _ in range(4):
        ring = modes(rng, [5200, 7900, 11300], [0.05, 0.03, 0.02], 0.2, spread=0.05)
        parts.append(at(ring * level, when, n))
        when += rng.uniform(0.06, 0.13) * level + 0.03
        level *= rng.uniform(0.35, 0.55)
    return finish(mix(*parts), peak=0.5)


def switch_weapon():
    rng = np.random.default_rng(24)
    n = 0.5
    cloth = band(noise(rng, 0.25), 400, 3000) * np.hanning(int(0.25 * RATE)) * 0.4
    return finish(mix(cloth, at(clack(rng, 1200, 6000, 0.015), 0.22, n)), peak=0.7)


# ── impacts ──────────────────────────────────────────────────────────────────

def impact_concrete(seed):
    rng = np.random.default_rng(seed)
    n = 0.5
    hit = band(noise(rng, n), 600, 6000) * decay(n, 0.012)
    thud = band(noise(rng, n), 80, 600) * decay(n, 0.03) * 0.8
    grit = np.zeros(int(n * RATE))
    for _ in range(14):  # chips and dust landing
        grit += at(band(noise(rng, 0.01), 2000, 9000) * decay(0.01, 0.0015), rng.uniform(0.02, 0.3), n) \
            * rng.uniform(0.05, 0.2)
    return finish(yard(rng, hit + thud + grit, wet=0.3, tail=0.6), peak=0.8, saturate=1.5)


def impact_metal(seed):
    rng = np.random.default_rng(seed)
    n = 0.9
    base = rng.uniform(700, 1100)
    ring = modes(rng, [base, base * 1.58, base * 2.47, base * 3.9, base * 5.3], [0.35, 0.22, 0.15, 0.08, 0.05], n,
                 spread=0.03)
    hit = band(noise(rng, n), 2000, 10000) * decay(n, 0.004)
    return finish(yard(rng, hit * 0.7 + ring * 1.2, wet=0.35, tail=0.8), peak=0.8, saturate=1.3)


def ricochet():
    rng = np.random.default_rng(31)
    n = 0.6
    whine = sweep(4200, 1500, n, 0.25) * decay(n, 0.18, 0.01)
    return finish(yard(rng, at(clack(rng), 0, n) + whine * 0.5, wet=0.4, tail=0.8), peak=0.6)


# ── the drones ───────────────────────────────────────────────────────────────

def drone_hum():
    """Two seconds of rotor buzz that loop: whole cycles of every periodic part."""
    rng = np.random.default_rng(41)
    n = 2.0
    tt = t(n + 0.25)
    buzz = signal.sawtooth(2 * np.pi * 120 * tt) * 0.25 + np.sin(2 * np.pi * 240 * tt) * 0.2
    blades = 0.7 + 0.3 * np.sin(2 * np.pi * 48 * tt)
    wash = band(rng.standard_normal(len(tt)), 300, 2500) * 0.6
    whine = np.sin(2 * np.pi * 1840 * tt) * 0.04
    x = band(buzz * blades, high=2000) + wash * (0.8 + 0.2 * np.sin(2 * np.pi * 3 * tt)) + whine
    return finish(loop(x, 0.25), peak=0.7)


def drone_shot():
    rng = np.random.default_rng(42)
    n = 0.5
    zap = sweep(2400, 260, n, 0.07) * decay(n, 0.08, 0.001)
    fm = np.sin(2 * np.pi * np.cumsum(900 + 400 * np.sin(2 * np.pi * 60 * t(n))) / RATE) * decay(n, 0.04)
    hiss = band(noise(rng, n), 3000) * decay(n, 0.02) * 0.4
    return finish(yard(rng, zap + fm * 0.4 + hiss, wet=0.4, tail=0.9), saturate=1.8)


def drone_alert():
    n = 0.5
    tone = np.concatenate([np.sin(2 * np.pi * 880 * t(0.12)), np.zeros(int(0.04 * RATE)),
                           np.sin(2 * np.pi * 1320 * t(0.18))])
    env = np.ones(len(tone))
    env[:200] = np.linspace(0, 1, 200)
    env[-400:] = np.linspace(1, 0, 400)
    rng = np.random.default_rng(43)
    radio = band(np.sign(tone) * 0.3 + tone * 0.7, 500, 3500) * env
    return finish(yard(rng, at(radio, 0, n), wet=0.25, tail=0.6), peak=0.6)


def drone_hit():
    rng = np.random.default_rng(44)
    n = 0.5
    clang = modes(rng, [1300, 2100, 3300, 4700], [0.12, 0.08, 0.05, 0.03], n, spread=0.05)
    crackle = np.zeros(int(n * RATE))
    for _ in range(40):  # sparks shorting across the hull
        crackle += at(band(noise(rng, 0.004), 3000) * decay(0.004, 0.0008), rng.uniform(0, 0.25), n) \
            * rng.uniform(0.1, 0.5)
    return finish(yard(rng, clang + crackle + band(noise(rng, n), 2000) * decay(n, 0.004), wet=0.3), saturate=1.5)


def explosion():
    rng = np.random.default_rng(45)
    n = 3.0
    crack = band(noise(rng, n), 1000) * decay(n, 0.01)
    boom = band(noise(rng, n), 20, 220, order=4) * decay(n, 0.45, 0.004) * 5.0
    body = band(noise(rng, n), 150, 1500) * decay(n, 0.2, 0.002) * 1.5
    thump = sweep(90, 30, n, 0.2) * decay(n, 0.35, 0.002) * 1.5
    debris = np.zeros(int(n * RATE))
    for _ in range(30):  # parts raining down on concrete and steel
        piece = modes(rng, [rng.uniform(1500, 4500)], [0.03], 0.1) if rng.random() < 0.5 else \
            band(noise(rng, 0.1), 1000, 6000) * decay(0.1, 0.01)
        debris += at(piece, rng.uniform(0.3, 1.8), n) * rng.uniform(0.02, 0.12)
    dry = crack + boom + body + thump + debris
    return finish(yard(rng, dry, wet=0.7, tail=2.5, slaps=((0.09, 0.5), (0.21, 0.4), (0.45, 0.3), (0.8, 0.15))),
                  saturate=2.5)


# ── the player ───────────────────────────────────────────────────────────────

def footstep(seed, heavy=1.0):
    rng = np.random.default_rng(seed)
    n = 0.35
    heel = band(noise(rng, n), 60, 400) * decay(n, 0.025 * heavy, 0.003) * 1.5 * heavy
    scuff = band(noise(rng, n), 1500, 7000) * decay(n, 0.02, 0.006) * 0.35
    grit = np.zeros(int(n * RATE))
    for _ in range(6):
        grit += at(band(noise(rng, 0.006), 3000, 9000) * decay(0.006, 0.001), rng.uniform(0.005, 0.06), n) \
            * rng.uniform(0.05, 0.15)
    # Only the nearest wall answers a footstep; a late echo would sound like a second step.
    return finish(yard(rng, heel + scuff + grit, wet=0.12, tail=0.4, slaps=((0.04, 0.4),)), peak=0.5 * min(1.6, heavy))


def jump():
    rng = np.random.default_rng(51)
    n = 0.35
    swish = band(noise(rng, n), 600, 4000) * np.hanning(int(n * RATE)) * 0.5
    return finish(mix(footstep(52) * 0.6, swish), peak=0.45)


def hurt():
    rng = np.random.default_rng(53)
    n = 0.8
    thud = band(noise(rng, n), 40, 300) * decay(n, 0.06, 0.002) * 2.0
    sting = band(noise(rng, n), 1500, 5000) * decay(n, 0.015)
    ring = np.sin(2 * np.pi * 3400 * t(n)) * decay(n, 0.35, 0.05) * 0.05
    return finish(thud + sting * 0.4 + ring, peak=0.8, saturate=1.6)


def hitmarker():
    rng = np.random.default_rng(54)
    return finish(modes(rng, [3200, 5100], [0.02, 0.012], 0.1) + band(noise(rng, 0.1), 4000) * decay(0.1, 0.002),
                  peak=0.5)


def kill():
    n = 0.6
    chime = np.sin(2 * np.pi * 1568 * t(n)) * decay(n, 0.15, 0.002) + \
        at(np.sin(2 * np.pi * 2093 * t(n)) * decay(n, 0.2, 0.002), 0.07, n)
    return finish(chime, peak=0.45)


def heartbeat():
    rng = np.random.default_rng(55)
    n = 0.9
    beat = band(noise(rng, 0.2), 30, 120, order=4) * decay(0.2, 0.04, 0.008)
    return finish(mix(at(beat, 0.0, n), at(beat * 0.7, 0.28, n)), peak=0.7)


# ── the game ─────────────────────────────────────────────────────────────────

def siren():
    rng = np.random.default_rng(61)
    n = 3.2
    tt = t(n)
    pitch = 520 + 380 * (0.5 - 0.5 * np.cos(2 * np.pi * tt / 1.6))
    tone = signal.sawtooth(2 * np.pi * np.cumsum(pitch) / RATE, 0.5)
    env = np.minimum(1, tt / 0.3) * np.minimum(1, (n - tt) / 0.6)
    horn = band(tone, 300, 3000) * env
    return finish(yard(rng, horn, wet=0.9, tail=2.0, slaps=((0.12, 0.6), (0.3, 0.4), (0.6, 0.25))), peak=0.55)


def ambience():
    """Twenty seconds of wind and a city's rumble, looping: no event in it repeats noticeably."""
    rng = np.random.default_rng(62)
    n = 20.0
    tt = t(n + 2.0)
    gusts = 0.6 + 0.4 * band(rng.standard_normal(len(tt)), high=0.3, order=1) * 40
    wind = band(rng.standard_normal(len(tt)), 200, 1200) * np.clip(gusts, 0.2, 1.4)
    rumble = band(rng.standard_normal(len(tt)), 25, 120, order=4) * 2.5
    hum = np.sin(2 * np.pi * 50 * tt) * 0.02 + np.sin(2 * np.pi * 100 * tt) * 0.01
    x = wind * 0.5 + rumble + hum
    for when in rng.uniform(1, n, 5):  # a far-off clank now and then
        x += at(modes(rng, [rng.uniform(400, 900), rng.uniform(1100, 1800)], [0.4, 0.25], 1.0)
                * 0.08, when, n + 2.0)
    return finish(loop(x, 2.0), peak=0.4)


def ui_click():
    rng = np.random.default_rng(63)
    return finish(clack(rng, 2000, 9000, 0.003)[:int(0.05 * RATE)], peak=0.4)


def game_over():
    rng = np.random.default_rng(64)
    n = 2.5
    tone = sweep(220, 70, n, 0.8) * decay(n, 0.8, 0.01)
    return finish(yard(rng, tone + band(noise(rng, n), 20, 200) * decay(n, 0.5) * 2.0, wet=0.8, tail=2.0), peak=0.7)


def main():
    write("pistol_shot", gunshot(11, (160, 55), 0.7, 0.035, 1.4, ((0.05, 0.4), (0.13, 0.3), (0.24, 0.2))))
    write("rifle_shot", gunshot(12, (110, 38), 1.2, 0.06, 2.4,
                                ((0.06, 0.5), (0.18, 0.45), (0.42, 0.3), (0.75, 0.18))))
    write("dry_fire", dry_fire())
    write("ak_shot", gunshot(13, (135, 48), 1.05, 0.039, 0.9, ((0.054, 0.35), (0.15, 0.25), (0.28, 0.1))))
    write("reload_pistol", reload_magazine(21, 0.30, 1.02))
    write("reload_empty", reload_magazine(23, 0.30, 1.04, 1.62))
    write("reload_ak", reload_magazine(24, 0.32, 1.22, 1.66))
    write("reload_rifle", reload_rifle())
    write("switch_weapon", switch_weapon())
    write("bolt_cycle", bolt_cycle())
    write("mag_drop", mag_drop())
    for i in range(3):
        write(f"casing_{i + 1}", casing(70 + i))
        write(f"impact_concrete_{i + 1}", impact_concrete(80 + i))
        write(f"impact_metal_{i + 1}", impact_metal(90 + i))
    write("ricochet", ricochet())
    write("drone_hum", drone_hum())
    write("drone_shot", drone_shot())
    write("drone_alert", drone_alert())
    write("drone_hit", drone_hit())
    write("explosion", explosion())
    for i in range(4):
        write(f"footstep_{i + 1}", footstep(100 + i))
    write("land", footstep(110, heavy=1.6))
    write("jump", jump())
    write("hurt", hurt())
    write("hitmarker", hitmarker())
    write("kill", kill())
    write("heartbeat", heartbeat())
    write("siren", siren())
    write("ambience", ambience())
    write("ui_click", ui_click())
    write("game_over", game_over())


if __name__ == "__main__":
    main()
