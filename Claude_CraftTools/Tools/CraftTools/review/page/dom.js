// 画面の部品を探す・作る。

export const Find = (a_id) => document.getElementById(a_id);

/** どれか1つを選ぶボタンの並びを作る。a_choices は {value, label} の配列。 */
export function DrawChoices(a_holder, a_choices, a_onPick) {
  a_holder.replaceChildren(...a_choices.map((a_choice) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = a_choice.label;
    button.dataset.value = a_choice.value;
    button.addEventListener("click", () => a_onPick(a_choice.value));
    return button;
  }));
}

export function MarkChoice(a_holder, a_value) {
  for (const button of a_holder.children) button.setAttribute("aria-pressed", String(button.dataset.value === String(a_value)));
}
