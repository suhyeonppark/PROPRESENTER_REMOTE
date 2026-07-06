"use strict";

// 현재 상태
let state = {
  connected: false,
  running: false,
  presentation: "",
  slideCount: 0,
  current: 0,
  exportToken: 0,
};

const $ = (id) => document.getElementById(id);

// ---------- API 호출 ----------
async function post(path, body) {
  try {
    const opts = { method: "POST" };
    if (body !== undefined) {
      opts.headers = { "Content-Type": "application/json" };
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(path, opts);
    const data = await res.json();
    if (!res.ok) {
      showError(data.error || "오류가 발생했습니다.");
      return null;
    }
    return data;
  } catch (e) {
    showError("서버에 연결할 수 없습니다.");
    return null;
  }
}

function showError(msg) {
  const el = $("setup-error");
  if (el) el.textContent = msg || "";
}

// ---------- 슬라이드 이미지 URL ----------
function slideUrl(n) {
  if (n < 1 || n > state.slideCount) return "";
  return `/slides/slide_${n}.png?t=${state.exportToken}`;
}

function setImg(imgEl, n) {
  const url = slideUrl(n);
  if (url) {
    imgEl.src = url;
    imgEl.style.visibility = "visible";
  } else {
    imgEl.removeAttribute("src");
    imgEl.style.visibility = "hidden";
  }
}

// ---------- 화면 갱신 ----------
function render() {
  // 연결 상태 표시
  const dot = $("dot");
  dot.classList.toggle("on", state.connected);
  dot.classList.toggle("off", !state.connected);
  $("status-text").textContent = state.connected
    ? "연결됨 (라이브)"
    : "ProPresenter 미연결";
  $("pres-name").textContent = state.presentation || "—";
  $("counter").textContent = state.slideCount
    ? `${state.current || "-"}/${state.slideCount}`
    : "-/-";

  // 시작 화면 vs 리모컨 화면
  const showRemote = state.connected && state.slideCount > 0;
  $("setup").classList.toggle("hidden", showRemote);
  $("remote").classList.toggle("hidden", !showRemote);

  if (showRemote) {
    const cur = state.current || 1;
    setImg($("img-prev"), cur - 1);
    setImg($("img-current"), cur);
    setImg($("img-next"), cur + 1);
    $("btn-prev").disabled = cur <= 1;
    $("btn-next").disabled = cur >= state.slideCount;
    updateGridActive();
  }
}

function applyState(s) {
  const tokenChanged = s.exportToken !== state.exportToken;
  state = { ...state, ...s };
  if (tokenChanged) buildGrid();
  render();
}

// ---------- 그리드 ----------
function buildGrid() {
  const grid = $("grid");
  grid.innerHTML = "";
  for (let i = 1; i <= state.slideCount; i++) {
    const item = document.createElement("div");
    item.className = "grid-item";
    item.dataset.n = i;
    item.innerHTML =
      `<span class="num">${i}</span>` +
      `<img loading="lazy" src="${slideUrl(i)}" alt="슬라이드 ${i}">`;
    item.addEventListener("click", () => {
      closeGrid();
      gotoSlide(i);
    });
    grid.appendChild(item);
  }
  updateGridActive();
}

function updateGridActive() {
  const items = document.querySelectorAll(".grid-item");
  items.forEach((el) => {
    el.classList.toggle("active", Number(el.dataset.n) === state.current);
  });
}

function openGrid() { $("grid-overlay").classList.remove("hidden"); }
function closeGrid() { $("grid-overlay").classList.add("hidden"); }

// ---------- 동작 ----------
// ProPresenter 연결은 PC(서버)에서 자동 처리되므로 모바일에서는 입력하지 않는다.
async function nextSlide() { const s = await post("/api/next"); if (s) applyState(s); }
async function prevSlide() { const s = await post("/api/prev"); if (s) applyState(s); }
async function gotoSlide(n) { const s = await post(`/api/goto/${n}`); if (s) applyState(s); }

// ---------- WebSocket 실시간 동기화 ----------
let ws = null;
function connectWs() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onmessage = (ev) => {
    try {
      const msg = JSON.parse(ev.data);
      if (msg.type === "state") applyState(msg);
    } catch (_) {}
  };
  ws.onclose = () => setTimeout(connectWs, 1500); // 자동 재연결
  ws.onerror = () => { try { ws.close(); } catch (_) {} };
}

// ---------- 이벤트 바인딩 ----------
function bind() {
  $("btn-next").addEventListener("click", nextSlide);
  $("btn-prev").addEventListener("click", prevSlide);
  $("btn-grid").addEventListener("click", () => { openGrid(); });
  $("btn-grid-close").addEventListener("click", closeGrid);

  // 물리 키보드(블루투스 리모컨/키보드) 지원
  document.addEventListener("keydown", (e) => {
    if (["ArrowRight", "PageDown", " "].includes(e.key)) { e.preventDefault(); nextSlide(); }
    else if (["ArrowLeft", "PageUp"].includes(e.key)) { e.preventDefault(); prevSlide(); }
    else if (e.key === "Escape") closeGrid();
  });

  // 슬라이드 미리보기 영역 좌우 스와이프
  const previews = document.querySelector(".previews");
  let sx = 0;
  previews.addEventListener("touchstart", (e) => { sx = e.touches[0].clientX; }, { passive: true });
  previews.addEventListener("touchend", (e) => {
    const dx = e.changedTouches[0].clientX - sx;
    if (dx < -50) nextSlide();
    else if (dx > 50) prevSlide();
  }, { passive: true });
}

// ---------- 시작 ----------
async function init() {
  bind();
  connectWs();
  const res = await fetch("/api/state").then((r) => r.json()).catch(() => null);
  if (res) applyState(res);
}

init();
