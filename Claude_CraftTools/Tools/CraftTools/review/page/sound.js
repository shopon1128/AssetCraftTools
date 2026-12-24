// 音の聞かせ方。波形を出し、好きな所から聞ける。気になる位置は、コメントの中の [分:秒] で伝える。

import { ItemUrl } from "/api.js";
import { Find } from "/dom.js";

const STEP_SECONDS = 1;           // ← → で動く長さ
const BAR_WIDTH = 2;              // 波形の1本の幅(px)
const BAR_GAP = 1;
const HEAD_WIDTH = 2;             // 再生位置の線の太さ(px)
const POSITION_PATTERN = /\[(\d+):(\d{1,2}(?:\.\d+)?)\]/g;  // PositionText が書く形

const _ui = Object.fromEntries(
  ["wave", "soundPlay", "soundRestart", "soundLoop", "soundTime"].map((a_id) => [a_id, Find(a_id)]));
const _paper = _ui.wave.getContext("2d");
const _contexts = new Map(); // 音の周波数 → AudioContext

let _context = null;
let _buffer = null;
let _source = null;          // 鳴っている間だけある
let _isLoop = false;
let _offset = 0;             // 鳴らし始めた(止めた)位置(秒)
let _startedAt = 0;          // 鳴らし始めた時刻(AudioContext の時計)
let _peaks = [];             // 波形の1本ごとの、振れの大きさ(0〜1)
let _notedSeconds = [];      // コメントに書かれた位置

/** 音と同じ周波数で用意する。違う周波数だと読み込みで音が変換され、ループの継ぎ目に、元の音には無い雑音が入りうる。 */
function ContextFor(a_rate) {
  if (!_contexts.has(a_rate)) _contexts.set(a_rate, new AudioContext({ sampleRate: a_rate }));
  return _contexts.get(a_rate);
}

async function Load(a_item, a_isPicked) {
  const context = ContextFor(a_item.sound.rate);
  // ブラウザは、人の操作の中で始めた音しか鳴らさない。読み込みを待つと操作の外になるので、先に許可を取っておく
  if (a_isPicked) context.resume();
  const response = await fetch(ItemUrl("/media", a_item));
  if (!response.ok) throw new Error((await response.json()).error);
  return { context, buffer: await context.decodeAudioData(await response.arrayBuffer()) };
}

function Show(a_item, a_media, a_strokes, a_isSame) {
  const wasPlaying = _source !== null;
  const position = a_isSame ? Position() : 0;
  Stop();
  ({ context: _context, buffer: _buffer } = a_media);
  _offset = Math.min(position, _buffer.duration);
  if (!a_isSame) _isLoop = a_item.sound.loop;
  _ui.soundLoop.setAttribute("aria-pressed", String(_isLoop));
  MeasurePeaks();
  if (a_isSame && wasPlaying) Start(_offset);
  Draw();
}

function Leave() {
  Stop();
  _buffer = null;
}

// ---- 再生 ----
function Position() {
  if (!_source) return _offset;
  const position = _offset + (_context.currentTime - _startedAt);
  return _isLoop ? position % _buffer.duration : Math.min(position, _buffer.duration);
}

function Start(a_position) {
  EndSource();
  _context.resume();
  _source = new AudioBufferSourceNode(_context, { buffer: _buffer, loop: _isLoop });
  _source.connect(_context.destination);
  _source.onended = () => { Stop(); _offset = 0; Draw(); };
  _offset = a_position >= _buffer.duration ? 0 : a_position;
  _startedAt = _context.currentTime;
  _source.start(0, _offset);
  _ui.soundPlay.textContent = "止める";
  requestAnimationFrame(Tick);
}

function EndSource() {
  if (!_source) return;
  _offset = Position();
  _source.onended = null; // 自分で止めたときは、最初へ戻さない
  _source.stop();
  _source = null;
}

function Stop() {
  EndSource();
  _context?.suspend(); // 鳴らしていない間も動かしておくと、Mac が音の装置を使い続ける
  _ui.soundPlay.textContent = "再生";
}

function Toggle() {
  if (_source) Stop(); else Start(_offset);
  Draw();
}

function GoTo(a_position) {
  const position = Math.min(_buffer.duration, Math.max(0, a_position));
  if (_source) Start(position); else _offset = position;
  Draw();
}

function ToggleLoop() {
  // 鳴らし直さずに切り替える(聞いている途中で音が切れないように)。位置の数え方が変わるので、基準を今に取り直す
  const position = Position();
  _offset = position;
  if (_source) _startedAt = _context.currentTime;
  _isLoop = !_isLoop;
  if (_source) _source.loop = _isLoop;
  _ui.soundLoop.setAttribute("aria-pressed", String(_isLoop));
}

