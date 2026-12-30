using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Animations;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.UI;

/// <summary>
/// 取り込んだキャラクター(.craftchar)から、使い始めるための物を作る:
/// 動きを切り替える AnimatorController、それを付けたプレハブ、動きや表情を選んで眺めるシーン
/// </summary>
public static class CharacterViewerBuilder
{
    private const string MENU_PATH = "Assets/CraftTools/確認用のシーンを作る"; // Project ウィンドウで .craftchar を右クリックすると出る
    private const string PREFAB_DIR = "Assets/Prefabs";
    private const string SCENE_DIR = "Assets/Scenes";

    // 光は、確かめ用の絵(Tools/CraftTools/anime/stage.py の LIGHT_ANGLE)と同じく、見る人の左上から当てる
    private static readonly Vector3 LIGHT_FROM = new(0.205f, 0.530f, 0.823f);
    private static readonly Color BACK_COLOR = new Color32(0xE6, 0xE5, 0xF1, 0xFF);
    private static readonly Color FLOOR_COLOR = new Color32(0xDA, 0xD9, 0xEA, 0xFF);
    private static readonly Color FLOOR_SHADOW_COLOR = new Color32(0xBE, 0xBE, 0xD9, 0xFF);
    private const float FLOOR_SIZE = 3.6f;   // ここから下は、身長に対する比
    private const float EYE_FLOOR = 0.58f;   // カメラの高さの下限(腰のあたり)
    private const float FIELD_OF_VIEW = 22f; // せまくして、顔や手足が遠近でゆがまないようにする

    private static readonly (string label, float height, float distance)[] FOCUSES =
    {
        ("全身", 0.50f, 3.10f), ("上半身", 0.77f, 1.30f), ("顔", 0.895f, 0.62f), ("足もと", 0.16f, 1.20f),
    };

    [MenuItem(MENU_PATH, true)]
    private static bool CanBuild() => Path.GetExtension(AssetDatabase.GetAssetPath(Selection.activeObject)) == ".craftchar";

    [MenuItem(MENU_PATH)]
    private static void BuildSelected()
    {
        if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;

        Build(AssetDatabase.GetAssetPath(Selection.activeObject));
    }

    /// <summary>
    /// a_path の .craftchar から、AnimatorController・プレハブ・シーンを作り、そのシーンを開く。
    /// 動きを足した後や外した後は、シーンだけを消してもう一度呼ぶ。プレハブは、消すとゲームのシーンに置いた物まで外れるので、あればそのまま使う
    /// </summary>
    public static void Build(string a_path)
    {
        CraftCharacterFile file = new(a_path);
        CraftCharacterRecord record = file.Record;
        string scene = $"{SCENE_DIR}/{record.name}Viewer.unity";
        string extras = $"{SCENE_DIR}/{record.name}Viewer"; // シーンだけが使う材質など
        string prefab = $"{PREFAB_DIR}/{record.name}.prefab";
        string controller = Path.ChangeExtension(a_path, ".controller");
        // 作った後に手を入れたシーンを、うっかり上書きしない
        string[] existing = new[] { scene, extras }.Where(path => File.Exists(path) || Directory.Exists(path)).ToArray();
        if (existing.Length > 0)
        {
            throw new InvalidOperationException($"確認用のシーンがすでにある。作り直すなら、消してから実行する: {string.Join(", ", existing)}");
        }

        FitController(a_path, controller, record.clips.Select(clip => clip.name));
        if (!File.Exists(prefab))
        {
            BuildPrefab(a_path, prefab, controller);
        }
        CreateFolder(extras);
        BuildScene(file, prefab, scene, extras);
    }

