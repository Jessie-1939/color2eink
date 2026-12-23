// ============================================================================
// Color2EInk — Native DirectX 11 Fullscreen E-Ink Overlay Engine
//
// Features:
//  - Multi-GPU / Hybrid Laptop support (matches exact IDXGIAdapter per monitor)
//  - Multi-Monitor & Single-Monitor targeting (specific display or ALL)
//  - Zero-feedback-loop capture via WDA_EXCLUDEFROMCAPTURE (Win10 2004+ / Win11)
//  - 100% mouse click-through, Alt+Tab hidden, native 240Hz hardware cursor preserved
//  - Real-time zero-I/O live shader parameter updates via Windows Shared Memory
//  - Automatic recovery from DXGI_ERROR_ACCESS_LOST (UAC, display switch, sleep)
//  - Graceful exit & emergency hotkey cleanup
// ============================================================================

#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#ifndef WINVER
#define WINVER 0x0A00
#endif
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX

#include <windows.h>
#include <mmsystem.h>
#include <shellapi.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <d3dcompiler.h>

#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <memory>
#include <string>
#include <thread>
#include <vector>

#ifndef WDA_EXCLUDEFROMCAPTURE
#define WDA_EXCLUDEFROMCAPTURE 0x00000011
#endif

// Shared memory layout (MUST match color2eink/dx11_engine.py struct!)
#pragma pack(push, 4)
struct SharedEInkState
{
    uint32_t magic;            // 0x45494E4B ('EINK')
    uint32_t version;          // 2
    uint32_t seq;              // incremented on update
    uint32_t flags;            // bit 0: enabled, bit 1: shutdown requested

    float paperR, paperG, paperB, enabled;
    float inkR, inkG, inkB, invert;
    float contrast, gamma, whiteClip, blackCrush;
    float sharpen, inkThickening, chromaEdge, colorRetention;
    float grain, fiber, cartaLevels, dither;
    float vignette, blueCut, targetFps, borderEnhance;
    float hybridMagActive, hybridSatMag, reserved0, reserved1;
};
#pragma pack(pop)

struct ShaderCB
{
    float paperColor[4];
    float inkColor[4];
    float toneParams[4];
    float dpiParams[4];
    float paperParams[4];
    float screenInfo[4];
    float hybridParams[4];
};

static const uint32_t SHARED_MAGIC = 0x45494E4Bu;
static const wchar_t* SHARED_MEM_NAME = L"Local\\Color2EInkSharedParams_v2";

static std::atomic<bool> g_running{true};

// Dynamic D3DCompile loader so MinGW builds cleanly without libd3dcompiler_47.a
typedef HRESULT(WINAPI* PFN_D3DCompile)(
    LPCVOID, SIZE_T, LPCSTR, const D3D_SHADER_MACRO*, ID3DInclude*,
    LPCSTR, LPCSTR, UINT, UINT, ID3DBlob**, ID3DBlob**);

static PFN_D3DCompile g_pD3DCompile = nullptr;

static bool LoadD3DCompiler()
{
    const wchar_t* dlls[] = {L"d3dcompiler_47.dll", L"d3dcompiler_46.dll", L"d3dcompiler_43.dll"};
    for (const wchar_t* name : dlls)
    {
        HMODULE mod = LoadLibraryW(name);
        if (mod)
        {
            g_pD3DCompile = reinterpret_cast<PFN_D3DCompile>(
                reinterpret_cast<void*>(GetProcAddress(mod, "D3DCompile")));
            if (g_pD3DCompile)
                return true;
        }
    }
    return false;
}

static void EnablePerMonitorDpiAwareness()
{
    HMODULE user32 = GetModuleHandleW(L"user32.dll");
    if (user32)
    {
        typedef BOOL(WINAPI* PFN_SetProcessDpiAwarenessContext)(HANDLE);
        auto fn = reinterpret_cast<PFN_SetProcessDpiAwarenessContext>(
            reinterpret_cast<void*>(GetProcAddress(user32, "SetProcessDpiAwarenessContext")));
        if (fn)
        {
            // DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = (HANDLE)-4
            fn(reinterpret_cast<HANDLE>(static_cast<intptr_t>(-4)));
            return;
        }
        typedef BOOL(WINAPI* PFN_SetProcessDPIAware)();
        auto fnOld = reinterpret_cast<PFN_SetProcessDPIAware>(
            reinterpret_cast<void*>(GetProcAddress(user32, "SetProcessDPIAware")));
        if (fnOld) fnOld();
    }
}

