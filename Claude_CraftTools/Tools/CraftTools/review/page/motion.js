// 動き(コマを並べたシート)の見せ方。再生し、止めたコマに赤を描ける。

import { LoadPicture } from "/api.js";
import { DrawChoices, Find, MarkChoice } from "/dom.js";
import { SetCell, ShowSurface } from "/surface.js";

const SPEEDS = [{ value: 1, label: "実際の速さ" }, { value: 0.5, label: "1/2" }, { value: 0.25, label: "1/4" }];
const REST_SECONDS = 0.8;         // くり返さない動きは、最後のコマでこの間止めてから、もう一度見せる
const FRAME_SIDE = 640;           // 1コマを拡大して見せるときの長辺の目安(marks.py が焼き込む絵と同じ大きさにそろえる)
const NUMBER_STEPS = [[24, 1], [60, 5], [Infinity, 10]];  // コマ数がここまでなら、番号をいくつおきに書くか

const _ui = Object.fromEntries(
  ["cell", "rows", "frames", "motionPlay", "framePrev", "frameNext", "frameValue", "speeds", "backdrop", "sheet"]
    .map((a_id) => [a_id, Find(a_id)]));
const _paper = _ui.cell.getContext("2d");

let _motion = null;         // common/motion_list.py の Motion
let _sheetImage = null;
let _row = 0;
let _frame = 0;
let _isPlaying = false;
let _progress = 0;           // 再生した長さ(コマ数。小数)
let _clock = 0;
let _speed = 1;

const LinesPerRow = () => Math.ceil(_motion.frames / _motion.columns);
const RowName = (a_row) => _motion.row_names[a_row] ?? (_motion.rows > 1 ? `${a_row + 1}行目` : "");

function Show(a_item, a_media, a_strokes, a_isSame) {
  _motion = a_item.motion;
  _sheetImage = a_media;
  _ui.cell.width = _motion.frame_width;
  _ui.cell.height = _motion.frame_height;
  DrawChoices(_ui.rows, Array.from({ length: _motion.rows }, (_, a_row) => ({ value: a_row, label: RowName(a_row) })), PickRow);
  _ui.rows.hidden = _motion.rows === 1;
  DrawFrameCells();
  if (!a_isSame) {
    // 描いた赤があれば、そのコマで止めて見せる
    const marked = a_strokes[0];
    _row = marked?.row ?? 0;
    _frame = marked?.frame ?? 0;
    _isPlaying = !marked && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  }
  _row = Math.min(_row, _motion.rows - 1);
  _frame = Math.min(_frame, _motion.frames - 1);
  _progress = _frame;
  ShowSurface([_motion.frame_width, _motion.frame_height], { Fit: FitCell, pixelatedFrom: _motion.pixel_art ? 1 : Infinity }, a_isSame);
  MarkNote(a_strokes);
  SetPlaying(_isPlaying);
}

/** 小さいコマは拡大して見せる。ドット絵は、画素の大きさがそろって見えるよう整数倍にする。 */
function FitCell(a_zoom) {
  const zoom = Math.min(a_zoom, Math.max(1, FRAME_SIDE / Math.max(_motion.frame_width, _motion.frame_height)));
  return _motion.pixel_art && zoom > 1 ? Math.floor(zoom) : zoom;
}

// ---- 再生 ----
function SetPlaying(a_isPlaying) {
  _isPlaying = a_isPlaying;
  _ui.motionPlay.textContent = a_isPlaying ? "止める" : "再生";
  _progress = _frame;
  _clock = performance.now();
  DrawFrame();
  if (a_isPlaying) requestAnimationFrame(Tick);
}

let _tickId = 0;

function Tick(a_now) {
  // 止めてすぐ再生したとき、前の予約と新しい予約の両方が走って倍の速さにならないようにする
  cancelAnimationFrame(_tickId);
  if (!_isPlaying) return;
  _progress += Math.max(0, a_now - _clock) / 1000 * _motion.fps * _speed;
  _clock = Math.max(_clock, a_now);
  const rest = _motion.loop ? 0 : REST_SECONDS * _motion.fps * _speed;
  _progress %= _motion.frames + rest;
  const frame = Math.min(Math.floor(_progress), _motion.frames - 1);
  if (frame !== _frame) {
    _frame = frame;
    DrawFrame();
  }
  _tickId = requestAnimationFrame(Tick);
}

