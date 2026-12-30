using System;
using System.Collections.Generic;
using UnityEngine;

/// <summary>.craftchar の骨を組み、姿勢を付け、Humanoid の Avatar を作る</summary>
public class CraftCharacterSkeleton
{
    // Humanoid が、腕や脚のねじれを、その骨に残す割合(前腕とすねは、先の手足から受け取る割合)。Unity の既定は、どれも半分。
    // 元のポーズでは、上腕と太ももは全部を自分で回し、前腕は手首の半分を受け持ち、すねはねじれない。合わせないと、袖やももの金具の向きが変わる
    private const float UPPER_ARM_TWIST = 1f;
    private const float LOWER_ARM_TWIST = 0.5f;
    private const float UPPER_LEG_TWIST = 1f;
    private const float LOWER_LEG_TWIST = 0f;
    private const float STRETCH = 0.05f; // 手足が届かないときに、伸ばしてよい割合(Unity の既定と同じ)

    private readonly GameObject _root;
    private readonly CraftBones _record;

    /// <summary>番号の順の骨。体の骨が先に並び、その後に揺れ物の骨が続く</summary>
    public Transform[] Bones { get; }

    /// <summary>骨ごとの、素立ちのときの付け根。素立ちでは、どの骨も回っていない</summary>
    public Vector3[] Heads { get; }

    /// <summary>骨ごとの、親の番号。無ければ -1</summary>
    public int[] Parents { get; }

    public int BodyCount => _record.bodyCount;

    public CraftCharacterSkeleton(CraftCharacterFile a_file, GameObject a_root)
    {
        _root = a_root;
        _record = a_file.Record.bones;
        Heads = a_file.Read<Vector3>(_record.heads);
        Parents = a_file.Read<int>(_record.parents);
        Bones = new Transform[Heads.Length];
        for (int i = 0; i < Bones.Length; i++)
        {
            Bones[i] = new GameObject(_record.names[i]).transform;
            Bones[i].SetParent(Parents[i] < 0 ? a_root.transform : Bones[Parents[i]], false);
            Bones[i].localPosition = Offset(i);
        }
    }

    public Transform Find(string a_name)
    {
        return Array.Find(Bones, bone => bone.name == a_name) ?? throw new ArgumentException($"骨 {a_name} が無い");
    }

    /// <summary>体の骨に、姿勢を付ける。a_turns は、親に対する回転</summary>
    public void Pose(ReadOnlySpan<Quaternion> a_turns, Vector3 a_shift)
    {
        for (int i = 0; i < BodyCount; i++)
        {
            Bones[i].localRotation = a_turns[i];
        }
        Bones[0].localPosition = Offset(0) + a_shift;
    }

    /// <summary>素立ちへ戻す</summary>
    public void Rest()
    {
        Quaternion[] straight = new Quaternion[BodyCount];
        Array.Fill(straight, Quaternion.identity);
        Pose(straight, Vector3.zero);
    }

    /// <summary>Humanoid の Avatar を作る。a_tPose は、T の字の姿勢での、体の骨の親に対する回転</summary>
    public Avatar BuildAvatar(Quaternion[] a_tPose)
    {
        List<HumanBone> human = new();
        List<SkeletonBone> skeleton = new() { Placed(_root.name, Vector3.zero, Quaternion.identity) };
        for (int i = 0; i < Bones.Length; i++)
        {
            string name = Bones[i].name;
            skeleton.Add(Placed(name, Offset(i), i < BodyCount ? a_tPose[i] : Quaternion.identity));
            // 体の骨の名前は HumanBodyBones にそろえてある。そこに無い名前(半分だけ回る補助の骨と、揺れ物)は、Humanoid には入れない
            if (i < BodyCount && Enum.TryParse(name, out HumanBodyBones bone))
            {
                human.Add(new HumanBone { boneName = name, humanName = HumanTrait.BoneName[(int)bone], limit = new HumanLimit { useDefaultValues = true } });
            }
        }
        Avatar avatar = AvatarBuilder.BuildHumanAvatar(_root, new HumanDescription
        {
            human = human.ToArray(), skeleton = skeleton.ToArray(),
            upperArmTwist = UPPER_ARM_TWIST, lowerArmTwist = LOWER_ARM_TWIST, upperLegTwist = UPPER_LEG_TWIST, lowerLegTwist = LOWER_LEG_TWIST,
            armStretch = STRETCH, legStretch = STRETCH,
        });
        if (!avatar.isValid || !avatar.isHuman)
        {
            throw new InvalidOperationException("Humanoid の Avatar が作れなかった(骨の名前か、T の字の姿勢が合っていない)");
        }
        return avatar;
    }

    private Vector3 Offset(int a_bone) => Parents[a_bone] < 0 ? Heads[a_bone] : Heads[a_bone] - Heads[Parents[a_bone]];

    private static SkeletonBone Placed(string a_name, Vector3 a_position, Quaternion a_rotation)
    {
        return new SkeletonBone { name = a_name, position = a_position, rotation = a_rotation, scale = Vector3.one };
    }
}
