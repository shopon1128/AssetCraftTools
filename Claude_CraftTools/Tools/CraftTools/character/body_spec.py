"""素体(肌の体)のトポロジの定数と、寸法・体格バリアントの**既定値**.

出典: PandoraJack の Tools/AssetGen/character/body_spec.py(SOLDUSK から移植されたもの。2026-10-07 にここへ移植)。
基準の寸法は、SOLDUSK で Unity の BodyProportions を使って調整し終えた値を PandoraJack の4人に合わせたもの。

プロジェクトの定義(character_defs.py)は、BASE からの差分(BODY)と、使う体格バリアント(BUILDS)を書く。
merged() に渡すと、高さのパラメータを体格が触っていないかを確かめたうえで、マージした寸法を返す。
メッシュの組み立ては character/body.py。
"""

from __future__ import annotations


# ----------------------------------------------------------------------
# トポロジを決める定数
# ----------------------------------------------------------------------

# 断面の分割数。
#
# これは「パラメータ」ではなく「定数」である。
# シェイプキーは頂点数と頂点の並び順が完全に一致する2つの形の差分でしか作れない。
# 分割数をパラメータにすると、体格を変えた瞬間に頂点数が変わってシェイプキーを
# 作れなくなる。体格差は「頂点の位置だけ」を動かして表現する。
SEG: int = 12

# 断面の角ばり具合。2.0 で楕円、大きいほど角が立つ
ROUND_TORSO: float = 2.3   # 胴。わずかに角を残すとデフォルメでも厚みが読める
ROUND_LIMB: float = 2.0    # 腕と脚。円でよい
ROUND_HEAD: float = 2.3
ROUND_FOOT: float = 2.8    # 靴。角ばっているほうが足に見える


# ----------------------------------------------------------------------
# 基準の寸法
# ----------------------------------------------------------------------

# 高さに関わる比率と、太さに関わる比率を分けて持つ。
# 体格バリアントが触ってよいのは「太さ」側だけ(理由は BUILD_KEYS を参照)。
BASE: dict[str, float] = {
    # --- 全体 ---
    "total_height": 1.704,   # 全高(メートル)
    "head_ratio": 3.65,      # 頭身。小さいほどデフォルメが強い

    # --- 高さの配分(体格では動かさない) ---
    #
    # **脚の長さを主役にして、胴を余りにする。**
    # 逆(胴を決めて脚を余りにする)だと、胴をいじるたびに脚の長さが巻き添えで動き、
    # 「脚だけ少し伸ばす」ができない。見た目に効くのは脚の長さなので、そちらを直接持つ。
    # 三頭身のデフォルメに人間並みの股下比(0.40)を与えると、脚だけが妙に
    # 「ちゃんとして」いて不気味に見える。SD は胴が主役で、脚は添え物でよい
    "leg_ratio": 0.31,       # 股下(足裏から股まで)の高さ(全高に対する比)
    "neck_ratio": 0.05,      # 首の高さ(頭の高さに対する比)
    "arm_length": 0.394,     # 腕の長さ(全高に対する比)

    # --- 太さ・幅(体格で動かす) ---
    "head_width": 1.15,      # 頭の横幅(頭の高さに対する比)
    "head_depth": 1.15,      # 頭の奥行き(頭の高さに対する比)
    "shoulder_width": 1.253, # 肩幅(頭の幅に対する比)
    "torso_depth": 0.506,    # 胴の奥行き(肩幅に対する比)
    "hip_ratio": 0.916,      # 腰幅(肩幅に対する比)
    "arm_thickness": 0.314,  # 腕の太さ(頭の幅に対する比)
    "leg_thickness": 0.36,   # 脚の太さ(頭の幅に対する比)
    # 靴の長さ。SOLDUSK では 0.78 だと全高の 20.6%(実寸 33cm)もあり、ヒレのように見えた
    "foot_length": 0.696,    # 足の長さ(頭の幅に対する比)
    "foot_width": 1.384,     # 足の幅(脚の太さに対する比)

    # --- 体格パラメータ(基準は 1.0 / 0.0) ---
    "bulk": 1.0,             # 胴と首の肉付き(手足には掛からない。limb と役割を分ける)
    "belly": 0.0,            # 腹の張り出し。腰から胸下にかけて前へ出す
    "chest": 1.0,            # 胸板の厚みと広さ
    "waist": 1.0,            # ウエストの絞り。小さいほどくびれる
    "shoulder_scale": 1.0,   # 肩幅。胴の肩と腕の付け根が一緒に動く
    "limb": 1.0,             # 腕と脚の太さ
    # 頭の大きさ。**これだけは実際の全高を変えてよい**(理由は下の LargeHead を参照)
    "head_scale": 1.0,

    # --- 頭頂の形(基準は 0.0 = 元の丸い頭) ---
    # 頭の上側(CROWN_START より上。顔の帯より上)だけを変える。顔・関節・ボーンの位置は動かない。
    # 頭は Head ボーン1本に追従するので、head_scale と同じく実際の全高が変わってよい(盛り上げたぶん伸びる)
    "crown_rise": 0.0,       # 頭頂を持ち上げる高さ(頭の高さに対する比)。禿げ頭の高い頭頂(ガンジー)など
    "crown_taper": 0.0,      # 頭の上側を上へ行くほど細らせる割合(0〜1)。大きいほど頭頂が尖る
}