static std::string ReadFileBytes(const std::wstring& path)
{
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE)
        return {};
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart <= 0 || sz.QuadPart > 16 * 1024 * 1024)
    {
        CloseHandle(h);
        return {};
    }
    std::string out(static_cast<size_t>(sz.QuadPart), '\0');
    DWORD read = 0;
    ReadFile(h, &out[0], static_cast<DWORD>(sz.QuadPart), &read, nullptr);
    CloseHandle(h);
    out.resize(read);
    return out;
}

static std::wstring GetExeDir()
{
    wchar_t buf[MAX_PATH * 2]{};
    DWORD len = GetModuleFileNameW(nullptr, buf, MAX_PATH * 2);
    std::wstring s(buf, len);
    size_t pos = s.find_last_of(L"\\/");
    return (pos == std::wstring::npos) ? L"." : s.substr(0, pos);
}

static SharedEInkState MakeDefaultCarta1300()
{
    SharedEInkState st{};
    st.magic = SHARED_MAGIC;
    st.version = 2;
    st.seq = 1;
    st.flags = 1;
    // Flagship Carta 1300 crisp neutral snow-white paper (zero jaggies, 120 FPS)
    st.paperR = 0.985f; st.paperG = 0.985f; st.paperB = 0.978f; st.enabled = 1.0f;
    st.inkR   = 0.000f; st.inkG   = 0.000f; st.inkB   = 0.000f; st.invert  = 0.0f;
    st.contrast = 1.00f; st.gamma = 1.40f; st.whiteClip = 1.00f; st.blackCrush = 0.00f;
    st.sharpen = 0.00f; st.inkThickening = 0.00f; st.chromaEdge = 0.18f; st.colorRetention = 0.0f;
    st.grain = 0.000f; st.fiber = 0.000f; st.cartaLevels = 0.0f; st.dither = 0.65f;
    st.vignette = 0.00f; st.blueCut = 0.00f; st.targetFps = 120.0f; st.borderEnhance = 0.00f;
    st.hybridMagActive = 0.0f; st.hybridSatMag = 0.0f;
    return st;
}

static LRESULT CALLBACK OverlayWndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp)
{
    switch (msg)
    {
    case WM_NCHITTEST:
        return HTTRANSPARENT;
    case WM_MOUSEACTIVATE:
        return MA_NOACTIVATE;
    case WM_ERASEBKGND:
        return 1;
    case WM_CLOSE:
    case WM_DESTROY:
        g_running = false;
        PostQuitMessage(0);
        return 0;
    default:
        return DefWindowProcW(hwnd, msg, wp, lp);
    }
}

struct MonitorTarget
{
    UINT adapterIndex = 0;
    UINT outputIndex  = 0;
    std::wstring deviceName;
    RECT rect{};
    int width  = 0;
    int height = 0;
};

static std::vector<MonitorTarget> EnumerateDxgiTargets(const std::wstring& filterDevice, int monitorIndexFilter)
{
    std::vector<MonitorTarget> results;
    IDXGIFactory1* factory = nullptr;
    if (FAILED(CreateDXGIFactory1(__uuidof(IDXGIFactory1), reinterpret_cast<void**>(&factory))))
        return results;

    int globalIdx = 0;
    for (UINT a = 0;; ++a)
    {
        IDXGIAdapter1* adapter = nullptr;
        if (factory->EnumAdapters1(a, &adapter) == DXGI_ERROR_NOT_FOUND)
            break;

        for (UINT o = 0;; ++o)
        {
            IDXGIOutput* output = nullptr;
            if (adapter->EnumOutputs(o, &output) == DXGI_ERROR_NOT_FOUND)
                break;

            DXGI_OUTPUT_DESC desc{};
            if (SUCCEEDED(output->GetDesc(&desc)) && desc.AttachedToDesktop)
            {
                int w = desc.DesktopCoordinates.right - desc.DesktopCoordinates.left;
                int h = desc.DesktopCoordinates.bottom - desc.DesktopCoordinates.top;
                if (w > 0 && h > 0)
                {
                    std::wstring dev(desc.DeviceName);
                    bool match = true;
                    if (!filterDevice.empty() && filterDevice != L"ALL")
                    {
                        match = (_wcsicmp(dev.c_str(), filterDevice.c_str()) == 0);
                    }
                    else if (monitorIndexFilter >= 0)
                    {
                        match = (globalIdx == monitorIndexFilter);
                    }

                    if (match)
                    {
                        MonitorTarget t;
                        t.adapterIndex = a;
                        t.outputIndex  = o;
                        t.deviceName   = dev;
                        t.rect         = desc.DesktopCoordinates;
                        t.width        = w;
                        t.height       = h;
                        results.push_back(t);
                    }
                    ++globalIdx;
                }
            }
            output->Release();
        }
        adapter->Release();
    }
    factory->Release();
    return results;
}

