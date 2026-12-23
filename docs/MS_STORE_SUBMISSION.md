# 집사(Zipsa) Microsoft Store 등록 기록

집사 0.1.5를 Microsoft Store에 처음 올리는 과정과 칸마다 넣을 값입니다. Hushpad(`wind2sp/hushpad`의 `docs/MS_STORE_SUBMISSION.md`,
Store ID `9P73RW8W1FQV`)를 Store에 올린 순서를 그대로 따르고, 집사에서 달라지는 곳만 따로 적었습니다.
스크린샷 위치(`store-submission/`)는 Hushpad 기록의 화면을 보면 됩니다. 칸 이름과 배치는 같습니다.

| 항목 | 내용 |
|---|---|
| Store 주소 | https://apps.microsoft.com/detail/9P418RVGR1B1 (공개 뒤 열림) |
| Store ID | `9P418RVGR1B1` (패키지 패밀리 이름 `NinerowPartners.Zipsa_za4jarpcz3e08`) |
| 계정 종류 | **개인(Individual)** 개발자 계정 — Hushpad와 같은 계정 (게시자 표시 이름 `Ninerow Partners`) |
| 진행 | 2026-12-23 포장·문구·이미지 준비, 이 PC에서 설치 확인, `Zipsa`·`집사 Zipsa` 이름 예약, 같은 날 제출 1(0.1.5) **인증을 위해 제출** → 심사 중 |
| 관련 파일 | `packaging/msix/`(포장), `packaging/msix/store_listing/`(설명·스크린샷·이미지), `zipsa_app/store.py`(Store 모드) |

---

## 0. 왜 Store에 올리나

GitHub와 홈페이지에서 받는 `Zipsa-win64-setup.exe`·zip에는 코드 서명이 없어 처음 실행할 때 「Windows의 PC 보호」 경고가 뜹니다.
SignPath Foundation 무료 서명은 "아직 알려진 프로젝트가 아니다"는 이유로 보류됐습니다(`docs/signing/`).
Store에서 설치하면 Microsoft가 서명해서 경고가 뜨지 않고, 업데이트도 Store가 합니다. 패키지 앱이라 **Windows 11 첫 오른쪽 클릭 메뉴**에도 집사가 바로 보입니다.

## 1. 개발자 계정

새로 만들지 않습니다. Hushpad를 올린 개인 계정으로 https://partner.microsoft.com/dashboard 에 로그인합니다.

## 2. 앱 이름 예약 — 대표님

**앱 및 게임 › ＋ 신상품 › MSIX 또는 PWA 앱**에서 이름 두 개를 예약합니다.

1. `Zipsa` 입력 › **제품 이름 예약**
2. 예약한 앱의 **제품 관리 › 앱 이름 관리**(Manage app names)에서 `집사 Zipsa`도 예약
   - 패키지의 시작 메뉴 이름이 한국어 `집사 Zipsa`, 나머지 언어 `Zipsa`라서 두 이름이 모두 예약돼 있어야 패키지가 통과합니다.
   - `Zipsa`가 이미 다른 사람 것이면 `Zipsa Archiver`처럼 바꿔 예약하고 알려 주세요. `store_identity.json`의 `DisplayName`을 그 이름으로 바꿔 다시 만듭니다.

## 3. 제품 ID 값을 패키지에 넣기

예약한 앱의 **제품 관리 › 제품 ID**에 나오는 세 값을 `packaging/msix/store_identity.json`에 넣습니다(공개 정보라 저장소에 그대로 둠).

| Partner Center 항목 | 값 | 넣은 곳 |
|---|---|---|
| Package/Identity/Name | `NinerowPartners.Zipsa` | `store_identity.json`의 `Name` |
| Package/Identity/Publisher | `CN=3C4CEC5B-227B-4F8F-82D6-8C2BFB2A04AF` | 같은 파일의 `Publisher` |
| Package/Properties/PublisherDisplayName | `Ninerow Partners` | 같은 파일의 `PublisherDisplayName` |

값을 넣은 뒤 패키지를 다시 만듭니다.

```powershell
python build.py
```

```powershell
python packaging\msix\make_msix.py
```

결과: `dist\Zipsa-0.1.5.msix` (약 40 MB, 패키지 버전 `0.1.5.0`, x64, 서명 없음).

## 4. 제출 항목 채우기

