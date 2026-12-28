# 坦克大战 · ARMOR DIVISION

本地零依赖 Web 战术坦克竞技场：支持**玩家实时手操（WASD + 鼠标瞄准 + Q/E 技能 + 空格大招）**与 **64 款 AI 算法推演/对战**，内置 12 款差异化装甲车型、17 种技能、5v5 排位（LP/MMR/定级）、靶场训练、AI 段位内战、世界赛/循环赛，以及保留的 32v32 大战场与吃鸡模式。

> **v19 更新**：① **GitHub Pages 升级为「完整游戏」**——不再用精简 3v3，而是通过 Pyodide（Python 3.14 WebAssembly）在浏览器 Web Worker 内运行**真正的 Python 引擎与 64 个 AI**：5v5 实时手操、排位、靶场、AI 推演、大战场、吃鸡、玩家档案/排行榜、AI 图鉴全部可用，仍然零后端；② **AI 算法图鉴改为应用内全屏面板**——点「AI 图鉴」不再跳新页面/新标签，关闭后游戏或回放状态保持不变；③ v18 的 64 AI 段位重评与 64 份图鉴档案全部保留；④ 本地 Python 服务端继续保留（启动更快、共享写盘）。

---

## 🌐 在线访问（GitHub Pages · 完整游戏）

推送仓库并开启 Pages（`main` 分支 `/docs` 目录）后：

| 地址 | 内容 |
| --- | --- |
| `https://<用户名>.github.io/<仓库名>/` | **完整游戏**：64 个 Python AI、12 车型、17 技能、5v5 实时手操、5v5 排位、靶场、AI 推演、段位内战、32v32 大战场、吃鸡、循环赛、世界赛、玩家登录/档案/排行榜 |
| 游戏内「🧠 AI 图鉴」/ 主菜单「AI 算法图鉴」 | **AI 算法图鉴**：64 份档案、段位阶梯、能力/情境检索、排行榜、深链——**应用内全屏面板**，不新开标签/不跳页 |
| `https://<用户名>.github.io/<仓库名>/ai.html` | 图鉴独立页（也是应用内面板的 iframe 源/直链备用；正常从游戏内打开即可） |

> **首次访问会自动刷新一次**：`coi-serviceworker.js` 启用跨源隔离（COOP/COEP → `crossOriginIsolated` + `SharedArrayBuffer`），实时手操/排位/靶场需要它；刷新有 `sessionStorage` 守护，不会循环。随后加载 Pyodide 运行时（约 12.9 MB，首次约 3–8 秒；之后走浏览器缓存），顶部显示「算法库 64 个（含训练 3）」即可开玩。详见 [`GITHUB_PAGES.md`](GITHUB_PAGES.md)。

本地完整版启动后仍是 `http://127.0.0.1:8765`；AI 图鉴在游戏内打开（`/web/ai.html?embed=1` 是 iframe 源），独立页 `/web/ai.html` 也可直接访问。

### 预览

| GitHub Pages 完整版主菜单（浏览器内 Pyodide 引擎） | 应用内 AI 图鉴面板（不跳页） |
|---|---|
| ![完整版主菜单](docs/preview/full-game-home.png) | ![应用内 AI 图鉴](docs/preview/ai-inapp.png) |

| AI 算法图鉴首页（64 份档案 / 段位阶梯 / 筛选） | 图鉴名录：卡片 / 类别 / 搜索 / 排序 |
|---|---|
| ![AI 算法图鉴](docs/preview/ai-codex.png) | ![图鉴名录](docs/preview/ai-catalog.png) |

| 单份档案：怎么实现 / 能干什么 / 情境响应 | 排行榜视图（排名 / 段位 / LP / 胜率） |
|---|---|
| ![AI 档案详情](docs/preview/ai-detail.png) | ![排行榜](docs/preview/ai-board.png) |

| GitHub Pages 完整版 5v5 实时手操 | GitHub Pages 完整版 AI 推演回放 |
|---|---|
| ![5v5 实时](docs/preview/pyodide-live.png) | ![AI 推演回放](docs/preview/pyodide-replay.png) |

---

## ⚙️ GitHub Pages 完整版是怎么跑起来的

GitHub Pages 只能托管静态文件，不能运行 Python 进程。v19 的解法是**把真实 Python 后端搬进浏览器**：

