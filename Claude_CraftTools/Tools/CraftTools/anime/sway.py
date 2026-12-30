"""揺れ物の動き。骨の網(web.py)の節を、重さと体への当たりで動かし、網の骨の動きにする.

- 布の重さは、素立ちの形でちょうどつり合うように入れる。素立ちなら何も動かず、体が傾いたり脚が当たったりした分だけ垂れる
- 上の節から順に、骨の長さを保つ。下の節が上の節を引くことはないので、列ごとの振り子がつながった動きになる
- 計算は節の位置だけで進める(位置ベースの方法)。同じ式を、Unity の毎フレームの処理にも移せる
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np

from anime.parts import skinned, unit
from anime.pose import Stance, at_rest, moves
from anime.rig import SIDES, packed
from anime.threeview import Spot, ThreeView
from anime.web import Rig

STEP = 1.0 / 240.0       # 1回に進める時間(秒)
_FALL = 35.0             # 重さで1秒あたりに増える速さ。頭の高さ(27.7cm)を 1 としたときの 9.8 m/s²
_GRAVITY = np.array([0.0, 0.0, -_FALL])
_ROUNDS = 3              # 1回のあいだに、当たりと長さを直す回数
_LAYER_GAP = 0.015       # 重なった網どうしの、つぶれても残る間(頭の高さに対する比)
_BODY_RUB = 1.2          # 体との摩擦係数。1 より小さいと、ひざを立てて座ったときに、ももに乗ったスカートがお腹のほうへ滑り落ちる
_FLOOR_RUB = 0.1         # 床との摩擦係数。大きいと、すその長い布が床の上で広がらずに固まり、0 にすると、床についたスカートが滑って乱れる
_NUDGE = 0.0018          # 布の外側を通る当たり(Web の beside)が、1回に押す量の上限(頭の高さに対する比)。腕が速く横切ると布と深く重なるので、一度に押し出すと、裾が跳ね上がる
_REACH, _CALM = 168, 600  # 素立ちからポーズへ移るまで(0.7秒)と、そこで揺れがおさまるまで(2.5秒)に進める回数
_STILL, _STIR = 60, 1.0e-4  # 素立ちで動かないことを確かめるときに進める回数(0.25秒)と、許すずれ(頭の高さに対する比)
_TINY = 1.0e-9


@dataclass(frozen=True)
class Block:
    """体の当たり。太さの違う2つの玉をつないだ形で、骨に付いて動く。左右の対になる物は、左だけを書く."""

    group: str
    bone: str
    ends: tuple[Spot, Spot]
    radii: tuple[float, float]


@dataclass(frozen=True)
class Hold:
    """布を押さえておく所. 網の節を、体の骨に付いた所へ引き寄せる(ひざを抱えた腕の下で、コートが落ちずにいるように)."""

    web: str
    column: int  # 縦の線の番号
    row: int     # 上から何番目の節か(一番上は 0)
    bone: str
    at: Spot     # 素立ちのときの位置


def _both_sides(block: Block) -> list[Block]:
    if not block.bone.startswith(SIDES[0]):
        return [block]
    over = tuple((-x, y, s) for x, y, s in block.ends)
    return [block, replace(block, bone=SIDES[1] + block.bone.removeprefix(SIDES[0]), ends=over)]


def _frames(along: np.ndarray, across: np.ndarray) -> np.ndarray:
    """1つ目の軸を along に、2つ目の軸をできるだけ across に合わせた座標の軸 (数, 3, 3)."""
    a = unit(along)
    b = unit(across - (across * a).sum(axis=1, keepdims=True) * a)
    return np.stack([a, b, np.cross(a, b)], axis=2)


def _apply(turns: np.ndarray, points: np.ndarray) -> np.ndarray:
    return np.einsum("nij,nj->ni", turns, points)


def _pushed(out: np.ndarray, deep: np.ndarray, moved: np.ndarray, rub: float | np.ndarray) -> np.ndarray:
    """深さ deep だけ外(out)へ押し出し、押した強さに応じて、表面に沿った横すべり(moved の、面に沿った分)を止める動き。rub は摩擦係数."""
    skid = moved - (moved * out).sum(axis=1, keepdims=True) * out
    stop = np.minimum(rub * deep / np.maximum(np.linalg.norm(skid, axis=1), _TINY), 1.0)
    return out * deep[:, None] - skid * stop[:, None]


class Sway:
    """揺れ物の、ある瞬間の形と勢い. step で時間を進める."""

    def __init__(self, rig: Rig, blocks: Sequence[Block], view: ThreeView, floor: float, wind: Spot = (0.0, 0.0, 0.0), holds: Sequence[Hold] = ()) -> None:
        """floor は、床の高さ(三面図の画素)。wind は、布を押す風の (左へ, 下へ, 後ろへ) の強さで、1秒あたりに増える速さ(重さは _FALL)."""
        self._rig = rig
        self._floor = (view.front.chin - floor) / view.head
        self._push = _GRAVITY + np.array([wind[0], wind[2], -wind[1]])  # 布の全体に、いつも同じだけ掛かる力
        self._lay_nodes(view)
        self._holds = [(self._node(hold), rig.body.index(hold.bone), np.append(view.line([hold.at])[0], 1.0)) for hold in holds]  # (節の番号, 骨の番号, 押さえる所)
        self._lay_contacts([one for block in blocks for one in _both_sides(block)], view)
        self._lay_layers()
        self._spot, self._speed = self._rest.copy(), np.zeros_like(self._rest)
        self._body = np.repeat(np.eye(4)[None], len(rig.body.bones), axis=0)  # 1回前の、体の骨の動き
        self._turns = np.repeat(np.eye(3)[None], len(self._rest), axis=0)  # 節ごとの、上の節からの骨の向き(素立ちからの回転)

    # ------------------------------------------------------------------
    # 素立ちの形から、変わらない値をそろえる
    # ------------------------------------------------------------------

    def _lay_nodes(self, view: ThreeView) -> None:
        """網の節をひと続きの番号にして、上の節・となりの節・骨の長さを求める."""
        rest, row, up, before, after, pairs, web = [], [], [], [], [], [], []
        for number, woven in enumerate(self._rig.webs):
            start, columns = sum(map(len, rest)), woven.columns
            ids = start + np.arange((woven.rows + 1) * columns).reshape(-1, columns)
            column = np.arange(columns)
            beside = (lambda c, n=columns: c % n) if woven.web.ring else (lambda c, n=columns: np.clip(c, 0, n - 1))
            left = column if woven.web.ring else column[:-1]
            rest.append(woven.nodes.reshape(-1, 3))
            row.append(np.repeat(np.arange(woven.rows + 1), columns))
            up.append(np.concatenate([np.full(columns, -1), ids[:-1].reshape(-1)]))
            before.append(ids[:, beside(column - 1)].reshape(-1))
            after.append(ids[:, beside(column + 1)].reshape(-1))
            pairs.append(np.stack([ids[1:, left].reshape(-1), ids[1:, beside(left + 1)].reshape(-1)], axis=1))
            web.append(np.full(ids.size, number))
        self._rest, self._up, self._web = np.concatenate(rest), np.concatenate(up), np.concatenate(web)
        self._before, self._after, self._pairs = np.concatenate(before), np.concatenate(after), np.concatenate(pairs)
        rows = np.concatenate(row)
        self._pins, self._free = np.nonzero(rows == 0)[0], np.nonzero(rows)[0]
        self._joints = np.concatenate([first + np.arange(woven.rows * woven.columns) for woven, first in zip(self._rig.webs, self._rig.starts)])  # 揺れる節ごとの、上の節から自分までの骨の番号
        self._levels = [np.nonzero(rows == r)[0] for r in range(1, rows.max() + 1)]

        self._along = self._rest - self._rest[self._up]  # 上の節から自分への向きと長さ。一番上の節では使わない
        self._length = np.linalg.norm(self._along, axis=1)
        self._across = self._sideways(self._rest)
        # となりの線が無い網(ネクタイ)では、横の向きが決まらないので、体の横を使う
        self._alone = self._free[np.linalg.norm(self._across[self._free], axis=1) < _TINY]
        self._across[self._alone] = [1.0, 0.0, 0.0]
        self._frame = _frames(self._along, self._across)
        down = unit(self._along)
        self._prop = _GRAVITY - (down @ _GRAVITY)[:, None] * down  # 素立ちで、布の張りが支えている分の重さ

        setting = lambda key: np.array([getattr(woven.web, key) for woven in self._rig.webs], dtype=float)
        self._drag, self._gap = setting("drag")[self._web], setting("gap")[self._web] / view.head
        self._stiff = setting("stiff")[self._web] * _FALL / np.maximum(self._length, _TINY)
        self._room = setting("room")[self._web[self._pairs[:, 0]]] * np.linalg.norm(self._rest[self._pairs[:, 1]] - self._rest[self._pairs[:, 0]], axis=1)[:, None]
        self._lay_guides()

    def _lay_guides(self) -> None:
        """体の動きに付いていく物(一番上の節の位置と、骨ごとの元の向き)の、体の骨への付き方。骨では、そのまん中の所の付き方を使う."""
        at = np.where(self._up[:, None] < 0, self._rest, (self._rest + self._rest[self._up]) / 2.0)
        self._bones, self._weights = packed(np.concatenate([self._rig.body.weights(at[self._web == number], woven.web.follow) for number, woven in enumerate(self._rig.webs)]))

    def _node(self, hold: Hold) -> int:
        """押さえる節の、ひと続きの番号."""
        number = next((i for i, woven in enumerate(self._rig.webs) if woven.web.name == hold.web), None)
        if number is None:
            raise ValueError(f"押さえる網 {hold.web} が無い。あるのは {[woven.web.name for woven in self._rig.webs]}")
        rows, columns = self._rig.webs[number].nodes.shape[:2]
        if not (0 < hold.row < rows and 0 <= hold.column < columns):
            raise ValueError(f"{hold.web}: 押さえられるのは、線 0〜{columns - 1} の節 1〜{rows - 1}(線 {hold.column} の節 {hold.row} は無い)")
        return int(np.nonzero(self._web == number)[0][0]) + hold.row * columns + hold.column

    def _sideways(self, spot: np.ndarray) -> np.ndarray:
        """骨ごとの、前のとなりの線から、次のとなりの線への向き."""
        wide = spot[self._after] - spot[self._before]
        return wide + wide[self._up]

    def _lay_contacts(self, blocks: Sequence[Block], view: ThreeView) -> None:
        """当たりを調べる点(節と、つながった節どうしのまん中)と、体の当たり."""
        free = self._free
        self._touch = np.concatenate([np.stack([free, free], axis=1), self._pairs, np.stack([free, self._up[free]], axis=1)])
        self._ends = np.stack([view.line(block.ends) for block in blocks])  # (当たりの数, 2, 3)
        self._radii = np.array([block.radii for block in blocks]) / view.head
        self._owner = np.array([self._rig.skeleton.index(block.bone) for block in blocks])
        hits, self._beside = (np.array([[block.group in groups for block in blocks] for groups in table])[self._web[self._touch[:, 0]]]
                              for table in ([woven.web.hits for woven in self._rig.webs], [woven.web.beside for woven in self._rig.webs]))
        # 網ごとの、布が吊られている所。一番上の節のまん中で、体に付いて動く
        self._hubs = np.stack([woven.nodes[0].mean(axis=0) for woven in self._rig.webs])
        self._hub_bones, self._hub_weights = packed(np.concatenate([self._rig.body.weights(hub[None], woven.web.follow) for hub, woven in zip(self._hubs, self._rig.webs)]))
        _, _, spare = self._to_blocks(self._rest[self._touch].mean(axis=1), self._ends)
        # 素立ちですでに近い所・めり込んでいる所は、その近さまで許す(押し出すと、素立ちの形が変わる)
        self._need = np.where(hits, np.minimum(self._gap[self._touch[:, 0]][:, None], spare), -np.inf)
        self._hung = np.nonzero(self._up[self._touch[:, 1]] < 0)[0]  # 一番上の節と、その下の節のまん中
        self._below = np.searchsorted(free, self._touch[self._hung, 0])  # その下の節
        loose = (self._up[self._touch] >= 0).astype(float)
        self._pull = loose / np.maximum(loose.mean(axis=1, keepdims=True), 0.5)  # まん中の点を 1 だけ動かすために、両端の節を動かす量

    def _to_blocks(self, points: np.ndarray, ends: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """点ごと・当たりごとの (外への向き, 当たりの軸からの距離, 当たりの表面からの距離。中なら負)."""
        a, edge = ends[:, 0], ends[:, 1] - ends[:, 0]
        t = np.clip(((points[:, None] - a) * edge).sum(axis=2) / np.maximum((edge * edge).sum(axis=1), _TINY), 0.0, 1.0)
        away = points[:, None] - a - t[..., None] * edge
        far = np.linalg.norm(away, axis=2)
        return away / np.maximum(far, _TINY)[..., None], far, far - self._radii[:, 0] - (self._radii[:, 1] - self._radii[:, 0]) * t

    def _lay_layers(self) -> None:
        """重なりの内側の網に対する、外側の節の位置。内側の網の下の端や横の端より外にある節は、重なっていないとみなす."""
        found = []
        for number, woven in enumerate(self._rig.webs):
            for name in woven.web.over:
                inner = next((i for i, other in enumerate(self._rig.webs[:number]) if other.web.name == name), None)
                if inner is None:
                    raise ValueError(f"{woven.web.name}: 内側の網 {name} は、先に書く")
                under, nodes = self._rig.webs[inner], self._free[self._web[self._free] == number]
                column, row, away = under.place(self._rest[nodes])
                within = (row > 0.0) & (row < under.rows - _TINY)
                if not under.web.ring:
                    within &= (column > _TINY) & (column < under.columns - 1.0 - _TINY)
                nodes, away = nodes[within], away[within]
                body = self._rig.body.weights(self._rest[nodes], under.web.follow)
                bones, weights = packed(self._rig.on_web(inner, self._rest[nodes], body))
                found.append((nodes, bones, weights, unit(away), np.maximum(np.linalg.norm(away, axis=1) - _LAYER_GAP, 0.0)))
        self._layers = tuple(np.concatenate(part) for part in zip(*found)) if found else None

    def record(self) -> dict[str, np.ndarray | float | int]:
        """Unity で同じ計算をするための、変わらない値(押さえる所と風は含まない). 単位と軸は、ここでの座標のまま."""
        touch, block = np.nonzero(np.isfinite(self._need))  # 当たりを調べる組だけにする(布ごとに、当たる体の部分は限られている)
        below = np.full(len(self._touch), -1)
        below[self._hung] = self._below
        joint = np.full(len(self._rest), -1)
        joint[self._free] = self._joints
        alone = np.zeros(len(self._rest), dtype=int)
        alone[self._alone] = 1
        nodes, layer_bones, layer_weights, facing, spare = self._layers
        hub = np.where(self._beside[touch, block], self._web[self._touch[touch, 0]], -1)
        return {
            # 節ごと。up は上の節(一番上の節では -1)、joint は上の節から自分までの骨の番号、level は上から順に並べた節
            "rest": self._rest, "up": self._up, "before": self._before, "after": self._after, "joint": joint, "level": np.concatenate(self._levels), "alone": alone,
            "along": self._along, "across": self._across, "length": self._length, "prop": self._prop, "drag": self._drag, "stiff": self._stiff,
            "bones": self._bones, "weights": self._weights,
            # となりの線との組
            "pairs": self._pairs, "room": self._room,
            # 当たりを調べる点と、体の当たり。contact_from[i] から contact_from[i + 1] の手前までが、点 i の組
            "touch": self._touch, "pull": self._pull, "below": below, "contact_from": np.searchsorted(touch, np.arange(len(self._touch) + 1)),
            "contact_block": block, "contact_need": self._need[touch, block], "ends": self._ends, "radii": self._radii, "owner": self._owner,
            # 布の外側を通る当たりが、押す向きの目当てにする所(網ごと)。contact_hub は、その番号。普通の当たりでは -1
            "contact_hub": hub, "hubs": self._hubs, "hub_bones": self._hub_bones, "hub_weights": self._hub_weights,
            # 重なりの外側の節
            "layer_node": nodes, "layer_bones": layer_bones, "layer_weights": layer_weights, "layer_facing": facing, "layer_spare": spare,
            "floor": self._floor, "gravity": _FALL, "step": STEP, "rounds": _ROUNDS, "body_rub": _BODY_RUB, "floor_rub": _FLOOR_RUB, "nudge": _NUDGE,
        }

    # ------------------------------------------------------------------
    # 動かす
    # ------------------------------------------------------------------

    def step(self, body: np.ndarray) -> None:
        """体の骨の動き body まで、STEP 秒だけ進める."""
        up, free, pins, spot = self._up, self._free, self._pins, self._spot
        # 元の向きは、上の骨からではなく体から取る。上の骨から取ると、腕に押された所のねじれが、下へ伝わるほど大きくなって裾がよじれる
        lead = np.einsum("nk,nkij->nij", self._weights, body[self._bones][:, :, :3, :3])
        turn = _frames(_apply(lead, self._along), _apply(lead, self._across)) @ self._frame.transpose(0, 2, 1)
        held = spot[up] + _apply(turn, self._along)  # 元の向きのときの位置
        push = self._push - _apply(turn, self._prop) + self._stiff[:, None] * (held - spot)
        speed = (self._speed + push * STEP) * np.exp(-self._drag * STEP)[:, None]
        spot = spot + speed * STEP
        spot[pins] = skinned(self._rest[pins], self._bones[pins], self._weights[pins], body)
        ends = np.einsum("nij,nkj->nki", body[self._owner][:, :3, :3], self._ends) + body[self._owner][:, None, :3, 3]
        need = self._need_now(spot, ends)
        back = self._body[self._owner] @ np.linalg.inv(body[self._owner])
        inward = self._to_hubs(ends, body)
        under = None if self._layers is None else self._under_layers(body)
        self._hold_length(spot)  # 先に長さを直す。重さで下へずれたまま当たりを調べると、素立ちでも体に触れて押される
        for _ in range(_ROUNDS):
            self._hold_width(spot)
            if under is not None:
                self._stay_over(spot, *under)
            self._keep_out(spot, ends, need, back, inward)
            self._pull_to_holds(spot, body)
            self._hold_length(spot)
        self._speed, self._spot, self._body = (spot - self._spot) / STEP, spot, body

        # 骨の向きは、となりの線への向きも合わせて決める(布の面がねじれない)
        across = self._sideways(spot)
        across[self._alone] = _apply(turn[self._alone], self._across[self._alone])
        self._turns[free] = _frames((spot - spot[up])[free], across[free]) @ self._frame[free].transpose(0, 2, 1)

    def _hold_length(self, spot: np.ndarray) -> None:
        """上の節から順に、骨の長さを保つ."""
        for level in self._levels:
            top = spot[self._up[level]]
            spot[level] = top + unit(spot[level] - top) * self._length[level][:, None]

    def _pull_to_holds(self, spot: np.ndarray, body: np.ndarray) -> None:
        """押さえた節を、押さえる所へ置く。そこまでの上の節も、張って届かない分だけ引き寄せる(長さは上からしか直さないので、これがないと届かない)."""
        for node, bone, at in self._holds:
            spot[node] = (body[bone] @ at)[:3]
            while self._up[self._up[node]] >= 0:
                node, below = self._up[node], node
                gap = spot[below] - spot[node]
                far = np.linalg.norm(gap)
                spot[node] += gap * max(far - self._length[below], 0.0) / max(far, _TINY)

    def _hold_width(self, spot: np.ndarray) -> None:
        """となりの線との間を、縮みすぎ・伸びすぎない幅に保つ."""
        a, b = self._pairs.T
        gap = spot[b] - spot[a]
        far = np.linalg.norm(gap, axis=1)
        fix = gap * ((far - np.clip(far, *self._room.T)) / np.maximum(far, _TINY) / 2.0)[:, None]
        np.add.at(spot, a, fix)
        np.add.at(spot, b, -fix)

    def _need_now(self, spot: np.ndarray, ends: np.ndarray) -> np.ndarray:
        """体から離しておく距離。動かせない一番上の節が体に近づいているときは、すぐ下の布にもその分を許す(無理に離すと、布が反対の側へめくれる)."""
        _, _, spare = self._to_blocks(spot[self._touch[self._hung, 1]], ends)
        need = self._need.copy()
        need[self._hung] = np.minimum(need[self._hung], (need[self._below] + spare) / 2.0)
        return need

    def _to_hubs(self, ends: np.ndarray, body: np.ndarray) -> np.ndarray:
        """当たりの軸から、布が吊られている所へ向かう、軸に垂直な向き (網の数, 当たりの数, 3)."""
        line = unit(ends[:, 1] - ends[:, 0])
        toward = skinned(self._hubs, self._hub_bones, self._hub_weights, body)[:, None] - ends.mean(axis=1)
        return unit(toward - (toward * line).sum(axis=2, keepdims=True) * line)

    def _only_inward(self, out: np.ndarray, far: np.ndarray, lack: np.ndarray, inward: np.ndarray) -> None:
        """布の外側を通る当たりでは、押す向き out を inward にし、押す深さ lack を、その向きへ当たりから出るまでにする."""
        point, block = np.nonzero(self._beside & (lack > 0.0))
        way, reach, deep = inward[self._web[self._touch[point, 0]], block], far[point, block], lack[point, block]
        along = reach * (out[point, block] * way).sum(axis=1)  # 軸から、押す向きへ測った位置
        leave = np.sqrt((reach + deep) ** 2 - reach ** 2 + along ** 2) - along
        out[point, block] = way
        lack[point, block] = np.where(along > 0.0, np.minimum(leave, _NUDGE), 0.0)  # 反対の側へ回った布は、押さずに戻らせる

    def _keep_out(self, spot: np.ndarray, ends: np.ndarray, need: np.ndarray, back: np.ndarray, inward: np.ndarray) -> None:
        """体と床の外へ出す。back は、当たりごとの、体の表面を1回前の所へ戻す行列。inward は _to_hubs の結果."""
        at = spot[self._touch].mean(axis=1)
        out, far, spare = self._to_blocks(at, ends)
        lack = need - spare
        self._only_inward(out, far, lack, inward)
        worst, row = lack.argmax(axis=1), np.arange(len(lack))
        hit = np.nonzero(lack[row, worst] > 0.0)[0]
        if len(hit):
            block, deep = worst[hit], lack[hit, worst[hit]]
            moved = _apply(back[block, :3, :3], at[hit]) + back[block, :3, 3] - self._spot[self._touch[hit]].mean(axis=1)  # 体の表面に対して動いた分
            push = _pushed(out[hit, block], deep, moved, np.where(self._beside[hit, block], 0.0, _BODY_RUB))
            # 1つの節を何か所もで押すときは、深い所ほど強く効かせた平均を取る(足すと、押しすぎて跳ねる)
            total, weight = np.zeros_like(spot), np.zeros(len(spot))
            for node, pull in zip(self._touch[hit].T, self._pull[hit].T):
                np.add.at(total, node, push * (pull * deep)[:, None])
                np.add.at(weight, node, deep)
            spot += total / np.maximum(weight, _TINY)[:, None]
        low = self._free[spot[self._free, 2] < self._floor]
        spot[low] += _pushed(np.array([[0.0, 0.0, 1.0]]), self._floor - spot[low, 2], spot[low] - self._spot[low], _FLOOR_RUB)

    def _under_layers(self, body: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """重なりの内側の網の、(外側の節があった所, 外への向き)."""
        nodes, bones, weights, facing, _ = self._layers
        now = self.moves(body)
        turn = np.einsum("nk,nkij->nij", weights, now[bones][:, :, :3, :3])
        return skinned(self._rest[nodes], bones, weights, now), unit(_apply(turn, facing))

    def _stay_over(self, spot: np.ndarray, under: np.ndarray, out: np.ndarray) -> None:
        """外側の網を、内側の網より外に保つ."""
        nodes, spare = self._layers[0], self._layers[4]
        lack = -((spot[nodes] - under) * out).sum(axis=1) - spare
        spot[nodes] += out * np.maximum(lack, 0.0)[:, None]

    def moves(self, body: np.ndarray) -> np.ndarray:
        """体と網の、骨の動き (骨の数, 4, 4)."""
        out = np.zeros((len(self._rig.skeleton.bones), 4, 4))
        out[: len(body)] = body
        node, bone = self._free, self._joints
        out[bone, :3, :3], out[bone, 3, 3] = self._turns[node], 1.0
        out[bone, :3, 3] = self._spot[self._up[node]] - _apply(self._turns[node], self._rest[self._up[node]])
        return out

    def check_still(self) -> None:
        """素立ちのまま時間を進めても、布が動かないことを確かめる(動くなら、設定画に合わせた形が、遊んでいるうちに崩れていく)."""
        still = moves(self._rig.body, at_rest(self._rig.body))
        for _ in range(_STILL):
            self.step(still)
        far = np.linalg.norm(self._spot - self._rest, axis=1)
        if far.max() > _STIR:
            loose = sorted({self._rig.webs[number].web.name for number in self._web[far > _STIR]})
            raise ValueError(f"素立ちなのに、揺れ物 {loose} が動く(最大で、頭の高さの {far.max():.4f} 倍)")

    def go(self, stance: Stance) -> np.ndarray:
        """素立ちから stance へ、なめらかに移る。stance での体の骨の動きを返す."""
        body, start = self._rig.body, at_rest(self._rig.body)
        for share in (np.arange(_REACH) + 1.0) / _REACH:
            self.step(moves(body, start.toward(stance, float(share * share * (3.0 - 2.0 * share)))))
        return moves(body, stance)

    def settled(self, stance: Stance) -> np.ndarray:
        """素立ちから stance へ移り、揺れがおさまったときの、体と網の骨の動き."""
        last = self.go(stance)
        for _ in range(_CALM):
            self.step(last)
        return self.moves(last)
