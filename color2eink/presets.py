"""Scientifically calibrated E-Ink optical presets for Color2EInk.

Each preset models:
  - Reflective matte paper white-point (eliminating emissive #FFFFFF glare)
  - Deep charcoal ink floor (eliminating pure #000000 halation on LCD/OLED)
  - Perceptual tone mapping, 300PPI stem darkening, and halo-free micro-sharpening
  - Static pixel-locked paper micro-texture and optional 16-level Carta dithering
  - Optional Kaleido 3 muted pigment retention for code/UI hierarchy
  - Recommended hardware DDC/CI paper-reflectance backlight level
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Dict, Tuple


@dataclass
class EInkPreset:
    key: str
    name: str
    name_zh: str
    description: str
    # Reflective paper white-point (sRGB 0..1)
    paper_rgb: Tuple[float, float, float]
    # Charcoal ink black-point (sRGB 0..1)
    ink_rgb: Tuple[float, float, float]
    invert: bool = False
    # Tone mapping
    contrast: float = 1.16
    gamma: float = 1.08
    white_clip: float = 1.00
    black_crush: float = 0.02
    # High-DPI 300PPI text & hairline UI border crispness
    sharpen: float = 0.62
    ink_thickening: float = 0.45
    border_enhance: float = 0.80
    chroma_edge: float = 0.42
    # Color ink retention (0.0 = pure monochrome, 0.12 = Kaleido 3 muted color ink)
    color_retention: float = 0.0
    # Physical paper surface texture & dithering
    grain: float = 0.018
    fiber: float = 0.011
    carta_levels: float = 0.0  # 0 = smooth high-bit, 16 = Carta 1300 4-bit stepped
    dither: float = 0.75
    vignette: float = 0.025
    blue_cut: float = 0.12
    target_fps: float = 60.0
    # Hardware backlight recommendation (0..100, None = do not touch)
    recommended_brightness: int = 30
    recommended_contrast: int = 55

    def to_dict(self) -> dict:
        return asdict(self)

    def copy(self) -> "EInkPreset":
        return EInkPreset(**asdict(self))


PRESETS: Dict[str, EInkPreset] = {
    "carta1300": EInkPreset(
        key="carta1300",
        name="Carta 1300 (300PPI B&W)",
        name_zh="旗舰 Carta 1300 · 极致黑白",
        description="Ultra-crisp 300PPI flagship monochrome E-Ink: neutral daylight paper, solid charcoal ink, strong text stem darkening, subtle microcapsule grain.",
        paper_rgb=(0.875, 0.874, 0.852),
        ink_rgb=(0.082, 0.084, 0.088),
        invert=False,
        contrast=1.18,
        gamma=1.08,
        white_clip=1.00,
        black_crush=0.02,
        sharpen=0.68,
        ink_thickening=0.52,
        border_enhance=0.85,
        chroma_edge=0.48,
        color_retention=0.0,
        grain=0.018,
        fiber=0.010,
        carta_levels=0.0,
        dither=0.75,
        vignette=0.02,
        blue_cut=0.10,
        target_fps=60.0,
        recommended_brightness=30,
        recommended_contrast=56,
    ),
    "carta16": EInkPreset(
        key="carta16",
        name="Carta 16-Level Dither",
        name_zh="经典 16 阶墨水 · 物理抖动",
        description="Authentic 4-bit (16-level) electrophoretic E-Ink quantization with zero-flicker static blue-noise dithering.",
        paper_rgb=(0.865, 0.862, 0.838),
        ink_rgb=(0.092, 0.094, 0.096),
        invert=False,
        contrast=1.22,
        gamma=1.10,
        white_clip=1.00,
        black_crush=0.025,
        sharpen=0.72,
        ink_thickening=0.55,
        border_enhance=0.90,
        chroma_edge=0.52,
        color_retention=0.0,
        grain=0.022,
        fiber=0.012,
        carta_levels=16.0,
        dither=0.85,
        vignette=0.025,
        blue_cut=0.12,
        target_fps=60.0,
        recommended_brightness=30,
        recommended_contrast=58,
    ),
    "kindle_warm": EInkPreset(
        key="kindle_warm",
        name="Kindle Warm Paper (4500K)",
        name_zh="Kindle 暖宣纸 · 深度护眼",
        description="Warm Japanese wood-free book paper with heavy blue-light attenuation and velvety matte fibers for marathon reading.",
        paper_rgb=(0.905, 0.865, 0.785),
        ink_rgb=(0.115, 0.102, 0.090),
        invert=False,
        contrast=1.14,
        gamma=1.06,
        white_clip=1.00,
        black_crush=0.015,
        sharpen=0.58,
        ink_thickening=0.45,
        border_enhance=0.80,
        chroma_edge=0.38,
        color_retention=0.0,
        grain=0.020,
        fiber=0.016,
        carta_levels=0.0,
        dither=0.70,
        vignette=0.04,
        blue_cut=0.26,
        target_fps=60.0,
        recommended_brightness=26,
        recommended_contrast=52,
    ),
    "kaleido3": EInkPreset(
        key="kaleido3",
        name="Kaleido 3 Color E-Ink",
        name_zh="Kaleido 3 淡彩墨 · 写代码推荐",
        description="Ultra-muted CMYK pigment color E-Ink (~14% calm color retention). Preserves code syntax, errors & links with zero neon glare.",
        paper_rgb=(0.885, 0.875, 0.842),
        ink_rgb=(0.090, 0.090, 0.092),
        invert=False,
        contrast=1.15,
        gamma=1.05,
        white_clip=1.00,
        black_crush=0.015,
        sharpen=0.62,
        ink_thickening=0.42,
        border_enhance=0.75,
        chroma_edge=0.28,
        color_retention=0.18,
        grain=0.015,
        fiber=0.009,
        carta_levels=0.0,
        dither=0.65,
        vignette=0.02,
        blue_cut=0.16,
        target_fps=60.0,
        recommended_brightness=32,
        recommended_contrast=54,
    ),
    "remarkable": EInkPreset(
        key="remarkable",
        name="reMarkable Studio Slate",
        name_zh="reMarkable 冷灰画纸 · 文献/图表",
        description="Crisp cool-neutral studio drafting paper optimized for PDFs, schematics, math formulas, and dense technical papers.",
        paper_rgb=(0.860, 0.870, 0.868),
        ink_rgb=(0.078, 0.084, 0.090),
        invert=False,
        contrast=1.20,
        gamma=1.07,
        white_clip=1.00,
        black_crush=0.02,
        sharpen=0.74,
        ink_thickening=0.48,
        border_enhance=0.90,
        chroma_edge=0.50,
        color_retention=0.0,
        grain=0.016,
        fiber=0.008,
        carta_levels=0.0,
        dither=0.75,
        vignette=0.015,
        blue_cut=0.06,
        target_fps=60.0,
        recommended_brightness=32,
        recommended_contrast=56,
    ),
    "night_ink": EInkPreset(
        key="night_ink",
        name="Midnight Charcoal Ink",
        name_zh="深夜炭墨纸 · 零眩光暗读",
        description="Inverted low-glare dark charcoal paper with soft warm bone-white typography for pitch-black rooms.",
        paper_rgb=(0.790, 0.765, 0.710),  # Bright end (text when inverted)
        ink_rgb=(0.105, 0.108, 0.105),    # Dark end (paper background when inverted)
        invert=True,
        contrast=1.12,
        gamma=1.02,
        white_clip=1.00,
        black_crush=0.02,
        sharpen=0.50,
        ink_thickening=0.20,
        border_enhance=0.75,
        chroma_edge=0.32,
        color_retention=0.0,
        grain=0.016,
        fiber=0.010,
        carta_levels=0.0,
        dither=0.70,
        vignette=0.03,
        blue_cut=0.30,
        target_fps=60.0,
        recommended_brightness=18,
        recommended_contrast=50,
    ),
}

PRESET_ORDER = [
    "carta1300",
    "kindle_warm",
    "kaleido3",
    "remarkable",
    "night_ink",
    "carta16",
]


def get_preset(key: str) -> EInkPreset:
    k = key.lower().strip()
    if k not in PRESETS:
        raise KeyError(f"Unknown preset '{key}'. Available: {', '.join(PRESETS)}")
    return PRESETS[k].copy()
