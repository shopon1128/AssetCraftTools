"""AirFun の効果音(sound_defs.py から読み込む。方針と一覧はそちらの冒頭).

「見た目はおもちゃ、音だけ本物」にするための作り方:
    銃声   = 空気を裂く「パッ」 + 噴き出す火薬の「ドッ」 + 胸に来る低音 + 機械の動く金属音
    爆発   = 割れる音 → 膨らむ火の玉 → 低い衝撃 → 遅れて転がる地鳴りと破片。屋外の響き(outdoor)で返す
    ジェット = 低い噴流のうねり + 高いタービンの唸り

連射・連打される音は、少しずつ違う変奏を作る(同じ波形のくり返しは機械の音に聞こえる)。
"""

from __future__ import annotations

from sound_api import Layer, SeDef

SE: dict[str, SeDef] = {}


def _add(name: str, *takes: SeDef) -> None:
    """変奏つきで登録する。1つ目は name、2つ目からは name_2, name_3 …."""
    for i, take in enumerate(takes, start=1):
        SE[name if i == 1 else f"{name}_{i}"] = take


# ---------------------------------------------------------------------------
# 銃
# ---------------------------------------------------------------------------


def _gunshot(
    size: float, dur: float, tone: float, metal: tuple[float, ...], gain_db: float, crack: float = 0.9, reverb: float = 0.0, notes: str = ""
) -> SeDef:
    """銃声。size: 口径の感じ(1 で機関銃。大きいほど低く長い)、tone: 高さのずらし(変奏用)、metal: 機械の金属音の高さ."""
    return SeDef(
        layers=(
            # 弾が空気を裂く音
            Layer("noise", dur=0.05, gain=1.5 * crack, attack=0.0002, tau=0.007 * size**0.5, highpass_hz=1800.0 * tone),
            # 銃口から噴き出す火薬。銃声の芯なので一番大きくする(低音に頼ると、小さいスピーカーで消える)
            Layer("noise", dur=dur, gain=1.9, attack=0.0006, tau=0.030 * size, lowpass_sweep=(6500.0 * tone / size**0.4, 520.0), highpass_hz=150.0, drive=2.4),
            # 「ダン」の胴。重さはここで決まる(200〜900Hz は、どのスピーカーでも聞こえる)
            Layer("noise", dur=dur, gain=6.0, attack=0.0008, tau=0.034 * size, lowpass_hz=820.0 * tone / size**0.3, highpass_hz=190.0 / size**0.3, release=0.03),
            # 腹に来る低音
            Layer("sine", dur=dur, gain=0.75, f0=180.0 * tone / size**0.45, f1=58.0 / size**0.35, pitch_tau=0.016 * size, attack=0.0008, tau=0.034 * size, release=0.03),
            # 銃が動く金属音
            Layer("noise", dur=0.12, gain=2.6, start=0.014, attack=0.0006, tau=0.016, resonators=tuple((hz * tone, 18.0, 0.5) for hz in metal)),
            # 遠くへ抜けていく尾
            Layer("noise", dur=dur, gain=0.35, start=0.01, attack=0.006, tau=0.075 * size, lowpass_hz=1800.0, highpass_hz=260.0, release=0.04),
        ),
        gain_db=gain_db, drive=1.5, reverb_send=reverb, space="outdoor", notes=notes,
    )


_add(
    "se_gun_machine",
    *(_gunshot(1.0, 0.34, tone, metal, -6.0, notes="機関銃。1秒10発。重い「ダン」") for tone, metal in (
        (1.00, (1850.0, 2900.0, 4300.0)), (0.94, (1720.0, 3050.0, 4100.0)), (1.06, (1950.0, 2760.0, 4520.0)),
    )),
)
_add(
    "se_gun_gatling",
    *(_gunshot(0.72, 0.17, tone, metal, -8.0, crack=1.1, notes="ガトリング。1秒20発。つながって「ブォォォ」") for tone, metal in (
        (1.10, (2300.0, 3400.0, 5200.0)), (1.02, (2150.0, 3650.0, 4900.0)), (1.18, (2450.0, 3200.0, 5500.0)),
    )),
)
_add(
    "se_gun_cannon",
    *(_gunshot(2.7, 0.95, tone, metal, -2.0, crack=1.2, reverb=0.32, notes="機関砲。0.45秒に1発。「ドゴォン」と空に響く") for tone, metal in (
        (1.00, (820.0, 1480.0, 2300.0)), (0.94, (760.0, 1560.0, 2200.0)),
    )),
)
_add(
    "se_gun_enemy",
    *(_gunshot(0.85, 0.22, tone, metal, -8.0, crack=0.6, notes="敵の銃。遠くで鳴る乾いた「タタタ」。自分の銃より軽く") for tone, metal in (
        (1.30, (1500.0, 2500.0)), (1.22, (1420.0, 2650.0)),
    )),
)
_add(
    "se_gun_turret",
    *(_gunshot(1.35, 0.32, tone, metal, -6.0, crack=0.6, notes="爆撃機の砲台。「ドン、ドン」と間の空いた太い音") for tone, metal in (
        (1.05, (1100.0, 1900.0)), (0.98, (1040.0, 2020.0)),
    )),
)


# ---------------------------------------------------------------------------
# ミサイルとロケット
# ---------------------------------------------------------------------------


def _launch(dur: float, burn: float, bright: float, thump: float, gain_db: float, notes: str) -> SeDef:
    """発射。押し出される「ドッ」のあと、噴射が「シュゴォォ」と遠ざかる。burn: 噴射の長さ、bright: 噴射の明るさ."""
    return SeDef(
        layers=(
            Layer("noise", dur=0.12, gain=0.8, attack=0.0008, tau=0.018, lowpass_hz=5200.0),
            Layer("sine", dur=0.4, gain=thump, f0=130.0, f1=42.0, pitch_tau=0.03, tau=0.09),
            Layer("noise", dur=dur, gain=1.0, start=0.012, attack=0.02, hold=burn * 0.35, tau=burn, lowpass_sweep=(9000.0 * bright, 480.0),
                  highpass_hz=140.0, wobble_rate=38.0, wobble_depth=0.35, drive=1.8),
            Layer("noise", dur=dur, gain=0.75, start=0.012, attack=0.03, hold=burn * 0.2, tau=burn * 0.8, bandpass_sweep=(1500.0 * bright, 520.0, 1.6)),
            Layer("noise", dur=dur, gain=0.6, start=0.03, attack=0.04, tau=burn * 1.2, lowpass_hz=190.0, wobble_rate=16.0, wobble_depth=0.5, release=0.1),
            # 噴流の太い「ゴォォ」
            Layer("noise", dur=dur, gain=4.2, start=0.015, attack=0.015, hold=burn * 0.3, tau=burn * 0.9, lowpass_hz=900.0, highpass_hz=200.0, wobble_rate=30.0, wobble_depth=0.3, release=0.1),
        ),
        gain_db=gain_db, drive=1.3, reverb_send=0.18, space="outdoor", notes=notes,
    )


