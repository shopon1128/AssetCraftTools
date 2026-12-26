"""生のバンドの楽器(金管・エレキベース・ドラムセット).

synth.py の部品(発振器・フィルタ・残響)を組み合わせて、1音・1打ぶんの波形を作る。譜面は持たない。
synth.py と分けるのは、ここが「楽器ごとの作り」の集まりで、楽器を足すたびに増えるため。
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

import synth

# ---------------------------------------------------------------------------
# 金管(トランペット・トロンボーン・ホルン・チューバ)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BrassPreset:
    """金管の作り。

    金管らしさは「強く吹くほど上の倍音が増える」ことと「吹き始めに低い倍音から順に立ち上がる(パァッと開く)」こと。
    ノコギリ波にフィルタを掛けただけだと、開き方が一様でシンセのブラスに聞こえるので、倍音の並びそのものを動かす。

    bell_hz: ベルの折れ点。ここより上の倍音が、吹く強さに応じて落ちる(楽器が大きいほど低い)。
    soft_slope / loud_slope: 折れ点より上の落ち方(大きいほど暗い)。弱く吹いたとき / 強く吹いたとき。
    open_sec: 吹き始めに音色が開くまでの時間。大きい楽器ほど遅い。
    formants: 決まった高さの響きの山 (Hz, Q, 音量)。ミュートの鼻にかかった色もここで作る。
    air: 息の音の量。
    """

    bell_hz: float
    soft_slope: float
    loud_slope: float
    open_sec: float
    formants: tuple[tuple[float, float, float], ...] = ()
    air: float = 0.02
    lowpass_hz: float = 12000.0
    highpass_hz: float = 60.0


BRASS_PRESETS: dict[str, BrassPreset] = {
    "trumpet": BrassPreset(1350.0, 4.4, 1.7, 0.022, ((1300.0, 3.0, 0.25), (2600.0, 4.0, 0.35)), 0.018, 12000.0, 160.0),
    # カップミュート。低い響きが抜けて、鼻にかかった遠い音になる(格納庫のラジオのような色)
    "trumpet_mute": BrassPreset(1500.0, 4.6, 2.6, 0.018, ((900.0, 3.5, 0.45), (1900.0, 5.0, 0.7)), 0.03, 7000.0, 320.0),
    "trombone": BrassPreset(640.0, 4.0, 1.55, 0.035, ((560.0, 3.0, 0.3), (1500.0, 4.0, 0.25)), 0.018, 9000.0, 70.0),
    # ベルが後ろを向いているので、上の倍音が丸く、遠くから聞こえる
    "horn": BrassPreset(480.0, 5.5, 3.2, 0.045, ((430.0, 2.5, 0.35),), 0.02, 5000.0, 70.0),
    "tuba": BrassPreset(290.0, 5.2, 3.0, 0.05, ((260.0, 2.5, 0.3),), 0.015, 3000.0, 35.0),
}
BRASS_MAX_PARTIALS = 40
BRASS_MAX_HZ = 14000.0
BRASS_SCOOP_SEMITONES = 0.35  # 吹き始めの音程のしゃくり。唇が音程をつかむまで少し低い
BRASS_SCOOP_SEC = 0.018
BRASS_DRIFT = 0.0012  # 息の揺れによる、ごく小さな音程の揺れ(比率)
BRASS_DRIFT_HZ = 5.0
BRASS_BUZZ_SEC = 0.012  # 舌を突いて吹き始める瞬間の「プッ」
BRASS_BUZZ = 0.10
# 同じ楽器を何人かで吹く(セクション)ときの、人数・入りのばらつき(秒)
BRASS_PLAYERS = 3
BRASS_ONSET_SEC = 0.012


def brass_preset(preset: str | BrassPreset) -> BrassPreset:
    """組み込みの名前(BRASS_PRESETS)か、定義ファイルで作った BrassPreset を受け取り、BrassPreset を返す."""
    if isinstance(preset, BrassPreset):
        return preset
    if preset not in BRASS_PRESETS:
        raise ValueError(f"未知の金管 '{preset}'(使えるのは {', '.join(BRASS_PRESETS)}、または BrassPreset)")
    return BRASS_PRESETS[preset]


def _brass_tone(freq: np.ndarray, n: int, p: BrassPreset, brightness: float, phase0: float) -> np.ndarray:
    """1人ぶんの倍音の合成。暗い並びと明るい並びを両方作り、吹き始めに暗いほうから明るいほうへ渡す."""
    f = float(np.median(freq))
    count = max(min(int(BRASS_MAX_HZ / f), BRASS_MAX_PARTIALS), 1)
    slope = p.soft_slope + (p.loud_slope - p.soft_slope) * float(np.clip(brightness, 0.0, 1.2))
    k = np.arange(1, count + 1)
    above = np.log1p((k * f / p.bell_hz) ** 2) * 0.5  # 折れ点より上でだけ大きくなる
    # 折れ点より下は、低い倍音ほどベルから出にくい(基音だけが太く残ると、金管ではなくオルガンに聞こえる)
    below = (k * f / p.bell_hz) / np.sqrt(1.0 + (k * f / p.bell_hz) ** 2)
    bright_amps = (0.25 + below) * np.exp(-slope * above)
    dark_amps = (0.25 + below) * np.exp(-(p.soft_slope + 2.0) * above)

    phase, _ = synth._phase(freq, n, phase0)
    theta = 2.0 * np.pi * phase
    # cos(kθ) は漸化式で求める(倍音ごとに cos を計算するより速い。1曲に千音以上あるため)。
    # 位相をそろえた cos の和は鋭い山の並びになり、強く吹いた金管の波形に近い
    twice = 2.0 * np.cos(theta)
    prev, cur = np.ones(n), 0.5 * twice
    bright, dark = np.zeros(n), np.zeros(n)
    for i in range(count):
        bright += bright_amps[i] * cur
        dark += dark_amps[i] * cur
        prev, cur = cur, twice * cur - prev
    t = np.arange(n) / synth.SAMPLE_RATE
    opening = 1.0 - np.exp(-((t / p.open_sec) ** 1.5))
    settle = 1.0 - 0.22 * (1.0 - np.exp(-t / 0.25))  # 吹き始めの勢いが、伸ばすうちに少し落ち着く
    mix = opening * settle
    return dark * (1.0 - mix) + bright * mix


def osc_brass(
    freq: np.ndarray, n: int, rng: np.random.Generator, preset: str | BrassPreset, brightness: float, section_cents: float
) -> np.ndarray:
    """金管。freq は時系列のまま使うので、音色のビブラート・しゃくりが効く.

    brightness: 0〜1、吹く強さ(大きいほど上の倍音が増え、輝いて硬くなる)。
    section_cents: 0 ならソロ。0 より大きいと BRASS_PLAYERS 人で吹くセクションになり、人ごとに音程と入りがずれる幅(セント)。
    """
    p = brass_preset(preset)
    freq = np.broadcast_to(np.asarray(freq, dtype=np.float64), (n,))
    t = np.arange(n) / synth.SAMPLE_RATE
    out = np.zeros(n)
    players = BRASS_PLAYERS if section_cents > 0.0 else 1
    for _ in range(players):
        cents = rng.uniform(-section_cents, section_cents)
        delay = int(rng.uniform(0.0, BRASS_ONSET_SEC) * synth.SAMPLE_RATE) if section_cents > 0.0 else 0
        scoop = -BRASS_SCOOP_SEMITONES * rng.uniform(0.6, 1.3) * np.exp(-t / BRASS_SCOOP_SEC)
        drift = 1.0 + synth._slow_noise(rng, n, BRASS_DRIFT_HZ, BRASS_DRIFT)
        voice = _brass_tone(freq * 2.0 ** (cents / 1200.0 + scoop / 12.0) * drift, n, p, brightness, rng.uniform())
        # n より長くずらすことは無いが、とても短い音でも形が崩れないよう長さを合わせる
        delay = min(delay, n)
        out[delay:] += voice[: n - delay]
    if p.formants:
        out = out + synth.resonate(out, p.formants)
    peak = float(np.max(np.abs(out)))
    if peak > 0.0:
        out = out / peak
    noise = rng.uniform(-1.0, 1.0, n)
    buzz = np.exp(-t / BRASS_BUZZ_SEC)
    air = synth.bandpass(noise, max(p.bell_hz * 0.8, 200.0), min(p.bell_hz * 5.0, 9000.0))
    out = out + air * (p.air + BRASS_BUZZ * buzz) * (0.5 + brightness)
    out = synth.highpass(synth.lowpass(out, p.lowpass_hz), p.highpass_hz)
    peak = float(np.max(np.abs(out)))
    return out / peak if peak > 0.0 else out


# ---------------------------------------------------------------------------
# エレキベース
# ---------------------------------------------------------------------------

EBASS_PARTIALS = 26
EBASS_INHARMONICITY = 0.00012
EBASS_PLUCK_POINT = 0.17  # 弦をはじく位置(全長に対する割合)。ブリッジに近いほど硬い
EBASS_PICKUP_POINT = 0.24  # 音を拾う位置。ここが節になる倍音は聞こえない(エレキベースのくぐもった芯の元)
EBASS_REFERENCE_HZ = 55.0
EBASS_CLICK_SEC = 0.006


def osc_ebass(freq: np.ndarray | float, n: int, rng: np.random.Generator, decay: float, brightness: float) -> np.ndarray:
    """指で弾くエレキベース。音程は発音の瞬間で固定する.

    pluck(弦をはじいた音そのもの)はウッドベース寄りになる。こちらは、はじく位置と音を拾う位置で倍音を選び、
    低い芯が長く残る音にする。decay: 55Hz の基音が 1/e になる秒。brightness: 0〜1、指の当たりの硬さ。
    """
    f = float(np.asarray(freq, dtype=np.float64).flat[0])
    t = np.arange(n) / synth.SAMPLE_RATE
    tau0 = decay * (EBASS_REFERENCE_HZ / f) ** 0.4
    bright = float(np.clip(brightness, 0.0, 1.0))
    out = np.zeros(n)
    for k in range(1, EBASS_PARTIALS + 1):
        fk = k * f * np.sqrt(1.0 + EBASS_INHARMONICITY * k * k)
        if fk > 6000.0:
            break
        amp = abs(np.sin(np.pi * k * EBASS_PLUCK_POINT)) * abs(np.sin(np.pi * k * EBASS_PICKUP_POINT)) / k ** (1.5 - 0.7 * bright)
        out += amp * np.exp(-t / (tau0 / (1.0 + 0.45 * (k - 1)))) * np.sin(2.0 * np.pi * fk * t)
    peak = float(np.max(np.abs(out)))
    out = out / peak if peak > 0.0 else out
    click = synth.bandpass(rng.uniform(-1.0, 1.0, n), 700.0, 3500.0) * np.exp(-t / EBASS_CLICK_SEC)
    out = np.tanh(1.4 * (out + (0.08 + 0.25 * bright) * click))
    peak = float(np.max(np.abs(out)))
    return out / peak if peak > 0.0 else out


# ---------------------------------------------------------------------------
# 生のドラムセット
# ---------------------------------------------------------------------------

# 丸い太鼓の皮の響きの比(基音を 1 とする)。整数倍に並ばないので、音程がはっきりしない「ドン」になる
HEAD_MODES: tuple[tuple[float, float, float], ...] = ((1.0, 1.0, 1.0), (1.59, 0.45, 1.7), (2.14, 0.28, 2.4), (2.30, 0.2, 2.6), (2.65, 0.14, 3.2), (2.92, 0.1, 3.6))
ROOM_SEC = 0.22  # ドラムを置いた部屋の響き。録音したドラムらしさは、この短い響きで決まる
ROOM_DECAY_SEC = 0.3
ROOM_REFLECTIONS = 12


def _room(x: np.ndarray, rng: np.random.Generator, amount: float) -> np.ndarray:
    """短い部屋の響きを混ぜる(最初の数回の反射 + すぐ消える残響)."""
    n = int(ROOM_SEC * synth.SAMPLE_RATE)
    t = np.arange(n) / synth.SAMPLE_RATE
    ir = rng.standard_normal(n) * np.exp(-t * 6.9 / ROOM_DECAY_SEC) * np.minimum(t / 0.012, 1.0) * 0.35
    for _ in range(ROOM_REFLECTIONS):
        ir[int(rng.uniform(0.004, 0.045) * synth.SAMPLE_RATE)] += rng.uniform(0.5, 1.5) * rng.choice((-1.0, 1.0))
    ir = synth.lowpass(ir, 6500.0)
    ir /= np.sqrt(np.sum(ir**2))
    wet = np.convolve(x, ir) if len(x) < 2000 else synth.signal.fftconvolve(x, ir)
    out = np.zeros(len(wet))
    out[: len(x)] = x
    return out + amount * wet


def _head(n: int, rng: np.random.Generator, hz: float, drop: float, drop_sec: float, tau: float, modes: int = 6) -> np.ndarray:
    """太鼓の皮。叩いた瞬間は皮が張って音程が高く、すぐ下がる(drop は最初に何倍高いか)."""
    t = np.arange(n) / synth.SAMPLE_RATE
    glide = 1.0 + drop * np.exp(-t / drop_sec)
    out = np.zeros(n)
    for ratio, amp, speed in HEAD_MODES[:modes]:
        out += amp * synth.osc_sine(hz * ratio * glide, n, rng.uniform(0.0, 0.05)) * np.exp(-t / (tau / speed))
    return out


def _metal(n: int, rng: np.random.Generator, low: float, high: float, count: int, tau_low: float, tau_high: float) -> np.ndarray:
    """シンバルの金属。ばらばらの高さの響きを大勢重ね、高い響きほど早く消す.

    ノイズをフィルタに通しただけだと「シャー」という風の音になる。細い響きの集まりにすると金属の「シャァン」になる。
    """
    t = np.arange(n) / synth.SAMPLE_RATE
    out = np.zeros(n)
    hz = low * (high / low) ** rng.uniform(0.0, 1.0, count)
    phases = rng.uniform(0.0, 2.0 * np.pi, count)
    # 高さの近い響きをまとめて減衰させる(1本ずつ減衰を掛けると遅い)
    order = np.argsort(hz)
    for group in np.array_split(order, 10):
        band = np.zeros(n)
        for i in group:
            band += np.sin(2.0 * np.pi * hz[i] * t + phases[i])
        rate = np.log(float(np.mean(hz[group])) / low) / np.log(high / low)
        band *= np.exp(-t / (tau_low * (tau_high / tau_low) ** rate))
        out += band
    return out / np.sqrt(count)


def _norm(x: np.ndarray) -> np.ndarray:
    return x / max(float(np.max(np.abs(x))), 1e-9)


def live_kick(rng: np.random.Generator) -> np.ndarray:
    """バスドラム。フェルトの撥が当たる「ト」と、胴の太い「ドン」."""
    n = int(0.42 * synth.SAMPLE_RATE)
    t = np.arange(n) / synth.SAMPLE_RATE
    body = _head(n, rng, 60.0, 1.3, 0.018, 0.11, modes=3)
    beater = synth.bandpass(rng.uniform(-1.0, 1.0, n), 1800.0, 5500.0) * np.exp(-t / 0.005)
    thud = synth.lowpass(rng.uniform(-1.0, 1.0, n), 420.0) * np.exp(-t / 0.03)
    # 当たりの音を強めに残す。低い胴の音だけだと、小さいスピーカーでは拍が聞こえない
    return _norm(_room(np.tanh(1.5 * (body + 1.1 * thud)) + 1.5 * beater, rng, 0.13))


def live_snare(rng: np.random.Generator) -> np.ndarray:
    """スネア。皮の「タン」と、裏の響き線の「ザッ」。響き線は皮より少し遅れて鳴り、長く残る."""
    n = int(0.36 * synth.SAMPLE_RATE)
    t = np.arange(n) / synth.SAMPLE_RATE
    head = _head(n, rng, 192.0 * rng.uniform(0.985, 1.015), 0.35, 0.012, 0.075)
    stick = synth.highpass(rng.uniform(-1.0, 1.0, n), 2500.0) * np.exp(-t / 0.0025)
    rattle = synth.bandpass(rng.uniform(-1.0, 1.0, n), 1700.0, 9500.0)
    wires = rattle * (0.75 * np.exp(-t / 0.045) + 0.25 * np.exp(-t / 0.13)) * np.minimum(t / 0.0015, 1.0)
    return _norm(_room(np.tanh(1.3 * (0.5 * head + 0.5 * stick + 1.5 * wires)), rng, 0.22))


def live_rim(rng: np.random.Generator) -> np.ndarray:
    """リムショット(クロススティック)。木の「コッ」."""
    n = int(0.14 * synth.SAMPLE_RATE)
    t = np.arange(n) / synth.SAMPLE_RATE
    hit = rng.uniform(-1.0, 1.0, n) * np.exp(-t / 0.004)
    tone = synth.resonate(hit, ((480.0, 7.0, 0.6), (1150.0, 9.0, 1.0), (1750.0, 12.0, 0.7), (3100.0, 9.0, 0.3)))
    return _norm(_room(tone, rng, 0.2))


def live_hat(rng: np.random.Generator) -> np.ndarray:
    """閉じたハイハット."""
    n = int(0.11 * synth.SAMPLE_RATE)
    t = np.arange(n) / synth.SAMPLE_RATE
    metal = _metal(n, rng, 3500.0, 15000.0, 90, 0.045, 0.022)
    chick = synth.highpass(rng.uniform(-1.0, 1.0, n), 6000.0) * np.exp(-t / 0.012)
    return _norm(_room(synth.highpass(metal + 0.8 * chick, 4500.0), rng, 0.08))


def live_hat_open(rng: np.random.Generator) -> np.ndarray:
    """開いたハイハット。2枚の皿がこすれ合って「シャー」と残る."""
    n = int(0.55 * synth.SAMPLE_RATE)
    t = np.arange(n) / synth.SAMPLE_RATE
    metal = _metal(n, rng, 3000.0, 14000.0, 140, 0.26, 0.17)
    sizzle = synth.bandpass(rng.uniform(-1.0, 1.0, n), 5000.0, 14000.0) * np.exp(-t / 0.16)
    return _norm(_room(synth.highpass(metal + 0.7 * sizzle, 3800.0), rng, 0.08))


def live_hat_pedal(rng: np.random.Generator) -> np.ndarray:
    """足で閉じたハイハットの「チッ」."""
    n = int(0.08 * synth.SAMPLE_RATE)
    return _norm(_room(synth.highpass(_metal(n, rng, 2800.0, 11000.0, 70, 0.025, 0.014), 3200.0), rng, 0.08))


def live_ride(rng: np.random.Generator) -> np.ndarray:
    """ライドシンバル。棒の先が当たる「チン」と、奥で鳴り続ける薄い「ワー」."""
    n = int(1.4 * synth.SAMPLE_RATE)
    t = np.arange(n) / synth.SAMPLE_RATE
    ping = sum(np.sin(2.0 * np.pi * hz * t) * np.exp(-t / tau) for hz, tau in ((3150.0, 0.16), (4320.0, 0.12), (5570.0, 0.09), (2260.0, 0.2)))
    wash = _metal(n, rng, 700.0, 12000.0, 160, 0.5, 0.35)
    tick = synth.highpass(rng.uniform(-1.0, 1.0, n), 6000.0) * np.exp(-t / 0.002)
    return _norm(_room(synth.highpass(0.3 * ping + 0.45 * wash + 0.5 * tick, 700.0), rng, 0.06))


def live_ride_bell(rng: np.random.Generator) -> np.ndarray:
    """ライドの真ん中の山を叩いた「カーン」."""
    n = int(1.3 * synth.SAMPLE_RATE)
    t = np.arange(n) / synth.SAMPLE_RATE
    bell = sum(a * np.sin(2.0 * np.pi * hz * t) * np.exp(-t / tau) for hz, a, tau in ((830.0, 0.8, 0.4), (1690.0, 1.0, 0.32), (2570.0, 0.8, 0.24), (3920.0, 0.5, 0.16), (5230.0, 0.35, 0.1)))
    wash = _metal(n, rng, 900.0, 11000.0, 110, 0.4, 0.3)
    return _norm(_room(0.5 * bell + 0.35 * wash, rng, 0.06))


def live_crash(rng: np.random.Generator) -> np.ndarray:
    """クラッシュシンバル。叩いた直後に高い響きがわっと満ちて、ゆっくり消える."""
    n = int(2.6 * synth.SAMPLE_RATE)
    t = np.arange(n) / synth.SAMPLE_RATE
    metal = _metal(n, rng, 380.0, 13000.0, 300, 1.1, 0.42) * (0.35 + 0.65 * np.minimum(t / 0.03, 1.0))
    burst = synth.highpass(rng.uniform(-1.0, 1.0, n), 3500.0) * np.exp(-t / 0.05)
    return _norm(_room(synth.highpass(metal + 0.6 * burst, 350.0), rng, 0.08))


def _live_tom(rng: np.random.Generator, hz: float, tau: float) -> np.ndarray:
    n = int((tau * 3.5 + 0.1) * synth.SAMPLE_RATE)
    t = np.arange(n) / synth.SAMPLE_RATE
    stick = synth.bandpass(rng.uniform(-1.0, 1.0, n), 1500.0, 6000.0) * np.exp(-t / 0.005)
    return _norm(_room(np.tanh(1.3 * _head(n, rng, hz, 0.45, 0.035, tau)) + 1.1 * stick, rng, 0.18))


def live_tom_high(rng: np.random.Generator) -> np.ndarray:
    return _live_tom(rng, 158.0, 0.17)


def live_tom_mid(rng: np.random.Generator) -> np.ndarray:
    return _live_tom(rng, 116.0, 0.21)


def live_tom_low(rng: np.random.Generator) -> np.ndarray:
    return _live_tom(rng, 78.0, 0.27)


# 弱く叩いたときの暗さ。強さ 1 で全域、0.1 でこの高さ(Hz)まで
SOFT_HIT_HZ = 2200.0
FULL_HIT_HZ = 19000.0


def soften_hit(hit: np.ndarray, velocity: float) -> np.ndarray:
    """弱い打ほど暗くする。生の太鼓は音量だけでなく音色も変わる(音量だけ下げると、遠くの同じ音に聞こえる)."""
    if velocity >= 1.0:
        return hit
    return synth.lowpass(hit, SOFT_HIT_HZ * (FULL_HIT_HZ / SOFT_HIT_HZ) ** velocity, order=1)
