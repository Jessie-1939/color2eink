"""Scientifically calibrated E-Ink optical presets for Color2EInk (v1.2 Crystal-Clear Edition).

Design principle (Zero-Fog Display Physics on IPS/OLED):
  - NEVER fake lower brightness by crushing white into muddy gray (0.86) and
    lifting black into milky gray (0.09) while hardware LED backlight sits at 70%!
    That creates a frosted-glass veil.
  - Instead: keep software dynamic range CRISP & TRANSPARENT (jet-black ink
    0.000..0.015 + clean airy paper 0.945..0.965, ultra-subtle grain 0.000..0.004)
    and tame glare via PHYSICAL DDC/CI / WMI hardware backlight!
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
    # Clean reflective paper white-point (sRGB 0..1)
    paper_rgb: Tuple[float, float, float]
    # Deep jet-ink black-point (sRGB 0..1; 0.0 = zero milky fog on IPS!)
    ink_rgb: Tuple[float, float, float]
    invert: bool = False
    # Tone mapping
    contrast: float = 1.16
    gamma: float = 1.06
    white_clip: float = 1.00
    black_crush: float = 0.03
    # High-DPI 300PPI text & hairline UI border crispness
    sharpen: float = 0.65
    ink_thickening: float = 0.48
    border_enhance: float = 0.85
    chroma_edge: float = 0.45
    # Color ink retention (0.0 = pure monochrome, 0.16 = Kaleido 3 muted color ink)
    color_retention: float = 0.0
    # Physical paper texture (kept ultra-clean at 109PPI to avoid frosted-film haze; user can boost via slider)
    grain: float = 0.002
    fiber: float = 0.000
    carta_levels: float = 0.0  # 0 = smooth high-bit, 16 = Carta 1300 4-bit stepped
    dither: float = 0.70
    vignette: float = 0.00
    blue_cut: float = 0.08
    target_fps: float = 60.0
    # Hardware backlight recommendation (0..100)
    recommended_brightness: int = 28
    recommended_contrast: int = 55

    def to_dict(self) -> dict:
        return asdict(self)

    def copy(self) -> "EInkPreset":
        return EInkPreset(**asdict(self))


PRESETS: Dict[str, EInkPreset] = {
    "carta1300": EInkPreset(
        key="carta1300",
        name="Carta 1300 (Crystal 300PPI B&W)",
        name_zh="旗舰 Carta 1300 · 通透刀刻黑白",
        description="Crystal-clear 300PPI flagship monochrome E-Ink: zero milky haze, jet-black ink, airy matte paper, crisp 1px UI borders.",
        paper_rgb=(0.955, 0.953, 0.938),
        ink_rgb=(0.000, 0.000, 0.000),
        invert=False,
        contrast=1.18,
        gamma=1.06,
        white_clip=1.00,
        black_crush=0.035,
        sharpen=0.68,
        ink_thickening=0.50,
        border_enhance=0.85,
        chroma_edge=0.48,
        color_retention=0.0,
        grain=0.002,
        fiber=0.000,
        carta_levels=0.0,
        dither=0.70,
        vignette=0.00,
        blue_cut=0.06,
        target_fps=60.0,
        recommended_brightness=28,
        recommended_contrast=56,
    ),
    "carta16": EInkPreset(
        key="carta16",
        name="Carta 16-Level Crisp Dither",
        name_zh="经典 16 阶墨水 · 物理抖动",
        description="Crisp 4-bit (16-level) electrophoretic E-Ink quantization with zero-flicker static blue-noise dithering and deep black ink.",
        paper_rgb=(0.948, 0.945, 0.928),
        ink_rgb=(0.000, 0.000, 0.000),
        invert=False,
        contrast=1.22,
        gamma=1.08,
        white_clip=1.00,
        black_crush=0.04,
        sharpen=0.72,
        ink_thickening=0.54,
        border_enhance=0.90,
        chroma_edge=0.52,
        color_retention=0.0,
        grain=0.004,
        fiber=0.002,
        carta_levels=16.0,
        dither=0.80,
        vignette=0.00,
        blue_cut=0.08,
        target_fps=60.0,
        recommended_brightness=28,
        recommended_contrast=58,
    ),
    "kindle_warm": EInkPreset(
        key="kindle_warm",
        name="Kindle Warm Paper (4800K)",
        name_zh="Kindle 暖白纸 · 通透护眼",
        description="Clean warm Japanese book paper with gentle blue-light reduction and crisp dark charcoal ink—zero muddy haze.",
        paper_rgb=(0.962, 0.934, 0.870),
        ink_rgb=(0.012, 0.010, 0.008),
        invert=False,
        contrast=1.14,
        gamma=1.05,
        white_clip=1.00,
        black_crush=0.025,
        sharpen=0.60,
        ink_thickening=0.45,
        border_enhance=0.80,
        chroma_edge=0.40,
        color_retention=0.0,
        grain=0.004,
        fiber=0.003,
        carta_levels=0.0,
        dither=0.65,
        vignette=0.00,
        blue_cut=0.18,
        target_fps=60.0,
        recommended_brightness=26,
        recommended_contrast=54,
    ),
    "kaleido3": EInkPreset(
        key="kaleido3",
        name="Kaleido 3 Color E-Ink",
        name_zh="Kaleido 3 淡彩墨 · 写代码推荐",
        description="Crystal-clear paper with calm 16% CMYK-like muted color ink. Keeps code errors, links & diffs sharp without neon fatigue.",
        paper_rgb=(0.960, 0.954, 0.932),
        ink_rgb=(0.000, 0.000, 0.000),
        invert=False,
        contrast=1.15,
        gamma=1.04,
        white_clip=1.00,
        black_crush=0.025,
        sharpen=0.62,
        ink_thickening=0.42,
        border_enhance=0.75,
        chroma_edge=0.28,
        color_retention=0.16,
        grain=0.000,
        fiber=0.000,
        carta_levels=0.0,
        dither=0.65,
        vignette=0.00,
        blue_cut=0.10,
        target_fps=60.0,
        recommended_brightness=30,
        recommended_contrast=55,
    ),
    "remarkable": EInkPreset(
        key="remarkable",
        name="reMarkable Studio Crisp",
        name_zh="reMarkable 纯净画纸 · 文献/图表",
        description="Ultra-clean neutral studio drafting paper with razor-sharp fine lines for PDFs, schematics, math formulas & dense text.",
        paper_rgb=(0.952, 0.958, 0.956),
        ink_rgb=(0.000, 0.000, 0.000),
        invert=False,
        contrast=1.20,
        gamma=1.06,
        white_clip=1.00,
        black_crush=0.03,
        sharpen=0.75,
        ink_thickening=0.48,
        border_enhance=0.90,
        chroma_edge=0.50,
        color_retention=0.0,
        grain=0.000,
        fiber=0.000,
        carta_levels=0.0,
        dither=0.70,
        vignette=0.00,
        blue_cut=0.03,
        target_fps=60.0,
        recommended_brightness=30,
        recommended_contrast=56,
    ),
    "night_ink": EInkPreset(
        key="night_ink",
        name="Midnight Charcoal Ink",
        name_zh="深夜深炭纸 · 零眩光暗读",
        description="Deep, crisp charcoal paper with clear warm bone-white typography for dark rooms—high legibility, zero washed-out fog.",
        paper_rgb=(0.845, 0.822, 0.775),  # Text color when inverted
        ink_rgb=(0.055, 0.058, 0.058),    # Deep crisp dark slate background when inverted
        invert=True,
        contrast=1.14,
        gamma=1.02,
        white_clip=1.00,
        black_crush=0.025,
        sharpen=0.52,
        ink_thickening=0.18,
        border_enhance=0.75,
        chroma_edge=0.34,
        color_retention=0.0,
        grain=0.002,
        fiber=0.000,
        carta_levels=0.0,
        dither=0.65,
        vignette=0.00,
        blue_cut=0.22,
        target_fps=60.0,
        recommended_brightness=18,
        recommended_contrast=52,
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
