// 確かめる画面の全体の流れ: 一覧・開く・保存。種類ごとの見せ方は VIEWS の先、赤ペンは surface.js が受け持つ。
// 命名は CLAUDE.md の共通の規則(引数 a_・状態 _・関数 PascalCase)に合わせる。

import { ItemUrl, Request } from "/api.js";
import { DrawChoices, Find, MarkChoice } from "/dom.js";
import { imageView } from "/image.js";
import { motionView } from "/motion.js";
import { soundView } from "/sound.js";
import { EndStroke, GetStrokes, InitSurface, IsDrawing, SetPen, SetStrokes, Undo } from "/surface.js";

const POLL_MS = 3000;             // 作り直しに気づくための間隔
const RETRY_MS = 2000;
const COMMENT_DELAY_MS = 500;     // 打ち終わるのを待ってから保存する
const TYPING_GRACE_MS = 5000;     // 最後に打ってからこの間は、作り直されても欄を差し替えない
const MISSING_GRACE_MS = 10000;   // 開いているものが一覧から消えても、書き出している途中かもしれないので、この間は待つ
const SERVER_ERROR = 500;        // これ以上は受け取る側の都合の失敗。内容は正しいので、送り直せば保存できる
const STOPPED_TEXT = "この画面を動かしているプログラムが止まっています。ページは閉じずに、Claude から受け取ったコマンドで開き直してください。続きから使えます。";

/** 種類(gallery.py の kind)ごとの見せ方。どれも次をそろえる:
 *   texts                         タブ・欄・ボタンの文
 *   Load(item, isPicked)          中身を読み込む(Promise)
 *   Show(item, media, strokes, isSame)  見せる。isSame は、同じものの作り直し(見ていた所を保つ)
 *   Pick()                        人が一覧で選んだとき / Leave() ほかの種類へ移るとき
 *   Pause() Toggle() Step(±1)     描き始めたとき・スペースキー・← →
 *   Reveal(row, frame)            取り消した線のあるコマを見せる
 *   SetNote(strokes, comment)     赤入れが変わったとき(印を付け直す)
 *   PositionText()                今の位置を表す、コメントに書く文字 */
const VIEWS = { image: imageView, motion: motionView, sound: soundView };

const _ui = Object.fromEntries(
  ["tabs", "list", "title", "clear", "empty", "commentLabel", "comment", "position", "status", "problem", "older", "help"]
    .map((a_id) => [a_id, Find(a_id)]));

let _kinds = [];             // 中身のある種類 {kind, updated, groups}
let _kind = "";              // 選んでいるタブ
let _listSignature = "";
let _isReady = false;        // 最初の一覧が届いたか
let _isPressingList = false; // 押してから離すまでの間に一覧を描き直すと、押したボタンが消えてクリックが無くなる
let _current = null;         // 開いているもの {key, version, kind, name, ...}
const _lastKeys = {};        // 種類ごとに、最後に開いたもの(タブを行き来しても続きから見られるように)
let _openRequest = 0;        // 続けて切り替えたとき、遅れて届いた前の答えを捨てるため
let _isOpening = false;      // 読み込んでいる間は、一覧の更新で別のものを開かない(選んだものが後から上書きされる)
let _missingSince = 0;       // 開いているものが一覧から消えた時刻
let _savedAt = "";
let _revision = "";          // 赤入れの中身の印。一覧の印と違えば、ほかで変わった(Claude が対応済みにした、など)
let _typedAt = 0;
let _commentTimer = 0;

const CurrentView = () => VIEWS[_current.kind];
const ItemsOf = (a_kind) => _kinds.find((a_entry) => a_entry.kind === a_kind)?.groups.flatMap((a_group) => a_group.items) ?? [];

function ShowProblem(a_text) {
  _ui.problem.textContent = a_text;
  _ui.problem.hidden = !a_text;
}