_add("se_launch_missile", _launch(1.8, 0.42, 1.0, 1.0, -3.0, "誘導ミサイル。「ドシュゴォォ…」と飛んでいく"))
_add(
    "se_launch_rocket",
    _launch(1.1, 0.20, 1.15, 1.3, -3.0, "ロケット。「ドシュッ」と短く重い"),
    _launch(1.1, 0.22, 1.02, 1.3, -3.0, "ロケットの変奏"),
)
_add(
    "se_launch_micro",
    _launch(0.8, 0.14, 1.45, 0.6, -7.0, "マイクロミサイル。続けて「シュパパッ」"),
    _launch(0.8, 0.13, 1.60, 0.6, -7.0, "マイクロミサイルの変奏"),
    _launch(0.8, 0.15, 1.32, 0.6, -7.0, "マイクロミサイルの変奏"),
)


# ---------------------------------------------------------------------------
# 爆発
# ---------------------------------------------------------------------------


def _blast(start: float, size: float, gain: float = 1.0) -> tuple[Layer, ...]:
    """爆発1回ぶん。size: 大きさ(1 で戦闘機1機。大きいほど低く、長い)."""
    return (
        Layer("noise", dur=0.12, gain=1.9 * gain, start=start, attack=0.0003, tau=0.014, highpass_hz=1100.0),
        Layer("noise", dur=1.6 * size, gain=1.5 * gain, start=start, attack=0.0015, hold=0.035 * size, tau=0.17 * size,
              lowpass_sweep=(9000.0 / size**0.3, 220.0), drive=2.6),
        Layer("sine", dur=1.2 * size, gain=0.95 * gain, start=start, f0=130.0 / size**0.4, f1=36.0, pitch_tau=0.055 * size, attack=0.001, tau=0.20 * size, drive=1.2, release=0.1),
        # 遅れて来る、低くうねる地鳴り
        Layer("noise", dur=2.6 * size, gain=1.0 * gain, start=start + 0.05, attack=0.06, tau=0.50 * size, lowpass_hz=190.0,
              wobble_rate=11.0, wobble_depth=0.55, release=0.3),
        # 火の玉が膨らむ「ゴォッ」。重さはここで決まる
        Layer("noise", dur=2.0 * size, gain=5.0 * gain, start=start, attack=0.004, hold=0.05 * size, tau=0.26 * size, lowpass_hz=850.0 / size**0.3, highpass_hz=170.0 / size**0.3,
              wobble_rate=17.0, wobble_depth=0.35, release=0.2),
    )


def _debris(start: float, dur: float, gain: float, metal: bool) -> tuple[Layer, ...]:
    """飛び散る破片。metal なら金属片の「チャリン」が混ざる."""
    layers = (Layer("crackle", dur=dur, gain=gain, start=start, attack=0.02, tau=dur * 0.35, density=70.0, lowpass_hz=4200.0, highpass_hz=500.0),)
    if metal:
        layers += (Layer("crackle", dur=dur, gain=gain * 1.6, start=start + 0.05, attack=0.02, tau=dur * 0.4, density=22.0,
                         resonators=((1240.0, 30.0, 0.8), (2110.0, 36.0, 0.7), (3370.0, 40.0, 0.5), (4900.0, 40.0, 0.3))),)
    return layers


_add(
    "se_explosion_small",
    SeDef((*_blast(0.0, 1.0), *_debris(0.12, 1.3, 1.2, metal=True)), gain_db=-2.0, drive=1.3, reverb_send=0.38, space="outdoor", notes="敵の戦闘機・高速機の撃墜。「ドゴォォン…」"),
    SeDef((*_blast(0.0, 0.9), *_blast(0.09, 0.6, 0.6), *_debris(0.15, 1.2, 1.2, metal=True)), gain_db=-2.0, drive=1.3, reverb_send=0.38, space="outdoor", notes="変奏。2つ続けて弾ける"),
    SeDef((*_blast(0.0, 1.12), *_debris(0.10, 1.5, 1.5, metal=True)), gain_db=-2.0, drive=1.3, reverb_send=0.38, space="outdoor", notes="変奏。少し低い"),
)
_add(
    "se_explosion_large",
    SeDef(
        (*_blast(0.0, 1.3, 0.8), *_blast(0.22, 1.1, 0.7), *_blast(0.55, 2.0, 1.2), *_debris(0.7, 2.4, 1.3, metal=True)),
        gain_db=0.0, drive=1.4, reverb_send=0.5, space="outdoor", notes="爆撃機の撃墜。小さく2回弾けてから、本命の大爆発",
    ),
)
_add(
    "se_explosion_player",
    SeDef(
        (
            *_blast(0.0, 1.6, 1.1), *_blast(0.30, 1.0, 0.5), *_debris(0.25, 2.0, 1.3, metal=True),
            # 止まっていくエンジン
            Layer("saw", dur=2.0, gain=0.16, start=0.1, f0=620.0, f1=70.0, pitch_tau=0.6, attack=0.05, tau=0.8, lowpass_hz=1500.0, vibrato_rate=9.0, vibrato_depth=0.5),
        ),
        gain_db=0.0, drive=1.4, reverb_send=0.5, space="outdoor", notes="自機の撃墜。エンジンの止まる音を混ぜて、終わったと分からせる",
    ),
)
_add(
    "se_hit_missile",
    SeDef((*_blast(0.0, 0.8), *_debris(0.08, 0.8, 0.8, metal=False)), gain_db=-4.0, drive=1.3, reverb_send=0.28, space="outdoor", notes="誘導ミサイル・ロケットの着弾"),
    SeDef((*_blast(0.0, 0.72), *_debris(0.06, 0.8, 0.9, metal=False)), gain_db=-4.0, drive=1.3, reverb_send=0.28, space="outdoor", notes="変奏"),
)
_add(
    "se_hit_micro",
    SeDef(_blast(0.0, 0.45), gain_db=-7.0, drive=1.3, reverb_send=0.16, space="outdoor", notes="マイクロミサイルの着弾。何発も重なるので短く"),
    SeDef(_blast(0.0, 0.52), gain_db=-7.0, drive=1.3, reverb_send=0.16, space="outdoor", notes="変奏"),
    SeDef(_blast(0.0, 0.40), gain_db=-7.0, drive=1.3, reverb_send=0.16, space="outdoor", notes="変奏"),
)


# ---------------------------------------------------------------------------
# 当たる・ぶつかる
# ---------------------------------------------------------------------------


