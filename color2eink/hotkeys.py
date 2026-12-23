"""Global Windows Hotkey Listener (zero external dependencies, pure Win32).

Default Hotkeys:
  Ctrl + Alt + E   -> Toggle E-Ink ON / OFF
  Ctrl + Alt + G   -> Toggle GPU 300PPI Paper-Grain Overlay vs Zero-Latency Native Engine
  Ctrl + Alt + 1   -> Carta 1300 (300PPI Flagship B&W)
  Ctrl + Alt + 2   -> Kindle Warm Paper (4500K)
  Ctrl + Alt + 3   -> Kaleido 3 Color E-Ink (Coding)
  Ctrl + Alt + 4   -> reMarkable Studio Slate
  Ctrl + Alt + 5   -> Midnight Charcoal Night Ink
  Ctrl + Alt + 6   -> Carta 16-Level Dither
  Ctrl + Alt + 0   -> Emergency Reset Everything (Color + Overlay + Backlight)
"""

from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes
from typing import Callable, Dict, Tuple

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

DEFAULT_BINDINGS: Dict[int, Tuple[int, int, str]] = {
    101: (MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("E"), "toggle"),
    102: (MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("G"), "toggle_gpu"),
    103: (MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("1"), "preset:carta1300"),
    104: (MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("2"), "preset:carta_bold"),
    105: (MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("3"), "preset:kindle_warm"),
    106: (MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("4"), "preset:kaleido3"),
    107: (MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("5"), "preset:remarkable"),
    108: (MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("6"), "preset:night_ink"),
    109: (MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("0"), "emergency_reset"),
}


class GlobalHotkeyManager:
    """Background Win32 message-pump thread handling system-wide hotkeys."""

    def __init__(self, on_action: Callable[[str], None]) -> None:
        self._on_action = on_action
        self._thread: threading.Thread | None = None
        self._tid: int | None = None
        self._ready = threading.Event()
        self.registered_actions: list[str] = []

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="Color2EInkHotkeys", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2.0)

    def _run(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._tid = int(kernel32.GetCurrentThreadId())

        # Ensure message queue exists
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)

        registered_ids = []
        for hk_id, (mods, vk, action) in DEFAULT_BINDINGS.items():
            if user32.RegisterHotKey(None, hk_id, mods, vk):
                registered_ids.append(hk_id)
                self.registered_actions.append(action)

        self._ready.set()

        try:
            while True:
                res = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if res <= 0:
                    break
                if msg.message == WM_HOTKEY:
                    hk_id = int(msg.wParam)
                    binding = DEFAULT_BINDINGS.get(hk_id)
                    if binding is not None:
                        try:
                            self._on_action(binding[2])
                        except Exception:
                            pass
        finally:
            for hk_id in registered_ids:
                user32.UnregisterHotKey(None, hk_id)

    def stop(self) -> None:
        if self._tid is not None:
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None
            self._tid = None
