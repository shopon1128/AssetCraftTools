using Unity.Burst;
using Unity.Collections;
using Unity.Collections.LowLevel.Unsafe;
using Unity.Jobs;
using Unity.Mathematics;

/// <summary>
/// 揺れる布と髪を、1コマ分進める計算。確かめ用の絵を作る Tools/CraftTools/anime/sway.py の Sway.step と同じ手順で、式を変えるときは両方を直す。
/// 位置と向きは、すべてキャラクターの根元から見た座標
/// </summary>
[BurstCompile]
public struct SwayJob : IJob
{
    private const float TINY = 1e-9f;

    // 変わらない値(SwayTable と同じ名前)
    [ReadOnly] public NativeArray<float3> Rest;
    [ReadOnly] public NativeArray<int> Up;
    [ReadOnly] public NativeArray<int> Before;
    [ReadOnly] public NativeArray<int> After;
    [ReadOnly] public NativeArray<int> Joint;
    [ReadOnly] public NativeArray<int> Level;
    [ReadOnly] public NativeArray<int> Alone;
    [ReadOnly] public NativeArray<float3> Along;
    [ReadOnly] public NativeArray<float3> Across;
    [ReadOnly] public NativeArray<float> Length;
    [ReadOnly] public NativeArray<float3> Prop;
    [ReadOnly] public NativeArray<float> Drag;
    [ReadOnly] public NativeArray<float> Stiff;
    [ReadOnly] public NativeArray<int4> Bones;
    [ReadOnly] public NativeArray<float4> Weights;
    [ReadOnly] public NativeArray<int2> Pairs;
    [ReadOnly] public NativeArray<float2> Room;
    [ReadOnly] public NativeArray<int2> Touch;
    [ReadOnly] public NativeArray<float2> Pull;
    [ReadOnly] public NativeArray<int> Below;
    [ReadOnly] public NativeArray<int> ContactFrom;
    [ReadOnly] public NativeArray<int> ContactBlock;
    [ReadOnly] public NativeArray<float> ContactNeed;
    [ReadOnly] public NativeArray<int> ContactHub;
    [ReadOnly] public NativeArray<float3x2> Ends;
    [ReadOnly] public NativeArray<float2> Radii;
    [ReadOnly] public NativeArray<int> Owner;
    [ReadOnly] public NativeArray<float3> Hubs;
    [ReadOnly] public NativeArray<int4> HubBones;
    [ReadOnly] public NativeArray<float4> HubWeights;
    [ReadOnly] public NativeArray<int> LayerNode;
    [ReadOnly] public NativeArray<int4> LayerBones;
    [ReadOnly] public NativeArray<float4> LayerWeights;
    [ReadOnly] public NativeArray<float3> LayerFacing;
    [ReadOnly] public NativeArray<float> LayerSpare;
    public float Floor;
    public int Rounds;
    public float BodyRub;
    public float FloorRub;
    public float Nudge;

    [ReadOnly] public NativeArray<float3> BodyHeads; // 体の骨の、素立ちの付け根
    [ReadOnly] public NativeArray<int> NodeOf;       // 骨の番号 → その骨の先の節。体の骨では -1
    [ReadOnly] public NativeArray<int> Parents;      // 骨の番号 → 親の骨の番号

    // このコマの値
    [ReadOnly] public NativeArray<RigidTransform> BodyWas; // 前のコマと、このコマの、体の骨
    [ReadOnly] public NativeArray<RigidTransform> BodyNow;
    public int Steps;        // このコマを、何回に分けて進めるか
    public float StepTime;
    public float3 Push;      // 布の全体に掛かる、重さと風(1秒あたりに増える速さ)
    public float3 Rush;      // 根元の、速さの変わり方
    public float3 Spin;      // 根元の回る速さ(1秒あたりのラジアン)と、その変わり方
    public float3 SpinRush;

