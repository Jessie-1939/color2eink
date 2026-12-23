"""Unified Multi-Pipeline Orchestrator for Color2EInk v2.0.

Engine Modes:
  - 'native_240hz' (FLAGSHIP DEFAULT):
      Windows Magnification.dll (global paper/desaturation covering IME, Taskbar,
      Alt+Tab) + Hardware 16-bit GPU Gamma LUT (`SetDeviceGammaRamp` `pow(x, gamma)`).
      -> Full 240Hz/220Hz smoothness, 0.0ms lag, 0% GPU load, silky Retina-smooth
         typography & crisp 1px UI borders, ZERO overlay window!
  - 'mhc2_icc':
      Windows 11 Native Hardware MHC2 ICC v4.3 `.icm` profile per-monitor.
      -> 0 background process, per-monitor selective, 0 anti-cheat footprint.
  - 'gpu_dx11':
      Optional 120Hz high-precision Native DX11 HLSL overlay for advanced spatial
      features (Carta 16-level static dithering, paper grain, custom sharpening).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .ddc_backlight import BacklightController
from .dx11_engine import DX11OverlayController, project_root
from .gamma_lut import HardwareGammaEngine
from .mag_engine import MagnificationEngine
from .mhc2_icc import (
    export_all_profiles,
    install_and_bind_mhc2_profile,
    list_display_color_targets,
    unbind_mhc2_profiles,
)
from .presets import EInkPreset, get_preset
from .watchdog import CrashGuardClient, emergency_restore_all


class Color2EInkOrchestrator:
    def __init__(self) -> None:
        self.mag = MagnificationEngine()
        self.gamma_lut = HardwareGammaEngine()
        self.dx11 = DX11OverlayController()
        self.backlight = BacklightController()
        self.watchdog = CrashGuardClient()

        self.active: bool = False
        self.engine_mode: str = "native_240hz"  # 'native_240hz' | 'mhc2_icc' | 'gpu_dx11'
        self.monitor_target: str = "ALL"
        self.current_preset: EInkPreset = get_preset("carta1300")
        self.sync_backlight: bool = False
        self.global_color_guard: bool = True

    @staticmethod
    def _compute_hybrid_sat(preset: EInkPreset) -> float:
        if preset.color_retention <= 0.001:
            return 0.0
        return max(0.32, min(0.55, math.sqrt(preset.color_retention)))

    def profiles_dir(self) -> Path:
        return project_root() / "profiles"

    def list_monitors(self) -> List[Dict[str, object]]:
        dxgi = self.dx11.list_dxgi_monitors()
        color_targets = {str(t["gdi_name"]).lower(): t for t in list_display_color_targets()}
        merged: List[Dict[str, object]] = []
        for m in dxgi:
            dev = str(m["device"])
            ct = color_targets.get(dev.lower(), {})
            friendly = str(ct.get("friendly_name") or dev)
            merged.append({
                "device": dev,
                "friendly_name": friendly,
                "resolution": m["resolution"],
                "label": f"{friendly} ({dev}, {m['resolution']})",
            })
        return merged

    def enable(
        self,
        preset: Optional[EInkPreset] = None,
        engine_mode: Optional[str] = None,
        monitor_target: Optional[str] = None,
        sync_backlight: Optional[bool] = None,
        global_color_guard: Optional[bool] = None,
    ) -> Tuple[bool, str]:
        if preset is not None:
            self.current_preset = preset.copy()
        if engine_mode is not None:
            # Backward-compatible alias
            self.engine_mode = "native_240hz" if engine_mode == "zero_latency_mag" else engine_mode
        if monitor_target is not None:
            self.monitor_target = monitor_target
        if sync_backlight is not None:
            self.sync_backlight = sync_backlight
        if global_color_guard is not None:
            self.global_color_guard = global_color_guard

        self.watchdog.arm()
        msg_parts: List[str] = []

        if self.engine_mode == "native_240hz":
            if self.dx11.is_running():
                self.dx11.stop()
            ok_mag = self.mag.apply_preset(self.current_preset)
            ok_gam, gam_msg = self.gamma_lut.apply_preset(
                self.current_preset,
                target_device=self.monitor_target,
                apply_paper_tint=False,  # Mag already applies exact paper whitepoint cleanly!
            )
            if not ok_mag and not ok_gam:
                return False, "Failed to activate 240Hz native hardware E-Ink pipeline."
            self.active = True
            if ok_mag and ok_gam:
                msg_parts.append(
                    f"240Hz 原生硬件水墨 [{self.current_preset.name_zh}] (Gamma={self.current_preset.gamma:.2f}, 0延迟/含输入法任务栏)"
                )
            elif not ok_mag and ok_gam:
                msg_parts.append(
                    f"警告：全局色彩通道被旧窗口或系统放大镜占用，仅启用了硬件 Gamma={self.current_preset.gamma:.2f}（请关闭旧 Color2EInk 窗口后重试）"
                )
            else:
                msg_parts.append(f"240Hz 原生水墨 [{self.current_preset.name_zh}] (仅全局色彩层)")

        elif self.engine_mode == "mhc2_icc":
            if self.dx11.is_running():
                self.dx11.stop()
            if self.mag.is_active:
                self.mag.reset()
            if self.gamma_lut.is_active:
                self.gamma_lut.reset()
            paths = export_all_profiles(self.profiles_dir())
            icm = paths[self.current_preset.key]
            ok, mhc_msg = install_and_bind_mhc2_profile(icm, target_gdi_name=self.monitor_target)
            if not ok:
                return False, mhc_msg
            self.active = True
            msg_parts.append(mhc_msg)

        elif self.engine_mode == "gpu_dx11":
            # Reset hardware gamma LUT so DX11 shader handles the exact optical gamma curve once
            if self.gamma_lut.is_active:
                self.gamma_lut.reset()
            use_hybrid = bool(self.global_color_guard)
            sat_mag = self._compute_hybrid_sat(self.current_preset) if use_hybrid else 0.0
            if use_hybrid:
                if not self.mag.apply_preset(self.current_preset, sat_override=sat_mag):
                    use_hybrid = False
                    sat_mag = 0.0
            elif self.mag.is_active:
                self.mag.reset()

            ok = self.dx11.start(
                self.current_preset,
                monitor=self.monitor_target,
                hybrid_mag_active=use_hybrid,
                hybrid_sat_mag=sat_mag,
            )
            if not ok:
                # Graceful fallback to 240Hz native hardware engine
                self.mag.apply_preset(self.current_preset)
                self.gamma_lut.apply_preset(self.current_preset, target_device=self.monitor_target)
                self.active = True
                return True, "DX11 overlay unavailable; fell back to 240Hz native hardware engine."
            self.active = True
            msg_parts.append(
                f"DX11 高级着色器 ({int(self.current_preset.target_fps)}Hz) [{self.current_preset.name_zh}] on {self.monitor_target}"
            )
        else:
            return False, f"Unknown engine mode: {self.engine_mode}"

        if self.sync_backlight:
            b_ok, b_msg = self.backlight.set_paper_luminance(
                brightness=self.current_preset.recommended_brightness,
                contrast=self.current_preset.recommended_contrast,
                target_device=self.monitor_target,
            )
            if b_ok:
                msg_parts.append(b_msg)

        return True, " | ".join(msg_parts)

    def update_live_params(self, preset: EInkPreset) -> None:
        """Push live optical tweaks instantaneously while active."""
        self.current_preset = preset.copy()
        if not self.active:
            return

        if self.engine_mode == "native_240hz":
            self.mag.apply_preset(self.current_preset)
            self.gamma_lut.apply_preset(
                self.current_preset,
                target_device=self.monitor_target,
                apply_paper_tint=False,
            )
        elif self.engine_mode == "gpu_dx11":
            use_hybrid = bool(self.global_color_guard)
            sat_mag = self._compute_hybrid_sat(self.current_preset) if use_hybrid else 0.0
            if use_hybrid:
                self.mag.apply_preset(self.current_preset, sat_override=sat_mag)
            elif self.mag.is_active:
                self.mag.reset()
            if self.dx11.is_running():
                self.dx11.push_state(
                    self.current_preset,
                    enabled=True,
                    shutdown=False,
                    hybrid_mag_active=use_hybrid,
                    hybrid_sat_mag=sat_mag,
                )

    def disable(self, restore_backlight: bool = True) -> Tuple[bool, str]:
        if self.dx11.is_running():
            self.dx11.stop()
        if self.mag.is_active:
            self.mag.reset()
        if self.gamma_lut.is_active:
            self.gamma_lut.reset()
        if self.engine_mode == "mhc2_icc":
            unbind_mhc2_profiles(target_gdi_name=self.monitor_target)
        if restore_backlight:
            self.backlight.restore()
        self.active = False
        self.watchdog.disarm()
        return True, "已还原显示器原彩、硬件 Gamma 与背光。"

    def toggle(self) -> Tuple[bool, str]:
        if self.active:
            return self.disable(restore_backlight=self.sync_backlight)
        return self.enable()

    def toggle_gpu_vs_native(self) -> Tuple[bool, str]:
        next_mode = "gpu_dx11" if self.engine_mode == "native_240hz" else "native_240hz"
        self.engine_mode = next_mode
        if self.active:
            return self.enable(engine_mode=next_mode)
        return True, f"Switched engine mode to {next_mode}."

    def emergency_reset(self) -> Tuple[bool, str]:
        self.active = False
        self.dx11.stop()
        self.mag.reset()
        self.gamma_lut.reset()
        unbind_mhc2_profiles(target_gdi_name="ALL")
        self.backlight.restore()
        self.watchdog.disarm()
        emergency_restore_all()
        return True, "紧急全还原完成：色彩、硬件 Gamma、叠加层、MHC2 与背光已全部恢复。"

    def close(self) -> None:
        try:
            self.disable(restore_backlight=True)
        finally:
            self.dx11.close()
            self.mag.close()
            self.gamma_lut.close()
            self.watchdog.disarm()