let _tickId = 0;

function Tick() {
  cancelAnimationFrame(_tickId);
  if (!_source) return;
  Draw();
  _tickId = requestAnimationFrame(Tick);
}

// ---- 波形 ----
function TimeText(a_seconds) {
  const tenths = Math.floor(a_seconds * 10);
  const minutes = Math.floor(tenths / 600);
  return `${minutes}:${String(Math.floor((tenths % 600) / 10)).padStart(2, "0")}.${tenths % 10}`;
}

function MeasurePeaks() {
  const count = Math.max(1, Math.floor(_ui.wave.clientWidth / (BAR_WIDTH + BAR_GAP)));
  const channels = Array.from({ length: _buffer.numberOfChannels }, (_, a_index) => _buffer.getChannelData(a_index));
  _peaks = Array.from({ length: count }, (_, a_index) => {
    const from = Math.floor(a_index * _buffer.length / count);
    const to = Math.max(from + 1, Math.floor((a_index + 1) * _buffer.length / count));
    let peak = 0;
    for (const channel of channels) {
      for (let i = from; i < to; i++) peak = Math.max(peak, Math.abs(channel[i] ?? 0));
    }
    return peak;
  });
}

function Draw() {
  if (!_buffer) return;
  const { clientWidth: width, clientHeight: height } = _ui.wave;
  const density = window.devicePixelRatio;
  if (_ui.wave.width !== Math.round(width * density) || _ui.wave.height !== Math.round(height * density)) {
    _ui.wave.width = Math.round(width * density);
    _ui.wave.height = Math.round(height * density);
  }
  _paper.setTransform(density, 0, 0, density, 0, 0);
  _paper.clearRect(0, 0, width, height);
  const style = getComputedStyle(_ui.wave);
  const position = Position();
  const headX = position / _buffer.duration * width;
  _peaks.forEach((a_peak, a_index) => {
    const x = a_index * (BAR_WIDTH + BAR_GAP);
    const bar = Math.max(1, a_peak * height);
    _paper.fillStyle = x < headX ? style.getPropertyValue("--ink") : style.getPropertyValue("--line");
    _paper.fillRect(x, (height - bar) / 2, BAR_WIDTH, bar);
  });
  _paper.fillStyle = style.getPropertyValue("--pen");
  for (const seconds of _notedSeconds) _paper.fillRect(seconds / _buffer.duration * width - HEAD_WIDTH / 2, 0, HEAD_WIDTH, height);
  _paper.fillStyle = style.getPropertyValue("--ink");
  _paper.fillRect(Math.min(headX, width - HEAD_WIDTH), 0, HEAD_WIDTH, height);
  _ui.soundTime.textContent = `${TimeText(position)} / ${TimeText(_buffer.duration)}`;
  _ui.wave.setAttribute("aria-valuemax", _buffer.duration.toFixed(1));
  _ui.wave.setAttribute("aria-valuenow", position.toFixed(1));
  _ui.wave.setAttribute("aria-valuetext", TimeText(position));
}

function SetNote(a_strokes, a_comment) {
  _notedSeconds = [...a_comment.matchAll(POSITION_PATTERN)]
    .map(([, a_minutes, a_seconds]) => Number(a_minutes) * 60 + Number(a_seconds))
    .filter((a_value) => a_value <= _buffer.duration);
  Draw();
}

_ui.wave.addEventListener("pointerdown", (a_event) => {
  const box = _ui.wave.getBoundingClientRect();
  GoTo((a_event.clientX - box.left) / box.width * _buffer.duration);
});
_ui.soundPlay.addEventListener("click", Toggle);
_ui.soundRestart.addEventListener("click", () => Start(0));
_ui.soundLoop.addEventListener("click", ToggleLoop);
window.addEventListener("resize", () => {
  if (!_buffer) return;
  MeasurePeaks();
  Draw();
});

export const soundView = {
  texts: {
    tab: "音", comment: "この音へのコメント", clear: "", mark: "今の位置をコメントに書く",
    help: "波形を押すと、そこから聞けます。気になる所で「今の位置をコメントに書く」を押すと、どこのことかが伝わります。スペースキーで再生と停止、← → で1秒ずつ動きます。",
  },
  Load,
  Show,
  Pick: () => Start(0),
  Leave,
  Pause() {},
  Toggle,
  Step: (a_direction) => GoTo(Position() + a_direction * STEP_SECONDS),
  Reveal() {},
  SetNote,
  PositionText: () => `[${TimeText(Position())}]`,
};