class MonitorOverlay
{
public:
    MonitorTarget target;
    HWND hwnd = nullptr;

    ID3D11Device*           device    = nullptr;
    ID3D11DeviceContext*    ctx       = nullptr;
    IDXGISwapChain*         swapChain = nullptr;
    ID3D11RenderTargetView* rtv       = nullptr;
    IDXGIOutputDuplication* dup       = nullptr;

    ID3D11VertexShader* vs      = nullptr;
    ID3D11PixelShader*  ps      = nullptr;
    ID3D11Buffer*       cbuffer = nullptr;
    ID3D11SamplerState* sampler = nullptr;

    ID3D11Texture2D*          capturedTex = nullptr;
    ID3D11ShaderResourceView* capturedSrv = nullptr;

    bool hasFrame = false;
    uint64_t framesRendered = 0;

    ~MonitorOverlay() { Cleanup(); }

    bool Init(HINSTANCE hInst, const wchar_t* wndClass, const std::string& hlslSource)
    {
        // 1. Create borderless topmost click-through overlay window
        DWORD exStyle = WS_EX_TOPMOST | WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE;
        hwnd = CreateWindowExW(
            exStyle, wndClass, L"Color2EInk Overlay",
            WS_POPUP,
            target.rect.left, target.rect.top,
            target.width, target.height,
            nullptr, nullptr, hInst, nullptr);

        if (!hwnd)
        {
            fwprintf(stderr, L"[ERR] CreateWindowExW failed for %ls (err=%lu)\n",
                     target.deviceName.c_str(), GetLastError());
            return false;
        }

        // Required for WS_EX_LAYERED + WS_EX_TRANSPARENT true click-through
        SetLayeredWindowAttributes(hwnd, 0, 255, LWA_ALPHA);

        // CRITICAL: Exclude overlay from Desktop Duplication so we never capture ourselves!
        HMODULE u32 = GetModuleHandleW(L"user32.dll");
        typedef BOOL(WINAPI* PFN_SetWindowDisplayAffinity)(HWND, DWORD);
        auto pSetAffinity = u32 ? reinterpret_cast<PFN_SetWindowDisplayAffinity>(
            reinterpret_cast<void*>(GetProcAddress(u32, "SetWindowDisplayAffinity"))) : nullptr;
        if (!pSetAffinity || !pSetAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE))
        {
            fwprintf(stderr, L"[WARN] SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE) failed (err=%lu)\n",
                     GetLastError());
        }

        // 2. Find exact DXGI Adapter & Output owning this monitor
        IDXGIFactory1* factory = nullptr;
        if (FAILED(CreateDXGIFactory1(__uuidof(IDXGIFactory1), reinterpret_cast<void**>(&factory))))
            return false;

        IDXGIAdapter1* adapter = nullptr;
        HRESULT hr = factory->EnumAdapters1(target.adapterIndex, &adapter);
        factory->Release();
        if (FAILED(hr) || !adapter)
            return false;

        // 3. Create D3D11 Device + SwapChain on the owning adapter
        DXGI_SWAP_CHAIN_DESC scd{};
        scd.BufferCount = 2;
        scd.BufferDesc.Width = static_cast<UINT>(target.width);
        scd.BufferDesc.Height = static_cast<UINT>(target.height);
        scd.BufferDesc.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
        scd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
        scd.OutputWindow = hwnd;
        scd.SampleDesc.Count = 1;
        scd.Windowed = TRUE;
        scd.SwapEffect = DXGI_SWAP_EFFECT_DISCARD;

        D3D_FEATURE_LEVEL flOut{};
        D3D_FEATURE_LEVEL flReq[] = {D3D_FEATURE_LEVEL_11_0, D3D_FEATURE_LEVEL_10_1};

