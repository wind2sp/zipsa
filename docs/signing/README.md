# 코드 서명 (SignPath Foundation, 무료)

Windows SmartScreen 경고를 줄이기 위해 SignPath Foundation의 무료 오픈소스 코드 서명을 신청한다.
서명은 GitHub Actions가 만든 파일에만 할 수 있어서, 빌드는 `.github/workflows/build.yml`이 맡는다.

## 이미 준비한 것

- `.github/workflows/build.yml` — GitHub 호스팅 러너에서 테스트 → 빌드(selftest) → Zipsa.exe 서명 → zip 다시 만들기 →
  설치 프로그램 → 설치 프로그램 서명 → version.json → 태그면 릴리스(파일 먼저, version.json 마지막).
  SignPath 변수가 없으면 서명 단계만 건너뛴다(지금 상태).
- `CODE_SIGNING_POLICY.md` — SignPath가 요구하는 서명 정책(문구·역할·개인정보). README와 홈페이지 바닥글에서 링크.
- `docs/signing/app-exe.xml`, `installer.xml` — SignPath에 넣을 artifact configuration.
- 우리가 만든 파일(Zipsa.exe, 설치 프로그램)만 서명하고 Python·Qt DLL은 서명하지 않는다(조건: "자기 바이너리만").
- exe·설치 프로그램 모두 제품 이름 `Zipsa`, 제품 버전 = `zipsa_app.__version__`.

## 진행 상황

- 2026-12-13 signpath.org/apply 신청서 제출 ("Form submitted" 확인).
- 2026-12-13 **보류(거절) 답장.** 이유: 아직 외부 신호가 부족함(별·포크·기여자, 외부 글·Reddit·YouTube 같은 독립된 언급, 꾸준한 활동).
  품질 문제는 아니고, 알려진 뒤에 다시 신청하면 다시 검토해 준다고 함. 바로 쓰려면 유료 구독(docs.signpath.io/change-subscription).
  → 다시 신청할 때는 블로그 글(고요노트 No.21·뚜비's 개발) 주소, 다운로드 수, 별 수를 신청서에 함께 적는다.
- 2026-12-13 대표님 결정: 유료 인증서는 쓰지 않고, 알려진 뒤 Foundation에 다시 신청한다. 그때까지는 서명 없이 배포한다.

## 대표님이 하실 일

1. **GitHub 2단계 인증(MFA)** 이 켜져 있는지 확인 — SignPath 조건. (github.com → Settings → Password and authentication)
2. **신청서 제출** — https://signpath.org/apply . 아래 "신청서 답변 초안"을 붙여 넣으면 된다.
3. 승인 메일이 오면 SignPath에 로그인해서(2단계 인증 켜기):
   - Trusted build system에 **GitHub.com** 추가, 프로젝트 `zipsa`에 연결, **SignPath GitHub App** 을 wind2sp/zipsa에 설치
   - Artifact configuration 두 개: slug `app-exe` ← `app-exe.xml`, slug `installer` ← `installer.xml`
   - Signing policy(예: `release-signing`)에 승인자 wind2sp, 제출 권한이 있는 API 토큰 만들기
4. GitHub 저장소 Settings → Secrets and variables → Actions:
   - Variables: `SIGNPATH_ORGANIZATION_ID`, `SIGNPATH_PROJECT_SLUG`=`zipsa`, `SIGNPATH_POLICY_SLUG`=`release-signing`
   - Secret: `SIGNPATH_API_TOKEN`
   (토큰은 대표님이 직접 넣는다. 채팅에 붙여 넣지 않는다.)

그 뒤로는 `zipsa_app/__init__.py` 버전을 올리고 `docs/release-notes/<버전>.json`·`.md`를 쓴 다음
`v<버전>` 태그를 푸시하면, 빌드 중에 SignPath 승인 요청이 오고 대표님이 승인하면 서명된 릴리스가 나간다.

## 알아 둘 점

- **서명 켜기 전에 할 일:** RAR 도우미 `_internal/bin/zipsa-rar.exe`(Go로 빌드)도 우리 파일이라 서명 대상이다.
  Go exe에 버전 정보(제품 이름 Zipsa)를 넣고 `app-exe` 설정과 워크플로의 1단계 업로드에 함께 넣는다.
  (서명하지 않으면 Windows 11 '스마트 앱 컨트롤'이 켜진 PC에서 RAR 열기가 막힐 수 있다)

- SignPath는 "아무도 모르는 소스는 서명하지 않는다"는 평판 조건이 있다. 갓 공개한 저장소라 보류되면
  내려받기·별이 조금 쌓인 뒤 다시 신청한다(홈페이지 공개, 나인로우 홈 노출이 도움이 된다).
- 설치 프로그램 안의 제거 프로그램(Uninstall Zipsa.exe)은 설치 중에 만들어져 서명되지 않는다. 경고와는 관계없다.
- 서명해도 SmartScreen 평판은 내려받기가 쌓이며 생긴다. 처음 얼마 동안은 경고가 남을 수 있다.

---

## 신청서 답변 초안 (영어)

**Project name:** Zipsa

**Repository:** https://github.com/wind2sp/zipsa

**Homepage / download page:** https://github.com/wind2sp/zipsa (README) · https://github.com/wind2sp/zipsa/releases/latest
(project website https://gdra.mycafe24.com/zipsa/ — use only after it is published)

**License:** GPL-3.0-or-later (OSI approved). All components are open source; no proprietary or commercially dual-licensed parts.
Bundled third-party libraries (Python, PySide6/Qt LGPL, py7zr, pyzipper, etc.) are listed in THIRD_PARTY_NOTICES.md and are not signed by us.

**Description:**
Zipsa is a free, ad-free archiver for Windows. It creates ZIP, 7z and TAR archives (AES-256 passwords, Zstandard),
opens RAR, ISO, CAB and other formats through Windows' built-in libarchive, repairs garbled Korean/Japanese/Chinese
file names, and checks archives for risky content (double extensions, path traversal, zip bombs, macros) before extracting.
It adds an Explorer right-click menu for the current user and removes it on uninstall.

**What will be signed:** Zipsa.exe (PyInstaller onedir launcher) and the NSIS installer Zipsa-win64-setup.exe,
built by GitHub Actions on GitHub-hosted runners (.github/workflows/build.yml).

**Release process:** a version tag triggers the workflow; tests and a self-test of the built program run before signing;
every signing request is approved manually by the maintainer.

**Team:** wind2sp (author, reviewer and approver). Organization: NINEROW partners Co., Ltd. Contact: wind2sp@9rowpar.com.
Multi-factor authentication is enabled for GitHub and will be for SignPath.

**Code signing policy:** https://github.com/wind2sp/zipsa/blob/main/CODE_SIGNING_POLICY.md

**Privacy:** no telemetry. The only automatic connection is an update check that downloads version.json from GitHub
Releases; it can be turned off in the settings menu. Privacy policy: https://github.com/wind2sp/zipsa/blob/main/PRIVACY.md

**System changes:** per-user (HKCU) right-click menu and file associations, registered at install and removed by the uninstaller.
No administrator rights are needed.

**Current release:** v0.1.4 (unsigned) — https://github.com/wind2sp/zipsa/releases/tag/v0.1.4
