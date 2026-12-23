# Color2EInk · 超级水墨屏双引擎

> **Turn any glaring, oversaturated Windows LCD/OLED display into an ultra-crisp, eye-soothing 300PPI Carta 1300 / Kindle / Kaleido 3 E-Ink paper monitor.**  
> **把普通高刷广色域刺眼显示屏，彻底改造成拥有 300PPI 刀刻印刷感、真实道林纸微纹理与零眩光护眼体验的「超级水墨屏」。**

---

## 为什么普通系统灰度（`Win + Ctrl + C`）依然刺眼又难看？

原生 Windows 灰度只是机械地做去饱和，留下了 4 个导致视觉疲劳和信息混乱的痛点：

| 痛点 | 普通系统灰度 | **Color2EInk 超级水墨屏引擎** |
| :--- | :--- | :--- |
| **纯白发光刺眼** | `#FFFFFF` 以 300–450 nit 背光直射视网膜 | **漫反射纸底压制**（`#E6E2D6` / 4500K 暖宣纸）+ **DDC/CI & WMI 物理背光对齐** |
| **纯黑散光晕影** | `#000000` 极端反差导致文字边缘眩光 | **深炭墨底抬升**（`#17181A`，模拟 Carta 1300 真实 12:1~16:1 印刷对比度） |
| **色彩语义坍缩** | 红/蓝/绿按钮全糊成同一坨灰，令人困惑 | **等亮度彩边防糊轮廓（Chroma Edge）** + **Oklab 感知亮度** + 可选 **Kaleido 3 极淡彩墨** |
| **低 PPI 发虚与玻璃感** | ClearType 红蓝彩边变成灰度锯齿，玻璃反光感强 | **300PPI 文字笔画墨水加粗 + 无晕影 CAS 锐化 + 零闪烁静态蓝噪纸纹 + 纯灰度字体调优** |

---

## 核心架构 · 三管线自由切换

```mermaid
flowchart LR
    A["Desktop / Apps / IDE"] --> B{"Color2EInk Orchestrator"}
    B -->|"Engine 2 · 极致 300PPI 物理纸感"| C["Native C++ DX11 Overlay<br/>DXGI Desktop Duplication + WDA_EXCLUDEFROMCAPTURE"]
    C --> D["super_eink.hlsl GPU Shader<br/>300PPI墨水加粗 · CAS锐化 · 静态纸纹 · 16阶抖动 · Kaleido3"]
    B -->|"Engine 1A · 240Hz 零延迟"| E["Windows Magnification.dll<br/>全 5x5 仿射纸白/炭墨矩阵 (0% GPU)"]
    B -->|"Engine 1B · Win11 硬件管道"| F["Native MHC2 ICC v4.3 (.icm)<br/>按屏绑定 3x4 矩阵 + 1024点 sf32 LUT"]
    B --> G["VESA DDC/CI + WMI 硬件背光联动"]
    B --> H["纯灰度字体去彩边 + CrashGuard 崩溃自动还原"]
```

### 核心特性一览
* **真·全局混合双管线（v1.1 彻底解决输入法/任务栏漏色 + 极细边框消失）**
  * **全局防漏色守卫（`Magnification` DWM 底层）+ DX11 300PPI 空间增强层（代数逆映射）**：输入法候选框（IME）、底部任务栏、开始菜单、Alt+Tab 切换窗全部 100% 同步水墨化，彻底零漏色、零双重变暗；切换软件时自动重保顶层。
  * **1px 极细输入框/卡片边框墨线强化算法（UI Border Ink）**：保留高光斜率（`whiteClip=1.0`）并定向探测 1px–2px 极浅灰边框（如 `#E5E7EB` 叠在 `#FFFFFF` 上）与圆角边沿，将其强化为清晰的石墨细线，同时保持纯白纸面一尘不染。
* **Native DX11 + HLSL 物理纸感引擎 (`native/src/super_eink_overlay.cpp`)**
  * 多显卡/双屏原生支持（精准匹配每个显示器所属的 `IDXGIAdapter`，支持**单屏生效**或**双屏联动**）。
  * 使用 `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)` 彻底避免自捕获黑屏与镜像死循环；100% 鼠标穿透，保留 **240Hz 硬件指针零延迟**。
  * 通过 Windows **命名共享内存 (`Local\Color2EInkSharedParams_v1`)** 实现 0ms 零磁盘 I/O 实时拖动调参。
