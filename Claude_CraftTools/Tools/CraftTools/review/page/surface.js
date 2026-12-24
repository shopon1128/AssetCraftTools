// 赤ペンで描く面(絵と、動きの1コマで共有する)。線は元画像(動きなら1コマ)の画素の座標で持つ。
// 線の一覧はここだけが持つ。保存は、変わるたびに呼ぶ OnChange の先(page.js)が受け持つ。

import { Find } from "/dom.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const PEN_SCREEN_WIDTH = 4;       // 画面上での赤ペンの太さ(px)。拡大率によらず同じ描き心地にする
const MIN_POINT_DISTANCE = 1.5;   // これより近い点は間引く(画面上の px)
const ZOOM_STEP = 1.5;
const MIN_ZOOM = 0.05;
const MAX_ZOOM = 32;

const _ui = Object.fromEntries(
  ["stage", "sheet", "ink", "undo", "clear", "zoomOut", "zoomIn", "zoomFit", "zoomValue"].map((a_id) => [a_id, Find(a_id)]));

let _handlers = null;        // {OnBegin, OnChange, OnReveal}
let _pen = null;
let _strokes = [];
let _history = [];           // 1つ戻す用。変更前の線の一覧と、変えたコマを積む
let _cell = { row: 0, frame: 0 };  // 今見せているコマ(絵はいつも 0, 0)
let _isInkShown = true;
let _drawing = null;
let _natural = [1, 1];       // 元画像(1コマ)の大きさ
let _look = null;            // 種類ごとの見せ方 {Fit, pixelatedFrom}
let _zoom = 1;
let _isFit = true;

export function InitSurface(a_handlers) {
  _handlers = a_handlers;
  _ui.sheet.addEventListener("pointerdown", BeginStroke);
  _ui.sheet.addEventListener("pointermove", ExtendStroke);
  _ui.sheet.addEventListener("pointerup", EndStroke);
  _ui.sheet.addEventListener("pointercancel", EndStroke);
  _ui.undo.addEventListener("click", Undo);
  _ui.clear.addEventListener("click", () => ChangeStrokes(_strokes.filter((a_stroke) => !IsHere(a_stroke))));
  _ui.zoomIn.addEventListener("click", () => StepZoom(ZOOM_STEP));
  _ui.zoomOut.addEventListener("click", () => StepZoom(1 / ZOOM_STEP));
  _ui.zoomFit.addEventListener("click", FitZoom);
  window.addEventListener("resize", () => { if (_isFit && _look) FitZoom(); });
}

export function SetPen(a_pen) {
  _pen = a_pen;
}

/** 描く面を用意する。a_look: {Fit: 全体が収まる倍率 → 使う倍率, pixelatedFrom: 補間せずに見せる倍率}。 */
export function ShowSurface(a_size, a_look, a_isSame) {
  _natural = a_size;
  _look = a_look;
  _ui.ink.setAttribute("viewBox", `0 0 ${a_size[0]} ${a_size[1]}`);
  if (!a_isSame) _isFit = true; // 同じものの作り直しなら、見ていた倍率と場所のまま見比べられる
  if (_isFit) FitZoom(); else ApplyZoom(_zoom);
}

// ---- 線 ----
export const GetStrokes = () => _strokes;
export const IsDrawing = () => _drawing !== null;
const IsHere = (a_stroke) => a_stroke.row === _cell.row && a_stroke.frame === _cell.frame;

export function SetStrokes(a_strokes) {
  _strokes = a_strokes;
  _history = [];
  DrawInk();
}

/** 見せるコマを変える。再生中は、一瞬だけ映る線が動きを見る邪魔になるので隠す。 */
export function SetCell(a_row, a_frame, a_isInkShown) {
  _cell = { row: a_row, frame: a_frame };
  _isInkShown = a_isInkShown;
  DrawInk();
}

function StrokePaths(a_stroke) {
  const points = a_stroke.points.map((a_point) => a_point.join(" "));
  // 1点だけの線は長さ 0 の線にすると、丸い端だけが描かれて点になる
  const data = `M${points[0]}` + (points.length > 1 ? points.slice(1) : points).map((a_text) => `L${a_text}`).join("");
  return [[_pen.halo, _pen.haloRatio], [_pen.color, 1]].map(([a_color, a_ratio]) => {
    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", data);
    path.setAttribute("stroke", a_color);
    path.setAttribute("stroke-width", a_stroke.width * a_ratio);
    return path;
  });
}

