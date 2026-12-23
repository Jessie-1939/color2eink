"""Unified Dual-Engine Orchestrator for Color2EInk.

Cleanly coordinates:
  - Engine Mode 'gpu_dx11'         : Native DX11 HLSL 300PPI physical paper & ink shader overlay
  - Engine Mode 'zero_latency_mag' : Native 240Hz 0ms Magnification.dll 5x5 paper/ink matrix
  - Engine Mode 'mhc2_icc'         : Native Windows 11 hardware MHC2 .icm per-monitor color profile

Guarantees mutual exclusion between engines so double-darkening never happens,
arms the fail-safe CrashGuard watchdog whenever display state is modified, and
always restores cleanly on exit or emergency reset.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .ddc_backlight import BacklightController, enumerate_backlights
from .dx11_engine import DX11OverlayController, project_root
from .font_tuner import apply_eink_typography, restore_original_typography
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
        self.dx11 = DX11OverlayController()
        self.backlight = BacklightController()
        self.watchdog = CrashGuardClient()

        self.active: bool = False
        self.engine_mode: str = "gpu_dx11"  # 'gpu_dx11' | 'zero_latency_mag' | 'mhc2_icc'
        self.monitor_target: str = "ALL"    # 'ALL' or e.g. '\\\\.\\DISPLAY2'
        self.current_preset: EInkPreset = get_preset("carta1300")
        self.sync_backlight: bool = False
        # True Global Hybrid Mode: pairs DWM Magnification with DX11 Spatial Overlay
        # so IME candidate boxes, Taskbar, Start Menu & Alt+Tab NEVER leak color!
        self.global_color_guard: bool = True

    @staticmethod
    def _compute_hybrid_sat(preset: EInkPreset) -> float:
        if preset.color_retention <= 0.001:
            return 0.0
        # sqrt(target) makes Mag_pass * DX11_pass == target with gain k=1.0 (zero noise amplification!)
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
            self.engine_mode = engine_mode
        if monitor_target is not None:
            self.monitor_target = monitor_target
        if sync_backlight is not None:
            self.sync_backlight = sync_backlight
        if global_color_guard is not None:
            self.global_color_guard = global_color_guard

        self.watchdog.arm()
        msg_parts: List[str] = []

        if self.engine_mode == "gpu_dx11":
            use_hybrid = bool(self.global_color_guard)
            sat_mag = self._compute_hybrid_sat(self.current_preset) if use_hybrid else 0.0

            if use_hybrid:
                mag_ok = self.mag.apply_preset(self.current_preset, sat_override=sat_mag)
                if not mag_ok:
                    use_hybrid = False
                    sat_mag = 0.0
            else:
                if self.mag.is_active:
                    self.mag.reset()

            ok = self.dx11.start(
                self.current_preset,
                monitor=self.monitor_target,
                hybrid_mag_active=use_hybrid,
                hybrid_sat_mag=sat_mag,
            )
            if not ok:
                # Automatic graceful fallback to zero-latency Magnification engine
                self.mag.apply_preset(self.current_preset)
                self.active = True
                return True, "DX11 overlay unavailable; fell back to Zero-Latency Magnification engine."
            self.active = True
            mode_tag = "全局混合 300PPI (含输入法/任务栏)" if use_hybrid else "单屏独立 DX11 300PPI"
            msg_parts.append(f"{mode_tag} [{self.current_preset.name}] on {self.monitor_target}")

        elif self.engine_mode == "zero_latency_mag":
            if self.dx11.is_running():
                self.dx11.stop()
            ok = self.mag.apply_preset(self.current_preset)
            if not ok:
                return False, "Magnification.dll failed to apply color effect."
            self.active = True
            msg_parts.append(f"Zero-Latency 240Hz E-Ink active [{self.current_preset.name}]")

        elif self.engine_mode == "mhc2_icc":
            if self.dx11.is_running():
                self.dx11.stop()
            if self.mag.is_active:
                self.mag.reset()
            paths = export_all_profiles(self.profiles_dir())
            icm = paths[self.current_preset.key]
            ok, mhc_msg = install_and_bind_mhc2_profile(icm, target_gdi_name=self.monitor_target)
            if not ok:
                return False, mhc_msg
            self.active = True
            msg_parts.append(mhc_msg)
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
        if self.engine_mode == "gpu_dx11":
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
            else:
                self.dx11.start(
                    self.current_preset,
                    monitor=self.monitor_target,
                    hybrid_mag_active=use_hybrid,
                    hybrid_sat_mag=sat_mag,
                )
        elif self.engine_mode == "zero_latency_mag":
            self.mag.apply_preset(self.current_preset)

    def disable(self, restore_backlight: bool = True) -> Tuple[bool, str]:
        if self.dx11.is_running():
            self.dx11.stop()
        if self.mag.is_active:
            self.mag.reset()
        if self.engine_mode == "mhc2_icc":
            unbind_mhc2_profiles(target_gdi_name=self.monitor_target)
        if restore_backlight:
            self.backlight.restore()
        self.active = False
        self.watchdog.disarm()
        return True, "Original display colors & backlight restored."

    def toggle(self) -> Tuple[bool, str]:
        if self.active:
            return self.disable(restore_backlight=self.sync_backlight)
        return self.enable()

    def toggle_gpu_vs_native(self) -> Tuple[bool, str]:
        next_mode = "zero_latency_mag" if self.engine_mode == "gpu_dx11" else "gpu_dx11"
        self.engine_mode = next_mode
        if self.active:
            return self.enable(engine_mode=next_mode)
        return True, f"Switched engine mode to {next_mode}."

    def emergency_reset(self) -> Tuple[bool, str]:
        self.active = False
        self.dx11.stop()
        self.mag.reset()
        unbind_mhc2_profiles(target_gdi_name="ALL")
        self.backlight.restore()
        self.watchdog.disarm()
        emergency_restore_all()
        return True, "Emergency reset completed: all filters, overlays, MHC2 profiles & backlights restored."

    def close(self) -> None:
        try:
            self.disable(restore_backlight=True)
        finally:
            self.dx11.close()
            self.mag.close()
            self.watchdog.disarm()
