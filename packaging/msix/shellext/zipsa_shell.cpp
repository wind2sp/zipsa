// Zipsa Windows 11 오른쪽 클릭 메뉴 (Store/MSIX판 전용).
//
// Windows 11의 새 오른쪽 클릭 메뉴는 레지스트리 verb가 아니라 IExplorerCommand COM 객체만 받는다.
// 패키지 매니페스트(AppxManifest.template.xml)의 desktop4:FileExplorerContextMenus가 이 DLL의 두 클래스를
// 모든 파일(*)·폴더(Directory)에 등록하고, Windows가 패키지 전용 대리 프로세스(dllhost)에서 불러 쓴다.
//
//   [집사로 풀기 ▸]  고른 것이 모두 압축 파일일 때만 보임: 여기에 풀기 · 그 자리에 그대로 · 이름 폴더에 · 열기 · 안심 검사
//   [집사로 압축 ▸]  언제나: ZIP으로 바로 · 압축하기…(나누기·암호) · 7Z로 가장 작게
//
// 누르면 같은 폴더의 Zipsa.exe를 zip판 탐색기 메뉴와 같은 인수(--extract-here 등)로, 고른 파일 전부를 넘겨 한 번 실행한다.
// 문구는 zipsa_app/locales/*.json의 shell.* (make_msix.py가 strings.inc로 만든다). 언어는 앱 설정(settings.json의 lang),
// 없으면 Windows 표시 언어.
#include <windows.h>
#include <shlobj.h>
#include <shobjidl_core.h>
#include <shlwapi.h>
#include <appmodel.h>
#include <wrl/module.h>
#include <wrl/implements.h>
#include <wrl/client.h>
#include <string>
#include <vector>

#pragma comment(lib, "shlwapi.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "user32.lib")

using namespace Microsoft::WRL;

namespace {

HMODULE g_module = nullptr;

// ---------------------------------------------------------------- 문구
enum Lang { KO, EN, JA, ZH, NLANG };
enum Str { S_COMPRESS_MENU, S_QUICK_ZIP, S_COMPRESS_DIALOG, S_SMALLEST, S_EXTRACT_MENU, S_EXTRACT_HERE,
           S_EXTRACT_EXACT, S_EXTRACT_FOLDER, S_OPEN, S_CHECK, NSTR };
#include "strings.inc"   // const wchar_t* const kStrings[NLANG][NSTR], const wchar_t* const kArchiveExts[]

std::wstring ReadSmallFile(const std::wstring& path) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr, OPEN_EXISTING, 0, nullptr);
    if (h == INVALID_HANDLE_VALUE) return L"";
    char buf[16384];
    DWORD n = 0;
    BOOL ok = ReadFile(h, buf, sizeof(buf) - 1, &n, nullptr);
    CloseHandle(h);
    if (!ok || n == 0) return L"";
    int wn = MultiByteToWideChar(CP_UTF8, 0, buf, static_cast<int>(n), nullptr, 0);
    std::wstring out(wn, L'\0');
    MultiByteToWideChar(CP_UTF8, 0, buf, static_cast<int>(n), out.data(), wn);
    return out;
}

// settings.json의 "lang": "xx" (앱 안에서 고른 언어). 못 찾으면 L"".
std::wstring LangFromSettings() {
    std::vector<std::wstring> candidates;
    PWSTR roaming = nullptr;
    if (SUCCEEDED(SHGetKnownFolderPath(FOLDERID_RoamingAppData, 0, nullptr, &roaming))) {
        candidates.push_back(std::wstring(roaming) + L"\\Zipsa\\settings.json");
        CoTaskMemFree(roaming);
    }
    // 패키지 앱이 쓴 %APPDATA%는 패키지 전용 폴더로 돌려 저장된다
    wchar_t family[PACKAGE_FAMILY_NAME_MAX_LENGTH + 1] = {};
    UINT32 len = ARRAYSIZE(family);
    PWSTR local = nullptr;
    if (GetCurrentPackageFamilyName(&len, family) == ERROR_SUCCESS &&
        SUCCEEDED(SHGetKnownFolderPath(FOLDERID_LocalAppData, 0, nullptr, &local))) {
        candidates.push_back(std::wstring(local) + L"\\Packages\\" + family +
                             L"\\LocalCache\\Roaming\\Zipsa\\settings.json");
        CoTaskMemFree(local);
    }
    for (const auto& path : candidates) {
        std::wstring s = ReadSmallFile(path);
        size_t k = s.find(L"\"lang\"");
        if (k == std::wstring::npos) continue;
        size_t q1 = s.find(L'"', s.find(L':', k) + 1);
        if (q1 == std::wstring::npos) continue;
        size_t q2 = s.find(L'"', q1 + 1);
        if (q2 == std::wstring::npos) continue;
        return s.substr(q1 + 1, q2 - q1 - 1);
    }
    return L"";
}