```text
GitHub Pages (静态)
├── index.html                 完整版游戏页面（web/index.html 构建；/web/ → ./）
├── js/ css/                   完整版前端（app.js / render3d.js / … / ai_overlay.js）
├── pyodide/                   Pyodide 314.0.8（Python 3.14 wasm，12.9 MB）
├── game_py.zip                server.py / engine.py / armor*.py / 64 bots / ranked / players /
│                              ai_ladder / bigbattle / royale / static_bridge.py（约 0.36 MB）
├── static_worker.js           Web Worker：加载 Pyodide → 解压 /game → 跑桥接；实时对局流式推快照
├── static_shim.js             主线程：拦截 /api/* → Worker；实时 SAB 输入 + 状态缓冲；localStorage 持久化
├── coi-serviceworker.js       跨源隔离（first-visit 自动刷新一次；启用 SharedArrayBuffer）
├── ai.html                    AI 图鉴（应用内面板 iframe 源/独立页）
├── ai_data.js / preview/      64 份档案数据、预览图
└── .nojekyll
```

- **普通接口**（`/api/config`、`/api/bots`、`/api/match`、`/api/bigbattle`、`/api/royale`、`/api/tournament`、`/api/worlds`、玩家/排位/排行榜）由 `static_bridge.py` 复用 `server.Handler` 的校验与结算逻辑；前端仍是同一份 `app.js`，无简化重写。
- **实时对局**（5v5 手操/排位/靶场）：Worker 内阻塞运行 `engine.run_match(pace=True, on_tick=…)`，每 tick 用 `postMessage` 推快照；主线程通过 `SharedArrayBuffer` 写输入（移动/瞄准/开火/技能/训练动作/停止），并按真实时间推进。无 `threading` 依赖（Pyodide 无 pthread）。
- **持久化**：`players.json`、`ai_ranks.json`、`ranks.json` 由 Worker 回传、主线程存 `localStorage`，刷新/关闭后恢复；`docs/game_py.zip` 内 `players.json` 为空，不带上本机隐私。
- **AI 图鉴面板**：`web/js/ai_overlay.js` 在游戏内创建全屏 overlay，内嵌 `ai.html?embed=1`；打开时隔离游戏输入/滚动，关闭恢复焦点与游戏状态；`docs/ai.html` 不再被入口跳转。
- **静态版与本地版共用**：同一套 `bots/`、引擎、规则、`ranks.json`/`ai_rating.json` 和 `ai_data.js`。区别只在“在哪算、存档在哪”：静态版在浏览器 worker 内算、存 localStorage；本地版由 Python 服务端算、共享写盘 `players.json`。

### 浏览器内完整版的速度与边界（实测）

| 项目 | 实测 / 说明 |
| --- | --- |
| 首次加载 | Pyodide 就绪约 1.7–2.7 s（本地回环），整页可玩约 4–5 s；需下载约 12.9 MB 运行时（首次） |
| 5v5 联合作战（10 AI，22 s 模拟） | 约 4.4 s（约 4.7× 实时；实时对局按真实时间推进，操作跟手） |
| 5v5 经典（10 AI，30 s 上限） | 约 1.5–3.8 s；4v4 预设回放加载约 2–3 s |
| 32v32 大战场（8 s 局） | 约 19 s（完整 32v32；UI 不冻结，等待加载） |
| 吃鸡（12 人 small，8 s 局） | 约 9 s；默认 24 人/大地图会更久 |
| 世界赛（默认 16 队） | 约 58 s（31 场串行） |
| 循环赛 | 静态版为**精简赛制**：从 8 段位邀请 12 台种子 AI 单循环、每对最多 2 场、单局 ≤12 s，约 16 s 完成（本地版仍是 61 台全量两两）；界面/返回字段有 `static_note` 说明 |
| 实时输入 | SAB 生效：实测 D 键移动玩家坦克、鼠标开火 `shots=1`、技能、训练动作、停止结算全部正常 |

**边界（如实说明）**：