// ---- 保存 ----
// 別のものへ移っても前の保存が消えないよう、1つごとに最後の内容を待ち行列に置く
const _unsaved = new Map();
let _isSaving = false;
let _saveCount = 0;          // 問い合わせの間に保存が挟まったかを見分ける(挟まったら、届いた答えはもう古い)
let _lostMessage = "";       // 保存できなかったことの知らせ。次に保存できるまで消さない

const NoteId = (a_item) => `${a_item.key}\n${a_item.version}`;

function QueueSave() {
  clearTimeout(_commentTimer);
  _commentTimer = 0;
  if (!_current) return;
  _saveCount += 1;
  const { key, version, kind, motion } = _current;
  _unsaved.set(NoteId(_current), { key, version, kind, motion, strokes: GetStrokes(), comment: _ui.comment.value });
  FlushSaves();
}

/** 描きかけの線と打ちかけの文字を、今開いているもののものとして確定させる(別のものに替える前に必ず呼ぶ)。 */
function SettleDrafts() {
  if (IsDrawing()) EndStroke();
  if (_commentTimer) QueueSave();
}

/** 手を動かしている途中か。この間に差し替えると、コメントが前の版と新しい版に分かれてしまう。 */
const IsEditing = () => IsDrawing() || Date.now() - _typedAt < TYPING_GRACE_MS || (_current !== null && _unsaved.has(NoteId(_current)));

async function FlushSaves() {
  if (_isSaving) return;
  _isSaving = true;
  ShowStatus("保存しています…");
  while (_unsaved.size > 0) {
    const [id, note] = _unsaved.entries().next().value;
    let answer = null;
    try {
      answer = await Request("/api/note", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(note) });
    } catch {
      ShowProblem(STOPPED_TEXT);
    }
    if (!answer || answer.status >= SERVER_ERROR) {
      ShowStatus(answer ? `まだ保存できていません: ${answer.body.error}` : "まだ保存できていません。", true);
      await new Promise((a_resolve) => setTimeout(a_resolve, RETRY_MS));
      continue;
    }
    // 送っている間に描き足していたら、その新しい内容を次の周で送る
    if (_unsaved.get(id) === note) _unsaved.delete(id);
    if (!answer.isOk) {
      _lostMessage = `「${note.key}」の赤入れを保存できませんでした: ${answer.body.error}`;
      continue;
    }
    _lostMessage = "";
    if (_current && NoteId(_current) === id) {
      _savedAt = answer.body.savedAt;
      _revision = answer.body.revision;
    }
  }
  _isSaving = false;
  ShowSaved();
  RefreshList();
}

function ShowStatus(a_text, a_isFailure = false) {
  _ui.status.textContent = a_text;
  _ui.status.classList.toggle("failed", a_isFailure);
}

function ShowSaved() {
  if (_lostMessage) ShowStatus(_lostMessage, true);
  else ShowStatus(_savedAt ? `保存しました(${_savedAt.slice(11, 16)})` : "");
}

// ---- 一覧 ----
async function RefreshList() {
  const saveCount = _saveCount;
  let answer;
  try {
    answer = await Request("/api/items");
  } catch {
    ShowProblem(STOPPED_TEXT);
    return;
  }
  if (!answer.isOk) {
    ShowProblem(`一覧を読めませんでした: ${answer.body.error}`);
    return;
  }
  const data = answer.body;
  if (IsWaitingForCurrent(data.kinds)) return;
  ShowProblem(data.problems.join("\n"));
  if (saveCount !== _saveCount || _isPressingList) return;
  if (!_isReady) {
    _isReady = true;
    SetPen(data.pen);
    document.documentElement.style.setProperty("--pen", data.pen.color);
    document.documentElement.style.setProperty("--backdrop", data.pen.frameBackground);
    document.title = `赤入れ — ${data.project}`;
  }
  _kinds = data.kinds.filter((a_entry) => a_entry.groups.length > 0);
  _ui.empty.hidden = _kinds.length > 0;
  document.body.classList.toggle("vacant", _kinds.length === 0);
  if (_kinds.length === 0) {
    _ui.empty.textContent = `${data.folder} にも ${data.soundFolder} にも、見るものがまだありません。Claude に素材を作ってもらうと、ここに並びます。`;
    return;
  }
  if (ItemsOf(_kind).length === 0) {
    // 作ったばかりのものを見に来るので、いちばん新しい種類から見せる
    _kind = _kinds.reduce((a_newest, a_entry) => (a_entry.updated > a_newest.updated ? a_entry : a_newest)).kind;
  }
  DrawNavigation();
  FollowCurrent();
}

