# 发布到 GitHub Pages / 分享说明（v19 · 浏览器内完整版）

v19 起，**GitHub Pages 上玩到的是完整游戏**，不再用精简 3v3 试玩：

| 内容 | 位置 | GitHub Pages |
| --- | --- | --- |
| **完整游戏**：64 个 Python AI、12 车型、17 技能、5v5 实时手操、排位、靶场、AI 推演、大战场、吃鸡、玩家档案/排行榜 | `docs/index.html` + `docs/js/` + `docs/pyodide/` + `docs/game_py.zip` + `docs/static_*.js` | ✅ 纯静态托管；浏览器内通过 **Pyodide（Python 3.14 WebAssembly）** 在 Web Worker 中运行真正的 Python 引擎与 64 个 AI |
| **AI 算法图鉴**（64 份档案、段位阶梯、实现/能力/情境响应、排行榜、深链） | 游戏内「🧠 AI 图鉴」按钮打开**应用内全屏面板**（`docs/ai.html?embed=1`）；`docs/ai.html` 也可直接访问 | ✅ 纯静态；不再新开标签/跳页 |
| 本地 Python 服务端完整版（启动更快、共享 `players.json`、桌面端友好） | `server.py` + `web/` | 无需 Pages；本地运行 |

> 实现方式：GitHub Pages 只能托管静态文件，不能运行 Python 进程。v19 把整套 Python 后端（`server.py` 路由/校验、`engine.py`、64 个 `bots/*.py`、`ranked/players/ai_ladder`、大战场/吃鸡/赛事）打包进 `docs/game_py.zip`，由 Pyodide 在 Web Worker 里执行；`static_shim.js` 拦截页面里的 `/api/*` 请求并转发给 worker，实时对局用 `SharedArrayBuffer` 传输入、worker 流式回传快照。前端（`web/`）与规则/AI 代码**完全复用**，没有另写一套简化引擎。
>
> 静态引擎的协议、SAB 布局、接口矩阵、折中与排查见 [`web/static/INTEGRATION.md`](web/static/INTEGRATION.md)。

---

## 一、从共享目录推送到 GitHub

共享目录里的 `坦克大战` 文件夹（本机映射为 `Z:\坦克大战`）已经是**干净的可提交版本**：不含 `players.json`、`__pycache__`、测试缓存与工作目录。把整个文件夹交给 GitHub 侧即可。

```powershell
cd Z:\坦克大战
git init
git add .
git commit -m "坦克大战 ARMOR DIVISION v19：GitHub Pages 浏览器内完整版（64 AI）+ 应用内 AI 图鉴"
git branch -M main
git remote add origin https://github.com/<你的用户名>/<仓库名>.git
git push -u origin main
```

如果那边已有空仓库，也可以 `git clone` 后把本目录内容复制进去再提交。

> `docs/pyodide/`（12.9 MB）与 `docs/game_py.zip` 必须一起提交；`.gitignore` 已为它们加了例外（默认忽略 `*.zip`）。`audit/`、`docs/preview/` 等按原样提交即可。

## 二、开启 GitHub Pages

1. 打开 GitHub 仓库 → **Settings → Pages**。
2. **Build and deployment → Source** 选 **Deploy from a branch**。
3. **Branch** 选 `main`，目录选 **`/docs`**，点 **Save**。
4. 等 1–2 分钟，访问：
   - `https://<你的用户名>.github.io/<仓库名>/` —— **完整游戏**（首次打开会自动刷新一次以启用跨源隔离，见下）
   - 游戏内点「🧠 AI 图鉴」/主菜单「AI 算法图鉴」→ 应用内全屏图鉴；`.../ai.html` 也可直接访问（独立页/iframe 源）
5. 可选：在 Pages 设置里填 Custom domain；`docs/.nojekyll` 已放置，按纯静态文件发布，不走 Jekyll。

> 仓库名与用户名决定 URL；`docs/` 内资源全部是相对路径，放在任意仓库子路径下都能工作。**不要**把 Pages 源设为仓库根目录（根目录没有 `index.html`，站点是 `docs/`）。

### 首次打开会发生什么？

- **第一次访问会自动刷新一次**：`coi-serviceworker.js` 注册后给页面加上 COOP/COEP 头，使 `crossOriginIsolated=true`、`SharedArrayBuffer` 可用（实时对局输入需要）。刷新由 `sessionStorage` 守护，不会循环。
- 之后浏览器加载 Pyodide 运行时（约 12.9 MB，首次约 3–8 秒，取决于网络；之后走浏览器缓存）并解压 64 个 AI 与引擎；页面顶部显示「算法库扫描中…」，就绪后显示「算法库 64 个（含训练 3）」。
- 单机 AI 推演/大战场/吃鸡/玩家档案在未启用隔离时也能用；只有**实时手操/排位/靶场**需要 `SharedArrayBuffer`。如果浏览器/网络阻止 Service Worker，请刷新或换现代桌面 Chrome/Edge。

