// 輪郭線。本体の面を裏返して外へ押し出した面を、線の色で塗る。
// 面は取り込みのときに裏返してあり(線を引かない所の面は除いてある)、押し出す向きは接線に入っている
Shader "CraftTools/Toon Outline"
{
    Properties
    {
        [MainColor] _LineColor ("線の色", Color) = (0.12, 0.12, 0.21, 1)
        _Width ("線の太さ(メートル)", Range(0, 0.01)) = 0.0017
        _MinPixels ("線を描くときの、細さの下限(画素)。これより細い線は、細くする代わりに薄くする", Range(1, 4)) = 1.25
        _MaxShare ("太さの上限(画面の高さに対する割合)。近づいたときに太りすぎるのを防ぐ", Range(0.001, 0.02)) = 0.0055
    }

    SubShader
    {
        // 薄くした線の下には、もう描き終えた本体と背景の色が見えていないといけないので、不透明の物を全部描いた後にする。
        // 床(Transparent-450)より後で、眉の透け(Transparent-400)より先
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "Transparent" "Queue" = "Transparent-420" }

        Pass
        {
            Name "Outline"
            Tags { "LightMode" = "UniversalForwardOnly" }
            Blend SrcAlpha OneMinusSrcAlpha
            ZWrite Off

            HLSLPROGRAM
            #pragma vertex OutlineVertex
            #pragma fragment OutlineFragment
            #pragma multi_compile _ _ADDITIONAL_LIGHTS
            #pragma multi_compile _ _CLUSTER_LIGHT_LOOP
            #include_with_pragmas "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Fog.hlsl"

            #include "CraftToonLight.hlsl"

            CBUFFER_START(UnityPerMaterial)
                half4 _LineColor;
                float _Width;
                float _MinPixels;
                float _MaxShare;
            CBUFFER_END

            struct Attributes
            {
                float4 positionOS : POSITION;
                float4 outwardOS  : TANGENT;   // 押し出す向き
                float2 shadeLine  : TEXCOORD1; // (光によらず影に寄せる割合, 線の太さの割合)
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
                half2 pixelsFog   : TEXCOORD1; // (線の本来の太さ(画素), 霧)
            };

            Varyings OutlineVertex(Attributes a_input)
            {
                Varyings output;
                output.positionWS = TransformObjectToWorld(a_input.positionOS.xyz);
                float pixelsPerMeter = ToonPixelsPerMeter(ToonEyeDepth(output.positionWS));
                float pixels = min(_Width * pixelsPerMeter, _MaxShare * GetScaledScreenParams().y) * a_input.shadeLine.y;
                // 1画素より細い面は、画素の真ん中を通った所しか描かれず、点線のように途切れてちらつく
                output.positionWS += SafeNormalize(TransformObjectToWorldDir(a_input.outwardOS.xyz, false)) * (max(pixels, _MinPixels) / pixelsPerMeter);
                output.positionCS = TransformWorldToHClip(output.positionWS);
                output.pixelsFog = half2(pixels, ComputeFogFactor(output.positionCS.z));
                return output;
            }

            half4 OutlineFragment(Varyings a_input) : SV_Target
            {
                half3 color = _LineColor.rgb * ToonTint(a_input.positionWS, a_input.positionCS);
                // 濃さは、頂点ではなくここで決める。頂点で決めると、太い線が細い線へ変わる途中も、太いまま薄くなる
                half cover = min(a_input.pixelsFog.x / _MinPixels, 1.0);
                return half4(MixFog(color, a_input.pixelsFog.y), cover);
            }
            ENDHLSL
        }
    }
}