def _metal_hit(tone: float, ring: tuple[float, ...], gain_db: float) -> SeDef:
    """弾が装甲に当たる「ガキン」."""
    return SeDef(
        layers=(
            Layer("noise", dur=0.03, gain=1.0, attack=0.0002, tau=0.005, highpass_hz=1500.0),
            Layer("noise", dur=0.28, gain=7.0, attack=0.0003, tau=0.038, resonators=tuple((hz * tone, 24.0, 0.6) for hz in ring), release=0.05),
            Layer("sine", dur=0.12, gain=0.4, f0=310.0 * tone, f1=140.0, pitch_tau=0.012, tau=0.018, release=0.03),
        ),
        gain_db=gain_db, drive=1.4, notes="弾が当たる「ガキン」。1秒に20回鳴りうるので短く",
    )


_add("se_hit_bullet", _metal_hit(1.0, (880.0, 1730.0, 2650.0, 4100.0), -9.0), _metal_hit(1.0, (960.0, 1610.0, 2890.0, 3800.0), -9.0), _metal_hit(1.0, (810.0, 1890.0, 2480.0, 4450.0), -9.0))


def _cloud_burst(tone: float) -> SeDef:
    """雲に突っ込む「ボフッ」。硬い音を入れない(雲はぶつかる物ではないと分かるように)."""
    return SeDef(
        (
            Layer("noise", dur=0.6, gain=3.0, attack=0.018, tau=0.085, lowpass_sweep=(1300.0 * tone, 240.0), highpass_hz=90.0, release=0.1),
            Layer("noise", dur=0.7, gain=0.8, start=0.02, attack=0.06, tau=0.13, bandpass_sweep=(2600.0 * tone, 900.0, 0.9), release=0.12),
        ),
        gain_db=-10.0, notes="雲を突き抜けた「ボフッ」",
    )


_add("se_cloud_burst", _cloud_burst(1.0), _cloud_burst(0.9), _cloud_burst(1.12))


def _damage(tone: float) -> SeDef:
    return SeDef(
        layers=(
            Layer("noise", dur=0.05, gain=1.2, attack=0.0003, tau=0.008, highpass_hz=1500.0),
            Layer("noise", dur=0.4, gain=1.6, attack=0.0006, tau=0.045, lowpass_sweep=(5200.0 * tone, 300.0), drive=2.4, release=0.05),
            Layer("sine", dur=0.42, gain=0.9, f0=160.0 * tone, f1=52.0, pitch_tau=0.022, tau=0.070, release=0.1),
            # 機体の外板が震える
            Layer("noise", dur=0.5, gain=4.0, start=0.008, attack=0.001, tau=0.085, release=0.08,
                  resonators=((340.0 * tone, 16.0, 0.9), (610.0 * tone, 20.0, 0.7), (1130.0 * tone, 24.0, 0.45)), wobble_rate=45.0, wobble_depth=0.4),
        ),
        gain_db=-3.0, drive=1.5, notes="自機の被弾。操縦席の中で聞く「ドガッ」。ほかの音に埋もれさせない",
    )


_add("se_player_hit", _damage(1.0), _damage(0.92), _damage(1.08))
_add(
    "se_player_crash",
    SeDef(
        layers=(
            Layer("noise", dur=0.06, gain=1.0, attack=0.0004, tau=0.010, highpass_hz=1000.0),
            Layer("noise", dur=0.7, gain=1.2, attack=0.001, tau=0.10, lowpass_sweep=(3200.0, 180.0), drive=2.6),
            Layer("sine", dur=0.8, gain=0.95, f0=115.0, f1=38.0, pitch_tau=0.04, tau=0.15, release=0.1),
            # 岩が砕ける
            Layer("crackle", dur=0.9, gain=4.5, start=0.02, attack=0.004, tau=0.22, density=160.0, lowpass_hz=2600.0, highpass_hz=260.0),
            # 外板が岩をこする
            Layer("noise", dur=0.7, gain=3.0, start=0.05, attack=0.03, tau=0.16,
                  resonators=((1450.0, 18.0, 0.7), (2320.0, 22.0, 0.6), (3480.0, 26.0, 0.4)), wobble_rate=60.0, wobble_depth=0.6),
        ),
        gain_db=-1.0, drive=1.4, reverb_send=0.2, space="outdoor", notes="島や敵機への衝突。「ドガシャァ」",
    ),
)


# ---------------------------------------------------------------------------
# 狙い・補充・警告(操縦席の機械)
# ---------------------------------------------------------------------------


def _beep(times: tuple[float, ...], hz: float, length: float, gain_db: float, notes: str) -> SeDef:
    """操縦席の電子音。わざと狭い帯域に絞り、小さいスピーカーから出ているように聞かせる."""
    return SeDef(
        tuple(Layer("pulse", dur=length + 0.02, gain=1.0, start=t, f0=hz, duty=0.4, attack=0.002, hold=length, tau=0.006, lowpass_hz=4200.0, highpass_hz=700.0) for t in times),
        gain_db=gain_db, notes=notes,
    )


_add("se_lock_start", _beep((0.0,), 1250.0, 0.035, -13.0, "敵を捉え始めた。小さい「ピッ」"))
_add("se_lock_on", _beep((0.0, 0.07, 0.14), 1870.0, 0.04, -11.0, "狙いが定まって撃てる。「ピピピッ」"))
_add(
    "se_alarm",
    SeDef(
        (
            Layer("pulse", dur=1.0, gain=1.0, f0=740.0, duty=0.35, gate_rate=2.0, gate_depth=1.0, lowpass_hz=3000.0, highpass_hz=500.0),
            Layer("pulse", dur=1.0, gain=0.6, f0=932.0, duty=0.35, gate_rate=2.0, gate_depth=1.0, lowpass_hz=3000.0, highpass_hz=500.0),
        ),
        gain_db=-14.0, loop=True, notes="耐久が残り少ない間、鳴り続ける警報「ビーッ、ビーッ」",
    ),
)


def _clank(start: float, ring: tuple[float, ...], gain: float, low: float, tau: float = 0.03) -> tuple[Layer, ...]:
    """金属の部品が噛み合う「ガチャ」の1つ."""
    return (
        Layer("noise", dur=0.02, gain=0.9 * gain, start=start, attack=0.0003, tau=0.003, highpass_hz=1600.0),
        Layer("noise", dur=tau * 6.0, gain=6.5 * gain, start=start, attack=0.0004, tau=tau, resonators=tuple((hz, 18.0, 0.6) for hz in ring), release=tau),
        Layer("sine", dur=0.10, gain=0.45 * gain, start=start, f0=low * 2.0, f1=low, pitch_tau=0.01, tau=0.018, release=0.03),
    )