## 三、完整版怎么让别人玩

### 方式 A：GitHub Pages（推荐分享）

直接给 `https://<用户名>.github.io/<仓库名>/`。能玩到：

- 64 个 Python AI（与本地/图鉴一致的算法与段位数据）、12 车型、17 技能；
- 5v5 实时手操、5v5 排位（LP/MMR/5 场定级）、木桩靶场（含满能/移动靶/回血动作）；
- 作战室自定义阵容/AI 推演、AI 段位内战；32v32 大战场、吃鸡、循环赛、世界赛；
- 玩家登录/档案/排行榜（数据保存在**当前浏览器 localStorage**，不上传服务器）；
- 游戏内 AI 算法图鉴（64 份档案）。

**浏览器内完整版的边界（如实说明）**：

- 首次加载要下载 ~13 MB Pyodide 运行时；启动约 3–8 秒；之后缓存在浏览器。
- 没有后端，因此**没有跨访客的全局排行榜/共享玩家档案**；玩家名、排位进度、AI 实时段位内战结果保存在当前浏览器 `localStorage`（清缓存即重置）。本地 Python 服务端才有跨人共享的 `players.json`/`ai_rating` 写盘。
- 算力比本地 Python 慢约 2–5 倍：5v5 回放/实时可流畅运行（实时对局由 worker 按真实时间推进）；大战场/吃鸡/世界赛为保留模式，需要等待（8 秒大战场局实测 ~19 秒、12 人吃鸡 8 秒局 ~9 秒、默认世界赛 ~58 秒）；**循环赛在静态版是精简赛制**（少量种子 AI、相邻对手、较短时限，界面有说明），不是全量 61 人两两 45 秒。
- 手机浏览器可打开，但 Pyodide 对内存/性能要求较高，推荐桌面 Chrome/Edge。

### 方式 B：本地 Python 服务端（最快，完整写盘）

```powershell
cd Z:\坦克大战
python -X utf8 launch_game.py     # 自动找 8765~8769 空闲端口并打开浏览器（或双击 启动.bat）
# 或：python -X utf8 server.py     # 默认 http://127.0.0.1:8765
```

本地版与静态版共用同一套 `web/` 前端、引擎与 64 AI、同一份 ranks/ai_rating 数据；本地版启动快、无 13 MB 运行时下载、实时最稳，并共享写盘 `players.json`/`ai_ranks.json`。若想公网提供本地版，可把整个仓库部署到支持 Python 的云主机/容器（Render、Railway、Fly.io、VPS），启动 `server.py` 即可（前端默认请求同源 `/api/*`，需要服务端同时提供 `web/`）。

## 四、更新 AI 段位 / 图鉴 / 静态站

```powershell
# 1) 重新评测 64 个 AI 的段位（约 4 分钟；默认 --games 80）
python -B tools/rate_all_ai.py --games 80 --apply

# 如需逐位复现 v18 本轮结果，用评测前快照作起点：
# python -B tools/rate_all_ai.py --games 80 --seed 20261229 --workers 20 --batch 40 --start-ranks tools/ranks_pre_v18.json --apply

# 2) 重新生成 AI 图鉴数据（读取 ranks.json / ai_rating.json）
python -B tools/build_ai_data.py

# 3) 若改过 docs/ai.html，重新派生 web/ai.html（保持两份同步）
python -B tools/derive_web_ai.py

# 4) 若改过 web/（index.html / js / css / static）或图鉴页，重新构建 GitHub Pages 完整站
python -B tools/build_static.py
```

`build_static.py` 会：重写 `web/index.html` 资源路径为 `./`、注入 COI 引导与 `static_shim.js`、复制 `web/css|js`（含 `ai_overlay.js`）、复制 `web/static/*` 运行时、生成 `docs/game_py.zip`（根 `.py` + 64 bots + ranks + 空 `players.json` + `static_bridge.py`）、同步图鉴数据并校验输出。`docs/pyodide/` 为随仓库分发的 Pyodide 314.0.8 运行时（说明见 `docs/pyodide/VERSION.txt`）。

更新数据后提交：

