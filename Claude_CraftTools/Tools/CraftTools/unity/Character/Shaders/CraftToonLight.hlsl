#ifndef CRAFT_TOON_LIGHT_INCLUDED
#define CRAFT_TOON_LIGHT_INCLUDED

#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

// トゥーンのシェーダーが使う、光のまとめ方。
// 塗りは「光の当たる色」と「影の色」の2段だけなので、光は (1) どちらの色にするか (2) 全体の明るさと色味 の2つにまとめる。

struct ToonSurface
{
    float3 positionWS;
    float4 positionCS;
    half3 normalWS;
    half shade;     // 光によらず影に寄せる割合(あごの下の首など)
    half edge;      // 影になる境目
    half soft;      // 境目のぼかし
    float skip;     // 影を調べる所を、光の側へずらす距離
};

struct ToonLight
{
    half3 tint;     // 塗った色に掛ける、明るさと色味
    half lit;       // 光の当たる色にする割合
};

// 明るい光ほど、影の付き方を強く決める
void AddToonLight(Light a_light, ToonSurface a_surface, inout ToonLight a_total, inout half a_weight)
{
    half3 color = a_light.color * a_light.distanceAttenuation;
    half weight = Luminance(color);
    half facing = dot(a_surface.normalWS, a_light.direction) - a_surface.shade;
    a_total.lit += smoothstep(a_surface.edge - a_surface.soft, a_surface.edge + a_surface.soft, facing) * a_light.shadowAttenuation * weight;
    a_total.tint += color;
    a_weight += weight;
}

// 設定画の色より明るくしない。光を強くしたシーンで、白い服や肌の塗り分けが飛ぶのを防ぐ
half3 LimitedTint(half3 a_tint)
{
    return a_tint / max(max(a_tint.r, max(a_tint.g, a_tint.b)), half(1.0));
}

ToonLight GatherToonLight(ToonSurface a_surface)
{
    ToonLight total = (ToonLight)0;
    half weight = 0.0;

    // 影は、まわりの物が落とす分だけを受ける。自分の影は、髪が顔に落ちるなどして、塗り分けた影と二重になる。
    // 調べる所を体の厚みより光の側へずらすと、自分の体は通り過ぎる
    float3 probe = a_surface.positionWS + _MainLightPosition.xyz * a_surface.skip;
    AddToonLight(GetMainLight(TransformWorldToShadowCoord(probe), probe, half4(1.0, 1.0, 1.0, 1.0)), a_surface, total, weight);

#if defined(_ADDITIONAL_LIGHTS)
    InputData inputData = (InputData)0; // LIGHT_LOOP_BEGIN が、この名前の変数を使う
    inputData.positionWS = a_surface.positionWS;
    inputData.normalizedScreenSpaceUV = GetNormalizedScreenSpaceUV(a_surface.positionCS);

    #if USE_CLUSTER_LIGHT_LOOP
    for (uint directional = 0; directional < min(URP_FP_DIRECTIONAL_LIGHTS_COUNT, MAX_VISIBLE_LIGHTS); directional++)
    {
        AddToonLight(GetAdditionalLight(directional, a_surface.positionWS), a_surface, total, weight);
    }
    #endif

    uint count = GetAdditionalLightsCount();
    LIGHT_LOOP_BEGIN(count)
        AddToonLight(GetAdditionalLight(lightIndex, a_surface.positionWS), a_surface, total, weight);
    LIGHT_LOOP_END
#endif

    total.lit /= max(weight, HALF_MIN);
    // 環境の光は、向きで差を付けない(差を付けると、2段の塗りに濃淡が混ざる)
    total.tint = LimitedTint(total.tint + max(SampleSH(half3(0.0, 0.0, 0.0)), half(0.0)));
    return total;
}

// 影の付かない物(輪郭線など)に掛ける、明るさと色味
half3 ToonTint(float3 a_positionWS, float4 a_positionCS)
{
    ToonSurface surface = (ToonSurface)0;
    surface.positionWS = a_positionWS;
    surface.positionCS = a_positionCS;
    surface.soft = 1.0;
    return GatherToonLight(surface).tint;
}

// カメラからの奥行き(メートル)
float ToonEyeDepth(float3 a_positionWS)
{
    return LinearEyeDepth(a_positionWS, GetWorldToViewMatrix());
}

// その奥行きで、1メートルが画面の何画素になるか
float ToonPixelsPerMeter(float a_eyeDepth)
{
    return abs(UNITY_MATRIX_P._m11) * 0.5 * GetScaledScreenParams().y / (unity_OrthoParams.w > 0.5 ? 1.0 : max(a_eyeDepth, _ProjectionParams.y));
}

#endif