# 頭頂の形(crown_rise / crown_taper)が効き始める高さ(頭の高さに対する比。0 があご先)。
# 頭の断面の表(character/body.py の HEAD_PROFILE)で「ここまで半径を保つ」とした顔の帯の上端。
# ここより下を動かすと、顔テクスチャの位置と髪の生え際がずれる
CROWN_START: float = 0.70


# ----------------------------------------------------------------------
# 体格バリアント
# ----------------------------------------------------------------------

# 使い方は方式で変わる:
#   固定キャスト(fixed、PandoraJack) … キャラクターごとに1つ選んで**形に焼き込む**(Unity で体格を動かさない)
#   体格可変(variants、SOLDUSK)     … 全部を**シェイプキー**にして1つの FBX に入れ、Unity で重みを動かす
#
# 守るべき制約(どちらの方式でも):
#
# 1. **全高と関節の位置を変えてはいけない**
#    ボーンは基準形の寸法で1つだけ組み、4人で共有する(アニメーションを共有するため)。
#    高さに効くパラメータを動かすと、肘や膝の位置がボーンとずれて
#    曲げたときに破綻する。だからここで触るのは太さ・幅・奥行きだけにする。
#
# 2. **肩幅は控えめにする**
#    肩幅だけは、胴と一緒に腕の付け根も動かすため、肩の回転中心がボーンから
#    ずれる。±8% 程度(実寸で 2.6cm 前後)までに抑える。
BUILD_KEYS: dict[str, dict[str, float]] = {
    # 太い。肉が付いて腹が出て、くびれが消える
    "Heavy": {
        "bulk": 1.22,
        "belly": 0.34,
        "chest": 1.06,
        "waist": 1.20,
        "limb": 1.16,
    },
    # 痩せ。全体に細く、腹がへこみ、くびれが立つ
    "Gaunt": {
        "bulk": 0.84,
        "belly": -0.12,
        "chest": 0.92,
        "waist": 0.84,
        "limb": 0.84,
    },
    # 細身(PandoraJack で追加)。胴は痩せ型に近いが、腿は細くしすぎない。
    # 4人が同じ椅子に座るので、腿の太さが違いすぎると座面から浮く人が出る
    # (Gaunt の limb 0.84 では、標準より 2cm 余計に浮いた)
    "Slim": {
        "bulk": 0.88,
        "belly": -0.08,
        "chest": 0.94,
        "waist": 0.88,
        "limb": 0.94,
    },
    # 筋肉質。胸が張り、ウエストが締まり、手足が太い
    "Muscular": {
        "bulk": 1.06,
        "chest": 1.22,
        "waist": 0.90,
        "limb": 1.20,
        "shoulder_scale": 1.05,
    },
    # 肩幅が広い
    "BroadShoulder": {
        "shoulder_scale": 1.08,
    },
    # 肩幅が狭い
    "NarrowShoulder": {
        "shoulder_scale": 0.92,
    },
    # 頭が小さい = 頭身が上がり、**背が高く見える**
    "SmallHead": {
        "head_scale": 0.90,
    },
    # 頭が大きい = 頭身が下がり、背が低く/幼く見える
    "LargeHead": {
        "head_scale": 1.10,
    },
}

