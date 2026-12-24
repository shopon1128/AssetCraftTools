// 絵(動かない画像)の見せ方。種類ごとの見せ方がそろえる項目は page.js の VIEWS に書いた。

import { LoadPicture } from "/api.js";
import { Find } from "/dom.js";
import { SetCell, ShowSurface } from "/surface.js";

const MAX_FIT_ZOOM = 2;           // 小さい画像も、全体表示ではこの倍率までしか拡大しない
const PIXELATED_FROM = 3;         // ここまで拡大したら補間せずに見せる(少しの拡大で補間を切ると、3D の絵がギザギザに見える)

const _picture = Find("picture");

const LOOK = { Fit: (a_zoom) => Math.min(a_zoom, MAX_FIT_ZOOM), pixelatedFrom: PIXELATED_FROM };

function Show(a_item, a_media, a_strokes, a_isSame) {
  _picture.src = a_media.src;
  _picture.alt = a_item.name;
  SetCell(0, 0, true);
  ShowSurface([a_media.naturalWidth, a_media.naturalHeight], LOOK, a_isSame);
}

export const imageView = {
  texts: { tab: "絵", comment: "この絵へのコメント", clear: "赤を全部消す", mark: "", help: "直したい所に、赤で丸や線を描いてください。" },
  Load: LoadPicture,
  Show,
  Pick() {},
  Leave() {},
  Pause() {},
  Toggle() {},
  Step() {},
  Reveal() {},
  SetNote() {},
  PositionText: () => "",
};
