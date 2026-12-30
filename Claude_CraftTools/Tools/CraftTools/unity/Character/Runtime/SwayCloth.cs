using System;
using System.Collections.Generic;
using Unity.Collections;
using Unity.Jobs;
using Unity.Mathematics;
using UnityEngine;

/// <summary>
/// 布と髪を揺らす。体の骨が動き終わった後に、揺れ物の骨を動かす(計算そのものは SwayJob)。
/// 計算は、キャラクターの根元から見た座標で行い、根元の動きは「置いていかれる力」と「前から受ける風」に直して足す。
/// 世界の座標で動きをおさめる力を掛けると、歩くだけで、強い向かい風を受けたのと同じになるため
/// </summary>
[DefaultExecutionOrder(200)] // 体の骨を動かす物(Animator・HalfTurnBones)の後
public class SwayCloth : MonoBehaviour
{
    private const float MAX_FRAME = 1f / 15f;   // 1コマで進める時間の上限(秒)。画面が一瞬止まった後に、計算の回数が膨らむのを防ぐ
    private const float REACH_TIME = 0.7f;      // 現れたとき、素立ちから今の姿勢へ移るまでと、そこで揺れがおさまるまでの時間(秒)。見せる前に計算だけ進める
    private const float CALM_TIME = 0.8f;
    private const int REACH_FRAMES = 42;        // 今の姿勢へ移るまでを、何コマに分けるか(1コマが 1/60 秒になる)
    private const float WARP_DISTANCE = 1f;     // 根元が1コマでこれより動いたら(メートル)、歩いたのではなく置き直したとみなす
    private const float ROOT_SMOOTH = 0.05f;    // 根元の速さをならす時間(秒)。コマの長さのばらつきが、布の震えになるのを防ぐ
    private const float MAX_RUSH = 30f;         // 根元の動きから布に掛ける力の上限(速さの変わり方 m/s²、回る速さ rad/s、回る速さの変わり方 rad/s²)
    private const float MAX_SPIN = 12f;
    private const float MAX_SPIN_RUSH = 80f;

    [Header("取り込みが割り当てる物")]
    [SerializeField, Tooltip("揺れ物の計算に使う値")]
    private SwayData _data;
    [SerializeField, Tooltip("体の骨(番号の順)")]
    private Transform[] _bodyBones;
    [SerializeField, Tooltip("揺れ物の骨(番号の順)")]
    private Transform[] _swayBones;

    [Header("風")]
    [SerializeField, Tooltip("まわりの風。布の速さが1秒あたりに増す量(m/s²。重さは 9.7)で、向きは世界の座標")]
    private Vector3 _wind;
    [SerializeField, Tooltip("動いたときに前から受ける風の強さ。進む速さ 1m/s あたり(歩きの確かめ用の絵と同じ揺れ方になる値が 3.8)")]
    private float WIND_PER_SPEED = 3.8f;
    [SerializeField, Tooltip("前から受ける風の上限(m/s²)")]
    private float WIND_LIMIT = 5f;
    [SerializeField, Tooltip("前から受ける風のうち、裾を持ち上げる向きの割合")]
    private float WIND_LIFT = 1f;

    [Header("勢い")]
    [SerializeField, Range(0f, 1f), Tooltip("急に動いたり回ったりしたときに、布が置いていかれる度合い")]
    private float INERTIA = 1f;

    private readonly List<IDisposable> _arrays = new();
    private SwayJob _job;
    private bool _isFresh; // まだ1度も形を整えていない
    private Vector3 _rootSpot;
    private Quaternion _rootTurn;
    private Vector3 _pace;
    private Vector3 _spin;

    /// <summary>まわりの風。布の速さが1秒あたりに増す量(m/s²)で、向きは世界の座標</summary>
    public Vector3 Wind
    {
        get => _wind;
        set => _wind = value;
    }

    /// <summary>骨と値を割り当てる(取り込みのときに呼ぶ)</summary>
    public void Assign(SwayData a_data, Transform[] a_bodyBones, Transform[] a_swayBones)
    {
        _data = a_data;
        _bodyBones = a_bodyBones;
        _swayBones = a_swayBones;
    }

    /// <summary>今の姿勢で、揺れがおさまった形にし直す(別の場所へ置き直した後や、姿勢を一瞬で変えた後に呼ぶ)</summary>
    public void Settle() => _isFresh = true;

