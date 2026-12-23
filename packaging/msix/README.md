# Microsoft Store용 MSIX

zip·설치판과 같은 `dist\Zipsa\` 앱 폴더를 MSIX 패키지 하나로 묶습니다. zip·설치판 빌드는 바뀌지 않습니다.
Hushpad(`wind2sp/hushpad`의 `packaging/msix/`)에서 Store에 올린 방식을 그대로 옮겼고, 압축 프로그램이라
파일 연결과 Windows 11 오른쪽 클릭 메뉴를 더했습니다.

## 만들기

```powershell
python build.py                       # dist\Zipsa\ 와 zip (자체 점검 포함)
python packaging\msix\make_msix.py    # dist\Zipsa-<버전>.msix
```

- 필요: Windows 10/11 SDK의 `makeappx.exe`·`makepri.exe` (`C:\Program Files (x86)\Windows Kits\10\bin\<버전>\x64`),
  Visual Studio 2022 Build Tools의 **C++ 데스크톱 개발**(`vcvars64.bat`, 메뉴 DLL 빌드용). 없으면 설치 방법을 알려 주고 멈춥니다.
- 패키지 버전은 `zipsa_app.__version__` 뒤에 `.0`을 붙입니다(0.1.5 → 0.1.5.0). Store는 네 번째 자리가 0이어야 합니다.
- 중간 결과는 `build\msix\`(`layout\` = 패키지에 들어가는 그대로, `pri\` = 아이콘·언어별 이름, `shellext\` = 메뉴 DLL 빌드)에 남습니다.
- 서명하지 않습니다. Store에 올리면 Microsoft가 서명합니다.

### 들어가는 것

| 위치 | 내용 |
|---|---|
| `AppxManifest.xml` | `AppxManifest.template.xml`에 이름·게시자·버전·확장자 목록·CLSID를 채운 것 |
| `Zipsa\` | `dist\Zipsa\` 그대로 (LICENSE·NOTICE·THIRD_PARTY_NOTICES.md·licenses 포함) |
| `Zipsa\ZipsaShell.dll` | Windows 11 오른쪽 클릭 메뉴 (`shellext\zipsa_shell.cpp`, x64, CRT 정적 링크라 VC++ 재배포 패키지가 필요 없음) |
| `Assets\` | `assets/make_icon.py`의 아이콘으로 만든 타일·로고 (배율 100/125/150/200/400, 작업 표시줄용 16/24/32/48/256). 40px 이하는 픽셀을 맞춘 작은 그림 |
| `resources.pri` | 아이콘 배율 선택과 언어별 표시 이름·설명·파일 종류 이름 (ko-KR 기본, en-US, ja-JP, zh-CN) |

### 매니페스트 요점

- 최소 Windows 10 2004(10.0.19041), x64. 권한은 `runFullTrust` 하나뿐 (일반 데스크톱 앱으로 실행).
- 앱은 `Zipsa` 하나. 시작 작업·숨은 앱 항목은 없습니다(Hushpad에서 숨은 앱 항목 때문에 거절된 일이 있음).
- **파일 연결** (`windows.fileTypeAssociation`, 이름 `zipsa.archive`): `shell.ARCHIVE_EXTS`와 같은 확장자 18개.
  '연결 프로그램'과 설정 › 기본 앱에 집사가 보이게만 하고 기본 앱을 바꾸지 않습니다.
- **오른쪽 클릭 메뉴** (`desktop4:FileExplorerContextMenus` + `com:SurrogateServer`): 모든 파일(`*`)과 폴더(`Directory`)에
  두 COM 클래스를 등록합니다. Windows 11에서는 「더 많은 옵션 표시」 없이 첫 메뉴에 보이고, Windows 10에서는 기존 메뉴에 보입니다.
  - `집사로 풀기 ▸` (CLSID `3c8c2bcc-…`): 고른 것이 모두 압축 파일일 때만 보임. 여기에 풀기 · 그 자리에 그대로 · 이름 폴더에 · 열기 · 안심 검사
  - `집사로 압축 ▸` (CLSID `0a341a65-…`): ZIP으로 바로 · 압축하기… · 7Z로 가장 작게
  - 누르면 같은 폴더의 `Zipsa.exe`를 zip판 메뉴와 같은 인수(`--extract-here` 등)로, 고른 파일 전부를 넘겨 한 번 실행합니다.
  - 문구는 `zipsa_app/locales/*.json`의 `shell.*`를 빌드 때 DLL에 넣습니다. 언어는 앱 설정(`settings.json`의 `lang`), 없으면 Windows 표시 언어.
  - CLSID는 매니페스트 틀·`make_msix.py`·`zipsa_shell.cpp` 세 곳이 같아야 합니다(`make_msix.py`가 검사).
- 앱은 패키지로 실행 중인지 스스로 알아내고(`zipsa_app/store.py`, `GetCurrentPackageFullName`), 그때는
  - GitHub 자동 업데이트를 하지 않고 메뉴의 '업데이트 확인'·'업데이트 자동 확인'을 숨깁니다(Store가 업데이트).
  - HKCU 레지스트리에 오른쪽 클릭 메뉴·연결 프로그램을 쓰지 않고 메뉴의 '탐색기 오른쪽 클릭 메뉴 켜기/끄기'를 숨깁니다.
  - '기본 압축 프로그램으로 정하기'는 패키지 앱 ID(`<패키지 패밀리>!Zipsa`)로 설정 › 기본 앱을 엽니다.
  - 앱 ID(AppUserModelID)를 직접 정하지 않습니다(시작 메뉴·작업 표시줄 고정과 묶이게).
  - `--selftest`의 `store detection`·`store mode`가 이것을 검사합니다.

## Partner Center에서 받아 넣을 값

`Partner Center › 앱 및 게임 › Zipsa › 제품 관리 › 제품 ID`에 나오는 세 값을 `store_identity.json`에 넣습니다
(또는 `--name`·`--publisher`·`--publisher-display-name`으로 넘김). Hushpad와 같은 개인 계정이라 `Publisher`·`PublisherDisplayName`은 Hushpad와 같을 것입니다.

| store_identity.json | Partner Center 표시 | Hushpad 값 (참고) |
|---|---|---|
| `Name` | Package/Identity/Name | `NinerowPartners.Hushpad` → 집사는 `NinerowPartners.Zipsa`처럼 나올 것 |
| `Publisher` | Package/Identity/Publisher | `CN=3C4CEC5B-227B-4F8F-82D6-8C2BFB2A04AF` |
| `PublisherDisplayName` | Package/Properties/PublisherDisplayName | `Ninerow Partners` |
| `DisplayName` (언어별) | 예약한 앱 이름 | 한국어 `집사 Zipsa`, 나머지 `Zipsa`. **두 이름을 모두 예약**해야 합니다 |

값이 `TODO-from-Partner-Center`이면 만들 수는 있지만 Store에 올리면 거절됩니다(만들 때 경고가 나옵니다).
`DisplayName`에 예약하지 않은 이름이 있으면 패키지 검사에서 "표시 이름이 예약한 이름과 다르다"는 오류가 납니다.
그때는 Partner Center › 제품 관리 › 앱 이름 관리에서 그 이름을 더 예약하거나, `store_identity.json`의 `DisplayName`을 예약한 이름으로 바꿔 다시 만듭니다.

## 이 PC에서 설치해 보기

패키지 모드 동작(메뉴 DLL, 파일 연결, 레지스트리 안 건드림)은 설치해야만 확인할 수 있습니다. 시스템을 바꾸는 일이니 끝나면 되돌리세요.

### 방법 1: 개발자 모드에서 폴더째 등록 (서명 필요 없음) — 2026-12-23 이 방법으로 확인

1. `설정 › 시스템 › 개발자용 › 개발자 모드` 켜기
2. `python packaging\msix\make_msix.py` 실행 뒤
   ```powershell
   Add-AppxPackage -Register build\msix\layout\AppxManifest.xml
   ```
3. 패키지 안에서 자체 점검 (결과는 `%LOCALAPPDATA%\Zipsa\selftest.log`, `packaged=True …!Zipsa` 줄이 있어야 함):
   ```powershell
   Invoke-CommandInDesktopPackage -PackageFamilyName (Get-AppxPackage *Zipsa*).PackageFamilyName -AppId Zipsa `
     -Command "$PWD\build\msix\layout\Zipsa\Zipsa.exe" -Args "--selftest"
   ```
4. 되돌리기: `Get-AppxPackage *TODO-from-Partner-Center.Zipsa* | Remove-AppxPackage` (이름을 바꿨다면 그 이름), 개발자 모드 끄기

### 방법 2: 시험용 인증서로 서명한 .msix 설치

Hushpad `packaging/msix/README.md`의 방법 2와 같습니다(이름만 `Zipsa`). 인증서 주체와 매니페스트의 Publisher가 정확히 같아야 합니다.

### 설치 뒤 확인할 것

- [x] 시작 메뉴에 "집사 Zipsa"가 한 개 보이고 아이콘이 깨지지 않는다
- [x] 패키지 안 `--selftest` 통과, `packaged=True`
- [x] 메뉴에 '업데이트 확인'·'업데이트 자동 확인'·'탐색기 오른쪽 클릭 메뉴 켜기'가 없다 (Store 모드로 메뉴를 만들어 확인)
- [x] 탐색기에서 `.zip`의 종류가 "압축 파일 (집사)"로 보인다 (파일 연결 등록)
- [x] 메뉴 DLL을 직접 불러 시험: 압축 파일만 골랐을 때 '집사로 풀기'가 보이고, 섞어 고르면 숨고, 'ZIP으로 바로 압축'을 누르면 zip이 만들어진다
- [ ] Windows 11 탐색기에서 오른쪽 클릭하면 첫 메뉴에 '집사로 풀기'·'집사로 압축'이 보인다 (사람이 직접 눌러 확인)
- [x] 패키지 앱을 켜고 써도 `HKCU\Software\Classes\*\shell\Zipsa.Compress`가 생기지 않는다

## Windows 앱 인증 키트(WACK)

Store가 올린 패키지를 자동으로 검사하지만, 미리 보려면 SDK의 `appcert.exe`로 검사할 수 있습니다.
데스크톱 앱 검사는 패키지를 실제로 설치하고 관리자 권한이 필요하므로, 시험용 PC나 가상 머신에서 하세요.

```powershell
& "C:\Program Files (x86)\Windows Kits\10\App Certification Kit\appcert.exe" test `
  -appxpackagepath dist\Zipsa-0.1.5.msix -reportoutputpath $env:TEMP\zipsa-wack.xml
```

## Store 등록 문구·스크린샷

`store_listing\` 폴더와 `docs/MS_STORE_SUBMISSION.md`를 보세요.
