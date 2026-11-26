#!/usr/bin/env python3
"""
Firefox ネイティブメッセージングホスト。
拡張から受け取ったスクリーン座標にある Firefox ウィンドウへ、X11 の XTest（xdotool 経由）で
Enter キーを送る（ボタンへのフォーカスは拡張側で済ませておく）。マウスは動かさない。
ブラウザから見ると本物のキー入力なので event.isTrusted == true になる。

必要なもの: xdotool（X11 セッション）
"""
import json
import os
import shutil
import struct
import subprocess
import sys
import time
import random

LOG_PATH = os.path.expanduser("~/.cache/yt_skip_clicker.log")
LOG_MAX_BYTES = 1024 * 1024
XDOTOOL = shutil.which("xdotool")


def log(*args):
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        # 一定サイズを超えたら1世代だけ残してローテーション
        if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > LOG_MAX_BYTES:
            os.replace(LOG_PATH, LOG_PATH + ".1")
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            print(time.strftime("%F %T"), *args, file=f)
    except OSError:
        pass


# ---- ネイティブメッセージングのプロトコル（4バイト長 + JSON）----
class BadMessage(Exception):
    pass


def read_message():
    """EOF なら None。壊れたメッセージなら BadMessage。"""
    raw_len = sys.stdin.buffer.read(4)
    if len(raw_len) < 4:
        return None
    (length,) = struct.unpack("<I", raw_len)
    data = sys.stdin.buffer.read(length)
    if len(data) < length:
        return None
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise BadMessage(str(e)) from e


def send_message(obj):
    data = json.dumps(obj).encode("utf-8")
    sys.stdout.buffer.write(struct.pack("<I", len(data)))
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


# ---- X11 操作 ----
class XdoError(Exception):
    pass


def xdo(*args):
    """xdotool を実行し stdout を返す。失敗・タイムアウトは XdoError。"""
    try:
        r = subprocess.run([XDOTOOL, *args], capture_output=True, text=True, timeout=3)
    except (subprocess.TimeoutExpired, OSError) as e:
        raise XdoError(f"{args[0]}: {e}") from e
    if r.returncode != 0:
        raise XdoError(f"{args[0]}: {r.stderr.strip()}")
    return r.stdout


def is_firefox_window(window_id):
    """ウィンドウが Firefox のものか確認（別アプリにキーを送らないため）"""
    try:
        pid = int(xdo("getwindowpid", str(window_id)).strip())
    except (XdoError, ValueError):
        return False
    # このホストは Firefox 本体プロセスの子として起動される
    if pid == os.getppid():
        return True
    try:
        with open(f"/proc/{pid}/comm", encoding="utf-8") as f:
            comm = f.read().strip().lower()
        return "firefox" in comm
    except OSError:
        return False


def active_window():
    try:
        return int(xdo("getactivewindow").strip())
    except (XdoError, ValueError):
        return None


def window_geometry(window_id):
    values = {}
    for line in xdo("getwindowgeometry", "--shell", str(window_id)).splitlines():
        key, _, value = line.partition("=")
        values[key] = value
    try:
        return int(values["X"]), int(values["Y"]), int(values["WIDTH"]), int(values["HEIGHT"])
    except (KeyError, ValueError) as e:
        raise XdoError(f"getwindowgeometry: unexpected output {values!r}") from e


def find_firefox_window(x, y):
    """スクリーン座標 (x, y) を含む Firefox のウィンドウを返す（なければ None）。
    Firefox のウィンドウが複数あっても、ボタンのある1枚を特定するために座標を使う。"""
    ids = []
    for query in (("--pid", str(os.getppid())), ("--class", "firefox")):
        try:
            ids = [int(w) for w in xdo("search", "--onlyvisible", *query).split()]
        except (XdoError, ValueError):
            ids = []
        if ids:
            break
    best, best_area = None, 0
    for wid in ids:
        if not is_firefox_window(wid):
            continue
        try:
            wx, wy, ww, wh = window_geometry(wid)
        except XdoError:
            continue
        # ツールチップ等の小さいポップアップではなく本体を選ぶため、含むもののうち最大のもの
        if wx <= x < wx + ww and wy <= y < wy + wh and ww * wh > best_area:
            best, best_area = wid, ww * wh
    return best


def activate_and_wait(window_id, timeout=0.5):
    """ウィンドウをアクティブにし、実際にアクティブになるまで待つ。
    windowactivate --sync は戻ってこないことがあるので使わず、自前でポーリングする。"""
    xdo("windowactivate", str(window_id))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if active_window() == window_id:
            return True
        time.sleep(0.02)
    return False


def press_enter(x, y):
    """content.js 側でスキップボタンにフォーカス済みの Firefox ウィンドウへ Enter を送る。
    マウスは一切動かさない。XTest のキー入力はフォーカスのあるウィンドウにしか届かないので、
    作業中のウィンドウがある場合は一時的に Firefox をアクティブにし、送信後に元へ戻す。"""
    target = find_firefox_window(x, y)
    if target is None:
        return "skipped: firefox window not found"
    orig_active = active_window()
    switched = orig_active != target
    try:
        if switched and not activate_and_wait(target):
            return f"skipped: could not activate firefox ({target})"
        time.sleep(random.randint(20, 60) / 1000)
        # 直前にもう一度確認（作業中のウィンドウに Enter を送らないため）
        if active_window() != target:
            return "skipped: firefox lost focus"
        xdo("key", "Return")
        return "pressed"
    finally:
        if switched and orig_active is not None:
            try:
                xdo("windowactivate", str(orig_active))
            except XdoError as e:
                log("refocus failed:", e)


def main():
    if not XDOTOOL:
        log("xdotool not found")
        send_message({"status": "error", "detail": "xdotool not found"})
        return
    if not os.environ.get("DISPLAY"):
        log("DISPLAY not set")
    log("host started, ppid =", os.getppid())

    while True:
        try:
            msg = read_message()
        except BadMessage as e:
            log("bad message:", e)
            continue
        if msg is None:
            break
        if not isinstance(msg, dict) or msg.get("type") != "press":
            continue
        try:
            x, y = int(msg["x"]), int(msg["y"])
        except (KeyError, TypeError, ValueError):
            reply = {"status": "error", "detail": "bad coords"}
        else:
            try:
                result = press_enter(x, y)
            except XdoError as e:
                result = f"error: {e}"
            log(f"press({x},{y}) -> {result}")
            reply = {"status": result, "x": x, "y": y}
        try:
            send_message(reply)
        except (BrokenPipeError, OSError):
            # Firefox 側が閉じた
            break


if __name__ == "__main__":
    main()
