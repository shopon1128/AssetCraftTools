using System;
using UnityEngine;

/// <summary>
/// ひじ・ひざに足した補助の骨を、もとの骨の半分だけ回す。深く曲げたときに、関節が細くつぶれるのを防ぐ。
/// 補助の骨は Humanoid の骨ではないので、動きのデータには入らない
/// </summary>
[DefaultExecutionOrder(100)] // Animator の後、SwayCloth の前
public class HalfTurnBones : MonoBehaviour
{
    [Serializable]
    public struct Pair
    {
        [Tooltip("半分だけ回す補助の骨")] public Transform Half;
        [Tooltip("もとの骨(補助の骨と、同じ親を持つ)")] public Transform Whole;
    }

    [SerializeField, Tooltip("補助の骨ともとの骨の組(取り込みが割り当てる)")]
    private Pair[] _pairs;

    /// <summary>骨を割り当てる(取り込みのときに呼ぶ)</summary>
    public void Assign(Pair[] a_pairs) => _pairs = a_pairs;

    private void LateUpdate()
    {
        foreach (Pair pair in _pairs)
        {
            pair.Half.localRotation = Quaternion.Slerp(Quaternion.identity, pair.Whole.localRotation, 0.5f); // 素立ちでは、どの骨も回っていない
        }
    }
}
