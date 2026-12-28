"""复用已加载联合作战的服务，兼容旧版仍在运行的情况。"""
import json
import os
import sys
import threading
import webbrowser
from urllib.request import urlopen

import server
import armor_micro


def compatible(url):
    try:
        with urlopen(url + "/api/armor", timeout=1) as response:
            data = json.load(response)
        with urlopen(url + "/api/config", timeout=1) as response:
            config = json.load(response)
            ladder = config["rank_ladder"]
        return ("游骑" in data["types"] and "屏障" in data["skills"]
                and config.get("ai_ladder_v2") is True
                and config.get("micro_profiles") == {k: list(v) for k,v in zip(armor_micro.TIERS, armor_micro.PROFILES)}
                and any(row["tier"] == "巅峰" and row.get("mix") for row in ladder))
    except (OSError, ValueError, TypeError, KeyError):
        return False


class LocalServer(server.ThreadingHTTPServer):
    allow_reuse_address = False


def main():
    ports = range(8765, 8770)
    show = "--no-browser" not in sys.argv
    available = []
    for port in ports:
        try:
            with LocalServer(("127.0.0.1", port), server.Handler):
                available.append(port)
            continue
        except OSError:
            pass
        url = f"http://127.0.0.1:{port}"
        if compatible(url):
            print(url, flush=True)
            if show:
                webbrowser.open(url)
            return
    os.makedirs(server.BOTS, exist_ok=True)
    for port in available:
        try:
            httpd = LocalServer(("127.0.0.1", port), server.Handler)
        except OSError:
            continue
        with httpd:
            url = f"http://127.0.0.1:{port}"
            print(url, flush=True)
            if show:
                threading.Timer(.3, webbrowser.open, args=(url,)).start()
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                pass
            return
    raise SystemExit("本机端口 8765 至 8769 均被占用，请关闭旧服务后重试。")


if __name__ == "__main__":
    main()
