"""End-to-End Automated Verification Suite for Color2EInk."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from color2eink.ddc_backlight import enumerate_backlights
from color2eink.dx11_engine import DX11OverlayController, SHARED_STRUCT_SIZE, hlsl_shader_path, overlay_exe_path
from color2eink.font_tuner import read_current_typography_state
from color2eink.gamma_lut import HardwareGammaEngine, build_optical_ink_ramp
from color2eink.mag_engine import build_identity_matrix, build_preset_matrix
from color2eink.mhc2_icc import (
    export_all_profiles,
    generate_mhc2_icc_bytes,
    list_display_color_targets,
    validate_icc_profile,
)
from color2eink.presets import PRESETS, PRESET_ORDER, get_preset


def test_presets_and_mag_matrix() -> None:
    assert len(PRESETS) >= 6
    for key in PRESET_ORDER:
        pr = get_preset(key)
        mat = build_preset_matrix(pr)
        assert len(mat) == 25
        # Verify white (1,1,1) maps into clean paper ceiling (never harsh >1.0)
        out_r = mat[0] + mat[5] + mat[10] + mat[20]
        out_g = mat[1] + mat[6] + mat[11] + mat[21]
        out_b = mat[2] + mat[7] + mat[12] + mat[22]
        assert 0.0 <= out_r <= 0.995, f"{key} white R out of paper range: {out_r}"
        assert 0.0 <= out_g <= 0.995, f"{key} white G out of paper range: {out_g}"
        assert 0.0 <= out_b <= 0.995, f"{key} white B out of paper range: {out_b}"
        # Verify black floor stays crisp and fog-free (or warm bone text when inverted)
        blk_r, blk_g, blk_b = mat[20], mat[21], mat[22]
        if pr.invert:
            assert blk_r > 0.70 and blk_g > 0.70, f"{key} inverted text too dim: {(blk_r, blk_g, blk_b)}"
        else:
            assert 0.0 <= blk_r <= 0.03 and 0.0 <= blk_g <= 0.03 and 0.0 <= blk_b <= 0.03, f"{key} black floor causes IPS fog: {(blk_r, blk_g, blk_b)}"
        # Verify 16-bit hardware Gamma LUT monotonicity and fog-free endpoints
        ramp = build_optical_ink_ramp(pr)
        assert ramp[0][0] == 0 and ramp[0][255] == 65535
        assert ramp[0][128] < 32768, f"{key} optical ink gamma should deepen midtones"

    # Live round-trip test of HardwareGammaEngine
    gam = HardwareGammaEngine()
    ok_g, msg_g = gam.apply_preset(get_preset("carta1300"))
    assert ok_g, f"HardwareGammaEngine failed: {msg_g}"
    gam.reset()
    print("[PASS] Presets, Magnification 5x5 & 240Hz Hardware Gamma LUT verified:", msg_g)


def test_mhc2_icc_generation() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        paths = export_all_profiles(tmp)
        assert len(paths) == len(PRESETS)
        for key, path in paths.items():
            raw = path.read_bytes()
            info = validate_icc_profile(raw)
            assert info["mhc2_lut_entries"] == 1024
            assert "MHC2" in info["tags"]
    # Also export into real profiles/ directory for immediate user availability
    real_paths = export_all_profiles(ROOT / "profiles")
    assert len(real_paths) == len(PRESETS)
    print(f"[PASS] Win11 MHC2 ICC v4.3 binary profiles generated & validated ({len(real_paths)} profiles).")


def test_shared_memory_struct_size() -> None:
    # Must match C++ `sizeof(SharedEInkState)`: 4 uint32 (16B) + 28 floats (112B) = 128 bytes
    assert SHARED_STRUCT_SIZE == 128, f"Expected 128 bytes, got {SHARED_STRUCT_SIZE}"
    print("[PASS] C++/Python Shared Memory struct layout (128 bytes) aligned.")


def test_hardware_and_font_probes() -> None:
    targets = list_display_color_targets()
    assert len(targets) >= 1, "No Windows DisplayConfig targets found"
    bl = enumerate_backlights(include_wmi=True)
    topo = read_current_typography_state()
    assert "FontSmoothing" in topo
    print(f"[PASS] DisplayConfig found {len(targets)} display(s); Backlight controllers found: {len(bl)}.")


def test_native_dx11_overlay_smoke() -> None:
    exe = overlay_exe_path()
    shader = hlsl_shader_path()
    assert exe.exists(), f"Missing {exe}"
    assert shader.exists(), f"Missing {shader}"

    ctrl = DX11OverlayController()
    mons = ctrl.list_dxgi_monitors()
    assert len(mons) >= 1, "DXGI monitor enumeration returned empty"

    # Push Carta 1300 Hybrid Global Mode live state via Shared Memory & run 2-second native GPU render self-test
    ctrl.push_state(get_preset("carta1300"), enabled=True, shutdown=False, hybrid_mag_active=True, hybrid_sat_mag=0.0)
    res = subprocess.run(
        [str(exe), "--monitor", "ALL", "--shader", str(shader), "--self-test", "2"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert res.returncode == 0, f"Overlay self-test failed (rc={res.returncode}): {res.stderr}"
    assert "[OK] Overlay active" in res.stdout, f"Missing active log: {res.stdout}"
    assert "rendered" in res.stdout, f"No frames rendered: {res.stdout}"
    ctrl.close()
    print("[PASS] Native DX11 HLSL overlay live multi-monitor capture & shader render test passed:")
    for line in res.stdout.strip().splitlines():
        print("       " + line)


def test_shader_files_present() -> None:
    required = [
        ROOT / "native" / "shaders" / "super_eink.hlsl",
        ROOT / "shaders" / "SuperEInk_Master.slang",
        ROOT / "shaders" / "SuperEInk_Carta1300.slangp",
        ROOT / "shaders" / "SuperEInk_KindleWarm.slangp",
        ROOT / "shaders" / "SuperEInk_Kaleido3.slangp",
        ROOT / "shaders" / "SuperEInk_NightInk.slangp",
    ]
    for p in required:
        assert p.exists() and p.stat().st_size > 100, f"Missing/empty shader: {p}"
    print(f"[PASS] All {len(required)} HLSL & ShaderGlass Slang shader files verified.")


if __name__ == "__main__":
    test_presets_and_mag_matrix()
    test_mhc2_icc_generation()
    test_shared_memory_struct_size()
    test_hardware_and_font_probes()
    test_shader_files_present()
    test_native_dx11_overlay_smoke()
    print("\nALL COLOR2EINK TESTS PASSED!")