_add("se_reload", SeDef((*_clank(0.0, (1300.0, 2400.0, 3600.0), 0.7, 150.0), *_clank(0.085, (980.0, 1900.0, 3100.0), 1.0, 110.0)), gain_db=-11.0, drive=1.2, notes="副武器が1発補充された。「ガチャッ」"))
_add("se_sub_empty", SeDef(_clank(0.0, (2100.0, 3300.0), 0.6, 210.0, tau=0.012), gain_db=-8.0, notes="撃てない(残りが無い・狙いが定まっていない)。空撃ちの「カチッ」"))
_add(
    "se_combo",
    SeDef(
        (
            Layer("mallet", dur=0.9, gain=1.0, f0=1174.66, tau=0.22, mallet="glockenspiel", mallet_brightness=0.6),
            Layer("mallet", dur=0.9, gain=0.5, f0=1760.0, tau=0.18, mallet="glockenspiel", mallet_brightness=0.4),
        ),
        gain_db=-12.0, notes="連続撃破で倍率が上がった。「チーン」。倍率に合わせて Unity 側で高くしていく。曲のニ長調の音",
    ),
)


# ---------------------------------------------------------------------------
# 鳴り続ける音(エンジン・風)
# ---------------------------------------------------------------------------

LOOP_SEC = 4.0

_add(
    "se_engine_player",
    SeDef(
        (
            # 噴流の低いうねり
            Layer("noise", dur=LOOP_SEC, gain=1.0, lowpass_hz=420.0, resonators=((95.0, 1.6, 1.0), (190.0, 2.0, 0.8), (330.0, 2.2, 0.5)), wobble_rate=9.0, wobble_depth=0.28, drive=1.4),
            Layer("noise", dur=LOOP_SEC, gain=0.34, lowpass_hz=2600.0, highpass_hz=500.0, wobble_rate=22.0, wobble_depth=0.22),
            # タービンの唸り
            Layer("additive", dur=LOOP_SEC, gain=0.07, f0=1140.0, harmonics=(1.0, 0.45, 0.2), vibrato_rate=0.75, vibrato_depth=0.05),
            Layer("saw", dur=LOOP_SEC, gain=0.16, f0=71.0, lowpass_hz=360.0),
        ),
        gain_db=-6.0, loop=True, notes="自機のジェット。速さに合わせて Unity 側で高さと大きさを変える",
    ),
)
_add(
    "se_wind",
    SeDef(
        (
            Layer("noise", dur=LOOP_SEC, gain=1.0, resonators=((420.0, 1.1, 1.0), (980.0, 1.4, 0.7)), highpass_hz=160.0, wobble_rate=1.6, wobble_depth=0.30, pan_start=-0.6, pan_end=-0.6),
            Layer("noise", dur=LOOP_SEC, gain=1.0, resonators=((460.0, 1.1, 1.0), (1080.0, 1.4, 0.7)), highpass_hz=160.0, wobble_rate=1.4, wobble_depth=0.30, pan_start=0.6, pan_end=0.6),
            Layer("noise", dur=LOOP_SEC, gain=0.25, highpass_hz=2400.0, lowpass_hz=7000.0, wobble_rate=2.2, wobble_depth=0.35),
        ),
        gain_db=-6.0, loop=True, notes="機体を切る風。速いほど大きく",
    ),
)
_add(
    "se_engine_enemy",
    SeDef(
        (
            Layer("noise", dur=LOOP_SEC, gain=0.9, lowpass_hz=700.0, resonators=((150.0, 1.8, 1.0), (300.0, 2.0, 0.7)), wobble_rate=14.0, wobble_depth=0.3, drive=1.4),
            Layer("noise", dur=LOOP_SEC, gain=0.4, lowpass_hz=3800.0, highpass_hz=700.0, wobble_rate=26.0, wobble_depth=0.25),
            # 自機より高く濁った唸り。自分のエンジンと聞き分けられるようにする
            Layer("saw", dur=LOOP_SEC, gain=0.22, f0=233.0, lowpass_hz=1800.0, vibrato_rate=1.25, vibrato_depth=0.12),
            Layer("additive", dur=LOOP_SEC, gain=0.14, f0=1490.0, harmonics=(1.0, 0.5, 0.3)),
        ),
        gain_db=-3.0, loop=True, notes="敵の戦闘機・高速機のジェット(3D)。高速機は Unity 側で高くする",
    ),
)
_add(
    "se_engine_bomber",
    SeDef(
        (
            Layer("noise", dur=LOOP_SEC, gain=1.0, lowpass_hz=300.0, resonators=((62.0, 2.0, 1.0), (124.0, 2.2, 0.9)), wobble_rate=6.0, wobble_depth=0.3, drive=1.5),
            # わずかに高さの違う2基の発動機が、ゆっくりうなる
            Layer("saw", dur=LOOP_SEC, gain=0.34, f0=58.0, lowpass_hz=700.0),
            Layer("saw", dur=LOOP_SEC, gain=0.34, f0=58.75, lowpass_hz=700.0),
            Layer("saw", dur=LOOP_SEC, gain=0.18, f0=116.5, lowpass_hz=1200.0),
        ),
        gain_db=-3.0, loop=True, notes="爆撃機(3D)。「ブォンブォン」とうなる重い音で、大物が来たと分からせる",
    ),
)
_add(
    "se_waterfall",
    SeDef(
        (
            Layer("noise", dur=LOOP_SEC, gain=1.0, lowpass_hz=2600.0, highpass_hz=140.0, wobble_rate=5.0, wobble_depth=0.12),
            Layer("noise", dur=LOOP_SEC, gain=0.8, lowpass_hz=420.0, wobble_rate=3.0, wobble_depth=0.2),
            Layer("noise", dur=LOOP_SEC, gain=0.25, highpass_hz=3000.0, wobble_rate=8.0, wobble_depth=0.15),
        ),
        gain_db=-6.0, loop=True, notes="島の滝(3D)。近くを飛ぶと聞こえる「ドドド…」",
    ),
)


# ---------------------------------------------------------------------------
# 画面の操作(格納庫のスイッチと工具)
# ---------------------------------------------------------------------------

_add("se_ui_move", SeDef(_clank(0.0, (2700.0, 4100.0), 0.5, 320.0, tau=0.008), gain_db=-11.0, notes="選ぶ物が移った。小さいスイッチの「カチ」"))
_add("se_ui_decide", SeDef((*_clank(0.0, (1500.0, 2600.0), 0.8, 170.0, tau=0.016), *_clank(0.045, (900.0, 1700.0), 1.0, 120.0, tau=0.02)), gain_db=-8.0, drive=1.2, notes="決定。大きいスイッチを倒す「ガチン」"))
_add("se_ui_cancel", SeDef((*_clank(0.0, (1100.0, 1900.0), 1.0, 130.0, tau=0.016),), gain_db=-7.0, drive=1.1, notes="戻る。スイッチを戻す「ガコッ」"))