- 静态版**没有后端**：没有跨访客的全局排行榜/共享账号/多人联机；玩家名、排位进度、AI 实时段位内战结果都在**当前浏览器 localStorage**，清缓存即重置；换设备不继承。
- 首次访问会自动刷新一次（COI/SW）；若浏览器禁用 Service Worker/`SharedArrayBuffer`，AI 推演/大战场/吃鸡/玩家档案仍可用，但实时手操/排位/靶场会提示不可用（建议桌面 Chrome/Edge）。
- 手机可打开，但 Pyodide 对内存/性能要求高，强烈建议桌面端；大战场/吃鸡/世界赛等待较久属正常。
- 本地 Python 服务端仍是启动最快、实时最稳、跨人共享写盘的方式（见下）。

---

## 🧠 AI 算法图鉴（应用内面板）

**64 个 AI，6 大来源，8 个段位，每个都有独立档案：**

- **GPT 初代 12**：`gpt_tactics.Basic / Field / Squad` 三层；从直瞄追敌到 3/4/3 分组协作、发布集火、16 方向弹道躲弹。
- **GPT 二代 12**：共享 `gpt_v2.Driver`，各自实现 `priority` 目标评分（反压/截击/拆墙/补给/护卫/补枪/炮台/鹰眼/游骑追猎/弹弓折射/指挥协击/救援拦截）。
- **V3 三代 12（v18 新增）**：共享 `v3_tactics.V3Driver`，`role 0–11`：低/中/高三档 + 每车 `score_target` 特化——冲锋兵、哨兵、拾荒手、齐射炮、拉扯手、破壁者、补刀手、盾卫者、天穹狙、镜面师、铁三角、幽影刺。
- **经典算法 24**：18 个参数化新锐（同一 v2 内核，不同 `P` 参数档）+ 6 个机制专精（弹射/爆破/伏击/护卫/拾荒/指挥）。
- **残响 1**：独立诱饵残局 AI（卖破绽引敌、反打装填、残局收人头）。
- **训练人机 3**：简单/中等/困难陪练，固定青铜，不参加选拔。

**每份档案包含：**

1. **怎么实现**（3–4 条）：实际代码机制、关键参数/阈值、与同族其他 AI 的区别；
2. **能干什么**（3–5 条能力）；
3. **面对什么 → 怎么响应**（4–5 条触发条件 → 行为）；
4. 优势 / 短板 / 一句话签名 / 源码文件与行数 / 关键证据（函数、常量、文件名）；
5. 段位、LP/MMR、排名、胜率、战绩（来自 v18 全量评测）。

**打开方式与界面能力**：在完整版顶栏「🧠 AI 图鉴」/ 主菜单「AI 算法图鉴」点击，**应用内全屏面板**直接打开（不新开标签、不跳页；Esc 先关详情再关面板；关闭后游戏/回放不重置、焦点回到战场）。面板内支持：段位阶梯筛选、6 类来源筛选、全文搜索（名字/TAG/能力/实现/情境响应）、排序（段位/LP/排名/名称/难度）、卡片 / 排行榜双视图、详情抽屉、`#ai=ID` 深链、上下位切换、移动端适配、空/损坏数据降级提示。

**内容量**：64 份档案、正文 **51,128 字**（含 desc 等字段共 52,437 字；平均 798.9 字/篇，最短 464、最长 1,060）；**236 条实现要点**、**320 条能力**、**314 条情境响应**；21 个术语、14 个家族、12 个 V3 role、55 条源码事实校验（`SOURCE_CHECKS`）。数据：`docs/ai_data.js`（230 KB，`window.AI_CATALOG`）；生成：`python -B tools/build_ai_data.py`（内容在 `tools/ai_profiles.py`）。

---

## 🏆 AI 段位评测（v18 全量重评；静态/本地共用）

### 口径（可复现）