    private void OnEnable()
    {
        SwayTable table = _data.Table;
        NativeArray<int> values = Own(_data.Load());
        NativeArray<T> Read<T>(CraftBlock a_block) where T : struct => values.GetSubArray(a_block.at, a_block.count).Reinterpret<T>(sizeof(int));
        NativeArray<float3> rest = Read<float3>(table.rest);
        int bodyCount = _bodyBones.Length;
        _job = new SwayJob
        {
            Rest = rest, Up = Read<int>(table.up), Before = Read<int>(table.before), After = Read<int>(table.after), Joint = Read<int>(table.joint),
            Level = Read<int>(table.level), Alone = Read<int>(table.alone), Along = Read<float3>(table.along), Across = Read<float3>(table.across),
            Length = Read<float>(table.length), Prop = Read<float3>(table.prop), Drag = Read<float>(table.drag), Stiff = Read<float>(table.stiff),
            Bones = Read<int4>(table.bones), Weights = Read<float4>(table.weights), Pairs = Read<int2>(table.pairs), Room = Read<float2>(table.room),
            Touch = Read<int2>(table.touch), Pull = Read<float2>(table.pull), Below = Read<int>(table.below), ContactFrom = Read<int>(table.contactFrom),
            ContactBlock = Read<int>(table.contactBlock), ContactNeed = Read<float>(table.contactNeed), ContactHub = Read<int>(table.contactHub),
            Ends = Read<float3x2>(table.ends), Radii = Read<float2>(table.radii), Owner = Read<int>(table.owner),
            Hubs = Read<float3>(table.hubs), HubBones = Read<int4>(table.hubBones), HubWeights = Read<float4>(table.hubWeights),
            LayerNode = Read<int>(table.layerNode), LayerBones = Read<int4>(table.layerBones), LayerWeights = Read<float4>(table.layerWeights),
            LayerFacing = Read<float3>(table.layerFacing), LayerSpare = Read<float>(table.layerSpare),
            Floor = table.floor, Rounds = table.rounds, BodyRub = table.bodyRub, FloorRub = table.floorRub, Nudge = table.nudge,
            BodyHeads = Own(new NativeArray<Vector3>(_data.BodyHeads, Allocator.Persistent)).Reinterpret<float3>(),
            Parents = Own(new NativeArray<int>(_data.Parents, Allocator.Persistent)),
            NodeOf = Own(new NativeArray<int>(bodyCount + _swayBones.Length, Allocator.Persistent)),
            BodyWas = Own(new NativeArray<RigidTransform>(bodyCount, Allocator.Persistent)),
            BodyNow = Own(new NativeArray<RigidTransform>(bodyCount, Allocator.Persistent)),
            Body = Own(new NativeArray<AffineTransform>(bodyCount, Allocator.Persistent)),
            Spot = Own(new NativeArray<float3>(rest.Length, Allocator.Persistent)),
            Speed = Own(new NativeArray<float3>(rest.Length, Allocator.Persistent)),
            Turns = Own(new NativeArray<float3x3>(rest.Length, Allocator.Persistent)),
            Result = Own(new NativeArray<RigidTransform>(rest.Length, Allocator.Persistent)),
        };
        for (int bone = 0; bone < _job.NodeOf.Length; bone++)
        {
            _job.NodeOf[bone] = -1;
        }
        foreach (int node in _job.Level)
        {
            _job.NodeOf[_job.Joint[node]] = node;
        }
        _isFresh = true;
    }

    private void OnDisable()
    {
        foreach (IDisposable array in _arrays)
        {
            array.Dispose();
        }
        _arrays.Clear();
    }

    private void LateUpdate()
    {
        if (_isFresh)
        {
            // OnEnable ではなくここで行う。Animator が姿勢を付けるのは、その後なので
            SettleNow();
            return;
        }
        float time = Mathf.Min(Time.deltaTime, MAX_FRAME);
        if (time <= 0f) return; // 時間が止まっているあいだは、布も止めておく

        ReadBody(_job.BodyNow);
        FollowRoot(time);
        Run(time);
        PlaceSwayBones();
    }

    /// <summary>素立ちから今の姿勢へ移し、揺れがおさまるまで計算だけを進める</summary>
    private void SettleNow()
    {
        for (int bone = 0; bone < _job.BodyWas.Length; bone++)
        {
            _job.BodyWas[bone] = new RigidTransform(quaternion.identity, _job.BodyHeads[bone]);
            _job.Body[bone] = new AffineTransform(float3x3.identity);
        }
        _job.Spot.CopyFrom(_job.Rest);
        for (int node = 0; node < _job.Rest.Length; node++)
        {
            _job.Speed[node] = float3.zero;
            _job.Turns[node] = float3x3.identity;
        }
        transform.GetPositionAndRotation(out _rootSpot, out _rootTurn);
        _pace = _spin = Vector3.zero;
        _job.Rush = _job.Spin = _job.SpinRush = float3.zero;
        _job.Push = ToRoot(Physics.gravity.normalized * _data.Table.gravity + _wind);

        using NativeArray<RigidTransform> goal = new(_job.BodyNow.Length, Allocator.Temp);
        ReadBody(goal);
        for (int frame = 1; frame <= REACH_FRAMES; frame++)
        {
            BendToward(goal, Mathf.SmoothStep(0f, 1f, (float)frame / REACH_FRAMES));
            Run(REACH_TIME / REACH_FRAMES);
        }
        Run(CALM_TIME);
        PlaceSwayBones();
        _isFresh = false;
    }

