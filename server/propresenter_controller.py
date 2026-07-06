"""ProPresenter 7 제어 모듈.

PowerPoint 버전이 COM 자동화를 썼던 것과 달리, ProPresenter는 프로그램이
켜주는 네트워크 REST API(HTTP)로 제어한다. 같은 PC(127.0.0.1) 또는 같은 망의
다른 PC에서 동작하는 ProPresenter를 제어할 수 있다.

ProPresenter 설정 → 네트워크 에서 "네트워크 사용"을 켜고 포트를 확인해야 한다.

※ 엔드포인트 경로는 ProPresenter 버전에 따라 조금씩 다를 수 있어 파일 상단
   상수로 분리했다. 연동이 안 되면 여기만 조정하면 된다.
"""

from __future__ import annotations

import json
import os
import threading

import httpx

# ---- ProPresenter 7 REST API 엔드포인트 (버전에 따라 조정 가능) ---------- #
EP_VERSION = "/version"
EP_ACTIVE = "/v1/presentation/active"
EP_SLIDE_INDEX = "/v1/presentation/slide_index"
EP_NEXT = "/v1/presentation/active/next/trigger"
EP_PREV = "/v1/presentation/active/previous/trigger"


def ep_trigger_index(idx: int) -> str:
    """활성 프레젠테이션의 특정 슬라이드(0-based)를 트리거."""
    return f"/v1/presentation/active/{idx}/trigger"


def ep_thumbnail(uuid: str, idx: int, quality: int = 640) -> str:
    """슬라이드(0-based) 썸네일 이미지."""
    return f"/v1/presentation/{uuid}/thumbnail/{idx}?quality={quality}"


class PPError(Exception):
    """사용자에게 그대로 보여줄 수 있는 제어 오류."""