        hr = D3D11CreateDeviceAndSwapChain(
            adapter, D3D_DRIVER_TYPE_UNKNOWN, nullptr,
            D3D11_CREATE_DEVICE_BGRA_SUPPORT,
            flReq, 2, D3D11_SDK_VERSION,
            &scd, &swapChain, &device, &flOut, &ctx);

        if (FAILED(hr))
        {
            fwprintf(stderr, L"[ERR] D3D11CreateDeviceAndSwapChain failed for %ls: 0x%08lX\n",
                     target.deviceName.c_str(), static_cast<unsigned long>(hr));
            adapter->Release();
            return false;
        }

        // Disable Alt+Enter fullscreen hijack
        IDXGIDevice* dxgiDev = nullptr;
        if (SUCCEEDED(device->QueryInterface(__uuidof(IDXGIDevice), reinterpret_cast<void**>(&dxgiDev))))
        {
            IDXGIAdapter* adp = nullptr;
            if (SUCCEEDED(dxgiDev->GetAdapter(&adp)))
            {
                IDXGIFactory* fac = nullptr;
                if (SUCCEEDED(adp->GetParent(__uuidof(IDXGIFactory), reinterpret_cast<void**>(&fac))))
                {
                    fac->MakeWindowAssociation(hwnd, DXGI_MWA_NO_ALT_ENTER);
                    fac->Release();
                }
                adp->Release();
            }
            dxgiDev->Release();
        }

        // 4. Backbuffer RTV
        ID3D11Texture2D* bb = nullptr;
        hr = swapChain->GetBuffer(0, __uuidof(ID3D11Texture2D), reinterpret_cast<void**>(&bb));
        if (FAILED(hr))
        {
            adapter->Release();
            return false;
        }
        hr = device->CreateRenderTargetView(bb, nullptr, &rtv);
        bb->Release();
        if (FAILED(hr))
        {
            adapter->Release();
            return false;
        }

        // 5. Compile HLSL Vertex & Pixel Shaders
        if (!CompileShaders(hlslSource))
        {
            adapter->Release();
            return false;
        }

        // 6. Constant Buffer + Point Sampler + Copy Texture
        D3D11_BUFFER_DESC cbd{};
        cbd.ByteWidth = sizeof(ShaderCB);
        cbd.Usage = D3D11_USAGE_DYNAMIC;
        cbd.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
        cbd.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
        if (FAILED(device->CreateBuffer(&cbd, nullptr, &cbuffer)))
        {
            adapter->Release();
            return false;
        }

        D3D11_SAMPLER_DESC sd{};
        sd.Filter = D3D11_FILTER_MIN_MAG_MIP_POINT;
        sd.AddressU = D3D11_TEXTURE_ADDRESS_CLAMP;
        sd.AddressV = D3D11_TEXTURE_ADDRESS_CLAMP;
        sd.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP;
        if (FAILED(device->CreateSamplerState(&sd, &sampler)))
        {
            adapter->Release();
            return false;
        }

        D3D11_TEXTURE2D_DESC td{};
        td.Width = static_cast<UINT>(target.width);
        td.Height = static_cast<UINT>(target.height);
        td.MipLevels = 1;
        td.ArraySize = 1;
        td.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
        td.SampleDesc.Count = 1;
        td.Usage = D3D11_USAGE_DEFAULT;
        td.BindFlags = D3D11_BIND_SHADER_RESOURCE;
        if (FAILED(device->CreateTexture2D(&td, nullptr, &capturedTex)))
        {
            adapter->Release();
            return false;
        }
        if (FAILED(device->CreateShaderResourceView(capturedTex, nullptr, &capturedSrv)))
        {
            adapter->Release();
            return false;
        }

        // 7. Create Desktop Duplication on exact IDXGIOutput1
        bool dupOk = CreateDuplication(adapter);
        adapter->Release();
        if (!dupOk)
            return false;

