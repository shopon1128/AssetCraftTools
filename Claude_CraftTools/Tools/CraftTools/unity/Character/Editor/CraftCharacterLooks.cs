using System;
using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

/// <summary>.craftchar の形と材質を、メッシュと材質にする</summary>
public static class CraftCharacterLooks
{
    public const string SHADER_DIR = "Assets/Shaders/CraftTools/"; // シェーダーをコピーした場所。違う場所に置いたら、ここを直す
    private const int BONES_PER_VERTEX = 4;
    private const float FULL_SHAPE = 100f; // ブレンドシェイプの強さは、100 が全部

    /// <summary>塗り方(材質の kind)ごとのシェーダー</summary>
    private static readonly Dictionary<string, string> SHADERS = new()
    {
        ["toon"] = "CraftToon.shader",
        ["outline"] = "CraftToonOutline.shader",
        ["veil"] = "CraftToonVeil.shader",
    };

    /// <summary>材質が使うシェーダーの場所</summary>
    public static string ShaderOf(CraftMaterial a_record)
    {
        return SHADERS.TryGetValue(a_record.kind, out string file) ? SHADER_DIR + file : throw new ArgumentException($"材質 {a_record.name}: 知らない塗り方 {a_record.kind}");
    }

    /// <summary>材質が使う絵の場所(.craftchar のあるフォルダから)</summary>
    public static IEnumerable<string> PicturesOf(CraftMaterial a_record)
    {
        return new[] { a_record.@base, a_record.shadeMap }.Where(path => !string.IsNullOrEmpty(path));
    }

    public static Mesh BuildMesh(CraftCharacterFile a_file, CraftMesh a_record, Matrix4x4[] a_bindPoses)
    {
        Vector3[] vertices = a_file.Read<Vector3>(a_record.vertices);
        Mesh mesh = new()
        {
            name = a_record.name,
            indexFormat = vertices.Length > ushort.MaxValue ? IndexFormat.UInt32 : IndexFormat.UInt16,
            vertices = vertices,
            normals = a_file.Read<Vector3>(a_record.normals),
            // 輪郭線の面を押し出す向きは、接線に入れる。骨と一緒に回るのは、位置・法線・接線だけなので
            tangents = Array.ConvertAll(a_file.Read<Vector3>(a_record.outward), way => new Vector4(way.x, way.y, way.z, 1f)),
            uv = a_file.Read<Vector2>(a_record.uvs),
            uv2 = a_file.Read<Vector2>(a_record.shadeLine),
            boneWeights = BuildWeights(a_file.Read<int>(a_record.bones), a_file.Read<float>(a_record.weights)),
            bindposes = a_bindPoses,
            subMeshCount = a_record.parts.Length,
        };
        for (int i = 0; i < a_record.parts.Length; i++)
        {
            mesh.SetIndices(a_file.Read<int>(a_record.parts[i].indices), MeshTopology.Triangles, i);
        }
        foreach (CraftShape shape in a_record.shapes)
        {
            Vector3[] moves = new Vector3[vertices.Length];
            int[] moving = a_file.Read<int>(shape.vertices);
            Vector3[] amounts = a_file.Read<Vector3>(shape.moves);
            for (int i = 0; i < moving.Length; i++)
            {
                moves[moving[i]] = amounts[i];
            }
            // 法線は変えない。顔の影は、丸い頭の向きで付けてあり、表情で変わると影がちらつく
            mesh.AddBlendShapeFrame(shape.name, FULL_SHAPE, moves, null, null);
        }
        return mesh;
    }

    private static BoneWeight[] BuildWeights(int[] a_bones, float[] a_weights)
    {
        BoneWeight[] all = new BoneWeight[a_bones.Length / BONES_PER_VERTEX];
        for (int i = 0; i < all.Length; i++)
        {
            int at = i * BONES_PER_VERTEX;
            all[i] = new BoneWeight
            {
                boneIndex0 = a_bones[at], boneIndex1 = a_bones[at + 1], boneIndex2 = a_bones[at + 2], boneIndex3 = a_bones[at + 3],
                weight0 = a_weights[at], weight1 = a_weights[at + 1], weight2 = a_weights[at + 2], weight3 = a_weights[at + 3],
            };
        }
        return all;
    }

    /// <summary>材質を作る。a_load は、絵の場所(.craftchar のあるフォルダから)から絵を読む</summary>
    public static Material BuildMaterial(CraftMaterial a_record, Func<string, Texture2D> a_load)
    {
        string path = ShaderOf(a_record);
        Shader shader = AssetDatabase.LoadAssetAtPath<Shader>(path);
        if (shader == null)
        {
            throw new InvalidOperationException($"シェーダー {path} が無い。Tools/CraftTools/unity/Character/Shaders を {SHADER_DIR} へコピーしてから、このファイルを取り込み直す");
        }
        Material material = new(shader) { name = a_record.name };
        switch (a_record.kind)
        {
            case "toon":
                material.SetTexture("_BaseMap", a_load(a_record.@base));
                if (a_record.shadeMap != "")
                {
                    material.SetTexture("_ShadeMap", a_load(a_record.shadeMap));
                }
                material.SetColor("_ShadeColor", ToColor(a_record.shadeColor));
                material.SetFloat("_ShadeEdge", a_record.edge);
                material.SetFloat("_ShadeSoft", a_record.soft);
                material.SetFloat("_Painted", a_record.painted ? 1f : 0f);
                if (a_record.flush != "")
                {
                    material.SetColor("_FlushColor", ToColor(a_record.flush));
                }
                if (a_record.rim)
                {
                    material.SetColor("_RimColor", ToColor(a_record.rimColor));
                    material.SetFloat("_RimWidth", a_record.rimWidth);
                    material.SetFloat("_RimFrom", a_record.rimFrom);
                    material.SetFloat("_RimSoft", a_record.rimSoft);
                    material.SetFloat("_RimSolid", a_record.rimSolid);
                    material.SetFloat("_RimLine", a_record.rimLine);
                }
                break;
            case "outline":
                material.SetColor("_LineColor", ToColor(a_record.color));
                material.SetFloat("_Width", a_record.width);
                break;
            case "veil":
                Color color = ToColor(a_record.color);
                color.a = a_record.amount;
                material.SetColor("_VeilColor", color);
                material.SetFloat("_Reach", a_record.reach);
                break;
        }
        return material;
    }

    private static Color ToColor(string a_code)
    {
        return ColorUtility.TryParseHtmlString(a_code, out Color color) ? color : throw new ArgumentException($"色の書き方 {a_code} が読めない");
    }
}
