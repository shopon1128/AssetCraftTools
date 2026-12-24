using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.U2D.Sprites;
using UnityEngine;

/// <summary>
/// craft-sprite が書き出した絵を、取り込むたびに sprites.json のとおりのドット絵のスプライトにする。
/// 手で Inspector を直す方式にしないのは、絵を作り直すたびに全部の絵を直す手間と、直し漏れを無くすため。
/// コマは絵の範囲に詰めずに、書き出したコマの大きさのまま切る(詰めると、コマごとに足元がずれてキャラが揺れる)。
/// </summary>
public class GeneratedSpriteImporter : AssetPostprocessor
{
    public override uint GetVersion() => GeneratedSpriteSettings.PROCESSOR_VERSION;

    private void OnPreprocessTexture()
    {
        if (!assetPath.StartsWith(GeneratedSpriteSettings.GENERATED_DIR)) return;

        // sprites.json だけが変わったときも、コマの切り方を取り込み直すため
        context.DependsOnSourceAsset(GeneratedSpriteSettings.SHEET_LIST_PATH);

        var importer = (TextureImporter)assetImporter;
        ApplyPixelArtSettings(importer);

        string relPath = assetPath.Substring(GeneratedSpriteSettings.GENERATED_DIR.Length);
        if (!GeneratedSheetList.TryGetByFile(relPath, out GeneratedSheetDef sheet))
        {
            Debug.LogWarning($"{assetPath} が {GeneratedSpriteSettings.SHEET_LIST_PATH} に無いので、コマに切り分けていない。build.py を --only なしで実行すると一覧が書かれる");
            return;
        }
        if (!MatchesSheet(importer, sheet)) return;

        importer.spriteImportMode = SpriteImportMode.Multiple;
        // 切り方は Multiple にした後で決める。データの窓口は、作った時点の取り込みモードを覚えるため
        SliceIntoFrames(sheet);
    }

    private static void ApplyPixelArtSettings(TextureImporter a_importer)
    {
        a_importer.textureType = TextureImporterType.Sprite;
        // 外で作った PNG を guid だけの meta で取り込むと、キューブマップ扱いになりスプライトが作られなかったため明示する
        a_importer.textureShape = TextureImporterShape.Texture2D;
        a_importer.spritePixelsPerUnit = GeneratedSpriteSettings.PIXELS_PER_UNIT;
        // ドット絵の画素をぼかさず、色をずらさないため
        a_importer.filterMode = FilterMode.Point;
        a_importer.textureCompression = TextureImporterCompression.Uncompressed;
        a_importer.mipmapEnabled = false;
        a_importer.wrapMode = TextureWrapMode.Clamp;
        a_importer.maxTextureSize = GeneratedSpriteSettings.MAX_TEXTURE_SIZE;
    }

    /// <summary>
    /// PNG の大きさが一覧のコマ割りと合い、縮小もされないか。
    /// 合わないまま切ると、エラーも出ずにずれたコマができる(build.py --only は一覧を書き直さないので、コマ数を変えると起きる)
    /// </summary>
    private bool MatchesSheet(TextureImporter a_importer, GeneratedSheetDef a_sheet)
    {
        a_importer.GetSourceTextureWidthAndHeight(out int width, out int height);
        if (width != a_sheet.TextureWidth || height != a_sheet.TextureHeight)
        {
            Debug.LogError($"{assetPath} は {width}×{height} だが、一覧では {a_sheet.TextureWidth}×{a_sheet.TextureHeight}。build.py を --only なしで実行して、一覧を書き直す");
            return false;
        }
        if (Mathf.Max(width, height) > GeneratedSpriteSettings.MAX_TEXTURE_SIZE)
        {
            Debug.LogError($"{assetPath} は {width}×{height} で、上限の {GeneratedSpriteSettings.MAX_TEXTURE_SIZE} を超えるので縮小される。{nameof(GeneratedSpriteSettings)} の上限を上げるか、シートを分ける");
            return false;
        }
        return true;
    }

    /// <summary>
    /// シートを格子で切り、足元を pivot に合わせる。
    /// 同じ名前のコマは前と同じ ID を使い、シーンやプレハブからの参照が切れないようにする。
    /// </summary>
    private void SliceIntoFrames(GeneratedSheetDef a_sheet)
    {
        var factory = new SpriteDataProviderFactories();
        factory.Init();
        ISpriteEditorDataProvider provider = factory.GetSpriteEditorDataProviderFromObject(assetImporter);
        provider.InitSpriteEditorDataProvider();

        Dictionary<string, GUID> oldIds = provider.GetSpriteRects()
            .GroupBy(r => r.name)
            .ToDictionary(g => g.Key, g => g.First().spriteID);

        var rects = new List<SpriteRect>();
        for (int row = 0; row < a_sheet.rows; row++)
        {
            for (int col = 0; col < a_sheet.frames; col++)
            {
                string name = FrameName(a_sheet, row * a_sheet.frames + col);
                rects.Add(new SpriteRect
                {
                    name = name,
                    spriteID = oldIds.TryGetValue(name, out GUID id) ? id : MakeStableId(name),
                    // テクスチャの座標は左下が原点なので、上の行ほど y が大きい
                    rect = new Rect(
                        col * a_sheet.frameWidth,
                        a_sheet.TextureHeight - (row + 1) * a_sheet.frameHeight,
                        a_sheet.frameWidth,
                        a_sheet.frameHeight),
                    alignment = SpriteAlignment.Custom,
                    pivot = a_sheet.UnityPivot,
                });
            }
        }
        provider.SetSpriteRects(rects.ToArray());

        var nameIdProvider = provider.GetDataProvider<ISpriteNameFileIdDataProvider>();
        nameIdProvider.SetNameFileIdPairs(rects.Select(r => new SpriteNameFileIdPair(r.name, r.spriteID)));

        provider.Apply();
    }

    /// <summary>
    /// コマの名前。Unity の格子切りと同じ「ファイル名_番号」(左上から行ごとに数える)にする。
    /// GeneratedSpriteLibraryBuilder もこの名前でコマを探す
    /// </summary>
    internal static string FrameName(GeneratedSheetDef a_sheet, int a_index) => $"{Path.GetFileNameWithoutExtension(a_sheet.file)}_{a_index}";

    // meta を消して取り込み直しても同じ ID になるよう、乱数ではなくパスと名前から決める
    private GUID MakeStableId(string a_spriteName)
    {
        return new GUID(Hash128.Compute(assetPath + "/" + a_spriteName).ToString());
    }
}
