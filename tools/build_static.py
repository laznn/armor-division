# -*- coding: utf-8 -*-
"""构建 GitHub Pages 完整游戏静态站（docs/）。

v19：GitHub Pages 不再用精简 3v3，而是把**完整 Python 游戏**（64 AI / 12 车型 / 17 技能 /
5v5 实时玩家 / 排位 / 靶场 / AI 推演 / 大战场 / 吃鸡 / 玩家档案）通过 Pyodide（Python 3.14
WebAssembly）在浏览器 Web Worker 内运行；前端仍是完整版 web/ 前端，通过 static_shim.js
把 /api/* 透明转到 worker。

输出：
  docs/index.html        完整游戏（由 web/index.html 重写 /web/ → ./ 并注入 COI + static_shim）
  docs/css/ docs/js/     完整版前端（含 ai_overlay.js、ai_data.js）
  docs/static_worker.js  Pyodide worker（由 web/static/ 复制）
  docs/static_shim.js    fetch 垫片 + 实时对局状态机
  docs/coi-serviceworker.js  cross-origin isolation（SharedArrayBuffer）
  docs/game_py.zip       根 .py + bots/ + ranks/ai_ranks + players.json({}) + static_bridge.py
  docs/pyodide/          Pyodide 314.0.8 运行时（12.9 MB；需预先放入，脚本会校验）
  docs/ai.html / ai_data.js / ai_data.json / preview/   图鉴与预览（保持）
  docs/ai_data.js 会与 web/ai_data.js 同步

用法：
  python -B tools/build_static.py            # 构建
  python -B tools/build_static.py --check    # 仅检查所需源文件/输出存在
"""
import argparse
import io
import json
import os
import re
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WEB = os.path.join(ROOT, "web")
STATIC = os.path.join(WEB, "static")
DOCS = os.path.join(ROOT, "docs")
PYODIDE_FILES = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm",
                 "python_stdlib.zip", "pyodide-lock.json"]
STATIC_JS = ["static_worker.js", "static_shim.js", "coi-serviceworker.js"]
COI_LOADER = """<script>
/* v19：GitHub Pages 上启用 cross-origin isolation（SharedArrayBuffer / 实时对局输入）。
   第一次访问会注册 coi-serviceworker 并自动刷新一次；失败则继续以普通模式运行。 */
(function(){
  try {
    if (!crossOriginIsolated && 'serviceWorker' in navigator) {
      navigator.serviceWorker.register('./coi-serviceworker.js').then(function(){
        return navigator.serviceWorker.ready;
      }).then(function(){
        if (!sessionStorage.getItem('coi-reloaded')) {
          sessionStorage.setItem('coi-reloaded', '1');
          location.reload();
        }
      }).catch(function(e){ console.warn('[coi] service worker 不可用，实时对局可能不可用：', e); });
    } else if (crossOriginIsolated) {
      try { sessionStorage.removeItem('coi-reloaded'); } catch(e) {}
    }
  } catch(e) { console.warn('[coi] 初始化失败：', e); }
})();
</script>
"""
SHIM_TAG = '<script src="./static_shim.js"></script>\n'


def read(p):
    return io.open(p, encoding="utf-8").read()


def write(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)


def check_sources(verbose=True):
    missing = []
    for f in ["index.html"]:
        if not os.path.isfile(os.path.join(WEB, f)):
            missing.append("web/" + f)
    for f in STATIC_JS:
        if not os.path.isfile(os.path.join(STATIC, f)):
            missing.append("web/static/" + f)
    if not os.path.isfile(os.path.join(STATIC, "static_bridge.py")):
        missing.append("web/static/static_bridge.py")
    for f in PYODIDE_FILES:
        if not os.path.isfile(os.path.join(DOCS, "pyodide", f)):
            missing.append("docs/pyodide/" + f)
    for d in ["css", "js"]:
        if not os.path.isdir(os.path.join(WEB, d)):
            missing.append("web/" + d + "/")
    if missing:
        raise SystemExit("缺少构建所需文件：\n  - " + "\n  - ".join(missing))
    if verbose:
        print("[check] 源文件齐全（web/index.html、web/static/*、docs/pyodide/*）")


def build_index():
    html = read(os.path.join(WEB, "index.html"))
    orig = html
    # 完整版前端里的绝对 /web/ 资源路径 → 静态站相对 ./（Pages 子路径可用）
    html = html.replace("/web/", "./")
    # 静态版在浏览器内跑完整引擎，不再是"本地"服务端；只改页脚状态文案
    html = html.replace("豪华 3D 渲染 / 本地低延迟战场", "豪华 3D 渲染 / 浏览器内完整引擎")
    # 注入 COI 引导（<head> 内最前）与 static_shim（首个 ./js/ 之前）
    if "<head>" in html:
        html = html.replace("<head>", "<head>\n" + COI_LOADER, 1)
    else:
        html = COI_LOADER + html
    # 在第一个 app 脚本前注入 shim；找不到则放 </body> 前
    m = re.search(r"<script[^>]+src=[\"']\./js/", html)
    if m:
        html = html[:m.start()] + SHIM_TAG + html[m.start():]
    else:
        html = html.replace("</body>", SHIM_TAG + "</body>", 1)
    write(os.path.join(DOCS, "index.html"), html)
    print("[index] docs/index.html：%d 字节（/web/ → ./；注入 COI 引导 + static_shim）" % len(html.encode("utf-8")))
    return orig


