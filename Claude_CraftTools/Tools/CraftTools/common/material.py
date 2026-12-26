"""材質の定義.

材質は**プロジェクト全体で1つの表**(Tools/CraftData/project_defs.py の MATERIALS)にまとめる。
Unity は同じ名前の材質を1つにまとめるので、小物とキャラクターで別々に値を持つと、検査に引っかからずにどちらかの色が負ける。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Material:
    """材質。color は **sRGB**(画面で見る色。カラーピッカーと同じ)の 0〜1。Blender に入れるときにリニアへ変換する."""

    color: tuple[float, float, float]
    metallic: float = 0.0
    smoothness: float = 0.5
    emission: float = 0.0  # 発光の強さ。color の色で光る(0 = 光らない)

    def problems(self) -> list[str]:
        """値の範囲の誤り(無ければ空)."""
        if len(self.color) != 3 or not all(0.0 <= c <= 1.0 for c in self.color):
            return [f"color は sRGB の (R, G, B) を 0〜1 で書く({self.color})"]
        if self.emission < 0.0:
            return [f"emission は 0 以上({self.emission})"]
        return []

    def to_json(self, name: str) -> dict:
        """一覧(models.json など)に載せる形。項目を足したときに書き出し側を直さずに済むよう、ここで1か所にまとめる."""
        data = asdict(self)
        data["color_srgb"] = list(data.pop("color"))
        return {"name": name, **data}
