using System;
using System.Collections.Generic;
using UnityEngine;

/// <summary>
/// craft-sprite が書き出したシート全部の一覧(コマのスプライトと fps などの情報)。
/// 中身は Editor の GeneratedSpriteLibraryBuilder が sprites.json から自動で作るので、手で編集しない。
/// 実行中はシートを名前("Characters/Player/walk" など)で引く。
/// </summary>
public class SpriteSheetLibrary : ScriptableObject
{
    [Serializable]
    public class Sheet
    {
        [SerializeField] private string _name;
        [SerializeField] private Sprite[] _sprites;
        [SerializeField] private int _frames;
        [SerializeField] private int _rows;
        [SerializeField] private float[] _rowAngles;
        [SerializeField] private float _fps;
        [SerializeField] private bool _loop;

        public string Name => _name;
        public int Frames => _frames;
        public int Rows => _rows;
        public float Fps => _fps;
        public bool Loop => _loop;

        /// <summary>fps が 0 のシート(タイルや置物の1枚絵)は、時間で進まない</summary>
        public bool IsAnimated => _fps > 0f;

        /// <summary>1周の長さ(秒)。時間で進まないシートは 0</summary>
        public float Duration => IsAnimated ? _frames / _fps : 0f;

        public Sheet(string a_name, Sprite[] a_sprites, int a_frames, int a_rows, float[] a_rowAngles, float a_fps, bool a_loop)
        {
            _name = a_name;
            _sprites = a_sprites;
            _frames = a_frames;
            _rows = a_rows;
            _rowAngles = a_rowAngles ?? Array.Empty<float>();
            _fps = a_fps;
            _loop = a_loop;
        }

        public Sprite Get(int a_row, int a_frame)
        {
            int row = Mathf.Clamp(a_row, 0, _rows - 1);
            int frame = Mathf.Clamp(a_frame, 0, _frames - 1);
            return _sprites[row * _frames + frame];
        }

        /// <summary>
        /// 画面上の方向(y は上が正)に一番近い向きの行。向きの無いシートなら 0。
        /// 行数ではなく sprites.json の rowAngles で決めるのは、8行でも向きではないシート(タイル)や、16方向のシートがあるため。
        /// 長さ 0 の方向は東になるので、止まっているキャラでは最後に向いた方向を渡す
        /// </summary>
        public int RowFor(Vector2 a_dir)
        {
            // シートの角度は東が 0 で時計回り(画面の下が正)なので、y の符号を反転する
            float angle = Mathf.Atan2(-a_dir.y, a_dir.x) * Mathf.Rad2Deg;
            int nearest = 0;
            float nearestDiff = float.MaxValue;
            for (int row = 0; row < _rowAngles.Length; row++)
            {
                float diff = Mathf.Abs(Mathf.DeltaAngle(angle, _rowAngles[row]));
                if (diff >= nearestDiff) continue;

                nearest = row;
                nearestDiff = diff;
            }
            return nearest;
        }
    }

    [SerializeField] private List<Sheet> _sheets = new List<Sheet>();

    private Dictionary<string, Sheet> _byName;

    /// <summary>名前でシートを引く。無ければ null</summary>
    public Sheet Find(string a_name)
    {
        if (_byName == null)
        {
            _byName = new Dictionary<string, Sheet>();
            foreach (Sheet sheet in _sheets)
            {
                _byName[sheet.Name] = sheet;
            }
        }
        return _byName.TryGetValue(a_name, out Sheet found) ? found : null;
    }

    /// <summary>Editor の自動生成から中身を入れ替える</summary>
    public void SetSheets(List<Sheet> a_sheets)
    {
        _sheets = a_sheets;
        _byName = null;
    }
}