        ShowWindow(hwnd, SW_SHOWNOACTIVATE);
        SetWindowPos(hwnd, HWND_TOPMOST, target.rect.left, target.rect.top,
                     target.width, target.height, SWP_NOACTIVATE | SWP_SHOWWINDOW);
        return true;
    }

    bool CreateDuplication(IDXGIAdapter1* adapterIn = nullptr)
    {
        if (dup)
        {
            dup->Release();
            dup = nullptr;
        }
        IDXGIAdapter1* adapter = adapterIn;
        bool ownAdapter = false;
        if (!adapter)
        {
            IDXGIFactory1* factory = nullptr;
            if (FAILED(CreateDXGIFactory1(__uuidof(IDXGIFactory1), reinterpret_cast<void**>(&factory))))
                return false;
            HRESULT hr = factory->EnumAdapters1(target.adapterIndex, &adapter);
            factory->Release();
            if (FAILED(hr) || !adapter)
                return false;
            ownAdapter = true;
        }

        IDXGIOutput* output = nullptr;
        HRESULT hr = adapter->EnumOutputs(target.outputIndex, &output);
        if (ownAdapter) adapter->Release();
        if (FAILED(hr) || !output)
            return false;

        IDXGIOutput1* output1 = nullptr;
        hr = output->QueryInterface(__uuidof(IDXGIOutput1), reinterpret_cast<void**>(&output1));
        output->Release();
        if (FAILED(hr) || !output1)
            return false;

        hr = output1->DuplicateOutput(device, &dup);
        output1->Release();
        if (FAILED(hr))
        {
            fwprintf(stderr, L"[ERR] DuplicateOutput failed for %ls: 0x%08lX\n",
                     target.deviceName.c_str(), static_cast<unsigned long>(hr));
            return false;
        }
        return true;
    }

    bool CompileShaders(const std::string& src)
    {
        ID3DBlob* vsBlob = nullptr;
        ID3DBlob* psBlob = nullptr;
        ID3DBlob* errBlob = nullptr;

        UINT flags = D3DCOMPILE_ENABLE_STRICTNESS | D3DCOMPILE_OPTIMIZATION_LEVEL3;
        HRESULT hr = g_pD3DCompile(src.data(), src.size(), "super_eink.hlsl", nullptr, nullptr,
                                   "VSMain", "vs_5_0", flags, 0, &vsBlob, &errBlob);
        if (FAILED(hr))
        {
            if (errBlob)
            {
                fprintf(stderr, "[SHADER VS ERR] %.*s\n",
                        static_cast<int>(errBlob->GetBufferSize()),
                        static_cast<const char*>(errBlob->GetBufferPointer()));
                errBlob->Release();
            }
            return false;
        }
        if (errBlob) { errBlob->Release(); errBlob = nullptr; }

        hr = g_pD3DCompile(src.data(), src.size(), "super_eink.hlsl", nullptr, nullptr,
                           "PSMain", "ps_5_0", flags, 0, &psBlob, &errBlob);
        if (FAILED(hr))
        {
            if (errBlob)
            {
                fprintf(stderr, "[SHADER PS ERR] %.*s\n",
                        static_cast<int>(errBlob->GetBufferSize()),
                        static_cast<const char*>(errBlob->GetBufferPointer()));
                errBlob->Release();
            }
            vsBlob->Release();
            return false;
        }
        if (errBlob) { errBlob->Release(); errBlob = nullptr; }

        HRESULT hr1 = device->CreateVertexShader(vsBlob->GetBufferPointer(), vsBlob->GetBufferSize(), nullptr, &vs);
        HRESULT hr2 = device->CreatePixelShader(psBlob->GetBufferPointer(), psBlob->GetBufferSize(), nullptr, &ps);
        vsBlob->Release();
        psBlob->Release();
        return SUCCEEDED(hr1) && SUCCEEDED(hr2);
    }

    void StepFrame(const SharedEInkState& st, bool forceRender)
    {
        if (!dup)
        {
            CreateDuplication(nullptr);
            return;
        }

        // Toggle visibility cleanly if disabled via shared memory
        bool wantVisible = (st.flags & 1u) != 0 && (st.enabled > 0.5f);
        if (!wantVisible)
        {
            if (IsWindowVisible(hwnd))
                ShowWindow(hwnd, SW_HIDE);
            return;
        }
        if (!IsWindowVisible(hwnd))
        {
            ShowWindow(hwnd, SW_SHOWNOACTIVATE);
            SetWindowPos(hwnd, HWND_TOPMOST, target.rect.left, target.rect.top,
                         target.width, target.height, SWP_NOACTIVATE | SWP_SHOWWINDOW);
        }

        IDXGIResource* res = nullptr;
        DXGI_OUTDUPL_FRAME_INFO fi{};
        HRESULT hr = dup->AcquireNextFrame(0, &fi, &res);

        bool gotNewDesktop = false;
        if (hr == S_OK && res)
        {
            ID3D11Texture2D* tex = nullptr;
            if (SUCCEEDED(res->QueryInterface(__uuidof(ID3D11Texture2D), reinterpret_cast<void**>(&tex))))
            {
                D3D11_TEXTURE2D_DESC d{};
                tex->GetDesc(&d);
                if (static_cast<int>(d.Width) == target.width && static_cast<int>(d.Height) == target.height)
                {
                    ctx->CopyResource(capturedTex, tex);
                    hasFrame = true;
                    gotNewDesktop = true;
                }
                tex->Release();
            }
            res->Release();
            dup->ReleaseFrame();
        }
        else if (hr == DXGI_ERROR_ACCESS_LOST)
        {
            CreateDuplication(nullptr);
            return;
        }
        else if (hr != DXGI_ERROR_WAIT_TIMEOUT)
        {
            return;
        }

        if (!hasFrame || (!gotNewDesktop && !forceRender))
            return;

        // Upload live shader parameters
        D3D11_MAPPED_SUBRESOURCE mapped{};
        if (SUCCEEDED(ctx->Map(cbuffer, 0, D3D11_MAP_WRITE_DISCARD, 0, &mapped)))
        {
            ShaderCB* cb = reinterpret_cast<ShaderCB*>(mapped.pData);
            cb->paperColor[0]  = st.paperR;    cb->paperColor[1]  = st.paperG;        cb->paperColor[2]  = st.paperB;      cb->paperColor[3]  = st.enabled;
            cb->inkColor[0]    = st.inkR;      cb->inkColor[1]    = st.inkG;          cb->inkColor[2]    = st.inkB;        cb->inkColor[3]    = st.invert;
            cb->toneParams[0]  = st.contrast;  cb->toneParams[1]  = st.gamma;         cb->toneParams[2]  = st.whiteClip;   cb->toneParams[3]  = st.blackCrush;
            cb->dpiParams[0]   = st.sharpen;   cb->dpiParams[1]   = st.inkThickening; cb->dpiParams[2]   = st.chromaEdge;  cb->dpiParams[3]   = st.colorRetention;
            cb->paperParams[0] = st.grain;     cb->paperParams[1] = st.fiber;         cb->paperParams[2] = st.cartaLevels; cb->paperParams[3] = st.dither;
            cb->screenInfo[0]  = static_cast<float>(target.width);
            cb->screenInfo[1]  = static_cast<float>(target.height);
            cb->screenInfo[2]  = st.vignette;
            cb->screenInfo[3]  = st.blueCut;
            cb->hybridParams[0] = st.borderEnhance;
            cb->hybridParams[1] = st.hybridMagActive;
            cb->hybridParams[2] = st.hybridSatMag;
            cb->hybridParams[3] = 0.0f;
            ctx->Unmap(cbuffer, 0);
        }

        D3D11_VIEWPORT vp{};
        vp.Width = static_cast<float>(target.width);
        vp.Height = static_cast<float>(target.height);
        vp.MaxDepth = 1.0f;

        ctx->OMSetRenderTargets(1, &rtv, nullptr);
        ctx->RSSetViewports(1, &vp);
        ctx->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        ctx->IASetInputLayout(nullptr);
        ctx->VSSetShader(vs, nullptr, 0);
        ctx->PSSetShader(ps, nullptr, 0);
        ctx->PSSetConstantBuffers(0, 1, &cbuffer);
        ctx->PSSetShaderResources(0, 1, &capturedSrv);
        ctx->PSSetSamplers(0, 1, &sampler);

        ctx->Draw(3, 0);

        // Unbind SRV to avoid hazards
        ID3D11ShaderResourceView* nullSrv = nullptr;
        ctx->PSSetShaderResources(0, 1, &nullSrv);

        swapChain->Present(0, 0);
        ++framesRendered;
    }

    void Cleanup()
    {
        if (dup)         { dup->Release();         dup = nullptr; }
        if (capturedSrv) { capturedSrv->Release(); capturedSrv = nullptr; }
        if (capturedTex) { capturedTex->Release(); capturedTex = nullptr; }
        if (sampler)     { sampler->Release();     sampler = nullptr; }
        if (cbuffer)     { cbuffer->Release();     cbuffer = nullptr; }
        if (ps)          { ps->Release();          ps = nullptr; }
        if (vs)          { vs->Release();          vs = nullptr; }
        if (rtv)         { rtv->Release();         rtv = nullptr; }
        if (swapChain)   { swapChain->Release();   swapChain = nullptr; }
        if (ctx)         { ctx->Release();         ctx = nullptr; }
        if (device)      { device->Release();      device = nullptr; }
        if (hwnd)        { DestroyWindow(hwnd);    hwnd = nullptr; }
    }
};

