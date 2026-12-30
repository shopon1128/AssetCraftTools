using System;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.Controls;

/// <summary>
/// キャラクターのまわりを回って眺めるカメラ。左ドラッグで見る向き、右ドラッグでキャラクターの向き、ホイールで近さを変える
/// </summary>
public class OrbitCamera : MonoBehaviour
{
    /// <summary>見る所</summary>
    [Serializable]
    public class Focus
    {
        [Tooltip("画面に出す名前")] public string label;
        [Tooltip("足元からの高さ(メートル)")] public float height;
        [Tooltip("そこまでの距離(メートル)")] public float distance;
    }

    private struct View
    {
        public float Yaw;      // 正面からの回り込み(度)
        public float Pitch;    // 見下ろす角度(度)
        public float Height;
        public float Distance;

        public static View Between(View a_from, View a_to, float a_share) => new()
        {
            Yaw = Mathf.Lerp(a_from.Yaw, a_to.Yaw, a_share), Pitch = Mathf.Lerp(a_from.Pitch, a_to.Pitch, a_share),
            Height = Mathf.Lerp(a_from.Height, a_to.Height, a_share), Distance = Mathf.Lerp(a_from.Distance, a_to.Distance, a_share),
        };
    }

    private const float MAX_PITCH = 70f;    // 見下ろす角度の上限
    private const float NEAREST = 0.6f;     // ホイールで近づける・離れる限り(見る所の距離に対する割合)
    private const float FARTHEST = 1.8f;
    private const float ZOOM_STEP = 0.1f;   // ホイール1目盛りで変わる割合

    [Header("見る相手")]
    [SerializeField, Tooltip("眺めるキャラクターの根元")]
    private Transform _target;
    [SerializeField, Tooltip("照らす光。向きは、正面から見るときの物を入れておく")]
    private Transform _light;

    [Header("見る所")]
    [SerializeField, Tooltip("見る所の一覧")]
    private Focus[] _focuses;
    [SerializeField, Tooltip("カメラの高さの下限(メートル)。これより低い所は、上から見下ろす")]
    private float LOWEST_EYE = 0.9f;

    [Header("操作")]
    [SerializeField, Tooltip("ドラッグ1画素で回る角度(度)")]
    private float TURN_PER_PIXEL = 0.25f;
    [SerializeField, Tooltip("動きが追いつくまでの時間(秒)")]
    private float SMOOTH_TIME = 0.12f;

    private View _goal;
    private View _now;
    private Focus _focus;
    private Quaternion _lightTurn;
    private bool _isLooking;
    private bool _isTurning;

    public Focus[] Focuses => _focuses;

    /// <summary>光を、見る向きと一緒に回すか。回さなければ、キャラクターの正面の側から照らし続ける</summary>
    public bool CarriesLight { get; set; } = true;

    /// <summary>見る所を a_index 番目に変える</summary>
    public void LookAt(int a_index)
    {
        _focus = _focuses[a_index];
        _goal.Height = _focus.height;
        _goal.Distance = _focus.distance;
    }

    private void Awake()
    {
        _lightTurn = _light.rotation;
        LookAt(0);
        _now = _goal;
    }

    private void LateUpdate()
    {
        if (Mouse.current != null) // つないでいない環境でも、眺めることはできる
        {
            Operate(Mouse.current);
        }
        _goal.Pitch = Mathf.Clamp(_goal.Pitch, LowestPitch(_goal), MAX_PITCH);
        _now = View.Between(_now, _goal, 1f - Mathf.Exp(-Time.deltaTime / SMOOTH_TIME));

        // 高さ・距離・角度は別々に追いつくので、途中でも下限を守る
        Quaternion turn = Quaternion.Euler(Mathf.Max(_now.Pitch, LowestPitch(_now)), _now.Yaw + 180f, 0f);
        transform.SetPositionAndRotation(_target.position + Vector3.up * _now.Height - turn * Vector3.forward * _now.Distance, turn);
        _light.rotation = Quaternion.Euler(0f, CarriesLight ? _now.Yaw : 0f, 0f) * _lightTurn;
    }

    private void Operate(Mouse a_mouse)
    {
        bool isOnPanel = EventSystem.current.IsPointerOverGameObject();
        _isLooking = IsDragging(a_mouse.leftButton, _isLooking, isOnPanel);
        _isTurning = IsDragging(a_mouse.rightButton, _isTurning, isOnPanel);
        Vector2 move = a_mouse.delta.ReadValue() * TURN_PER_PIXEL;
        if (_isLooking)
        {
            _goal.Yaw += move.x;
            _goal.Pitch -= move.y;
        }
        if (_isTurning)
        {
            _target.Rotate(0f, -move.x, 0f);
        }
        if (!isOnPanel)
        {
            float notch = Mathf.Clamp(a_mouse.scroll.ReadValue().y, -1f, 1f);
            _goal.Distance = Mathf.Clamp(_goal.Distance * (1f - notch * ZOOM_STEP), _focus.distance * NEAREST, _focus.distance * FARTHEST);
        }
    }

    /// <summary>画面の部品の上で押し始めたドラッグは、眺める操作にしない</summary>
    private static bool IsDragging(ButtonControl a_button, bool a_wasDragging, bool a_isOnPanel)
    {
        return a_button.isPressed && (a_wasDragging || (a_button.wasPressedThisFrame && !a_isOnPanel));
    }

    /// <summary>カメラが LOWEST_EYE より下がらない、見下ろす角度の下限</summary>
    private float LowestPitch(View a_view)
    {
        return Mathf.Asin(Mathf.Clamp((LOWEST_EYE - a_view.Height) / a_view.Distance, -1f, 1f)) * Mathf.Rad2Deg;
    }
}