Lang CurrentLang() {
    std::wstring l = LangFromSettings();
    if (l == L"ko") return KO;
    if (l == L"en") return EN;
    if (l == L"ja") return JA;
    if (l == L"zh") return ZH;
    switch (PRIMARYLANGID(GetUserDefaultUILanguage())) {
        case LANG_KOREAN: return KO;
        case LANG_JAPANESE: return JA;
        case LANG_CHINESE: return ZH;
        default: return EN;
    }
}

HRESULT DupString(const wchar_t* s, LPWSTR* out) { return SHStrDupW(s, out); }

// ---------------------------------------------------------------- 경로·실행
std::wstring ModuleDir() {
    wchar_t p[MAX_PATH * 4];
    DWORD n = GetModuleFileNameW(g_module, p, ARRAYSIZE(p));
    if (n == 0 || n >= ARRAYSIZE(p)) return L"";
    PathRemoveFileSpecW(p);
    return p;
}

std::wstring ExePath() { return ModuleDir() + L"\\Zipsa.exe"; }

std::vector<std::wstring> SelectedPaths(IShellItemArray* items) {
    std::vector<std::wstring> out;
    DWORD count = 0;
    if (!items || FAILED(items->GetCount(&count))) return out;
    for (DWORD i = 0; i < count; ++i) {
        ComPtr<IShellItem> item;
        if (FAILED(items->GetItemAt(i, &item))) continue;
        PWSTR path = nullptr;
        if (SUCCEEDED(item->GetDisplayName(SIGDN_FILESYSPATH, &path)) && path) {
            out.emplace_back(path);
            CoTaskMemFree(path);
        }
    }
    return out;
}

bool IsArchive(const std::wstring& path) {
    DWORD attr = GetFileAttributesW(path.c_str());
    if (attr == INVALID_FILE_ATTRIBUTES || (attr & FILE_ATTRIBUTE_DIRECTORY)) return false;
    const wchar_t* ext = PathFindExtensionW(path.c_str());
    if (!ext || !*ext) return false;
    for (const wchar_t* const* e = kArchiveExts; *e; ++e)     // zip판과 같은 목록 (shell.ARCHIVE_EXTS)
        if (_wcsicmp(ext, *e) == 0) return true;
    return false;
}

void AppendQuoted(std::wstring& cmd, const std::wstring& arg) {
    cmd += L" \"";
    // 따옴표 안 끝의 백슬래시는 두 번 (CommandLineToArgvW 규칙). 파일 경로에는 따옴표가 없다.
    size_t slashes = 0;
    for (wchar_t c : arg) {
        slashes = (c == L'\\') ? slashes + 1 : 0;
        cmd += c;
    }
    cmd.append(slashes, L'\\');
    cmd += L'"';
}

HRESULT Launch(const wchar_t* verb, const std::vector<std::wstring>& paths) {
    if (paths.empty()) return S_OK;
    std::wstring exe = ExePath();
    std::wstring cmd = L"\"" + exe + L"\" " + verb;
    for (const auto& p : paths) AppendQuoted(cmd, p);
    STARTUPINFOW si = {sizeof(si)};
    PROCESS_INFORMATION pi = {};
    std::wstring dir = ModuleDir();
    if (!CreateProcessW(exe.c_str(), cmd.data(), nullptr, nullptr, FALSE, 0, nullptr, dir.c_str(), &si, &pi))
        return HRESULT_FROM_WIN32(GetLastError());
    AllowSetForegroundWindow(pi.dwProcessId);     // 집사 창이 탐색기 뒤에 숨지 않게
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return S_OK;
}

// ---------------------------------------------------------------- 명령
struct Verb {
    Str title;
    const wchar_t* arg;   // nullptr = 하위 메뉴(루트)
};

class SubCommands;

class Command : public RuntimeClass<RuntimeClassFlags<ClassicCom>, IExplorerCommand> {
public:
    Command() = default;
    void Init(Verb v, std::vector<Verb> children, bool archives_only, Lang lang) {
        verb_ = v;
        children_ = std::move(children);
        archives_only_ = archives_only;
        lang_ = lang;
    }

