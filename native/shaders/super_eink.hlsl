// ============================================================================
// Color2EInk — Super High-DPI E-Ink & Physical Paper Simulation HLSL Shader
// Targets: Carta 1300 (300PPI B&W), Kindle Warm Paper, Kaleido 3 Color E-Ink,
//          Remarkable Drafting Slate, and Midnight Low-Glare Charcoal Ink
// ============================================================================

Texture2D    desktopTex : register(t0);
SamplerState pointSamp  : register(s0);

cbuffer SuperEInkParams : register(b0)
{
    float4 paperColor;        // rgb = reflective matte paper whitepoint, a = enabled (0 or 1)
    float4 inkColor;          // rgb = deep charcoal ink floor,           a = invert (0=light paper, 1=night ink)
    float4 toneParams;        // x = contrast (0.5..2.0), y = gamma (0.5..2.0), z = whiteClip (0.75..1.0), w = blackCrush (0.0..0.25)
    float4 dpiParams;         // x = sharpenStrength (0..1.5), y = inkThickening (0..1.0), z = chromaEdgeBoost (0..1.0), w = colorRetention (0..0.45)
    float4 paperParams;       // x = grainStrength (0..0.08), y = fiberStrength (0..0.04), z = cartaLevels (0=smooth, 4..32=quantized), w = ditherStrength (0..1.0)
    float4 screenInfo;        // x = width, y = height, z = vignette (0..0.15), w = blueCut (0..0.4)
};

struct VSOut
{
    float4 pos : SV_POSITION;
    float2 uv  : TEXCOORD0;
};

// Fullscreen triangle without vertex buffer
VSOut VSMain(uint vid : SV_VertexID)
{
    VSOut o;
    float2 uv = float2((vid << 1) & 2, vid & 2);
    o.uv  = uv;
    o.pos = float4(uv * float2(2.0, -2.0) + float2(-1.0, 1.0), 0.0, 1.0);
    return o;
}

// ---------- Color Space & Perceptual Lightness Helpers ----------

float3 srgbToLinear(float3 c)
{
    c = max(c, 0.0);
    return pow(c, 2.2);
}

float3 linearToSrgb(float3 c)
{
    c = saturate(c);
    return pow(c, 1.0 / 2.2);
}

// Perceptual lightness combining Rec.709 linear luminance + slight Oklab/HK awareness
// Keeps saturated blues/reds legible instead of collapsing into muddy gray.
float perceptualLuma(float3 srgb)
{
    float3 lin = srgbToLinear(srgb);
    float y = dot(lin, float3(0.2126, 0.7152, 0.0722));
    // Cube-root perceptual lightness (CIE L* / Oklab L style) blended with gamma luma
    float lStar = pow(max(y, 1e-6), 0.39);
    float gLuma = dot(srgb, float3(0.2627, 0.6780, 0.0593));
    return lerp(gLuma, lStar, 0.35);
}

// ---------- Deterministic Static Paper & Microcapsule Noise (ZERO Temporal Flicker) ----------