- **规则**：`ranked.py` 现有 5v5 排位规则（LP=20±0.08×(MMR−LP) clamp[10,32]；MMR 胜 +20/4 连胜 +30，负 −20/4 连败 −30/10 连败 −50；连胜/连败跨档匹配；按段位地图：青铜/白银 24×16、黄金/铂金 30×20、钻石/大师 40×26、王者/巅峰 48×30；90 秒；战术重炮·迷雾·高地·自动选车；`--start-gap 0`）。
- **样本**：61 个常规 AI 每人 **80 场** = 4,880 seat / **488 局** 5v5；seed `20261229`；20 进程、batch 40；模拟耗时 **238.2 秒**。
- **起点**：非 V3 用评测前段位；12 个 V3 按 role 设临时起点（0–3 白银 / 4–7 黄金 / 8–11 钻石），并先写入 `ranks.json` 让 `armor_ai` 行为档位与匹配段位一致；评测后按最终结果覆盖。3 个训练人机不参赛。
- **定段**：保留现有 **3 个巅峰**（GPT-救援 / GPT-破阵 / GPT-统筹；3v3 选拔赛前三，本轮不重选、不参与排序）；其余 58 个常规 AI 按最终 LP 降序→胜场降序→id，依次 **王者 4 / 大师 5 / 钻石 8 / 铂金 10 / 黄金 11 / 白银 11 / 青铜 9**；3 个训练固定青铜。
- **结果**：**巅峰 3 / 王者 4 / 大师 5 / 钻石 8 / 铂金 10 / 黄金 11 / 白银 11 / 青铜 12 = 64**；旧→新：升 12 / 降 17 / 不变 32 / 新定级 3。评测前后完整报告见 [`ai_rating.json`](ai_rating.json)，数据：`ranks.json`、`ai_ranks.json`、`ai_rating.json`、`docs/ai_data.js`（全部来自同一轮结果）。

### 榜首 Top 12

| 名次 | AI | 段位 | LP | 战绩 |
|---|---|---|---|---|
| 1 | GPT-破阵 | 巅峰 | 696 | 40–40 |
| 2 | GPT-统筹 | 巅峰 | 804 | 42–38 |
| 3 | GPT-救援 | 巅峰 | 804 | 42–38 |
| 4 | GPT-反压 | 王者 | 834 | 49–31 |
| 5 | GPT-护卫哨 | 王者 | 814 | 44–36 |
| 6 | GPT-救援拦截 | 王者 | 738 | 42–38 |
| 7 | GPT-指挥协击 | 王者 | 654 | 41–39 |
| 8 | GPT-侧袭 | 大师 | 634 | 42–38 |
| 9 | 铁壁 | 大师 | 616 | 45–35 |
| 10 | 壁垒 | 大师 | 604 | 42–38 |
| 11 | 爆破手 | 大师 | 575 | 43–37 |
| 12 | **V3-幽影刺（新）** | **大师** | 564 | 43–37 |

### 12 个新 V3 的段位（全部定级）

| AI | 定位 | 段位 | 排名 | LP | 战绩 |
|---|---|---|---|---|---|
| V3-幽影刺 | 高级刺客（绕后/残血拉扯） | **大师** | #12 | 564 | 43–37 |
| V3-铁三角 | 高级协击（集火/保排） | 钻石 | #19 | 468 | 41–39 |
| V3-镜面师 | 高级弹射（钢墙折射） | 钻石 | #20 | 464 | 41–39 |
| V3-天穹狙 | 高级狙击（极限距离） | 铂金 | #29 | 304 | 37–43 |
| V3-盾卫者 | 中级保排 | 铂金 | #30 | 287 | 41–39 |
| V3-补刀手 | 中级收割 | 黄金 | #31 | 276 | 41–39 |
| V3-拉扯手 | 中级风筝 | 黄金 | #32 | 254 | 41–39 |
| V3-哨兵 | 低级防守 | 黄金 | #33 | 244 | 43–37 |
| V3-破壁者 | 中级工兵（破砖） | 白银 | #45 | 104 | 37–43 |
| V3-冲锋兵 | 低级突击 | 白银 | #50 | 64 | 38–42 |
| V3-齐射炮 | 低级火力 | 青铜 | #55 | 25 | 37–43 |
| V3-拾荒手 | 低级道具流 | 青铜 | #59 | 0 | 37–43 |

> 复跑（以当前段位为起点）：`python -B tools/rate_all_ai.py --games 80 --apply`；逐位复现本轮：`python -B tools/rate_all_ai.py --games 80 --seed 20261229 --workers 20 --batch 40 --start-ranks tools/ranks_pre_v18.json --apply`（`tools/ranks_pre_v18.json` 为本轮评测前快照）；校验：`python -B tools/rate_all_ai.py --check-only`。重评后重跑 `python -B tools/build_ai_data.py`、`python -B tools/build_static.py` 更新图鉴/静态站。

---

## 🚀 快速启动

### 本地完整版（Python 服务端；最快）