/** 開いているものが、書き出しの途中で一時的に消えているか。すぐ先頭のものへ移ると、見ていた人が別の素材へ飛ばされる。 */
function IsWaitingForCurrent(a_kinds) {
  // 種類まで見る。動きの一覧から外れたシートは、同じ名前のまま絵の一覧に出てくる
  const isCurrent = (a_item) => a_item.key === _current.key && a_item.kind === _current.kind;
  if (!_current || a_kinds.some((a_entry) => a_entry.groups.some((a_group) => a_group.items.some(isCurrent)))) {
    _missingSince = 0;
    return false;
  }
  _missingSince ||= Date.now();
  return Date.now() - _missingSince < MISSING_GRACE_MS;
}

/** タブと一覧を描く。中身が前と同じなら触らない(3秒ごとに呼ばれるので、描き直すとフォーカスが外れ続ける)。 */
function DrawNavigation() {
  const signature = JSON.stringify([_kind, _kinds]);
  if (signature === _listSignature) return;
  _listSignature = signature;
  DrawChoices(_ui.tabs, _kinds.map((a_entry) => ({ value: a_entry.kind, label: `${VIEWS[a_entry.kind].texts.tab} ${ItemsOf(a_entry.kind).length}` })), PickKind);
  _ui.tabs.hidden = _kinds.length === 1;
  MarkChoice(_ui.tabs, _kind);
  const groups = _kinds.find((a_entry) => a_entry.kind === _kind).groups;
  _ui.list.replaceChildren(...groups.map((a_group) => {
    const section = document.createElement("section");
    const heading = document.createElement("h2");
    heading.append(...Breakable(a_group.name || VIEWS[_kind].texts.tab));
    section.append(heading, ...a_group.items.map(MakeListItem));
    return section;
  }));
  MarkCurrentItem();
}

/** 長い名前を、_ と / の後か大文字の前で折り返せるようにする(単語の途中で切れると読みにくい)。 */
const Breakable = (a_name) => a_name.split(/(?<=[_/])|(?<=[a-z])(?=[A-Z])/).flatMap((a_part) => [a_part, document.createElement("wbr")]);

function MakeListItem(a_item) {
  const button = document.createElement("button");
  button.type = "button";
  button.dataset.key = a_item.key;
  const label = document.createElement("span");
  label.append(...Breakable(a_item.name));
  if (a_item.revision || a_item.olderNotes > 0) {
    const mark = document.createElement("span");
    mark.className = "marked";
    mark.textContent = a_item.revision ? "赤入れあり" : "作り直す前の赤入れ";
    label.append(mark);
  }
  button.append(a_item.sound ? MakeLength(a_item.sound) : MakeThumbnail(a_item), label);
  button.addEventListener("click", () => OpenItem(a_item, BY_PICK));
  return button;
}

function MakeThumbnail(a_item) {
  const thumbnail = document.createElement("img");
  thumbnail.loading = "lazy";
  thumbnail.alt = "";
  thumbnail.src = ItemUrl("/thumbnail", a_item);
  return thumbnail;
}

function MakeLength(a_sound) {
  const length = document.createElement("span");
  length.className = "length";
  length.textContent = `${a_sound.seconds.toFixed(1)}秒`;
  return length;
}

