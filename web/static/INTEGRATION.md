# 静态版（GitHub Pages）集成与运行说明

> 目标：**纯静态 GitHub Pages** 上运行完整游戏（64 AI / 12 车型 / 17 技能 / 5v5 实时玩家 / 排位 / 靶场 /
> AI 推演 / 大战场 32v32 / 吃鸡 / 循环赛 / 世界赛 / 玩家档案 / 排行榜）。
> 做法：Pyodide（Python 3.14 wasm）在 Web Worker 内运行**现有** `engine / armor / ranked / players /
> bigbattle / royale / ai_ladder / server`，主线程 `static_shim.js` 拦截 `/api/*` 透明转发。
> 本地完整版（`python server.py`）**不加载**这些文件，行为不变；未改 `app.js / index.html / 规则 / AI`。

## 1. 文件清单

源码在 `web/static/`；静态站（`docs/`）根目录放置：

| 源码（web/static/） | docs 位置 | 作用 |
| --- | --- | --- |
| `static_bridge.py` | `game_py.zip` 根（**不进 docs 根**） | 在 `/game` 内复用 `server.Handler` + `engine` 等；`handle / prepare / run_live / init / persist` |
| `static_worker.js` | `docs/static_worker.js` | ES module worker：加载 `./pyodide/pyodide.mjs`、解压 `./game_py.zip` 到 `/game`、`import static_bridge`；消息协议；SAB 读函数 |
| `static_shim.js` | `docs/static_shim.js` | 经典脚本（app.js 之前）：安装 `window.fetch`、实时对局状态机、SAB 写入、持久化、诊断 |
| `coi-serviceworker.js` | `docs/coi-serviceworker.js` | 给同源 GET 响应补 COOP/COEP/CORP，启用 `crossOriginIsolated` + `SharedArrayBuffer` |
| `INTEGRATION.md` | 无需打包 | 本说明 |

`docs/` 还需：`pyodide/`（`pyodide.mjs`、`pyodide.asm.mjs`、`pyodide.asm.wasm`、`python_stdlib.zip`、
`pyodide-lock.json`，约 13.5 MB）、`game_py.zip`（根 `.py` + `bots/*.py` + `ranks.json` +
`ai_ranks.json` + `players.json`（**空 `{}`**）+ `static_bridge.py`）、`js/`、`css/`、`ai.html`、`ai_data.js`。

`docs/index.html` 注入（已由 `tools/build_static.py` 完成）：
1. 把 `web/index.html` 中的 `/web/` 路径全部重写为 `./`；
2. `<head>` 放 COI 引导（注册 `./coi-serviceworker.js` → `ready` → 首次 `reload` 一次，
   `sessionStorage['coi-reloaded']` 防循环；`crossOriginIsolated` 后清除标记）；
3. 在 `<script src="./js/app.js"></script>` **之前**注入 `<script src="./static_shim.js"></script>`。

所有运行时路径相对自身 URL（worker 相对 `import.meta.url`，shim 相对 `document.currentScript.src`），
因此放在 GitHub Pages 项目子路径（`https://user.github.io/repo/`）下同样可用（已用 `/tankbattle/` 前缀实测）。

## 2. 启动流程与性能

```
页面 → COI SW 注册 → reload（首次）→ crossOriginIsolated=true
     → shim 创建 module worker，立即 postMessage({type:'init', sab, files})
     → worker: import pyodide.mjs → loadPyodide → 解压 game_py.zip 到 /game → import static_bridge
     → 先回 {type:'armor'}（不等全量 import，保证 app.js /api/armor 的 4s 超时不超时）
     → 等 init（恢复 localStorage 三个 json）→ warm() 导入 server/engine/... → {type:'ready'}
     → shim 放行排队的 /api/config、/api/bots 等
```

实测（Chrome headless，本机，Pyodide 314.0.8；worker 计时）：