    /// <summary>
    /// 定義から無くなった動きを外し、まだ入っていない動きを a_names の順に入れる
    /// (最初の1つが、始まったときの動きになる。取り込んだ物から集めた順は、書いた順と違う)
    /// </summary>
    private static void FitController(string a_path, string a_controller, IEnumerable<string> a_names)
    {
        AnimatorController controller = File.Exists(a_controller)
            ? AssetDatabase.LoadAssetAtPath<AnimatorController>(a_controller) : AnimatorController.CreateAnimatorControllerAtPath(a_controller);
        AnimatorStateMachine machine = controller.layers[0].stateMachine;
        foreach (AnimatorState state in machine.states.Select(one => one.state).Where(HasLostMotion))
        {
            machine.RemoveState(state);
        }
        Dictionary<string, AnimationClip> clips = AssetDatabase.LoadAllAssetsAtPath(a_path).OfType<AnimationClip>().ToDictionary(clip => clip.name);
        foreach (string name in a_names.Except(machine.states.Select(one => one.state.name)))
        {
            controller.AddMotion(clips[name]);
        }
        AssetDatabase.SaveAssetIfDirty(controller);
    }

    /// <summary>割り当てていた動きが無くなった状態か。はじめから動きを割り当てていない状態は、手で足した物なので含めない</summary>
    private static bool HasLostMotion(AnimatorState a_state)
    {
        SerializedProperty motion = new SerializedObject(a_state).FindProperty("m_Motion");
        return motion.objectReferenceValue == null && motion.objectReferenceInstanceIDValue != 0; // 指す先が無くなっても、何かを指していた印は残る
    }

