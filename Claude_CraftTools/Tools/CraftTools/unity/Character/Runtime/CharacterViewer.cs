using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.UI;

/// <summary>
/// 確認用の画面。動き・見る所・光・風・表情を選んで、キャラクターを眺める。
/// シーンと画面の部品は、CharacterViewerBuilder(エディタ拡張)が組む
/// </summary>
public class CharacterViewer : MonoBehaviour
{
    /// <summary>選べる動き</summary>
    [Serializable]
    public class Motion
    {
        [Tooltip("AnimatorController の中の名前")] public string state;
        [Tooltip("画面に出す名前")] public string label;
        [Tooltip("前から受ける風(キャラクターから見た向き。m/s²)。その場で歩く動きは、根元が進まないので、ここで足す")] public Vector3 wind;
    }

    private const float BLEND_SECONDS = 0.35f; // 動きを切り替えるときに、混ぜる時間(秒)
    private const float GUST_DEPTH = 0.6f;     // 風が弱まるときに、減る割合
    private const float GUST_SPEED = 0.7f;     // 風の強さが変わる速さ
    private static readonly string[] LIGHTS = { "見る向きから", "正面に固定" };

    [Header("眺める相手")]
    [SerializeField] private Animator _animator;
    [SerializeField] private CharacterFace _face;
    [SerializeField] private SwayCloth _cloth;
    [SerializeField] private OrbitCamera _camera;

    [Header("画面の部品")]
    [SerializeField, Tooltip("項目のひな形。写して使う")]
    private Toggle _item;
    [SerializeField] private ToggleGroup _motionList;
    [SerializeField] private ToggleGroup _focusList;
    [SerializeField] private ToggleGroup _lightList;
    [SerializeField] private ToggleGroup _faceList;
    [SerializeField, Tooltip("風の強さ(0〜1)")]
    private Slider _wind;
    [SerializeField, Tooltip("表情の強さ(0〜1)")]
    private Slider _strength;

    [Header("動きと風")]
    [SerializeField, Tooltip("選べる動きの一覧")]
    private Motion[] _motions;
    [SerializeField, Tooltip("風の向き(世界の座標)と、つまみを端まで動かしたときの強さ(m/s²。重さは 9.7)")]
    private Vector3 FULL_WIND = new(-6f, 1f, -2f);

    private Motion _motion;
    private int _shown; // 今の表情の番号

    private void Start()
    {
        Fill(_motionList, _motions.Select(motion => motion.label), Play);
        Fill(_focusList, _camera.Focuses.Select(focus => focus.label), _camera.LookAt);
        Fill(_lightList, LIGHTS, index => _camera.CarriesLight = index == 0);
        Fill(_faceList, _face.Expressions.Select(expression => expression.label), ShowFace);
        _strength.onValueChanged.AddListener(_ => ShowFace(_shown));
    }

    private void Update()
    {
        float gust = Mathf.Lerp(1f - GUST_DEPTH, 1f, Mathf.PerlinNoise1D(Time.time * GUST_SPEED));
        _cloth.Wind = _cloth.transform.TransformDirection(_motion.wind) + FULL_WIND * (_wind.value * gust);
    }

    /// <summary>1つだけ選べる一覧を作り、最初の項目を選ぶ</summary>
    private void Fill(ToggleGroup a_list, IEnumerable<string> a_labels, Action<int> a_pick)
    {
        int count = 0;
        foreach (string label in a_labels)
        {
            int index = count++;
            Toggle item = Instantiate(_item, a_list.transform);
            item.gameObject.SetActive(true);
            item.GetComponentInChildren<Text>().text = label;
            item.group = a_list;
            item.SetIsOnWithoutNotify(index == 0);
            item.onValueChanged.AddListener(isOn =>
            {
                if (isOn) a_pick(index);
            });
        }
        a_pick(0);
    }

    private void Play(int a_index)
    {
        _motion = _motions[a_index];
        _animator.CrossFadeInFixedTime(_motion.state, BLEND_SECONDS);
    }

    private void ShowFace(int a_index)
    {
        _shown = a_index;
        _face.Show(_face.Expressions[a_index].name, _strength.value);
    }
}
