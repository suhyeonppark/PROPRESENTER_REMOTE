@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo [*] 가상환경을 만들고 패키지를 설치합니다...
  python -m venv .venv
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

echo [*] PPT Remote 를 시작합니다...
".venv\Scripts\python.exe" server\launcher.py
pause