def copy_assets():
    # css
    dst_css = os.path.join(DOCS, "css")
    if os.path.isdir(dst_css):
        shutil.rmtree(dst_css)
    shutil.copytree(os.path.join(WEB, "css"), dst_css)
    # js（含 ai_overlay.js / ai_data.js；不含 static/）
    dst_js = os.path.join(DOCS, "js")
    if os.path.isdir(dst_js):
        shutil.rmtree(dst_js)
    shutil.copytree(os.path.join(WEB, "js"), dst_js)
    # render3d.js 运行时会重写页脚状态文案；静态版改为“浏览器内完整引擎”
    r3d = os.path.join(dst_js, "render3d.js")
    if os.path.isfile(r3d):
        s = read(r3d).replace("本地低延迟战场", "浏览器内完整引擎")
        write(r3d, s)
    # 静态运行时文件到 docs 根
    copied = []
    for f in STATIC_JS:
        shutil.copy2(os.path.join(STATIC, f), os.path.join(DOCS, f))
        copied.append(f)
    # 其他 web/static 非 .py 辅助文件（如有）复制到 docs 根
    for f in sorted(os.listdir(STATIC)):
        src = os.path.join(STATIC, f)
        if f == "__pycache__" or f.endswith(".pyc") or f.endswith(".md"):
            continue
        if f.endswith(".py") or f in STATIC_JS or f == "pyodide":
            continue
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(DOCS, f))
            copied.append(f)
        elif os.path.isdir(src):
            dst = os.path.join(DOCS, f)
            if os.path.isdir(dst):
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
            copied.append(f + "/")
    # 图鉴数据同步
    if os.path.isfile(os.path.join(WEB, "ai_data.js")):
        shutil.copy2(os.path.join(WEB, "ai_data.js"), os.path.join(DOCS, "ai_data.js"))
    if os.path.isfile(os.path.join(WEB, "ai_data.json")):
        shutil.copy2(os.path.join(WEB, "ai_data.json"), os.path.join(DOCS, "ai_data.json"))
    print("[assets] css/ js/ 已复制；static 运行时：%s" % ", ".join(copied))


def build_zip():
    out = os.path.join(DOCS, "game_py.zip")
    files = []
    for f in sorted(os.listdir(ROOT)):
        if f.endswith(".py"):
            files.append(f)
    bots_dir = os.path.join(ROOT, "bots")
    for f in sorted(os.listdir(bots_dir)):
        if f.endswith(".py"):
            files.append("bots/" + f)
    for f in ["ranks.json", "ai_ranks.json"]:
        if os.path.isfile(os.path.join(ROOT, f)):
            files.append(f)
    # 静态桥接 python（web/static/*.py 内全部）
    for f in sorted(os.listdir(STATIC)):
        if f.endswith(".py"):
            files.append("__static__/" + f)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in files:
            if rel.startswith("__static__/"):
                src = os.path.join(STATIC, rel.split("/", 1)[1])
                arc = rel.split("/", 1)[1]
            else:
                src = os.path.join(ROOT, rel)
                arc = rel
            z.write(src, arc)
        # 静态站的玩家档案从空白开始（不带上本机 players.json 隐私）
        z.writestr("players.json", "{}")
    print("[zip] docs/game_py.zip：%d 个文件，%.1f KB（含 bots 64、根 .py、ranks/ai_ranks、static_bridge.py、空 players.json）"
          % (len(files) + 1, os.path.getsize(out) / 1024.0))


def verify():
    ok = True
    for f in ["index.html", "static_worker.js", "static_shim.js", "coi-serviceworker.js",
              "game_py.zip", "ai.html", "ai_data.js", "js/app.js", "js/ai_overlay.js",
              "css/base.css", "pyodide/pyodide.mjs", ".nojekyll"]:
        p = os.path.join(DOCS, f)
        if os.path.isfile(p):
            print("  [ok] docs/%-24s %8d B" % (f, os.path.getsize(p)))
        else:
            print("  [MISS] docs/" + f)
            ok = False
    # 核心约束：静态 index 不能再引用 /web/；必须含 static_shim；不能残留 3v3 精简版
    idx = read(os.path.join(DOCS, "index.html"))
    checks = [
        ("no /web/ absolute paths", "/web/" not in idx),
        ("static_shim injected", "static_shim.js" in idx),
        ("coi loader injected", "coi-serviceworker.js" in idx),
        ("ai_overlay loaded", "ai_overlay.js" in idx),
        ("no old 3v3 demo marker", "精简 3v3" not in idx and "30秒宣传片" not in idx),
    ]
    for name, cond in checks:
        print("  [%s] %s" % ("ok" if cond else "FAIL", name))
        ok = ok and cond
    total = 0
    n = 0
    for root, _, fs in os.walk(DOCS):
        if "__pycache__" in root:
            continue
        for f in fs:
            if f.endswith(".pyc"):
                continue
            n += 1
            total += os.path.getsize(os.path.join(root, f))
    print("[docs] %d 个文件，%.2f MB（含 Pyodide 运行时 %.1f MB）" % (n, total / 1048576.0,
          sum(os.path.getsize(os.path.join(DOCS, "pyodide", f)) for f in PYODIDE_FILES) / 1048576.0))
    if not ok:
        raise SystemExit("静态构建校验失败")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只检查源/输出，不构建")
    ap.add_argument("--no-verify", action="store_true")
    args = ap.parse_args()
    check_sources()
    if args.check:
        verify()
        return
    build_index()
    copy_assets()
    build_zip()
    if not args.no_verify:
        verify()


if __name__ == "__main__":
    main()