def _attach(tone: float, gap: float) -> SeDef:
    """パーツがはまる「ガッ・チャッ」。tone: 高さのずらし、gap: 差し込んでからロックが掛かるまでの間(秒).

    前の版は工具の「カチカチ」が先に鳴り、付いた瞬間がぼやけていた。
    重い「ガッ」(差し込む)と、明るい「チャッ」(ロックが掛かる)の2打に絞り、高さをはっきり離す。
    """
    push, lock = 0.045, 0.045 + gap
    return SeDef(
        (
            # レールを滑って入っていく
            Layer("noise", dur=0.07, gain=0.9, attack=0.035, tau=0.02, bandpass_sweep=(900.0 * tone, 2400.0 * tone, 1.6), release=0.01),
            # 「ガッ」。奥まで押し込んで、根元が当たる
            *_clank(push, tuple(hz * tone for hz in (390.0, 780.0, 1360.0, 2250.0)), 1.35, 78.0, tau=0.030),
            Layer("noise", dur=0.14, gain=5.0, start=push, attack=0.0008, tau=0.024, lowpass_hz=780.0 * tone, highpass_hz=170.0, release=0.03),
            # 押し込んだ勢いで、金具が細かく跳ねる
            *_clank(push + 0.030, (1150.0 * tone, 2350.0 * tone), 0.32, 210.0, tau=0.009),
            # 「チャッ」。爪が2つ続けて掛かる。間が 0.02 秒ほどなので、濁った1打に聞こえる
            *_clank(lock, tuple(hz * tone for hz in (2050.0, 3250.0, 4800.0)), 0.80, 190.0, tau=0.014),
            *_clank(lock + 0.022, tuple(hz * tone for hz in (1480.0, 2720.0, 4150.0, 5900.0)), 1.15, 125.0, tau=0.030),
            Layer("noise", dur=0.08, gain=0.55, start=lock + 0.022, attack=0.001, tau=0.016, highpass_hz=3400.0),
            # 付いた勢いで機体が鳴る
            Layer("noise", dur=0.42, gain=2.4, start=lock + 0.022, attack=0.002, tau=0.075, release=0.10,
                  resonators=((215.0 * tone, 12.0, 1.0), (470.0 * tone, 16.0, 0.7), (905.0 * tone, 20.0, 0.4))),
        ),
        gain_db=-4.0, drive=1.35, reverb_send=0.09, space="hall", notes="パーツを付けた。差し込む「ガッ」と、ロックが掛かる「チャッ」。Unity 側で、重いパーツほど低く鳴らす",
    )


_add("se_ui_equip", _attach(1.0, 0.115), _attach(0.95, 0.125), _attach(1.05, 0.105))


def _release(tone: float) -> SeDef:
    """古いパーツが外れる「カシュッ」。すぐ後に「ガッ・チャッ」が続くので、金属の打撃は弱くし、空気の抜ける音を主役にする."""
    return SeDef(
        (
            *_clank(0.0, (820.0 * tone, 1650.0 * tone), 0.45, 170.0, tau=0.012),
            Layer("noise", dur=0.16, gain=0.85, start=0.008, attack=0.004, tau=0.036, bandpass_sweep=(5200.0 * tone, 2300.0 * tone, 1.2), release=0.04),
            Layer("noise", dur=0.10, gain=1.6, start=0.004, attack=0.002, tau=0.020, lowpass_hz=620.0 * tone, highpass_hz=160.0, release=0.03),
        ),
        gain_db=-12.0, notes="付いていたパーツが外れた「カシュッ」。押した瞬間に鳴る。はまる音より控えめに",
    )


_add("se_ui_release", _release(1.0), _release(0.93), _release(1.08))


def _cloud_rush(rise: tuple[float, float], swell: float, dur: float, pan: tuple[float, float], gain_db: float, notes: str) -> SeDef:
    """雲が動く「もわっ」。rise: 明るさの動き(開始Hz, 終了Hz)、swell: 膨らみきるまでの秒."""
    return SeDef(
        tuple(
            layer
            for side, shift in zip(pan, (1.0, 1.13))
            for layer in (
                Layer("noise", dur=dur, gain=1.0, attack=swell, tau=dur * 0.28, bandpass_sweep=(rise[0] * shift, rise[1] * shift, 0.9), wobble_rate=7.0, wobble_depth=0.25, release=0.12, pan_start=side * 0.3, pan_end=side),
                Layer("noise", dur=dur, gain=2.2, attack=swell * 0.8, tau=dur * 0.24, lowpass_hz=420.0 * shift, highpass_hz=110.0, wobble_rate=5.0, wobble_depth=0.3, release=0.12, pan_start=side * 0.3, pan_end=side),
            )
        ),
        gain_db=gain_db, notes=notes,
    )


_add("se_ui_cloud_close", _cloud_rush((320.0, 1500.0), 0.30, 0.95, (-0.8, 0.8), -11.0, "画面の切り替え。雲がわき上がって画面を包む「もわぁっ」"))
_add("se_ui_cloud_open", _cloud_rush((1700.0, 380.0), 0.10, 1.05, (-0.9, 0.9), -11.0, "画面の切り替え。雲が左右に割れて晴れる「ふわぁ…」"))
_add(
    "se_ui_sortie",
    SeDef(
        (
            *_clank(0.0, (700.0, 1400.0, 2300.0), 1.0, 95.0, tau=0.05),
            # 点火して、一気に飛び出していく
            Layer("noise", dur=2.4, gain=0.9, start=0.12, attack=0.35, hold=0.25, tau=0.55, lowpass_sweep=(700.0, 6500.0), highpass_hz=90.0, wobble_rate=26.0, wobble_depth=0.3, drive=1.8),
            Layer("noise", dur=2.4, gain=4.5, start=0.12, attack=0.18, hold=0.5, tau=0.5, lowpass_hz=950.0, highpass_hz=180.0, wobble_rate=30.0, wobble_depth=0.3, release=0.3),
            Layer("sine", dur=1.6, gain=0.6, start=0.30, f0=105.0, f1=40.0, pitch_tau=0.2, attack=0.02, tau=0.40, release=0.2),
            Layer("saw", dur=2.2, gain=0.14, start=0.12, f0=240.0, f1=1500.0, pitch_exp=True, attack=0.3, tau=1.2, lowpass_hz=3500.0),
        ),
        gain_db=-3.0, drive=1.3, reverb_send=0.22, space="hall", notes="出撃。固定具が外れて、ジェットが点火し飛び出す",
    ),
)


def _stamp(tone: float) -> SeDef:
    return SeDef(
        (
            Layer("noise", dur=0.05, gain=1.3, attack=0.0004, tau=0.008, lowpass_hz=5000.0, highpass_hz=600.0),
            Layer("sine", dur=0.16, gain=0.6, f0=260.0 * tone, f1=110.0 * tone, pitch_tau=0.012, tau=0.028, release=0.03),
            Layer("noise", dur=0.16, gain=6.0, attack=0.0006, tau=0.024, resonators=((430.0 * tone, 7.0, 1.0), (980.0 * tone, 8.0, 0.8), (2150.0 * tone, 10.0, 0.5)), release=0.03),
        ),
        gain_db=-9.0, drive=1.3, notes="撃墜マークを機体に打ち付ける「ダン」。0.08秒おきに並ぶので短く",
    )


