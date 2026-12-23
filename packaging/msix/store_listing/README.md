# Microsoft Store 제출 자료

| 파일 | 내용 |
|---|---|
| `listing_ko.md` · `listing_en.md` · `listing_ja.md` · `listing_zh.md` | 언어별 등록 정보 전체 (제품 이름, 간단한 설명, 설명, 새로운 기능, 제품 기능 8개, 검색어 7개, 스크린샷 설명, 저작권, 추가 사용 조건) |
| `screenshots/<언어>/*.png` | 1920×1080 데스크톱 스크린샷 4장씩 (Store 최소 1366×768). `make_screenshots.py`로 만듦 |
| `art/*.png` | Store 표시 이미지 3장 (네 언어 공통). `make_store_art.py`로 만듦 |

## 언어와 상관없는 칸

| Partner Center 칸 | 값 |
|---|---|
| 가격 및 사용 가능성 › 가격 | 무료 |
| 가격 및 사용 가능성 › 시장 | Default 그룹 그대로 (모든 시장) |
| 속성 › 범주 | 유틸리티 및 도구 (Utilities & tools), 하위 범주 "파일 관리자" (있으면) |
| 속성 › 개인정보처리방침 URL | https://gdra.mycafe24.com/zipsa/privacy.html |
| 속성 › 웹 사이트 | https://gdra.mycafe24.com/zipsa/ |
| 속성 › 지원 연락처 정보 | https://github.com/wind2sp/zipsa/issues |
| 속성 › 시스템 요구 사항 | 비워 둠 (Hushpad와 같음) |
| 연령 등급 | IARC 설문: 다른 모든 앱 유형, 이어지는 질문 모두 아니요 → 3+ 예상 |
| 패키지 | `dist\Zipsa-<버전>.msix` (`packaging\msix\make_msix.py`로 만든 것, 서명 없이 올림) |
| 기기 제품군 | Windows 10/11 Desktop만 |

## 제출 옵션 › 제한된 기능 설명 (runFullTrust)

영어로 적습니다.

> Zipsa is a Win32 desktop archiver (Python/Qt) packaged with MSIX. It needs runFullTrust to run as a regular desktop process: it reads and writes archives and extracted files anywhere the user chooses (including folders next to the archive), launches a bundled helper process to read RAR archives, and provides File Explorer context-menu commands (Extract with Zipsa / Compress with Zipsa) through a packaged COM surrogate (IExplorerCommand). The Store version makes no network connections.

## 인증 참고 사항 (Notes for certification)

> No account or sign-in. Open the app and drop any .zip, .7z or .rar file on the window, or right-click a file in File Explorer and choose "Compress with Zipsa" or, on an archive, "Extract with Zipsa". When an archive contains files such as "invoice.pdf.exe", the app shows a safety warning before extracting; this is expected. The app does not change default apps; "Make Zipsa the default archiver" in its menu opens Windows Settings > Default apps. The Store version makes no network connections; the GitHub update check of the website build is disabled.

## 스크린샷

언어마다 같은 네 장입니다. 순서대로 올리세요.

1. `1-archive.png` — 압축 파일 화면: 깨진 한글 이름 바로잡음, 위험 신호 띠
2. `2-safety.png` — 안심 검사 창 (압축 파일 화면 위)
3. `3-compress.png` — 압축하기 창: 메일로 보내기를 고른 모습과 예상 크기
4. `4-home.png` — 처음 화면

`tools/screens.py`(README·홈페이지와 같은 예시 압축 파일)를 1.25배로 찍어 1920×1080 바탕에 앉힌 것입니다.
일회용 설정 폴더로 찍어 이 PC의 '최근에 연 압축 파일'은 나오지 않고, 경로의 사용자 이름은 `D:\받은 파일`로 바뀝니다.
예시 파일은 모두 지어낸 것입니다(영어·일본어·중국어 화면에도 한글 이름 복구를 보여 주려고 같은 한글 예시를 씁니다).

다시 만들기: `python packaging\msix\store_listing\make_screenshots.py` (언어를 주면 그 언어만). 창을 화면에 띄우지 않습니다.

## Store 표시 이미지 (언어별 목록 화면, 네 언어 모두 같은 파일)

| 칸 | 파일 |
|---|---|
| 2:3 포스터 아트 (1440×2160) | `art/poster_2x3_1440x2160.png` — 아이콘과 "Zipsa"를 위쪽 2/3 안에 |
| 1:1 박스 아트 (2160×2160) | `art/box_1x1_2160x2160.png` — 같은 구성 |
| 16:9 수퍼히어로 아트 (3840×2160, 글자 없음) | `art/superhero_16x9_3840x2160.png` — 트레일러가 없으면 선택 |
| 1:1 앱 타일 아이콘 (300/150/71) | 비워 둠 (패키지 아이콘이 쓰임) |
| 트레일러 | 없음 (Hushpad와 달리 영상이 없음. 나중에 만들면 추가) |

디자인: 앱 화면과 같은 종이색 바탕·먹색 글자, 초록은 아이콘에만. 그라데이션·빛번짐 없이 평면, 아이콘에는 짧은 평면 그늘만.
다시 만들기: `python packaging\msix\store_listing\make_store_art.py`
