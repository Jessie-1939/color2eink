"""Command-line interface for Color2EInk."""

from __future__ import annotations

import argparse
import sys
import time

from . import __version__
from .ddc_backlight import BacklightController, enumerate_backlights
from .dx11_engine import project_root
from .engine import Color2EInkOrchestrator
from .font_tuner import apply_eink_typography, read_current_typography_state, restore_original_typography
from .mhc2_icc import (
    export_all_profiles,
    install_and_bind_mhc2_profile,
    list_display_color_targets,
    unbind_mhc2_profiles,
)
from .presets import PRESETS, PRESET_ORDER, get_preset
from .watchdog import emergency_restore_all


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="color2eink",
        description="Color2EInk — Dual-Engine 300PPI E-Ink & Physical Paper Display Suite for Windows 11",
    )
    parser.add_argument("--version", action="version", version=f"color2eink {__version__}")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("gui", help="Launch the Color2EInk desktop control panel (default)")
    sub.add_parser("presets", help="List available E-Ink optical presets")
    sub.add_parser("monitors", help="List connected monitors, DXGI outputs, and DDC/CI/WMI backlights")

    p_on = sub.add_parser("on", help="Run E-Ink mode in terminal until Ctrl+C")
    p_on.add_argument("--preset", "-p", default="carta1300", choices=list(PRESETS.keys()))
    p_on.add_argument("--engine", "-e", default="native_240hz", choices=["native_240hz", "mhc2_icc", "gpu_dx11"])
    p_on.add_argument("--monitor", "-m", default="ALL", help="ALL or GDI device name e.g. \\\\.\\DISPLAY2")
    p_on.add_argument("--sync-backlight", action="store_true", help="Also lower hardware DDC/CI & WMI backlight to paper reflectance")
    p_on.add_argument("--no-global-guard", action="store_true", help="Disable DWM global color guard (single-monitor DX11 overlay only)")
    p_on.add_argument("--fps", type=float, default=120.0, help="Target FPS for optional DX11 GPU shader overlay")

    sub.add_parser("reset", help="Emergency reset: stop overlay, reset Magnification, unbind MHC2, restore backlight")

    p_exp = sub.add_parser("export-mhc2", help="Generate Windows 11 MHC2 .icm profiles for all presets")
    p_exp.add_argument("--out", default=str(project_root() / "profiles"))

    p_bind = sub.add_parser("bind-mhc2", help="Install & bind a Windows 11 MHC2 .icm profile to monitor(s)")
    p_bind.add_argument("--preset", "-p", default="carta1300", choices=list(PRESETS.keys()))
    p_bind.add_argument("--monitor", "-m", default="ALL")

    p_unbind = sub.add_parser("unbind-mhc2", help="Unbind all Color2EInk MHC2 .icm profiles")
    p_unbind.add_argument("--monitor", "-m", default="ALL")

    p_font = sub.add_parser("font", help="Switch Windows ClearType to 300PPI Grayscale AA or restore")
    p_font.add_argument("action", choices=["eink", "restore", "status"])
    p_font.add_argument("--gamma", type=int, default=1800)
    p_font.add_argument("--keep-animations", action="store_true")

    p_bl = sub.add_parser("backlight", help="Adjust or restore hardware DDC/CI & WMI monitor brightness")
    p_bl.add_argument("action", choices=["set", "restore", "status"])
    p_bl.add_argument("--brightness", "-b", type=int, default=30)
    p_bl.add_argument("--contrast", "-c", type=int, default=None)
    p_bl.add_argument("--monitor", "-m", default="ALL")

    args = parser.parse_args(argv)
    cmd = args.cmd or "gui"

    if cmd == "gui":
        from .app import launch_gui
        launch_gui()
        return 0

    if cmd == "presets":
        for k in PRESET_ORDER:
            pr = PRESETS[k]
            print(f"{k:14s} | {pr.name:28s} | {pr.name_zh}")
            print(f"               | {pr.description}")
        return 0

    if cmd == "monitors":
        print("=== Windows Display Color Targets ===")
        for t in list_display_color_targets():
            print(f"  [{t['index']}] {t['friendly_name']} ({t['gdi_name']}) sourceId={t['source_id']}")
        print("\n=== Hardware Backlight Controllers (DDC/CI & WMI) ===")
        for b in enumerate_backlights(include_wmi=True):
            c_str = f"contrast={b.contrast}%" if b.contrast is not None else "contrast=N/A"
            print(f"  {b.device:14s} | {b.backend.upper():4s} | brightness={b.brightness:3d}% | {c_str} | {b.description}")
        return 0

    if cmd == "export-mhc2":
        paths = export_all_profiles(args.out)
        for k, p in paths.items():
            print(f"[OK] {k:14s} -> {p}")
        return 0

    if cmd == "bind-mhc2":
        paths = export_all_profiles(project_root() / "profiles")
        ok, msg = install_and_bind_mhc2_profile(paths[args.preset], target_gdi_name=args.monitor)
        print(("[OK] " if ok else "[ERR] ") + msg)
        return 0 if ok else 1

    if cmd == "unbind-mhc2":
        ok, msg = unbind_mhc2_profiles(target_gdi_name=args.monitor)
        print(("[OK] " if ok else "[ERR] ") + msg)
        return 0 if ok else 1

    if cmd == "font":
        if args.action == "status":
            st = read_current_typography_state()
            for k, v in st.items():
                print(f"  {k}: {v}")
            return 0
        if args.action == "eink":
            ok, msg = apply_eink_typography(disable_animations=not args.keep_animations, ink_gamma=args.gamma)
            print(("[OK] " if ok else "[ERR] ") + msg)
            return 0 if ok else 1
        ok, msg = restore_original_typography()
        print(("[OK] " if ok else "[ERR] ") + msg)
        return 0 if ok else 1

    if cmd == "backlight":
        bc = BacklightController()
        if args.action == "status":
            for b in enumerate_backlights(include_wmi=True):
                print(f"  {b.device} [{b.backend}] brightness={b.brightness}% contrast={b.contrast}")
            return 0
        if args.action == "set":
            ok, msg = bc.set_paper_luminance(args.brightness, args.contrast, target_device=args.monitor)
            print(("[OK] " if ok else "[ERR] ") + msg)
            return 0 if ok else 1
        ok, msg = bc.restore()
        print(("[OK] " if ok else "[ERR] ") + msg)
        return 0 if ok else 1

    if cmd == "reset":
        emergency_restore_all()
        unbind_mhc2_profiles(target_gdi_name="ALL")
        print("[OK] Emergency reset complete.")
        return 0

    if cmd == "on":
        orch = Color2EInkOrchestrator()
        preset = get_preset(args.preset)
        preset.target_fps = args.fps
        ok, msg = orch.enable(
            preset=preset,
            engine_mode=args.engine,
            monitor_target=args.monitor,
            sync_backlight=args.sync_backlight,
            global_color_guard=not args.no_global_guard,
        )
        print(("[OK] " if ok else "[ERR] ") + msg)
        if not ok:
            return 1
        if args.engine == "mhc2_icc":
            print("MHC2 hardware profile is now persistent in Windows Color Management. Run `color2eink unbind-mhc2` to revert.")
            orch.watchdog.disarm()
            return 0
        print("Press Ctrl+C to exit and cleanly restore your monitor...")
        try:
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            orch.close()
            print("\n[OK] Display restored cleanly.")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