function DrawInk() {
  const here = _isInkShown ? _strokes.filter(IsHere) : [];
  const paths = (_drawing ? [...here, _drawing] : here).map(StrokePaths);
  // 縁取りを全部先に置く(後の線の白が、前の線の赤を切らないように。marks.py と同じ順)
  _ui.ink.replaceChildren(...paths.map((a_pair) => a_pair[0]), ...paths.map((a_pair) => a_pair[1]));
  _ui.undo.disabled = _history.length === 0;
  _ui.clear.disabled = here.length === 0;
}

function ChangeStrokes(a_strokes) {
  _history.push({ strokes: _strokes, cell: _cell });
  _strokes = a_strokes;
  DrawInk();
  _handlers.OnChange();
}

export function Undo() {
  if (_history.length === 0) return;
  const before = _history.pop();
  _strokes = before.strokes;
  // 別のコマの線が見えない所で消えないよう、変えたコマへ戻ってから見せる
  _handlers.OnReveal(before.cell.row, before.cell.frame);
  DrawInk();
  _handlers.OnChange();
}

function PointAt(a_event) {
  const box = _ui.sheet.getBoundingClientRect();
  // 小さいコマを大きく拡大して描くので、画素の 1/100 まで残す(粗く丸めると線が階段になる)
  const Clamp = (a_value, a_max) => Math.round(Math.min(a_max, Math.max(0, a_value)) * 100) / 100;
  return [Clamp((a_event.clientX - box.left) / _zoom, _natural[0]), Clamp((a_event.clientY - box.top) / _zoom, _natural[1])];
}

function BeginStroke(a_event) {
  if (a_event.button !== 0 || !_look || !_pen) return;
  a_event.preventDefault();
  _handlers.OnBegin(); // 再生中ならここで止まり、_cell が描くコマに決まる
  _ui.sheet.setPointerCapture(a_event.pointerId);
  _drawing = { width: Math.round((PEN_SCREEN_WIDTH / _zoom) * 100) / 100, points: [PointAt(a_event)], ..._cell };
  DrawInk();
}

function ExtendStroke(a_event) {
  if (!_drawing) return;
  const point = PointAt(a_event);
  const last = _drawing.points[_drawing.points.length - 1];
  if (Math.hypot(point[0] - last[0], point[1] - last[1]) * _zoom < MIN_POINT_DISTANCE) return;
  _drawing.points.push(point);
  DrawInk();
}

export function EndStroke() {
  if (!_drawing) return;
  const stroke = _drawing;
  _drawing = null;
  ChangeStrokes([..._strokes, stroke]);
}

// ---- 拡大 ----
function FitZoom() {
  _isFit = true;
  const style = getComputedStyle(_ui.stage);
  const width = _ui.stage.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
  const height = _ui.stage.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
  ApplyZoom(_look.Fit(Math.min(width / _natural[0], height / _natural[1])));
}

function ApplyZoom(a_zoom) {
  const stage = _ui.stage;
  // 見ている中心を保つ
  const centerX = (stage.scrollLeft + stage.clientWidth / 2) / Math.max(1, stage.scrollWidth);
  const centerY = (stage.scrollTop + stage.clientHeight / 2) / Math.max(1, stage.scrollHeight);
  _zoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, a_zoom));
  _ui.sheet.style.width = `${_natural[0] * _zoom}px`;
  _ui.sheet.style.height = `${_natural[1] * _zoom}px`;
  _ui.sheet.classList.toggle("enlarged", _zoom >= _look.pixelatedFrom);
  _ui.zoomValue.textContent = `${Math.round(_zoom * 100)}%`;
  stage.scrollLeft = centerX * stage.scrollWidth - stage.clientWidth / 2;
  stage.scrollTop = centerY * stage.scrollHeight - stage.clientHeight / 2;
}

function StepZoom(a_factor) {
  _isFit = false;
  ApplyZoom(_zoom * a_factor);
}