# 頭の大きさだけは、シェイプキーで**実際の全高が変わる**。
#
# ボーンとずれないのかというと、ずれない。
# 頭のメッシュは全頂点が Head ボーン1本に 1.0 で追従しているので、
# 頭を縮めても膨らませても、Head ボーンとの関係は保たれたままになる。
# 関節(肘・膝・股)の位置は一切動かないので、曲げも破綻しない。
#
# そして「同じ体で頭だけ小さい」は、現実に背が高く見える条件そのものなので、
# 均一スケールによる大小とは別の軸として身長差を作れる。
HEAD_SCALE_KEYS: frozenset[str] = frozenset({"SmallHead", "LargeHead"})

# 頭の大きさを変えるパラメータ。これを触る体格バリアントだけは全高が変わってよい(検査はキーの名前ではなくこれで判断する)
HEAD_SCALE_PARAM: str = "head_scale"

# 頭頂の高さを変えるパラメータ。頭の大きさと同じく、頭だけが伸びるので全高が変わってよい
CROWN_RISE_PARAM: str = "crown_rise"


def changes_head(build: dict[str, float]) -> bool:
    """その体格バリアントが頭の大きさ・頭頂の高さを変える(= 全高が変わってよい)か."""
    return HEAD_SCALE_PARAM in build or CROWN_RISE_PARAM in build


# 体格で動かしてはいけないパラメータ。merged() の検証で使う。
# ここに載っている値を BUILD_KEYS が上書きしていたら、その場で止める。
HEIGHT_PARAMS: frozenset[str] = frozenset({
    "total_height",
    "head_ratio",
    "leg_ratio",
    "neck_ratio",
    "arm_length",
})


def merged(
    body: dict[str, float] | None = None,
    builds: dict[str, dict[str, float]] | None = None,
    variant: str | None = None,
) -> dict[str, float]:
    """既定の寸法(BASE)にプロジェクトの差分(body)と体格バリアントを重ねた辞書を返す.

    variant が None なら基準形そのもの。builds を省くと既定の BUILD_KEYS を使う。
    知らない項目は黙って捨てずに止める(打ち間違えると「変えたのに形が変わらない」になる)。
    """
    params = dict(BASE)
    unknown = sorted(set(body or {}) - set(BASE))
    if unknown:
        raise KeyError(f"素体に未定義の寸法がある: {unknown}(使えるのは {sorted(BASE)})")
    params.update(body or {})
    if variant is None:
        return params

    table = BUILD_KEYS if builds is None else builds
    if variant not in table:
        raise KeyError(f"未定義の体格バリアント: {variant}(使えるのは {sorted(table)})")

    overrides = table[variant]
    invalid = HEIGHT_PARAMS & overrides.keys()
    if invalid:
        raise ValueError(
            f"体格バリアント '{variant}' が高さのパラメータを触っている: {sorted(invalid)}。"
            "高さを変えるとボーンとずれるため、太さ・幅だけを動かすこと")
    unknown = sorted(set(overrides) - set(BASE))
    if unknown:
        raise KeyError(f"体格バリアント '{variant}' に未定義の項目がある: {unknown}")

    params.update(overrides)
    return params