예약한 앱 화면의 **제출 시작**을 누르면 여섯 항목이 나옵니다.

### 4-1. 가격 책정 및 사용 가능성

| 칸 | 값 |
|---|---|
| 시장 | Default 그룹 그대로 (전체) |
| 기준 가격 › 통화 | `USD - 미국` 그대로 |
| **소매 가격** | **무료(Free)** |
| 무료 평가판, 판매 가격, 조직 라이선스 | 손대지 않음 |
| 가시성 | 공개 |

### 4-2. 속성

| 칸 | 값 |
|---|---|
| 카테고리 | **유틸리티 및 도구** (Utilities & tools), 하위 범주가 나오면 파일 관리자 |
| 개인정보에 접근·수집·전송하나요? | 처음에는 **아니요**로 답함. Store판은 인터넷에 연결하지 않고(자동 업데이트 꺼짐), 사용자가 고른 파일만 이 PC 안에서 다룸 |
| 개인정보 처리방침 URL | `https://gdra.mycafe24.com/zipsa/privacy.html` — **필수**. 패키지를 올리면 runFullTrust 때문에 답이 "예"로 바뀌고 이 칸이 필수가 됨. 비어 있으면 개요에서 속성이 "미완료"로 돌아감(2026-12-23 겪음) |
| 웹 사이트 | `https://gdra.mycafe24.com/zipsa/` (처리방침 주소가 들어가 있으면 바꿈 — Hushpad 때 겪음) |
| 지원 연락처 정보 | `https://github.com/wind2sp/zipsa/issues` |
| 전화 번호, 주소 | 비워 둠 (Store에 공개됨) |
| 디스플레이 모드 (PC, HoloLens) | 둘 다 체크하지 않음 |

| 제품 선언 | 설정 | 이유 |
|---|---|---|
| Store 상거래 없이 구매 가능 | 끔 | 무료 앱 |
| 접근성 지침 테스트 완료 | 끔 | 공식 테스트를 하지 않음 |
| 다른 드라이브·이동식 미디어에 설치 | 켬(기본) | 문제없음 |
| OneDrive 자동 백업에 앱 데이터 포함 | 켬(기본) 그대로 | 저장하는 것은 화면 설정뿐(암호는 저장하지 않음). Hushpad는 암호 열쇠 때문에 껐지만 집사는 해당 없음 |
| Windows 녹화·방송 기능 허용 | 끔 | 게임용 기능 |
| 펜·잉크 입력 지원 | 끔 | 해당 없음 |
| 생성형 AI 기능 포함 | 끔 | 앱 안에 AI 기능이 없음 |

**시스템 요구 사항**은 모두 비워 둡니다(Hushpad와 같은 이유: 체크한 장치가 없는 PC에는 경고가 뜸).

### 4-3. 연령별 등급 (IARC 설문)

| 질문 | 답 |
|---|---|
| 설문 방식 | IARC 설문지를 작성할 준비가 되었습니다 |
| 앱 유형 | **다른 모든 앱 유형** |
| 심의 기관 등급 사용 또는 실물 매체 배포 | 아니요 |
| 이어지는 질문 (폭력·성적 내용·도박, 사용자 간 대화·공유, 위치 공유, 디지털 구매, 인터넷 자유 접근, 개인정보 공유) | 모두 **아니요** |

예상 결과: 전체 이용가(3+).

### 4-4. 패키지

`dist\Zipsa-0.1.5.msix`를 끌어다 놓습니다.

| 확인할 것 | 처리 |
|---|---|
| 노란 경고 "runFullTrust는 승인이 필요" | 일반 PC 프로그램은 모두 받는 경고. 4-6의 사유 칸에 이유를 적음 |
| 기기 종류 | **Windows 10/11 Desktop만** 체크. Mobile·Xbox·Team·Mixed Reality는 끔 (패키지가 통과해야 고를 수 있음) |

Hushpad 때 난 오류(숨은 앱 `AppListEntry="none"` → 헤드리스 앱 허가 필요)는 집사 매니페스트에 그런 항목이 없어 나지 않습니다.
날 수 있는 오류와 처리:

