// コンテンツスクリプトからの座標をネイティブホスト(Python)へ中継する
const HOST_NAME = "yt_skip_clicker";
let port = null;

function getPort() {
  if (port) return port;
  port = browser.runtime.connectNative(HOST_NAME);
  port.onMessage.addListener((msg) => {
    console.log("[yt-skip] host:", msg);
  });
  port.onDisconnect.addListener((p) => {
    console.warn("[yt-skip] host disconnected:", p.error || browser.runtime.lastError);
    port = null;
  });
  return port;
}

browser.runtime.onMessage.addListener((msg, sender) => {
  if (!msg || msg.type !== "press") return;
  // アクティブなタブからの依頼だけ受け付ける
  if (!sender.tab || !sender.tab.active) return;
  try {
    getPort().postMessage({ type: "press", x: msg.x, y: msg.y });
  } catch (e) {
    console.error("[yt-skip] postMessage failed:", e);
    port = null;
  }
});