* **零延迟原生双保险**
  * **Engine 1A (`mag_engine.py`)**：完整利用 `Magnification.dll` 第 5 行仿射偏移量，240Hz 零延迟同时实现“炭黑抬升 + 纸白压制”。
  * **Engine 1B (`mhc2_icc.py`)**：纯 Python 按字节生成符合 Windows 11 规范的 **`MHC2` ICC v4.3 `.icm` 配置文件**（3×4 线性矩阵 + 三通道 1024 点 `sf32` S 曲线 1D LUT），支持通过 `mscms.dll` 按显示器独立绑定与卸载。
* **6 套科学标定水墨预设 (`presets.py`)**
  1. `carta1300` — **旗舰 Carta 1300 · 极致黑白**：高锐度中性漫反射白纸 + 浓炭黑印刷字。
  2. `kindle_warm` — **Kindle 暖宣纸 (4500K)**：重度去蓝光 + 细腻道林纸纤维，长文阅读首选。
  3. `kaleido3` — **Kaleido 3 淡彩墨**：保留约 12%~18% 莫兰迪印刷级淡彩，**写代码/看网页能清晰分辨红绿报错与链接且绝不刺眼**。
  4. `remarkable` — **reMarkable 冷灰画纸**：极细线条与高对比，适合读 PDF 论文、公式、架构图。
  5. `night_ink` — **深夜炭墨纸**：暗黑炭灰纸底 + 柔和米白骨墨文字，关灯零眩光。
  6. `carta16` — **经典 16 阶物理抖动**：真实 4-bit 电泳水墨灰阶 + 静止蓝噪空间抖动（绝不频闪）。
* **硬件背光 + 字体渲染 + 安全看门狗**
  * **VESA DDC/CI + WMI 硬件联动**：自动识别外接显示器（Dell/LG/ASUS 等支持 DDC/CI 的桌面屏）与笔记本内屏，自动备份原厂亮度并在开启水墨屏时压至真实纸面反射亮度，退出无损还原。
  * **一键关闭 ClearType 彩边**：备份注册表后切换至 `FontSmoothingType = 1`（纯灰度抗锯齿）并加深墨重 Gamma、关闭花哨动画；随时一键无损还原。
  * **独立 CrashGuard 看门狗 (`watchdog.py`)**：即便主程序被强杀或意外崩溃，独立守护进程也会在毫秒内还原显示器色彩、清理叠加层并恢复原厂背光。