function DrawFrame() {
  const { frame_width: width, frame_height: height, columns } = _motion;
  _paper.clearRect(0, 0, width, height);
  // common/motion_list.py の Motion.box と同じ並び
  _paper.drawImage(_sheetImage, (_frame % columns) * width, (_row * LinesPerRow() + Math.floor(_frame / columns)) * height, width, height, 0, 0, width, height);
  SetCell(_row, _frame, !_isPlaying);
  MarkChoice(_ui.rows, _row);
  [..._ui.frames.children].forEach((a_cell, a_index) => a_cell.classList.toggle("now", a_index === _frame));
  _ui.frameValue.textContent = `${_frame + 1} / ${_motion.frames} コマ`;
  _ui.frames.setAttribute("aria-valuenow", _frame + 1);
}

function GoTo(a_row, a_frame) {
  _row = a_row;
  _frame = (a_frame + _motion.frames) % _motion.frames;
  SetPlaying(false);
}

function PickRow(a_row) {
  _row = a_row;
  DrawFrame();
  MarkNote(_noted);
}

// ---- コマの並び ----
let _noted = [];             // 赤の入ったコマに印を付けるための、今の線の一覧

function DrawFrameCells() {
  const [, step] = NUMBER_STEPS.find(([a_most]) => _motion.frames <= a_most);
  const isTight = step > 1;
  _ui.frames.classList.toggle("tight", isTight);
  _ui.frames.replaceChildren(...Array.from({ length: _motion.frames }, (_, a_index) => {
    const cell = document.createElement("span");
    const number = a_index + 1;
    // 狭いときの最後の番号は、右の端で切れるので書かない
    const isLabeled = number === 1 || (number % step === 0 && !(isTight && number === _motion.frames));
    cell.textContent = isLabeled ? number : "";
    return cell;
  }));
  _ui.frames.setAttribute("aria-valuemax", _motion.frames);
}

function MarkNote(a_strokes) {
  _noted = a_strokes;
  const inRow = new Set(a_strokes.filter((a_stroke) => a_stroke.row === _row).map((a_stroke) => a_stroke.frame));
  [..._ui.frames.children].forEach((a_cell, a_index) => a_cell.classList.toggle("inked", inRow.has(a_index)));
  const rows = new Set(a_strokes.map((a_stroke) => a_stroke.row));
  [..._ui.rows.children].forEach((a_button, a_index) => a_button.classList.toggle("inked", rows.has(a_index)));
}

function Scrub(a_event) {
  if (a_event.buttons === 0) return;
  const box = _ui.frames.getBoundingClientRect();
  const frame = Math.floor((a_event.clientX - box.left) / box.width * _motion.frames);
  GoTo(_row, Math.min(_motion.frames - 1, Math.max(0, frame)));
}

_ui.frames.addEventListener("pointerdown", (a_event) => {
  _ui.frames.setPointerCapture(a_event.pointerId);
  Scrub(a_event);
});
_ui.frames.addEventListener("pointermove", Scrub);
_ui.motionPlay.addEventListener("click", () => SetPlaying(!_isPlaying));
_ui.framePrev.addEventListener("click", () => GoTo(_row, _frame - 1));
_ui.frameNext.addEventListener("click", () => GoTo(_row, _frame + 1));
_ui.backdrop.addEventListener("click", () => {
  const isDark = _ui.sheet.classList.toggle("dark");
  _ui.backdrop.setAttribute("aria-pressed", String(isDark));
});

function PickSpeed(a_speed) {
  _speed = a_speed;
  MarkChoice(_ui.speeds, a_speed);
}
DrawChoices(_ui.speeds, SPEEDS, PickSpeed);
PickSpeed(_speed);

export const motionView = {
  texts: {
    tab: "動き", comment: "この動きへのコメント", clear: "このコマの赤を消す", mark: "このコマの番号をコメントに書く",
    help: "絵の上に描き始めると止まり、赤はそのコマに付きます。スペースキーで再生と停止、← → で1コマずつ動きます。",
  },
  Load: LoadPicture,
  Show,
  Pick() {},
  Leave() { _isPlaying = false; },
  Pause: () => { if (_isPlaying) SetPlaying(false); },
  Toggle: () => SetPlaying(!_isPlaying),
  Step: (a_direction) => GoTo(_row, _frame + a_direction),
  Reveal: (a_row, a_frame) => GoTo(a_row, a_frame),
  SetNote: (a_strokes) => MarkNote(a_strokes),
  /** 指したいコマで止めてから書く(流れたままだと、押した瞬間のコマが何だったか確かめられない)。 */
  PositionText() {
    SetPlaying(false);
    return `[${[RowName(_row), `${_frame + 1}コマ目`].filter(Boolean).join(" ")}]`;
  },
};
