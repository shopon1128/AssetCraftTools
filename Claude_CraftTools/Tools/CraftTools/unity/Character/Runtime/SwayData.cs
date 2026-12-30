using System;
using Unity.Collections;
using UnityEngine;

/// <summary>ひと続きに詰めた数の並びの中の、場所(at 個目から count 個)</summary>
[Serializable]
public struct CraftBlock
{
    public int at;
    public int count;
}

/// <summary>
/// 揺れ物の計算に使う値の一覧。並びは場所だけを持つ。フィールドの名前と意味は、書く側の Tools/CraftTools/anime/sway.py の Sway.record と同じ。
/// 位置と向きは、キャラクターの根元から見た座標(メートル)
/// </summary>
[Serializable]
public class SwayTable
{
    // 節ごと。網の縦の線の上に並ぶ点で、一番上の節は体に付いていき、残りが揺れる
    public CraftBlock rest;    // 素立ちの位置
    public CraftBlock up;      // 上の節。一番上の節では -1
    public CraftBlock before;  // となりの線の節(前と次)
    public CraftBlock after;
    public CraftBlock joint;   // 上の節から自分までの骨の番号。一番上の節では -1
    public CraftBlock level;   // 揺れる節を、上の段から順に並べた物
    public CraftBlock alone;   // となりの線が無ければ 1
    public CraftBlock along;   // 上の節から自分への向きと長さ
    public CraftBlock across;  // 布の横の向き
    public CraftBlock length;
    public CraftBlock prop;    // 素立ちで、布の張りが支えている分の重さ
    public CraftBlock drag;    // 動きの収まる速さ
    public CraftBlock stiff;   // 元の形へ戻ろうとする強さ
    public CraftBlock bones;   // 元の向きが付いていく体の骨(4 本)と、その割合
    public CraftBlock weights;

    // となりの線との組と、許す間(短いほう・長いほう)
    public CraftBlock pairs;
    public CraftBlock room;

    // 体との当たり。touch は当たりを調べる点(2つの節のまん中)で、点 i の相手は contactFrom[i] から contactFrom[i + 1] の手前まで
    public CraftBlock touch;
    public CraftBlock pull;    // 点を 1 だけ動かすために、両端の節を動かす量
    public CraftBlock below;   // 一番上の節にかかる点では、そのすぐ下の節の点。ほかは -1
    public CraftBlock contactFrom;
    public CraftBlock contactBlock;
    public CraftBlock contactNeed; // 離しておく距離
    public CraftBlock contactHub;  // 布の外側を通る物(腕)なら、押す向きの目当てにする hubs の番号。ほかは -1
    public CraftBlock ends;    // 体の当たり。太さの違う2つの玉をつないだ形の、玉の位置と半径と、付いていく骨
    public CraftBlock radii;
    public CraftBlock owner;
    public CraftBlock hubs;    // 布が吊られている所と、体への付き方
    public CraftBlock hubBones;
    public CraftBlock hubWeights;

    // 重なりの外側の節と、その内側の布への付き方
    public CraftBlock layerNode;
    public CraftBlock layerBones;
    public CraftBlock layerWeights;
    public CraftBlock layerFacing;
    public CraftBlock layerSpare;

    public float floor;
    public float gravity;
    public float step;         // 1回に進める時間の上限(秒)
    public int rounds;         // 1回のあいだに、当たりと長さを直す回数
    public float bodyRub;      // 摩擦係数
    public float floorRub;
    public float nudge;        // 布の外側を通る物が、1回に押す量の上限
}

/// <summary>揺れ物の計算に使う、変わらない値。取り込み(CraftCharacterImporter)が作る</summary>
public class SwayData : ScriptableObject
{
    [SerializeField, HideInInspector] private SwayTable _table;
    // 小数も、ビットの並びのまま整数として持つ(整数を小数として持つと、保存のしかたによっては値が変わる)
    [SerializeField, HideInInspector] private int[] _values;
    [SerializeField, HideInInspector] private Vector3[] _bodyHeads;
    [SerializeField, HideInInspector] private int[] _parents;

    public SwayTable Table => _table;

    /// <summary>体の骨の、素立ちの付け根</summary>
    public Vector3[] BodyHeads => _bodyHeads;

    /// <summary>骨(体と揺れ物)ごとの、親の骨の番号。無ければ -1</summary>
    public int[] Parents => _parents;

    public static SwayData Create(SwayTable a_table, int[] a_values, Vector3[] a_bodyHeads, int[] a_parents)
    {
        SwayData data = CreateInstance<SwayData>();
        data._table = a_table;
        data._values = a_values;
        data._bodyHeads = a_bodyHeads;
        data._parents = a_parents;
        return data;
    }

    public NativeArray<int> Load() => new(_values, Allocator.Persistent);
}
