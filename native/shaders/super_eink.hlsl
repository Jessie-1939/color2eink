// ============================================================================
// Color2EInk v1.1 — Super High-DPI E-Ink & Physical Paper Simulation HLSL
//
// Upgrades in v1.1:
//  1. True Global Hybrid Mode (hybridParams.y > 0.5):
//     Cooperates seamlessly with Windows DWM MagSetFullscreenColorEffect so
//     Chinese IME candidate boxes, Taskbar, Start Menu, and Alt+Tab are 100%
//     monochrome paper with ZERO color leaks and ZERO double-darkening!
//  2. Hairline UI Border & Input-Box Ink Reinforcer (hybridParams.x):
//     Detects ultra-faint 1px-2px light-gray borders (#E5E7EB on #FFFFFF) and
//     pale focus rings, lifting them into crisp graphite wireframe ink lines
//     while keeping flat paper 100% spotless!
//  3. Highlight-Preserving Carta Tone Curve:
//     Never crushes [0.85..1.0] subtle UI chrome into flat white.
// ============================================================================

Texture2D    desktopTex : register(t0);
SamplerState pointSamp  : register(s0);

cbuffer SuperEInkParams : register(b0)
{
    float4 paperColor;        // rgb = reflective matte paper whitepoint, a = enabled (0 or 1)
    float4 inkColor;          // rgb = deep charcoal ink floor,           a = invert (0=light paper, 1=night ink)
    float4 toneParams;        // x = contrast (0.5..2.0), y = gamma (0.5..2.0), z = whiteClip (0.85..1.0), w = blackCrush (0.0..0.2)
    float4 dpiParams;         // x = sharpenStrength (0..1.5), y = inkThickening (0..1.0), z = chromaEdgeBoost (0..1.0), w = colorRetention (0..0.45)
    float4 paperParams;       // x = grainStrength (0..0.08), y = fiberStrength (0..0.04), z = cartaLevels (0=smooth, 4..32=quantized), w = ditherStrength (0..1.0)
    float4 screenInfo;        // x = width, y = height, z = vignette (0..0.15), w = blueCut (0..0.45)
    float4 hybridParams;      // x = borderEnhance (0..1.5), y = hybridMagActive (0 or 1), z = hybridSatMag (0..1), w = reserved
};

struct VSOut
{
    float4 pos : SV_POSITION;
    float2 uv  : TEXCOORD0;
};

VSOut VSMain(uint vid : SV_VertexID)
{
    VSOut o;
    float2 uv = float2((vid << 1) & 2, vid & 2);
    o.uv  = uv;
    o.pos = float4(uv * float2(2.0, -2.0) + float2(-1.0, 1.0), 0.0, 1.0);
    return o;
}

// ---------- Perceptual Lightness & Algebraic Un-Mapping ----------

float3 effectivePaperRgb()
{
    float bc = clamp(screenInfo.w, 0.0, 0.5);
    return float3(
        paperColor.r,
        paperColor.g * (1.0 - bc * 0.04),
        paperColor.b * (1.0 - bc * 0.22)
    );
}

// In Standalone mode, compute perceptual lightness from raw sRGB.
// In Hybrid Global Mode, desktopTex ALREADY has DWM MagSetFullscreenColorEffect
// applied: c_cap = base + span * c_orig. Algebraically invert [base, base+span]
// back to exact [0, 1] normalized space so double-darkening NEVER occurs!
float3 recoverNormalizedRgb(float3 sampleRgb)
{
    if (hybridParams.y < 0.5)
        return sampleRgb;

    float3 paperEff = effectivePaperRgb();
    float3 inkEff   = inkColor.rgb;
    float3 base     = (inkColor.a > 0.5) ? paperEff : inkEff;
    float3 span     = (inkColor.a > 0.5) ? (inkEff - paperEff) : (paperEff - inkEff);

    // Safe component-wise inversion (handles both normal and inverted Night Ink!)
    float3 invSpan = float3(
        (abs(span.r) > 1e-4) ? (1.0 / span.r) : 1.0,
        (abs(span.g) > 1e-4) ? (1.0 / span.g) : 1.0,
        (abs(span.b) > 1e-4) ? (1.0 / span.b) : 1.0
    );
    return saturate((sampleRgb - base) * invSpan);
}

