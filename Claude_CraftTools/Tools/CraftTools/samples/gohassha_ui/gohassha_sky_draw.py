"""Gohassha の空(スカイボックスのパノラマ)を描く関数.

Gohassha の Tools/CraftData/make_skybox.py の描画を移したもの(2026-12-02)。式と順番は元のまま。
変えたのは、画素ごとの向きと画像への変換を ui_api の共通の関数(panorama_directions・to_rgb_image)にしたことと、
PNG の書き出しを craft-ui(build.py)に任せたことだけ。元の出力と画素まで一致することを image/compare.py で確かめた。

絵の中身(上から): 天頂の濃い青 → 地平線の白っぽい青のグラデーション / 照明の向きに合わせた太陽の光の輪 /
透視の付いた雲 / 地平線の遠い山並み(遠い列は霞ませ、近い列は濃く)/ 地平線より下は、地面に溶け込む霞んだ緑。
"""

from __future__ import annotations

import numpy as np
from ui_api import Frame, panorama_directions, to_rgb_image

import gohassha_sky_spec as spec


def smoothstep(low: float, high: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - low) / (high - low), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def mix(start: np.ndarray, end: np.ndarray, t: np.ndarray) -> np.ndarray:
    return start + (end - start) * t[..., None]


def value_noise(x: np.ndarray, y: np.ndarray, lattice: np.ndarray) -> np.ndarray:
    """格子の点に乱数を置き、あいだを滑らかに補間した 2 次元のノイズ(0〜1)."""
    x0 = np.floor(x).astype(np.int64)
    y0 = np.floor(y).astype(np.int64)
    fx = smoothstep(0.0, 1.0, x - x0)
    fy = smoothstep(0.0, 1.0, y - y0)
    n = lattice.shape[0]
    xa, xb = x0 % n, (x0 + 1) % n
    ya, yb = y0 % n, (y0 + 1) % n
    top = lattice[ya, xa] + (lattice[ya, xb] - lattice[ya, xa]) * fx
    bottom = lattice[yb, xa] + (lattice[yb, xb] - lattice[yb, xa]) * fx
    return top + (bottom - top) * fy


def fbm(x: np.ndarray, y: np.ndarray, octaves: int, rng: np.random.Generator) -> np.ndarray:
    """細かさの違うノイズを重ねた模様(0〜1)。段ごとに倍の細かさ・半分の強さ."""
    total = np.zeros_like(x)
    weight, amplitude, frequency = 0.0, 1.0, 1.0
    for _ in range(octaves):
        lattice = rng.random((spec.NOISE_PERIOD, spec.NOISE_PERIOD))
        total += value_noise(x * frequency, y * frequency, lattice) * amplitude
        weight += amplitude
        amplitude *= 0.5
        frequency *= 2.0
    return total / weight


def ridge(longitude: np.ndarray, waves: int, rng: np.random.Generator) -> np.ndarray:
    """経度について周期的な稜線の高さ(0〜1)。継ぎ目(経度 ±π)でつながるよう、整数の波数の正弦波だけを重ねる."""
    height = np.zeros_like(longitude)
    for k in range(2, waves + 2):
        height += np.sin(k * longitude + rng.uniform(0.0, 2.0 * np.pi)) * rng.uniform(0.5, 1.0) / k
    return (height - height.min()) / (height.max() - height.min())


def render(sky: dict) -> np.ndarray:
    """空の画像(形は (高さ, 幅, 3)・sRGB の 0〜1)を描く."""
    rng = np.random.default_rng(sky["seed"])
    d = panorama_directions(sky["width"], sky["height"])
    y = d[..., 1]

    # 空のグラデーション(地平線から上)
    up = np.clip(y, 0.0, 1.0) ** sky["gradient_power"]
    color = mix(np.array(sky["horizon"]), np.array(sky["zenith"]), up)

    # 太陽の光の輪と円盤
    sun = np.array(sky["sun_dir"]) / np.linalg.norm(sky["sun_dir"])
    facing = np.clip(d @ sun, 0.0, 1.0)
    disc = (facing > sky["sun_disc"]) * sky["sun_disc_visible"]
    glow = facing ** sky["sun_glow_sharpness"] * sky["sun_glow"] + disc
    color = mix(color, np.array(sky["sun_color"]), np.clip(glow, 0.0, 1.0))

    # 雲。向きを高さ 1 の平面へ延ばした点の模様。y が 0 に近い所は延ばした点が遠すぎるので、先に y を下駄で持ち上げる
    lift = np.maximum(y, sky["cloud_fade_low"])
    px = d[..., 0] / lift * sky["cloud_scale"]
    pz = d[..., 2] / lift * sky["cloud_scale"]
    density = fbm(px, pz, sky["cloud_octaves"], rng)
    cover = smoothstep(sky["cloud_low"], sky["cloud_high"], density)
    cover *= smoothstep(sky["cloud_fade_low"], sky["cloud_fade_high"], y) * sky["cloud_opacity"]
    cloud = mix(np.array(sky["cloud_shade"]), np.array(sky["cloud_color"]), cover)
    color = mix(color, cloud, cover)

    # 山並み。遠い列を先に描き、近い列を手前に重ねる
    longitude = np.arctan2(d[..., 2], d[..., 0])[0]
    elevation = np.degrees(np.arcsin(np.clip(y, -1.0, 1.0)))
    horizon = np.array(sky["horizon"])
    for prefix in ("far", "near"):
        top = sky[f"{prefix}_ridge_base"] + sky[f"{prefix}_ridge_height"] * ridge(longitude, sky["ridge_waves"], rng)
        # 稜線の縁は 1 画素ぶんの仰角でぼかす(切り替えると、稜線が画素の段々に見える)
        edge = 180.0 / sky["height"]
        inside = np.clip((top[None, :] - elevation) / edge, 0.0, 1.0) * (elevation >= 0.0)
        haze = sky[f"{prefix}_haze"]
        mountain = np.array(sky[f"{prefix}_color"]) * (1.0 - haze) + horizon * haze
        color = mix(color, mountain, inside)

    # 地平線より下は、霞んだ地面の色から地面の色へ。空の色(地平線の白)を混ぜると、地平線のすぐ下に白い帯が出て、
    # 山並みが白い線の上に浮いて見えた
    ground = np.array(sky["ground"])
    ground_haze = ground * (1.0 - sky["ground_haze"]) + horizon * sky["ground_haze"]
    below_color = mix(ground_haze, ground, smoothstep(0.0, sky["ground_blend"], -y))
    color = np.where((y < 0.0)[..., None], below_color, color)
    return np.clip(color, 0.0, 1.0)


def sky_settings(name: str) -> dict:
    """晴れの空(SKY)に、天候の差分(SKY_PRESETS)を重ねた設定."""
    return dict(spec.SKY, **spec.SKY_PRESETS[name])


def make_sky(name: str) -> Frame:
    return to_rgb_image(render(sky_settings(name)))