    /// <summary>素立ちから a_goal までの途中の姿勢にする。関節ごとに曲げていく(骨をまっすぐ動かすと、腕が体の中を通って、袖が裏返ったまま止まる)</summary>
    private void BendToward(NativeArray<RigidTransform> a_goal, float a_share)
    {
        for (int bone = 0; bone < a_goal.Length; bone++)
        {
            int parent = _job.Parents[bone];
            RigidTransform goal = parent < 0 ? a_goal[bone] : math.mul(math.inverse(a_goal[parent]), a_goal[bone]); // 親から見た位置と向き
            float3 rest = parent < 0 ? _job.BodyHeads[bone] : _job.BodyHeads[bone] - _job.BodyHeads[parent];
            RigidTransform now = new(math.slerp(quaternion.identity, goal.rot, a_share), math.lerp(rest, goal.pos, a_share));
            _job.BodyNow[bone] = parent < 0 ? now : math.mul(_job.BodyNow[parent], now); // 親は、必ず先に並んでいる
        }
    }

    /// <summary>根元の動きを、布に掛かる力に直す</summary>
    private void FollowRoot(float a_time)
    {
        transform.GetPositionAndRotation(out Vector3 spot, out Quaternion turn);
        Vector3 move = spot - _rootSpot;
        Vector3 paceWas = _pace;
        Vector3 spinWas = _spin;
        if (move.sqrMagnitude < WARP_DISTANCE * WARP_DISTANCE)
        {
            (turn * Quaternion.Inverse(_rootTurn)).ToAngleAxis(out float angle, out Vector3 axis);
            float share = 1f - Mathf.Exp(-a_time / ROOT_SMOOTH);
            _pace = Vector3.Lerp(_pace, move / Time.deltaTime, share);
            _spin = Vector3.Lerp(_spin, axis * (Mathf.DeltaAngle(0f, angle) * Mathf.Deg2Rad / Time.deltaTime), share);
        }
        (_rootSpot, _rootTurn) = (spot, turn);

        Vector3 breeze = (Vector3.up * WIND_LIFT - _pace.normalized) * Mathf.Min(_pace.magnitude * WIND_PER_SPEED, WIND_LIMIT);
        _job.Push = ToRoot(Physics.gravity.normalized * _data.Table.gravity + _wind + breeze);
        _job.Rush = ToRoot(Vector3.ClampMagnitude((_pace - paceWas) / a_time, MAX_RUSH) * INERTIA);
        // 回る速さは、大きさの単位に関係しないので、向きだけを直す
        Quaternion back = Quaternion.Inverse(turn);
        _job.Spin = back * Vector3.ClampMagnitude(_spin, MAX_SPIN) * INERTIA;
        _job.SpinRush = back * Vector3.ClampMagnitude((_spin - spinWas) / a_time, MAX_SPIN_RUSH) * INERTIA;
    }

    /// <summary>世界の座標での向きと大きさを、根元から見た物にする</summary>
    private float3 ToRoot(Vector3 a_vector) => transform.InverseTransformVector(a_vector);

    private void ReadBody(NativeArray<RigidTransform> a_body)
    {
        Quaternion back = Quaternion.Inverse(transform.rotation);
        for (int bone = 0; bone < _bodyBones.Length; bone++)
        {
            _bodyBones[bone].GetPositionAndRotation(out Vector3 spot, out Quaternion turn);
            a_body[bone] = new RigidTransform(back * turn, transform.InverseTransformPoint(spot));
        }
    }

    private void Run(float a_time)
    {
        const float SLACK = 0.01f; // 端数の丸めで、1回よけいに分けるのを防ぐ
        _job.Steps = Mathf.Max(Mathf.CeilToInt(a_time / _data.Table.step - SLACK), 1);
        _job.StepTime = a_time / _job.Steps;
        _job.Run();
        _job.BodyWas.CopyFrom(_job.BodyNow);
    }

    /// <summary>計算の結果を、揺れ物の骨へ書き込む</summary>
    private void PlaceSwayBones()
    {
        for (int i = 0; i < _swayBones.Length; i++)
        {
            RigidTransform local = _job.Result[_job.NodeOf[_bodyBones.Length + i]];
            _swayBones[i].SetLocalPositionAndRotation(local.pos, local.rot);
        }
    }

    private NativeArray<T> Own<T>(NativeArray<T> a_array) where T : struct
    {
        _arrays.Add(a_array);
        return a_array;
    }
}
