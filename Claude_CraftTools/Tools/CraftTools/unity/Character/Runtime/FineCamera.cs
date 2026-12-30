using UnityEngine;
using UnityEngine.UI;

/// <summary>
/// このカメラの絵を、画面より細かく描いてから縮めて映す。
/// 全身を映すと、髪の線や布の重なりは1画素より細くなり、画面の細かさのまま描くと点線のように途切れる
/// </summary>
[RequireComponent(typeof(Camera))]
public class FineCamera : MonoBehaviour
{
    private const float FINENESS = 2f;              // 縦と横を、画面の何倍の細かさで描くか
    private const float MAX_PIXELS = 2880f * 1620f; // 描く画素の数の上限。フルHDの画面で1.5倍。これより細かくしても見た目はほとんど変わらず、顔に寄ったときに重くなる(SSAO が画素の数に比例して重い)
    private const int DEPTH_BITS = 24;

    [SerializeField, Tooltip("画面へ映すカメラ。細かく描いた絵は _board が見せるので、自分では何も描かない")]
    private Camera _screen;
    [SerializeField, Tooltip("縮めた絵を見せる、画面いっぱいの板")]
    private RawImage _board;

    private Camera _camera;
    private RenderTexture _picture;
    private Vector2Int _size; // 今の _picture の大きさを決めたときの、画面の大きさ

    private void Awake()
    {
        _camera = GetComponent<Camera>();
        _picture = new RenderTexture(1, 1, DEPTH_BITS); // 大きさは Update で決める
        _camera.targetTexture = _picture;
        _board.texture = _picture;
        _screen.enabled = _board.enabled = true;
    }

    private void Update()
    {
        Vector2Int size = new(_screen.pixelWidth, _screen.pixelHeight);
        if (size == _size) return;

        _size = size;
        float fineness = Mathf.Clamp(Mathf.Sqrt(MAX_PIXELS / (size.x * size.y)), 1f, FINENESS);
        _picture.Release(); // 使っているあいだは、大きさを変えられない
        _picture.width = Mathf.RoundToInt(size.x * fineness);
        _picture.height = Mathf.RoundToInt(size.y * fineness);
        _camera.aspect = (float)size.x / size.y; // カメラは、描く先を割り当てたときの縦横比(1:1)を使い続ける。決め直さないと、絵が横へ伸びる
    }

    private void OnDestroy()
    {
        Destroy(_picture);
    }
}
