"""通过 Chrome DevTools Protocol 从 Windows 上正在运行的 Chrome 拉 weibo.com 的 cookies,
写到 ``.weibo-cookie.<account>`` 供 main.py 使用。

为什么用 CDP 而不是直接读 SQLite:
    Chrome 用 ``FileShare.None`` 排他锁 Cookies 数据库,只要 Chrome 在跑就读不出来;
    且 Chrome 127+ 的 App-Bound Encryption 让纯 Python 解密走不通。
    CDP 是 Chrome 主动开放的接口,不受锁影响,返回的 cookie 已是明文。

启动 Chrome 时需要加调试端口参数(9000-9999 段常被 VS Code 扩展占用,选高端口):
    chrome.exe --remote-debugging-port=28765 --remote-allow-origins=*

简单做法:把 PC 上 Chrome 桌面快捷方式的"目标"改成上面这行(保留原有 user-data-dir
不动,正常浏览不受影响)。

WSL 中可通过 ``localhost`` 或 ``127.0.0.1`` 访问 Windows 上的端口(WSL2 默认有
localhost 转发)。

运行方式:
    uv run python scripts/sync_chrome_cookie.py --account mokez

cron 示例(每天 7:00 同步,8:00 签到):
    0 7 * * * cd /home/bozheng/python_project/weibo-auto-sign && \\
        uv run python scripts/sync_chrome_cookie.py --account mokez
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys
from pathlib import Path

import requests
import websocket

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def windows_host_from_wsl() -> str:
    """获取 Windows host 在 WSL 里的访问地址。

    WSL2 默认 localhost 自动转发,localhost / 127.0.0.1 都行。
    某些 networkingMode=mirrored 下也通。
    """
    return "127.0.0.1"


def fetch_cookies_via_cdp(host: str, port: int, domain: str) -> list[dict]:
    """通过 CDP 拿到指定 domain 的 cookies。"""
    base = f"http://{host}:{port}"
    try:
        targets = requests.get(f"{base}/json", timeout=5).json()
    except Exception as e:
        raise RuntimeError(
            f"无法连接到 Chrome 调试端口 {base} ({e})。"
            "确认 Chrome 启动时带了 --remote-debugging-port=9222 参数。"
        ) from e

    pages = [t for t in targets if t.get("type") == "page"]
    if not pages:
        raise RuntimeError("Chrome 没有任何打开的页面 (CDP 看不到 page target)")

    ws_url = pages[0]["webSocketDebuggerUrl"]
    ws = websocket.create_connection(ws_url, timeout=10)
    try:
        ws.send(json.dumps({"id": 1, "method": "Network.getAllCookies"}))
        resp = json.loads(ws.recv())
    finally:
        ws.close()

    if "result" not in resp:
        raise RuntimeError(f"CDP 响应异常: {resp}")

    all_cookies = resp["result"]["cookies"]
    return [c for c in all_cookies if domain in c.get("domain", "")]


def main() -> None:
    parser = argparse.ArgumentParser(description="通过 CDP 从 Chrome 同步 weibo cookies")
    parser.add_argument("--account", required=True,
                        help="accounts.toml 中账号 name,决定输出文件 .weibo-cookie.<name>")
    parser.add_argument("--host", default=windows_host_from_wsl(),
                        help="Chrome 所在 host (默认 127.0.0.1,WSL2 一般可直接通)")
    parser.add_argument("--port", type=int, default=28765, help="Chrome 调试端口")
    parser.add_argument("--domain", default="weibo.com", help="按域名过滤")
    parser.add_argument("--out-dir", default=str(PROJECT_ROOT))
    args = parser.parse_args()

    print(f"📡 连接 Chrome CDP {args.host}:{args.port}...")
    cookies = fetch_cookies_via_cdp(args.host, args.port, args.domain)
    if not cookies:
        print(f"❌ 没找到 {args.domain} 的 cookie,Chrome 是不是没登录微博?", file=sys.stderr)
        sys.exit(1)

    # 同名 cookie 不同 domain 时取末尾(覆盖),保证 weibo.com 的优先
    merged: dict[str, str] = {}
    for c in cookies:
        merged[c["name"]] = c["value"]

    cookie_str = "; ".join(f"{k}={v}" for k, v in merged.items())

    out_path = Path(args.out_dir) / f".weibo-cookie.{args.account}"
    out_path.write_text(cookie_str, encoding="utf-8")
    try:
        os.chmod(out_path, 0o600)
    except OSError:
        pass

    sub = merged.get("SUB", "")
    print(f"✅ 写入 {out_path} ({len(merged)} 个 cookie, SUB={sub[:8]}...)")
    print(f"   字段: {sorted(merged.keys())}")


if __name__ == "__main__":
    main()
