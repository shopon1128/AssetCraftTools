using System.IO;
using UnityEditor;
using UnityEngine;

/// <summary>.craftchar と一緒に書き出された絵(となりの Textures フォルダ)の、取り込みの設定をそろえる</summary>
public class CraftCharacterPictures : AssetPostprocessor
{
    private const string FOLDER = "Textures";
    private const int MAX_SIZE = 4096;     // 服の絵の1辺。これより小さくすると、縫い目や細い線がぼやける
    private const int PALETTE_SIZE = 128;  // 大きさがこれ以下の絵は、単色の部品の色を並べただけの物
    private const int ANISO_LEVEL = 4;

    /// <summary>下の処理を変えたら 1 上げる。上げないと、取り込み済みの絵に反映されない</summary>
    private const uint PROCESSOR_VERSION = 1;

    public override uint GetVersion() => PROCESSOR_VERSION;

    private void OnPreprocessTexture()
    {
        string folder = Path.GetDirectoryName(assetPath);
        if (Path.GetFileName(folder) != FOLDER || Directory.GetFiles(Path.GetDirectoryName(folder), "*.craftchar").Length == 0) return;

        TextureImporter importer = (TextureImporter)assetImporter;
        importer.sRGBTexture = true;
        importer.alphaIsTransparency = false;          // 透明度には、影や頬の赤みの割合が入っている。透けの指定として扱わせない
        importer.wrapMode = TextureWrapMode.Repeat;    // 髪と首の絵は、端から反対の端へ続けて使う
        importer.npotScale = TextureImporterNPOTScale.None; // 2のべき乗へ引き伸ばすと、色を並べた絵の色が混ざる
        importer.maxTextureSize = MAX_SIZE;
        importer.textureCompression = TextureImporterCompression.CompressedHQ;
        importer.anisoLevel = ANISO_LEVEL;
        importer.GetSourceTextureWidthAndHeight(out int width, out int height);
        if (Mathf.Max(width, height) > PALETTE_SIZE) return;

        // 色を並べた絵は、となりの色と混ざらないようにする
        importer.filterMode = FilterMode.Point;
        importer.mipmapEnabled = false;
        importer.textureCompression = TextureImporterCompression.Uncompressed;
    }
}
