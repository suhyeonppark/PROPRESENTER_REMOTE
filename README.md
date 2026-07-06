# ProPresenter Remote — 태블릿 ProPresenter 리모컨

같은 WiFi에 연결된 태블릿·폰 브라우저에서 PC의 **ProPresenter 7** 발표를
원격 제어하는 앱입니다. 이전/현재/다음 슬라이드를 직접 보면서
다음으로 넘기거나 이전으로 돌아갈 수 있습니다.

> PowerPoint 버전(`PPT_REMOTE`)의 자매 프로젝트입니다. 웹 UI·안내 창은 동일하고,
> 제어 방식만 COM 자동화 → **ProPresenter 네트워크 API**로 교체했습니다.

## 구조

```
PROPRESENTER_REMOTE/
├─ server/
│  ├─ app.py                    FastAPI 서버 (REST + WebSocket + 썸네일 프록시)
│  ├─ launcher.py               pywebview 안내 창 (주소 + QR)
│  └─ propresenter_controller.py  ProPresenter 7 REST API 제어
├─ web/                         태블릿 웹 UI (설치 불필요)
│  ├─ index.html · style.css · app.js · favicon.svg · fonts/
├─ assets/   icon.ico · make_icon.py
├─ requirements.txt · run.bat · build_exe.bat
```

## 필요 환경

- **ProPresenter 7.9 이상** (네트워크 API 지원 버전)
- Python 3.10+ (3.14에서 테스트됨) — exe로 배포하면 Python 불필요
- PC(ProPresenter)와 태블릿이 **같은 WiFi**

## ProPresenter 준비

1. ProPresenter → **설정(Preferences) → 네트워크(Network)** 로 이동
2. **"네트워크 사용(Enable Network)"** 체크
3. 표시된 **포트 번호**를 확인 (이 앱에서 입력할 값)

## 실행 방법

1. `run.bat` 더블클릭 (최초 1회 패키지 자동 설치)
2. **PC 안내 창** 하단 "ProPresenter 연결"에 **포트**(위에서 확인한 값)를 입력하고 **연결**
   → 상태가 "연결됨"이 되면 준비 완료. (호스트는 같은 PC 기준 `127.0.0.1` 고정)
   한 번 입력하면 저장되어, 다음부터는 **자동으로 연결**됩니다.
3. 태블릿/폰에서 안내 창의 **QR을 스캔**(또는 주소 입력)
   → 서버가 이미 연결돼 있으면 **바로 리모컨 화면**이 뜹니다. (모바일에서 IP·포트 입력 불필요)
4. 이전/다음 버튼·스와이프·그리드로 제어

> 💡 모바일이 입력한 값이 아니라 **PC 서버가 ProPresenter에 접속**하는 구조라,
> 연결 설정(포트)은 PC 안내 창에서 한 번만 하면 됩니다.

## 기능

- 이전 / 현재 / 다음 슬라이드 실시간 미리보기 (태블릿·모바일 반응형)
- 큰 이전·다음 버튼 + 좌우 스와이프 + 물리 키보드/리모컨 지원
- `▦` 그리드에서 원하는 슬라이드로 바로 이동
- ProPresenter에서 직접 넘겨도 태블릿 화면 자동 동기화
- 슬라이드 썸네일은 ProPresenter API에서 받아 서버가 프록시 (PNG 내보내기 불필요)
- 포트를 한 번만 설정하면 이후 **서버가 자동 재연결** → QR 스캔 시 바로 리모컨
- PC 안내 창에서 ProPresenter 연결 상태를 실시간 표시

## 실행파일(.exe)로 만들기

`build_exe.bat` → `dist\ProPresenter_Remote.exe` 하나로 묶입니다.

## 참고 / 문제 해결

- ProPresenter API 엔드포인트는 버전에 따라 조금씩 다릅니다. 연동이 안 되면
  [`server/propresenter_controller.py`](server/propresenter_controller.py) 상단의
  `EP_*` 상수를 사용 중인 버전에 맞게 조정하세요.
- 방화벽에서 최초 실행 시 "액세스 허용"을 선택해야 태블릿에서 접속됩니다.
- 안내 창을 닫거나 "종료"를 누르면 서버까지 완전히 종료됩니다.
- 웹 서버 포트를 바꾸려면 환경변수 `PPT_REMOTE_PORT`를 설정하세요.