function MarkCurrentItem() {
  for (const button of _ui.list.querySelectorAll("button")) {
    button.setAttribute("aria-current", String(button.dataset.key === _current?.key));
  }
}

function PickKind(a_kind) {
  if (a_kind === _kind) return;
  _kind = a_kind;
  DrawNavigation();
  const items = ItemsOf(a_kind);
  OpenItem(items.find((a_item) => a_item.key === _lastKeys[a_kind]) ?? items[0], BY_TAB);
}

/** 一覧が新しくなった後、開いているものを今の状態に合わせる。 */
function FollowCurrent() {
  if (_isOpening || IsEditing()) return;
  const items = ItemsOf(_kind);
  const latest = items.find((a_item) => a_item.key === _current?.key);
  if (!latest) {
    OpenItem(items[0], BY_REFRESH);
  } else if (latest.version !== _current.version || latest.revision !== _revision) {
    // 作り直された、または Claude が対応済みにした
    OpenItem(latest, BY_REFRESH);
  } else {
    _ui.older.hidden = latest.olderNotes === 0;
  }
}

// ---- 開く ----
async function LoadNote(a_item) {
  const answer = await Request(ItemUrl("/api/note", a_item));
  if (!answer.isOk) throw new Error(answer.body.error);
  return answer.body;
}

// 開くきっかけ。人が一覧で選んだときだけ、音をすぐ鳴らす。
// 一覧の更新(作り直し・対応済み)に合わせた差し替えは、人が手を動かし始めたらやめる
const BY_PICK = "pick";
const BY_TAB = "tab";
const BY_REFRESH = "refresh";

async function OpenItem(a_item, a_reason) {
  SettleDrafts();
  const isPicked = a_reason === BY_PICK;
  const request = ++_openRequest;
  const saveCount = _saveCount;
  const isShown = _current !== null && NoteId(_current) === NoteId(a_item); // 中身は同じで、赤入れだけを読み直す
  const view = VIEWS[a_item.kind];
  let media, note;
  _isOpening = true;
  try {
    [media, note] = await Promise.all([
      isShown ? null : view.Load(a_item, isPicked),
      _unsaved.get(NoteId(a_item)) ?? LoadNote(a_item),
    ]);
  } catch (error) {
    if (request === _openRequest) ShowStatus(`「${a_item.name}」を開けませんでした。作り直している途中かもしれないので、少し待ってからもう一度選んでください。(${error.message})`, true);
    return;
  } finally {
    if (request === _openRequest) _isOpening = false;
  }
  if (request !== _openRequest) return;
  // 読み込む間に描き・打ち始めた。手が止まった後の一覧の更新で、もう一度ここへ来る
  if (a_reason === BY_REFRESH && IsEditing()) return;
  SettleDrafts();
  // 読み込む間に同じものへ描き足していたら、届いた内容のほうが古い
  const isNoteStale = isShown && saveCount !== _saveCount;
  if (!isNoteStale) ShowNote(a_item, media, note);
  if (isPicked) view.Pick();
}

function ShowNote(a_item, a_media, a_note) {
  const view = VIEWS[a_item.kind];
  const isSame = _current?.key === a_item.key;
  if (_current && _current.kind !== a_item.kind) CurrentView().Leave();
  _current = a_item;
  _lastKeys[a_item.kind] = a_item.key;
  _savedAt = a_note.savedAt ?? ""; // 保存待ちの内容から開いたときは、保存が済んだ時点で入る
  _revision = a_note.revision ?? a_item.revision;
  _ui.title.replaceChildren(...Breakable([a_item.group, a_item.name].filter(Boolean).join("/")));
  _ui.title.title = a_item.key;
  _ui.comment.value = a_note.comment;
  _ui.older.hidden = a_item.olderNotes === 0;
  ShowTexts(view.texts);
  document.body.dataset.kind = a_item.kind; // 面の大きさを測る(view.Show)前に、出す部品を決める
  SetStrokes(a_note.strokes);
  if (a_media) view.Show(a_item, a_media, a_note.strokes, isSame);
  view.SetNote(a_note.strokes, a_note.comment);
  if (!_isSaving) ShowSaved();
  MarkCurrentItem();
}