| 阶段 | 耗时 |
| --- | --- |
| COI 注册 + 自动 reload + 第二次加载到 `crossOriginIsolated` | ≈ 1.0–1.3 s |
| worker ready（`pyodide_loaded` ≈1.2–2.0s、解压 ≈20ms、bridge import ≈70ms、armor 提前回包 ≈1.4s、warm ≈150–400ms） | ≈ 1.6–2.6 s |
| 页面可用（64 bots / 车型表 / config；Lead 测总 4.5s） | ≈ 3–4.5 s |
| `/api/armor`（缓存命中） | 0 ms；`/api/config` ≈150–250ms；`/api/bots` ≈300–480ms |

## 3. Worker 协议（主线程 ↔ `static_worker.js`）

```
→ {type:'init', sab:SharedArrayBuffer|null, files:{'players.json':text,...}}
← {type:'armor', data:'<json>'}                       // 提前返回 CHASSIS/SKILLS
← {type:'ready', bootMs, phases, version}
← {type:'fatal', error}
→ {type:'req', id, method, path, body}                // 普通接口（body 可为对象或 JSON 字符串）
← {type:'res', id, status, data:'<json 文本>', persist:{文件:文本}|null}
→ {type:'prepare', id, kind:'live'|'training'|'ranked', body}
← {type:'prepare_res', id, ok, status, error?, response?, spec?, persist?}
→ {type:'live_start', id, spec}                       // 阻塞运行；期间普通 req 在 worker 侧排队
← {type:'live_tick', id, data:'{"snap":…,"events":[…],"ev_seq":N}'}
← {type:'live_done', id, data:'{"result":…,"error":"","persist":{…}}'}
```

- 普通响应 `data` 为 **JSON 文本**（Python 只 dump 一次、worker/主线程不再 parse/stringify 大回放），
  shim 直接 `new Response(data, {Content-Type: application/json})`，由 `app.js` 解析一次。
- `/api/match` 忽略 `stream:true`，返回完整回放 JSON（`app.js` 已兼容）；`/api/worlds`、`/api/tournament`
  强制串行 `workers=1`；`/api/tournament` 走静态精简赛制（见 §5）。
- 实时/训练/排位不经过 `handle`：`prepare` 做与 server 相同的校验/构建（runners、lobby、meta），
  返回 **与 server 原响应完全一致的字段**（`id` 由 shim 生成并合并），另带可序列化 `spec`；
  `run_live(spec, sid)` 阻塞跑 `engine.run_match(pace=True, on_tick=…, stop_event=…)`。
  结算复用 `server.LiveSession._record_player/_record_ranked`（仅借用纯方法，不实例化、不启动线程），
  结果字段与 `server.LiveSession._run` 一致（`winner/score/reason/hp/time/stats/tanks/training/size/
  cols/rows/bounty_on/.../player/profile/ranked`）。

### SAB 布局（512 字节，主线程写；worker 内 JS 读函数读，Python 只调用 JS 函数）

```
Int32: [0]input seq [1]flags(bit0=fire) [2]stop [3]has_aim
       [4]action_w [5]action_r [6]skill_w [7]skill_r
       [8..23]  action ring (1=full_energy 2=toggle_moving 3=heal_dummies)
       [24..55] skill ring (0/1/2)
Float32(字节偏移 256): [0]mx [1]my [2]aim(度)
```

- `from js import readLiveInput, readLiveAction, readLiveStop, postLiveTick`；**不把 SAB 直接给 Python**。
- `readLiveInput()` 每 tick 排空技能环（容量 32，主线程仅入队不覆盖；`PlayerRunner.skill_queue` 限 8）；
  `readLiveAction()` 排空训练动作环；`readLiveStop()` 读 stop；每 tick 输入在 `on_tick`（tick 末）写入，
  下一 tick 决策生效（与原生 server 的 1 tick 延迟一致）。
- 节流：worker 每 tick 发快照；网格 `g/terrain/heights` 仅在 `rev` 变化时发送，其余 tick 省略
  （`grid_unchanged:true`）；shim 用缓存补全完整快照后再按 `grid_rev` 语义裁剪。实测 5v5 实时
  19.2s 共 1152 tick，快照总量 ≈4.8 MB（≈250 KB/s），`/api/live/state` 本地响应 0–1 ms。

