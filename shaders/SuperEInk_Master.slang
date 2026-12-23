#version 450

// ============================================================================
// Color2EInk v1.1 — RetroArch / ShaderGlass Master High-DPI E-Ink Shader (.slang)
// Includes Hairline UI Border Ink Reinforcer + Highlight-Preserving Carta Curve!
// ============================================================================

#pragma parameter PAPER_R         "Paper White Red"            0.875 0.05 1.00 0.005
#pragma parameter PAPER_G         "Paper White Green"          0.874 0.05 1.00 0.005
#pragma parameter PAPER_B         "Paper White Blue"           0.852 0.05 1.00 0.005
#pragma parameter INK_R           "Charcoal Ink Red"           0.082 0.00 0.50 0.005
#pragma parameter INK_G           "Charcoal Ink Green"         0.084 0.00 0.50 0.005
#pragma parameter INK_B           "Charcoal Ink Blue"          0.088 0.00 0.50 0.005
#pragma parameter INVERT_NIGHT    "Night Charcoal Mode (0/1)"  0.00  0.00 1.00 1.00
#pragma parameter CONTRAST        "Carta Ink Contrast"         1.18  0.60 1.80 0.02
#pragma parameter GAMMA_CURVE     "Ink Gamma Curve"            1.08  0.60 1.60 0.02
#pragma parameter WHITE_CLIP      "Paper White Clip"           1.000 0.85 1.00 0.005
#pragma parameter BLACK_CRUSH     "Ink Black Crush"            0.020 0.00 0.20 0.005
#pragma parameter SHARPEN         "300PPI CAS Sharpen"         0.68  0.00 1.50 0.02
#pragma parameter INK_THICK       "300PPI Text Stem Darkening" 0.52  0.00 1.00 0.02
#pragma parameter BORDER_INK      "Hairline UI Border Ink"     0.80  0.00 1.50 0.05
#pragma parameter CHROMA_EDGE     "Isoluminant Chroma Edge"    0.48  0.00 1.00 0.02
#pragma parameter COLOR_RETAIN    "Kaleido 3 Color Retention"  0.00  0.00 0.40 0.01
#pragma parameter PAPER_GRAIN     "Static Microcapsule Grain"  0.018 0.00 0.08 0.002
#pragma parameter PAPER_FIBER     "Cellulose Fiber Texture"    0.010 0.00 0.04 0.002
#pragma parameter CARTA_LEVELS    "Carta Levels (0=Smooth,16)" 0.00  0.00 32.0 1.00
#pragma parameter DITHER_AMT      "Static Blue-Noise Dither"   0.75  0.00 1.00 0.05
#pragma parameter BLUE_CUT        "Warm Spectral Blue-Cut"     0.10  0.00 0.45 0.02
#pragma parameter VIGNETTE        "Reflective Sheet Vignette"  0.02  0.00 0.15 0.01

layout(push_constant) uniform Push
{
    vec4 SourceSize;
    vec4 OriginalSize;
    vec4 OutputSize;
    uint FrameCount;
    float PAPER_R;
    float PAPER_G;
    float PAPER_B;
    float INK_R;
    float INK_G;
    float INK_B;
    float INVERT_NIGHT;
    float CONTRAST;
    float GAMMA_CURVE;
    float WHITE_CLIP;
    float BLACK_CRUSH;
    float SHARPEN;
    float INK_THICK;
    float BORDER_INK;
    float CHROMA_EDGE;
    float COLOR_RETAIN;
    float PAPER_GRAIN;
    float PAPER_FIBER;
    float CARTA_LEVELS;
    float DITHER_AMT;
    float BLUE_CUT;
    float VIGNETTE;
} params;

