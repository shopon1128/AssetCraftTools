using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem.UI;
using UnityEngine.UI;

/// <summary>
/// 確認用の画面の、文字とつまみを組む。キャラクターを隠さないよう、左右の端に、枠を付けず文字だけで並べる
/// </summary>
public class CharacterViewerPanel
{
    private static readonly Color TEXT_COLOR = new Color32(0x2B, 0x2B, 0x48, 0xFF);
    private static readonly Color SOFT_COLOR = new Color32(0x5F, 0x60, 0x87, 0xFF);  // 見出しと説明
    private static readonly Color MARK_COLOR = new Color32(0x5A, 0x62, 0xA8, 0xFF);  // 選んだ印とつまみ
    private static readonly Color GROOVE_COLOR = new Color32(0x7F, 0x81, 0xAA, 0xFF);
    private static readonly Vector2 SCREEN = new(1920f, 1080f); // 下の大きさは、この画面での画素数
    private const float MARGIN = 72f;
    private const float COLUMN_WIDTH = 220f;
    private const float SECTION_GAP = 28f;
    private const float ROW_HEIGHT = 40f;
    private const float LABEL_LEFT = 30f;    // 印の分だけ、項目の文字を右へ寄せる
    private const float KEY_WIDTH = 116f;    // 操作の名前の幅。説明の頭をそろえる
    private const int TEXT_SIZE = 26;
    private const int SMALL_SIZE = 20;
    private const float MARK_SIZE = 13f;
    private const float KNOB_SIZE = 20f;
    private const float DIAMOND_SLIM = 0.62f; // ひし形の、縦に対する横の比

    private readonly Font _font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf"); // 日本語は、OS のフォントで補われる

    public GameObject Root { get; }
    public RawImage Board { get; }
    public Toggle Item { get; }
    public ToggleGroup MotionList { get; }
    public ToggleGroup FocusList { get; }
    public ToggleGroup LightList { get; }
    public ToggleGroup FaceList { get; }
    public Slider Wind { get; }
    public Slider Strength { get; }

    public CharacterViewerPanel()
    {
        Root = new GameObject("Viewer", typeof(Canvas), typeof(CanvasScaler), typeof(GraphicRaycaster));
        Root.GetComponent<Canvas>().renderMode = RenderMode.ScreenSpaceOverlay;
        CanvasScaler scaler = Root.GetComponent<CanvasScaler>();
        scaler.uiScaleMode = CanvasScaler.ScaleMode.ScaleWithScreenSize;
        scaler.referenceResolution = SCREEN;
        scaler.matchWidthOrHeight = 0.5f;
        _ = new GameObject("EventSystem", typeof(EventSystem), typeof(InputSystemUIInputModule));

        // キャラクターの絵を見せる板。文字の後ろになるよう、最初に置く
        Board = Stretch(Box("Board", Root.transform)).gameObject.AddComponent<RawImage>();
        Board.raycastTarget = false;
        Board.enabled = false; // 再生するまでは絵が無く、真っ白な板になるので

        Transform left = Column("Left", 0f);
        MotionList = List("動き", left);
        FocusList = List("見る所", left);
        LightList = List("光", left);
        Wind = Dial("風", left, 0f);
        Transform right = Column("Right", 1f);
        FaceList = List("表情", right);
        Strength = Dial("表情の強さ", right, 1f);
        Guide(("左ドラッグ", "見る向き"), ("右ドラッグ", "体の向き"), ("ホイール", "近さ"));
        Item = BuildItem();
    }

    /// <summary>画面の左端(a_side が 0)か右端(1)に、上から並べる列</summary>
    private Transform Column(string a_name, float a_side)
    {
        RectTransform column = Box(a_name, Root.transform);
        column.anchorMin = column.anchorMax = column.pivot = new Vector2(a_side, 1f);
        column.anchoredPosition = new Vector2(Mathf.Lerp(MARGIN, -MARGIN, a_side), -MARGIN);
        column.sizeDelta = new Vector2(COLUMN_WIDTH, 0f);
        Stack<VerticalLayoutGroup>(column, SECTION_GAP);
        column.gameObject.AddComponent<ContentSizeFitter>().verticalFit = ContentSizeFitter.FitMode.PreferredSize;
        return column;
    }

    /// <summary>見出しの付いた、1つだけ選ぶ一覧</summary>
    private ToggleGroup List(string a_title, Transform a_column)
    {
        RectTransform rows = Box("List", Section(a_title, a_column));
        Stack<VerticalLayoutGroup>(rows, 0f);
        return rows.gameObject.AddComponent<ToggleGroup>();
    }

    /// <summary>見出しの付いた、0〜1 のつまみ</summary>
    private Slider Dial(string a_title, Transform a_column, float a_value)
    {
        RectTransform box = Row("Slider", Section(a_title, a_column));
        box.gameObject.AddComponent<Image>().color = Color.clear; // 細い線の上でなくても、つまめるようにする
        RectTransform groove = Line("Groove", box, GROOVE_COLOR);
        RectTransform fill = Line("Fill", groove, MARK_COLOR);
        RectTransform knob = Stretch(Box("Knob", box));
        Slider slider = box.gameObject.AddComponent<Slider>();
        slider.fillRect = fill;
        slider.handleRect = knob;
        slider.value = a_value;
        Tint(slider, Diamond(knob, KNOB_SIZE), MARK_COLOR, TEXT_COLOR);
        return slider;
    }

