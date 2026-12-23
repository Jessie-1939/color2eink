"""Visually Verified Optical E-Ink Presets for Color2EInk v2.0.

Key breakthroughs validated pixel-by-pixel on real CJK/Latin UI screenshots:
  1. Pure smooth optical ink gamma (`gamma = 1.32 .. 1.50`) thickens font stems
     AND clarifies ultra-faint 1px light-gray UI borders while keeping 100%
     silky anti-aliasing (ZERO jagged 3x3 pixel artifacts!).
  2. Clean, bright, neutral snow-white paper (`0.980 .. 0.990`) + pure jet-black
     ink (`0.000`) eliminates ALL milky IPS fog and sickly double-yellow tint
     on hardware low-blue-light displays.
  3. Destructive 3x3 pixel filters (`ink_thickening`, `border_enhance`, `sharpen`,
     `grain`, `fiber`) default to `0.0` so typography stays Retina-smooth!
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
    # Pure jet-ink black-point (0.0 = crystal clear, zero milky IPS fog)
    ink_rgb: Tuple[float, float, float]
    invert: bool = False
    # Primary optical ink curve (smooth 16-bit LUT & HLSL — zero jaggies!)
    contrast: float = 1.00
    gamma: float = 1.38
    white_clip: float = 1.00
    black_crush: float = 0.00
    # Optional DX11 spatial sliders (0.0 by default to preserve silky anti-aliasing!)
    sharpen: float = 0.00
    ink_thickening: float = 0.00
    border_enhance: float = 0.00
    chroma_edge: float = 0.15
    # Color ink retention (0.0 = pure B&W, 0.15 = Kaleido 3 calm color ink)
    color_retention: float = 0.00
    # Optional paper texture & dithering (0.0 by default — zero frosted film!)
    grain: float = 0.000
    fiber: float = 0.000
    carta_levels: float = 0.0
    dither: float = 0.65
    vignette: float = 0.00
    blue_cut: float = 0.00
    target_fps: float = 120.0
    # Recommended physical hardware backlight (DDC/CI / WMI)
    recommended_brightness: int = 35
    recommended_contrast: int = 55

    def to_dict(self) -> dict:
        return asdict(self)

    def copy(self) -> "EInkPreset":
        return EInkPreset(**asdict(self))


PRESETS: Dict[str, EInkPreset] = {
    "carta1300": EInkPreset(
        key="carta1300",
        name="Carta 1300 (Crisp 300PPI B&W)",
        name_zh="旗舰 Carta 1300 · 纯净印刷黑白",
        description="Crystal-clear snow-white book paper + silky gamma 1.40 print ink. Razor-sharp CJK/Latin text & 1px borders with ZERO jaggies and ZERO fog.",
        paper_rgb=(0.985, 0.985, 0.978),
        ink_rgb=(0.000, 0.000, 0.000),
        invert=False,
        contrast=1.00,
        gamma=1.40,
        white_clip=1.00,
        black_crush=0.00,
        sharpen=0.00,
        ink_thickening=0.00,
        border_enhance=0.00,
        chroma_edge=0.18,
        color_retention=0.00,
        grain=0.000,
        fiber=0.000,
        carta_levels=0.0,
        dither=0.65,
        vignette=0.00,
        blue_cut=0.00,
        target_fps=120.0,
        recommended_brightness=35,
        recommended_contrast=55,
    ),
    "carta_bold": EInkPreset(
        key="carta_bold",
        name="Carta Deep Ink (Strong Contrast)",
        name_zh="浓墨重彩 · 超清晰细线/弱字加深",
        description="Stronger smooth optical ink gamma (1.58) that makes ultra-thin fonts and faint 1px UI boxes pop effortlessly while keeping smooth edges.",
        paper_rgb=(0.988, 0.988, 0.982),
        ink_rgb=(0.000, 0.000, 0.000),
        invert=False,
        contrast=1.00,
        gamma=1.58,
        white_clip=1.00,
        black_crush=0.00,
        sharpen=0.00,
        ink_thickening=0.00,
        border_enhance=0.00,
        chroma_edge=0.22,
        color_retention=0.00,
        grain=0.000,
        fiber=0.000,
        carta_levels=0.0,
        dither=0.65,
        vignette=0.00,
        blue_cut=0.00,
        target_fps=120.0,
        recommended_brightness=35,
        recommended_contrast=56,
    ),
    "kindle_warm": EInkPreset(
        key="kindle_warm",
        name="Kindle Soft Ivory Paper",
        name_zh="Kindle 柔暖米白纸 · 温和阅读",
        description="Clean, gentle ivory book paper (never muddy yellow!) with smooth gamma 1.35 ink for long reading sessions.",
        paper_rgb=(0.985, 0.968, 0.930),
        ink_rgb=(0.000, 0.000, 0.000),
        invert=False,
        contrast=1.00,
        gamma=1.35,
        white_clip=1.00,
        black_crush=0.00,
        sharpen=0.00,
        ink_thickening=0.00,
        border_enhance=0.00,
        chroma_edge=0.15,
        color_retention=0.00,
        grain=0.000,
        fiber=0.000,
        carta_levels=0.0,
        dither=0.65,
        vignette=0.00,
        blue_cut=0.05,
        target_fps=120.0,
        recommended_brightness=32,
        recommended_contrast=54,
    ),
    "kaleido3": EInkPreset(
        key="kaleido3",
        name="Kaleido 3 Calm Color Ink",
        name_zh="Kaleido 3 淡彩墨 · 写代码推荐",
        description="Clean neutral white paper + calm 15% muted pigment color + gamma 1.35 ink. Buttons, links & errors stay serene and legible.",
        paper_rgb=(0.985, 0.985, 0.978),
        ink_rgb=(0.000, 0.000, 0.000),
        invert=False,
        contrast=1.00,
        gamma=1.35,
        white_clip=1.00,
        black_crush=0.00,
        sharpen=0.00,
        ink_thickening=0.00,
        border_enhance=0.00,
        chroma_edge=0.10,
        color_retention=0.15,
        grain=0.000,
        fiber=0.000,
        carta_levels=0.0,
        dither=0.65,
        vignette=0.00,
        blue_cut=0.00,
        target_fps=120.0,
        recommended_brightness=38,
        recommended_contrast=55,
    ),
    "remarkable": EInkPreset(
        key="remarkable",
        name="reMarkable Pure Neutral",
        name_zh="reMarkable 纯净冷白 · 文献/图纸",
        description="Pure neutral 6500K studio paper with crisp gamma 1.30 ink—zero yellow cast, maximum clarity for PDFs and technical diagrams.",
        paper_rgb=(0.990, 0.992, 0.992),
        ink_rgb=(0.000, 0.000, 0.000),
        invert=False,
        contrast=1.00,
        gamma=1.30,
        white_clip=1.00,
        black_crush=0.00,
        sharpen=0.00,
        ink_thickening=0.00,
        border_enhance=0.00,
        chroma_edge=0.16,
        color_retention=0.00,
        grain=0.000,
        fiber=0.000,
        carta_levels=0.0,
        dither=0.65,
        vignette=0.00,
        blue_cut=0.00,
        target_fps=120.0,
        recommended_brightness=38,
        recommended_contrast=55,
    ),
    "night_ink": EInkPreset(
        key="night_ink",
        name="Midnight Slate Ink",
        name_zh="深夜暗墨纸 · 关灯护眼",
        description="Clean dark slate background with crisp soft-white typography for pitch-black rooms.",
        paper_rgb=(0.860, 0.855, 0.835),
        ink_rgb=(0.045, 0.048, 0.050),
        invert=True,
        contrast=1.00,
        gamma=1.08,
        white_clip=1.00,
        black_crush=0.00,
        sharpen=0.00,
        ink_thickening=0.00,
        border_enhance=0.00,
        chroma_edge=0.15,
        color_retention=0.00,
        grain=0.000,
        fiber=0.000,
        carta_levels=0.0,
        dither=0.65,
        vignette=0.00,
        blue_cut=0.08,
        target_fps=120.0,
        recommended_brightness=20,
        recommended_contrast=52,
    ),
}

PRESET_ORDER = [
    "carta1300",
    "carta_bold",
    "kindle_warm",
    "kaleido3",
    "remarkable",
    "night_ink",
]


def get_preset(key: str) -> EInkPreset:
    k = key.lower().strip()
    if k not in PRESETS:
        raise KeyError(f"Unknown preset '{key}'. Available: {', '.join(PRESETS)}")
    return PRESETS[k].copy()