class ProPresenterController:
    """ProPresenter 네트워크 API 래퍼."""

    def __init__(self, config_path: str | None = None):
        self._lock = threading.Lock()
        self.config_path = config_path

        self.host = "127.0.0.1"
        self.port = 1025
        self.configured = False   # 사용자가 포트를 한 번이라도 지정/저장했는지
        self._load_config()

        self._client: httpx.Client | None = None
        self.connected = False
        self.pres_uuid = ""
        self.pres_name = ""
        self.slide_count = 0
        self.current = 0          # UI용 1-based (0 = 미정)
        self.export_token = 0     # 활성 프레젠테이션이 바뀌면 증가(이미지 캐시 무효화)
        self._thumb_cache: dict[int, tuple[bytes, str]] = {}  # {n: (bytes, content-type)}

    # ------------------------------------------------------------------ #
    # 설정 저장/불러오기 (포트를 매번 다시 입력하지 않도록)
    # ------------------------------------------------------------------ #
    def _load_config(self):
        if self.config_path and os.path.isfile(self.config_path):
            try:
                with open(self.config_path, encoding="utf-8") as f:
                    cfg = json.load(f)
                self.host = cfg.get("host", self.host)
                self.port = int(cfg.get("port", self.port))
                self.configured = True
            except Exception:  # noqa: BLE001
                pass

    def _save_config(self):
        if not self.config_path:
            return
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump({"host": self.host, "port": self.port}, f)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ #
    # HTTP 헬퍼
    # ------------------------------------------------------------------ #
    def _base(self) -> str:
        return f"http://{self.host}:{self.port}"

    def _get(self, path: str, timeout: float = 4.0) -> httpx.Response:
        if self._client is None:
            self._client = httpx.Client()
        r = self._client.get(self._base() + path, timeout=timeout)
        r.raise_for_status()
        return r

    # ------------------------------------------------------------------ #
    # 연결
    # ------------------------------------------------------------------ #
    def configure(self, host: str | None, port):
        if host:
            self.host = host.strip()
        if port:
            self.port = int(port)
            self.configured = True

    def connect(self, host: str | None = None, port=None) -> dict:
        if host or port:
            self.configure(host, port)
        # 기존 클라이언트 재생성 (호스트/포트가 바뀌었을 수 있음)
        if self._client is not None:
            try:
                self._client.close()
            except Exception:  # noqa: BLE001
                pass
        self._client = httpx.Client()

        try:
            self._get(EP_VERSION, timeout=2.5)
        except Exception as e:  # noqa: BLE001
            self.connected = False
            raise PPError(
                f"ProPresenter에 연결할 수 없습니다 ({self._base()}). "
                f"ProPresenter 설정 → 네트워크에서 '네트워크 사용'이 켜져 있고 "
                f"포트가 맞는지 확인하세요. [{e}]"
            ) from e

        self.connected = True
        self._save_config()
        self._refresh_active()
        return self.state()

    def _refresh_active(self):
        """활성 프레젠테이션 정보(제목, 슬라이드 수)를 다시 읽는다."""
        try:
            data = self._get(EP_ACTIVE).json()
        except Exception:  # noqa: BLE001
            self.pres_uuid = ""
            self.pres_name = ""
            self.slide_count = 0
            return
        pres = data.get("presentation", data) or {}
        idobj = pres.get("id", {}) or {}
        self.pres_uuid = idobj.get("uuid", "") or ""
        self.pres_name = idobj.get("name", "") or pres.get("name", "")
        groups = pres.get("groups", []) or []
        self.slide_count = sum(len(g.get("slides", []) or []) for g in groups)
        self.export_token += 1
        self._thumb_cache.clear()  # 프레젠테이션이 바뀌었으니 썸네일 캐시 비움

    # ------------------------------------------------------------------ #
    # 상태 조회
    # ------------------------------------------------------------------ #
    def _poll_index(self):
        data = self._get(EP_SLIDE_INDEX).json()
        pi = data.get("presentation_index") or {}
        idx = pi.get("index", None)
        pid = (pi.get("presentation_id") or {}).get("uuid", "")
        # 활성 프레젠테이션이 바뀌었으면 정보 갱신
        if pid and pid != self.pres_uuid:
            self._refresh_active()
        self.current = (idx + 1) if isinstance(idx, int) and idx >= 0 else 0

    def state(self) -> dict:
        if self.connected:
            try:
                self._poll_index()
            except Exception:  # noqa: BLE001
                # 폴링 실패는 조용히 무시(일시적 네트워크 오류)
                pass
        return {
            "connected": self.connected,
            "running": self.connected,   # ProPresenter는 항상 라이브
            "presentation": self.pres_name,
            "slideCount": self.slide_count,
            "current": self.current,
            "exportToken": self.export_token,
            "host": self.host,
            "port": self.port,
        }

    # ------------------------------------------------------------------ #
    # 슬라이드 제어
    # ------------------------------------------------------------------ #
    def _require(self):
        if not self.connected:
            raise PPError("먼저 ProPresenter에 연결하세요.")

    def next(self) -> dict:
        self._require()
        self._get(EP_NEXT)
        return self.state()

    def prev(self) -> dict:
        self._require()
        self._get(EP_PREV)
        return self.state()

    def goto(self, n: int) -> dict:
        self._require()
        n = max(1, min(int(n), self.slide_count or int(n)))
        self._get(ep_trigger_index(n - 1))
        return self.state()

    # ------------------------------------------------------------------ #
    # 썸네일 (우리 서버가 프록시)
    # ------------------------------------------------------------------ #
    def thumbnail(self, n: int) -> tuple[bytes, str]:
        """슬라이드 n(1-based)의 썸네일 이미지 바이트와 content-type."""
        self._require()
        if not self.pres_uuid:
            raise PPError("활성 프레젠테이션이 없습니다.")
        if n in self._thumb_cache:
            return self._thumb_cache[n]
        r = self._get(ep_thumbnail(self.pres_uuid, n - 1), timeout=6.0)
        result = (r.content, r.headers.get("content-type", "image/jpeg"))
        self._thumb_cache[n] = result
        return result

    def shutdown(self):
        if self._client is not None:
            try:
                self._client.close()
            except Exception:  # noqa: BLE001
                pass
