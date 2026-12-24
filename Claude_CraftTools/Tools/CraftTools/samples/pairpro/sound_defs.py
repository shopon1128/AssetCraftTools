"""実例: PairPro(弾をはじき返すアクション)の SE.

出典: PairPro の tools/make_se.py(2026-10-07 移植)。
元は標準ライブラリだけで書いた別の実装で、それを sfx.Layer の形に書き直したもの。次の対応で写した:
    sweep_sine(秒, f0, f1, 減衰)        → Layer("sine", dur=秒, f0=f0, f1=f1, pitch_exp=True, tau=減衰)
    noise(秒, 減衰) + highpass/lowpass  → Layer("noise", dur=秒, tau=減衰, highpass_hz=… / lowpass_hz=…)
    bell(秒, 基音, [(倍率, 音量, 減衰)])  → 倍音ごとに Layer("sine", f0=基音×倍率, gain=音量, tau=減衰)
    soft_clip(…, 強さ)                   → SeDef(drive=強さ)
元のフィルタは1次、こちらは2次なので、ノイズの削れ方はこちらのほうが急になる(同じ音ではなく、同じ設計の音)。
移植時の実測(元/こちら): 長さは全音一致、10ms ごとの音量変化の相関は 0.994 以上。
ただし音の明るさ(スペクトル重心)は、lowpass を掛けたノイズを含む音で大きく下がった
(se_nova 2035→802Hz、se_core_hit 3459→927Hz、se_shot_down 3208→1397Hz)。元の明るさに寄せたいときは lowpass_hz を上げる。

実際のゲームでは、パリィ音はコンボ1つごとに半音ずつ上げ(最大1オクターブ)、ブロック音は毎回少し音程を散らしていた。
これは Unity 側で AudioSource.pitch を変えて行っていた(WAV は1種類)。

書き出し(動作確認):
    Tools/CraftTools/.venv/bin/python Tools/CraftTools/sound/build.py \
        --defs Tools/CraftTools/samples/pairpro/sound_defs.py --out <一時フォルダ>
"""

from __future__ import annotations

from sound_api import Layer, SeDef

# 金属の鳴り(パリィ)の倍音。整数倍から外れるほど金属らしく響く(2.76・5.40・8.93 は鐘の倍音に近い比)
_RING_RATIOS = (1.0, 2.76, 5.40, 8.93)


def _bell(dur: float, base: float, partials: tuple[tuple[float, float, float], ...], gain: float, start: float = 0.0) -> tuple[Layer, ...]:
    """非整数倍の倍音を sine レイヤーで重ねた金属音。partials は (基音に対する倍率, 音量, 減衰秒)."""
    return tuple(
        Layer("sine", dur=dur, start=start, f0=base * ratio, gain=amp * gain, tau=decay) for ratio, amp, decay in partials
    )


