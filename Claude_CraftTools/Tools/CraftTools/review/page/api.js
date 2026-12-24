// サーバー(serve.py)への問い合わせ。

/** 答えを {isOk, status, body} で返す。つながらない・答えが壊れているときだけ例外になる。 */
export async function Request(a_url, a_options) {
  const response = await fetch(a_url, a_options);
  return { isOk: response.ok, status: response.status, body: await response.json() };
}

/** 版まで入れる。同じ URL の中身が変わらないので、ブラウザが覚えておける。 */
export const ItemUrl = (a_path, a_item) => `${a_path}?key=${encodeURIComponent(a_item.key)}&v=${a_item.version}`;

export async function LoadPicture(a_item) {
  const picture = new Image();
  picture.src = ItemUrl("/media", a_item);
  await picture.decode();
  return picture;
}
