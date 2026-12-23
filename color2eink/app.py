"""Color2EInk Desktop Controller UI — Designed Like a Physical Carta 1300 Slate.

Zero external GUI dependencies (standard library tkinter + ctypes DPI awareness).
Features:
  - Minimalist warm-paper / charcoal-ink aesthetic (zero visual glare!)
  - Dual-Engine switching: DX11 300PPI GPU Paper Shader vs 240Hz Zero-Latency Native vs Win11 MHC2 ICC
  - Single-monitor or Multi-monitor targeting (auto-detects external & laptop displays)
  - 6 curated E-Ink presets + 0ms real-time optical tuning sliders over Shared Memory
  - Hardware DDC/CI + WMI paper-luminance backlight control & factory restore
  - Reversible ClearType Grayscale AA + zero-animation typography toggle
  - Global Win32 hotkeys (`Ctrl+Alt+E/G/1..6/0`) + fail-safe CrashGuard watchdog
"""

from __future__ import annotations

import ctypes
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Dict, List

from . import __version__
from .ddc_backlight import enumerate_backlights
from .engine import Color2EInkOrchestrator
from .font_tuner import apply_eink_typography, has_backup, restore_original_typography
from .hotkeys import GlobalHotkeyManager
from .mhc2_icc import export_all_profiles
from .presets import EInkPreset, PRESETS, PRESET_ORDER, get_preset

# Paper-first monochrome palette for the controller itself
BG_PAPER = "#ECE8DF"
BG_CARD = "#F4F1EA"
BG_ACTIVE = "#1F1F1D"
FG_INK = "#1B1B19"
FG_MUTED = "#595751"
FG_LIGHT = "#F4F1EA"
BORDER_INK = "#2B2A27"
BORDER_SUBTLE = "#C7C2B6"


