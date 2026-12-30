using System;
using System.Collections.Generic;
using UnityEngine;

/// <summary>表情1つ。目・眉・口の形(ブレンドシェイプ)を、どの強さで重ねるか</summary>
[Serializable]
public class FaceExpression
{
    [Tooltip("スクリプトから呼ぶ名前")] public string name;
    [Tooltip("画面に出す名前")] public string label;
    [Tooltip("頬の赤みを足す強さ")] public float blush;
    public FaceShape[] shapes;
}

[Serializable]
public class FaceShape
{
    public string name;
    [Range(0f, 1f)] public float strength;
}

/// <summary>まぶたを動かす形。shut は、目を閉じきる形</summary>
[Serializable]
public class FaceLid
{
    public string name;
    public bool shut;
}

/// <summary>
/// 顔の表情を付ける。表情は 0〜1 の強さで付けられ、なめらかに移り変わる。まばたきも行う
/// </summary>
public class CharacterFace : MonoBehaviour
{
    private const float WEIGHT_SCALE = 100f; // ブレンドシェイプの強さは、100 が全部
    private const float DEF_SECONDS = 0.25f; // 表情が移り変わる時間(秒)
    private static readonly int FLUSH = Shader.PropertyToID("_Flush");

    [Header("取り込みが割り当てる物")]
    [SerializeField, Tooltip("表情の形が入っているメッシュ")]
    private SkinnedMeshRenderer _renderer;
    [SerializeField, Tooltip("頬の赤みを足す材質の番号")]
    private int _skinSlot;
    [SerializeField, Tooltip("表情の一覧")]
    private FaceExpression[] _expressions;
    [SerializeField, Tooltip("まぶたを動かす形の一覧")]
    private FaceLid[] _lids;

    [Header("まばたき")]
    [SerializeField, Tooltip("まばたきに使う形")]
    private string BLINK_SHAPE = "Blink";
    [SerializeField, Tooltip("次のまばたきまでの時間(秒)。この2つのあいだで、毎回変わる")]
    private Vector2 BLINK_EVERY = new(2f, 6f);
    [SerializeField, Tooltip("目を閉じるまで・閉じたまま・開くまでの時間(秒)")]
    private Vector3 BLINK_TIMES = new(0.07f, 0.04f, 0.13f);

    private float[] _from;       // メッシュの形ごとの強さ。移り変わる前・後・今。最後の1つは、頬の赤み
    private float[] _to;
    private float[] _now;
    private bool[] _isLid;       // メッシュの形ごとに、まぶたを動かすか・目を閉じきるか
    private bool[] _isShut;
    private int _blink;          // まばたきに使う形の番号
    private float _elapsed;
    private float _duration;
    private float _blinkClock;   // 次のまばたきまでの残り(負なら、まばたきの途中)
    private Dictionary<string, int> _indexOf;
    private MaterialPropertyBlock _block;

    /// <summary>付けられる表情の一覧</summary>
    public IReadOnlyList<FaceExpression> Expressions => _expressions;

    /// <summary>表情と、それを付ける相手を割り当てる(取り込みのときに呼ぶ)</summary>
    public void Assign(SkinnedMeshRenderer a_renderer, int a_skinSlot, FaceExpression[] a_expressions, FaceLid[] a_lids)
    {
        _renderer = a_renderer;
        _skinSlot = a_skinSlot;
        _expressions = a_expressions;
        _lids = a_lids;
    }

    /// <summary>表情 a_name に変える。a_strength は強さ(0〜1。0 なら無表情)、a_seconds は移り変わる時間(秒)</summary>
    public void Show(string a_name, float a_strength = 1f, float a_seconds = DEF_SECONDS)
    {
        FaceExpression expression = Array.Find(_expressions, one => one.name == a_name);
        if (expression == null)
        {
            throw new ArgumentException($"表情 {a_name} が無い。あるのは {string.Join("・", Array.ConvertAll(_expressions, one => one.name))}");
        }
        Array.Copy(_now, _from, _now.Length);
        Array.Clear(_to, 0, _to.Length);
        foreach (FaceShape shape in expression.shapes)
        {
            _to[_indexOf[shape.name]] = shape.strength * a_strength;
        }
        _to[^1] = expression.blush * a_strength;
        _elapsed = 0f;
        _duration = a_seconds;
    }

    private void Awake()
    {
        Mesh mesh = _renderer.sharedMesh;
        int count = mesh.blendShapeCount;
        _isLid = new bool[count];
        _isShut = new bool[count];
        _from = new float[count + 1];
        _to = new float[count + 1];
        _now = new float[count + 1];
        _indexOf = new Dictionary<string, int>(count);
        _block = new MaterialPropertyBlock();
        for (int i = 0; i < count; i++)
        {
            string shape = mesh.GetBlendShapeName(i);
            FaceLid lid = Array.Find(_lids, one => one.name == shape);
            _indexOf[shape] = i;
            _isLid[i] = lid != null;
            _isShut[i] = lid is { shut: true };
        }
        _blink = _indexOf[BLINK_SHAPE];
        _blinkClock = NextBlink();
    }

    private void Update()
    {
        _elapsed += Time.deltaTime;
        float share = _duration > 0f ? Mathf.SmoothStep(0f, 1f, _elapsed / _duration) : 1f;
        for (int i = 0; i < _now.Length; i++)
        {
            _now[i] = Mathf.Lerp(_from[i], _to[i], share);
        }
        float shut = 0f;
        for (int i = 0; i < _isShut.Length; i++)
        {
            shut += _isShut[i] ? _now[i] : 0f;
        }

        // まぶたの形は、足し合わせると下がりすぎる。まばたきのあいだは、ほかの形をその分だけ弱めて、合わせて 1 までにする
        float blink = Blink() * (1f - Mathf.Clamp01(shut));
        for (int i = 0; i < _isLid.Length; i++)
        {
            float strength = _isLid[i] ? _now[i] * (1f - blink) : _now[i];
            _renderer.SetBlendShapeWeight(i, (i == _blink ? strength + blink : strength) * WEIGHT_SCALE);
        }

        _renderer.GetPropertyBlock(_block, _skinSlot);
        _block.SetFloat(FLUSH, _now[^1]);
        _renderer.SetPropertyBlock(_block, _skinSlot);
    }

    /// <summary>まばたきで、今どれだけ目を閉じているか(0〜1)</summary>
    private float Blink()
    {
        _blinkClock -= Time.deltaTime;
        if (_blinkClock > 0f) return 0f;

        float time = -_blinkClock;
        if (time < BLINK_TIMES.x) return time / BLINK_TIMES.x;
        time -= BLINK_TIMES.x + BLINK_TIMES.y;
        if (time < 0f) return 1f;
        if (time < BLINK_TIMES.z) return 1f - time / BLINK_TIMES.z;
        _blinkClock = NextBlink();
        return 0f;
    }

    private float NextBlink() => UnityEngine.Random.Range(BLINK_EVERY.x, BLINK_EVERY.y);
}