| 오류 | 처리 |
|---|---|
| 표시 이름이 예약한 이름과 다름 | 2의 두 이름을 모두 예약했는지 확인. 아니면 `store_identity.json`의 `DisplayName`을 예약한 이름으로 바꿔 다시 만듦 |
| 패키지 ID(Name·Publisher)가 다름 | 3의 값을 `store_identity.json`에 정확히 넣었는지 확인 |
| `com:SurrogateServer`·`desktop4` 확장 관련 경고 | 오른쪽 클릭 메뉴용. 4-6 사유와 인증 참고 사항에 적어 둠. 막히면 매니페스트에서 두 확장을 빼고 다시 만들어 제출하고(메뉴 없이 파일 연결만), 메뉴는 다음 업데이트로 |

실패한 줄은 **Delete**로 지운 뒤 새 파일을 올립니다.

### 4-5. Store 목록 (언어별)

패키지가 한국어·영어·일본어·중국어를 지원해서 네 언어가 자동으로 들어옵니다. 언어마다 같은 칸을 채웁니다.

**글 (언어마다 다름)**: `packaging/msix/store_listing/listing_{ko,en,ja,zh}.md`에서 같은 이름의 부분을 복사합니다.

| Store 칸 | 필수 | 넣는 것 |
|---|---|---|
| 제품 이름 | ✅ | 한국어 `집사 Zipsa`, 나머지 `Zipsa` (예약한 이름 중에서 고름) |
| 설명 | ✅ | "설명" 부분 |
| 이번 버전의 새로운 기능 | | **첫 제출은 비워 둠**(화면 안내가 첫 제출이면 비우라고 함). 다음 버전부터 "이번 버전의 새로운 기능" |
| 제품 기능 | | 8줄, 칸마다 한 줄 |
| 스크린샷 | ✅ | `screenshots/{ko,en,ja,zh}/` 4장, 파일 이름 번호 순서 |
| 스크린샷 설명 | | "스크린샷 설명" 표 |
| 간단한 설명 | | "간단한 설명" |
| 검색어 | | 7개. 입력한 글자가 AI 추천 목록과 겹치면 Enter가 먹지 않음 → 끝에 공백을 붙여 입력하고 Enter |
| 저작권 및 상표 정보, 추가 사용 조건 | | 같은 이름 부분 |
| 개발자(Developed by) | | 비워 둠 (게시자 이름이 표시됨) |
| 간단한 제목, 음성 제목, 정렬 제목 | | 비워 둠 (Xbox용) |

Store 목록 언어는 패키지를 올린 뒤에야 나옵니다. 4-4를 먼저 합니다.
스크린샷은 한 장씩 올라가며 개수가 늘 때까지 몇 초 걸립니다. 기다리지 않고 다시 올리면 같은 그림이 두 번 들어가니, 다 올린 뒤 순서와 개수를 확인합니다.

**이미지 (네 언어 공통, 같은 파일을 네 번)**: `packaging/msix/store_listing/art/`

| Store 칸 | 파일 |
|---|---|
| 2:3 포스터 아트 (화면에는 9:16으로 표기) | `poster_2x3_1440x2160.png` |
| 1:1 박스 아트 | `box_1x1_2160x2160.png` |
| 1:1 앱 타일 아이콘 (300/150/71) | 비워 둠 (패키지 아이콘이 쓰임) |
| 16:9 수퍼히어로 아트 | `superhero_16x9_3840x2160.png` (글자 없음. 트레일러가 없으니 선택) |
| 트레일러 | 없음 |
| Xbox 이미지 세 칸 | 비워 둠 |

### 4-6. 제출 옵션

| 칸 | 값 |
|---|---|
| 게시 시점 | 인증을 통과하는 즉시 게시 (기본값) |
| 제한된 기능이 필요한 이유 (runFullTrust) | 아래 영어 문장 |
| 인증 참고 사항 (Notes for certification) | 아래 영어 문장 (Hushpad 때는 비웠지만, 집사는 탐색기 메뉴와 위험 경고 창이 있어 미리 적음). 이 칸은 제출 옵션 화면에 없고, 왼쪽 메뉴 **Supplemental info › Additional Testing Information**의 Description에 넣고 **Save description** |

runFullTrust 사유:

```
Zipsa is a Win32 desktop archiver (Python/Qt) packaged with MSIX. It needs runFullTrust to run as a regular desktop process: it reads and writes archives and extracted files anywhere the user chooses (including folders next to the archive), launches a bundled helper process to read RAR archives, and provides File Explorer context-menu commands (Extract with Zipsa / Compress with Zipsa) through a packaged COM surrogate (IExplorerCommand). The Store version makes no network connections.
```

