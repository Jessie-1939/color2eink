"""Hardware Backlight & Contrast Controller: VESA DDC/CI + WMI Laptop eDP.

Matches physical display luminance to ambient paper reflectance:
  - External monitors (e.g. IPS/VA/OLED desktop displays): native VESA DDC/CI via `dxva2.dll`
  - Internal laptop panels (eDP): WMI `WmiMonitorBrightnessMethods`
  - Automatically snapshots original brightness/contrast before any adjustment
    so exiting or pressing the emergency hotkey restores exact factory values.
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
from ctypes import wintypes
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple


class PHYSICAL_MONITOR(ctypes.Structure):
    _fields_ = [
        ("hPhysicalMonitor", wintypes.HANDLE),
        ("szPhysicalMonitorDescription", wintypes.WCHAR * 128),
    ]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


@dataclass
class MonitorBacklightInfo:
    device: str
    backend: str  # "ddc" or "wmi"
    description: str
    brightness: int
    min_brightness: int = 0
    max_brightness: int = 100
    contrast: Optional[int] = None
    min_contrast: int = 0
    max_contrast: int = 100


def _state_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Color2EInk"
    base.mkdir(parents=True, exist_ok=True)
    return base


def backlight_backup_path() -> Path:
    return _state_dir() / "backlight_backup.json"


def _get_wmi_brightness() -> Optional[int]:
    try:
        r = subprocess.run(
            [
                "powershell", "-NoProfile", "-Command",
                "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction SilentlyContinue | Select-Object -First 1).CurrentBrightness",
            ],
            capture_output=True,
            text=True,
            timeout=3,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        val = r.stdout.strip()
        return int(val) if val.isdigit() else None
    except Exception:
        return None


def _set_wmi_brightness(level: int) -> bool:
    level = max(0, min(100, int(level)))
    try:
        r = subprocess.run(
            [
                "powershell", "-NoProfile", "-Command",
                f"$m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction SilentlyContinue | Select-Object -First 1; if ($m) {{ Invoke-CimMethod -InputObject $m -MethodName WmiSetBrightness -Arguments @{{Timeout=1; Brightness={level}}} | Out-Null; Write-Output 'OK' }}",
            ],
            capture_output=True,
            text=True,
            timeout=4,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return "OK" in r.stdout
    except Exception:
        return False


def enumerate_backlights(include_wmi: bool = True) -> List[MonitorBacklightInfo]:
    """Query all controllable monitors via DDC/CI and optionally WMI."""
    user32 = ctypes.windll.user32
    dxva2 = ctypes.windll.dxva2
    results: List[MonitorBacklightInfo] = []
    wmi_val = _get_wmi_brightness() if include_wmi else None
    wmi_assigned = False

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    def _cb(hmon, hdc, rect, lp):
        nonlocal wmi_assigned
        mi = MONITORINFOEXW()
        mi.cbSize = ctypes.sizeof(mi)
        user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
        dev = mi.szDevice

        cnt = wintypes.DWORD(0)
        ddc_ok = False
        if dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(hmon, ctypes.byref(cnt)) and cnt.value > 0:
            arr = (PHYSICAL_MONITOR * cnt.value)()
            if dxva2.GetPhysicalMonitorsFromHMONITOR(hmon, cnt.value, arr):
                try:
                    for i in range(cnt.value):
                        mn, cur, mx = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
                        if dxva2.GetMonitorBrightness(arr[i].hPhysicalMonitor, ctypes.byref(mn), ctypes.byref(cur), ctypes.byref(mx)):
                            cmn, ccur, cmx = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
                            c_ok = bool(dxva2.GetMonitorContrast(arr[i].hPhysicalMonitor, ctypes.byref(cmn), ctypes.byref(ccur), ctypes.byref(cmx)))
                            results.append(MonitorBacklightInfo(
                                device=dev,
                                backend="ddc",
                                description=arr[i].szPhysicalMonitorDescription or dev,
                                brightness=int(cur.value),
                                min_brightness=int(mn.value),
                                max_brightness=int(mx.value),
                                contrast=int(ccur.value) if c_ok else None,
                                min_contrast=int(cmn.value) if c_ok else 0,
                                max_contrast=int(cmx.value) if c_ok else 100,
                            ))
                            ddc_ok = True
                finally:
                    dxva2.DestroyPhysicalMonitors(cnt.value, arr)

        if not ddc_ok and wmi_val is not None and not wmi_assigned:
            results.append(MonitorBacklightInfo(
                device=dev,
                backend="wmi",
                description="Internal Laptop Panel (WMI)",
                brightness=wmi_val,
            ))
            wmi_assigned = True
        return True

    user32.EnumDisplayMonitors(None, None, _cb, 0)
    return results


def _set_ddc_for_device(target_device: str, brightness: Optional[int], contrast: Optional[int]) -> bool:
    user32 = ctypes.windll.user32
    dxva2 = ctypes.windll.dxva2
    applied = False

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    def _cb(hmon, hdc, rect, lp):
        nonlocal applied
        mi = MONITORINFOEXW()
        mi.cbSize = ctypes.sizeof(mi)
        user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
        if target_device.upper() != "ALL" and mi.szDevice.lower() != target_device.lower():
            return True

        cnt = wintypes.DWORD(0)
        if dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(hmon, ctypes.byref(cnt)) and cnt.value > 0:
            arr = (PHYSICAL_MONITOR * cnt.value)()
            if dxva2.GetPhysicalMonitorsFromHMONITOR(hmon, cnt.value, arr):
                try:
                    for i in range(cnt.value):
                        if brightness is not None:
                            if dxva2.SetMonitorBrightness(arr[i].hPhysicalMonitor, wintypes.DWORD(max(0, min(100, int(brightness))))):
                                applied = True
                        if contrast is not None:
                            if dxva2.SetMonitorContrast(arr[i].hPhysicalMonitor, wintypes.DWORD(max(0, min(100, int(contrast))))):
                                applied = True
                finally:
                    dxva2.DestroyPhysicalMonitors(cnt.value, arr)
        return True

    user32.EnumDisplayMonitors(None, None, _cb, 0)
    return applied


class BacklightController:
    """Manages snapshot-backed hardware backlight/contrast changes across DDC/CI & WMI."""

    def __init__(self) -> None:
        self._snapshot: Dict[str, Dict[str, object]] = {}
        self._load_backup_if_present()

    def _load_backup_if_present(self) -> None:
        p = backlight_backup_path()
        if p.exists():
            try:
                self._snapshot = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                self._snapshot = {}

    def _save_backup(self) -> None:
        backlight_backup_path().write_text(json.dumps(self._snapshot, indent=2), encoding="utf-8")

    def snapshot_current(self, force: bool = False) -> List[MonitorBacklightInfo]:
        infos = enumerate_backlights(include_wmi=True)
        if force or not self._snapshot:
            self._snapshot = {info.device: asdict(info) for info in infos}
            self._save_backup()
        return infos

    def set_paper_luminance(
        self,
        brightness: int,
        contrast: Optional[int] = None,
        target_device: str = "ALL",
    ) -> Tuple[bool, str]:
        """Save original brightness (if not yet backed up) and apply paper-matched hardware luminance."""
        infos = self.snapshot_current(force=False)
        changed: List[str] = []
        for info in infos:
            if target_device.upper() != "ALL" and info.device.lower() != target_device.lower():
                continue
            if info.backend == "ddc":
                if _set_ddc_for_device(info.device, brightness, contrast):
                    changed.append(f"{info.device} (DDC={brightness}%)")
            elif info.backend == "wmi":
                if _set_wmi_brightness(brightness):
                    changed.append(f"{info.device} (WMI={brightness}%)")
        if changed:
            return True, "Hardware backlight set: " + ", ".join(changed)
        return False, "No controllable DDC/CI or WMI display changed."

    def restore(self) -> Tuple[bool, str]:
        """Restore every monitor's original hardware brightness & contrast from snapshot."""
        if not self._snapshot:
            self._load_backup_if_present()
        if not self._snapshot:
            return False, "No saved hardware backlight backup found."

        restored: List[str] = []
        for dev, rec in self._snapshot.items():
            backend = rec.get("backend")
            b = rec.get("brightness")
            c = rec.get("contrast")
            if backend == "ddc":
                if _set_ddc_for_device(dev, int(b) if b is not None else None, int(c) if c is not None else None):
                    restored.append(f"{dev} (DDC={b}%)")
            elif backend == "wmi" and b is not None:
                if _set_wmi_brightness(int(b)):
                    restored.append(f"{dev} (WMI={b}%)")

        # Clear backup file once restored cleanly
        p = backlight_backup_path()
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass
        self._snapshot = {}
        return bool(restored), ("Restored backlight: " + ", ".join(restored)) if restored else "Nothing restored."