### `/api/live/state` 语义（shim 本地实现）

- 支持 `id / since_seq / grid_rev`：`events` 按 `seq > since_seq` 过滤；`ev_seq` 为当前最大事件序号；
  `grid_rev` 与快照 `rev` 相等时返回裁剪快照（无 `g/terrain/heights`，`grid_unchanged:true`）。
- 返回 `{ok,id,done,snap,result,error,seed,time_limit,size,training,ev_seq,events}`，与 server 对齐。
- `done` 来自 `live_done`；`result/error` 为最终结算。
- `/api/live/input`、`/api/live/stop`、`/api/training/action` 全部本地写 SAB，**不打扰正在阻塞的 worker**。
- 新对局启动时若旧局仍在跑：shim 先置 stop 并等待 `live_done`（实测 ≤35ms，超时保护 2.5s），再重置 SAB、
  `prepare` + `live_start`；从点击到新局首帧可用 ≈50ms。

### 持久化

- 只涉及 `players.json`（含玩家档案 + `ranked` 状态）、`ai_ranks.json`、`ranks.json`。
- 每次 `handle`/`prepare`/`live_done` 后，bridge 用 SHA1 对比三文件，**仅变化时**回传文本；
  shim 写入 `localStorage`：`tankbattle_static_v1:players.json`、`…:ai_ranks.json`、`…:ranks.json`。
- 启动时 shim 读三键随 `init` 发给 worker；`static_bridge.init()` 先校验 JSON 再写回 `/game`，随后
  才让后端模块首次读取（`players._load` / `engine.rank_config` / `ai_ladder` 均按 mtime 懒加载）。
- 已验证：玩家战绩/排位状态、`ai_ranks` LP、`ranks` 段位在刷新后均生效（`/api/player`、`/api/ranked`、
  `/api/bots`、`/api/config`、后续 tier_war 结算 `old_lp` 均读到恢复值）。
- 清站点数据即回到 zip 默认值（`players.json` 建议为空 `{}`；`ranks.json`/`ai_ranks.json` 用仓库当前值）。

## 4. 接口支持矩阵

| 接口 | 状态 | 说明 |
| --- | --- | --- |
| `GET /api/armor` | ✅ | 提前回包（worker 在 warm 前发出，绕过 app.js 4s 超时） |
| `GET /api/config` / `/api/bots` / `/api/health` / `/api/leaderboard` | ✅ | 复用 `server.Handler`；`/api/config` 含 8 段位、rank_ladder、大战场/吃鸡/战术/车型数据；`/api/health` 的 `live` 恒为 0（未使用） |
| `GET /api/player`、`POST /api/player/login`、`/api/player/reset` | ✅ | 持久化 players.json |
| `GET /api/ranked`、`POST /api/ranked/reset` | ✅ | 复用 `ranked` |
| `POST /api/match` | ✅ | 忽略 `stream` 返回完整 JSON；`tier_war` 结算写 ai_ranks/ranks；1v1~10v10、任意地图/战术/钢墙/赏金 |
| `POST /api/live/start` + `/api/live/input` + `/api/live/state` + `/api/live/stop` | ✅ | SAB 输入；移动/鼠标瞄准/Q/E/终极/训练动作/手动结束；`prepare` 字段与 server 一致 |
| `POST /api/training/start` + `/api/training/action` | ✅ | 含 `full_energy`（满能量+清冷却，实测可接终极）、`toggle_moving`（移动靶）、`heal_dummies`；不计战绩 |
| `POST /api/ranked/start` | ✅ | 定位赛/段位/地图/阵容/结算（LP/隐藏分/定位赛）与 server 一致 |
| `POST /api/bigbattle` | ✅ | 32v32、120×80、增援/限时比击杀、回放与 MVP；串行无多进程 |
| `POST /api/royale` | ✅ | 吃鸡 16~48 人、grand/mega、12 区域/毒圈/空投；串行 |
| `POST /api/worlds` | ✅ 串行 | 31 场 5v5 串行（`workers=1`）；默认 45s/场，实测 36–65s（地图 huge/theater 约再慢 1.5×） |
| `POST /api/tournament` | ⚠️ 折中 | 静态精简赛制，见 §5 |
| 静态文件 `/`、`/web/*`、`/ai.html` | 由静态托管直接提供 | shim 只拦截同源 `/api/*`；跨域 fetch（如 127.0.0.1:8766 探活）原样放行 |

