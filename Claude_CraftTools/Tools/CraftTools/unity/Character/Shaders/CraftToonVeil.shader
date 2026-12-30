// 手前の髪に、うっすら透けて見える部品(眉)。本体を描いた後に、奥行きだけをカメラの側へずらして重ねる
Shader "CraftTools/Toon Veil"
{
    Properties
    {
        [MainColor] _VeilColor ("透けて見える色(透明度が濃さ)", Color) = (0.17, 0.17, 0.28, 0.55)
        _Reach ("どこまでの厚みの髪を通して見えるか(メートル)", Range(0, 0.2)) = 0.04
    }

    SubShader
    {
        // 髪(不透明)を全部描いた後で、ほかの半透明の物より先
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "Transparent" "Queue" = "Transparent-400" }

        Pass
        {
            Name "Veil"
            Tags { "LightMode" = "UniversalForwardOnly" }
            Blend SrcAlpha OneMinusSrcAlpha
            ZWrite Off

            HLSLPROGRAM
            #pragma vertex VeilVertex
            #pragma fragment VeilFragment
            #pragma multi_compile _ _ADDITIONAL_LIGHTS
            #pragma multi_compile _ _CLUSTER_LIGHT_LOOP
            #include_with_pragmas "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Fog.hlsl"

            #include "CraftToonLight.hlsl"

            CBUFFER_START(UnityPerMaterial)
                half4 _VeilColor;
                float _Reach;
            CBUFFER_END

            struct Attributes
            {
                float4 positionOS : POSITION;
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
                half fog          : TEXCOORD1;
            };

            Varyings VeilVertex(Attributes a_input)
            {
                Varyings output;
                output.positionWS = TransformObjectToWorld(a_input.positionOS.xyz);
                output.positionCS = TransformWorldToHClip(output.positionWS);
                output.fog = ComputeFogFactor(output.positionCS.z);
                // 画面の上の位置は変えずに、奥行きだけを手前にする
                float3 positionVS = TransformWorldToView(output.positionWS);
                float4 nearer = TransformWViewToHClip(positionVS + float3(0.0, 0.0, _Reach));
                output.positionCS.z = nearer.z / nearer.w * output.positionCS.w;
                return output;
            }

            half4 VeilFragment(Varyings a_input) : SV_Target
            {
                return half4(MixFog(_VeilColor.rgb * ToonTint(a_input.positionWS, a_input.positionCS), a_input.fog), _VeilColor.a);
            }
            ENDHLSL
        }
    }
}