    private static void BuildPrefab(string a_path, string a_prefab, string a_controller)
    {
        CreateFolder(PREFAB_DIR);
        GameObject model = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(a_path));
        model.GetComponent<Animator>().runtimeAnimatorController = AssetDatabase.LoadAssetAtPath<AnimatorController>(a_controller);
        PrefabUtility.SaveAsPrefabAsset(model, a_prefab);
        UnityEngine.Object.DestroyImmediate(model);
    }

    /// <summary>フォルダが無ければ、上のフォルダから順に作る</summary>
    private static void CreateFolder(string a_path)
    {
        if (AssetDatabase.IsValidFolder(a_path)) return;

        string above = Path.GetDirectoryName(a_path).Replace('\\', '/');
        CreateFolder(above);
        AssetDatabase.CreateFolder(above, Path.GetFileName(a_path));
    }

    private static void BuildScene(CraftCharacterFile a_file, string a_prefab, string a_scene, string a_extras)
    {
        UnityEngine.SceneManagement.Scene scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
        // 設定画の色のまま見えるように、環境の光は足さない(光1つで、塗った色がそのまま出る)
        RenderSettings.ambientMode = AmbientMode.Flat;
        RenderSettings.ambientLight = Color.black;

        GameObject model = (GameObject)PrefabUtility.InstantiatePrefab(AssetDatabase.LoadAssetAtPath<GameObject>(a_prefab));
        float tall = model.GetComponentsInChildren<SkinnedMeshRenderer>().Max(one => one.sharedMesh.bounds.max.y);

        Light light = new GameObject("Light").AddComponent<Light>();
        light.type = LightType.Directional;
        light.shadows = LightShadows.Soft;
        light.transform.rotation = Quaternion.LookRotation(-LIGHT_FROM);

        OrbitCamera orbit = BuildCamera(a_extras);
        Assign(orbit,
            ("_target", model.transform), ("_light", light.transform), ("LOWEST_EYE", tall * EYE_FLOOR),
            ("_focuses", Array.ConvertAll(FOCUSES, one => new OrbitCamera.Focus { label = one.label, height = one.height * tall, distance = one.distance * tall })));
        BuildFloor(tall * FLOOR_SIZE, a_extras);

        CharacterViewerPanel panel = new();
        Assign(panel.Root.AddComponent<CharacterViewer>(),
            ("_animator", model.GetComponent<Animator>()), ("_face", model.GetComponent<CharacterFace>()), ("_cloth", model.GetComponent<SwayCloth>()), ("_camera", orbit),
            ("_item", panel.Item), ("_motionList", panel.MotionList), ("_focusList", panel.FocusList), ("_lightList", panel.LightList), ("_faceList", panel.FaceList),
            ("_wind", panel.Wind), ("_strength", panel.Strength),
            ("_motions", Array.ConvertAll(a_file.Record.clips, clip => new CharacterViewer.Motion { state = clip.name, label = clip.label, wind = a_file.Read<Vector3>(clip.wind)[0] })));
        Assign(orbit.gameObject.AddComponent<FineCamera>(), ("_screen", BuildScreen()), ("_board", panel.Board));
        EditorSceneManager.SaveScene(scene, a_scene);
    }

    private static OrbitCamera BuildCamera(string a_extras)
    {
        GameObject holder = new("Main Camera", typeof(AudioListener)) { tag = "MainCamera" };
        Camera camera = holder.AddComponent<Camera>();
        camera.clearFlags = CameraClearFlags.SolidColor;
        camera.backgroundColor = BACK_COLOR;
        camera.fieldOfView = FIELD_OF_VIEW;
        camera.nearClipPlane = 0.05f;
        camera.farClipPlane = 30f;
        UniversalAdditionalCameraData more = camera.GetUniversalAdditionalCameraData();
        more.renderPostProcessing = true; // 輪郭線の縁を滑らかにする処理が、ポストエフェクトの中にある
        more.antialiasing = AntialiasingMode.SubpixelMorphologicalAntiAliasing;
        more.antialiasingQuality = AntialiasingQuality.High;

        // 描画の設定(RPAsset)がいつも掛ける、色の変わる効果は打ち消す
        VolumeProfile profile = ScriptableObject.CreateInstance<VolumeProfile>();
        AssetDatabase.CreateAsset(profile, a_extras + "/PlainColor.asset");
        profile.Add<Tonemapping>().mode.Override(TonemappingMode.None);
        profile.Add<Bloom>().intensity.Override(0f);
        profile.Add<Vignette>().intensity.Override(0f);
        foreach (VolumeComponent part in profile.components)
        {
            part.name = part.GetType().Name;
            AssetDatabase.AddObjectToAsset(part, profile);
        }
        AssetDatabase.SaveAssetIfDirty(profile);
        new GameObject("Plain Color").AddComponent<Volume>().sharedProfile = profile;
        return holder.AddComponent<OrbitCamera>();
    }

    /// <summary>何も描かない、画面のためのカメラ。画面へ直に描くカメラが1つも無いと、エディタが、板の上に警告の文字を重ねる</summary>
    private static Camera BuildScreen()
    {
        Camera screen = new GameObject("Screen Camera").AddComponent<Camera>();
        screen.clearFlags = CameraClearFlags.SolidColor;
        screen.backgroundColor = BACK_COLOR;
        screen.cullingMask = 0;
        screen.depth = 1f;      // Main Camera が板の絵を描き終えてから
        screen.enabled = false; // 再生するまでは、Main Camera の絵をそのまま見せる
        return screen;
    }

    private static void BuildFloor(float a_size, string a_extras)
    {
        Material material = new(AssetDatabase.LoadAssetAtPath<Shader>(CraftCharacterLooks.SHADER_DIR + "ViewerFloor.shader"));
        material.SetColor("_FloorColor", FLOOR_COLOR);
        material.SetColor("_ShadowColor", FLOOR_SHADOW_COLOR);
        AssetDatabase.CreateAsset(material, a_extras + "/Floor.mat");

        GameObject floor = GameObject.CreatePrimitive(PrimitiveType.Quad);
        floor.name = "Floor";
        UnityEngine.Object.DestroyImmediate(floor.GetComponent<Collider>());
        floor.transform.SetPositionAndRotation(Vector3.zero, Quaternion.Euler(90f, 0f, 0f));
        floor.transform.localScale = Vector3.one * a_size;
        floor.GetComponent<MeshRenderer>().sharedMaterial = material;
    }

    /// <summary>Inspector で割り当てる項目(非公開)を、名前で埋める</summary>
    private static void Assign(Component a_component, params (string name, object value)[] a_fields)
    {
        SerializedObject target = new(a_component);
        foreach ((string name, object value) in a_fields)
        {
            SerializedProperty field = target.FindProperty(name) ?? throw new ArgumentException($"{a_component.GetType().Name} に {name} が無い");
            if (value is not Array values)
            {
                field.boxedValue = value;
                continue;
            }
            field.arraySize = values.Length;
            for (int i = 0; i < values.Length; i++)
            {
                field.GetArrayElementAtIndex(i).boxedValue = values.GetValue(i);
            }
        }
        target.ApplyModifiedPropertiesWithoutUndo();
    }
}
