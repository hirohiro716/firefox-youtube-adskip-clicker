// スキップボタンを探し、表示されていたらボタンにフォーカスを当て、
// ボタンのある画面上の物理ピクセル座標を background へ送る。
// ホスト側がその座標にある Firefox ウィンドウへ Enter キーを送ってボタンを押す。
// DOMに対してはフォーカス以外、クリックもイベント発火も一切しない。
(() => {
  "use strict";

  // YouTube側のクラス名は時々変わるので、クラス名ではなく表示文字列で探す
  // 広告再生中はプレーヤーに ad-showing クラスが付く
  const AD_PLAYER_SELECTOR = "#movie_player.ad-showing";
  const BUTTON_SELECTOR = "button, [role='button']";
  const SKIP_TEXT = "スキップ";

  const POLL_MS = 400;
  const COOLDOWN_MS = 2500;
  let lastClickAt = 0;
  let pending = false;

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const rand = (a, b) => a + Math.random() * (b - a);

  function findButton() {
    // 1. 広告の再生中か確認（探索範囲もプレーヤー内に限定する）
    const player = document.querySelector(AD_PLAYER_SELECTOR);
    if (!player) return null;
    // 2. プレーヤー内のボタンを探索
    for (const el of player.querySelectorAll(BUTTON_SELECTOR)) {
      // 3. 「スキップ」という文字列を含むものだけ（文字は子要素や aria-label にあることもある）
      if (!hasSkipText(el)) continue;
      if (isClickable(el)) return el;
    }
    return null;
  }

  function hasSkipText(el) {
    const text = el.textContent || "";
    const label = el.getAttribute("aria-label") || "";
    return text.includes(SKIP_TEXT) || label.includes(SKIP_TEXT);
  }

  function isClickable(el) {
    const rect = el.getBoundingClientRect();
    if (rect.width < 5 || rect.height < 5) return false;
    const style = getComputedStyle(el);
    if (style.visibility === "hidden" || style.display === "none") return false;
    if (parseFloat(style.opacity) < 0.4) return false;
    // キー入力で押すので、ボタンの上に透明な要素が重なっていても構わない。
    // ただし中心点の座標はホスト側で Firefox ウィンドウの特定に使うので、
    // 中心点がビューポート内（＝ウィンドウ内）にあることだけは確認する。
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    return cx >= 0 && cy >= 0 && cx < innerWidth && cy < innerHeight;
  }

  // ボタン中心のビューポート座標 → スクリーン上の物理ピクセル座標
  // mozInnerScreenX/Y は Firefox 独自（ビューポート左上のスクリーン座標, CSS px）
  function toScreen(el) {
    const rect = el.getBoundingClientRect();
    const vx = rect.left + rect.width / 2;
    const vy = rect.top + rect.height / 2;
    const dpr = window.devicePixelRatio || 1;
    return {
      x: Math.round((window.mozInnerScreenX + vx) * dpr),
      y: Math.round((window.mozInnerScreenY + vy) * dpr),
    };
  }

  async function tick() {
    if (pending) return;
    if (Date.now() - lastClickAt < COOLDOWN_MS) return;
    // 他のウィンドウで作業中（フォーカスなし）でも実行する。
    // タブが非表示・ウィンドウ最小化のときだけ止める。
    if (document.visibilityState !== "visible") return;

    const btn = findButton();
    if (!btn) return;

    pending = true;
    try {
      // 人間らしい間を空け、まだ押せる状態か再確認
      await sleep(rand(350, 900));
      if (!btn.isConnected || !isClickable(btn)) return;
      if (document.visibilityState !== "visible") return;

      // Enter キーがボタンに届くようにフォーカスを当てる。
      // フォーカスできなかった場合に Enter を送ると、ボタン以外の要素に
      // 届いてしまうので送らない。
      btn.focus({ preventScroll: true });
      if (document.activeElement !== btn) return;

      // 座標はホスト側で「どの Firefox ウィンドウか」を特定するためだけに使う
      const { x, y } = toScreen(btn);
      lastClickAt = Date.now();
      browser.runtime.sendMessage({ type: "press", x, y }).catch((e) => {
        console.warn("[yt-skip] sendMessage failed:", e);
      });
    } finally {
      pending = false;
    }
  }

  setInterval(tick, POLL_MS);
})();
