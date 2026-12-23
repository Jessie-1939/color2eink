"""Fail-Safe Crash Recovery Watchdog (inspired by hocinechero/EyeGuard).

Runs as a tiny detached sentinel process monitoring the main Color2EInk PID.
If Color2EInk crashes, is forcefully terminated via Task Manager, or exits
without clearing its active lockfile, the watchdog immediately:
  1. Resets Magnification.dll color matrix to Identity
  2. Terminates any orphaned `super_eink_overlay.exe` process
  3. Restores backed-up DDC/CI & WMI hardware backlight brightness
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

from .ddc_backlight import BacklightController
from .gamma_lut import HardwareGammaEngine
from .mag_engine import MagnificationEngine

SYNCHRONIZE = 0x00100000
INFINITE = 0xFFFFFFFF


def _sentinel_file(pid: int) -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Color2EInk"
    base.mkdir(parents=True, exist_ok=True)
    return base / f"active_{pid}.lock"


def emergency_restore_all() -> None:
    """Idempotent recovery routine safe to call from watchdog or CLI."""
    # 1. Reset Magnification color effect & Hardware GPU Gamma LUT
    try:
        mag = MagnificationEngine()
        mag.reset()
        mag.close()
    except Exception:
        pass
    try:
        gam = HardwareGammaEngine()
        gam.reset()
    except Exception:
        pass

    # 2. Terminate any lingering native DX11 overlay processes
    try:
        subprocess.run(
            ["taskkill", "/F", "/IM", "super_eink_overlay.exe"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=3,
        )
    except Exception:
        pass

    # 3. Restore DDC/CI & WMI hardware backlight snapshot if saved
    try:
        bc = BacklightController()
        bc.restore()
    except Exception:
        pass


class CrashGuardClient:
    """Spawns and disarms the detached crash-recovery watchdog."""

    def __init__(self) -> None:
        self._pid = os.getpid()
        self._lock = _sentinel_file(self._pid)
        self._proc: Optional[subprocess.Popen] = None

    def arm(self) -> None:
        self._lock.write_text(str(self._pid), encoding="utf-8")
        if self._proc is not None and self._proc.poll() is None:
            return
        self._proc = subprocess.Popen(
            [sys.executable, "-m", "color2eink.watchdog", str(self._pid), str(self._lock)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS,
        )

    def disarm(self) -> None:
        try:
            if self._lock.exists():
                self._lock.unlink()
        except OSError:
            pass


def _run_watchdog_main(parent_pid: int, lock_path: str) -> None:
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(SYNCHRONIZE, False, int(parent_pid))
    if handle:
        try:
            kernel32.WaitForSingleObject(handle, INFINITE)
        finally:
            kernel32.CloseHandle(handle)
    else:
        time.sleep(0.5)

    # Brief grace window in case normal shutdown is unlinking the lockfile
    time.sleep(0.25)
    lock = Path(lock_path)
    if lock.exists():
        # Parent died uncleanly! Execute full display recovery immediately.
        emergency_restore_all()
        try:
            lock.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    if len(sys.argv) >= 3:
        _run_watchdog_main(int(sys.argv[1]), sys.argv[2])
