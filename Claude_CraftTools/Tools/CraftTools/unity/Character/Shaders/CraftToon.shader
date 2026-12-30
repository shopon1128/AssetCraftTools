// アニメ調のキャラクターの本体。塗り方の決まりは、確かめ用の絵を描く Tools/CraftTools/anime/stage.py と同じ
Shader "CraftTools/Toon"
{
    Properties
    {
        [Header(Color)]
        [MainTexture] _BaseMap ("光の当たる所の絵", 2D) = "white" {}
        _ShadeMap ("影の所の絵", 2D) = "white" {}
        _ShadeColor ("影の色(影の絵に掛ける)", Color) = (1, 1, 1, 1)
        [ToggleUI] _Painted ("絵の透明度を、光によらない影として使う", Float) = 0

        [Header(Shade)]
        _ShadeEdge ("影になる境目(面と光の向きの内積)", Range(-1, 1)) = 0.13
        _ShadeSoft ("境目のぼかし", Range(0.001, 0.5)) = 0.02
        _ShadowSkip ("自分の影を受けないよう、影を調べる所を光の側へずらす距離(メートル)", Range(0, 5)) = 1.5

        [Header(Cheek)]
        _FlushColor ("頬の赤みの色", Color) = (1, 1, 1, 1)
        _Flush ("頬の赤みの強さ(表情のスクリプトが入れる)", Range(0, 1)) = 0

        [Header(Rim)]
        _RimColor ("縁の光の色", Color) = (1, 1, 1, 1)
        _RimWidth ("縁の光の幅(メートル。0 なら付けない)", Range(0, 0.05)) = 0
        _RimFrom ("縁の光が付く、面の上向きの度合い", Range(-1, 1)) = 0.28
        _RimSoft ("付く所の境目のぼかし", Range(0.001, 0.5)) = 0.08
        _RimSolid ("幅のうち、同じ明るさで光る割合(残りは内側へ消えていく)", Range(0, 0.99)) = 0.25
        _RimLine ("輪郭線の太さ(メートル)。縁の光の幅は、線の外側から測る", Range(0, 0.01)) = 0
    }

    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "Opaque" "Queue" = "Geometry" }

        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

        CBUFFER_START(UnityPerMaterial)
            float4 _BaseMap_ST;
            half4 _ShadeColor;
            half4 _FlushColor;
            half4 _RimColor;
            float _ShadowSkip;
            float _RimWidth;
            float _RimLine;
            half _Painted;
            half _ShadeEdge;
            half _ShadeSoft;
            half _Flush;
            half _RimFrom;
            half _RimSoft;
            half _RimSolid;
        CBUFFER_END
        ENDHLSL

        Pass
        {
            Name "Toon"
            Tags { "LightMode" = "UniversalForwardOnly" }

            HLSLPROGRAM
            #pragma vertex ToonVertex
            #pragma fragment ToonFragment

            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile _ _ADDITIONAL_LIGHTS
            #pragma multi_compile _ _CLUSTER_LIGHT_LOOP
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #include_with_pragmas "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Fog.hlsl"

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
            #include "CraftToonLight.hlsl"

            #define RIM_HALVINGS 5  // 縁の光で、輪郭までの距離を絞る回数(幅の 1/32 の細かさになる)
            #define RIM_GAP 0.1     // 奥の物がこれより離れていれば(メートル)、輪郭の外とみなす

            TEXTURE2D(_BaseMap); SAMPLER(sampler_BaseMap);
            TEXTURE2D(_ShadeMap); SAMPLER(sampler_ShadeMap);

            struct Attributes
            {
                float4 positionOS : POSITION;
                float3 normalOS   : NORMAL;
                float2 uv         : TEXCOORD0;
                float2 shadeLine  : TEXCOORD1; // (光によらず影に寄せる割合, 輪郭線の太さの割合)
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
                float3 normalWS   : TEXCOORD1;
                float2 uv         : TEXCOORD2;
                half3 shadeLineFog : TEXCOORD3; // (光によらず影に寄せる割合, 輪郭線の太さの割合, 霧)
            };

            Varyings ToonVertex(Attributes a_input)
            {
                Varyings output;
                output.positionWS = TransformObjectToWorld(a_input.positionOS.xyz);
                output.positionCS = TransformWorldToHClip(output.positionWS);
                output.normalWS = TransformObjectToWorldNormal(a_input.normalOS);
                output.uv = TRANSFORM_TEX(a_input.uv, _BaseMap);
                output.shadeLineFog = half3(a_input.shadeLine, ComputeFogFactor(output.positionCS.z));
                return output;
            }

            float SceneEyeDepth(float2 a_pixel)
            {
                float raw = SampleSceneDepth(GetNormalizedScreenSpaceUV(a_pixel));
                #if UNITY_REVERSED_Z
                float flat = lerp(_ProjectionParams.z, _ProjectionParams.y, raw);
                #else
                float flat = lerp(_ProjectionParams.y, _ProjectionParams.z, raw);
                #endif
                return unity_OrthoParams.w > 0.5 ? flat : LinearEyeDepth(raw, _ZBufferParams);
            }

            // 輪郭のすぐ内側に沿う、一定の幅の光。面の向きだけで決めると、丸みのゆるい所ほど幅が広がるので、
            // 画面の上で面の向くほうへ進み、奥が急に遠くなるまでの距離で決める
            half RimLight(Varyings a_input, half3 a_normalWS)
            {
                float2 pixel = a_input.positionCS.xy;
                float depth = ToonEyeDepth(a_input.positionWS);
                // 奥行きを先に描かない設定では、自分の所の奥行きも合わない。輪郭が分からないので光らせない(確かめないと、上を向いた面が全部光る)
                if (abs(SceneEyeDepth(pixel) - depth) > RIM_GAP) return 0.0;

                float2 way = mul((float3x3)UNITY_MATRIX_V, a_normalWS).xy;
                way /= max(length(way), 1.0e-4);
                way.y *= sign(UNITY_MATRIX_P._m11); // 描く先が絵のときは、上下を返した行列で描いている
                #if UNITY_UV_STARTS_AT_TOP
                way.y = -way.y; // 画素の番号は、上から下へ増える
                #endif
                float2 reach = way * _RimWidth * ToonPixelsPerMeter(depth);
                if (SceneEyeDepth(pixel + reach) < depth + RIM_GAP) return 0.0;

                // 輪郭までの距離(幅に対する割合)を、半分ずつ絞って求める
                float inside = 0.0;
                float outside = 1.0;
                for (int halving = 0; halving < RIM_HALVINGS; halving++)
                {
                    float middle = (inside + outside) * 0.5;
                    bool isOut = SceneEyeDepth(pixel + reach * middle) > depth + RIM_GAP;
                    inside = isOut ? inside : middle;
                    outside = isOut ? middle : outside;
                }
                outside += _RimLine * a_input.shadeLineFog.y / _RimWidth; // 輪郭線は半透明で描くので、奥行きには入っていない
                half fade = saturate((1.0 - outside) / (1.0 - _RimSolid));
                return fade * sqrt(fade) * smoothstep(_RimFrom - _RimSoft, _RimFrom + _RimSoft, a_normalWS.y);
            }

            half4 ToonFragment(Varyings a_input) : SV_Target
            {
                ToonSurface surface;
                surface.positionWS = a_input.positionWS;
                surface.positionCS = a_input.positionCS;
                surface.normalWS = normalize(a_input.normalWS);
                surface.shade = a_input.shadeLineFog.x;
                surface.edge = _ShadeEdge;
                surface.soft = _ShadeSoft;
                surface.skip = _ShadowSkip;
                ToonLight light = GatherToonLight(surface);

                half4 base = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, a_input.uv);
                half3 shaded = SAMPLE_TEXTURE2D(_ShadeMap, sampler_ShadeMap, a_input.uv).rgb * _ShadeColor.rgb;
                half lit = min(light.lit, lerp(half(1.0), base.a, _Painted));
                half3 color = lerp(shaded, base.rgb, lit);
                // 頬の赤みの範囲は、肌の絵の透明度(1 - 濃さ)に入っている。影の所にも同じ色を重ねる
                color = lerp(color, _FlushColor.rgb, (1.0 - base.a) * _Flush);
                UNITY_BRANCH
                if (_RimWidth > 0.0)
                {
                    color = lerp(color, _RimColor.rgb, RimLight(a_input, surface.normalWS) * lit);
                }
                return half4(MixFog(color * light.tint, a_input.shadeLineFog.z), 1.0);
            }
            ENDHLSL
        }

        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode" = "ShadowCaster" }
            ColorMask 0
            Cull Off // 布は1枚の面なので、裏から光が当たっても影を落とす

            HLSLPROGRAM
            #pragma vertex ShadowPassVertex
            #pragma fragment ShadowPassFragment
            #pragma multi_compile_vertex _ _CASTING_PUNCTUAL_LIGHT_SHADOW
            #include "Packages/com.unity.render-pipelines.universal/Shaders/ShadowCasterPass.hlsl"
            ENDHLSL
        }

        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            ColorMask R

            HLSLPROGRAM
            #pragma vertex DepthOnlyVertex
            #pragma fragment DepthOnlyFragment
            #include "Packages/com.unity.render-pipelines.universal/Shaders/DepthOnlyPass.hlsl"
            ENDHLSL
        }

        Pass
        {
            Name "DepthNormalsOnly"
            Tags { "LightMode" = "DepthNormalsOnly" }

            HLSLPROGRAM
            #pragma vertex DepthNormalsVertex
            #pragma fragment DepthNormalsFragment
            #pragma multi_compile_fragment _ _GBUFFER_NORMALS_OCT
            #include "Packages/com.unity.render-pipelines.universal/Shaders/UnlitDepthNormalsPass.hlsl"
            ENDHLSL
        }
    }
}
