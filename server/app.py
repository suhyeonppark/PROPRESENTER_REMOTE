"""ProPresenter Remote 서버.

- 태블릿용 웹 UI(정적 파일) 서빙
- REST로 ProPresenter 연결/다음/이전/이동 제어
- 슬라이드 썸네일을 ProPresenter API에서 받아 태블릿으로 프록시
- WebSocket으로 현재 슬라이드 상태를 실시간 브로드캐스트
  (ProPresenter에서 직접 넘겨도 폴러가 감지해서 태블릿에 반영)
"""

from __future__ import annotations

import asyncio
import os
import socket
import sys
import time
from contextlib import asynccontextmanager

from fastapi import Body, FastAPI, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from propresenter_controller import ProPresenterController, PPError


def _resource_dir() -> str:
    """번들된 리소스(web/)의 기준 경로. PyInstaller로 묶여도 동작하도록 처리."""
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _data_dir() -> str:
    """쓰기 가능한 데이터(설정 파일)의 기준 경로. exe로 실행 시 exe 옆에 저장."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


WEB_DIR = os.path.join(_resource_dir(), "web")
CONFIG_PATH = os.path.join(_data_dir(), "propresenter_config.json")

controller = ProPresenterController(config_path=CONFIG_PATH)


class Hub:
    """연결된 WebSocket 클라이언트들에게 상태를 브로드캐스트한다."""

    def __init__(self):
        self.clients: set[WebSocket] = set()
        self.lock = asyncio.Lock()

    async def add(self, ws: WebSocket):
        async with self.lock:
            self.clients.add(ws)

    async def remove(self, ws: WebSocket):
        async with self.lock:
            self.clients.discard(ws)

    async def broadcast(self, message: dict):
        async with self.lock:
            targets = list(self.clients)
        for ws in targets:
            try:
                await ws.send_json(message)
            except Exception:  # noqa: BLE001
                await self.remove(ws)


hub = Hub()
_last_state: dict = {}
_last_autoconnect: float = 0.0

# 상태 폴링 주기(초). 낮을수록 ProPresenter에서 직접 넘겼을 때 반영이 빠르다.
POLL_INTERVAL = 0.25


async def poll_loop():
    """ProPresenter 상태를 주기적으로 확인해 바뀌면 브로드캐스트.

    - 연결돼 있으면 현재 슬라이드 변화를 감지해 태블릿에 반영
    - 아직 연결 안 됐고 저장된 포트가 있으면, 자동으로 재접속을 시도한다.
      (사용자가 태블릿에서 IP/포트를 입력할 필요가 없도록)
    """
    global _last_state, _last_autoconnect
    loop = asyncio.get_running_loop()
    while True:
        try:
            if controller.connected:
                state = await loop.run_in_executor(None, controller.state)
                if state != _last_state:
                    _last_state = state
                    await hub.broadcast({"type": "state", **state})
            elif controller.configured:
                now = time.monotonic()
                if now - _last_autoconnect >= 3.0:
                    _last_autoconnect = now
                    try:
                        state = await loop.run_in_executor(None, controller.connect)
                        _last_state = state
                        await hub.broadcast({"type": "state", **state})
                    except Exception:  # noqa: BLE001
                        pass
        except Exception:  # noqa: BLE001
            pass
        await asyncio.sleep(POLL_INTERVAL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(poll_loop())
    try:
        yield
    finally:
        task.cancel()
        controller.shutdown()


app = FastAPI(title="ProPresenter Remote", lifespan=lifespan)

# 안내 창(pywebview, origin 없음)에서 /api 를 fetch 할 수 있도록 CORS 허용.
# 로컬 리모컨 앱이라 전체 허용해도 무방하다.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------- #
# 제어 API — 네트워크 호출이 이벤트 루프를 막지 않도록 run_in_executor로 감싼다.
# ---------------------------------------------------------------------- #
async def _run(fn, *args):
    loop = asyncio.get_running_loop()
    try:
        state = await loop.run_in_executor(None, fn, *args)
    except PPError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})
    except Exception as e:  # noqa: BLE001
        return JSONResponse(status_code=500, content={"error": f"내부 오류: {e}"})
    global _last_state
    _last_state = state
    await hub.broadcast({"type": "state", **state})
    return state


@app.post("/api/connect")
async def api_connect(cfg: dict = Body(default={})):
    host = cfg.get("host")
    port = cfg.get("port")
    return await _run(controller.connect, host, port)


@app.post("/api/next")
async def api_next():
    return await _run(controller.next)


@app.post("/api/prev")
async def api_prev():
    return await _run(controller.prev)


@app.post("/api/goto/{n}")
async def api_goto(n: int):
    return await _run(controller.goto, n)


@app.get("/api/state")
async def api_state():
    return await _run(controller.state)


# 슬라이드 썸네일 프록시: /slides/slide_3.png -> ProPresenter 썸네일 API
@app.get("/slides/slide_{n:int}.png")
async def api_slide(n: int):
    loop = asyncio.get_running_loop()
    try:
        content, ctype = await loop.run_in_executor(None, controller.thumbnail, n)
    except PPError as e:
        return JSONResponse(status_code=404, content={"error": str(e)})
    except Exception as e:  # noqa: BLE001
        return JSONResponse(status_code=502, content={"error": f"썸네일 오류: {e}"})
    # URL 에 exportToken(?t=)이 붙어 프레젠테이션이 바뀌면 새 URL이 되므로,
    # 같은 URL은 오래 캐시해도 안전하다 → 미리보기 전환이 즉각적.
    return Response(content=content, media_type=ctype,
                    headers={"Cache-Control": "public, max-age=3600"})


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    await hub.add(ws)
    try:
        await ws.send_json({"type": "state", **(_last_state or controller.state())})
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001
        pass
    finally:
        await hub.remove(ws)


# 웹 UI 서빙: / -> web/index.html
app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")


def _local_ip() -> str:
    """같은 WiFi에서 태블릿이 접속할 이 PC의 IP를 추정한다."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:  # noqa: BLE001
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PPT_REMOTE_PORT", "8000"))
    ip = _local_ip()
    print("=" * 52)
    print("  ProPresenter Remote 서버 실행 중")
    print("  태블릿 브라우저에서 아래 주소로 접속하세요:")
    print(f"      http://{ip}:{port}")
    print("  (PC와 태블릿이 같은 WiFi에 있어야 합니다)")
    print("=" * 52)
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="warning")
