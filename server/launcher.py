"""PPT Remote 런처 (pywebview 네이티브 창).

서버를 백그라운드로 띄우고, 앱과 같은 다크 디자인의 안내 창을 연다.
창에는 '태블릿 브라우저 주소창에 http://IP:포트 를 입력하세요' 안내와
접속 주소, QR 코드, 주소 복사 / 종료 버튼이 있다.
"""

from __future__ import annotations

import os
import sys
import threading

# PyInstaller --windowed(콘솔 없음) 모드에서는 sys.stdout/stderr 가 None 이라
# 여기에 쓰려는 라이브러리(uvicorn 로깅 등)가 크래시한다. None 이면 로그 파일로.
if sys.stdout is None or sys.stderr is None:
    _base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) \
        else os.path.dirname(os.path.abspath(__file__))
    _logf = open(os.path.join(_base, "ppt_remote.log"), "a", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = _logf
    if sys.stderr is None:
        sys.stderr = _logf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import qrcode
import uvicorn
import webview

from app import app as fastapi_app, _local_ip

PORT = int(os.environ.get("PPT_REMOTE_PORT", "8000"))

# 리모컨 아이콘 (인디고 그라데이션)
REMOTE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 64" width="46" height="61">
  <defs><linearGradient id="rg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#6366f1"/><stop offset="1" stop-color="#8b5cf6"/>
  </linearGradient></defs>
  <rect x="9" y="3" width="30" height="58" rx="11" fill="url(#rg)"/>
  <circle cx="24" cy="17" r="6.5" fill="#fff"/>
  <rect x="16.5" y="31" width="15" height="4.5" rx="2.25" fill="#fff"/>
  <rect x="16.5" y="40" width="15" height="4.5" rx="2.25" fill="#fff"/>
  <rect x="16.5" y="49" width="15" height="4.5" rx="2.25" fill="#fff"/>
</svg>"""


# ---------------------------------------------------------------------- #
# 서버 (백그라운드 스레드)
# ---------------------------------------------------------------------- #
def start_server():
    config = uvicorn.Config(fastapi_app, host="0.0.0.0", port=PORT, log_level="warning")
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None  # 메인 스레드가 아니므로 비활성화
    threading.Thread(target=server.run, daemon=True).start()
    return server


# ---------------------------------------------------------------------- #
# QR 코드를 인라인 SVG 로 생성 (외부 이미지/의존성 불필요)
# ---------------------------------------------------------------------- #
def qr_svg(data: str, box: int = 8, border: int = 2) -> str:
    qr = qrcode.QRCode(border=border)
    qr.add_data(data)
    qr.make(fit=True)
    matrix = qr.get_matrix()
    n = len(matrix)
    size = n * box
    rects = []
    for r, row in enumerate(matrix):
        for c, val in enumerate(row):
            if val:
                rects.append(f'<rect x="{c*box}" y="{r*box}" width="{box}" height="{box}"/>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 {size} {size}">'
        f'<rect width="{size}" height="{size}" fill="#ffffff"/>'
        f'<g fill="#000000">{"".join(rects)}</g></svg>'
    )


# ---------------------------------------------------------------------- #
# 안내 창 HTML (앱과 같은 다크 테마)
# ---------------------------------------------------------------------- #
def build_html(url: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<style>
  @font-face {{
    font-family: "Pretendard";
    src: url("http://127.0.0.1:{PORT}/fonts/PretendardVariable.woff2") format("woff2-variations");
    font-weight: 45 920; font-display: swap;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ height: 100%; }}
  body {{
    background: #f4f5f7; color: #1a1d23;
    font-family: "Pretendard", "Segoe UI", "Malgun Gothic", sans-serif;
    -webkit-font-smoothing: antialiased; letter-spacing: -0.01em;
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    padding: 26px; text-align: center; user-select: none;
  }}
  .ico {{ line-height: 0; margin-bottom: 12px; }}
  .badge {{ display: inline-flex; align-items: center; gap: 8px; color: #6366f1; font-size: 13px; font-weight: 600; margin-bottom: 14px; }}
  .badge .dot {{ width: 8px; height: 8px; border-radius: 50%; background: #16a34a; }}
  h1 {{ font-size: 23px; font-weight: 800; letter-spacing: -.3px; margin-bottom: 6px; }}
  .sub {{ color: #6b7280; font-size: 13px; line-height: 1.5; margin-bottom: 18px; }}
  .addr {{
    font-family: Consolas, monospace; font-size: 21px; font-weight: 700; color: #4f46e5;
    background: #f1f2f6; border: 1px solid rgba(0,0,0,.08); border-radius: 12px;
    padding: 14px 18px; width: 100%; letter-spacing: .3px;
  }}
  .copy {{
    margin-top: 12px; margin-bottom: 20px; width: 100%;
    background: linear-gradient(135deg, #6366f1, #8b5cf6); color: #fff; border: none;
    border-radius: 10px; padding: 11px 18px; font-size: 14px; font-weight: 600; cursor: pointer;
    box-shadow: 0 6px 18px rgba(99,102,241,.28); transition: filter .15s;
  }}
  .copy:hover {{ filter: brightness(1.05); }}
  .copy:active {{ filter: brightness(.94); }}
  .qrwrap {{ background: #fff; padding: 12px; border-radius: 14px; line-height: 0; border: 1px solid rgba(0,0,0,.08); box-shadow: 0 6px 20px rgba(0,0,0,.06); }}
  .qrwrap svg {{ width: 176px; height: 176px; display: block; }}
  .qrhint {{ color: #6b7280; font-size: 12px; margin: 12px 0 4px; }}
  .foot {{ color: #9aa1ab; font-size: 11px; margin-top: 16px; }}
  .quit {{
    margin-top: 18px; background: #fff; color: #6b7280; border: 1px solid rgba(0,0,0,.1);
    border-radius: 10px; padding: 8px 22px; font-size: 13px; cursor: pointer; transition: all .15s;
  }}
  .quit:hover {{ background: #ef4444; color: #fff; border-color: #ef4444; }}
  .ppcard {{ width: 100%; margin-top: 16px; padding: 14px; background: #fff; border: 1px solid rgba(0,0,0,.08); border-radius: 12px; box-shadow: 0 6px 20px rgba(0,0,0,.05); }}
  .pptitle {{ font-size: 13px; font-weight: 700; margin-bottom: 10px; }}
  .pprow {{ display: flex; gap: 8px; }}
  .ppinput {{ flex: 1; font: inherit; font-size: 15px; font-weight: 600; color: #1a1d23; background: #f1f2f6; border: 1px solid rgba(0,0,0,.08); border-radius: 9px; padding: 10px 12px; outline: none; }}
  .ppinput:focus {{ border-color: #6366f1; }}
  .ppbtn {{ background: linear-gradient(135deg, #6366f1, #8b5cf6); color: #fff; border: none; border-radius: 9px; padding: 10px 18px; font-size: 14px; font-weight: 600; cursor: pointer; }}
  .ppbtn:active {{ filter: brightness(.94); }}
  .ppstatus {{ display: flex; align-items: center; justify-content: center; gap: 7px; font-size: 12px; color: #6b7280; margin-top: 10px; }}
  .ppdot {{ width: 8px; height: 8px; border-radius: 50%; background: #cbd0d8; }}
  .ppdot.on {{ background: #16a34a; }}
  .ppdot.off {{ background: #ef4444; }}
</style></head>
<body>
  <div class="ico">{REMOTE_SVG}</div>
  <div class="badge"><span class="dot"></span> 서버 실행 중</div>
  <h1>ProPresenter 리모컨</h1>
  <div class="sub">태블릿에서 브라우저를 열어<br>주소창에 아래 주소를 입력하세요</div>
  <div class="addr" id="addr">{url}</div>
  <button class="copy" onclick="copyAddr()">주소 복사</button>
  <div class="qrhint">또는 태블릿 카메라로 QR을 스캔하세요</div>
  <div class="qrwrap">{qr_svg(url)}</div>

  <div class="ppcard">
    <div class="pptitle">ProPresenter 연결 (이 PC)</div>
    <div class="pprow">
      <input id="ppport" class="ppinput" inputmode="numeric" placeholder="포트 (예: 1025)" />
      <button id="ppbtn" class="ppbtn" onclick="ppConnect()">연결</button>
    </div>
    <div class="ppstatus"><span class="ppdot" id="ppdot"></span><span id="pptext">확인 중…</span></div>
  </div>

  <div class="foot">PC와 태블릿이 같은 WiFi에 연결되어 있어야 합니다.</div>
  <button class="quit" onclick="window.pywebview.api.quit()">종료</button>
<script>
  const API = 'http://127.0.0.1:{PORT}';

  function copyAddr() {{
    const t = document.createElement('textarea');
    t.value = document.getElementById('addr').innerText;
    document.body.appendChild(t); t.select();
    try {{ document.execCommand('copy'); }} catch (e) {{}}
    document.body.removeChild(t);
    const b = document.querySelector('.copy');
    b.innerText = '복사됨!'; setTimeout(() => b.innerText = '주소 복사', 1200);
  }}

  function ppRender(s) {{
    const dot = document.getElementById('ppdot');
    const t = document.getElementById('pptext');
    const inp = document.getElementById('ppport');
    if (s && s.connected) {{
      dot.className = 'ppdot on';
      t.textContent = '연결됨' + (s.presentation ? ' · ' + s.presentation : '');
    }} else {{
      dot.className = 'ppdot off';
      t.textContent = '미연결 — 포트를 입력하고 연결하세요';
    }}
    if (s && s.port && document.activeElement !== inp && !inp.value) inp.value = s.port;
  }}

  async function ppConnect() {{
    const port = document.getElementById('ppport').value.trim();
    if (!port) return;
    document.getElementById('pptext').textContent = '연결 중…';
    try {{
      const r = await fetch(API + '/api/connect', {{
        method: 'POST', headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify({{ host: '127.0.0.1', port }})
      }});
      ppRender(await r.json());
    }} catch (e) {{
      document.getElementById('pptext').textContent = '연결 실패';
    }}
  }}

  async function ppPoll() {{
    try {{ ppRender(await (await fetch(API + '/api/state')).json()); }} catch (e) {{}}
  }}
  ppPoll(); setInterval(ppPoll, 2500);
</script>
</body></html>"""


class Api:
    """창의 JS 에서 호출하는 파이썬 API."""

    def quit(self):
        for w in webview.windows:
            try:
                w.destroy()
            except Exception:  # noqa: BLE001
                pass


def main():
    start_server()
    url = f"http://{_local_ip()}:{PORT}"
    webview.create_window(
        "ProPresenter Remote",
        html=build_html(url),
        width=440,
        height=820,
        resizable=False,
        js_api=Api(),
        background_color="#f4f5f7",
        on_top=True,
    )
    webview.start()
    # 창을 닫으면 데몬 서버 스레드와 함께 프로세스 종료
    os._exit(0)


if __name__ == "__main__":
    main()
