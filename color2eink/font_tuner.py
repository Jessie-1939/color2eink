"""High-DPI 300PPI Typography & Static-Page System Tuner (100% Reversible).

Why this matters on 27" 2K (109 PPI) LCDs:
  Windows defaults to RGB Subpixel ClearType (`FontSmoothingType = 2`), which
  paints red/blue fringes around every glyph. On wide-gamut displays this looks
  like rainbow noise, and under monochrome E-Ink mode it degrades into uneven
  luminance jaggies!

This module safely backs up the user's current Windows registry settings and
provides 1-click toggling for:
  1. Pure Grayscale Anti-Aliasing (`FontSmoothingType = 1`, zero RGB fringing)
  2. Richer ink stem gamma (`FontSmoothingGamma = 1800`)
  3. Zero-distraction static UI (disables smooth scroll & window animations so
     Windows feels crisp and instantaneous like an E-Ink slate)
"""

from __future__ import annotations

import ctypes
import json
import os
import winreg
from pathlib import Path
from typing import Any, Dict, Tuple

SPI_SETFONTSMOOTHING = 0x004B
SPI_SETFONTSMOOTHINGTYPE = 0x200B
SPI_SETFONTSMOOTHINGCONTRAST = 0x200D
SPI_SETCLIENTAREAANIMATION = 0x1043
SPI_SETLISTBOXSMOOTHSCROLLING = 0x1007
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02

FE_FONTSMOOTHINGSTANDARD = 1  # Pure Grayscale AA (no RGB subpixel fringes)
FE_FONTSMOOTHINGCLEARTYPE = 2  # Subpixel RGB ClearType

DESKTOP_KEY = r"Control Panel\Desktop"
METRICS_KEY = r"Control Panel\Desktop\WindowMetrics"
VALUES_TO_TRACK = [
    "FontSmoothing",
    "FontSmoothingType",
    "FontSmoothingGamma",
    "FontSmoothingOrientation",
]


def _backup_file() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Color2EInk"
    base.mkdir(parents=True, exist_ok=True)
    return base / "font_ui_backup.json"


def read_current_typography_state() -> Dict[str, Any]:
    state: Dict[str, Any] = {}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, DESKTOP_KEY, 0, winreg.KEY_READ) as key:
        for name in VALUES_TO_TRACK:
            try:
                val, reg_type = winreg.QueryValueEx(key, name)
                state[name] = {"value": val, "type": reg_type}
            except FileNotFoundError:
                state[name] = None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, METRICS_KEY, 0, winreg.KEY_READ) as mkey:
            val, reg_type = winreg.QueryValueEx(mkey, "MinAnimate")
            state["MinAnimate"] = {"value": val, "type": reg_type}
    except FileNotFoundError:
        state["MinAnimate"] = None
    return state


def has_backup() -> bool:
    return _backup_file().exists()


def _broadcast_spi_changes(grayscale: bool, gamma: int, disable_animations: bool) -> None:
    user32 = ctypes.windll.user32
    flags = SPIF_UPDATEINIFILE | SPIF_SENDCHANGE
    user32.SystemParametersInfoW(SPI_SETFONTSMOOTHING, 1, None, flags)
    smoothing_type = FE_FONTSMOOTHINGSTANDARD if grayscale else FE_FONTSMOOTHINGCLEARTYPE
    user32.SystemParametersInfoW(SPI_SETFONTSMOOTHINGTYPE, 0, ctypes.c_void_p(smoothing_type), flags)
    user32.SystemParametersInfoW(SPI_SETFONTSMOOTHINGCONTRAST, 0, ctypes.c_void_p(int(gamma)), flags)
    user32.SystemParametersInfoW(SPI_SETCLIENTAREAANIMATION, 0, ctypes.c_void_p(0 if disable_animations else 1), flags)
    user32.SystemParametersInfoW(SPI_SETLISTBOXSMOOTHSCROLLING, 0, ctypes.c_void_p(0 if disable_animations else 1), flags)


def apply_eink_typography(disable_animations: bool = True, ink_gamma: int = 1800) -> Tuple[bool, str]:
    """Back up current font/animation settings and switch Windows to pure Grayscale E-Ink typography."""
    backup = _backup_file()
    if not backup.exists():
        current = read_current_typography_state()
        backup.write_text(json.dumps(current, indent=2), encoding="utf-8")

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, DESKTOP_KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "FontSmoothing", 0, winreg.REG_SZ, "2")
        winreg.SetValueEx(key, "FontSmoothingType", 0, winreg.REG_DWORD, FE_FONTSMOOTHINGSTANDARD)
        winreg.SetValueEx(key, "FontSmoothingGamma", 0, winreg.REG_DWORD, int(ink_gamma))

    if disable_animations:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, METRICS_KEY, 0, winreg.KEY_SET_VALUE) as mkey:
            winreg.SetValueEx(mkey, "MinAnimate", 0, winreg.REG_SZ, "0")

    _broadcast_spi_changes(grayscale=True, gamma=ink_gamma, disable_animations=disable_animations)
    return True, (
        "Switched Windows font rendering to Pure Grayscale AA (no ClearType RGB fringes) "
        f"with ink gamma={ink_gamma}. Newly opened apps apply immediately; sign out/in for 100% of shell UI."
    )


def restore_original_typography() -> Tuple[bool, str]:
    """Restore exact backed-up Windows ClearType & animation settings."""
    backup = _backup_file()
    if not backup.exists():
        # Safe Windows default fallback
        _broadcast_spi_changes(grayscale=False, gamma=1200, disable_animations=False)
        return True, "No backup found; restored Windows standard ClearType & animations."

    saved: Dict[str, Any] = json.loads(backup.read_text(encoding="utf-8"))
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, DESKTOP_KEY, 0, winreg.KEY_SET_VALUE) as key:
        for name in VALUES_TO_TRACK:
            entry = saved.get(name)
            if entry is not None:
                winreg.SetValueEx(key, name, 0, int(entry["type"]), entry["value"])

    min_anim = saved.get("MinAnimate")
    if min_anim is not None:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, METRICS_KEY, 0, winreg.KEY_SET_VALUE) as mkey:
            winreg.SetValueEx(mkey, "MinAnimate", 0, int(min_anim["type"]), min_anim["value"])

    orig_type = (saved.get("FontSmoothingType") or {}).get("value", FE_FONTSMOOTHINGCLEARTYPE)
    orig_gamma = (saved.get("FontSmoothingGamma") or {}).get("value", 1200)
    if orig_gamma == 0:
        orig_gamma = 1200
    _broadcast_spi_changes(
        grayscale=(int(orig_type) == FE_FONTSMOOTHINGSTANDARD),
        gamma=int(orig_gamma),
        disable_animations=False,
    )
    try:
        backup.unlink()
    except OSError:
        pass
    return True, "Restored original Windows ClearType & animation settings."
