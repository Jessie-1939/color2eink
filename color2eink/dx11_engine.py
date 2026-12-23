"""Engine 2 Controller: Native DX11 HLSL Fullscreen E-Ink Overlay + Shared Memory IPC.

Writes real-time shader parameters directly into Windows Named Shared Memory
(`Local\\Color2EInkSharedParams_v1`) so dragging sliders in the UI updates the
live 2K/4K HLSL GPU shader with 0ms delay and zero disk I/O.
"""

from __future__ import annotations

import mmap
import os
import struct
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional

from .presets import EInkPreset

SHARED_MEM_NAME = "Local\\Color2EInkSharedParams_v2"
SHARED_MAGIC = 0x45494E4B  # 'EINK'
# Matches `struct SharedEInkState` in native/src/super_eink_overlay.cpp
# 4 uint32 (16B) + 28 floats (112B) = 128 bytes
SHARED_STRUCT_FMT = "<4I28f"
SHARED_STRUCT_SIZE = struct.calcsize(SHARED_STRUCT_FMT)


def project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def overlay_exe_path() -> Path:
    return project_root() / "bin" / "super_eink_overlay.exe"


def hlsl_shader_path() -> Path:
    return project_root() / "native" / "shaders" / "super_eink.hlsl"


class DX11OverlayController:
    """Manages the native DirectX 11 overlay process and live Shared Memory IPC."""

    def __init__(self) -> None:
        self._proc: Optional[subprocess.Popen] = None
        self._mmap: Optional[mmap.mmap] = None
        self._seq: int = 0
        self._monitor_filter: str = "ALL"

    def _ensure_mmap(self) -> mmap.mmap:
        if self._mmap is None:
            self._mmap = mmap.mmap(-1, SHARED_STRUCT_SIZE, tagname=SHARED_MEM_NAME, access=mmap.ACCESS_WRITE)
        return self._mmap

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def list_dxgi_monitors(self) -> List[Dict[str, object]]:
        exe = overlay_exe_path()
        if not exe.exists():
            return []
        try:
            res = subprocess.run(
                [str(exe), "--list"],
                capture_output=True,
                text=True,
                timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            monitors: List[Dict[str, object]] = []
            for line in res.stdout.splitlines():
                line = line.strip()
                if not line or "|" not in line:
                    continue
                parts = line.split("|")
                if len(parts) >= 6:
                    monitors.append({
                        "index": int(parts[0]),
                        "device": parts[1],
                        "adapter": parts[2],
                        "output": parts[3],
                        "rect": parts[4],
                        "resolution": parts[5],
                    })
            return monitors
        except Exception:
            return []

    def push_state(
        self,
        preset: EInkPreset,
        enabled: bool = True,
        shutdown: bool = False,
        hybrid_mag_active: bool = False,
        hybrid_sat_mag: float = 0.0,
    ) -> None:
        """Atomically publish live shader parameters to Shared Memory."""
        mm = self._ensure_mmap()
        self._seq += 1
        flags = (1 if enabled else 0) | (2 if shutdown else 0)
        data = struct.pack(
            SHARED_STRUCT_FMT,
            SHARED_MAGIC,
            2,
            self._seq,
            flags,
            preset.paper_rgb[0], preset.paper_rgb[1], preset.paper_rgb[2], 1.0 if enabled else 0.0,
            preset.ink_rgb[0], preset.ink_rgb[1], preset.ink_rgb[2], 1.0 if preset.invert else 0.0,
            preset.contrast, preset.gamma, preset.white_clip, preset.black_crush,
            preset.sharpen, preset.ink_thickening, preset.chroma_edge, preset.color_retention,
            preset.grain, preset.fiber, preset.carta_levels, preset.dither,
            preset.vignette, preset.blue_cut, preset.target_fps, preset.border_enhance,
            1.0 if hybrid_mag_active else 0.0, float(hybrid_sat_mag), 0.0, 0.0,
        )
        mm.seek(0)
        mm.write(data)

    def start(
        self,
        preset: EInkPreset,
        monitor: str = "ALL",
        hybrid_mag_active: bool = False,
        hybrid_sat_mag: float = 0.0,
    ) -> bool:
        exe = overlay_exe_path()
        shader = hlsl_shader_path()
        if not exe.exists():
            raise FileNotFoundError(f"Native DX11 overlay binary not built: {exe}. Run scripts/build_native.ps1.")
        if not shader.exists():
            raise FileNotFoundError(f"HLSL shader not found: {shader}")

        # If already running on a different monitor selection, restart cleanly
        if self.is_running() and monitor.upper() != self._monitor_filter.upper():
            self.stop()

        self.push_state(
            preset,
            enabled=True,
            shutdown=False,
            hybrid_mag_active=hybrid_mag_active,
            hybrid_sat_mag=hybrid_sat_mag,
        )

        if self.is_running():
            return True

        self._monitor_filter = monitor
        cmd = [str(exe), "--monitor", monitor, "--shader", str(shader)]
        self._proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        time.sleep(0.18)
        return self.is_running()

    def set_enabled(self, preset: EInkPreset, enabled: bool) -> None:
        if self.is_running():
            self.push_state(preset, enabled=enabled, shutdown=False)

    def stop(self) -> None:
        if self._mmap is not None:
            try:
                # Signal graceful shutdown bit
                self._seq += 1
                self._mmap.seek(0)
                self._mmap.write(struct.pack("<4I", SHARED_MAGIC, 1, self._seq, 2))
            except Exception:
                pass
        if self._proc is not None:
            try:
                self._proc.wait(timeout=1.5)
            except subprocess.TimeoutExpired:
                self._proc.terminate()
                try:
                    self._proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    self._proc.kill()
            self._proc = None

    def close(self) -> None:
        self.stop()
        if self._mmap is not None:
            try:
                self._mmap.close()
            except Exception:
                pass
            self._mmap = None