_add("se_result_stamp", _stamp(1.0), _stamp(0.95), _stamp(1.06))


# ---------------------------------------------------------------------------
# イベントの知らせ
# ---------------------------------------------------------------------------


def _ship_bell(start: float, gain: float) -> tuple[Layer, ...]:
    """船の鐘を1回打つ「カーン」。整数でない比の部分音を重ねると、音階の楽器ではなく鋳物の鐘に聞こえる."""
    return (
        Layer("noise", dur=0.03, gain=0.5 * gain, start=start, attack=0.0003, tau=0.004, highpass_hz=2500.0),
        *(
            Layer("sine", dur=2.2, gain=level * gain, start=start, f0=hz, attack=0.001, tau=tau, release=0.3)
            for hz, level, tau in ((587.0, 0.45, 0.85), (1174.0, 1.0, 0.60), (1410.0, 0.55, 0.42), (1762.0, 0.40, 0.34), (2380.0, 0.30, 0.20), (3190.0, 0.18, 0.12))
        ),
    )


_add(
    "se_event_notice",
    SeDef((*_ship_bell(0.0, 0.8), *_ship_bell(0.17, 1.0)), gain_db=-8.0, reverb_send=0.25, space="outdoor", notes="楽しいイベントの知らせ。船の鐘を「カンカーン」と2回"),
)
_add(
    "se_event_danger",
    SeDef(
        (
            # 手回しの警報器。回り始めて高くなり、手を離すと下がっていく
            *(
                Layer("saw", dur=3.2, gain=level, glide=((0.0, 150.0 * ratio), (0.9, 430.0 * ratio), (1.9, 450.0 * ratio), (3.2, 210.0 * ratio)),
                      attack=0.25, hold=1.7, tau=0.6, lowpass_hz=2600.0, highpass_hz=220.0, release=0.5)
                for ratio, level in ((1.0, 0.55), (1.006, 0.45), (1.5, 0.22))
            ),
            Layer("noise", dur=3.2, gain=0.5, attack=0.5, hold=1.4, tau=0.5, resonators=((620.0, 5.0, 1.0), (1240.0, 6.0, 0.6)), wobble_rate=13.0, wobble_depth=0.3, release=0.5),
        ),
        gain_db=-10.0, drive=1.4, reverb_send=0.35, space="outdoor", notes="手ごわいイベントの知らせ。手回しの警報器の「ウゥーーゥ」。曲に重なるので控えめに",
    ),
)


# ---------------------------------------------------------------------------
# イベント: 天気
# ---------------------------------------------------------------------------

_add(
    "se_thunder_charge",
    SeDef(
        (
            Layer("crackle", dur=1.2, gain=1.1, attack=0.9, tau=0.4, density=140.0, highpass_hz=1600.0, release=0.05),
            Layer("noise", dur=1.2, gain=0.8, attack=1.0, tau=0.4, bandpass_sweep=(700.0, 4200.0, 3.0), gate_rate=60.0, gate_depth=0.6, release=0.04),
            Layer("saw", dur=1.2, gain=0.20, f0=100.0, f1=200.0, pitch_exp=True, attack=0.9, tau=0.5, lowpass_hz=2400.0, highpass_hz=180.0, release=0.04),
        ),
        gain_db=-6.0, drive=3.5, notes="雷が落ちる場所に電気がたまる「ジジジ…」(3D)。落ちるまでの 1.2 秒ぴったりで切れる。LightningStrike の WARN_TIME を変えたら直す",
    ),
)


def _thunder(tone: float, second: float) -> SeDef:
    """すぐ近くに落ちた雷。tone: 高さのずらし、second: 2度目に裂けるまでの間(秒)."""
    return SeDef(
        (
            # 空気が裂ける「ピシャッ」。何度も枝分かれするので、細かい割れを重ねる
            Layer("noise", dur=0.09, gain=2.4, attack=0.0002, tau=0.014, highpass_hz=1500.0 * tone),
            Layer("crackle", dur=0.35, gain=2.2, attack=0.001, tau=0.09, density=260.0, highpass_hz=900.0),
            Layer("noise", dur=0.10, gain=1.7, start=second, attack=0.0002, tau=0.018, highpass_hz=1100.0 * tone),
            Layer("noise", dur=1.1, gain=2.2, start=0.004, attack=0.001, hold=0.03, tau=0.13, lowpass_sweep=(8000.0 * tone, 300.0), highpass_hz=140.0, drive=2.8),
            # 腹に響く「ドガァン」
            Layer("noise", dur=2.0, gain=6.5, start=0.01, attack=0.003, hold=0.06, tau=0.24, lowpass_hz=760.0 * tone, highpass_hz=150.0, wobble_rate=15.0, wobble_depth=0.4, release=0.2),
            Layer("sine", dur=1.4, gain=0.9, start=0.01, f0=110.0 * tone, f1=34.0, pitch_tau=0.07, attack=0.001, tau=0.26, release=0.2),
            # 雲の中を転がっていく「ゴロゴロゴロ…」
            Layer("noise", dur=4.2, gain=3.4, start=0.22, attack=0.12, hold=0.6, tau=1.0, lowpass_hz=330.0 * tone, highpass_hz=70.0, wobble_rate=6.5, wobble_depth=0.75, release=0.6),
        ),
        gain_db=-1.0, drive=1.4, reverb_send=0.45, space="outdoor", notes="近くに落ちた雷(3D)。「ピシャッ、ドガァン、ゴロゴロ…」",
    )