layout(std140, set = 0, binding = 0) uniform UBO
{
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;

void main()
{
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 2) uniform sampler2D Source;

float perceptualLuma(vec3 srgb)
{
    vec3 lin = pow(max(srgb, vec3(0.0)), vec3(2.2));
    float y = dot(lin, vec3(0.2126, 0.7152, 0.0722));
    float lStar = pow(max(y, 1e-6), 0.39);
    float gLuma = dot(srgb, vec3(0.2627, 0.6780, 0.0593));
    return mix(gLuma, lStar, 0.32);
}

float hash12(vec2 p)
{
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float ign(vec2 px)
{
    return fract(52.9829189 * fract(dot(px, vec2(0.06711056, 0.00583715))));
}

float valueNoise(vec2 p)
{
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i + vec2(0.0, 0.0));
    float b = hash12(i + vec2(1.0, 0.0));
    float c = hash12(i + vec2(0.0, 1.0));
    float d = hash12(i + vec2(1.0, 1.0));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float paperFiber(vec2 px)
{
    float f1 = valueNoise(px * vec2(0.32, 0.08));
    float f2 = valueNoise(px * vec2(0.09, 0.29) + 17.3);
    float fine = valueNoise(px * 0.75 + 41.7);
    return ((f1 * 0.4 + f2 * 0.4 + fine * 0.2) - 0.5) * 2.0;
}

void main()
{
    vec2 uv = vTexCoord;
    vec2 texel = params.SourceSize.zw;
    vec2 px = uv * params.OutputSize.xy;

    vec3 cC  = texture(Source, uv).rgb;
    vec3 cN  = texture(Source, uv + vec2( 0.0,    -texel.y)).rgb;
    vec3 cS  = texture(Source, uv + vec2( 0.0,     texel.y)).rgb;
    vec3 cW  = texture(Source, uv + vec2(-texel.x,  0.0   )).rgb;
    vec3 cE  = texture(Source, uv + vec2( texel.x,  0.0   )).rgb;
    vec3 cNW = texture(Source, uv + vec2(-texel.x, -texel.y)).rgb;
    vec3 cNE = texture(Source, uv + vec2( texel.x, -texel.y)).rgb;
    vec3 cSW = texture(Source, uv + vec2(-texel.x,  texel.y)).rgb;
    vec3 cSE = texture(Source, uv + vec2( texel.x,  texel.y)).rgb;

    float lC  = perceptualLuma(cC);
    float lN  = perceptualLuma(cN);
    float lS  = perceptualLuma(cS);
    float lW  = perceptualLuma(cW);
    float lE  = perceptualLuma(cE);
    float lNW = perceptualLuma(cNW);
    float lNE = perceptualLuma(cNE);
    float lSW = perceptualLuma(cSW);
    float lSE = perceptualLuma(cSE);

    float lMin4 = min(lC, min(min(lN, lS), min(lW, lE)));
    float lMax4 = max(lC, max(max(lN, lS), max(lW, lE)));
    float lMin8 = min(lMin4, min(min(lNW, lNE), min(lSW, lSE)));
    float lMax8 = max(lMax4, max(max(lNW, lNE), max(lSW, lSE)));

    // 1. Chromatic edge contour preservation
    float colorDiff = max(max(length(cC - cN), length(cC - cS)), max(length(cC - cW), length(cC - cE)));
    float lumaDiff  = max(max(abs(lC - lN), abs(lC - lS)), max(abs(lC - lW), abs(lC - lE)));
    float isoChroma = clamp((colorDiff - lumaDiff * 1.40) * 2.5, 0.0, 1.0);
    float lWork = lC - isoChroma * params.CHROMA_EDGE * 0.18;

    // 2. Hairline UI Border & Input-Box Ink Reinforcer
    if (params.BORDER_INK > 0.001)
    {
        float isPaper = smoothstep(0.65, 0.84, lMax8);
        float vH  = max(0.0, min(lN, lS) - lC);
        float vV  = max(0.0, min(lW, lE) - lC);
        float vD1 = max(0.0, min(lNW, lSE) - lC);
        float vD2 = max(0.0, min(lNE, lSW) - lC);
        float hairline  = max(max(vH, vV), max(vD1, vD2));
        float localDrop = max(0.0, lMax4 - lC);
        float subtleMask = 1.0 - smoothstep(0.28, 0.55, localDrop);
        float uiEdge = max(smoothstep(0.008, 0.050, hairline), smoothstep(0.015, 0.075, localDrop) * subtleMask * 0.62) * isPaper;
        lWork = clamp(lWork - uiEdge * params.BORDER_INK * 0.34, 0.0, 1.0);
    }

    // 3. Halo-free CAS adaptive sharpening
    float blur  = (lN + lS + lW + lE) * 0.15 + (lNW + lNE + lSW + lSE) * 0.10;
    float sharp = lWork + (lWork - blur) * params.SHARPEN * 1.10;
    float clampHi = mix(lMax4, lMax8, 0.25);
    float clampLo = max(0.0, mix(lMin4, lMin8, 0.35) - 0.035 * params.SHARPEN);
    lWork = clamp(sharp, clampLo, clampHi);

    // 4. 300PPI ink stem darkening
    if (params.INK_THICK > 0.001)
    {
        float isLightBg = smoothstep(0.42, 0.72, lMax8);
        float isStroke  = smoothstep(0.06, 0.30, lMax8 - lMin8) * isLightBg;
        float darkPull  = mix(lWork, lMin4, 0.34 * params.INK_THICK * isStroke);
        float coreDark  = smoothstep(0.82, 0.25, darkPull) * isStroke * params.INK_THICK * 0.22;
        lWork = clamp(darkPull - coreDark, 0.0, 1.0);
    }

    // 5. Highlight-preserving Carta tone curve
    float wClip = max(params.WHITE_CLIP, params.BLACK_CRUSH + 0.05);
    float t = clamp((lWork - params.BLACK_CRUSH) / (wClip - params.BLACK_CRUSH), 0.0, 1.0);
    t = pow(max(t, 1e-5), params.GAMMA_CURVE);
    float shadowZone = 1.0 - smoothstep(0.55, 0.90, t);
    float sCurve = smoothstep(0.0, 1.0, (t - 0.50) * params.CONTRAST + 0.50);
    t = clamp(mix(t, sCurve, 0.50 * shadowZone + 0.12), 0.0, 1.0);
    if (params.INVERT_NIGHT > 0.5) t = 1.0 - t;

    // 6. Optional 16-level static blue-noise dithering
    float nVal = ign(px);
    if (params.CARTA_LEVELS >= 2.0)
    {
        float dither = (nVal - 0.5) * params.DITHER_AMT / params.CARTA_LEVELS;
        t = floor(clamp(t + dither, 0.0, 1.0) * (params.CARTA_LEVELS - 1.0) + 0.5) / (params.CARTA_LEVELS - 1.0);
    }

    // 7. Paper & charcoal ink pigment mapping
    vec3 paperCol = vec3(params.PAPER_R, params.PAPER_G * (1.0 - params.BLUE_CUT * 0.04), params.PAPER_B * (1.0 - params.BLUE_CUT * 0.22));
    vec3 inkCol   = vec3(params.INK_R, params.INK_G, params.INK_B);
    vec3 outRgb   = mix(inkCol, paperCol, t);

    if (params.COLOR_RETAIN > 0.001)
    {
        vec3 chroma = cC - vec3(lC);
        float clen = length(chroma);
        vec3 muted = (clen > 1e-4) ? (chroma * ((clen / (1.0 + clen * 1.4)) / clen)) : vec3(0.0);
        vec3 tint = clamp(vec3(1.0) + muted * (params.COLOR_RETAIN * 2.2), 0.0, 1.0);
        tint.b *= (1.0 - params.BLUE_CUT * 0.35);
        outRgb = clamp(outRgb * mix(vec3(1.0), tint, smoothstep(0.08, 0.85, t)), 0.0, 1.0);
    }

    float paperExp = mix(0.30, 1.0, t);
    outRgb += (nVal - 0.5) * 2.0 * params.PAPER_GRAIN * paperExp;
    outRgb += paperFiber(px) * params.PAPER_FIBER * paperExp;

    if (params.VIGNETTE > 0.001)
    {
        vec2 cuv = (uv - 0.5) * 2.0;
        outRgb *= (1.0 - dot(cuv, cuv) * params.VIGNETTE * 0.35);
    }

    FragColor = vec4(clamp(outRgb, 0.0, 1.0), 1.0);
}
