"""キャラクターの定義ファイル(character_defs.py)と服の作り方(garments.py)が import してよい名前の一覧.

定義ファイルは `from character_api import ...` だけを使い、character の中のモジュールを直接 import しない。
ツールの更新で中のファイルを分けたり名前を変えたりしても、各プロジェクトの定義を直さずに済むようにするため。
ここに載せた名前を消す・意味を変える(関数の戻り値の並び・body_landmarks のキーを含む)ときは、利用者のデータを壊す変更として扱う。
材質の表(MATERIALS)と大きさの基準は、ここではなく project_defs.py に書く。
"""

from character.body import BodyData, Vec3, Weights
from character.body import arm_section, head_section, leg_section, torso_section, torso_weight
from character.body import derive as body_landmarks
from character.body_spec import BASE as DEFAULT_BODY
from character.body_spec import BUILD_KEYS as DEFAULT_BUILDS
from character.body_spec import ROUND_FOOT, ROUND_HEAD, ROUND_LIMB, ROUND_TORSO, SEG
from character.checks import CoversThighs, CoversTorso, HemContainsLegs
from character.cloth_parts import (
    SKIN_GAP,
    add_piece,
    arm_weight,
    loop,
    min_offset,
    mirror,
    new_garment,
    ring_points,
    superellipse,
    tube,
    with_caps,
)
from character.defs import Character, Cloth, ClothType, ColorSlot, Expression, Roster, SharedSlot, slot_index
from character.face_spec import FACE_LABELS as DEFAULT_FACE_LABELS
from character.face_spec import FACE_TYPES as DEFAULT_FACE_TYPES
from character.hair_spec import HAIR_STYLES as DEFAULT_HAIR_STYLES
from character.hair_spec import LABELS as DEFAULT_HAIR_LABELS
from character.hair_spec import SEALED_IDS as DEFAULT_HAIR_SEALED
from character.skeleton import HUMANOID_BONES, THUMB_BONES
from common.material import Material
from mesh.solids import outward, path_tube, ring_stack, sphere_dome, sphere_point, torus

__all__ = [
    # 定義
    "Character", "Expression", "Roster", "Cloth", "ClothType", "ColorSlot", "SharedSlot", "Material", "slot_index",
    # 既定値(ここから選ぶか、差分で新しく作る)
    "DEFAULT_BODY", "DEFAULT_BUILDS", "DEFAULT_FACE_TYPES", "DEFAULT_FACE_LABELS",
    "DEFAULT_HAIR_STYLES", "DEFAULT_HAIR_LABELS", "DEFAULT_HAIR_SEALED", "HUMANOID_BONES", "THUMB_BONES",
    # 服の覆いの規則
    "CoversTorso", "CoversThighs", "HemContainsLegs",
    # 素体の寸法と断面(garments.py 用)。body_landmarks のキーは craft-character の character_guide.md に一覧がある
    "body_landmarks", "torso_section", "leg_section", "arm_section", "head_section", "torso_weight", "arm_weight",
    # 服を作る部品(garments.py 用)
    "BodyData", "Vec3", "Weights", "SEG", "ROUND_FOOT", "ROUND_HEAD", "ROUND_LIMB", "ROUND_TORSO",
    "SKIN_GAP", "min_offset", "superellipse", "ring_points", "tube", "loop", "with_caps", "mirror", "new_garment", "add_piece",
    # 素体をなぞらない立体の部品(眼鏡・ひげ・ヘルメットなど。mesh/solids.py)。(頂点, 面) を返すので、ウェイトは呼ぶ側で付ける
    "path_tube", "torus", "sphere_point", "sphere_dome", "ring_stack", "outward",
]