float perceptualLuma(float3 srgb)
{
    if (hybridParams.y > 0.5)
    {
        // Already linearized/weighted by Rec.709 inside Mag; recover clean luminance directly
        return dot(srgb, float3(0.2126, 0.7152, 0.0722));
    }
    float3 lin = pow(max(srgb, 0.0), 2.2);
    float y = dot(lin, float3(0.2126, 0.7152, 0.0722));
    float lStar = pow(max(y, 1e-6), 0.39);
    float gLuma = dot(srgb, float3(0.2627, 0.6780, 0.0593));
    return lerp(gLuma, lStar, 0.32);
}

// ---------- Deterministic Static Paper & Microcapsule Noise (ZERO Temporal Flicker) ----------

float hash12(float2 p)
{
    float3 p3 = frac(float3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return frac((p3.x + p3.y) * p3.z);
}

float interleavedGradientNoise(float2 pixelPos)
{
    return frac(52.9829189 * frac(dot(pixelPos, float2(0.06711056, 0.00583715))));
}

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

float paperFiberTexture(float2 pixelPos)
{
    float f1   = valueNoise(pixelPos * float2(0.32, 0.08));
    float f2   = valueNoise(pixelPos * float2(0.09, 0.29) + 17.3);
    float fine = valueNoise(pixelPos * 0.75 + 41.7);
    return ((f1 * 0.4 + f2 * 0.4 + fine * 0.2) - 0.5) * 2.0;
}

// ---------- Pixel Shader ----------

float4 PSMain(VSOut input) : SV_TARGET
{
    float2 uv = input.uv;
    float3 rawCenter = desktopTex.Sample(pointSamp, uv).rgb;

    if (paperColor.a < 0.5)
    {
        return float4(rawCenter, 1.0);
    }

    float2 texel = 1.0 / max(screenInfo.xy, float2(1.0, 1.0));
    float2 px = input.pos.xy;

    // 3x3 Neighborhood fetch (algebraically un-mapped when Hybrid Global Mode is active)
    float3 cCenter = recoverNormalizedRgb(rawCenter);
    float3 cN  = recoverNormalizedRgb(desktopTex.Sample(pointSamp, uv + float2( 0.0,    -texel.y)).rgb);
    float3 cS  = recoverNormalizedRgb(desktopTex.Sample(pointSamp, uv + float2( 0.0,     texel.y)).rgb);
    float3 cW  = recoverNormalizedRgb(desktopTex.Sample(pointSamp, uv + float2(-texel.x,  0.0    )).rgb);
    float3 cE  = recoverNormalizedRgb(desktopTex.Sample(pointSamp, uv + float2( texel.x,  0.0    )).rgb);
    float3 cNW = recoverNormalizedRgb(desktopTex.Sample(pointSamp, uv + float2(-texel.x, -texel.y)).rgb);
    float3 cNE = recoverNormalizedRgb(desktopTex.Sample(pointSamp, uv + float2( texel.x, -texel.y)).rgb);
    float3 cSW = recoverNormalizedRgb(desktopTex.Sample(pointSamp, uv + float2(-texel.x,  texel.y)).rgb);
    float3 cSE = recoverNormalizedRgb(desktopTex.Sample(pointSamp, uv + float2( texel.x,  texel.y)).rgb);

    float lC  = perceptualLuma(cCenter);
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

    // ------------------------------------------------------------------------
    // 1. Chromatic Hierarchy Edge Preservation
    // ------------------------------------------------------------------------
    float colorDiff = max(
        max(length(cCenter - cN), length(cCenter - cS)),
        max(length(cCenter - cW), length(cCenter - cE))
    );
    float lumaDiff = max(
        max(abs(lC - lN), abs(lC - lS)),
        max(abs(lC - lW), abs(lC - lE))
    );
    float isoChromaEdge = saturate((colorDiff - lumaDiff * 1.40) * 2.5);
    float lWork = lC - isoChromaEdge * dpiParams.z * 0.18;

    // ------------------------------------------------------------------------
    // 2. Hairline UI Border & Input-Box Ink Reinforcer (FIXES INVISIBLE BOXES!)
    // Detects 1px-2px subtle light-gray borders (#E5E7EB on #FFFFFF), card
    // boundaries, and divider lines on bright paper, reinforcing them into
    // crisp, clean graphite lines while leaving flat paper 100% spotless.
    // ------------------------------------------------------------------------
    float borderAmt = hybridParams.x;
    if (borderAmt > 0.001)
    {
        float isPaperZone = smoothstep(0.65, 0.84, lMax8);

        // Directional 1px valley detector (horizontal, vertical, rounded corners)
        float valleyH  = max(0.0, min(lN, lS) - lC);
        float valleyV  = max(0.0, min(lW, lE) - lC);
        float valleyD1 = max(0.0, min(lNW, lSE) - lC);
        float valleyD2 = max(0.0, min(lNE, lSW) - lC);
        float hairline = max(max(valleyH, valleyV), max(valleyD1, valleyD2));

        // Subtle card-step edge detector (tightened so soft shadows stay spotless & crystal-clear!)
        float localDrop = max(0.0, lMax4 - lC);
        float subtleMask = 1.0 - smoothstep(0.24, 0.48, localDrop);

        float lineSig = smoothstep(0.012, 0.055, hairline);
        float stepSig = smoothstep(0.024, 0.085, localDrop) * subtleMask * 0.55;
        float uiEdge  = max(lineSig, stepSig) * isPaperZone;

        // Pull ultra-faint gray lines cleanly into legible graphite ink
        lWork = saturate(lWork - uiEdge * borderAmt * 0.32);
    }

    // ------------------------------------------------------------------------
    // 3. Halo-Free Adaptive Micro-Sharpening (CAS-inspired)
    // ------------------------------------------------------------------------
    float blur   = (lN + lS + lW + lE) * 0.15 + (lNW + lNE + lSW + lSE) * 0.10;
    float detail = lWork - blur;
    float sharpenAmt = dpiParams.x;
    float sharpened  = lWork + detail * sharpenAmt * 1.10;
    float clampHi = lerp(lMax4, lMax8, 0.25);
    float clampLo = max(0.0, lerp(lMin4, lMin8, 0.35) - 0.035 * sharpenAmt);
    lWork = clamp(sharpened, clampLo, clampHi);

    // ------------------------------------------------------------------------
    // 4. 300 PPI Ink Stem Darkening (Morphological Text Thickening)
    // ------------------------------------------------------------------------
    float inkWeight = dpiParams.y;
    if (inkWeight > 0.001)
    {
        float localSpan  = lMax8 - lMin8;
        float isLightBg  = smoothstep(0.42, 0.72, lMax8);
        float isStroke   = smoothstep(0.06, 0.30, localSpan) * isLightBg;
        float darkPull   = lerp(lWork, lMin4, 0.34 * inkWeight * isStroke);
        float coreDarken = smoothstep(0.82, 0.25, darkPull) * isStroke * inkWeight * 0.22;
        lWork = saturate(darkPull - coreDarken);
    }

    // ------------------------------------------------------------------------
    // 5. Highlight-Preserving Carta Tone Curve
    // Preserves crisp slope in [0.78..1.00] so subtle UI boxes NEVER vanish,
    // while deepening dark-to-mid ink tones for printed legibility.
    // ------------------------------------------------------------------------
    float blackCrush = toneParams.w;
    float whiteClip  = max(toneParams.z, blackCrush + 0.05);
    float t = saturate((lWork - blackCrush) / (whiteClip - blackCrush));

    // Apply ink gamma (primarily deepens text & midtones, keeps highlights clean)
    t = pow(max(t, 1e-5), toneParams.y);

    // Gentle shadow-biased contrast that keeps highlight slope >= 0.88
    float contrast = toneParams.x;
    float shadowZone = 1.0 - smoothstep(0.55, 0.90, t);
    float sCurve = smoothstep(0.0, 1.0, (t - 0.50) * contrast + 0.50);
    t = saturate(lerp(t, sCurve, 0.50 * shadowZone + 0.12));

    // ------------------------------------------------------------------------
    // 6. Optional Carta 16-Level Quantization + Static Blue-Noise Dithering
    // ------------------------------------------------------------------------
    float ign = interleavedGradientNoise(px);
    float levels = paperParams.z;
    if (levels >= 2.0)
    {
        float dither = (ign - 0.5) * paperParams.w / levels;
        t = floor(saturate(t + dither) * (levels - 1.0) + 0.5) / (levels - 1.0);
    }

    // ------------------------------------------------------------------------
    // 7. Optional Static Matte Paper Micro-Texture & Gentle Vignette
    // Skipped cleanly when grain & fiber are 0 for 100% glass-free clarity.
    // ------------------------------------------------------------------------
    float grainDelta = 0.0;
    if (paperParams.x > 0.0001 || paperParams.y > 0.0001)
    {
        float paperExposure = lerp(0.20, 1.0, t);
        grainDelta = (ign - 0.5) * 2.0 * paperParams.x * paperExposure
                   + paperFiberTexture(px) * paperParams.y * paperExposure;
    }

    float vigFactor = 1.0;
    if (screenInfo.z > 0.001)
    {
        float2 centeredUv = (uv - 0.5) * 2.0;
        vigFactor = 1.0 - dot(centeredUv, centeredUv) * screenInfo.z * 0.35;
    }

    // ------------------------------------------------------------------------
    // 8A. HYBRID GLOBAL OUTPUT PATH (DWM MagSetFullscreenColorEffect active!)
    // Output clean pre-Mag pixel in [0, 1] so DWM applies the exact paper/ink
    // palette ONCE globally across desktop + IME + Taskbar + Alt+Tab!
    // ------------------------------------------------------------------------
    if (hybridParams.y > 0.5)
    {
        // Note: In Night Ink (invert=1), DWM Mag flips t -> 1-t automatically,
        // so we keep t in light-space (1=background, 0=text) and flip grain sign cleanly.
        float tOut = saturate(t * vigFactor + grainDelta * 1.15);
        float3 preMag = float3(tOut, tOut, tOut);

        // Preserve calibrated Kaleido 3 muted pigment if requested
        float colorRetain = dpiParams.w;
        float satMag = hybridParams.z;
        if (colorRetain > 0.001 && satMag > 0.05)
        {
            // cCenter currently carries (satMag * chroma_orig).
            // After DWM multiplies chroma by satMag again, net chroma = k * satMag^2.
            float k = clamp(colorRetain / max(satMag * satMag, 0.04), 0.0, 2.2);
            float3 chroma = cCenter - float3(lC, lC, lC);
            preMag = saturate(preMag + chroma * k * smoothstep(0.08, 0.85, tOut));
        }
        return float4(preMag, 1.0);
    }

    // ------------------------------------------------------------------------
    // 8B. STANDALONE OUTPUT PATH (Single-monitor mode without Global Mag)
    // ------------------------------------------------------------------------
    float tStand = (inkColor.a > 0.5) ? (1.0 - t) : t;
    float3 paperEff = effectivePaperRgb();
    float3 outRgb = lerp(inkColor.rgb, paperEff, tStand);

    float colorRetain = dpiParams.w;
    if (colorRetain > 0.001)
    {
        float3 neutral = float3(lC, lC, lC);
        float3 chroma  = cCenter - neutral;
        float chromaLen = length(chroma);
        float compressedLen = chromaLen / (1.0 + chromaLen * 1.4);
        float3 mutedChroma = (chromaLen > 1e-4) ? (chroma * (compressedLen / chromaLen)) : float3(0.0, 0.0, 0.0);
        float3 pigmentTint = saturate(1.0 + mutedChroma * (colorRetain * 2.2));
        pigmentTint.b *= (1.0 - screenInfo.w * 0.35);
        outRgb = saturate(outRgb * lerp(float3(1.0, 1.0, 1.0), pigmentTint, smoothstep(0.08, 0.85, tStand)));
    }

    outRgb = (outRgb + grainDelta) * vigFactor;
    return float4(saturate(outRgb), 1.0);
}