## 5. 静态版折中（重要，需在页面/README 说明）

1. **循环赛精简**：本地版是 61 台常规 AI 全量两两 × mpp（默认 3 场）≈ 5490 局，Pyodide 需数十分钟，
   浏览器不可行。静态版改为 **12 台种子单循环**：按 8 个段位从 `ai_ranks.json` LP 取种子
   （巅峰 2 / 王者 2 / 大师 2 / 钻石 2 / 铂金 1 / 黄金 1 / 白银 1 / 青铜 1），每对最多 **2 场**、
   单局最长 **12s**（约 66–132 局）。积分（胜 3/平 1/负 0）、排名、血量差算法仍复用 `engine` 原生实现。
   响应保留 `static_degraded:true`、`static_note`、`static_format:"invitational-12-single-rr"`、
   `static_seed_bots`、`matches_total`、`bots_total:12`、`bots_available:61`。
   - 前端积分榜会显示响应里的 `matches_per_pair`（2）与真实 `elapsed`，但「单局 45s」来自前端下拉框
     `state.tourMeta.tl`，静态版实际按 12s 上限执行；建议静态站增加一行提示/横幅展示本条说明。
   - 本地 `server.py` 仍跑全量循环赛，未改。
2. **世界赛串行**：无多进程，31 场依次跑；无超时问题（前端 180s 限制，实测 36–65s）。
3. **回放非流式**：`/api/match` 忽略 `stream`，整包返回（前端走完整 JSON 分支）；10v10 armor 约 15.6MB / 10.7s。
4. **无真正中断**：客户端取消（关闭世界赛弹窗、切换回放）只会中止等待，worker 内正在跑的对局不会被打断，
   下一个请求需排队等待；实时/训练/排位用 SAB stop 可立即结束（≤35ms）。
5. **`/api/health.live`** 恒为 0（未维护 SESSIONS）；前端未使用。
6. **非 COI 首屏**：首次加载（reload 前）或 SW 不可用时，普通接口正常，实时/训练/排位返回
   `503 {ok:false,error:"实时对局需要跨源隔离（SharedArrayBuffer）…"}`；自动 reload 后恢复。
7. **未支持/未改**：本地 Python 专属能力（改文件热重载、多进程并行、访问 `bots/` 新文件）不适用；
   静态站算法固定为打包时的 64 个。`/api/health`、`/ai.html` 静态页正常。
8. **建议静态提示文案**：
   「静态版在浏览器内用 Pyodide 运行完整 Python 引擎：AI 推演/大战场/吃鸡/世界赛与本地版一致；
   循环赛为 12 台种子单循环（每对最多 2 场、单局 12s）以适应浏览器算力，全量 61 台循环赛请本地运行
   `python server.py`。数据（战绩/排位/AI 段位）保存在本机浏览器 localStorage。」

## 6. 性能实测（Chrome headless，本机；Pyodide 314.0.8）