    IFACEMETHODIMP GetTitle(IShellItemArray*, LPWSTR* name) override { return DupString(kStrings[lang_][verb_.title], name); }
    IFACEMETHODIMP GetIcon(IShellItemArray*, LPWSTR* icon) override {
        if (!children_.empty()) return DupString((ExePath() + L",0").c_str(), icon);   // 루트에만 집사 아이콘
        *icon = nullptr;
        return E_NOTIMPL;
    }
    IFACEMETHODIMP GetToolTip(IShellItemArray*, LPWSTR* tip) override { *tip = nullptr; return E_NOTIMPL; }
    IFACEMETHODIMP GetCanonicalName(GUID* guid) override { *guid = GUID_NULL; return S_OK; }
    IFACEMETHODIMP GetState(IShellItemArray* items, BOOL, EXPCMDSTATE* state) override {
        *state = ECS_ENABLED;
        if (archives_only_) {
            auto paths = SelectedPaths(items);
            if (paths.empty()) { *state = ECS_HIDDEN; return S_OK; }
            for (const auto& p : paths)
                if (!IsArchive(p)) { *state = ECS_HIDDEN; break; }
        }
        return S_OK;
    }
    IFACEMETHODIMP Invoke(IShellItemArray* items, IBindCtx*) override {
        if (!verb_.arg) return S_OK;
        return Launch(verb_.arg, SelectedPaths(items));
    }
    IFACEMETHODIMP GetFlags(EXPCMDFLAGS* flags) override {
        *flags = children_.empty() ? ECF_DEFAULT : ECF_HASSUBCOMMANDS;
        return S_OK;
    }
    IFACEMETHODIMP EnumSubCommands(IEnumExplorerCommand** out) override;

protected:
    Verb verb_ = {S_OPEN, nullptr};
    std::vector<Verb> children_;
    bool archives_only_ = false;
    Lang lang_ = EN;
};

class SubCommands : public RuntimeClass<RuntimeClassFlags<ClassicCom>, IEnumExplorerCommand> {
public:
    HRESULT RuntimeClassInitialize(const std::vector<Verb>& verbs, Lang lang) {
        for (const auto& v : verbs) {
            ComPtr<Command> c = Make<Command>();
            if (!c) return E_OUTOFMEMORY;
            c->Init(v, std::vector<Verb>{}, false, lang);
            items_.push_back(c);
        }
        return S_OK;
    }
    IFACEMETHODIMP Next(ULONG celt, IExplorerCommand** out, ULONG* fetched) override {
        ULONG n = 0;
        while (n < celt && pos_ < items_.size()) {
            items_[pos_++].CopyTo(&out[n]);
            ++n;
        }
        if (fetched) *fetched = n;
        return n == celt ? S_OK : S_FALSE;
    }
    IFACEMETHODIMP Skip(ULONG celt) override {
        pos_ = (pos_ + celt > items_.size()) ? items_.size() : pos_ + celt;
        return S_OK;
    }
    IFACEMETHODIMP Reset() override { pos_ = 0; return S_OK; }
    IFACEMETHODIMP Clone(IEnumExplorerCommand** out) override { *out = nullptr; return E_NOTIMPL; }

private:
    std::vector<ComPtr<IExplorerCommand>> items_;
    size_t pos_ = 0;
};

IFACEMETHODIMP Command::EnumSubCommands(IEnumExplorerCommand** out) {
    *out = nullptr;
    if (children_.empty()) return E_NOTIMPL;
    ComPtr<SubCommands> e;
    HRESULT hr = MakeAndInitialize<SubCommands>(&e, children_, lang_);
    if (FAILED(hr)) return hr;
    return e.CopyTo(out);
}

// 매니페스트의 Clsid와 같아야 한다
class __declspec(uuid("3c8c2bcc-abfb-4a38-ae50-6bd200653739")) ExtractMenu : public Command {
public:
    ExtractMenu() {
        Init({S_EXTRACT_MENU, nullptr},
                               {{S_EXTRACT_HERE, L"--extract-here"}, {S_EXTRACT_EXACT, L"--extract-exact"},
                                {S_EXTRACT_FOLDER, L"--extract-folder"}, {S_OPEN, L"--open"}, {S_CHECK, L"--check"}},
                               true, CurrentLang());
    }
};

class __declspec(uuid("0a341a65-b88c-467d-a4a5-980c3609e1d6")) CompressMenu : public Command {
public:
    CompressMenu() {
        Init({S_COMPRESS_MENU, nullptr},
                               {{S_QUICK_ZIP, L"--compress-zip"}, {S_COMPRESS_DIALOG, L"--compress-dialog"},
                                {S_SMALLEST, L"--compress-7z"}},
                               false, CurrentLang());
    }
};

CoCreatableClass(ExtractMenu)
CoCreatableClass(CompressMenu)

}  // namespace

STDAPI DllCanUnloadNow() {
    return Module<InProc>::GetModule().GetObjectCount() == 0 ? S_OK : S_FALSE;
}

STDAPI DllGetClassObject(REFCLSID rclsid, REFIID riid, LPVOID* ppv) {
    return Module<InProc>::GetModule().GetClassObject(rclsid, riid, ppv);
}

BOOL APIENTRY DllMain(HMODULE hModule, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        g_module = hModule;
        DisableThreadLibraryCalls(hModule);
    }
    return TRUE;
}
