using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;
using UnityEditor;
using UnityEngine;

/// <summary>.craftchar の動き(骨の回転)を、Humanoid の動きのデータに直す。Humanoid にしておくと、ほかで作った動きとも、なめらかにつなげる</summary>
public static class CraftCharacterMotions
{
    private const float STILL_SECONDS = 1f; // 止まったポーズの長さ(秒)

    // 指の筋肉だけは、動きのデータの中での名前が違う(Left Thumb 1 Stretched → LeftHand.Thumb.1 Stretched)
    private static readonly Regex FINGER = new(@"^(Left|Right) (Thumb|Index|Middle|Ring|Little) (.+)$");
    private static readonly string[] ROOT_CURVES = { "RootT.x", "RootT.y", "RootT.z", "RootQ.x", "RootQ.y", "RootQ.z", "RootQ.w" };

    public static AnimationClip Build(CraftCharacterFile a_file, CraftClip a_clip, CraftCharacterSkeleton a_skeleton, HumanPoseHandler a_handler)
    {
        Quaternion[] turns = a_file.Read<Quaternion>(a_clip.turns);
        Vector3[] shifts = a_file.Read<Vector3>(a_clip.shifts);
        float[][] frames = new float[a_clip.frames][];
        HumanPose pose = new();
        Quaternion last = Quaternion.identity;
        for (int i = 0; i < frames.Length; i++)
        {
            a_skeleton.Pose(turns.AsSpan(i * a_skeleton.BodyCount, a_skeleton.BodyCount), shifts[i]);
            a_handler.GetHumanPose(ref pose);
            // 四元数は、符号を逆にしても同じ向きになる。コマのあいだで符号が飛ぶと、つないだときに1回転してしまう
            Quaternion turn = Quaternion.Dot(last, pose.bodyRotation) < 0f ? Negated(pose.bodyRotation) : pose.bodyRotation;
            last = turn;
            frames[i] = new float[ROOT_CURVES.Length + pose.muscles.Length];
            new[] { pose.bodyPosition.x, pose.bodyPosition.y, pose.bodyPosition.z, turn.x, turn.y, turn.z, turn.w }.CopyTo(frames[i], 0);
            pose.muscles.CopyTo(frames[i], ROOT_CURVES.Length);
        }
        a_skeleton.Rest();

        float seconds = frames.Length > 1 ? a_clip.seconds : STILL_SECONDS;
        AnimationClip clip = new() { name = a_clip.name, frameRate = frames.Length / seconds };
        List<EditorCurveBinding> bindings = new();
        List<AnimationCurve> curves = new();
        for (int i = 0; i < frames[0].Length; i++)
        {
            string property = i < ROOT_CURVES.Length ? ROOT_CURVES[i] : FINGER.Replace(HumanTrait.MuscleName[i - ROOT_CURVES.Length], "$1Hand.$2.$3");
            bindings.Add(EditorCurveBinding.FloatCurve("", typeof(Animator), property));
            curves.Add(Looped(Array.ConvertAll(frames, frame => frame[i]), seconds));
        }
        AnimationUtility.SetEditorCurves(clip, bindings.ToArray(), curves.ToArray());

        // その場での動きなので、体の揺れも向きもポーズに含め、根元は動かさない
        AnimationClipSettings settings = AnimationUtility.GetAnimationClipSettings(clip);
        settings.loopTime = true;
        settings.loopBlendOrientation = settings.loopBlendPositionY = settings.loopBlendPositionXZ = true;
        settings.keepOriginalOrientation = settings.keepOriginalPositionY = settings.keepOriginalPositionXZ = true;
        AnimationUtility.SetAnimationClipSettings(clip, settings);
        return clip;
    }

    /// <summary>1周の値を、最後が最初へなめらかにつながる曲線にする</summary>
    private static AnimationCurve Looped(float[] a_values, float a_seconds)
    {
        int count = a_values.Length;
        float every = a_seconds / count;
        Keyframe[] keys = new Keyframe[count + 1];
        for (int i = 0; i <= count; i++)
        {
            float slope = (a_values[(i + 1) % count] - a_values[(i + count - 1) % count]) / (2f * every);
            keys[i] = new Keyframe(i * every, a_values[i % count], slope, slope);
        }
        return new AnimationCurve(keys);
    }

    private static Quaternion Negated(Quaternion a_turn) => new(-a_turn.x, -a_turn.y, -a_turn.z, -a_turn.w);
}
