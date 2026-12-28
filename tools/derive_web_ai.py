# -*- coding: utf-8 -*-
"""从 docs/ai.html 派生 web/ai.html（只做本地完整版差异替换，避免两份漂移）。"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = os.path.join(ROOT, "docs", "ai.html")
dst = os.path.join(ROOT, "web", "ai.html")

text = io.open(src, encoding="utf-8").read()
subs = [
    ('<html lang="zh-CN" data-flavor="docs">', '<html lang="zh-CN" data-flavor="web">'),
    ('<title>AI 算法图鉴 · 坦克大战 ARMOR DIVISION</title>', '<title>AI 算法图鉴 · 坦克大战 ARMOR DIVISION（本地完整版）</title>'),
    ('<meta name="description" content="坦克大战 64 个 Python AI 的算法图鉴：怎么实现、能干什么、面对什么情况会怎么响应；含段位阶梯、能力检索、排行榜与完整档案。">',
     '<meta name="description" content="坦克大战本地完整版：64 个 Python AI 的算法图鉴——怎么实现、能干什么、面对什么情况会怎么响应；含段位阶梯、能力检索、排行榜与完整档案。">'),
    ('<span class="edition-pill">GITHUB PAGES · 完整版</span>', '<span class="edition-pill">LOCAL · 本地完整版</span>'),
    ('<a class="brand" href="./index.html" data-back-game title="返回坦克大战">', '<a class="brand" href="/" data-back-game title="返回作战室（本地完整版）">'),
    ('<a class="btn ghost" id="backGame" href="./index.html" data-back-game title="返回坦克大战（完整版）">🎮 返回游戏</a>', '<a class="btn ghost" id="backGame" href="/" data-back-game title="返回作战室（本地完整版）">🎮 返回游戏</a>'),
    ('<a class="btn ghost" href="./index.html" data-back-game>🎮 返回游戏</a>', '<a class="btn ghost" href="/" data-back-game>🎮 返回游戏</a>'),
    ('<a class="btn ghost small" href="./index.html" data-back-game>🎮 返回坦克大战（完整版）</a>', '<a class="btn ghost small" href="/" data-back-game>🎮 返回作战室</a>'),
    ('<div class="note"><span class="note-ico" aria-hidden="true">ⓘ</span><div><b>64 个 Python AI 的算法图鉴</b>；GitHub Pages 版通过 Pyodide 在浏览器内运行<b>完整游戏</b>（64 AI / 12 车型 / 5v5 实时 / 排位 / 大战场 / 吃鸡），本地 Python 服务端同样可用。本页为静态图鉴，段位、LP 与战绩来自完整版 v18 评测榜单。</div></div>',
     '<div class="note"><span class="note-ico" aria-hidden="true">ⓘ</span><div><b>64 个 Python AI 的算法图鉴</b>；当前为<b>本地完整版</b>（Python 服务端，启动更快、共享写盘）；GitHub Pages 版通过 Pyodide 在浏览器内运行同一套完整游戏（64 AI / 12 车型 / 5v5 实时 / 排位 / 大战场 / 吃鸡）。本页为静态图鉴，段位、LP 与战绩来自完整版 v18 评测榜单。</div></div>'),
    ('<div class="foot-note">本页为自包含静态页面，无任何外部依赖；数据由 <code>tools/build_ai_data.py</code> 生成到同目录 <code>ai_data.js</code>（<code>window.AI_CATALOG</code>）。段位 / LP / 战绩来自完整版 64 AI 评测榜单；GitHub Pages 版在浏览器内通过 Pyodide 运行完整引擎与 64 个 Python AI（首次加载运行时约 3–8 秒），本地 Python 服务端启动更快。</div>',
     '<div class="foot-note">本页为自包含静态页面，无任何外部依赖；数据由 <code>tools/build_ai_data.py</code> 生成到同目录 <code>ai_data.js</code>（<code>window.AI_CATALOG</code>），由 <code>server.py</code> 的 /web/ 静态路由提供。段位 / LP / 战绩来自完整版 64 AI 评测榜单；当前为本地完整版（5v5 / 64 AI），GitHub Pages 版在浏览器内通过 Pyodide 运行同一套完整引擎与 64 个 Python AI（首次加载运行时约 3–8 秒）。</div>'),
    ('请确认它与本页放在同一目录；GitHub Pages 请确认 <code>docs/ai_data.js</code> 已随仓库发布；本地完整版请先运行 <code>python server.py</code>，再访问 <code>http://127.0.0.1:8765/web/ai.html</code>。',
     '请确认它与本页放在同一目录；GitHub Pages 请确认 <code>docs/ai_data.js</code> 已随仓库发布；本地完整版请先运行 <code>python server.py</code>（或 <code>启动.bat</code>），再访问 <code>http://127.0.0.1:8765/web/ai.html</code>。'),
]
for old, new in subs:
    n = text.count(old)
    if n != 1:
        print("WARN count=%d for: %s" % (n, old[:70]))
    text = text.replace(old, new)

# docs → web 的 “返回 30 秒宣传片” 字样不应残留
leftovers = [x for x in ["GITHUB PAGES · 完整版", "返回 30 秒宣传片", 'href="./index.html"'] if x in text]
if leftovers:
    print("WARN leftovers:", leftovers)

io.open(dst, "w", encoding="utf-8", newline="\n").write(text)
print("wrote", dst, len(text), "chars")
