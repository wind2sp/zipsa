"""Windows 탐색기 오른쪽 클릭 메뉴와 '연결 프로그램' 등록 (HKCU — 관리자 권한 없음).

- 압축 파일:   [집사로 풀기 ▸] 여기에 풀기(똑똑하게) · '<이름>' 폴더에 풀기 · 집사로 열기 · 안심 검사
- 모든 파일·폴더: [집사로 압축 ▸] '<이름>.zip'으로 바로 압축 · 압축하기…(보내기 맞춤·암호) · 7z로 가장 작게
- Windows 11에서는 「더 많은 옵션 표시」(Shift+F10) 안에 보인다.
- Microsoft Store판(패키지)은 이 모듈이 레지스트리를 쓰지 않는다. 메뉴와 연결 프로그램은 패키지 매니페스트가 등록한다(store.py).
- '연결 프로그램'과 설정 › 기본 앱에서 집사를 고를 수 있게 등록한다(기본 앱을 몰래 바꾸지 않는다).
여러 파일을 골라 압축하면 탐색기가 파일마다 집사를 하나씩 켠다 → 먼저 켜진 집사가 받아 한 번에 묶는다(app.py).
"""
from __future__ import annotations

import sys

from . import store
from .common import resource
from .i18n import tr

ARCHIVE_EXTS = (".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".xz", ".txz", ".bz2", ".tbz2", ".zst", ".tzst",
                ".iso", ".cab", ".lzh", ".lha", ".arj", ".001")
PROGID = "Zipsa.Archive"
BASE = r"Software\Classes"
CAPS = r"Software\Zipsa\Capabilities"


def _exe() -> str:
    return sys.executable if getattr(sys, "frozen", False) else f'{sys.executable}" "{_main_script()}'


def _main_script() -> str:
    from pathlib import Path
    return str(Path(__file__).resolve().parents[1] / "zipsa_main.py")


def icon_name(ico_bytes: bytes) -> str:
    """탐색기에 등록할 아이콘 파일 이름. 탐색기는 아이콘을 파일 경로로 기억해, 같은 경로의 그림만 바뀌면 한동안
    예전 그림을 보여 준다. 그림이 바뀔 때 이름도 바뀌게 내용의 해시를 붙인다 (build.py가 이 이름으로 넣는다)."""
    import hashlib
    return f"app-{hashlib.sha256(ico_bytes).hexdigest()[:8]}.ico"


def icon_path() -> str:
    """메뉴·압축 파일에 쓸 아이콘. 이름에 해시가 붙은 파일이 없으면 exe 안의 아이콘."""
    if not getattr(sys, "frozen", False):
        return ""
    try:
        p = resource("assets", icon_name(resource("assets", "app.ico").read_bytes()))
        if p.is_file():
            return str(p)
    except OSError:
        pass
    return f"{sys.executable},0"


def _set(root, path: str, values: dict):
    import winreg
    k = winreg.CreateKeyEx(root, path, 0, winreg.KEY_WRITE)
    try:
        for name, val in values.items():
            if val is None:
                winreg.SetValueEx(k, name, 0, winreg.REG_NONE, b"")
            else:
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
    finally:
        winreg.CloseKey(k)


def _delete_tree(root, path: str):
    import winreg
    try:
        k = winreg.OpenKey(root, path, 0, winreg.KEY_ALL_ACCESS)
    except OSError:
        return
    try:
        while True:
            try:
                sub = winreg.EnumKey(k, 0)
            except OSError:
                break
            _delete_tree(root, path + "\\" + sub)
    finally:
        winreg.CloseKey(k)
    try:
        winreg.DeleteKey(root, path)
    except OSError:
        pass


def _delete_value(root, path: str, name: str):
    import winreg
    try:
        k = winreg.OpenKey(root, path, 0, winreg.KEY_WRITE)
    except OSError:
        return
    try:
        winreg.DeleteValue(k, name)
    except OSError:
        pass
    finally:
        winreg.CloseKey(k)


def _cascade(root, base: str, title: str, icon: str, verbs: list[tuple[str, str, str]]):
    _set(root, base, {"MUIVerb": title, "Icon": icon, "SubCommands": "", "MultiSelectModel": "Player"})
    _delete_tree(root, base + "\\shell")      # 예전 버전의 하위 항목(번호가 바뀐 것)을 남기지 않게
    for key, label, cmd in verbs:
        _set(root, f"{base}\\shell\\{key}", {"MUIVerb": label, "MultiSelectModel": "Player"})
        _set(root, f"{base}\\shell\\{key}\\command", {"": cmd})