// High-frequency static hash locked to exact physical pixels (simulates E-Ink microcapsules)
float hash12(float2 p)
{
    float3 p3 = frac(float3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return frac((p3.x + p3.y) * p3.z);
}

// Interleaved Gradient Noise (Jorge Jimenez) — superior blue-noise-like spatial spectrum
float interleavedGradientNoise(float2 pixelPos)
{
    return frac(52.9829189 * frac(dot(pixelPos, float2(0.06711056, 0.00583715))));
}

// Smooth value noise for organic matte wood-free paper cellulose fibers
float valueNoise(float2 p)
{
    float2 i = floor(p);
    float2 f = frac(p);
    float2 u = f * f * (3.0 - 2.0 * f);

    float a = hash12(i + float2(0.0, 0.0));
    float b = hash12(i + float2(1.0, 0.0));
    float c = hash12(i + float2(0.0, 1.0));
    float d = hash12(i + float2(1.0, 1.0));

    return lerp(lerp(a, b, u.x), lerp(c, d, u.x), u.y);
}

// Two-scale anisotropic paper fiber texture (static, screen-locked)
float paperFiberTexture(float2 pixelPos)
{
    // Subtle cross-laid wood-free cellulose fibers
    float f1 = valueNoise(pixelPos * float2(0.32, 0.08));
    float f2 = valueNoise(pixelPos * float2(0.09, 0.29) + 17.3);
    float fine = valueNoise(pixelPos * 0.75 + 41.7);
    return ((f1 * 0.4 + f2 * 0.4 + fine * 0.2) - 0.5) * 2.0;
}

// ---------- Pixel Shader ----------

float4 PSMain(VSOut input) : SV_TARGET
{
    float2 uv = input.uv;
    float3 cCenter = desktopTex.Sample(pointSamp, uv).rgb;

    // Instant bypass when disabled
    if (paperColor.a < 0.5)
    {
        return float4(cCenter, 1.0);
    }

    float2 texel = 1.0 / max(screenInfo.xy, float2(1.0, 1.0));
    float2 px = input.pos.xy;

    // 3x3 Neighborhood fetch (used for CAS micro-sharpening, 300PPI ink thickening, and chromatic edges)
    float3 cN  = desktopTex.Sample(pointSamp, uv + float2( 0.0,    -texel.y)).rgb;
    float3 cS  = desktopTex.Sample(pointSamp, uv + float2( 0.0,     texel.y)).rgb;
    float3 cW  = desktopTex.Sample(pointSamp, uv + float2(-texel.x,  0.0    )).rgb;
    float3 cE  = desktopTex.Sample(pointSamp, uv + float2( texel.x,  0.0    )).rgb;
    float3 cNW = desktopTex.Sample(pointSamp, uv + float2(-texel.x, -texel.y)).rgb;
    float3 cNE = desktopTex.Sample(pointSamp, uv + float2( texel.x, -texel.y)).rgb;
    float3 cSW = desktopTex.Sample(pointSamp, uv + float2(-texel.x,  texel.y)).rgb;
    float3 cSE = desktopTex.Sample(pointSamp, uv + float2( texel.x,  texel.y)).rgb;

    float lC  = perceptualLuma(cCenter);
    float lN  = perceptualLuma(cN);
    float lS  = perceptualLuma(cS);
    float lW  = perceptualLuma(cW);
    float lE  = perceptualLuma(cE);
    float lNW = perceptualLuma(cNW);
    float lNE = perceptualLuma(cNE);
    float lSW = perceptualLuma(cSW);
    float lSE = perceptualLuma(cSE);

    // ------------------------------------------------------------------------
    // 1. Chromatic Hierarchy Edge Preservation
    // When two adjacent UI elements differ only in color (isoluminant), preserve
    // a razor-fine ink separation so monochrome never looks "confusing/flat".
    // ------------------------------------------------------------------------
    float colorDiff = max(
        max(length(cCenter - cN), length(cCenter - cS)),
        max(length(cCenter - cW), length(cCenter - cE))
    );
    float lumaDiff = max(
        max(abs(lC - lN), abs(lC - lS)),
        max(abs(lC - lW), abs(lC - lE))
    );
    float isoChromaEdge = saturate((colorDiff - lumaDiff * 1.45) * 2.2);
    float lWork = lC - isoChromaEdge * dpiParams.z * 0.16;

    // ------------------------------------------------------------------------
    // 2. Halo-Free Adaptive Micro-Sharpening (CAS-inspired for crisp text)
    // Clamps strictly to local min/max so dark text NEVER sprouts bright halos!
    // ------------------------------------------------------------------------
    float lMin4 = min(lC, min(min(lN, lS), min(lW, lE)));
    float lMax4 = max(lC, max(max(lN, lS), max(lW, lE)));
    float lMin8 = min(lMin4, min(min(lNW, lNE), min(lSW, lSE)));
    float lMax8 = max(lMax4, max(max(lNW, lNE), max(lSW, lSE)));

    float blur = (lN + lS + lW + lE) * 0.15 + (lNW + lNE + lSW + lSE) * 0.10;
    float detail = lWork - blur;

    // Suppress sharpening on dark-to-bright overshoot (anti-halation)
    float sharpenAmt = dpiParams.x;
    float sharpened = lWork + detail * sharpenAmt * 1.15;
    // Allow darkening slightly more than brightening so letters stay razor-sharp without glare
    float clampHi = lerp(lMax4, lMax8, 0.25);
    float clampLo = max(0.0, lerp(lMin4, lMin8, 0.35) - 0.03 * sharpenAmt);
    lWork = clamp(sharpened, clampLo, clampHi);

    // ------------------------------------------------------------------------
    // 3. 300 PPI Ink Stem Darkening (Morphological Text Thickening)
    // Detects thin dark glyphs sitting on lighter paper backgrounds and pulls
    // weak gray anti-aliased strokes solidly into crisp printed charcoal ink.
    // ------------------------------------------------------------------------
    float inkWeight = dpiParams.y;
    if (inkWeight > 0.001)
    {
        // High local peak + local contrast => text/line-art on paper
        float localSpan = lMax8 - lMin8;
        float isLightBg = smoothstep(0.42, 0.72, lMax8);
        float isStroke  = smoothstep(0.06, 0.30, localSpan) * isLightBg;
        // Pull anti-aliased edge pixels closer to dark stroke core (sub-pixel ink spread)
        float darkPull  = lerp(lWork, lMin4, 0.34 * inkWeight * isStroke);
        // Deepen stroke core itself without muddying paper background
        float coreDarken = smoothstep(0.82, 0.25, darkPull) * isStroke * inkWeight * 0.22;
        lWork = saturate(darkPull - coreDarken);
    }

    // ------------------------------------------------------------------------
    // 4. Carta 1300 / Print Tone Mapping (White-Paper Clean + Charcoal Crush)
    // ------------------------------------------------------------------------
    float blackCrush = toneParams.w;
    float whiteClip  = max(toneParams.z, blackCrush + 0.05);
    float t = saturate((lWork - blackCrush) / (whiteClip - blackCrush));

    // Gamma & gentle S-curve for print-like legibility
    t = pow(max(t, 1e-5), toneParams.y);
    float contrast = toneParams.x;
    // Smooth logistic-like S-curve around 0.52 midpoint
    float sMid = 0.52;
    float centered = (t - sMid) * contrast + sMid;
    t = saturate(lerp(t, smoothstep(0.0, 1.0, centered), 0.55));
    // Re-apply subtle linear contrast
    t = saturate((t - 0.5) * (0.65 + 0.35 * contrast) + 0.5);

    // Optional Night Ink inversion (clean dark charcoal paper + soft warm bone text)
    if (inkColor.a > 0.5)
    {
        t = 1.0 - t;
    }

    // ------------------------------------------------------------------------
    // 5. Optional Carta 16-Level Quantization + Static Blue-Noise Dithering
    // ------------------------------------------------------------------------
    float ign = interleavedGradientNoise(px);
    float levels = paperParams.z;
    if (levels >= 2.0)
    {
        float dither = (ign - 0.5) * paperParams.w / levels;
        t = floor(saturate(t + dither) * (levels - 1.0) + 0.5) / (levels - 1.0);
    }

    // ------------------------------------------------------------------------
    // 6. Map onto Physical Reflective Paper Base & Charcoal Ink Pigment
    // ------------------------------------------------------------------------
    float3 outRgb = lerp(inkColor.rgb, paperColor.rgb, t);

    // ------------------------------------------------------------------------
    // 7. Optional Kaleido 3 Ultra-Muted Color Ink Pigment Retention
    // Keeps gentle, book-print-like color cues (errors/links/diffs) with ZERO neon glare!
    // ------------------------------------------------------------------------
    float colorRetain = dpiParams.w;
    if (colorRetain > 0.001)
    {
        // Soft-knee gamut compression so DCI-P3 neon colors become calm pigment ink
        float3 neutral = float3(lC, lC, lC);
        float3 chroma  = cCenter - neutral;
        float chromaLen = length(chroma);
        float compressedLen = chromaLen / (1.0 + chromaLen * 1.4);
        float3 mutedChroma = (chromaLen > 1e-4) ? (chroma * (compressedLen / chromaLen)) : float3(0.0, 0.0, 0.0);

        // Multiplicative pigment absorption onto paper (physical printed color ink!)
        float3 pigmentTint = saturate(1.0 + mutedChroma * (colorRetain * 2.2));
        // Reduce blue spike on warm paper
        pigmentTint.b *= (1.0 - screenInfo.w * 0.35);
        outRgb = saturate(outRgb * lerp(float3(1.0, 1.0, 1.0), pigmentTint, smoothstep(0.08, 0.85, t)));
    }

    // ------------------------------------------------------------------------
    // 8. Static Physical Matte Paper Micro-Texture & Gentle Desk-Lamp Vignette
    // Grain is strongest on exposed paper and attenuated inside ink strokes.
    // ------------------------------------------------------------------------
    float paperExposure = lerp(0.35, 1.0, t);
    float microGrain = (ign - 0.5) * 2.0 * paperParams.x * paperExposure;
    float fiberGrain = paperFiberTexture(px) * paperParams.y * paperExposure;
    outRgb += (microGrain + fiberGrain);

    // Subtle reflective sheet falloff (optional)
    if (screenInfo.z > 0.001)
    {
        float2 centeredUv = (uv - 0.5) * 2.0;
        float r2 = dot(centeredUv, centeredUv);
        outRgb *= (1.0 - r2 * screenInfo.z * 0.35);
    }

    // Final warm spectral blue-cut safeguard
    if (screenInfo.w > 0.001)
    {
        outRgb.b *= (1.0 - screenInfo.w * 0.28);
        outRgb.g *= (1.0 - screenInfo.w * 0.06);
    }

    return float4(saturate(outRgb), 1.0);
}