    // コマをまたいで続く値
    public NativeArray<float3> Spot;
    public NativeArray<float3> Speed;
    public NativeArray<float3x3> Turns;        // 上の節から自分までの骨の、素立ちからの回転
    public NativeArray<AffineTransform> Body;  // 1回前の、体の骨の動き(素立ちの位置を、動いた後の位置へ移す)

    /// <summary>節ごとの、上の節から自分までの骨の、親から見た位置と向き</summary>
    [WriteOnly] public NativeArray<RigidTransform> Result;

    // 計算の途中の値。使うのは Execute の中だけなので、始めるときに空でも止めないよう、検査から外す
    [NativeDisableContainerSafetyRestriction] private NativeArray<float3> _next;
    [NativeDisableContainerSafetyRestriction] private NativeArray<AffineTransform> _body;
    [NativeDisableContainerSafetyRestriction] private NativeArray<float3x3> _lean;    // 元の向き(体に付いて回った分の回転)
    [NativeDisableContainerSafetyRestriction] private NativeArray<float3x2> _ends;
    [NativeDisableContainerSafetyRestriction] private NativeArray<AffineTransform> _back; // 体の当たりごとの、今の位置を1回前の位置へ戻す動き
    [NativeDisableContainerSafetyRestriction] private NativeArray<float> _need;
    [NativeDisableContainerSafetyRestriction] private NativeArray<float3> _inward;        // 布が吊られている所ごと・体の当たりごとの、軸からその所へ向かう向き
    [NativeDisableContainerSafetyRestriction] private NativeArray<float3> _under;
    [NativeDisableContainerSafetyRestriction] private NativeArray<float3> _underOut;
    [NativeDisableContainerSafetyRestriction] private NativeArray<float3> _shift;
    [NativeDisableContainerSafetyRestriction] private NativeArray<float> _share;

    public void Execute()
    {
        _next = new NativeArray<float3>(Rest.Length, Allocator.Temp);
        _body = new NativeArray<AffineTransform>(BodyHeads.Length, Allocator.Temp);
        _lean = new NativeArray<float3x3>(Rest.Length, Allocator.Temp);
        _ends = new NativeArray<float3x2>(Ends.Length, Allocator.Temp);
        _back = new NativeArray<AffineTransform>(Ends.Length, Allocator.Temp);
        _need = new NativeArray<float>(ContactNeed.Length, Allocator.Temp);
        _inward = new NativeArray<float3>(Hubs.Length * Ends.Length, Allocator.Temp);
        _under = new NativeArray<float3>(LayerNode.Length, Allocator.Temp);
        _underOut = new NativeArray<float3>(LayerNode.Length, Allocator.Temp);
        _shift = new NativeArray<float3>(Rest.Length, Allocator.Temp);
        _share = new NativeArray<float>(Rest.Length, Allocator.Temp);

        for (int step = 1; step <= Steps; step++)
        {
            Advance((float)step / Steps);
        }
        WriteBones();
    }

    private void Advance(float a_share)
    {
        PlaceBody(a_share);
        MoveFreely();
        PlaceBlocks();
        FindUnderLayers();
        HoldLength(); // 先に長さを直す。重さで下へずれたまま当たりを調べると、素立ちでも体に触れて押される
        for (int round = 0; round < Rounds; round++)
        {
            HoldWidth();
            StayOver();
            KeepOut();
            HoldLength();
        }
        Settle();
    }

    /// <summary>体の骨を、前のコマとこのコマのあいだに置く</summary>
    private void PlaceBody(float a_share)
    {
        for (int bone = 0; bone < _body.Length; bone++)
        {
            float3x3 turn = new(math.nlerp(BodyWas[bone].rot, BodyNow[bone].rot, a_share));
            float3 head = math.lerp(BodyWas[bone].pos, BodyNow[bone].pos, a_share);
            _body[bone] = new AffineTransform(head - math.mul(turn, BodyHeads[bone]), turn);
        }
    }

