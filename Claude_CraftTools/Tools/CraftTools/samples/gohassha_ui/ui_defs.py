"""手本: Gohassha の、画素ごとの距離・向きで描いた画像(craft-ui の定義ファイル).

    Tools/CraftTools/.venv/bin/python Tools/CraftTools/ui/build.py \
        --defs Tools/CraftTools/samples/gohassha_ui/ui_defs.py --out <出力先> --preview <確認用の出力先>

出典: Gohassha の Tools/CraftData/ の make_monitor_art.py(2026-12-01 移植)と make_skybox.py
(2026-12-02 移植)。どちらも craft-ui ができる前に numpy で直接書いたスクリプトで、元の出力と画素まで一致する。
描き方は PandoraJack の「大きく描いて縮める」ではなく、画素ごとの距離・向きと濃さを式で計算する(ui/field.py)。

- モニター(組 monitor): 管制室のモニターに重ねるパネル2枚と、着弾時の砂嵐。3D の部屋のモニターは、UI の Canvas を
  RenderTexture に描いて画面のメッシュに貼っている。その Canvas の一番手前に、画面いっぱい(1:1)でパネルを重ねると、
  平らな UI が「ガラスの向こうの画面」に見える(Gohassha の作者に好評だった)。Unity 側の設定は craft-ui の
  references/ui_guide.md の「画面に重ねるパネル」
- 空(組 sky): スカイボックスのパノラマ4枚(晴れ・薄曇り・曇天・荒天)。Unity では Skybox/Panoramic の材質に貼る
  (ui_guide.md の「空のパノラマ」)

ファイルの分け方: gohassha_spec.py・gohassha_sky_spec.py(寸法・色)/ gohassha_draw.py・gohassha_sky_draw.py(描く関数)/
gohassha_scenes.py(確認用の見本)/ gohassha_checks.py(読み直しの検証)/ ui_defs.py(この一覧)。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from ui_api import Frame, Sheet, still

import gohassha_checks as checks
import gohassha_draw as draw
import gohassha_scenes as scenes
import gohassha_sky_draw as sky_draw
import gohassha_sky_spec as sky_spec
import gohassha_spec as spec

Check = Callable[[Path], str]
Scene = Callable[[Frame], Frame]  # 部品の画像を受け取り、使われ方をまねた確認用の絵を返す(受け取った画像は書き換えない)


@dataclass(frozen=True)
class Part:
    """画像1つ。部品を足すときは PARTS に1行足すだけにする(検証・見本の登録漏れを起こさないため)."""

    name: str
    folder: str  # 出力先の中のフォルダ(Unity 側はこのフォルダと名前で探す)
    group: str  # --only で選ぶ単位。確認用の一覧 PNG もこの単位
    size: tuple[int, int]
    make: Callable[[], Frame]
    check: Check
    scene: Scene
    scene_size: tuple[int, int]


def _panel_part(name: str) -> Part:
    p = spec.PANELS[name]
    size = (p["width"], p["height"])
    return Part(name, spec.MONITOR_DIR, spec.GROUP, size, lambda: draw.make_panel(p["width"], p["height"], p["brackets"]),
                lambda out_dir: checks.verify_panel(out_dir, name),
                lambda panel: scenes.panel_scene(panel, p["preview_colors"]), size)


def _noise_part() -> Part:
    n = spec.NOISE
    size = (n["size"], n["size"])
    tiles = n["preview_tiles"]
    return Part(n["name"], spec.MONITOR_DIR, spec.GROUP, size, draw.make_noise, checks.verify_noise,
                lambda noise: scenes.noise_tiled(noise, tiles), (size[0] * tiles, size[1] * tiles))


def _sky_part(name: str) -> Part:
    sky = sky_draw.sky_settings(name)
    return Part(name, sky_spec.SKY_DIR, sky_spec.SKY_GROUP, (sky["width"], sky["height"]), lambda: sky_draw.make_sky(name),
                lambda out_dir: checks.verify_sky(out_dir, name),
                lambda image: scenes.seam_view(image, sky_spec.SEAM_PREVIEW_SIZE), sky_spec.SEAM_PREVIEW_SIZE)


PARTS: list[Part] = [
    *[_panel_part(name) for name in spec.PANELS],
    _noise_part(),
    *[_sky_part(name) for name in sky_spec.SKY_PRESETS],
]
_PARTS_BY_NAME: dict[str, Part] = {p.name: p for p in PARTS}


@cache
def part_image(name: str) -> Frame:
    return _PARTS_BY_NAME[name].make()


SHEETS: list[Sheet] = [
    *[still(f"{p.folder}/{p.name}", p.size, lambda n=p.name: part_image(n), group=p.group) for p in PARTS],
    # 確認用: パネルは画面の中身の代わりの上に重ねた姿、砂嵐は並べた姿、空は継ぎ目を中央へ回した姿
    *[still(f"{p.name}_scene", p.scene_size, lambda p=p: p.scene(part_image(p.name)), group=p.group, preview_only=True)
      for p in PARTS],
]


def VERIFY(out_dir: Path) -> list[str]:  # noqa: N802  入口が名前で探す(SHEETS と同じく大文字)
    return [p.check(out_dir) for p in PARTS]
