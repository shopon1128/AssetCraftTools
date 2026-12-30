using System;
using System.IO;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Text;
using UnityEngine;

/// <summary>
/// 書き出しの道具(Tools/CraftTools/anime/export.py)が作った .craftchar を読む。中身の形の説明は、書く側の anime/unity_file.py にある
/// </summary>
public class CraftCharacterFile
{
    private const string MAGIC = "CRFT";
    private const int VERSION = 1; // 書く側の _VERSION と合わせる
    private const int VALUE_BYTES = 4; // 数はどれも 4 バイト

    private readonly byte[] _values;

    public CraftCharacterRecord Record { get; }

    public CraftCharacterFile(string a_path)
    {
        using MemoryStream raw = new();
        using (GZipStream packed = new(File.OpenRead(a_path), CompressionMode.Decompress))
        {
            packed.CopyTo(raw);
        }
        raw.Position = 0;
        using BinaryReader reader = new(raw);
        string magic = Encoding.ASCII.GetString(reader.ReadBytes(MAGIC.Length));
        int version = reader.ReadInt32();
        if (magic != MAGIC || version != VERSION)
        {
            throw new InvalidDataException($"{a_path}: 読めない形のファイル(印 {magic}・版 {version}。読めるのは {MAGIC}・{VERSION})。書き出しの道具と、取り込みのスクリプトの版をそろえる");
        }
        Record = JsonUtility.FromJson<CraftCharacterRecord>(Encoding.UTF8.GetString(reader.ReadBytes(reader.ReadInt32())));
        _values = reader.ReadBytes((int)(raw.Length - raw.Position));
    }

    /// <summary>数の並びを、T の並びとして取り出す。T は float・int か、それを並べた構造体(Vector3・Quaternion など)</summary>
    public T[] Read<T>(CraftBlock a_block) where T : struct
    {
        return MemoryMarshal.Cast<byte, T>(_values.AsSpan(a_block.at * VALUE_BYTES, a_block.count * VALUE_BYTES)).ToArray();
    }
}

/// <summary>JSON の形。フィールドの名前は、書く側のキーと同じ</summary>
[Serializable]
public class CraftCharacterRecord
{
    public string name;
    public CraftBones bones;
    public CraftMesh[] meshes;
    public CraftMaterial[] materials;
    public CraftClip[] clips;
    public CraftFace face;
    public SwayTable sway;        // 揺れ物の値。場所は、swayValues の先頭から数える
    public CraftBlock swayValues;
}

[Serializable]
public class CraftBones
{
    public string[] names;   // 体の骨が先に bodyCount 本並び、その後に揺れ物の骨が続く
    public CraftBlock parents;
    public CraftBlock heads; // 素立ちのときの付け根。素立ちでは、どの骨も回っていない
    public int bodyCount;
    public CraftBlock tPose; // T の字の姿勢での、体の骨の、親に対する回転
    public CraftHalf[] halves;
}

/// <summary>of の骨の、半分だけ回る骨</summary>
[Serializable]
public class CraftHalf
{
    public string bone;
    public string of;
}

[Serializable]
public class CraftMesh
{
    public string name;
    public CraftBlock vertices;
    public CraftBlock normals;
    public CraftBlock outward;   // 輪郭線の面を押し出す向き
    public CraftBlock uvs;
    public CraftBlock shadeLine; // (光によらず影に寄せる割合, 輪郭線の太さの割合)
    public CraftBlock bones;     // 頂点ごとに 4 本
    public CraftBlock weights;
    public CraftMeshPart[] parts;
    public CraftShape[] shapes;
}

[Serializable]
public class CraftMeshPart
{
    public string material;
    public CraftBlock indices;
}

/// <summary>表情などの形。動く頂点だけを持つ</summary>
[Serializable]
public class CraftShape
{
    public string name;
    public CraftBlock vertices;
    public CraftBlock moves;
}

/// <summary>材質。kind によって、使う項目が違う(toon: 本体 / outline: 輪郭線 / veil: 手前の髪に透ける分)</summary>
[Serializable]
public class CraftMaterial
{
    public string name;
    public string kind;
    public string color;
    public float width;
    public float amount;
    public float reach;
    public string @base;    // 絵の場所(.craftchar のあるフォルダから)
    public string shadeMap; // 空なら、shadeColor の1色
    public string shadeColor;
    public float edge;
    public float soft;
    public bool painted;    // 絵の透明度を、光によらない影として使う
    public string flush;    // 頬の赤みの色。空なら付けない
    public bool rim;        // 縁の光を付けるか
    public string rimColor;
    public float rimWidth;
    public float rimFrom;
    public float rimSoft;
    public float rimSolid;
    public float rimLine;   // 輪郭線の太さ。縁の光の幅は、線の外側から測る
}

[Serializable]
public class CraftClip
{
    public string name;
    public string label;
    public float seconds;
    public int frames;       // 1 なら止まったポーズ。2 以上なら、最後のコマの次は最初へ戻る
    public CraftBlock turns; // コマごと・体の骨ごとの、親に対する回転
    public CraftBlock shifts;
    public CraftBlock wind;
}

[Serializable]
public class CraftFace
{
    public FaceExpression[] expressions;
    public FaceLid[] lids;
}