* **兼容 ShaderGlass / MacType / VS Code / 浏览器**
  * `shaders/` 目录内置全套 RetroArch / [ShaderGlass](https://github.com/mausimus/ShaderGlass) 兼容的 `.slang` & `.slangp` 着色器。
  * `presets/` 目录附带 `browser_eink.css`（Stylus）、`vscode_eink_settings.json` 与 `mactype_eink_300dpi.ini`。

---

## 快速上手

### 1. 环境要求
* **Windows 10 (2004+) / Windows 11 (22H2 / 24H2 / 25H2)**
* **Python 3.10+**（零第三方依赖！纯标准库 + Win32 ctypes）
* 编译 Native DX11 引擎需要 **MinGW-w64 (`g++`)** 或 **Visual Studio (`cl.exe`)**

### 2. 编译并启动桌面控制台
```powershell
# 1. 编译原生 DX11 HLSL 水墨叠加引擎（生成 bin/super_eink_overlay.exe）
powershell -ExecutionPolicy Bypass -File .\scripts\build_native.ps1

# 2. 启动极简纸感桌面控制台（或直接双击 launch.bat）
python -m color2eink gui
```

### 3. 全局热键（任何软件/全屏下即时生效）

| 快捷键 | 功能 |
| :--- | :--- |
| `Ctrl + Alt + E` | 一键开启 / 关闭超级水墨屏 |
| `Ctrl + Alt + G` | 在 **GPU 300PPI 物理纸感** 与 **240Hz 零延迟原生** 引擎间秒切 |
| `Ctrl + Alt + 1` | **Carta 1300**（旗舰极致黑白） |
| `Ctrl + Alt + 2` | **Kindle 暖宣纸**（4500K 深度护眼） |
| `Ctrl + Alt + 3` | **Kaleido 3 淡彩墨**（编程推荐） |
| `Ctrl + Alt + 4` | **reMarkable 冷灰画纸**（论文/PDF） |
| `Ctrl + Alt + 5` | **深夜炭墨纸**（关灯阅读） |
| `Ctrl + Alt + 6` | **Carta 16 阶物理抖动** |
| `Ctrl + Alt + 0` | **紧急全还原**（立刻恢复色彩 + 关闭叠加层 + 还原硬件背光） |

### 4. 常用命令行用法
```powershell
# 查看本机所有显示器及 DDC/CI + WMI 背光状态
python -m color2eink monitors

# 仅在外接屏开启 Carta 1300 物理纸感并同步降低硬件背光
python -m color2eink on --preset carta1300 --engine gpu_dx11 --monitor "\\.\DISPLAY2" --sync-backlight

# 仅使用 240Hz 零延迟原生模式（Kaleido 3 淡彩墨）
python -m color2eink on --preset kaleido3 --engine zero_latency_mag

# 导出全套 Windows 11 原生 MHC2 硬件校准 .icm 文件
python -m color2eink export-mhc2

# 将 Carta 1300 MHC2 .icm 直接绑定到指定显示器（0 后台、0 延迟）
python -m color2eink bind-mhc2 --preset carta1300 --monitor "\\.\DISPLAY2"
python -m color2eink unbind-mhc2 --monitor ALL

# 一键关闭 ClearType RGB 彩边（纯灰度抗锯齿）与无损还原
python -m color2eink font eink
python -m color2eink font restore

# 任何时候的终极紧急还原命令
python -m color2eink reset
```

---

## 反作弊安全提示（Anti-Cheat Notice）

> [!WARNING]
> 在游玩使用内核级反作弊的竞技网游（如 **腾讯 ACE / 三角洲行动、Riot Vanguard、Easy Anti-Cheat、BattlEye**）之前，**请务必完全退出 `Color2EInk`（确保任务管理器中无 `super_eink_overlay.exe` 运行）**！
> * `DX11 物理纸感叠加层` 使用了全屏透明穿透窗 + `WDA_EXCLUDEFROMCAPTURE` + `IDXGIOutputDuplication` 截屏，虽然本软件绝不读取游戏内存、不注入 DLL，但上述系统特征容易被严格的反作弊系统误判为外部覆盖层。
> * 如需 100% 零进程、零反作弊风险的长期护眼方案，请使用本项目的 **Win11 原生 `MHC2` `.icm` 硬件色彩配置文件**（绑定后直接关闭软件即可）。

---

## 致谢与灵感来源

本项目融合并吸收了多个优秀开源项目的核心思想：
* [Destroyer-official/PaperScreen](https://github.com/Destroyer-official/PaperScreen) — 纸面反射动态范围、DDC/CI 与光学舒适模型
* [mausimus/ShaderGlass](https://github.com/mausimus/ShaderGlass) — 实时 GPU 像素级着色器桌面叠加理念与 `.slang` 生态
* [dantmnf/MHC2](https://github.com/dantmnf/MHC2) — Windows 11 现代硬件色彩管道 `MHC2` 规范
* [hocinechero/EyeGuard](https://github.com/hocinechero/EyeGuard) — 独立崩溃恢复看门狗（Crash Guard）安全架构
* [kiteretsu903/eink-assistant](https://github.com/kiteretsu903/eink-assistant) — 墨水屏文字加黑曲线思路
* [bp2008/BetterClearTypeTuner](https://github.com/bp2008/BetterClearTypeTuner) & [snowie2000/mactype](https://github.com/snowie2000/mactype) — 消灭 ClearType 彩边与印刷级灰度字体渲染

## License

[MIT License](LICENSE)