SE: dict[str, SeDef] = {
    "se_block": SeDef(
        notes="ブロック: 短く乾いた「コッ」。何度も鳴るので、耳に刺さらない中域で短くする",
        layers=(
            Layer("sine", dur=0.09, f0=900.0, f1=420.0, pitch_exp=True, tau=0.025),
            Layer("noise", dur=0.02, tau=0.004, highpass_hz=2000.0, gain=0.5),  # 当たった瞬間のクリック
        ),
    ),
    "se_parry": SeDef(
        notes="パリィ: 金属的な「キィン」に、低い打撃と鋭い擦れを重ねる。一番気持ちよく鳴らしたい音",
        layers=(
            *_bell(0.55, 1320.0, tuple(zip(_RING_RATIOS, (1.0, 0.55, 0.30, 0.18), (0.18, 0.10, 0.06, 0.035))), gain=0.8),
            Layer("sine", dur=0.12, f0=260.0, f1=90.0, pitch_exp=True, tau=0.04, gain=0.9),  # 低い打撃
            Layer("noise", dur=0.06, tau=0.012, highpass_hz=3000.0, gain=0.45),  # 擦れ
        ),
    ),
    "se_parry_just": SeDef(
        notes="ジャストパリィ: パリィの「キィン」に、1オクターブ上のきらめきと駆け上がる「チャリーン」を重ねる",
        layers=(
            *_bell(0.7, 1320.0, tuple(zip(_RING_RATIOS, (1.0, 0.55, 0.30, 0.18), (0.22, 0.12, 0.07, 0.04))), gain=0.7),
            *_bell(0.7, 2640.0, ((1.0, 0.7, 0.16), (2.76, 0.35, 0.08), (4.1, 0.2, 0.05)), gain=0.5, start=0.03),  # きらめき
            Layer("sine", dur=0.12, f0=1500.0, f1=3200.0, pitch_exp=True, tau=0.06, gain=0.35),  # 駆け上がり
            Layer("sine", dur=0.14, f0=300.0, f1=80.0, pitch_exp=True, tau=0.05, gain=1.0),  # 低い打撃
            Layer("noise", dur=0.06, tau=0.012, highpass_hz=3500.0, gain=0.4),
        ),
    ),
    "se_split": SeDef(
        notes="分裂: 「パシッ」と割れる乾いた音。鋭いノイズと、短く落ちる高い音",
        layers=(
            Layer("noise", dur=0.08, tau=0.015, highpass_hz=2500.0),
            Layer("sine", dur=0.08, f0=2200.0, f1=700.0, pitch_exp=True, tau=0.03, gain=0.6),
        ),
    ),
    "se_nova": SeDef(
        notes="ノヴァ(必殺技): 低い「ドォン」に、こもったノイズのうねりと、駆け上がる響きを重ねる",
        drive=1.6,
        layers=(
            Layer("sine", dur=1.0, f0=95.0, f1=30.0, pitch_exp=True, tau=0.32),  # ドォン
            Layer("noise", dur=0.9, tau=0.3, lowpass_hz=600.0, gain=0.7),  # うねり
            Layer("sine", dur=0.7, start=0.05, f0=400.0, f1=2400.0, pitch_exp=True, tau=0.35, gain=0.35),  # 駆け上がり
            *_bell(1.0, 880.0, ((1.0, 0.6, 0.4), (2.0, 0.4, 0.3), (3.0, 0.25, 0.2)), gain=0.3, start=0.1),  # 整数倍なので金属ではなく和音的に響く
        ),
    ),
    "se_stun": SeDef(
        notes="盾のしびれ: 鈍い「ゴン」の後に、細かく震える「ビリビリ」。押しても効かない状態に入ったことを伝える",
        layers=(
            Layer("sine", dur=0.15, f0=180.0, f1=70.0, pitch_exp=True, tau=0.05),  # ゴン
            # 低い矩形波を 28Hz で断続させ、電気が走るような震えにする
            Layer("pulse", dur=0.5, start=0.03, f0=140.0, duty=0.5, tau=0.18, gate_rate=28.0, gate_depth=0.75, lowpass_hz=2500.0, gain=0.6),
            Layer("noise", dur=0.5, start=0.03, tau=0.15, highpass_hz=3000.0, gain=0.25),
        ),
    ),
    "se_shot_down": SeDef(
        notes="撃墜: 「ポンッ」と弾ける音。上から下へ素早く落ちる音程と、こもったノイズ",
        layers=(
            Layer("sine", dur=0.2, f0=1100.0, f1=180.0, pitch_exp=True, tau=0.05),
            Layer("noise", dur=0.15, tau=0.03, lowpass_hz=2500.0, gain=0.6),
        ),
    ),
    "se_core_hit": SeDef(
        notes="被弾: 低く重い衝撃に、歪んだノイズを重ねて「痛い」音にする",
        drive=2.5,
        layers=(
            Layer("sine", dur=0.5, f0=140.0, f1=38.0, pitch_exp=True, tau=0.16),
            Layer("noise", dur=0.35, tau=0.08, lowpass_hz=1800.0, gain=0.8),
        ),
    ),
    "se_start": SeDef(
        notes="ゲーム開始: ド・ミ・ソ・ドと駆け上がる短い和音",
        layers=tuple(
            Layer("triangle", dur=0.35, start=i * 0.07, f0=freq, tau=0.12)
            for i, freq in enumerate((523.25, 659.25, 783.99, 1046.5))  # C5 E5 G5 C6
        ),
    ),
    "se_game_over": SeDef(
        notes="ゲームオーバー: ソ・ミ♭・ドと沈んでいく音。最後の音を長く残す",
        layers=(
            Layer("triangle", dur=1.0, start=0.0, f0=392.0, tau=0.18, lowpass_hz=3000.0),  # G4
            Layer("triangle", dur=1.0, start=0.22, f0=311.13, tau=0.18, lowpass_hz=3000.0),  # Eb4
            Layer("triangle", dur=1.0, start=0.44, f0=261.63, tau=0.45, lowpass_hz=3000.0),  # C4
        ),
    ),
}
