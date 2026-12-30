using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.AssetImporters;
using UnityEngine;

/// <summary>
/// 書き出しの道具(Tools/CraftTools/anime/export.py)が作ったキャラクター(.craftchar)を取り込む。
/// 骨・Avatar・メッシュ・材質・動き・揺れ物・表情をそろえた、そのままシーンに置けるモデルになる
/// </summary>
[ScriptedImporter(VERSION, "craftchar")]
public class CraftCharacterImporter : ScriptedImporter
{
    private const int VERSION = 1;           // 取り込みの処理を変えたら 1 上げる。上げないと、取り込み済みの物に反映されない
    private const float BOUNDS_SCALE = 1.5f; // 描くかどうかの判定に使う箱の1辺(身長に対する比)。腕を広げた形や、舞い上がった布まで入る大きさ

    /// <summary>
    /// 取り込みの前に、材質が使うシェーダーと絵を知らせる(Unity が名前で探して呼ぶ)。
    /// 知らせないと、同じ回に取り込まれた物をまだ読めず、初めて置いたときの取り込みが止まる
    /// </summary>
    private static string[] GatherDependenciesFromSourceFile(string a_path)
    {
        return new CraftCharacterFile(a_path).Record.materials
            .SelectMany(material => CraftCharacterLooks.PicturesOf(material).Select(picture => Beside(a_path, picture)).Append(CraftCharacterLooks.ShaderOf(material)))
            .Distinct().ToArray();
    }

    public override void OnImportAsset(AssetImportContext a_context)
    {
        CraftCharacterFile file = new(a_context.assetPath);
        CraftCharacterRecord record = file.Record;
        GameObject root = new(record.name);
        a_context.AddObjectToAsset("root", root);
        a_context.SetMainObject(root);

        CraftCharacterSkeleton skeleton = new(file, root);
        Avatar avatar = skeleton.BuildAvatar(file.Read<Quaternion>(record.bones.tPose));
        avatar.name = record.name + "Avatar";
        a_context.AddObjectToAsset("avatar", avatar);
        root.AddComponent<Animator>().avatar = avatar;

        using (HumanPoseHandler handler = new(avatar, root.transform))
        {
            foreach (CraftClip clip in record.clips)
            {
                a_context.AddObjectToAsset("clip " + clip.name, CraftCharacterMotions.Build(file, clip, skeleton, handler));
            }
        }

        Material[] materials = Array.ConvertAll(record.materials, material => CraftCharacterLooks.BuildMaterial(material, path => LoadPicture(Beside(a_context.assetPath, path))));
        foreach (Material material in materials)
        {
            a_context.AddObjectToAsset("material " + material.name, material);
        }
        SkinnedMeshRenderer[] renderers = Array.ConvertAll(record.meshes, mesh => Dress(a_context, file, mesh, skeleton, materials));

        AddMovers(a_context, file, root, skeleton);
        AddFace(record, root, renderers);
    }

    /// <summary>メッシュを1つ、骨に付けて置く</summary>
    private static SkinnedMeshRenderer Dress(AssetImportContext a_context, CraftCharacterFile a_file, CraftMesh a_record, CraftCharacterSkeleton a_skeleton, Material[] a_materials)
    {
        Mesh mesh = CraftCharacterLooks.BuildMesh(a_file, a_record, Array.ConvertAll(a_skeleton.Heads, head => Matrix4x4.Translate(-head)));
        a_context.AddObjectToAsset("mesh " + mesh.name, mesh);

        // 骨と同じ名前(Head など)にすると、Avatar が骨を見分けられない
        GameObject holder = new($"{a_file.Record.name}_{a_record.name}");
        holder.transform.SetParent(((GameObject)a_context.mainObject).transform, false);
        SkinnedMeshRenderer renderer = holder.AddComponent<SkinnedMeshRenderer>();
        renderer.sharedMesh = mesh;
        renderer.sharedMaterials = Array.ConvertAll(a_record.parts, part => Array.Find(a_materials, material => material.name == part.material));
        renderer.bones = a_skeleton.Bones;
        renderer.rootBone = a_skeleton.Bones[0];
        renderer.quality = SkinQuality.Bone4; // 画質の設定で骨の数を減らすと、布の折れ目が崩れる
        float height = a_skeleton.Heads.Max(head => head.y);
        renderer.localBounds = new Bounds(Vector3.zero, Vector3.one * (height * BOUNDS_SCALE));
        return renderer;
    }

    /// <summary>動きのデータに入らない骨(補助の骨と揺れ物)を動かす部品を付ける</summary>
    private static void AddMovers(AssetImportContext a_context, CraftCharacterFile a_file, GameObject a_root, CraftCharacterSkeleton a_skeleton)
    {
        CraftCharacterRecord record = a_file.Record;
        a_root.AddComponent<HalfTurnBones>().Assign(Array.ConvertAll(record.bones.halves,
            half => new HalfTurnBones.Pair { Half = a_skeleton.Find(half.bone), Whole = a_skeleton.Find(half.of) }));

        SwayData data = SwayData.Create(record.sway, a_file.Read<int>(record.swayValues), a_skeleton.Heads[..a_skeleton.BodyCount], a_skeleton.Parents);
        data.name = "Sway";
        a_context.AddObjectToAsset("sway", data);
        a_root.AddComponent<SwayCloth>().Assign(data, a_skeleton.Bones[..a_skeleton.BodyCount], a_skeleton.Bones[a_skeleton.BodyCount..]);
    }

    private static void AddFace(CraftCharacterRecord a_record, GameObject a_root, SkinnedMeshRenderer[] a_renderers)
    {
        SkinnedMeshRenderer face = Array.Find(a_renderers, renderer => renderer.sharedMesh.blendShapeCount > 0);
        CraftMaterial skin = Array.Find(a_record.materials, material => !string.IsNullOrEmpty(material.flush));
        int slot = Array.FindIndex(face.sharedMaterials, material => material.name == skin.name);
        a_root.AddComponent<CharacterFace>().Assign(face, slot, a_record.face.expressions, a_record.face.lids);
    }

    /// <summary>.craftchar のあるフォルダから数えた場所を、プロジェクトの中での場所に直す</summary>
    private static string Beside(string a_character, string a_path) => Path.GetDirectoryName(a_character).Replace('\\', '/') + "/" + a_path;

    private static Texture2D LoadPicture(string a_path)
    {
        Texture2D picture = AssetDatabase.LoadAssetAtPath<Texture2D>(a_path);
        if (picture == null)
        {
            throw new FileNotFoundException($"貼る絵 {a_path} が無い。書き出しの道具で、もう一度書き出す");
        }
        return picture;
    }
}