_add("se_thunder", _thunder(1.0, 0.07), _thunder(0.9, 0.11), _thunder(1.1, 0.05))
_add(
    "se_rain",
    SeDef(
        (
            Layer("noise", dur=LOOP_SEC, gain=0.8, highpass_hz=1100.0, lowpass_hz=6500.0, wobble_rate=5.0, wobble_depth=0.15, pan_start=-0.6, pan_end=-0.6),
            Layer("noise", dur=LOOP_SEC, gain=0.8, highpass_hz=1000.0, lowpass_hz=6000.0, wobble_rate=4.0, wobble_depth=0.15, pan_start=0.6, pan_end=0.6),
            # 機体の外板を叩く粒
            Layer("crackle", dur=LOOP_SEC, gain=1.1, density=120.0, resonators=((900.0, 6.0, 1.0), (1700.0, 7.0, 0.6)), pan_start=-0.2, pan_end=-0.2),
            Layer("noise", dur=LOOP_SEC, gain=0.9, lowpass_hz=320.0, wobble_rate=1.5, wobble_depth=0.4),
        ),
        gain_db=-8.0, loop=True, notes="嵐の雨。機体の外板を叩く「ザァァ」。エンジンに重なるので、高いほうに寄せる",
    ),
)
_add(
    "se_gust",
    _cloud_rush((380.0, 1900.0), 0.55, 1.9, (-0.9, 0.7), -7.0, "突風。「ビュオォォ」と横から吹きつける"),
    _cloud_rush((300.0, 1500.0), 0.70, 2.1, (0.9, -0.7), -7.0, "突風の変奏"),
)
_add(
    "se_event_clear",
    SeDef(
        (
            # 弦を下から上へなでる
            *(
                Layer("pluck", dur=2.6, gain=0.5, start=i * 0.075, f0=hz, tau=0.9, pluck_damping=0.997, pluck_brightness=0.5, release=0.4, pan_start=-0.5 + i * 0.12, pan_end=-0.5 + i * 0.12)
                for i, hz in enumerate((293.66, 369.99, 440.0, 554.37, 587.33, 739.99, 880.0, 1108.73, 1174.66))
            ),
            *(
                Layer("mallet", dur=1.8, gain=0.26, start=0.62 + i * 0.11, f0=hz, tau=0.5, mallet="glockenspiel", mallet_brightness=0.4)
                for i, hz in enumerate((1479.98, 1760.0, 2349.32))
            ),
            Layer("noise", dur=2.2, gain=0.4, attack=0.7, tau=0.6, bandpass_sweep=(500.0, 2200.0, 0.9), release=0.4),
        ),
        gain_db=-7.0, reverb_send=0.4, space="hall", notes="嵐が晴れて虹が架かる。弦を下から上へなでて、風が抜ける。曲のニ長調の音",
    ),
)


def _shock(tone: float) -> SeDef:
    return SeDef(
        (
            Layer("fm", dur=0.30, gain=0.8, f0=180.0 * tone, fm_ratio=2.73, fm_index=9.0, fm_index_decay=0.08, attack=0.0005, tau=0.06, gate_rate=95.0, gate_depth=0.7, release=0.04),
            Layer("crackle", dur=0.35, gain=1.8, attack=0.0005, tau=0.10, density=260.0, highpass_hz=1500.0),
            Layer("noise", dur=0.30, gain=2.2, attack=0.0008, tau=0.05, lowpass_hz=1500.0 * tone, highpass_hz=260.0, gate_rate=70.0, gate_depth=0.6, release=0.05),
        ),
        gain_db=-6.0, drive=1.5, notes="雷を含んだ雲海の中で、しびれて傷つく「バチバチッ」。0.6秒おき",
    )


_add("se_cloud_shock", _shock(1.0), _shock(0.88))
_add(
    "se_meteor_fire",
    SeDef(
        (
            Layer("noise", dur=LOOP_SEC, gain=1.0, lowpass_hz=900.0, highpass_hz=120.0, wobble_rate=12.0, wobble_depth=0.4, drive=1.6),
            Layer("noise", dur=LOOP_SEC, gain=0.35, highpass_hz=1500.0, lowpass_hz=6000.0, wobble_rate=20.0, wobble_depth=0.4),
            Layer("crackle", dur=LOOP_SEC, gain=1.0, density=45.0, highpass_hz=500.0),
        ),
        gain_db=-3.0, loop=True, notes="燃えながら落ちる流星(3D)。「ゴォォォ」と近づいてくる",
    ),
)
_add(
    "se_meteor_blast",
    *(
        SeDef(
            (
                *_blast(0.0, size, 1.0),
                # 砕けた岩がぶつかり合う「ガラガラ」
                Layer("crackle", dur=1.8, gain=3.0, start=0.08, attack=0.01, tau=0.45, density=38.0, resonators=((340.0, 6.0, 1.0), (720.0, 7.0, 0.8), (1350.0, 9.0, 0.5))),
            ),
            gain_db=-2.0, drive=1.4, reverb_send=0.4, space="outdoor", notes="流星が砕ける(3D)。爆発に、岩の「ガラガラ」が混ざる",
        )
        for size in (1.25, 1.4)
    ),
)
_add(
    "se_wind_ride",
    SeDef(
        (
            Layer("noise", dur=1.6, gain=1.0, attack=0.10, tau=0.42, bandpass_sweep=(500.0, 3600.0, 1.3), release=0.2, pan_start=-0.7, pan_end=0.3),
            Layer("noise", dur=1.6, gain=1.0, attack=0.12, tau=0.42, bandpass_sweep=(560.0, 4000.0, 1.3), release=0.2, pan_start=0.7, pan_end=-0.3),
            Layer("noise", dur=1.4, gain=3.0, attack=0.05, tau=0.24, lowpass_hz=700.0, highpass_hz=150.0, wobble_rate=18.0, wobble_depth=0.3, release=0.2),
            # 気流の管を抜けるような、かすかな笛の音
            Layer("wind", dur=1.4, gain=0.22, glide=((0.0, 440.0), (0.35, 880.0), (1.4, 1174.66)), attack=0.12, tau=0.5, wind="ocarina", breath=2.0, release=0.3),
        ),
        gain_db=-6.0, reverb_send=0.2, space="outdoor", notes="風の道に乗った。「シュオォッ」と吸い込まれて加速する",
    ),
)


# ---------------------------------------------------------------------------
# イベント: 敵
# ---------------------------------------------------------------------------


def _coins(start: float, order: tuple[float, ...]) -> SeDef:
    return SeDef(
        tuple(
            layer
            for i, tone in enumerate(order)
            for layer in (
                Layer("noise", dur=0.02, gain=0.35, start=start + i * 0.055, attack=0.0002, tau=0.003, highpass_hz=5000.0),
                Layer("sine", dur=0.5, gain=0.55, start=start + i * 0.055, f0=2637.0 * tone, tau=0.10, attack=0.0005, release=0.05),
                Layer("sine", dur=0.5, gain=0.40, start=start + i * 0.055, f0=4186.0 * tone, tau=0.075, attack=0.0005, release=0.05),
                Layer("sine", dur=0.4, gain=0.25, start=start + i * 0.055, f0=6271.0 * tone, tau=0.045, attack=0.0005, release=0.05),
            )
        ),
        gain_db=-10.0, reverb_send=0.12, space="outdoor", notes="輸送機がこぼした金貨の「チャリチャリン」",
    )