    /// <summary>力だけで動かす。一番上の節は、体に付いていく</summary>
    private void MoveFreely()
    {
        for (int node = 0; node < Rest.Length; node++)
        {
            AffineTransform lead = BlendBody(Bones[node], Weights[node]);
            int top = Up[node];
            if (top < 0)
            {
                _next[node] = math.transform(lead, Rest[node]);
                continue;
            }
            // 元の向きは、上の骨からではなく体から取る。上の骨から取ると、腕に押された所のねじれが、下へ伝わるほど大きくなって裾がよじれる
            float3x3 lean = math.mul(Frame(math.mul(lead.rs, Along[node]), math.mul(lead.rs, Across[node])), math.transpose(Frame(Along[node], Across[node])));
            _lean[node] = lean;
            float3 held = Spot[top] + math.mul(lean, Along[node]);
            float3 push = Push - math.mul(lean, Prop[node]) + Stiff[node] * (held - Spot[node]) - Inertia(Spot[node], Speed[node]);
            Speed[node] = (Speed[node] + push * StepTime) * math.exp(-Drag[node] * StepTime);
            _next[node] = Spot[node] + Speed[node] * StepTime;
        }
    }

    /// <summary>体の骨 4 本の動きを、割合で混ぜた物</summary>
    private readonly AffineTransform BlendBody(int4 a_bones, float4 a_weights)
    {
        float3x3 turn = default;
        float3 shift = default;
        for (int i = 0; i < 4; i++)
        {
            turn += _body[a_bones[i]].rs * a_weights[i];
            shift += _body[a_bones[i]].t * a_weights[i];
        }
        return new AffineTransform(shift, turn);
    }

    /// <summary>根元と一緒に動く座標で見たときの、置いていかれる向きの逆(根元が速さを変えた分・回った分)</summary>
    private readonly float3 Inertia(float3 a_spot, float3 a_speed)
    {
        return Rush + math.cross(SpinRush, a_spot) + math.cross(Spin, math.cross(Spin, a_spot)) + 2f * math.cross(Spin, a_speed);
    }

    /// <summary>体の当たりを今の姿勢に置き、離しておく距離と、布の外側を通る物が押す向きを決める</summary>
    private void PlaceBlocks()
    {
        for (int block = 0; block < Ends.Length; block++)
        {
            AffineTransform body = _body[Owner[block]];
            _ends[block] = new float3x2(math.transform(body, Ends[block].c0), math.transform(body, Ends[block].c1));
            _back[block] = math.mul(Body[Owner[block]], math.inverse(body));
        }
        for (int hub = 0; hub < Hubs.Length; hub++)
        {
            float3 spot = math.transform(BlendBody(HubBones[hub], HubWeights[hub]), Hubs[hub]);
            for (int block = 0; block < Ends.Length; block++)
            {
                float3 line = Unit(_ends[block].c1 - _ends[block].c0);
                float3 toward = spot - (_ends[block].c0 + _ends[block].c1) / 2f;
                _inward[hub * Ends.Length + block] = Unit(toward - math.dot(toward, line) * line);
            }
        }
        _need.CopyFrom(ContactNeed);
        // 動かせない一番上の節が体に近づいているときは、すぐ下の布にもその分を許す(無理に離すと、布が反対の側へめくれる)
        for (int touch = 0; touch < Touch.Length; touch++)
        {
            if (Below[touch] < 0) continue;
            int count = ContactFrom[touch + 1] - ContactFrom[touch];
            for (int i = 0; i < count; i++)
            {
                int contact = ContactFrom[touch] + i;
                float spare = ToBlock(_next[Touch[touch].y], ContactBlock[contact], out _, out _);
                _need[contact] = math.min(ContactNeed[contact], (ContactNeed[ContactFrom[Below[touch]] + i] + spare) / 2f);
            }
        }
    }