static BOOL WINAPI ConsoleCtrlHandler(DWORD ctrlType)
{
    if (ctrlType == CTRL_C_EVENT || ctrlType == CTRL_BREAK_EVENT || ctrlType == CTRL_CLOSE_EVENT)
    {
        g_running = false;
        return TRUE;
    }
    return FALSE;
}

int wmain(int argc, wchar_t** argv)
{
    EnablePerMonitorDpiAwareness();
    SetConsoleCtrlHandler(ConsoleCtrlHandler, TRUE);

    std::wstring monitorFilter = L"ALL";
    int monitorIndex = -1;
    std::wstring shaderPath;
    int selfTestSeconds = 0;
    bool listOnly = false;

    for (int i = 1; i < argc; ++i)
    {
        std::wstring arg = argv[i];
        if ((arg == L"--monitor" || arg == L"-m") && i + 1 < argc)
        {
            monitorFilter = argv[++i];
        }
        else if ((arg == L"--index" || arg == L"-i") && i + 1 < argc)
        {
            monitorIndex = _wtoi(argv[++i]);
            monitorFilter.clear();
        }
        else if ((arg == L"--shader" || arg == L"-s") && i + 1 < argc)
        {
            shaderPath = argv[++i];
        }
        else if (arg == L"--self-test" && i + 1 < argc)
        {
            selfTestSeconds = _wtoi(argv[++i]);
        }
        else if (arg == L"--list")
        {
            listOnly = true;
        }
    }

    auto targets = EnumerateDxgiTargets(listOnly ? L"ALL" : monitorFilter, listOnly ? -1 : monitorIndex);
    if (listOnly)
    {
        for (size_t i = 0; i < targets.size(); ++i)
        {
            wprintf(L"%zu|%ls|adapter=%u|output=%u|rect=%ld,%ld,%ld,%ld|%dx%d\n",
                    i, targets[i].deviceName.c_str(),
                    targets[i].adapterIndex, targets[i].outputIndex,
                    targets[i].rect.left, targets[i].rect.top,
                    targets[i].rect.right, targets[i].rect.bottom,
                    targets[i].width, targets[i].height);
        }
        return 0;
    }

    if (targets.empty())
    {
        fwprintf(stderr, L"[ERR] No matching active desktop monitors found.\n");
        return 1;
    }

    if (!LoadD3DCompiler())
    {
        fwprintf(stderr, L"[ERR] Could not load d3dcompiler_47.dll.\n");
        return 2;
    }

    if (shaderPath.empty())
    {
        std::wstring exeDir = GetExeDir();
        std::wstring candidates[] = {
            exeDir + L"\\..\\native\\shaders\\super_eink.hlsl",
            exeDir + L"\\super_eink.hlsl",
            L"native\\shaders\\super_eink.hlsl"
        };
        for (const auto& c : candidates)
        {
            if (GetFileAttributesW(c.c_str()) != INVALID_FILE_ATTRIBUTES)
            {
                shaderPath = c;
                break;
            }
        }
    }

    std::string hlsl = ReadFileBytes(shaderPath);
    if (hlsl.empty())
    {
        fwprintf(stderr, L"[ERR] Failed to read shader file: %ls\n", shaderPath.c_str());
        return 3;
    }

    // Open or create Shared Memory block for zero-latency Python UI control
    HANDLE hMap = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE,
                                     0, sizeof(SharedEInkState), SHARED_MEM_NAME);
    SharedEInkState* sharedView = nullptr;
    if (hMap)
    {
        sharedView = reinterpret_cast<SharedEInkState*>(
            MapViewOfFile(hMap, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(SharedEInkState)));
        if (sharedView && sharedView->magic != SHARED_MAGIC)
        {
            *sharedView = MakeDefaultCarta1300();
        }
    }
    SharedEInkState localState = sharedView ? *sharedView : MakeDefaultCarta1300();

    // Register overlay window class
    HINSTANCE hInst = GetModuleHandleW(nullptr);
    const wchar_t* wndClass = L"Color2EInkDX11OverlayClass";
    WNDCLASSEXW wc{};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = OverlayWndProc;
    wc.hInstance = hInst;
    wc.lpszClassName = wndClass;
    RegisterClassExW(&wc);

    std::vector<std::unique_ptr<MonitorOverlay>> overlays;
    for (const auto& t : targets)
    {
        auto ov = std::make_unique<MonitorOverlay>();
        ov->target = t;
        if (ov->Init(hInst, wndClass, hlsl))
        {
            wprintf(L"[OK] Overlay active on %ls (%dx%d, adapter=%u)\n",
                    t.deviceName.c_str(), t.width, t.height, t.adapterIndex);
            overlays.push_back(std::move(ov));
        }
    }
    fflush(stdout);

    if (overlays.empty())
    {
        fwprintf(stderr, L"[ERR] Failed to initialize overlay on all target monitors.\n");
        if (sharedView) UnmapViewOfFile(sharedView);
        if (hMap) CloseHandle(hMap);
        return 4;
    }

    // Request 1ms Windows multimedia timer precision so Sleep() hits true 120-240 FPS
    // instead of rounding up to 31.25ms (32 FPS stutter)!
    timeBeginPeriod(1);

    auto startTime = std::chrono::steady_clock::now();
    uint32_t lastSeq = 0;
    HWND lastFg = nullptr;
    auto lastTopCheck = std::chrono::steady_clock::now();

    while (g_running)
    {
        MSG msg{};
        while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE))
        {
            if (msg.message == WM_QUIT)
            {
                g_running = false;
                break;
            }
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        if (!g_running) break;

        bool paramsChanged = false;
        if (sharedView && sharedView->magic == SHARED_MAGIC)
        {
            if ((sharedView->flags & 2u) != 0)
            {
                g_running = false;
                break;
            }
            if (sharedView->seq != lastSeq)
            {
                localState = *sharedView;
                lastSeq = localState.seq;
                paramsChanged = true;
            }
        }

        // Re-assert HWND_TOPMOST (without stealing focus) whenever user switches apps
        // so newly activated windows NEVER slip above the DX11 paper-grain overlay!
        auto now = std::chrono::steady_clock::now();
        if (std::chrono::duration_cast<std::chrono::milliseconds>(now - lastTopCheck).count() >= 150)
        {
            lastTopCheck = now;
            HWND fg = GetForegroundWindow();
            if (fg != lastFg)
            {
                lastFg = fg;
                bool wantVis = (localState.flags & 1u) != 0 && (localState.enabled > 0.5f);
                if (wantVis)
                {
                    for (auto& ov : overlays)
                    {
                        if (ov->hwnd && IsWindowVisible(ov->hwnd))
                        {
                            SetWindowPos(ov->hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                         SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER);
                        }
                    }
                }
            }
        }

        auto frameStart = std::chrono::steady_clock::now();
        for (auto& ov : overlays)
        {
            ov->StepFrame(localState, paramsChanged);
        }

        if (selfTestSeconds > 0)
        {
            auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
                std::chrono::steady_clock::now() - startTime).count();
            if (elapsed >= selfTestSeconds * 1000)
                break;
        }

        // High-precision frame pacing (1ms timer resolution -> smooth 120-240 FPS!)
        float fps = (localState.targetFps >= 30.0f && localState.targetFps <= 240.0f) ? localState.targetFps : 120.0f;
        auto targetUs = static_cast<long long>(1000000.0f / fps);
        auto frameUs = std::chrono::duration_cast<std::chrono::microseconds>(
            std::chrono::steady_clock::now() - frameStart).count();
        long long remainUs = targetUs - frameUs;
        if (remainUs > 1500)
        {
            Sleep(static_cast<DWORD>((remainUs - 500) / 1000));
        }
    }

    timeEndPeriod(1);

    for (auto& ov : overlays)
    {
        wprintf(L"[EXIT] %ls rendered %llu frames.\n",
                ov->target.deviceName.c_str(),
                static_cast<unsigned long long>(ov->framesRendered));
        ov->Cleanup();
    }

    if (sharedView) UnmapViewOfFile(sharedView);
    if (hMap) CloseHandle(hMap);
    return 0;
}

// MinGW entry point wrapper (supports both -municode and standard main)
#if !defined(_MSC_VER) && !defined(UNICODE_MAIN_NATIVE)
int main()
{
    int argc = 0;
    wchar_t** argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    int rc = wmain(argc, argv);
    if (argv) LocalFree(argv);
    return rc;
}
#endif