인증 참고 사항:

```
No account or sign-in. Open the app and drop any .zip, .7z or .rar file on the window, or right-click a file in File Explorer and choose "Compress with Zipsa" or, on an archive, "Extract with Zipsa". When an archive contains files such as "invoice.pdf.exe", the app shows a safety warning before extracting; this is expected. The app does not change default apps; "Make Zipsa the default archiver" in its menu opens Windows Settings > Default apps. The Store version makes no network connections; the GitHub update check of the website build is disabled.
```

## 5. 제출 — 대표님 확인 뒤

여섯 항목이 모두 "완료"가 되면 **인증을 위해 제출**을 누릅니다. 심사 결과는 메일로 옵니다(Hushpad는 이틀).
공개되면 제품 ID 화면의 Store ID·URL을 이 문서 맨 위 표에 적습니다.

집사 제출 1은 2026-12-23에 제출했습니다(제출 ID `1152921505702807773`). 제출 직후 뜨는 만족도 설문은 닫아도 됩니다.
개요 화면의 **인증 취소**(Cancel certification)는 누르지 않습니다.

## 6. 공개 뒤 GitHub·홈페이지에 알리기 (할 일)

| 위치 | 바꿀 것 |
|---|---|
| `README.md` | 맨 위에 Microsoft 공식 "Get it from Microsoft" 배지, 받기 표 맨 위에 **Windows (권장): Microsoft Store** |
| 홈페이지 다운로드 화면 (4개 언어) | 주 버튼을 **Microsoft Store에서 받기**로, 설치 프로그램·zip은 보조. FAQ의 「Windows의 PC 보호」·「Windows 11 오른쪽 클릭 메뉴」 답에 Store판 안내 추가 |
| `website/privacy.html`·`PRIVACY.md` | "Store판은 인터넷에 연결하지 않음, 설정은 패키지 폴더에 저장되어 앱을 지우면 함께 지워짐" 한 줄 |
| GitHub 릴리스 안내 | 맨 위에 "Windows는 Microsoft Store 권장" 한국어·영어 문장과 링크 |

## 7. 다음 버전을 올릴 때

1. `zipsa_app/__init__.py`의 `__version__`을 올립니다. Store 패키지 버전은 여기에 `.0`이 붙습니다. Store는 이전보다 높은 버전만 받습니다.
2. `python build.py` 다음 `python packaging\msix\make_msix.py`로 새 `.msix`를 만듭니다.
3. Partner Center에서 집사 › **업데이트**(새 제출)를 만들고 **패키지**에서 이전 파일을 지운 뒤 새 파일을 올립니다. 필요하면 "이번 버전의 새로운 기능"을 고칩니다.
4. **인증을 위해 제출**. 설치한 사용자에게는 Store가 자동으로 업데이트합니다.
5. Hushpad처럼 GitHub Actions 자동 제출(`store-submit`)을 붙이려면 Hushpad `packaging/msix/README.md`의 "자동 제출" 장을 따라 Entra 앱을 하나 더 만듭니다(선택).

## 참고: Store판과 설치판·zip판의 차이

| | Store판 | 설치판·zip판 |
|---|---|---|
| 업데이트 | Microsoft Store | 앱 안 자동 업데이트(GitHub) |
| 인터넷 연결 | 없음 | 업데이트 확인 때만 GitHub |
| 오른쪽 클릭 메뉴 | 패키지가 등록. Windows 11 첫 메뉴에 바로 보임 | HKCU 레지스트리. Windows 11은 「더 많은 옵션 표시」 안 |
| '탐색기 오른쪽 클릭 메뉴 켜기/끄기' 메뉴 | 없음 (앱을 지우면 메뉴도 사라짐) | 있음 |
| 연결 프로그램·기본 앱 | 패키지가 등록, 기본 앱은 사용자가 설정에서 고름 | 레지스트리, 같은 방식 |
| 설정 저장 | Windows가 패키지 폴더로 돌릴 수 있음. 앱을 지우면 함께 지워짐 | `%APPDATA%\Zipsa` |

같은 PC에 둘 다 깔면 오른쪽 클릭 메뉴가 두 벌 보일 수 있습니다(설치판 메뉴는 「더 많은 옵션 표시」 안). 설치판을 지우거나 그 메뉴를 끄면 됩니다.