def _enable_dpi_awareness() -> None:
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class Color2EInkApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.orch = Color2EInkOrchestrator()
        self.monitors = self.orch.list_monitors()
        self._slider_vars: Dict[str, tk.DoubleVar] = {}
        self._preset_buttons: Dict[str, tk.Button] = {}
        self._suppress_slider_push = False

        self._configure_window()
        self._build_ui()
        self._sync_sliders_from_preset(self.orch.current_preset)
        self._refresh_status_badge()

        # Start global system-wide hotkeys
        self.hotkeys = GlobalHotkeyManager(self._on_hotkey_thread)
        self.hotkeys.start()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _configure_window(self) -> None:
        self.root.title(f"Color2EInk v{__version__} · 超级水墨屏双引擎")
        self.root.configure(bg=BG_PAPER)
        self.root.geometry("760x760")
        self.root.minsize(700, 680)

        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Paper.TCombobox", fieldbackground=BG_CARD, background=BG_CARD, foreground=FG_INK)
        style.configure("Paper.Horizontal.TScale", background=BG_CARD, troughcolor="#D6D1C4")

    def _make_card(self, parent: tk.Widget, title: str) -> tk.Frame:
        outer = tk.Frame(parent, bg=BG_CARD, highlightbackground=BORDER_SUBTLE, highlightthickness=1)
        outer.pack(fill="x", padx=16, pady=(0, 10))
        hdr = tk.Label(
            outer, text=title, bg=BG_CARD, fg=FG_INK,
            font=("Microsoft YaHei UI", 10, "bold"), anchor="w",
        )
        hdr.pack(fill="x", padx=12, pady=(8, 4))
        body = tk.Frame(outer, bg=BG_CARD)
        body.pack(fill="x", padx=12, pady=(0, 10))
        return body

    def _build_ui(self) -> None:
        # ---------- Top Header Bar ----------
        top = tk.Frame(self.root, bg=BG_PAPER)
        top.pack(fill="x", padx=16, pady=(14, 10))

        title_col = tk.Frame(top, bg=BG_PAPER)
        title_col.pack(side="left", fill="x", expand=True)
        tk.Label(
            title_col, text="COLOR2EINK", bg=BG_PAPER, fg=FG_INK,
            font=("Segoe UI", 18, "bold"), anchor="w",
        ).pack(anchor="w")
        tk.Label(
            title_col, text="300PPI 物理纸感 DX11 GPU 着色器  ×  240Hz 零延迟原生管线",
            bg=BG_PAPER, fg=FG_MUTED, font=("Microsoft YaHei UI", 9), anchor="w",
        ).pack(anchor="w")

        self.power_btn = tk.Button(
            top, text="● 开启水墨屏 (Ctrl+Alt+E)", command=self._toggle_power,
            bg=BG_ACTIVE, fg=FG_LIGHT, activebackground="#333330", activeforeground=FG_LIGHT,
            relief="flat", padx=18, pady=10, cursor="hand2",
            font=("Microsoft YaHei UI", 10, "bold"),
        )
        self.power_btn.pack(side="right", padx=(8, 0))

        self.reset_btn = tk.Button(
            top, text="紧急还原", command=self._emergency_reset,
            bg=BG_CARD, fg=FG_INK, activebackground="#DDD8CC",
            relief="solid", bd=1, padx=12, pady=10, cursor="hand2",
            font=("Microsoft YaHei UI", 9),
        )
        self.reset_btn.pack(side="right")

        # ---------- Scrollable Content Container ----------
        canvas = tk.Canvas(self.root, bg=BG_PAPER, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self.root, orient="vertical", command=canvas.yview)
        self.scroll_frame = tk.Frame(canvas, bg=BG_PAPER)
        self.scroll_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        win_id = canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(win_id, width=e.width))
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # ---------- Card 1: Engine & Target Monitor ----------
        c1 = self._make_card(self.scroll_frame, "1 · 渲染引擎与目标屏幕")

        row_eng = tk.Frame(c1, bg=BG_CARD)
        row_eng.pack(fill="x", pady=(2, 6))
        self.engine_var = tk.StringVar(value="gpu_dx11")
        engines = [
            ("gpu_dx11", "真·全局混合 300PPI 物理纸感 (DX11纸纹/边框强化 + 全局防输入法漏色)"),
            ("zero_latency_mag", "240Hz 零延迟原生全局 (Magnification · 0% GPU)"),
            ("mhc2_icc", "Win11 单屏硬件管道 (MHC2 .icm · 按屏独立零占用)"),
        ]
        for val, text in engines:
            rb = tk.Radiobutton(
                row_eng, text=text, variable=self.engine_var, value=val,
                command=self._on_engine_change,
                bg=BG_CARD, fg=FG_INK, selectcolor=BG_PAPER,
                activebackground=BG_CARD, font=("Microsoft YaHei UI", 9), anchor="w",
            )
            rb.pack(fill="x", anchor="w")

        row_guard = tk.Frame(c1, bg=BG_CARD)
        row_guard.pack(fill="x", pady=(4, 0))
        self.global_guard_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            row_guard,
            text="全局防漏色锁（彻底覆盖输入法候选框 / 任务栏 / Alt+Tab，取消勾选可实现仅单屏水墨）",
            variable=self.global_guard_var,
            command=self._on_guard_change,
            bg=BG_CARD, fg=FG_INK, selectcolor=BG_PAPER, activebackground=BG_CARD,
            font=("Microsoft YaHei UI", 8, "bold"),
        ).pack(side="left")

        row_mon = tk.Frame(c1, bg=BG_CARD)
        row_mon.pack(fill="x", pady=(4, 0))
        tk.Label(row_mon, text="作用显示器：", bg=BG_CARD, fg=FG_INK, font=("Microsoft YaHei UI", 9)).pack(side="left")

        self._monitor_label_to_dev: Dict[str, str] = {"ALL · 全部显示器 (双屏联动)": "ALL"}
        for m in self.monitors:
            self._monitor_label_to_dev[str(m["label"])] = str(m["device"])
        mon_labels = list(self._monitor_label_to_dev.keys())
        self.monitor_var = tk.StringVar(value=mon_labels[0])
        self.monitor_cb = ttk.Combobox(
            row_mon, textvariable=self.monitor_var, values=mon_labels,
            state="readonly", width=46, style="Paper.TCombobox",
        )
        self.monitor_cb.pack(side="left", padx=(4, 12))
        self.monitor_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_monitor_change())

        self.sync_bl_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            row_mon, text="开启时同步降低硬件背光", variable=self.sync_bl_var,
            bg=BG_CARD, fg=FG_INK, selectcolor=BG_PAPER, activebackground=BG_CARD,
            font=("Microsoft YaHei UI", 9),
        ).pack(side="left")

        # ---------- Card 2: E-Ink Optical Presets ----------
        c2 = self._make_card(self.scroll_frame, "2 · 水墨屏光学预设（快捷键 Ctrl+Alt+1~6）")
        grid = tk.Frame(c2, bg=BG_CARD)
        grid.pack(fill="x")
        for idx, key in enumerate(PRESET_ORDER):
            pr = PRESETS[key]
            btn = tk.Button(
                grid,
                text=f"[{idx + 1}] {pr.name_zh}\n{pr.name}",
                command=lambda k=key: self._select_preset(k),
                bg=BG_PAPER, fg=FG_INK, relief="solid", bd=1,
                padx=8, pady=8, cursor="hand2", justify="left", anchor="w",
                font=("Microsoft YaHei UI", 8),
            )
            btn.grid(row=idx // 3, column=idx % 3, sticky="nsew", padx=4, pady=4)
            self._preset_buttons[key] = btn
        for col in range(3):
            grid.columnconfigure(col, weight=1)

        # ---------- Card 3: Real-Time 0ms Optical Micro-Tuning ----------
        c3 = self._make_card(self.scroll_frame, "3 · 实时光学精调（DX11 GPU 共享内存 0ms 热更新）")
        sliders = [
            ("border_enhance", "极细输入框/边框墨线强化 (UI Border Ink)", 0.0, 1.5, 0.05),
            ("ink_thickening", "300PPI 文字墨水加粗 (Stem Darkening)", 0.0, 1.0, 0.02),
            ("sharpen", "无晕影边缘微锐化 (CAS Sharpen)", 0.0, 1.2, 0.02),
            ("grain", "物理微胶囊纸纹 (Static Paper Grain)", 0.0, 0.06, 0.002),
            ("fiber", "道林纸纤维质感 (Cellulose Fiber)", 0.0, 0.035, 0.001),
            ("contrast", "Carta 墨水对比度 (Contrast)", 0.75, 1.65, 0.02),
            ("color_retention", "淡彩墨保留度 (0%=纯黑白, 18%=Kaleido 3)", 0.0, 0.35, 0.01),
            ("blue_cut", "暖纸去蓝光强度 (Warmth / Blue-Cut)", 0.0, 0.45, 0.01),
            ("chroma_edge", "等亮度彩边防糊轮廓 (Chroma Edge)", 0.0, 1.0, 0.02),
        ]
        for attr, label, lo, hi, step in sliders:
            row = tk.Frame(c3, bg=BG_CARD)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=label, bg=BG_CARD, fg=FG_INK, width=38, anchor="w", font=("Microsoft YaHei UI", 8)).pack(side="left")
            var = tk.DoubleVar(value=0.0)
            self._slider_vars[attr] = var
            val_lbl = tk.Label(row, text="0.00", bg=BG_CARD, fg=FG_MUTED, width=6, anchor="e", font=("Consolas", 9))
            val_lbl.pack(side="right")

            def _make_cb(a=attr, v=var, lbl=val_lbl):
                def _cb(_val):
                    lbl.config(text=f"{v.get():.3f}" if hi <= 0.1 else f"{v.get():.2f}")
                    if not self._suppress_slider_push:
                        setattr(self.orch.current_preset, a, float(v.get()))
                        self.orch.update_live_params(self.orch.current_preset)
                return _cb

            sc = ttk.Scale(row, from_=lo, to=hi, variable=var, orient="horizontal", style="Paper.Horizontal.TScale", command=_make_cb())
            sc.pack(side="left", fill="x", expand=True, padx=(4, 8))
            var._val_lbl = val_lbl  # type: ignore[attr-defined]
            var._hi = hi            # type: ignore[attr-defined]

        # Carta 16-level toggle + FPS selector
        opt_row = tk.Frame(c3, bg=BG_CARD)
        opt_row.pack(fill="x", pady=(6, 0))
        self.carta16_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            opt_row, text="开启 Carta 16 阶物理抖动 (4-bit Static Dither)",
            variable=self.carta16_var, command=self._on_extra_toggle,
            bg=BG_CARD, fg=FG_INK, selectcolor=BG_PAPER, activebackground=BG_CARD,
            font=("Microsoft YaHei UI", 8),
        ).pack(side="left")

        tk.Label(opt_row, text="  GPU 目标帧率：", bg=BG_CARD, fg=FG_INK, font=("Microsoft YaHei UI", 8)).pack(side="left")
        self.fps_var = tk.StringVar(value="60")
        fps_cb = ttk.Combobox(opt_row, textvariable=self.fps_var, values=["30", "60", "90", "120"], state="readonly", width=6)
        fps_cb.pack(side="left")
        fps_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_extra_toggle())

        # ---------- Card 4: Hardware Backlight & 300PPI Typography ----------
        c4 = self._make_card(self.scroll_frame, "4 · 硬件背光联动（DDC/CI + WMI）与高 DPI 字体调优")

        bl_row = tk.Frame(c4, bg=BG_CARD)
        bl_row.pack(fill="x", pady=(0, 8))
        tk.Label(bl_row, text="纸面物理亮度：", bg=BG_CARD, fg=FG_INK, font=("Microsoft YaHei UI", 9)).pack(side="left")
        self.bl_var = tk.IntVar(value=30)
        self.bl_val_lbl = tk.Label(bl_row, text="30%", bg=BG_CARD, fg=FG_INK, width=5, font=("Consolas", 9, "bold"))
        self.bl_val_lbl.pack(side="left")
        bl_scale = ttk.Scale(
            bl_row, from_=5, to=100, variable=self.bl_var, orient="horizontal",
            command=lambda _v: self.bl_val_lbl.config(text=f"{int(self.bl_var.get())}%"),
        )
        bl_scale.pack(side="left", fill="x", expand=True, padx=6)
        self._btn(bl_row, "应用物理亮度", self._apply_backlight).pack(side="left", padx=3)
        self._btn(bl_row, "还原原厂亮度", self._restore_backlight).pack(side="left", padx=3)

        tool_row = tk.Frame(c4, bg=BG_CARD)
        tool_row.pack(fill="x", pady=(2, 0))
        self._btn(tool_row, "关闭 ClearType 彩边 (纯灰度字体+去动画)", self._apply_font_eink).pack(side="left", padx=(0, 6))
        self._btn(tool_row, "还原系统字体与动画", self._restore_font).pack(side="left", padx=(0, 6))
        self._btn(tool_row, "导出全套 Win11 MHC2 .icm", self._export_mhc2).pack(side="left")

        # ---------- Status Bar ----------
        status_bar = tk.Frame(self.root, bg=BG_ACTIVE)
        status_bar.pack(fill="x", side="bottom")
        self.status_lbl = tk.Label(
            status_bar,
            text="就绪 · 热键: Ctrl+Alt+E 开关 | Ctrl+Alt+G 切引擎 | Ctrl+Alt+1~6 切预设 | Ctrl+Alt+0 紧急还原",
            bg=BG_ACTIVE, fg=FG_LIGHT, anchor="w", padx=12, pady=6,
            font=("Microsoft YaHei UI", 8),
        )
        self.status_lbl.pack(fill="x")

    def _btn(self, parent: tk.Widget, text: str, cmd) -> tk.Button:
        return tk.Button(
            parent, text=text, command=cmd,
            bg=BG_PAPER, fg=FG_INK, activebackground="#DDD8CC",
            relief="solid", bd=1, padx=9, pady=4, cursor="hand2",
            font=("Microsoft YaHei UI", 8),
        )

    def _set_status(self, text: str) -> None:
        self.status_lbl.config(text=text)

    def _selected_monitor_device(self) -> str:
        return self._monitor_label_to_dev.get(self.monitor_var.get(), "ALL")

    def _sync_sliders_from_preset(self, preset: EInkPreset) -> None:
        self._suppress_slider_push = True
        try:
            for attr, var in self._slider_vars.items():
                val = float(getattr(preset, attr))
                var.set(val)
                hi = getattr(var, "_hi", 1.0)
                var._val_lbl.config(text=f"{val:.3f}" if hi <= 0.1 else f"{val:.2f}")  # type: ignore[attr-defined]
            self.carta16_var.set(preset.carta_levels >= 2.0)
            self.fps_var.set(str(int(preset.target_fps)))
            self.bl_var.set(int(preset.recommended_brightness))
            self.bl_val_lbl.config(text=f"{int(preset.recommended_brightness)}%")
            # Highlight selected preset card
            for k, btn in self._preset_buttons.items():
                if k == preset.key:
                    btn.config(bg=BG_ACTIVE, fg=FG_LIGHT)
                else:
                    btn.config(bg=BG_PAPER, fg=FG_INK)
        finally:
            self._suppress_slider_push = False

    def _refresh_status_badge(self) -> None:
        if self.orch.active:
            self.power_btn.config(text="■ 关闭水墨屏 (Ctrl+Alt+E)", bg="#3B3A35")
        else:
            self.power_btn.config(text="● 开启水墨屏 (Ctrl+Alt+E)", bg=BG_ACTIVE)

    def _toggle_power(self) -> None:
        if self.orch.active:
            _, msg = self.orch.disable(restore_backlight=self.sync_bl_var.get())
        else:
            _, msg = self.orch.enable(
                preset=self.orch.current_preset,
                engine_mode=self.engine_var.get(),
                monitor_target=self._selected_monitor_device(),
                sync_backlight=self.sync_bl_var.get(),
                global_color_guard=self.global_guard_var.get(),
            )
        self._refresh_status_badge()
        self._set_status(msg)

    def _on_engine_change(self) -> None:
        mode = self.engine_var.get()
        self.orch.engine_mode = mode
        if self.orch.active:
            _, msg = self.orch.enable(
                preset=self.orch.current_preset,
                engine_mode=mode,
                monitor_target=self._selected_monitor_device(),
                sync_backlight=False,
                global_color_guard=self.global_guard_var.get(),
            )
            self._set_status(msg)
        else:
            self._set_status(f"已选择引擎：{mode}")

    def _on_guard_change(self) -> None:
        guard = bool(self.global_guard_var.get())
        self.orch.global_color_guard = guard
        if self.orch.active and self.orch.engine_mode == "gpu_dx11":
            _, msg = self.orch.enable(
                preset=self.orch.current_preset,
                engine_mode="gpu_dx11",
                monitor_target=self._selected_monitor_device(),
                sync_backlight=False,
                global_color_guard=guard,
            )
            self._set_status(msg)
        else:
            self._set_status("已开启全局防漏色锁（覆盖输入法与任务栏）" if guard else "已关闭全局防漏色锁（允许单屏独立叠加）")

    def _on_monitor_change(self) -> None:
        dev = self._selected_monitor_device()
        self.orch.monitor_target = dev
        if self.orch.active:
            _, msg = self.orch.enable(monitor_target=dev, sync_backlight=False)
            self._set_status(msg)

    def _select_preset(self, key: str) -> None:
        pr = get_preset(key)
        self.orch.current_preset = pr
        self._sync_sliders_from_preset(pr)
        if self.orch.active:
            if self.orch.engine_mode == "mhc2_icc":
                _, msg = self.orch.enable(preset=pr, sync_backlight=self.sync_bl_var.get())
            else:
                self.orch.update_live_params(pr)
                msg = f"已切换预设：{pr.name_zh} ({pr.name})"
            self._set_status(msg)
        else:
            _, msg = self.orch.enable(
                preset=pr,
                engine_mode=self.engine_var.get(),
                monitor_target=self._selected_monitor_device(),
                sync_backlight=self.sync_bl_var.get(),
                global_color_guard=self.global_guard_var.get(),
            )
            self._refresh_status_badge()
            self._set_status(msg)

    def _on_extra_toggle(self) -> None:
        self.orch.current_preset.carta_levels = 16.0 if self.carta16_var.get() else 0.0
        try:
            self.orch.current_preset.target_fps = float(self.fps_var.get())
        except ValueError:
            pass
        self.orch.update_live_params(self.orch.current_preset)

    def _apply_backlight(self) -> None:
        ok, msg = self.orch.backlight.set_paper_luminance(
            brightness=int(self.bl_var.get()),
            target_device=self._selected_monitor_device(),
        )
        self._set_status(msg)

    def _restore_backlight(self) -> None:
        _, msg = self.orch.backlight.restore()
        self._set_status(msg)

    def _apply_font_eink(self) -> None:
        _, msg = apply_eink_typography(disable_animations=True, ink_gamma=1800)
        self._set_status(msg)
        messagebox.showinfo("300PPI 字体调优已应用", msg)

    def _restore_font(self) -> None:
        _, msg = restore_original_typography()
        self._set_status(msg)
        messagebox.showinfo("字体与动画已还原", msg)

    def _export_mhc2(self) -> None:
        out_dir = self.orch.profiles_dir()
        paths = export_all_profiles(out_dir)
        self._set_status(f"已导出 {len(paths)} 个 Win11 MHC2 .icm 配置文件至 {out_dir}")
        messagebox.showinfo(
            "MHC2 .icm 导出成功",
            f"已在以下目录生成 {len(paths)} 个 Windows 11 原生硬件校准配置文件：\n{out_dir}\n\n"
            "你也可以直接选择上方的「Win11 硬件管道 (MHC2 .icm)」一键绑定到指定显示器！",
        )

    def _emergency_reset(self) -> None:
        _, msg = self.orch.emergency_reset()
        self._refresh_status_badge()
        self._set_status(msg)

    def _on_hotkey_thread(self, action: str) -> None:
        # Marshal cleanly back to Tkinter main thread
        self.root.after(0, lambda: self._handle_hotkey(action))

    def _handle_hotkey(self, action: str) -> None:
        if action == "toggle":
            self._toggle_power()
        elif action == "toggle_gpu":
            next_mode = "zero_latency_mag" if self.engine_var.get() == "gpu_dx11" else "gpu_dx11"
            self.engine_var.set(next_mode)
            self._on_engine_change()
        elif action == "emergency_reset":
            self._emergency_reset()
        elif action.startswith("preset:"):
            key = action.split(":", 1)[1]
            self._select_preset(key)

    def _on_close(self) -> None:
        try:
            self.hotkeys.stop()
        except Exception:
            pass
        try:
            self.orch.close()
        except Exception:
            pass
        self.root.destroy()


def launch_gui() -> None:
    _enable_dpi_awareness()
    root = tk.Tk()
    Color2EInkApp(root)
    root.mainloop()
