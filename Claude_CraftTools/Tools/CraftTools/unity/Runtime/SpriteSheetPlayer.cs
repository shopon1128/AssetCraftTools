using System;
using UnityEngine;

/// <summary>
/// シート1枚のコマを、fps に合わせて SpriteRenderer に送る。キャラ・弾・エフェクトで共通。
/// </summary>
[RequireComponent(typeof(SpriteRenderer))]
public class SpriteSheetPlayer : MonoBehaviour
{
    private SpriteRenderer _renderer;
    private SpriteSheetLibrary.Sheet _sheet;
    private int _row;
    private float _time;
    private bool _loop;

    public SpriteSheetLibrary.Sheet Current => _sheet;
    public bool IsFinished { get; private set; }

    /// <summary>ループしないシートを最後のコマまで見せ終わったとき</summary>
    public event Action OnFinished;

    private void Awake()
    {
        _renderer = GetComponent<SpriteRenderer>();
    }

    /// <summary>最初のコマから流す。a_loop を省くと、ループするかは sprites.json の値に従う</summary>
    public void Play(SpriteSheetLibrary.Sheet a_sheet, int a_row = 0, bool? a_loop = null)
    {
        if (a_sheet == null)
        {
            // SpriteSheetLibrary.Find の名前違いで来る。前の絵を流し続けると、間違いに気づけない
            Debug.LogError($"{name}: 流すシートが null(シートの名前と、SpriteSheetLibrary の中身を確かめる)", this);
            _sheet = null;
            _renderer.sprite = null;
            return;
        }
        _sheet = a_sheet;
        _row = a_row;
        _loop = a_loop ?? a_sheet.Loop;
        _time = 0f;
        IsFinished = false;
        Show();
    }

    /// <summary>進み具合はそのままで、向き(行)だけ変える。止まっている間や流し終わった後でも、すぐ絵に出る</summary>
    public void SetRow(int a_row)
    {
        if (_sheet == null || a_row == _row) return;

        _row = a_row;
        Show();
    }

    private void Update()
    {
        if (_sheet == null || IsFinished || !_sheet.IsAnimated) return;

        _time += Time.deltaTime;
        if (_loop)
        {
            // 1周の長さで折り返す。何時間も流し続けても、浮動小数の精度が落ちてコマ送りが乱れないように
            _time %= _sheet.Duration;
        }
        Show();

        if (!_loop && _time >= _sheet.Duration)
        {
            IsFinished = true;
            OnFinished?.Invoke();
        }
    }

    private void Show()
    {
        // 端数の誤差で最後のコマを1つ越えることがあるが、Get がコマの範囲に収める
        _renderer.sprite = _sheet.Get(_row, Mathf.FloorToInt(_time * _sheet.Fps));
    }
}
