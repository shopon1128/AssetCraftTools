// 確認用の画面の床。落ちた影だけを受け、ふちは背景へ溶けて消える(床の端や、背景との境の線を見せない)
Shader "CraftTools/Viewer Floor"
{
    Properties
    {
        [MainColor] _FloorColor ("床の色", Color) = (0.85, 0.85, 0.92, 1)
        _ShadowColor ("影の色", Color) = (0.72, 0.72, 0.84, 1)
        _FadeFrom ("消え始める所(中心からふちまでの割合)", Range(0, 0.99)) = 0.2
    }

    SubShader
    {
        // 眉の透け(Transparent-400)より先に描く
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "Transparent" "Queue" = "Transparent-450" }

        Pass
        {
            Name "Floor"
            Tags { "LightMode" = "UniversalForwardOnly" }
            Blend SrcAlpha OneMinusSrcAlpha
            ZWrite Off

            HLSLPROGRAM
            #pragma vertex FloorVertex
            #pragma fragment FloorFragment
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            CBUFFER_START(UnityPerMaterial)
                half4 _FloorColor;
                half4 _ShadowColor;
                half _FadeFrom;
            CBUFFER_END

            struct Attributes
            {
                float4 positionOS : POSITION;
                float2 uv         : TEXCOORD0;
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
                float2 fromCenter : TEXCOORD1;
            };

            Varyings FloorVertex(Attributes a_input)
            {
                Varyings output;
                output.positionWS = TransformObjectToWorld(a_input.positionOS.xyz);
                output.positionCS = TransformWorldToHClip(output.positionWS);
                output.fromCenter = a_input.uv * 2.0 - 1.0;
                return output;
            }

            half4 FloorFragment(Varyings a_input) : SV_Target
            {
                half lit = MainLightRealtimeShadow(TransformWorldToShadowCoord(a_input.positionWS));
                half alpha = 1.0 - smoothstep(_FadeFrom, 1.0, length(a_input.fromCenter));
                return half4(lerp(_ShadowColor.rgb, _FloorColor.rgb, lit), alpha);
            }
            ENDHLSL
        }
    }
}
