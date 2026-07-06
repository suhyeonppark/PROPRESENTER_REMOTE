@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

echo [*] 빌드 도구 설치 확인...
".venv\Scripts\python.exe" -m pip install pyinstaller pillow >nul

echo [*] 앱 아이콘 생성...
".venv\Scripts\python.exe" assets\make_icon.py

echo [*] 실행파일(ProPresenter_Remote.exe) 빌드 중... (수 분 소요)
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --onefile --windowed ^
  --name "ProPresenter_Remote" ^
  --icon "assets\icon.ico" ^
  --add-data "web;web" ^
  --collect-submodules uvicorn ^
  --collect-submodules websockets ^
  --collect-all webview ^
  --collect-all clr_loader ^
  --collect-all pythonnet ^
  --hidden-import httptools ^
  server\launcher.py

echo.
echo [완료] dist\ProPresenter_Remote.exe 가 생성되었습니다.
echo        더블클릭하면 안내 창이 뜨고, 태블릿에서 표시된 주소로 접속하세요.
pause