    /// <summary>重なりの外側の節があった所と、外への向きを、内側の布の今の形から求める</summary>
    private void FindUnderLayers()
    {
        for (int i = 0; i < LayerNode.Length; i++)
        {
            float3x3 turn = default;
            float3 shift = default;
            for (int k = 0; k < 4; k++)
            {
                AffineTransform move = MoveOf(LayerBones[i][k]);
                turn += move.rs * LayerWeights[i][k];
                shift += move.t * LayerWeights[i][k];
            }
            _under[i] = math.mul(turn, Rest[LayerNode[i]]) + shift;
            _underOut[i] = Unit(math.mul(turn, LayerFacing[i]));
        }
    }

    private readonly AffineTransform MoveOf(int a_bone)
    {
        int node = NodeOf[a_bone];
        return node < 0 ? _body[a_bone] : new AffineTransform(Spot[Up[node]] - math.mul(Turns[node], Rest[Up[node]]), Turns[node]);
    }

    /// <summary>上の節から順に、骨の長さを保つ</summary>
    private void HoldLength()
    {
        for (int i = 0; i < Level.Length; i++)
        {
            int node = Level[i];
            float3 top = _next[Up[node]];
            _next[node] = top + Unit(_next[node] - top) * Length[node];
        }
    }

    /// <summary>となりの線との間を、縮みすぎ・伸びすぎない幅に保つ</summary>
    private void HoldWidth()
    {
        Clear(_shift);
        for (int i = 0; i < Pairs.Length; i++)
        {
            int2 pair = Pairs[i];
            float3 gap = _next[pair.y] - _next[pair.x];
            float far = math.length(gap);
            float3 fix = gap * ((far - math.clamp(far, Room[i].x, Room[i].y)) / math.max(far, TINY) / 2f);
            _shift[pair.x] += fix;
            _shift[pair.y] -= fix;
        }
        for (int node = 0; node < _next.Length; node++)
        {
            _next[node] += _shift[node];
        }
    }

    /// <summary>外側の布を、内側の布より外に保つ</summary>
    private void StayOver()
    {
        for (int i = 0; i < LayerNode.Length; i++)
        {
            int node = LayerNode[i];
            float lack = -math.dot(_next[node] - _under[i], _underOut[i]) - LayerSpare[i];
            _next[node] += _underOut[i] * math.max(lack, 0f);
        }
    }

    /// <summary>体と床の外へ出す</summary>
    private void KeepOut()
    {
        Clear(_shift);
        Clear(_share);
        for (int touch = 0; touch < Touch.Length; touch++)
        {
            int2 nodes = Touch[touch];
            float3 at = (_next[nodes.x] + _next[nodes.y]) / 2f;
            float deep = 0f;
            int worst = -1;
            float3 outward = default;
            for (int contact = ContactFrom[touch]; contact < ContactFrom[touch + 1]; contact++)
            {
                int block = ContactBlock[contact];
                float lack = _need[contact] - ToBlock(at, block, out float3 way, out float far);
                if (lack > 0f && ContactHub[contact] >= 0)
                {
                    lack = OnlyInward(lack, far, _inward[ContactHub[contact] * Ends.Length + block], ref way);
                }
                if (lack <= deep) continue;
                deep = lack;
                worst = contact;
                outward = way;
            }
            if (worst < 0) continue;

            float3 was = math.transform(_back[ContactBlock[worst]], at); // 体の表面と一緒に動いていれば、1回前にあった所
            float3 push = Pushed(outward, deep, was - (Spot[nodes.x] + Spot[nodes.y]) / 2f, ContactHub[worst] < 0 ? BodyRub : 0f);
            // 1つの節を何か所もで押すときは、深い所ほど強く効かせた平均を取る(足すと、押しすぎて跳ねる)
            _shift[nodes.x] += push * (Pull[touch].x * deep);
            _shift[nodes.y] += push * (Pull[touch].y * deep);
            _share[nodes.x] += deep;
            _share[nodes.y] += deep;
        }
        for (int node = 0; node < _next.Length; node++)
        {
            _next[node] += _shift[node] / math.max(_share[node], TINY);
            if (Up[node] >= 0 && _next[node].y < Floor)
            {
                _next[node] += Pushed(math.up(), Floor - _next[node].y, _next[node] - Spot[node], FloorRub);
            }
        }
    }

