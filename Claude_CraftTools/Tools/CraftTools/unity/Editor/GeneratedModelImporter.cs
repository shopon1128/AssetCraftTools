using System.Text.RegularExpressions;
using UnityEditor;
using UnityEngine;

/// <summary>
/// craft-model が書き出したモデルを取り込むとき、当たり判定用の粗い形(Col1, Col2, ...)を Collider に替える。
/// 手でプレハブに Collider を付けると、モデルを作り直すたびに付け直すことになるため。
/// </summary>
public class GeneratedModelImporter : AssetPostprocessor
{
    /// <summary>build.py の出力先。この下のモデルだけを扱う(最後の / まで書く)</summary>
    private const string GENERATED_DIR = "Assets/Models/Generated/";

    // 定義の側で MeshData("Col1", collision=True) と付けた名前。変えるときは mesh/checks.py の COLLISION_NAME_PATTERN も合わせる
    private static readonly Regex COLLISION_NAME = new(@"^Col\d+$");

    /// <summary>下の処理を変えたら 1 上げる。上げないと、取り込み済みのモデルに反映されない</summary>
    private const uint PROCESSOR_VERSION = 1;

    public override uint GetVersion() => PROCESSOR_VERSION;

    private void OnPostprocessModel(GameObject a_model)
    {
        if (!assetPath.StartsWith(GENERATED_DIR)) return;

        foreach (MeshFilter filter in a_model.GetComponentsInChildren<MeshFilter>())
        {
            if (!COLLISION_NAME.IsMatch(filter.name)) continue;

            MeshCollider collider = filter.gameObject.AddComponent<MeshCollider>();
            collider.sharedMesh = filter.sharedMesh;
            // Rigidbody の付いた物どうしの衝突と Collider.ClosestPoint は、凸の形でしか使えないため
            collider.convex = true;
            Object.DestroyImmediate(filter.GetComponent<MeshRenderer>());
            Object.DestroyImmediate(filter);
        }
    }
}