    /// <summary>一覧の項目のひな形</summary>
    private Toggle BuildItem()
    {
        RectTransform row = Row("Item", Root.transform);
        Toggle item = row.gameObject.AddComponent<Toggle>();
        Image mark = Diamond(row, MARK_SIZE);
        mark.color = MARK_COLOR;
        RectTransform squeeze = (RectTransform)mark.transform.parent;
        squeeze.anchorMin = squeeze.anchorMax = new Vector2(0f, 0.5f);
        squeeze.anchoredPosition = new Vector2(MARK_SIZE / 2f, 0f);
        item.graphic = mark;

        Text label = Label("Label", row, "", TEXT_SIZE, Color.white);
        label.raycastTarget = true; // 文字の行の全体を、押せる所にする
        Stretch(label.rectTransform).offsetMin = new Vector2(LABEL_LEFT, 0f);
        Tint(item, label, TEXT_COLOR, MARK_COLOR);
        row.gameObject.SetActive(false);
        return item;
    }

    /// <summary>左下に並べる、操作の説明(まん中の下に置くと、上半身や顔を近くで見るときに、キャラクターに重なる)</summary>
    private void Guide(params (string key, string effect)[] a_rows)
    {
        RectTransform rows = Box("Guide", Root.transform);
        rows.anchorMin = rows.anchorMax = rows.pivot = Vector2.zero;
        rows.anchoredPosition = new Vector2(MARGIN, MARGIN);
        rows.sizeDelta = new Vector2(COLUMN_WIDTH, 0f);
        Stack<VerticalLayoutGroup>(rows, SMALL_SIZE / 2f);
        rows.gameObject.AddComponent<ContentSizeFitter>().verticalFit = ContentSizeFitter.FitMode.PreferredSize;
        foreach ((string key, string effect) in a_rows)
        {
            RectTransform row = Box(effect, rows);
            Stack<HorizontalLayoutGroup>(row, 0f);
            Label("Key", row, key, SMALL_SIZE, TEXT_COLOR).gameObject.AddComponent<LayoutElement>().preferredWidth = KEY_WIDTH;
            Label("Effect", row, effect, SMALL_SIZE, SOFT_COLOR);
        }
    }

    private Transform Section(string a_title, Transform a_column)
    {
        RectTransform section = Box(a_title, a_column);
        Stack<VerticalLayoutGroup>(section, 0f);
        Label("Title", section, a_title, SMALL_SIZE, SOFT_COLOR);
        return section;
    }

    private Text Label(string a_name, Transform a_parent, string a_text, int a_size, Color a_color)
    {
        Text label = Box(a_name, a_parent).gameObject.AddComponent<Text>();
        label.font = _font;
        label.fontSize = a_size;
        label.color = a_color;
        label.text = a_text;
        label.alignment = TextAnchor.MiddleLeft;
        label.horizontalOverflow = HorizontalWrapMode.Overflow;
        label.verticalOverflow = VerticalWrapMode.Overflow;
        label.raycastTarget = false;
        return label;
    }

    /// <summary>ひし形の印。手本のレイの、髪飾りと背中の紋の形</summary>
    private static Image Diamond(Transform a_parent, float a_size)
    {
        RectTransform squeeze = Box("Diamond", a_parent);
        squeeze.localScale = new Vector3(DIAMOND_SLIM, 1f, 1f);
        RectTransform square = Box("Square", squeeze);
        square.sizeDelta = Vector2.one * a_size;
        square.localRotation = Quaternion.Euler(0f, 0f, 45f);
        Image image = square.gameObject.AddComponent<Image>();
        image.raycastTarget = false;
        return image;
    }

    /// <summary>横いっぱいの細い線</summary>
    private static RectTransform Line(string a_name, Transform a_parent, Color a_color)
    {
        RectTransform line = Box(a_name, a_parent);
        line.anchorMin = new Vector2(0f, 0.5f);
        line.anchorMax = new Vector2(1f, 0.5f);
        line.sizeDelta = new Vector2(0f, 2f);
        Image image = line.gameObject.AddComponent<Image>();
        image.color = a_color;
        image.raycastTarget = false;
        return line;
    }

    /// <summary>色を、ふだんの色と、指した・選んだときの色で切り替える(部品の色は白にしておき、掛け合わせる)</summary>
    private static void Tint(Selectable a_part, Graphic a_graphic, Color a_normal, Color a_focused)
    {
        a_graphic.color = Color.white;
        a_part.targetGraphic = a_graphic;
        ColorBlock colors = ColorBlock.defaultColorBlock;
        colors.normalColor = a_normal;
        colors.highlightedColor = colors.pressedColor = colors.selectedColor = a_focused;
        a_part.colors = colors;
    }

    private static RectTransform Row(string a_name, Transform a_parent)
    {
        RectTransform row = Box(a_name, a_parent);
        row.gameObject.AddComponent<LayoutElement>().preferredHeight = ROW_HEIGHT;
        return row;
    }

    private static void Stack<T>(RectTransform a_box, float a_gap) where T : HorizontalOrVerticalLayoutGroup
    {
        T layout = a_box.gameObject.AddComponent<T>();
        layout.spacing = a_gap;
        layout.childControlWidth = layout.childControlHeight = true;
        layout.childForceExpandHeight = false;
        layout.childForceExpandWidth = layout is VerticalLayoutGroup;
    }

    private static RectTransform Stretch(RectTransform a_box)
    {
        a_box.anchorMin = Vector2.zero;
        a_box.anchorMax = Vector2.one;
        a_box.offsetMin = a_box.offsetMax = Vector2.zero;
        return a_box;
    }

    private static RectTransform Box(string a_name, Transform a_parent)
    {
        RectTransform box = new GameObject(a_name, typeof(RectTransform)).GetComponent<RectTransform>();
        box.SetParent(a_parent, false);
        box.sizeDelta = Vector2.zero;
        return box;
    }
}