    /// <summary>
    /// 布の外側を通る物(腕)の、押す向きと深さ。布が吊られている所の側へ、まっすぐ押すだけにする
    /// (動く向きへ運ぶと、腕が横切った布が、腕の反対側に引っかかったまま残る)
    /// </summary>
    private readonly float OnlyInward(float a_deep, float a_far, float3 a_inward, ref float3 a_way)
    {
        float along = a_far * math.dot(a_way, a_inward); // 軸から、押す向きへ測った位置
        a_way = a_inward;
        if (along <= 0f) return 0f; // 反対の側へ回った布は、押さずに戻らせる

        float thick = a_far + a_deep;
        return math.min(math.sqrt(thick * thick - a_far * a_far + along * along) - along, Nudge);
    }

    /// <summary>この回の結果を、次の回へ渡す形にする</summary>
    private void Settle()
    {
        for (int node = 0; node < _next.Length; node++)
        {
            Speed[node] = (_next[node] - Spot[node]) / StepTime;
        }
        Spot.CopyFrom(_next);
        Body.CopyFrom(_body);
        for (int i = 0; i < Level.Length; i++)
        {
            // 骨の向きは、となりの線への向きも合わせて決める(布の面がねじれない)
            int node = Level[i];
            int top = Up[node];
            float3 across = Alone[node] == 1 ? math.mul(_lean[node], Across[node]) : Spot[After[node]] - Spot[Before[node]] + Spot[After[top]] - Spot[Before[top]];
            Turns[node] = math.mul(Frame(Spot[node] - Spot[top], across), math.transpose(Frame(Along[node], Across[node])));
        }
    }

    private void WriteBones()
    {
        for (int i = 0; i < Level.Length; i++)
        {
            int node = Level[i];
            int parent = Parents[Joint[node]];
            int above = NodeOf[parent];
            RigidTransform from = above < 0 ? BodyNow[parent] : new RigidTransform(new quaternion(Turns[above]), Spot[Up[above]]);
            Result[node] = math.mul(math.inverse(from), new RigidTransform(new quaternion(Turns[node]), Spot[Up[node]]));
        }
    }

    /// <summary>点から、体の当たりの表面までの距離(中なら負)と、外への向き、軸からの距離</summary>
    private readonly float ToBlock(float3 a_point, int a_block, out float3 a_outward, out float a_far)
    {
        float3 from = _ends[a_block].c0;
        float3 edge = _ends[a_block].c1 - from;
        float along = math.saturate(math.dot(a_point - from, edge) / math.max(math.lengthsq(edge), TINY));
        float3 away = a_point - from - along * edge;
        a_far = math.length(away);
        a_outward = away / math.max(a_far, TINY);
        return a_far - math.lerp(Radii[a_block].x, Radii[a_block].y, along);
    }

    /// <summary>深さ a_deep だけ外へ押し出し、押した強さに応じて、表面に沿った横すべり(a_moved の、面に沿った分)を止める動き</summary>
    private static float3 Pushed(float3 a_outward, float a_deep, float3 a_moved, float a_rub)
    {
        float3 skid = a_moved - math.dot(a_moved, a_outward) * a_outward;
        return a_outward * a_deep - skid * math.min(a_rub * a_deep / math.max(math.length(skid), TINY), 1f);
    }

    /// <summary>1つ目の軸を a_along に、2つ目の軸をできるだけ a_across に合わせた座標の軸</summary>
    private static float3x3 Frame(float3 a_along, float3 a_across)
    {
        float3 first = Unit(a_along);
        float3 second = Unit(a_across - math.dot(a_across, first) * first);
        return new float3x3(first, second, math.cross(first, second));
    }

    private static float3 Unit(float3 a_vector) => a_vector / math.max(math.length(a_vector), TINY);

    private static void Clear<T>(NativeArray<T> a_array) where T : struct
    {
        for (int i = 0; i < a_array.Length; i++)
        {
            a_array[i] = default;
        }
    }
}
