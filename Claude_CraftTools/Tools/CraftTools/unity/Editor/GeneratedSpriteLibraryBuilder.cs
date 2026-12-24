using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

/// <summary>
/// sprites.json と取り込み済みのコマから、実行中に使うシート一覧(SpriteSheetLibrary)を作る。
/// 絵が取り込まれるたびに自動で作り直すので、絵を足しても一覧を手で直す必要はない。
/// </summary>
public class GeneratedSpriteLibraryBuilder : AssetPostprocessor
{
    private const string MENU_PATH = "Tools/CraftTools/Rebuild Sprite Library";

    private static bool _isQueued;

    private static void OnPostprocessAllAssets(string[] a_imported, string[] a_deleted, string[] a_moved, string[] a_movedFrom)
    {
        bool touchesGenerated = a_imported.Concat(a_deleted).Concat(a_moved).Concat(a_movedFrom)
            .Any(p => p.StartsWith(GeneratedSpriteSettings.GENERATED_DIR));
        if (!touchesGenerated || _isQueued) return;

        // 取り込みの途中でアセットを書き換えると、取り込みのやり直しが連鎖しうるため、終わってから一度だけ作る
        _isQueued = true;
        EditorApplication.delayCall += () =>
        {
            _isQueued = false;
            Build();
        };
    }

    [MenuItem(MENU_PATH)]
    public static void Build()
    {
        if (!GeneratedSheetList.Exists)
        {
            Debug.LogWarning($"{GeneratedSpriteSettings.SHEET_LIST_PATH} が無いので、シート一覧を作っていない。build.py を --only なしで実行する");
            return;
        }

        var sheets = new List<SpriteSheetLibrary.Sheet>();
        var missing = new List<string>();
        foreach (GeneratedSheetDef def in GeneratedSheetList.All)
        {
            Sprite[] sprites = CollectFrames(def);
            if (sprites == null)
            {
                missing.Add(def.name);
                continue;
            }
            sheets.Add(new SpriteSheetLibrary.Sheet(def.name, sprites, def.frames, def.rows, def.rowAngles, def.fps, def.loop));
        }

        SpriteSheetLibrary library = LoadOrCreateLibrary();
        library.SetSheets(sheets);
        EditorUtility.SetDirty(library);
        AssetDatabase.SaveAssetIfDirty(library);

        if (missing.Count > 0)
        {
            // 取り込みの途中で呼ばれた場合は、残りの取り込みが終わったときにもう一度作られる
            Debug.LogWarning($"{nameof(GeneratedSpriteLibraryBuilder)}: コマが揃っていないシートを外した({missing.Count}件): {string.Join(", ", missing)}");
        }
    }

    /// <summary>コマを sprites.json の並び(行ごと、左から)で返す。足りなければ null</summary>
    private static Sprite[] CollectFrames(GeneratedSheetDef a_def)
    {
        Dictionary<string, Sprite> byName = AssetDatabase.LoadAllAssetsAtPath(GeneratedSpriteSettings.GENERATED_DIR + a_def.file)
            .OfType<Sprite>()
            .ToDictionary(s => s.name);

        var frames = new Sprite[a_def.frames * a_def.rows];
        for (int i = 0; i < frames.Length; i++)
        {
            if (!byName.TryGetValue(GeneratedSpriteImporter.FrameName(a_def, i), out frames[i])) return null;
        }
        return frames;
    }

    // 一覧はシーンやプレハブから参照されるので、作り直しても同じアセット(同じ GUID)を使い続ける
    private static SpriteSheetLibrary LoadOrCreateLibrary()
    {
        var library = AssetDatabase.LoadAssetAtPath<SpriteSheetLibrary>(GeneratedSpriteSettings.LIBRARY_PATH);
        if (library != null) return library;

        library = ScriptableObject.CreateInstance<SpriteSheetLibrary>();
        Directory.CreateDirectory(Path.GetDirectoryName(GeneratedSpriteSettings.LIBRARY_PATH));
        AssetDatabase.CreateAsset(library, GeneratedSpriteSettings.LIBRARY_PATH);
        return library;
    }
}