- **Windows**：双击 `启动.bat`；或命令行：
  ```powershell
  python -X utf8 launch_game.py     # 自动寻找 8765~8769 空闲端口并打开浏览器
  python -X utf8 server.py          # 默认 http://127.0.0.1:8765（或 python server.py 9000）
  ```
- 零第三方依赖（Python 3.10+ 标准库 + 现代浏览器）；首次运行生成本地 `players.json`（已 `.gitignore`）。
- 本地打开 AI 图鉴：游戏内点击「🧠 AI 图鉴」；或直接 `http://127.0.0.1:8765/web/ai.html`。

### GitHub Pages 完整版（静态托管；给别人直接玩）

- 仓库推送到 GitHub，Pages 源选 `main` / `/docs`；见 [`GITHUB_PAGES.md`](GITHUB_PAGES.md)。
- 本地预览静态版：
  ```powershell
  python -m http.server 8920 --directory docs   # 打开 http://127.0.0.1:8920/
  ```
  （实时手操所需 COI/SW 在 localhost 下同样生效；首次会自动刷新一次。）
- 重新构建静态站（改过 `web/`、图鉴或段位数据后）：
  ```powershell
  python -B tools/build_static.py
  ```

### 回归测试

```powershell
python -B tests/test_core.py      # 核心引擎/规则/实时/HTTP 回归（10 项，约 7 秒）
```

---

## 🎮 核心玩法

| 模式 | 说明 | GitHub Pages 完整版 |
| --- | --- | --- |
| **联合作战（默认）** | 12 车型 + 17 技能；歼灭、三点争夺、搜打撤、夺旗突袭；迷雾、高地、正面减伤/背面暴击、赏金制、血战时刻、赏金箱 | ✅ |
| **5v5 排位赛** | 玩家 + 4 AI 队友 vs 5 AI；5 场定位、LP/MMR、按段位选图 | ✅（进度存本地浏览器） |
| **AI 段位内战 / 观战** | 64 AI 全库；按段位内战、实时积分与定级、AI 图鉴、全知/A/B 视野、镜头缩放/锁定/跟随 | ✅ |
| **木桩靶场** | 0 甲可重生木桩；DPS/命中率/最高单发；一键满能、移动靶、木桩回血 | ✅ |
| **赛事与扩展** | 16 队 5v5 世界赛、1v1 循环赛；32v32 大战场、吃鸡大逃杀（保留模式） | ✅（循环赛静态精简赛制；其余较慢但可跑） |

**操作**：`W A S D`/方向键移动；鼠标瞄准（准星外圈装填进度）；左键开火；`Q`/`E` 技能；`Space` 终极技能（回放时暂停/播放）；滚轮缩放；点击坦克/HUD 锁定；点击小地图跳转。

---

## 📁 目录结构

```text
tankbattle/
├── server.py / launch_game.py / 启动.bat   # 本地 HTTP 服务、实时会话、启动器
├── engine.py / armor.py / armor_ai.py / armor_tactics.py / armor_micro.py
├── ranked.py / players.py / ai_ladder.py   # 5v5 排位、玩家档案、AI 实时段位内战
├── tankkit.py / gpt_tactics.py / gpt_v2.py / train_tactics.py / v3_tactics.py
├── bigbattle.py / royale.py / royale_ai.py # 32v32 大战场、吃鸡
├── bots/                 # 64 个 AI（61 常规 + 3 训练）+ _template.py
├── web/                  # 完整版前端（本地服务端 & 静态版共用）
│   ├── index.html / ai.html
│   ├── js/ (render3d.js, app.js, hulls2d.js, juice.js, audio.js, ai_data.js, ai_overlay.js)
│   ├── css/ (base.css, theme.css)
│   └── static/           # Pyodide 静态引擎：static_worker.js, static_shim.js, static_bridge.py, coi-serviceworker.js, INTEGRATION.md
├── docs/                 # GitHub Pages 完整版（直接发布此目录）
│   ├── index.html        # 完整游戏（构建自 web/index.html；注入 COI + static_shim）
│   ├── js/ css/          # 完整版前端副本（静态版路径 ./）
│   ├── pyodide/          # Pyodide 314.0.8 运行时（12.9 MB；见 VERSION.txt）
│   ├── game_py.zip       # 根 .py + 64 bots + ranks + static_bridge.py + 空 players.json
│   ├── static_worker.js / static_shim.js / coi-serviceworker.js
│   ├── ai.html           # AI 图鉴（应用内面板 iframe 源/独立页）
│   ├── ai_data.js/.json  # 64 份档案数据
│   └── preview/          # 8 张预览截图
├── tools/                # 离线评测/构建/派生
│   ├── rate_all_ai.py    # v18 全量段位评测（默认 80 场/人，可复现）
│   ├── ranks_pre_v18.json # 本轮评测前段位快照（逐位复现用）
│   ├── rate_bots_ranked.py / peak_cup.py
│   ├── ai_profiles.py    # 64 个 AI 的策展内容 + 源码事实提取
│   ├── build_ai_data.py  # 生成 docs/web 的 ai_data.js|json
│   ├── derive_web_ai.py  # 从 docs/ai.html 派生 web/ai.html
│   └── build_static.py   # 构建 docs/ GitHub Pages 完整版
├── tests/test_core.py    # 核心回归测试
├── ranks.json / ai_ranks.json / ai_rating.json
├── audit/                # v18 评测留档：rating.log / rating_detail.json / tests_core.log / v18 最终 ranks+ai_ranks 快照
├── GITHUB_PAGES.md       # 发布到 GitHub Pages / 隐私 / 更新说明
└── README.md
```