function ShowTexts(a_texts) {
  _ui.commentLabel.textContent = a_texts.comment;
  _ui.clear.textContent = a_texts.clear;
  _ui.help.textContent = a_texts.help;
  _ui.position.textContent = a_texts.mark;
}

// ---- 操作 ----
function OpenNeighbor(a_step) {
  const items = ItemsOf(_kind);
  const next = items[items.findIndex((a_item) => a_item.key === _current?.key) + a_step];
  if (!next) return;
  OpenItem(next, BY_PICK);
  [..._ui.list.querySelectorAll("button")].find((a_button) => a_button.dataset.key === next.key)?.scrollIntoView({ block: "nearest" });
}

function OnNoteChanged() {
  CurrentView().SetNote(GetStrokes(), _ui.comment.value);
}

function WritePosition() {
  const text = _ui.comment.value;
  _ui.comment.value = `${text}${text && !text.endsWith("\n") ? "\n" : ""}${CurrentView().PositionText()} `;
  _typedAt = Date.now();
  _ui.comment.focus();
  _ui.comment.setSelectionRange(_ui.comment.value.length, _ui.comment.value.length);
  OnNoteChanged();
  QueueSave();
}

const KEY_ACTIONS = {
  " ": () => CurrentView().Toggle(),
  ArrowLeft: () => CurrentView().Step(-1),
  ArrowRight: () => CurrentView().Step(1),
  ArrowUp: () => OpenNeighbor(-1),
  ArrowDown: () => OpenNeighbor(1),
};

function OnKeyDown(a_event) {
  // 文字の取り消しとカーソル移動は、ブラウザに任せる
  if (a_event.target === _ui.comment || !_current) return;
  const isCommand = a_event.metaKey || a_event.ctrlKey;
  if (isCommand && !a_event.shiftKey && a_event.key === "z") {
    a_event.preventDefault();
    Undo();
    return;
  }
  // ボタンの上のスペースキーは、そのボタンを押す操作(一覧だけは、選んだ直後にスペースキーで止められるほうが使いやすい)
  const isOnButton = a_event.key === " " && a_event.target.closest("button") && !_ui.list.contains(a_event.target);
  if (isCommand || isOnButton || !(a_event.key in KEY_ACTIONS)) return;
  a_event.preventDefault();
  KEY_ACTIONS[a_event.key]();
}

InitSurface({
  OnBegin() {
    _ui.comment.blur(); // 描いた直後の ⌘Z が、コメント欄ではなく線に効くように
    CurrentView().Pause();
  },
  OnChange() {
    OnNoteChanged();
    QueueSave();
  },
  OnReveal: (a_row, a_frame) => CurrentView().Reveal(a_row, a_frame),
});
_ui.position.addEventListener("click", WritePosition);
_ui.comment.addEventListener("input", () => {
  _typedAt = Date.now();
  OnNoteChanged();
  clearTimeout(_commentTimer);
  _commentTimer = setTimeout(QueueSave, COMMENT_DELAY_MS);
});
_ui.comment.addEventListener("blur", () => { if (_commentTimer) QueueSave(); });
document.addEventListener("keydown", OnKeyDown);
_ui.list.addEventListener("pointerdown", () => { _isPressingList = true; });
for (const type of ["pointerup", "pointercancel"]) window.addEventListener(type, () => { _isPressingList = false; });
window.addEventListener("focus", RefreshList);
window.addEventListener("beforeunload", (a_event) => {
  if (_commentTimer) QueueSave();
  if (_unsaved.size > 0) a_event.preventDefault(); // 保存前に閉じようとしたら、ブラウザに確かめてもらう
});
setInterval(() => { if (!document.hidden) RefreshList(); }, POLL_MS);
RefreshList();