def register() -> None:
    if sys.platform != "win32" or store.IS_PACKAGED:     # Store판: 매니페스트가 등록한다
        return
    import winreg
    H = winreg.HKEY_CURRENT_USER
    exe = _exe()
    q = f'"{exe}"'
    icon = icon_path()
    _cascade(H, BASE + r"\*\shell\Zipsa.Compress", tr("shell.compress_menu"), icon, [
        ("1zip", tr("shell.quick_zip"), f'{q} --compress-zip "%1"'),
        ("2dialog", tr("shell.compress_dialog"), f'{q} --compress-dialog "%1"'),
        ("3smallest", tr("shell.smallest"), f'{q} --compress-7z "%1"'),
    ])
    _cascade(H, BASE + r"\Directory\shell\Zipsa.Compress", tr("shell.compress_menu"), icon, [
        ("1zip", tr("shell.quick_zip"), f'{q} --compress-zip "%1"'),
        ("2dialog", tr("shell.compress_dialog"), f'{q} --compress-dialog "%1"'),
        ("3smallest", tr("shell.smallest"), f'{q} --compress-7z "%1"'),
    ])
    _set(H, f"{BASE}\\{PROGID}", {"": tr("shell.progid")})
    _set(H, f"{BASE}\\{PROGID}\\DefaultIcon", {"": icon or "%SystemRoot%\\System32\\zipfldr.dll,0"})
    _set(H, f"{BASE}\\{PROGID}\\shell\\open\\command", {"": f'{q} "%1"'})
    _set(H, rf"{BASE}\Applications\Zipsa.exe", {"FriendlyAppName": tr("app.brand")})
    _set(H, CAPS, {"ApplicationName": tr("app.brand"), "ApplicationDescription": tr("app.tagline")})
    for ext in ARCHIVE_EXTS:
        _cascade(H, rf"{BASE}\SystemFileAssociations\{ext}\shell\Zipsa.Extract", tr("shell.extract_menu"), icon, [
            ("1here", tr("shell.extract_here"), f'{q} --extract-here "%1"'),
            ("2exact", tr("shell.extract_exact"), f'{q} --extract-exact "%1"'),
            ("3folder", tr("shell.extract_folder"), f'{q} --extract-folder "%1"'),
            ("4open", tr("shell.open"), f'{q} "%1"'),
            ("5check", tr("shell.check"), f'{q} --check "%1"'),
        ])
        _set(H, rf"{BASE}\{ext}\OpenWithProgids", {PROGID: None})
        _set(H, rf"{BASE}\Applications\Zipsa.exe\SupportedTypes", {ext: ""})
        _set(H, CAPS + r"\FileAssociations", {ext: PROGID})
    _set(H, r"Software\RegisteredApplications", {"Zipsa": CAPS})
    sync_install_record()
    _notify()


UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Zipsa"


def sync_install_record() -> bool:
    """설치판이면 '설치된 앱' 목록의 버전(DisplayVersion)을 지금 실행 중인 버전에 맞춘다.
    (0.1.0에서 앱 안 업데이트로 0.1.1을 깔았을 때 목록에 0.1.0이 남은 일이 있어, 앱이 시작할 때 한 번 더 맞춘다.)
    고쳤으면 True."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False) or store.IS_PACKAGED:
        return False
    import os
    import winreg
    from . import __version__
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY, 0,
                            winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as k:
            loc = winreg.QueryValueEx(k, "InstallLocation")[0]
            here = os.path.dirname(sys.executable)
            if os.path.normcase(os.path.abspath(loc)) != os.path.normcase(os.path.abspath(here)):
                return False                          # 포터블판이나 다른 폴더의 집사
            try:
                cur = winreg.QueryValueEx(k, "DisplayVersion")[0]
            except OSError:
                cur = ""
            if cur == __version__:
                return False
            winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, __version__)
            return True
    except OSError:
        return False


def sync_icon() -> bool:
    """이 폴더의 집사가 등록해 둔 메뉴가 예전 아이콘 파일을 가리키면 다시 등록한다 (zip판 업데이트 뒤). 고쳤으면 True."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False) or store.IS_PACKAGED:
        return False
    import os
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, BASE + r"\*\shell\Zipsa.Compress") as k:
            cur = str(winreg.QueryValueEx(k, "Icon")[0])
    except OSError:
        return False
    here = os.path.normcase(os.path.dirname(os.path.abspath(sys.executable))) + os.sep
    if not os.path.normcase(cur).startswith(here) or os.path.normcase(cur) == os.path.normcase(icon_path()):
        return False                                  # 다른 폴더의 집사가 등록했거나 이미 맞음
    register()
    return True


def unregister() -> None:
    if sys.platform != "win32" or store.IS_PACKAGED:
        return
    import winreg
    H = winreg.HKEY_CURRENT_USER
    _delete_tree(H, BASE + r"\*\shell\Zipsa.Compress")
    _delete_tree(H, BASE + r"\Directory\shell\Zipsa.Compress")
    for ext in ARCHIVE_EXTS:
        _delete_tree(H, rf"{BASE}\SystemFileAssociations\{ext}\shell\Zipsa.Extract")
        _delete_value(H, rf"{BASE}\{ext}\OpenWithProgids", PROGID)
    _delete_tree(H, f"{BASE}\\{PROGID}")
    _delete_tree(H, rf"{BASE}\Applications\Zipsa.exe")
    _delete_tree(H, r"Software\Zipsa")
    _delete_value(H, r"Software\RegisteredApplications", "Zipsa")
    _notify()


def is_registered() -> bool:
    if sys.platform != "win32" or store.IS_PACKAGED:
        return False
    import winreg
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, BASE + r"\*\shell\Zipsa.Compress"))
        return True
    except OSError:
        return False


def open_default_apps():
    import os
    aumid = store.aumid() if store.IS_PACKAGED else ""
    uri = f"ms-settings:defaultapps?registeredAUMID={aumid}" if aumid else "ms-settings:defaultapps?registeredAppUser=Zipsa"
    try:
        os.startfile(uri)   # noqa: S606
    except OSError:
        pass


def _notify():
    try:
        import ctypes
        notify = ctypes.windll.shell32.SHChangeNotify
        if getattr(sys, "frozen", False):            # exe 자체의 아이콘도 다시 읽게: SHCNE_UPDATEITEM, SHCNF_PATHW
            notify(0x00002000, 0x0005, ctypes.c_wchar_p(sys.executable), None)
        notify(0x08000000, 0, None, None)            # SHCNE_ASSOCCHANGED
    except Exception:
        pass