---

## 🧪 验证（v19）

- `python -B tests/test_core.py`：**10/10 通过**（引擎物理、联合作战、实时/HTTP、靶场、排位；约 7 秒）。
- `python -B tools/rate_all_ai.py --check-only`：**通过**——64 个 AI 全有段位、训练 3=青铜、巅峰 3 正确、分布 3/4/5/8/10/11/11/12、ranks/ai_ranks 一致、V3 12 个全在列、Top12 与旧→新表一致。
- **GitHub Pages 完整版浏览器自动化**（Chrome/Playwright，本地 `python -m http.server` 模拟 Pages，普通 HTTP 无 COOP 头）：
  - 主流程 **9/9**：首载 COI 自动刷新 → 64 bots（worker 就绪 1.7–2.7 s）→ AI 图鉴应用内 64 卡/关闭/无新标签 → 4v4 AI 回放 → 5v5 实时（D 键移动 x 80→136、鼠标开火 shots=1、stop→done+result）→ 靶场+满能动作 → 玩家登录/排行榜 → 排位 start→finish→ranked 结算 → 刷新后 localStorage 档案/排位保持；**0 console/page error、0 4xx/5xx**。
  - **GitHub Pages 子路径 `/repo/`** 再跑 9/9 全过（SW/worker/wasm/game_py.zip/iframe/深链全部相对路径）。
  - 大战场（8 s 局 ~19 s）、吃鸡（12 人 8 s 局 ~9 s）、世界赛（默认 ~58 s）、循环赛（12 种子/132 局 ~16 s）均 200 正常返回。
  - 应用内图鉴：本地 141/141（主流程 35、回放+键盘隔离 21、390 宽 13、独立页/embed/file:// 14、失败重试 5、实时 8）；静态 22/22 + 390 8/8；全程 **0 popup、父页 hash/历史不变、关闭后回放不重置**。
- 本地完整版 8765：主菜单/实时 5v5/靶场/回放/AI 图鉴面板正常；`/ai.html?embed=1` 经 302 到 `/web/ai.html?embed=1`，独立页与 embed 均无报错。
- 首载 COI 自动刷新会中止 1 个首轮 worker/Pyodide 请求（`ERR_ABORTED`），属刷新导致，reload 后 0 error（测试中单独归类，不是缺陷）。

---

## 📦 有用内容有多少（v19 量化）