| 场景 | 引擎/接口耗时 | 传输/结果 | 备注 |
| --- | --- | --- | --- |
| worker 启动 | 1.6–2.6s | — | 总首屏 3–4.5s |
| `/api/config` / `/api/bots` / `/api/armor` | 0.15–0.25s / 0.30–0.48s / 0ms | 10.9KB / 16.8KB / 1.3KB | 首次含懒加载 |
| AI 回放 2v2 classic | 1.6s | 2.2MB / 1418 帧 | UI `applyPreset→btnFight` 实测 |
| AI 回放 5v5 armor（tier_war，20s 上限） | 2.3–4.5s | 3.5–5.8MB / 904–1982 帧 | 含 `tier_war` 结算（10 行） |
| AI 回放 5v5 armor（large，20s 固定） | 6.1s（一次） | 3.66MB / 1200 帧 | 与机器负载有关 |
| AI 回放 10v10 armor（front，90s 上限） | 10.7s | 15.6MB / 3209 帧 | 最重回放 |
| 实时 5v5（quickPlay，armor） | 实时 pace；19.2s 局 | 4.8MB 快照（~250KB/s） | 玩家移动/鼠标瞄准/Q/E/终极/停止均生效 |
| 训练（3 木桩） | 实时；停止→结算 35ms | — | full_energy/toggle_moving/heal_dummies 生效 |
| 排位（5v5，90s 上限） | 实时；stop→结算 ~0.1s | — | 定位赛 1/5 记录、LP/隐藏分/刷新持久化 |
| 大战场 32v32 | 20s 局：12.3–16.1s | 3.7MB / 1200 帧 | 60s 局本机 CPython 30.6s → Pyodide 约 40–50s |
| 吃鸡 32 人 mega（默认 120s） | 29–31s | 14.0MB / 3046 帧 | 16 人 grand：11.3s / 9.2MB |
| 世界赛（31 场 5v5，45s 上限） | 36.3–64.5s | 11KB | 串行；地图 huge/theater 约 1.5× |
| 循环赛（12 种子，132 局，12s 上限） | 15.8–16.4s | 14KB | 替代全量 61 台循环赛 |
| 实时输入/状态延迟 | `/api/live/state` 0–1ms；`/api/live/input` 0–1ms | — | 输入 30Hz、快照 60Hz；60 帧渲染正常 |

> 以上为本机 headless 数据；GPU/CPU 较弱的机器会慢一些，但各接口留有充足余量（前端超时：
> `/api/match` 无超时、大战场/吃鸡 260s、世界赛 180s、循环赛 300s、实时 start 20–30s）。

## 7. 测试脚本与证据（`D:\GameAgent\_v18_work\static\`）

| 文件 | 内容 | 结果 |
| --- | --- | --- |
| `test_smoke.js` | 启动（COI reload）→ worker → armor/config/bots/health/leaderboard/player | 通过；已测根路径与 `/tankbattle/` 子路径 |
| `test_api.js` + `results_api.json` | player、armor 5v5 match（stream 标志）、classic match、实时 5v5（移动/瞄准/技能/停止/事件 seq）、训练、排位、持久化 + 刷新 | 通过 |
| `test_modes.js` + `results_modes_*.json` | 训练动作（满能+终极/移动靶/回血）、大战场、吃鸡、循环赛、世界赛、tier_war、10v10、重置、tier_war+ranks/ai_ranks 刷新恢复 | 通过 |
| `test_ui.js` + `results_ui_part*.json`（`ui_shots/` 截图） | 真实前端：登录、`deploy→applyPreset→btnFight` 回放、tier_war 内战、`quickPlay` 实时（真实键盘 D/S/Q/E + 鼠标瞄准/开火 + `#btnStopLive`）、靶场（HUD 动作按钮 + 鼠标开火）、排位（`rankStartBtn`→结算→重开弹窗）、循环赛积分榜、世界赛弹窗、大战场、吃鸡、刷新持久化 | 全部通过 |
| `test_live_edge.js` + `results_live_edge.json` | `grid_rev` 裁剪、事件 seq 连续（216 事件无缺口/重复）、运行中重启新局（52ms 起新局）、立即 stop（0.02s 结算） | 通过 |
| `test_extra.js` + `results_extra.json` | 非 COI 降级（普通接口 200、实时类 503 清晰提示）、重置接口、tier_war 持久化、10v10 | 通过 |
| `test_restore.js` + `results_restore.json` | 篡改 localStorage 的 ranks/ai_ranks 后刷新，验证 `/api/bots`、`rank_ladder`、tier_war `old_lp` 读到恢复值 | 通过 |
| `build_test_site.py` / `serve_site.py` | 模拟 Lead 的 docs 构建（含 `/web/→./`、COI loader、shim 注入）与无 COOP 头的静态服务器（支持子路径） | — |

