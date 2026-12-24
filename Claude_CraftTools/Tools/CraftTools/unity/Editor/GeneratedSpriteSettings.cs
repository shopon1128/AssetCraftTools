/// <summary>
/// craft-sprite の絵の取り込みで、プロジェクトごとに変える値。
/// 処理(GeneratedSpriteImporter など)に手を入れずに済むよう、ここにまとめる。
/// </summary>
internal static class GeneratedSpriteSettings
{
    /// <summary>build.py の出力先。この下の PNG だけを扱う(最後の / まで書く)</summary>
    public const string GENERATED_DIR = "Assets/Sprites/Generated/";
    public const string SHEET_LIST_PATH = GENERATED_DIR + "sprites.json";

    /// <summary>実行中に使うシート一覧(SpriteSheetLibrary)の置き場所。無ければ作る</summary>
    public const string LIBRARY_PATH = "Assets/Data/SpriteSheetLibrary.asset";

    /// <summary>
    /// 1ユニットの画素数。sprite_defs.py の冒頭に書いた「1マスの画素数」に合わせる。変えると全部の絵の大きさが変わる
    /// (MagicDungeon は 1マス = 48px で 48、HoutiDungeon は 32)
    /// </summary>
    public const float PIXELS_PER_UNIT = 32f;

    /// <summary>シートの幅・高さの上限。超えると Unity が縮小し、コマの境目がずれる。上限なので、小さい絵は変わらない</summary>
    public const int MAX_TEXTURE_SIZE = 8192;

    /// <summary>
    /// 上の値か GeneratedSpriteImporter の処理を変えたら 1 上げる。
    /// 上げないと、取り込み済みの絵に新しい設定が反映されない(Unity は版が変わったときだけ取り込み直す)
    /// </summary>
    public const uint PROCESSOR_VERSION = 1;
}