| 类别 | 数量 / 体量 |
|---|---|
| AI 算法源码 | **64 个**（61 常规 + 3 训练；含 12 个新 V3）· **14,754 行** · 551 KB（另有 `_template.py`） |
| AI 算法档案（图鉴） | **64 份** · 正文 51,128 字（含 desc 52,437 字）· 314 条情境响应 · 236 条实现要点 · 320 条能力 · 230 KB 数据 |
| 段位评测数据 | 64 行完整榜单 · 488 局 / 4,880 seat · 80 场/人 · `ai_rating.json` 65 KB；`audit/` 留档 158 KB（含 v18 最终 ranks/ai_ranks 快照） |
| 完整版前端 | `web/` 页面/3D/2D/技能/音效：**14,539 行** · 759 KB；AI 图鉴页+面板+数据：7,983 行 · 377 KB |
| 静态引擎桥接 | `web/static/`：**1,821 行** · 70 KB（Pyodide worker / fetch 垫片 / bridge / COI SW） |
| Python 后端 | 根 18 个 `.py`：**12,835 行** · 581 KB（含本机 server / 全部引擎与 AI 规则） |
| 测试 + 工具 | 7,983 行 · 421 KB（`tests/` + `tools/`；含评测、图鉴生成/派生、静态构建、评测前快照） |
| GitHub Pages 完整站 `docs/` | **20.2 MB**：Pyodide 12.9 MB + 预览图 5.5 MB + 完整前端/图鉴/数据/`game_py.zip` 约 1.7 MB |
| **干净可提交仓库** | **151 个文件 · 约 23.1 MB**（不含 `__pycache__` 1.8 MB 与本地 `players.json` 9 KB）；不含运行时与预览图的源码/内容约 4.7 MB（含静态站前端副本；纯源码/数据约 3 MB） |

> GitHub Pages 限制为站点 ≤1 GB、月带宽软限 100 GB；本站约 20 MB，空间与流量都远低于上限。首个访客主要下载 Pyodide 运行时（约 12.9 MB）与游戏前端（约 1 MB）；预览图只在 README/直接访问时加载。

---

## 添加新 AI / 更新数据

1. 在 `bots/` 放一个 `.py`（可复制 `bots/_template.py`），提供 `NAME/TAG/DESC/COLOR` 与 `TankAI`；刷新／重启后自动扫描。
2. 在 `tools/ai_profiles.py` 补充该 AI 的图鉴档案（实现/能力/情境响应/优劣势），运行 `python -B tools/build_ai_data.py`（会校验 64 个是否齐全；新增后需同步调整分类/数量校验）。
3. 运行 `python -B tools/rate_all_ai.py --games 80 --apply` 重新定段，再 `python -B tools/build_ai_data.py` 重建图鉴数据。
4. 若改了图鉴页：`python -B tools/derive_web_ai.py`；最后 `python -B tools/build_static.py` 重新打包 GitHub Pages（含 `game_py.zip` 的 64 bots 与 `static_bridge.py`）。

## 隐私与限制

- **隐私**：`players.json`（本地玩家名/战绩）在 `.gitignore` 中，不会进 GitHub；`docs/game_py.zip` 里的 `players.json` 为空 `{}`。本地版克隆后首次游玩自动重建；静态版存在浏览器 `localStorage`，不上传、不跨设备。无账号密码、无遥测。
- **GitHub Pages 完整版边界**：浏览器内跑 Python（Pyodide）；首访自动刷新一次启用 SharedArrayBuffer；首次下载约 13 MB、启动约 4–5 秒；没有跨访客全局排行榜/共享账号/多人联机；循环赛为精简赛制、大战场/吃鸡/世界赛较慢；移动端性能有限。需要最快/共享写盘/跨人排行榜时用本地或云主机 Python 服务端。
- **AI 段位**：为离线 80 场/人 5v5 排位模拟 + 按最终 LP 排序的固定名额定段（王者 4 / 大师 5 / 钻石 8 / 铂金 10 / 黄金 11 / 白银 11 / 青铜 9；训练 3 固定青铜）的统计结果，非绝对实力；巅峰 3 沿用了 3v3 选拔赛结果，本轮未重选。样本/参数/明细全部在 `ai_rating.json` 与 `tools/rate_all_ai.py`，可复跑。
- **AI 实时段位内战会动态写盘**：本地版在「AI 段位内战」里打完后会按 `ai_ladder` 规则更新 `ai_ranks.json`/`ranks.json`（属正常玩法）；静态版只写当前浏览器 localStorage，不会影响仓库/他人。若要回到 v18 快照，可用 `audit/v18_ranks_final.json` + `audit/v18_ai_ranks_final.json` 覆盖（或重跑 `tools/rate_all_ai.py --apply`）。
- 本作是纯 Python + Web 的本地项目，无第三方依赖（静态站额外内置 Pyodide 运行时，MPL-2.0）；32v32/吃鸡为保留娱乐模式，不在 5v5 段位评测范围。