```powershell
git add ranks.json ai_ranks.json ai_rating.json docs/ai_data.js docs/ai_data.json web/ai_data.js docs/ai.html web/ai.html docs/game_py.zip docs/js docs/css docs/index.html
git commit -m "更新 AI 段位/图鉴/静态站"
git push
```

可选：

```powershell
python -B tools/rate_all_ai.py --check-only    # 校验段位文件
python -B tools/build_ai_data.py               # 重建图鉴并打印内容统计
python -B tools/build_static.py --check        # 仅检查/校验静态输出
python -B tests/test_core.py                   # 核心回归测试（约 7 秒）
```

## 五、隐私与体积

- `players.json`（本地玩家名/战绩）在 `.gitignore` 中，不会上传；`docs/game_py.zip` 里的 `players.json` 是空 `{}`。克隆/访问后首次游玩自动重建（静态版存 localStorage）。
- `_v18_work/`、`__pycache__/`、`.playwright-cli/`、`node_modules/` 等工作产物均已忽略。
- 推荐提交体量（151 文件 · 约 23.1 MB）：根 `.py`（12,835 行）+ 64 AI（14,754 行）+ 64 份图鉴档案（51,128 字）+ 完整前端（14,539 行）+ 静态桥接（1,821 行）+ 工具/测试/留档 + `docs/`（20.2 MB：Pyodide 12.9 MB + 8 张预览图约 5.5 MB + 页面/数据/游戏 zip 约 1.7 MB）。
- GitHub Pages 限制：站点 ≤ 1 GB、月带宽软限 100 GB、每小时约 10 次构建；本站约 20 MB，远低于限制。

## 六、常见问题

**Q：GitHub Pages 上点「快速实战」能玩完整 5v5 吗？**
能。页面会用 Pyodide 运行真正的 Python 引擎和 64 个 AI；载入完成后右上角显示「算法库 64 个（含训练 3）」。如果显示“实时对局需要跨源隔离”，刷新一次即可（首次访问会自动刷新启用 Service Worker）。

**Q：为什么第一次打开会闪一下/刷新一次？**
`coi-serviceworker.js` 需要先安装并接管页面，才能给页面加 COOP/COEP、启用 `SharedArrayBuffer`（实时手操输入）。只会刷新一次，后续访问不再刷新。

**Q：GitHub Pages 版和本地版 AI/段位一样吗？**
一样。两者共用同一套 `bots/`、引擎、规则和 `ranks.json`/`ai_rating.json`；图鉴数据也由同一份 `ai_data.js` 生成。区别是静态版在浏览器内算、数据存 localStorage；本地版由 Python 服务端算、共享写盘。

**Q：我的玩家档案/排位进度在哪里？**
静态版：当前浏览器 `localStorage`（按浏览器/设备隔离，清缓存会重置；`docs/game_py.zip` 的 `players.json` 为空）。本地版：仓库根 `players.json`（已 gitignore，不会上传）。

**Q：本地版打完「AI 段位内战」后 ranks 变了怎么办？**
本地版按 `ai_ladder` 规则实时结算并写回 `ai_ranks.json`/`ranks.json`，这是预期玩法；静态版只写当前浏览器 `localStorage`。要回到 v18 快照，用 `audit/v18_ranks_final.json` 与 `audit/v18_ai_ranks_final.json` 覆盖根目录同名文件（或重跑 `tools/rate_all_ai.py --apply`）；`python -B tools/rate_all_ai.py --check-only` 可校验快照一致性。

**Q：AI 图鉴为什么点开不跳新页面？**
v19 改成**应用内全屏面板**（顶栏/主菜单按钮 → 浮层内嵌图鉴），不再 `target=_blank`；关闭后游戏/回放状态保持不变。`docs/ai.html` 仍可直接访问，也是面板的 iframe 源。

**Q：怎么加新 AI？**
把 `.py` 放进 `bots/`（可复制 `bots/_template.py`），提供 `NAME/TAG/DESC/COLOR` 与 `TankAI`；刷新/重启后自动扫描。新 AI 还应在 `tools/ai_profiles.py` 补充图鉴档案，重跑 `tools/rate_all_ai.py --apply`、`tools/build_ai_data.py`、`tools/build_static.py`（静态版 `game_py.zip` 由构建脚本重新打包）。

**Q：段位是什么口径？**
见 `README.md` 的「AI 段位评测」与 `ai_rating.json`；口径为 5v5 排位模拟（`ranked.py` 规则）+ 按最终 LP 排序的固定名额定段（王者 4 / 大师 5 / 钻石 8 / 铂金 10 / 黄金 11 / 白银 11 / 青铜 9）；3 个「巅峰」保留 3v3 选拔赛规则，不随普通重评变更。