_add("se_coin", _coins(0.0, (1.0, 0.94, 1.12, 1.06, 1.26)), _coins(0.0, (1.06, 1.18, 0.97, 1.12, 1.33)))
_add(
    "se_ship_horn",
    SeDef(
        (
            # 高さの違う3本の管がそろって鳴る、船の汽笛
            *(
                Layer("saw", dur=3.4, gain=level, glide=((0.0, hz * 0.94), (0.22, hz), (2.6, hz), (3.4, hz * 0.95)), attack=0.10, hold=2.1, tau=0.35, lowpass_hz=1150.0, release=0.5,
                      vibrato_rate=4.2, vibrato_depth=0.05)
                for hz, level in ((73.42, 1.0), (110.0, 0.8), (174.61, 0.55))
            ),
            Layer("noise", dur=3.4, gain=0.6, attack=0.05, hold=2.1, tau=0.3, resonators=((330.0, 3.0, 1.0), (900.0, 3.0, 0.5)), wobble_rate=20.0, wobble_depth=0.3, release=0.5),
        ),
        gain_db=-4.0, drive=1.7, reverb_send=0.6, space="outdoor", notes="空中戦艦の汽笛。「ボォォォォ…」と空じゅうに響く。戦闘曲と同じニ短調の和音",
    ),
)


# ---------------------------------------------------------------------------
# イベント: お楽しみ
# ---------------------------------------------------------------------------


def _pop(tone: float) -> SeDef:
    return SeDef(
        (
            Layer("noise", dur=0.05, gain=1.6, attack=0.0002, tau=0.008, highpass_hz=900.0 * tone),
            Layer("noise", dur=0.10, gain=3.0, attack=0.0004, tau=0.016, resonators=((620.0 * tone, 3.0, 1.0), (1300.0 * tone, 3.5, 0.7)), release=0.02),
            # 続けて割ると高くなっていくのが分かるように、音程のある「ポン」を混ぜる
            Layer("sine", dur=0.30, gain=0.75, f0=880.0, f1=587.33, pitch_tau=0.012, tau=0.055, attack=0.0008, release=0.05),
            Layer("mallet", dur=0.5, gain=0.28, f0=1174.66, tau=0.11, mallet="glockenspiel", mallet_brightness=0.3),
        ),
        gain_db=-8.0, drive=1.1, notes="風船が割れる「パンッ」。Unity 側で、続けて割るほど半音ずつ高くする",
    )


_add("se_balloon_pop", _pop(1.0), _pop(0.9), _pop(1.12))
_add(
    "se_ring_pass",
    SeDef(
        (
            *(
                Layer("mallet", dur=1.4, gain=level, start=start, f0=hz, tau=0.34, mallet="glockenspiel", mallet_brightness=0.6)
                for start, hz, level in ((0.0, 587.33, 0.7), (0.0, 1174.66, 1.0), (0.06, 1760.0, 0.6))
            ),
            Layer("noise", dur=0.7, gain=0.9, attack=0.05, tau=0.13, bandpass_sweep=(1200.0, 5200.0, 1.2), release=0.1),
            Layer("noise", dur=0.5, gain=1.6, attack=0.03, tau=0.10, lowpass_hz=600.0, highpass_hz=160.0, release=0.08),
        ),
        gain_db=-6.0, reverb_send=0.25, space="hall", notes="輪をくぐった。「シュッ、キィン」。Unity 側で、続けてくぐるほどドレミと高くする",
    ),
)
_add(
    "se_supply_get",
    SeDef(
        (
            # 工具で締め上げる「カチカチカチ」のあと、「ガチャン」と決まり、力がみなぎる
            *(layer for i in range(5) for layer in _clank(i * 0.045, (1700.0 + i * 90.0, 2900.0 + i * 120.0), 0.45, 240.0, tau=0.010)),
            *_clank(0.27, (620.0, 1250.0, 2100.0, 3300.0), 1.2, 110.0, tau=0.035),
            *(
                Layer("mallet", dur=1.4, gain=0.42, start=0.30 + i * 0.07, f0=hz, tau=0.32, mallet="glockenspiel", mallet_brightness=0.4)
                for i, hz in enumerate((587.33, 739.99, 880.0, 1174.66))
            ),
            Layer("noise", dur=1.0, gain=0.6, start=0.27, attack=0.12, tau=0.22, bandpass_sweep=(700.0, 3400.0, 1.0), release=0.15),
        ),
        gain_db=-6.0, drive=1.2, reverb_send=0.18, space="hall", notes="補給を受け取った。工具の「カチカチカチ、ガチャン」と、明るい鐘。修理と武器で共通",
    ),
)


def _whale_song(points: tuple[tuple[float, float], ...], dur: float) -> SeDef:
    """クジラの歌。points: 声の高さの動き。弦の胴を大きくした音に、喉の鳴りと息を重ねる."""
    lower = tuple((time, hz * 0.5) for time, hz in points)
    return SeDef(
        (
            Layer("bowed", dur=dur, gain=1.0, glide=points, attack=0.35, hold=dur * 0.45, tau=dur * 0.2, bow_body=2.6, lowpass_hz=1500.0, vibrato_rate=3.6, vibrato_depth=0.35, release=dur * 0.25),
            Layer("sine", dur=dur, gain=0.9, glide=points, attack=0.45, hold=dur * 0.4, tau=dur * 0.2, vibrato_rate=3.6, vibrato_depth=0.35, release=dur * 0.25),
            Layer("sine", dur=dur, gain=0.7, glide=lower, attack=0.3, hold=dur * 0.45, tau=dur * 0.2, release=dur * 0.25),
            Layer("noise", dur=dur, gain=0.35, attack=0.5, hold=dur * 0.3, tau=dur * 0.2, resonators=((240.0, 5.0, 1.0), (520.0, 6.0, 0.6)), release=dur * 0.25),
        ),
        gain_db=-3.0, reverb_send=0.85, space="hall", notes="空クジラの歌(3D)。「ウォォーン…」と、ゆったり空に溶ける。怖くならないよう、上がって終わる",
    )


_add(
    "se_whale_song",
    _whale_song(((0.0, 196.0), (0.9, 293.66), (2.0, 261.63), (3.4, 440.0)), 3.6),
    _whale_song(((0.0, 293.66), (0.7, 220.0), (1.9, 246.94), (3.2, 369.99)), 3.5),
)


def _boing(tone: float) -> SeDef:
    return SeDef(
        (
            Layer("sine", dur=0.7, gain=1.0, glide=((0.0, 95.0 * tone), (0.06, 210.0 * tone), (0.22, 140.0 * tone), (0.7, 165.0 * tone)), attack=0.002, tau=0.16, vibrato_rate=11.0, vibrato_depth=2.2, vibrato_decay=0.16, release=0.15),
            Layer("noise", dur=0.25, gain=3.2, attack=0.002, tau=0.040, lowpass_hz=520.0 * tone, highpass_hz=130.0, release=0.05),
        ),
        gain_db=-5.0, notes="クジラの体にぶつかって弾む「ぼよぉん」。痛くないと分からせる",
    )


_add("se_whale_bounce", _boing(1.0), _boing(1.12))