`test_ui.js` / `test_modes.js` 支持 `ONLY=...` 分段与 `OUT=...` 指定结果文件；复跑前先 `python build_test_site.py`。

## 8. 集成/排查注意点

- **MIME**：`.mjs` 需 `text/javascript`，`.wasm` 需 `application/wasm`；GitHub Pages 默认正确。
  本地预览用 `python -m http.server` 时 Python 3.12 的 mimetypes 可能把 `.mjs` 标成 `text/plain`
  （若加载失败请用 `_v18_work/static/serve_site.py` 或任何正确 MIME 的静态服务器）。
- **COOP/COEP**：GitHub Pages 不支持响应头，必须保留 `coi-serviceworker.js` + head 引导 + reload；
  SW 只处理同源 GET（不碰非 GET/跨域/Range），不缓存内容，失败时静默放行。
- **缓存**：Pyodide 的 wasm/stdlib 体量大，浏览器可缓存；`coi-serviceworker.js` 更新后可能需等 SW
  更新（`skipWaiting` + `clients.claim` 已开）。若更新 docs 后仍见旧行为，强刷或换端口。
- **`game_py.zip` 默认数据**：`players.json` 用空 `{}`（不要把本地战绩打进静态站）；`ranks.json`、
  `ai_ranks.json` 用仓库当前值，保证 `/api/config` 段位/榜单正确。
- **`web/static/static_bridge.py` 必须在 zip 根**；worker 用 `import static_bridge`。不要在 zip 里带
  `web/static/*.js`/`pyodide/`（Lead 的 build 已如此）。
- **路径**：worker 必须在 docs 根（它按 `./pyodide/`、`./game_py.zip` 解析）；shim 与 index 同目录且通过
  `<script src="./static_shim.js">` 引入（按 `document.currentScript.src` 找 `./static_worker.js`）。
- **首次无 COI**：勿阻止自动 reload；shim 已在非 COI 时给实时类返回 503 并用普通接口继续工作。
- **`/api/armor` 提前回包**：worker 先 `import armor` 回包再 `warm()`；若压缩/网络导致仍超 4s，
  `app.js` 会显示「车型数据加载失败」并出现重试按钮（`retryCatalog`），点重试即可；不要再缩短超时。
- **单人调试**：`window.__staticEngine` 暴露 `ready/fatal/bootMs/phases/coi/sab/armorReady/rpcLog/liveLog/getLives()`；
  控制台仅有 `[static-engine] ready in …ms` 与错误日志。
- **容量**：localStorage 仅存三个 JSON（约 1–20 KB），远低于配额；`players.json` 随玩家数/战绩增长
  （每玩家 recent 15 条 + ranked history），正常使用无压力。
- **未改文件**：`web/index.html`、`web/js/app.js`、`web/js/render3d.js`、`web/css/*`、`docs/*`（Lead 构建）、
  规则/AI/ranks/`server.py`；本地完整版继续走 Python server。

## 9. 构建检查清单（Lead）

1. `web/static/static_bridge.py` → 写入 `game_py.zip` 根（与最新源码一致）。
2. `web/static/{static_worker.js, static_shim.js, coi-serviceworker.js}` → `docs/` 根。
3. `pyodide/` → `docs/pyodide/`；`game_py.zip` → `docs/game_py.zip`；`players.json` 空 `{}`。
4. `docs/index.html`：`/web/→./`；head COI loader；`./js/app.js` 前 `./static_shim.js`。
5. 静态站建议加一行提示：循环赛为 12 种子单循环（每对 ≤2 场、单局 ≤12s）；数据存 localStorage。
6. 重新构建后跑真实前端：`ONLY=...` 或直接打开 `docs/` 验证（首次会自动 reload 一次）。
