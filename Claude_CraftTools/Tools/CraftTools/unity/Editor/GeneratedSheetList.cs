using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEngine;

/// <summary>
/// craft-sprite が絵と一緒に書き出す sprites.json(シートごとのコマ割り・足元・fps)を読む。
/// 取り込み設定(GeneratedSpriteImporter)とシート一覧の作成(GeneratedSpriteLibraryBuilder)で同じ読み方を使うため、ここにまとめる。
/// </summary>
internal static class GeneratedSheetList
{
    private static List<GeneratedSheetDef> _sheets;
    private static Dictionary<string, GeneratedSheetDef> _sheetsByFile;
    private static DateTime _writeTime;

    /// <summary>sprites.json があるか。build.py を --only だけで使っていると、まだ無いことがある</summary>
    public static bool Exists => File.Exists(GeneratedSpriteSettings.SHEET_LIST_PATH);

    /// <summary>全シート(sprites.json の並び順)。sprites.json があるときだけ呼ぶ</summary>
    public static IReadOnlyList<GeneratedSheetDef> All
    {
        get
        {
            Reload();
            return _sheets;
        }
    }

    /// <summary>出力先から見たファイルのパス("Characters/Player/idle.png")でシートを引く。sprites.json が無ければ見つからない扱い</summary>
    public static bool TryGetByFile(string a_relPath, out GeneratedSheetDef a_sheet)
    {
        a_sheet = null;
        if (!Exists) return false;

        Reload();
        return _sheetsByFile.TryGetValue(a_relPath, out a_sheet);
    }

    // 絵1枚の取り込みごとに読み直さないよう、ファイルが変わったときだけ読む
    private static void Reload()
    {
        DateTime writeTime = File.GetLastWriteTimeUtc(GeneratedSpriteSettings.SHEET_LIST_PATH);
        if (_sheets != null && writeTime == _writeTime) return;

        var list = JsonUtility.FromJson<SheetListJson>(File.ReadAllText(GeneratedSpriteSettings.SHEET_LIST_PATH));
        _sheets = list.sheets.ToList();
        _sheetsByFile = _sheets.ToDictionary(s => s.file);
        _writeTime = writeTime;
    }

    [Serializable]
    private class SheetListJson
    {
        public GeneratedSheetDef[] sheets;
    }
}

/// <summary>
/// sprites.json の1シート分のうち、Unity 側で使う項目だけ(ほかの項目は読み捨てる)。
/// 定義の meta で足した値(castPoints・phaseNames など)を使うときは、同じ名前のフィールドをここに足す(実行中まで渡す手順は unity/README.md)。
/// JsonUtility はフィールド名で読むので、このクラスだけ命名規則の _ を付けない。
/// </summary>
[Serializable]
internal class GeneratedSheetDef
{
    public string name;
    public string file;
    public int frameWidth;
    public int frameHeight;
    public int frames;
    public int rows;
    public float[] rowAngles;
    public float[] pivot;
    public float fps;
    public bool loop;

    public int TextureWidth => frameWidth * frames;
    public int TextureHeight => frameHeight * rows;

    /// <summary>sprites.json の pivot は左上が原点・下が正の画素。Unity は左下が原点・上が正の割合</summary>
    public Vector2 UnityPivot => new Vector2(pivot[0] / frameWidth, 1f - pivot[1] / frameHeight);
}
