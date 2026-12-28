# -*- coding: utf-8 -*-
"""AI 算法图鉴 · 64 个 AI 的策展档案内容与源码事实提取。

本模块只负责「内容 + 源码事实」，不直接写展示文件；构建由 tools/build_ai_data.py 完成。
内容依据（均已核对源码，2026-12-29）：
  * bots/*.py：NAME/TAG/DESC/COLOR、docstring、TankAI 的基类/role/level、P 参数表、关键常量与函数；
  * v3_tactics.py：V3Driver 的 12 个 role、lead/ideal 表、score_target 机制、保排/绕后/弹射/破壁分支；
  * gpt_v2.py：Driver 的 12 个 role 索引、priority、bank()、lead/ideal 表、lanes/incoming/risk 高级评分；
  * gpt_tactics.py：Basic / Field / Squad 三层、supply()、incoming()/evade()、deployment() 分组（按人数均分；10 人 3/4/3、5v5 为 2/3）；
  * train_tactics.py：LEVELS 三档参数与 Trainer.decide()；
  * tankkit.py：bfs_path / lead_aim / aim_for / orbit_dir / pick_move / Mover / TargetTracker / powerup_value；
  * armor_tactics.py：残响的 BOT_KIT_PREF（铁卫）与 BOT_TAC_FAVOR（诱饵/佯退/孤胆等）；
  * engine.py / ranked.py：战术重炮（118 速/1.2s 装填/580 弹速/24 伤害/1.5s 弹道/1 次基础弹射）与 5v5 段位地图。

约定：
  * 经典 18 个参数化 AI 共享同一内核，差异在 P 参数表；其 implementation 最后一条由 _param_kernel_impl() 从源码 P 自动生成，保证数字与源码一致；
  * V3 / GPT 二代的 role 数值档（lead/ideal/tol 等）由 extract_shared_facts() 从源码表读取后注入；
  * 训练人机三档由 train_tactics.LEVELS 注入；
  * SOURCE_CHECKS 列出档案中引用的关键源码事实；build_ai_data.py 会逐条核对，源码改动导致失配时直接报错。
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

CATALOG_VERSION = "v18.1"

# ---------------------------------------------------------------------------
# 顶层元数据
# ---------------------------------------------------------------------------
CATEGORIES = [
    {
        "id": "gpt1",
        "name": "GPT 初代",
        "color": "#ffd166",
        "desc": "第一代 12 个 GPT 驾驶员：Basic / Field / Squad 三层；从直瞄追敌到按人数分线（10 人 3/4/3、5v5 为 2/3）与 16 方向弹道躲弹。",
    },
    {
        "id": "gpt2",
        "name": "GPT 二代",
        "color": "#d299f9",
        "desc": "第二代 12 个 GPT 驾驶员：共享 gpt_v2.Driver，各自实现 priority 目标评分；低/中/高三档各 4 个 role。",
    },
    {
        "id": "v3",
        "name": "V3 三代",
        "color": "#ff9d6e",
        "desc": "第三代 12 个 V3Driver 驾驶员：role 0–11，低/中/高三档共用驾驶核心，差异集中在 score_target 与角色分支。",
    },
    {
        "id": "classic",
        "name": "经典算法",
        "color": "#4db8ff",
        "desc": "24 个经典框架 AI：18 个参数化新锐（同内核、不同 P 档位）+ 6 个机制专精（弹射/爆破/伏击/护卫/拾荒/指挥）。",
    },
    {
        "id": "echo",
        "name": "残响",
        "color": "#ff6f61",
        "desc": "独立新 AI「残响」：诱饵残局人设，卖破绽引敌、反打装填中的敌人、残局冷静收人头。",
    },
    {
        "id": "training",
        "name": "训练人机",
        "color": "#8ecf9d",
        "desc": "3 档陪练人机：故意走得慢、瞄不准、开火慢、会发呆、少躲弹；段位固定青铜，不参与选拔。",
    },
]

FAMILIES = [
    {
        "id": "gpt1_squad",
        "name": "GPT 初代 · Squad 高级协作",
        "category": "gpt1",
        "desc": "Squad 类：按出生槽位均分战线（10 人 3/4/3、5v5 为 2/3）、分配不重复目标，并由 GPT-统筹 优先担任指挥发布 focus；用 incoming()/evade() 做逐 tick 弹道模拟躲弹。",
    },
    {
        "id": "gpt1_field",
        "name": "GPT 初代 · Field 中级",
        "category": "gpt1",
        "desc": "Field 类：在 Basic 上加入提前量、砖墙瞄准、Mover 局部避让；通过 role 分支实现反压/截击/拆墙/补给，不参加高级分组。",
    },
    {
        "id": "gpt1_basic",
        "name": "GPT 初代 · Basic 低级",
        "category": "gpt1",
        "desc": "Basic 类：直瞄目标当前点、无提前量；只按 role 切换追敌/停车/绕圈/跟集火，靠固定 6° 炮口容差开火，无躲弹。",
    },
    {
        "id": "gpt2_high",
        "name": "GPT 二代 · 高级组（role 8–11）",
        "category": "gpt2",
        "desc": "gpt_v2 高级 role：读取友军射界 lanes、队友弹幕 incoming、威胁 risk；带 0.26s 变速提前量衰减、收割/防溢出加权、nav.move 3.2 躲弹并发布 focus。",
    },
    {
        "id": "gpt2_mid",
        "name": "GPT 二代 · 中级组（role 4–7）",
        "category": "gpt2",
        "desc": "gpt_v2 中级 role：有视线/射程/锁定修正与 nav.move 2.0 躲弹，提前量 0.64–1.0；按角色使用 anchor 护航或破砖。",
    },
    {
        "id": "gpt2_low",
        "name": "GPT 二代 · 低级组（role 0–3）",
        "category": "gpt2",
        "desc": "gpt_v2 低级 role：无视线/射程修正与躲弹，直接绕圈/跟人，提前量 0–0.98；开火容差 14px，靠 role 的 priority 公式区分。",
    },
    {
        "id": "v3_low",
        "name": "V3 三代 · 低级（role 0–3）",
        "category": "v3",
        "desc": "V3Driver r=0..3：提前量 0–0.28、开火容差 16px、不调用 nav.move 躲弹、不发布 focus；差异来自 score_target 与驻守/拾荒分支。",
    },
    {
        "id": "v3_mid",
        "name": "V3 三代 · 中级（role 4–7）",
        "category": "v3",
        "desc": "V3Driver r=4..7：提前量 0.65–0.80、+210 视线/−160 超射程/+20 锁定、nav.move 躲弹 1.8；含破砖与保排分支，不发布 focus。",
    },
    {
        "id": "v3_high",
        "name": "V3 三代 · 高级（role 8–11）",
        "category": "v3",
        "desc": "V3Driver r=8..11：提前量 0.95–1.0 带 0.28s 变速衰减、lanes/incoming/risk、收割/防溢出、躲弹 3.4 并发布 focus；含弹射/保排/绕后分支。",
    },
    {
        "id": "classic_v2",
        "name": "经典框架 · v2 通用内核",
        "category": "classic",
        "desc": "全能·均衡/大师、游骑兵、猛攻、铁壁、鹰眼：各自一份 tankkit 版 16 方向采样 + BFS + 提前量 + 砖墙/道具机制，以内嵌 P 参数表区隔风格。",
    },
    {
        "id": "classic_param",
        "name": "经典框架 · 参数化新锐",
        "category": "classic",
        "desc": "壁垒/夜枭/影刃/新星/狂澜/猎犬/老兵/觉醒/重炮/铁砧/火花/游隼：同一经典内核的 12 组 P 参数档位，差异集中在距离、提前量、躲弹/后撤、目标权重与道具偏好。",
    },
    {
        "id": "classic_mech",
        "name": "经典框架 · 机制专精",
        "category": "classic",
        "desc": "弹球手（钢墙弹射搜索）、爆破手（加权 Dijkstra 拆墙）、伏击者（草丛 BFS 埋伏）、护卫（卡位保镖）、拾荒者（道具猎人）、指挥官（focus 指挥）。",
    },
    {
        "id": "echo",
        "name": "残响 · 诱饵残局",
        "category": "echo",
        "desc": "残响：经典内核 + 反打/诱饵/残局开火纪律，外加 armor_tactics 的铁卫与诱饵战术偏好钩子。",
    },
    {
        "id": "training",
        "name": "训练人机",
        "category": "training",
        "desc": "train_tactics.Trainer 三档：easy/medium/hard 由 LEVELS 的移速、提前量、瞄准误差、开火间隔、躲弹、绕圈与发呆参数驱动。",
    },
]

# V3Driver 的 12 个 role（botIds 在构建时按源码 role 回填）
V3_ROLES = [
    {"code": 0, "level": "低级", "name": "冲锋兵", "desc": "最近敌人直线猛冲；lead 0、理想 80px，无躲弹无保排。"},
    {"code": 1, "level": "低级", "name": "哨兵", "desc": "260px 架枪；有视线且距离 >210px 时原地驻守 (0,0)，进入后绕圈，lead 0.15。"},
    {"code": 2, "level": "低级", "name": "拾荒手", "desc": "340px 内有道具就优先冲过去，边跑边对最近敌人开火；无道具时 170px 中距。"},
    {"code": 3, "level": "低级", "name": "齐射炮", "desc": "偏好剩余生命最少的目标（−1.4×hp），240px 中距压制，lead 0.28。"},
    {"code": 4, "level": "中级", "name": "拉扯手", "desc": "290px 中远距风筝；首次获得视线/射程/锁定修正与 1.8 躲弹，lead 0.72。"},
    {"code": 5, "level": "中级", "name": "破壁者", "desc": "无视线且首块为砖即改瞄砖心打穿（不设距离上限），120px 压进，lead 0.65。"},
    {"code": 6, "level": "中级", "name": "补刀手", "desc": "残血 ×1.9 + 低护盾 ×1.5 加权收割；185px，lead 0.80，不破远砖。"},
    {"code": 7, "level": "中级", "name": "盾卫者", "desc": "保排：最残血友军距离 >135px 时先贴身护航，否则 200px 绕圈，lead 0.76。"},
    {"code": 8, "level": "高级", "name": "天穹狙", "desc": "410px 极限射距 + 威胁度 risk 权重 3.8 + 变速预判衰减；收割/防溢出/发布 focus。"},
    {"code": 9, "level": "高级", "name": "镜面师", "desc": "钢墙正面一次折射搜索（_bank_shot）+ 友军射界/威胁度评分；265px，lead 0.96。"},
    {"code": 10, "level": "高级", "name": "铁三角", "desc": "集火（focus 75）+ 射界（55）+ 保排 + 钢墙弹射的团队核心；220px，lead 0.95。"},
    {"code": 11, "level": "高级", "name": "幽影刺", "desc": "按友军质心方位选择绕行侧，135px 切入脆皮；残血/装填自动 +95 拉距，lead 1.0。"},
]

GLOSSARY = [
    {"term": "提前量（lead）", "def": "按弹速与目标速度预测命中点：lead 0 表示直瞄当前位置，1 表示满提前量；高速变向目标会叠加衰减或 jitter 系数。"},
    {"term": "炮塔转向补偿（turn_comp / aim_for）", "def": "在提前量上再叠加炮塔转到目标角所需时间，减少「炮口还在转」造成的空枪；经典框架用 turn_comp，V3/GPT 二代用迭代 lead_point。"},
    {"term": "变速预判衰减", "def": "V3 高级 role 与 GPT 二代 role≥8 记录目标 0.26–0.28s 内的速度变化：变化越大，提前量系数越低（V3 最低 ×0.35，GPT 二代最低 ×0.33）。"},
    {"term": "抖步 / 反瞄准抖动（juke）", "def": "被击中或判断对手炮口已对准我的提前点时，反向变向并翻转侧移，让对手的提前量落空；经典框架另有 0.72s 弹道安全采样。"},
    {"term": "16 方向采样", "def": "经典框架与 tankkit.Mover 的走位候选集：22.5° 一档共 16 个方向 + 原地，先剔除会蹭墙的方向，再按战术意图/躲弹/惯性/队友避让打分。"},
    {"term": "BFS / A* 格寻路", "def": "tankkit.bfs_path 与 Mover 在 32px 格子上找最短路，沿格中心走；经典 18 个参数化 AI 内嵌一份等价 BFS，爆破手另用加权 Dijkstra。"},
    {"term": "DDA 视线 / 首块遮挡（ray_type / first_block）", "def": "沿线段找第一块挡子弹的格：0=畅通、1=砖、2=钢；水与草不挡子弹。砖可被打碎，钢墙按轴反射。"},
    {"term": "破砖", "def": "无视线时若弹道首块是砖，部分 AI 改瞄砖块中心开火（经典按 brick_dist/brick_ang，V3 r=5/r≥8 全距，GPT 二代 r=5/r≥8 或 <110px）；钢墙不浪费子弹。"},
    {"term": "钢墙弹射", "def": "钢墙按轴反射；经典/战术规则下基础弹射 1 次（me['bounce']）。弹球手按 60Hz 弹道逐 tick 模拟，GPT-弹球折射与 V3 镜面师/铁三角用镜像法求一次正面折射。"},
    {"term": "控距 / 风筝（ideal / band / orbit_dir）", "def": "每个 AI 有理想交战距离 ideal 与容差带 band；带内用径向修正 + 切向绕圈（orbit_dir），过远靠近、过近后撤或绕圈拉开。"},
    {"term": "保排 / 护卫", "def": "保护残血/后排队友：V3 role 7/10 与 GPT-护卫反制/救援拦截在目标残血且距离 >135px（二代为 110px）时贴身；经典护卫卡在队友与敌人之间 66px；拾荒者、指挥官等各有护友逻辑。"},
    {"term": "集火标记（focus）", "def": "bot 在决策字典里返回 focus=敌方下标，引擎写入本队 team_focus，下一帧所有 bot 的 state['focus'] 可读；读取者会加权该目标。发布者：GPT 初代 Squad 指挥、GPT 二代全员、V3 高级 role、指挥官。"},
    {"term": "Squad 分组（deployment）", "def": "GPT 初代高级协作的团队机制：按出生槽位把存活队友均分（≥7 人 3 组，10 人即 3/4/3；4–6 人 2 组，5v5 即 2/3；<4 人 1 组），每条 lane 选不重复目标，成员按 lane/rank 分梯次推进；leader 优先由 GPT-统筹 担任并发布 focus。"},
    {"term": "目标评分（score_target / priority）", "def": "V3 用 score_target(...) 覆写、GPT 二代用 priority(...) 覆写；共用项包括距离、残血、护盾/伤害、视线、射界 lanes、队友弹幕 incoming、威胁 risk 等。"},
    {"term": "射界 lanes / 队友弹幕 incoming / 威胁 risk", "def": "高级 role 统计能看到目标的友军数（lanes：V3 为曼哈顿 <800，GPT 二代为 ≤760 且 LOS）、0.45s 内将命中目标的队友炮弹伤害（incoming）、威胁度 risk（V3 为 damage/(0.6+cooldown)，GPT 二代为 /(0.65+cooldown)）。"},
    {"term": "道具估值（powerup_value）", "def": "按类型基础值 × 敌方距离折减 × 与我的距离衰减（380px 外归零）；经典框架再乘 pu_pref、残血/护盾/抢不过折减；道具 TTL 18s、刷新 8s、场上最多 2 个。"},
    {"term": "诱饵残局", "def": "残响的节奏：健康时少空放、不追远，卖破绽让敌人压进射界；敌刚开火/装填中即反打；残局（存活≤2 或自己 <34% 血且存活≤3）收紧开火、先收残血与装填目标。"},
    {"term": "训练档位（easy / medium / hard）", "def": "train_tactics.LEVELS 三组参数：speed 0.40/0.56/0.70、lead 0/0.55/0.85、aim_err ±16/±13/±7.5°、fire_gap 120/74/60 tick、dodge 0/0.75/1.1、orbit 0/0.55/0.70、idle 200/420/0。"},
    {"term": "战术重炮（排位默认）", "def": "engine.TACTICAL：坦克速度 118、装填 1.2s、弹速 580、伤害 24、弹道寿命 1.5s、基础弹射 1 次；与标准规则（150/0.45s/500/12/3.0s/2 次）不同。5v5 排位另有迷雾/高地与按段位选图。"},
    {"term": "段位 / LP / MMR / 峰值", "def": "8 段位：巅峰/王者/大师/钻石/铂金/黄金/白银/青铜；LP 与隐藏分 MMR 由 5v5 排位模拟产出；巅峰=3v3 选拔赛前三；训练人机固定青铜且不参与模拟。"},
    {"term": "经典框架 P 参数表", "def": "壁垒/夜枭/影刃/新星/狂澜/猎犬/老兵/觉醒/重炮/铁砧/火花/游隼 及 全能·均衡/大师 等共享同一内核，模块级 P 字典集中描述 ideal/lead/dodge_w/hp_w/pu_pref 等 40 余项参数。"},
]

# 档案引用的关键源码事实；build_ai_data.py 会逐条核对（源码改动导致失配即报错）
SOURCE_CHECKS = [
    ("v3_tactics.py", "def _bank_shot", "V3 钢墙弹射搜索"),
    ("v3_tactics.py", "r in (9, 10) and m['bounce']", "V3 role 9/10 弹射分支"),
    ("v3_tactics.py", "if r in (7, 10) and allies:", "V3 role 7/10 保排分支"),
    ("v3_tactics.py", "r == 5 or r >= 8 or blen < 105", "V3 破砖触发条件"),
    ("v3_tactics.py", "r == 2 and s['powerups']", "V3 拾荒手道具分支"),
    ("v3_tactics.py", "r == 1 and d > 210", "V3 哨兵驻守分支"),
    ("v3_tactics.py", "r == 11 and allies", "V3 幽影刺绕后侧翼"),
    ("v3_tactics.py", "if r >= 8 and (m['hp'] < m['max_hp'] * .35 or m['cooldown'] > .55)", "V3 高级残血/装填拉距"),
    ("v3_tactics.py", "ideal += 95", "V3 拉距 +95"),
    ("v3_tactics.py", "sc += 85 * (0 < hp - inc <= m['damage'] * 1.1) - 110 * (inc >= hp)", "V3 高级收割/防溢出"),
    ("v3_tactics.py", "focus=self.lock if r >= 8 else None", "V3 仅高级发布 focus"),
    ("v3_tactics.py", "tol = 16 if r < 4 else (11 if r < 8 else 8.5)", "V3 开火容差"),
    ("v3_tactics.py", "dodge_w=1.8 if r < 8 else 3.4", "V3 躲弹权重"),
    ("gpt_v2.py", "if tile and r==9 and m['bounce'] and m['cooldown']<.28", "GPT 二代 role 9 弹射分支"),
    ("gpt_v2.py", "if r in (2,6,10) and k.dist(m,self.anchor)>110", "GPT 二代 2/6/10 跟随锚点"),
    ("gpt_v2.py", "if r>=8 and (m['hp']<m['max_hp']*.34 or m['cooldown']>.45)", "GPT 二代高级拉距"),
    ("gpt_v2.py", "ideal+=94", "GPT 二代拉距 +94"),
    ("gpt_v2.py", "score+=95*(0<hp-incoming<=m['damage']*.8)", "GPT 二代收割加权"),
    ("gpt_v2.py", "score+=230*k.los(g,x,y,e['x'],e['y'])-180*(d>reach)+16*(self.lock==e['idx'])", "GPT 二代 r>=4 修正"),
    ("gpt_v2.py", "score+=95*(0<hp-incoming<=m['damage']*.8)-turn*.38-1.2*e['shield']", "GPT 二代 r>=8 修正"),
    ("gpt_v2.py", "if r==11:", "GPT 二代侧袭猎隼绕后"),
    ("gpt_v2.py", "focus=self.lock", "GPT 二代发布 focus"),
    ("gpt_v2.py", "if tile and r==9 and m['bounce']", "GPT 二代 bank 触发"),
    ("gpt_tactics.py", "ADVANCED = {'GPT-统筹', 'GPT-破阵', 'GPT-侧袭', 'GPT-救援'}", "GPT 初代高级名单"),
    ("gpt_tactics.py", "count = 3 if len(team) >= 7 else 2 if len(team) >= 4 else 1", "Squad 按人数分组（≥7 三组；10 人 3/4/3、5v5 2/3）"),
    ("gpt_tactics.py", "def evade(s, wish):", "Squad 16 方向弹道躲弹"),
    ("gpt_tactics.py", "def incoming(s):", "Squad 来袭弹道模拟"),
    ("gpt_tactics.py", "publish = self.leader == m['idx']", "仅指挥发布 focus"),
    ("gpt_tactics.py", "role == '拆墙'", "Field 拆墙分支"),
    ("gpt_tactics.py", "role == '反压'", "Field 反压分支"),
    ("gpt_tactics.py", "role == '截击'", "Field 截击分支"),
    ("gpt_tactics.py", "role == '补给'", "Field 补给分支"),
    ("gpt_tactics.py", "role == '跟枪'", "Basic 跟枪分支"),
    ("gpt_tactics.py", "role == '定点'", "Basic 定点分支"),
    ("gpt_tactics.py", "role == '绕行'", "Basic 绕行分支"),
    ("gpt_tactics.py", "def deployment(s):", "Squad 分组/目标分配"),
    ("gpt_tactics.py", "def supply(s, reach, share=False):", "补给估值"),
    ("train_tactics.py", "\"easy\": dict(speed=0.40", "训练 easy 档"),
    ("train_tactics.py", "\"medium\": dict(speed=0.56", "训练 medium 档"),
    ("train_tactics.py", "\"hard\": dict(speed=0.70", "训练 hard 档"),
    ("train_tactics.py", "idle_every=200, idle_len=75", "easy 发呆窗"),
    ("train_tactics.py", "idle_every=0, idle_len=0", "hard 不发呆"),
    ("train_tactics.py", "if self.level != \"easy\" and tk.ray_type", "中/困难不浪费钢墙弹"),
    ("tankkit.py", "def bfs_path", "BFS 寻路"),
    ("tankkit.py", "def lead_aim", "提前量"),
    ("tankkit.py", "def orbit_dir", "绕圈走位"),
    ("tankkit.py", "def pick_move", "16 方向采样"),
    ("tankkit.py", "class Mover", "Mover 寻路/走位/脱困"),
    ("tankkit.py", "class TargetTracker", "TargetTracker 抖步/反抖步"),
    ("tankkit.py", "def powerup_value", "道具估值"),
    ("armor_tactics.py", "BOT_KIT_PREF = {'残响': '铁卫'}", "残响偏好车型"),
    ("armor_tactics.py", "bait_ambush", "残响偏好战术"),
    ("engine.py", "TACTICAL = dict(CONST, tank_speed=118.0, fire_cooldown=1.2, bullet_speed=580.0", "战术重炮规则"),
    ("engine.py", "POWERUP_TTL = 18.0", "道具 TTL"),
    ("ranked.py", "SIZE_BY_TIER = {", "按段位选图"),
]

# 经典/残响/训练 bot 的 role 与 roleName（V3/GPT 二代/GPT 初代在构建时按源码推导）
BOT_ROLE = {
    "全能_均衡": ("经典框架·均衡", "六边形基准"),
    "全能_大师": ("经典框架·大师", "全能加码"),
    "游骑兵": ("经典框架·游击", "高频换边游击"),
    "猛攻": ("经典框架·突进", "贴脸突进"),
    "铁壁": ("经典框架·防守", "卡位固守"),
    "鹰眼": ("经典框架·狙击", "远程狙击"),
    "壁垒": ("经典框架·防线", "极限生存防守"),
    "夜枭": ("经典框架·狙击", "超远狙击"),
    "影刃": ("经典框架·刺客", "近战刺客"),
    "新星": ("经典框架·新锐", "新手守门员"),
    "狂澜": ("经典框架·突进", "换血突进"),
    "猎犬": ("经典框架·猎杀", "残血猎杀"),
    "老兵": ("经典框架·稳健", "稳健老将"),
    "觉醒": ("经典框架·爆发", "全能王牌"),
    "重炮": ("经典框架·重装", "中远炮台"),
    "铁砧": ("经典框架·铁壁", "站桩防守"),
    "火花": ("经典框架·道具", "道具滚雪球"),
    "游隼": ("经典框架·游击", "高速游击"),
    "弹球手": ("机制·弹射", "钢墙弹射"),
    "爆破手": ("机制·工兵", "拆墙开路"),
    "伏击者": ("机制·伏击", "草丛刺客"),
    "护卫": ("机制·护卫", "卡位保镖"),
    "拾荒者": ("机制·拾荒", "道具猎人"),
    "指挥官": ("机制·指挥", "集火指挥"),
    "残响": ("诱饵残局", "诱饵—反打—残局"),
    "训练_简单": ("训练人机", "入门陪练"),
    "训练_中等": ("训练人机", "进阶陪练"),
    "训练_困难": ("训练人机", "挑战陪练"),
}

GPT1_ROLE_NAMES = {
    "统筹": "集火统筹",
    "破阵": "前排开路",
    "侧袭": "侧翼夹击",
    "救援": "伤员掩护",
    "反压": "反压护友",
    "截击": "前路截击",
    "拆墙": "破砖开路",
    "补给": "道具补给",
    "定点": "架炮驻守",
    "直击": "贴脸直击",
    "绕行": "固定绕圈",
    "跟枪": "跟随集火",
}

GPT2_ROLE_NAMES = {
    0: "近卫猛攻",
    1: "补枪",
    2: "护卫哨",
    3: "炮台",
    4: "游骑追猎",
    5: "破阵锤",
    6: "护卫反制",
    7: "鹰眼猎手",
    8: "指挥协击",
    9: "弹球折射",
    10: "救援拦截",
    11: "侧袭猎隼",
}

CLASSIC_FAMILY = {
    "全能_均衡": "classic_v2",
    "全能_大师": "classic_v2",
    "游骑兵": "classic_v2",
    "猛攻": "classic_v2",
    "铁壁": "classic_v2",
    "鹰眼": "classic_v2",
    "壁垒": "classic_param",
    "夜枭": "classic_param",
    "影刃": "classic_param",
    "新星": "classic_param",
    "狂澜": "classic_param",
    "猎犬": "classic_param",
    "老兵": "classic_param",
    "觉醒": "classic_param",
    "重炮": "classic_param",
    "铁砧": "classic_param",
    "火花": "classic_param",
    "游隼": "classic_param",
    "弹球手": "classic_mech",
    "爆破手": "classic_mech",
    "伏击者": "classic_mech",
    "护卫": "classic_mech",
    "拾荒者": "classic_mech",
    "指挥官": "classic_mech",
}

# ---------------------------------------------------------------------------
# 策展正文（按家族分批 update；每个 AI 都有独立 summary/signature/caps/responses 与差异化 implementation）
# impl  = 手写差异化条目（classic_param 另自动追加 2 条 P 数值档；V3/GPT 二代/训练另自动追加数值档条目）
# caps  = capabilities
# ---------------------------------------------------------------------------
CURATED = {}

# ===== GPT 初代（12） ========================================================
CURATED.update({
    "GPT-统筹": {
        "summary": "Squad 分组逻辑优先推举的指挥官：每 24 tick 重算一次战线分组（10 人 3/4/3、5v5 为 2/3）与各 lane 目标，自己只负责发布 focus 并照常输出。它是 GPT 初代里唯一以「先分组、再派目标」驱动全队的 AI。",
        "signature": "先分组、再派目标，把 focus 喊给全队",
        "impl": [
            "指挥推举：deployment() 在 officers 中优先选 bot_id 为 GPT-统筹、且出生槽位靠近队伍中位者当 leader；只有 leader 会通过 publish 条件把 focus 写进决策字典，其他 Squad 成员从同一帧快照各自推导出相同分组，不依赖跨局全局变量。",
            "战线分组：按出生槽位把存活队友均分（≥7 人 3 组、10 人时即 3/4/3；4–6 人 2 组，5v5 即 2/3；<4 人 1 组），每条 lane 选一个不重复目标；目标成本含到 lane 质心距离、0.7×血量、本组能直接看到它的人数、最近使用惩罚与 leader 所在 lane 的 focus 加权。",
            "自身战斗：统筹没有破阵/侧袭/救援的专属分支，但同样执行 Squad 的目标/武器/走位流程——保存敌方速度历史、按 245±30px 梯次绕圈、被弹道威胁时交给 evade() 的 16 方向弹道模拟躲弹。",
        ],
        "caps": [
            "发布全队集火标记 focus",
            "按出生槽位均分战线（5v5 为 2/3）",
            "给每条战线分配不重复目标",
            "无全局状态的同帧协同",
            "兼任中距离 Squad 火力",
        ],
        "responses": [
            ("开局或存活人数变化（tick%24=0 或人数变动）", "重算 lane/rank/objective 与指挥者；若自己是指挥且 focus 与目标不同，立即发布新 focus"),
            ("队内有 GPT-破阵 / 侧袭 / 救援", "让破阵按敌方装填状态在 125/198px 间切换、侧袭按叉积翻边、救援在伤员 <60 血时靠拢；自己维持 245px 梯次"),
            ("目标可一枪收掉或剩余时间 <5s", "统筹也把理想距离压到 120px 参与收尾，而不是只在外围指挥"),
            ("敌方炮弹路径将擦到我（incoming 间距 <17px）", "evade() 对 16 个候选方向扣分避让；无法全躲时优先保血而非维持绕圈"),
            ("敌方装填中（cooldown>0.19）且我在 245px 带内", "短停 (0,0) 抢瞄准窗口，装填一好立刻开火"),
        ],
        "strengths": [
            "全局协调最完整的 GPT 初代，focus 与分组确定性高",
            "混编队友也会被纳入站位与目标分配",
            "自身仍按 Squad 标准输出与躲弹，不是纯光环",
        ],
        "weaknesses": [
            "输出依赖 24 tick 重算与队友执行，单打独斗退化为普通中距 Squad",
            "没有治疗/护盾逻辑，残血只靠拉距，续航偏弱",
            "不破砖，遇砖墙优先绕路",
        ],
        "evidence": ["gpt_tactics.py · deployment() / Squad.decide() 的 publish 逻辑"],
    },
    "GPT-破阵": {
        "summary": "Squad 的前排开路者：当敌人装填中或炮口没对准自己时，把理想距离从 198px 压到 125px；同时是 Squad 里唯一能在 350px 内主动打穿砖墙的成员。",
        "signature": "敌装填/没瞄我 → 125px 压上去开砖",
        "impl": [
            "前排判定：maneuver() 里计算 exposed = 敌方 cooldown>0.38 或未 aimed_at(我, 35°)；exposed 时 ideal=125px，否则 198px——Squad 里唯一按敌方开火状态切换推进档的 role。",
            "破砖开路：weapon() 在首块为砖时把瞄准点改成砖块中心，允许开火距离从其他 Squad 的 145px 放宽到 350px（且 d<690）；钢墙只瞄不打。",
            "分组与近身：仍参与 Squad 分组（5v5 为 2/3）；目标评分含 -175×（d<95 且有视线）与 -240×（可一枪收掉）；被弹道逼近时用 evade() 16 方向模拟躲弹。",
            "近距容错：command 的允许角差按 5.6+atan(7/d) 放宽，越近越宽容，配合 125px 突进档提高贴脸命中率。",
        ],
        "caps": [
            "前排开路",
            "350px 内破砖",
            "趁装填突进",
            "近距收残血（120px）",
            "参与分组集火",
        ],
        "responses": [
            ("敌人装填中（cooldown>0.38）或炮口没对准我", "理想距离切到 125px，沿分配战线压进，抓装填窗口贴脸"),
            ("前方首块是砖且距离 ≤350px", "改瞄砖块中心直接打穿（最远 690px 内允许开火），给队伍撕口"),
            ("目标残血可一枪收掉或剩余时间 <5s", "理想距离统一压到 120px 抢收"),
            ("敌方炮弹将落到走位路径上", "交给 evade() 扣分避让，宁可绕半步也不硬吃伤害"),
            ("自己被集火：血量 <45 且对手更健康", "理想距离 +60px 拉开，等装填再回压"),
        ],
        "strengths": [
            "Squad 里唯一带 350px 破砖权限与 125px 突进档的成员",
            "开团/破点能力最强，砖图推进效率高",
            "近距容错随距离放宽，贴脸命中稳定",
        ],
        "weaknesses": [
            "走位偏前、先吃伤害，残血没有治疗道具逻辑",
            "钢墙完全无解，只能绕路",
            "125px 突进依赖敌方装填窗口，判断错就会送",
        ],
        "evidence": ["gpt_tactics.py · Squad.weapon() 的 350px 砖墙阈值 / maneuver() 的 exposed→125px 分支"],
    },
    "GPT-侧袭": {
        "summary": "Squad 的侧翼手：以同组 wing 队友为参照，用叉积判断自己与敌人、队友的夹角；夹角不够就翻边，与 wing 从两侧夹住同一目标，并优先收孤立/残血者。",
        "signature": "叉积算夹角，不够就翻边夹击",
        "impl": [
            "夹角判定：maneuver() 取 wing 中离目标最近的队友，计算 (e-m)×(ally-m) 的叉积；|cross|>3800 时翻转绕圈方向 side，让两人从不同侧接近同一目标。",
            "侧袭距离：ideal 固定 210px（比通用 245px 更贴）；开火门限沿用 Squad（d>520 或 d>375 且敌高速且 rank 为奇数时停火），砖墙 ≤145px 才打。",
            "目标分配由 deployment 的 lane 决定；目标评分对 mark 减 165、对 95px 内有视线目标减 175、对可一枪收掉者减 240。",
        ],
        "caps": [
            "与 wing 队友拉夹角",
            "侧向接近残血目标",
            "形成交叉火力",
            "截断退路",
            "Squad 统一躲弹",
        ],
        "responses": [
            ("与 wing 队友相对目标的叉积 >3800（都快挤在同一侧）", "翻转绕圈 side，改从另一侧压上，与 wing 形成交叉火力"),
            ("目标残血或可一枪收掉", "优先切入：d<95 且无遮挡时目标评分 -175，可一枪收掉再 -240"),
            ("目标远处高速移动（d>375 且速度 >70）且自己是奇数 rank", "暂不开火，继续绕位等更好角度"),
            ("首块是砖且 ≤145px", "改瞄砖块中心破墙；钢墙不浪费子弹"),
            ("敌方炮弹路径将擦到我", "evade() 扣分避让，先躲后打"),
        ],
        "strengths": [
            "夹击意识最明确的 Squad 成员",
            "与 wing 配合时能形成交叉火力，残血收割积极",
            "目标/开火共享 Squad 完整体系",
        ],
        "weaknesses": [
            "依赖同组队友；单走时 wing 为空或过远，侧袭分支几乎失效",
            "210px 距离在开阔超大图不如 245px 稳",
            "破砖权限只有 145px，攻坚弱于破阵",
        ],
        "evidence": ["gpt_tactics.py · Squad.maneuver() 的 cross>3800 翻边分支"],
    },
    "GPT-救援": {
        "summary": "Squad 的后排救援位：识别 wing 中最需要帮助的队友（血量 + 0.17×距离），在队友残血且距离 185–390px 时主动靠拢，甚至切到「队友 68% + 敌人 32%」的掩护点，优先打威胁伤员的敌人。",
        "signature": "队友残血就靠过去，站到 68/32 掩护位",
        "impl": [
            "伤员识别：friend = min(wing, key=hp+dist×0.17)；target() 对「救援 role、friend 非自己、friend 距敌 <230 且无遮挡」的敌人额外 -150 分；deployment 的 focus 加权只在 leader 所在 lane 生效。",
            "补位与掩护：friend.hp<60 且 185<dist(m,friend)<390 且 d>175 时直接 nav 向伤员；若 friend.hp 比自己低 20 以上且相距 >120，则移向 friend×0.68+enemy×0.32 的卡位点，挡在队友与敌人之间。",
            "其余沿用 Squad：245±30px 梯次；目标残血或时间 <5s 压到 120px；砖墙 ≤145px 才破；被弹道威胁用 evade() 躲弹；仍按 lane 分配目标。",
        ],
        "caps": [
            "识别最需要保护的队友",
            "主动靠拢伤员",
            "卡位挡枪",
            "优先打瞄伤员者",
            "掩护撤退",
        ],
        "responses": [
            ("wing 队友血量 <60 且距离 185–390px", "立刻向伤员方向靠拢，而不是继续绕圈"),
            ("伤员比自己低 20+ 血且相距 >120px", "移到「伤员 68% + 敌人 32%」的掩护位，挡在敌火与队友之间"),
            ("敌人正瞄着残血队友且无遮挡", "目标评分 -150，优先反打这个威胁源"),
            ("自己被集火或血量落后", "理想距离 +60px，靠拉距和 evade() 拖到装填窗口"),
            ("队友被贴脸（d<95 且有视线）", "利用 Squad 的 -175 近身加权优先清近敌"),
        ],
        "strengths": [
            "保排/掩护意识最强的 GPT 初代",
            "能显著提高残血队友存活率",
            "优先处理威胁源而不是抢人头",
        ],
        "weaknesses": [
            "伤害输出偏保守，收割依赖队友",
            "救援分支只在 Squad 分组内有效，单走时退化",
            "没有治疗/护盾能力，只能挡枪与反打",
        ],
        "evidence": ["gpt_tactics.py · Squad.target() 的救援 -150 / maneuver() 的 185–390px 靠拢分支"],
    },
    "GPT-反压": {
        "summary": "Field 中唯一会盯队友的 role：把离最残血队友 210px 内的敌人额外 -130 分；对装填中的敌人把理想距离从 215px 压到 80px 反压，逼退贴队友的威胁。",
        "signature": "盯威胁队友的敌人，趁装填 80px 反压",
        "impl": [
            "目标评分：cost = dist + 0.6×hp + 115×（有墙）- 85×（是 focus）- 130×（敌人在最残血队友 210px 内）；因此它常越过眼前目标去打贴队友的敌人。",
            "反压走位：有视线且 d≤300 时用 orbit_dir；ideal=80px 当 e.cooldown>0.18（敌装填中），否则 215px；无视线或 d>300 直接 nav 向敌人。",
            "开火：aim_for 提前量 + 炮塔转向补偿；首块是砖则改瞄砖心，仅 d<210 时允许破砖；钢墙不开火；炮口与 aim 差 ≤6° 才击发。",
        ],
        "caps": [
            "保护残血队友",
            "抓装填窗口反压",
            "近距破砖",
            "中距离提前量对射",
            "局部队友避让",
        ],
        "responses": [
            ("某敌人贴近残血队友（<210px）", "目标评分 -130，优先转火逼退它，即使它比眼前目标更远"),
            ("当前目标装填中（cooldown>0.18）且已有视线", "理想距离压到 80px 反压，争取在它开火前贴脸"),
            ("目标不在装填（cooldown 低）", "保持 215px 绕圈，用提前量换血"),
            ("弹道上是砖且距离 ≤210px", "瞄准砖块中心打穿；若是钢墙则停火继续绕"),
            ("队友挤在 70px 内", "施加斥力修正，避免堵住队友射界"),
        ],
        "strengths": [
            "Field 中唯一能主动「围魏救赵」的 AI",
            "反压窗口利用明确，对残血队友保护显著",
            "兼顾破近砖与集火目标",
        ],
        "weaknesses": [
            "80px 反压风险高，血量不足时容易送",
            "无 evade 级躲弹，只有 Mover 默认 2.2 权重",
            "远距离遇钢墙只能绕",
        ],
        "evidence": ["gpt_tactics.py · Field.decide() 的 danger 加权与 ideal 80/215 分支"],
    },
    "GPT-截击": {
        "summary": "用敌人当前速度外推 0.38s 的落点作为追击目标，抢到对手行进路线前方拦截；d≤160 后转为 170px 绕圈缠斗。",
        "signature": "按 0.38s 速度外推，抢到前方截击",
        "impl": [
            "拦截点：role=截击 且 d>160 时，nav 目标不是敌人当前位置，而是 (e.x+0.38×e.vx, e.y+0.38×e.vy)；d≤160 后切入 orbit_dir(170px)。",
            "开火与破砖：aim_for 提前量；首块为砖时改瞄砖心，只有 d<210 才允许破砖；钢墙不开火。",
            "目标评分沿用 Field：dist + 0.6hp + 115 墙罚 - 85 focus；不享受反压的队友威胁加权，也不参加 Squad 分组。",
        ],
        "caps": [
            "预判行进路线",
            "前方拦截",
            "中距提前量",
            "近距 170px 绕圈",
            "执行集火",
        ],
        "responses": [
            ("目标距离 >160px", "向「敌人当前位置 + 0.38s 速度」的拦截点移动，抢到其前方"),
            ("目标进入 160px", "切换 170px 绕圈对射，用提前量换血"),
            ("目标被标为 focus", "目标评分 -85，优先执行拦截"),
            ("弹道首块是砖且 ≤210px", "改瞄砖心打穿；钢墙不浪费炮"),
            ("敌人高速横移", "仍按敌人当前位置做提前量（未叠加截击点），靠走位逼近"),
        ],
        "strengths": [
            "对直线推进/撤退的敌人拦截效率高",
            "绕圈与提前量兼顾，能执行集火",
            "截击点计算简单直接，不依赖队友",
        ],
        "weaknesses": [
            "0.38s 外推在变向/绕圈目标上会跑空",
            "无高阶躲弹，远程对枪能力一般",
            "破砖仅 210px 内，攻坚弱",
        ],
        "evidence": ["gpt_tactics.py · Field.decide() 的 e.x+.38*e.vx 拦截分支"],
    },
    "GPT-拆墙": {
        "summary": "沿敌我连线打通砖墙：首块是砖就改瞄砖心，且作为「拆墙」role 不受 210px 限制；遇钢墙绕行，同时仍用提前量打有视线的目标。",
        "signature": "沿连线打穿砖墙，钢墙才绕",
        "impl": [
            "无视线时：first_block 找首块；若是砖，aim 改为砖块中心，fire 条件为 wall==1 且 role=拆墙（无距离限制）；若是钢墙，fire=False，nav 继续绕。",
            "有视线时：与 Field 相同，aim_for 提前量 + 距离/残血/墙/focus 目标评分，170px 绕圈；无 Squad 分组。",
            "局部避让：对 70px 内队友加斥力；Mover 提供默认 2.2 权重躲弹与卡墙脱困。",
        ],
        "caps": [
            "远程破砖",
            "为队伍开路",
            "中距对射",
            "执行集火",
            "绕钢墙",
        ],
        "responses": [
            ("与目标之间首块是砖", "立即改瞄砖心开火（无距离上限），打穿再继续推进"),
            ("只有钢墙挡路", "停火并 nav 绕行，不浪费炮弹"),
            ("打穿后恢复视线", "回到 170px 绕圈 + 提前量对射"),
            ("目标是 focus 且可打", "目标评分 -85，优先拆它面前的墙"),
            ("队友在 70px 内", "斥力避让，避免堵射界"),
        ],
        "strengths": [
            "砖墙图开路效率高",
            "不浪费子弹打钢墙",
            "兼顾对射与集火",
        ],
        "weaknesses": [
            "破砖时站桩输出，容易成为靶子",
            "没有躲弹专项（仅 Mover 2.2）",
            "对钢墙掩体后的目标无解",
        ],
        "evidence": ["gpt_tactics.py · Field.decide() 的 role=='拆墙' 开火放宽分支"],
    },
    "GPT-补给": {
        "summary": "Field 中唯一抢道具的 role：用 supply() 对 460px 内道具做「类型价值 × 到达性 − 距离」的收益比较，边抢补给边用提前量射击。",
        "signature": "算道具收益 × 路程，边抢边打",
        "impl": [
            "supply() 估值：按类型给定值（护盾 1、无敌 1.1、治疗 min(1.25, 失血/35)、强化 0.92、速射 0.85、散射 0.95、冰冻 0.85、磁力 0.6、速度 0.55、弹射 0.12）；护盾 >48 时只算 0.3；只考虑 ttl×speed 与 460px 内可达道具，取 value×reach−dist 最大。",
            "抢道具时仍用 Field 的 aim_for 提前量瞄准当前目标，炮口对上即可开火；有道具就 nav 直取，不绕圈。",
            "无道具时回归 170px 绕圈；破砖规则同 Field（砖 ≤210px 才打，钢墙不打）；不参加分组。",
        ],
        "caps": [
            "比较道具收益",
            "绕路抢补给",
            "抢道具时保持火力",
            "中距对射",
            "执行集火",
        ],
        "responses": [
            ("460px 内出现高收益道具（治疗/护盾/无敌）", "切换 nav 直取，边跑边用提前量打当前目标"),
            ("自己护盾 >48", "对护盾道具估值 ×0.3，不再专门绕路"),
            ("满血且没有高价值道具", "回归 170px 绕圈对射，不空跑"),
            ("弹道首块是砖且 ≤210px", "改瞄砖心打穿；钢墙不浪费子弹"),
            ("目标是 focus", "评分 -85，补给途中也优先打它"),
        ],
        "strengths": [
            "Field 中唯一有经济/续航意识的 AI",
            "道具收益比较细致，抢补给不丢输出",
            "治疗/护盾估值会随状态变化",
        ],
        "weaknesses": [
            "抢道具时容易脱队，被集火没有专属逃生",
            "只做收益比较，不比较敌方 ETA（只看 ttl×speed）",
            "无躲弹专项，远砖/钢墙处理弱",
        ],
        "evidence": ["gpt_tactics.py · supply() 的 value×reach−dist 估值与 Field 补给分支"],
    },
    "GPT-定点": {
        "summary": "最低阶的「架炮」逻辑：有视线且距离 <370px 就停车开火，失去视线再 BFS 追击；无提前量、无躲弹。",
        "signature": "进 370px 就停车架炮，没视野再追",
        "impl": [
            "Basic 规则：目标为最近敌人（不跟 focus），aim=bearing 直瞄当前位置，fire=弹道首块不是钢墙 且 炮口与 aim 差 ≤6°。",
            "定点分支：只要 ray==0（无遮挡）且 d<370px，move=(0,0) 原地架炮；否则用 Mover.nav_dir 向敌人推进；被钢墙挡住不开火。",
            "没有提前量、没有 evade、没有破砖瞄准；砖墙挡路时会边走边朝敌人方向开火（首块为砖仍允许开火，靠伤害把砖打掉）。",
        ],
        "caps": [
            "中距停车对射",
            "直瞄开火",
            "失去视野后追击",
            "用炮弹顺带打砖",
            "无遮挡时站桩输出",
        ],
        "responses": [
            ("与敌人之间无遮挡且距离 <370px", "立即停车 (0,0)，原地对射直到一方倒下或失去视线"),
            ("视线被挡（砖/钢）", "用 BFS 向敌人推进；砖墙会边追边打，钢墙停火"),
            ("距离 ≥370px", "继续接近，进入射程后再停车"),
            ("目标移动", "只瞄当前位置，不做提前量，靠 6° 炮口容差开火"),
        ],
        "strengths": [
            "中距站桩输出稳定",
            "逻辑简单不易出错",
            "砖墙可被顺带打掉",
        ],
        "weaknesses": [
            "无提前量、无躲弹，被贴脸或绕侧几乎没有应对",
            "架炮位置固定，容易被集火",
            "不跟 focus，团队协作弱",
        ],
        "evidence": ["gpt_tactics.py · Basic.decide() 的 role=='定点' 且 d<370 停车分支"],
    },
    "GPT-直击": {
        "summary": "最朴素的追敌逻辑：永远朝最近敌人走，有视线且距离 <55px 才停；直瞄、无提前量、无躲弹。",
        "signature": "追最近的人，55px 内贴脸直瞄",
        "impl": [
            "目标固定为最近敌人；aim 为敌我连线角度，fire 只要首块不是钢墙且炮口差 ≤6°——哪怕隔着砖也照打。",
            "走位：ray==0 且 d<55px 时停车；否则 Mover.nav_dir 直追；没有绕圈、没有道具、没有 focus 跟随。",
            "5v5 里常成为最先接敌的探路兵，靠 6° 容错和顺带破砖制造接触，但输出窗口依赖对手失误。",
            "实战定位：不读 focus、不捡道具、不绕圈，开局后基本沿最短路径直插最近敌人；对站桩/新手目标能稳定换血，但被 170px 以上风筝型 AI 牵着走时几乎无解。",
        ],
        "caps": [
            "直线追敌",
            "55px 贴脸直瞄",
            "顺带打砖",
            "最先接敌",
            "无遮挡时持续输出",
        ],
        "responses": [
            ("有视线且距离 <55px", "停车贴脸，直瞄连续开火"),
            ("距离 ≥55px", "沿 BFS 最短路径直追最近敌人，不绕侧"),
            ("首块是砖", "照常朝敌人方向开火，靠炮弹打掉砖墙；钢墙则不开火但继续追"),
            ("被集火或被绕后", "没有躲避逻辑，仍按最近目标推进"),
        ],
        "strengths": [
            "接敌快、贴脸火力直接",
            "砖墙能边追边拆",
            "逻辑开销最低",
        ],
        "weaknesses": [
            "无提前量、无躲弹、无目标筛选",
            "5v5 中容易孤军深入送掉",
            "被高速目标风筝时几乎打不中",
        ],
        "evidence": ["gpt_tactics.py · Basic.decide() 的默认直击分支"],
    },
    "GPT-绕行": {
        "summary": "Basic 里唯一会绕圈的：有视线且距离 <260px 时以 155px 为理想距离、按出生槽位奇偶选方向绕圈；否则直追。",
        "signature": "260px 内开始绕圈，槽位定左右",
        "impl": [
            "绕圈分支：ray==0 且 d<260 时，move=orbit_dir(m,e,155px,(-1)**slot)；方向由出生槽位奇偶固定，整局不换边。",
            "无视线或 d≥260 时用 BFS 直追；停车条件为有视线且 d<55px（Basic 通用），其余时间都在动。",
            "瞄准/开火与 Basic 相同：直瞄当前位置、无提前量、6° 容差；首块为砖也可开火。",
            "实战定位：绕圈方向由出生槽位固定（(-1)**slot）且整局不换边，比直击多一层中距对抗；对手一旦读出方向，就能用提前量稳定命中，属于新手向底层 AI。",
        ],
        "caps": [
            "中距绕圈",
            "固定方向侧移",
            "直线追击",
            "顺带破砖",
            "无遮挡对射",
        ],
        "responses": [
            ("有视线且距离 55–260px", "以 155px 为目标半径绕圈，方向由槽位奇偶固定，不主动换边"),
            ("距离 <55px", "停车直瞄，放弃绕圈"),
            ("无视线或距离 ≥260px", "沿 BFS 直追，不绕路"),
            ("目标高速变向", "仍按当前位置直瞄（无提前量），容易打空"),
        ],
        "strengths": [
            "比直击多一层中距绕圈，不易被固定提前量稳吃",
            "对站桩/慢速目标尚可",
            "逻辑简单、行为可预期",
        ],
        "weaknesses": [
            "绕圈方向永不翻转，对手熟悉后容易预判",
            "无提前量、无躲弹、无道具",
            "被贴脸后没有变化",
        ],
        "evidence": ["gpt_tactics.py · Basic.decide() 的 role=='绕行' 且 d<260 绕圈分支"],
    },
    "GPT-跟枪": {
        "summary": "会读队伍 focus 的低级兵：有标记就追标记目标，没有就选「血量 + 0.18×距离」最小者；有视线且 <160px 才停车，否则追到跟前。",
        "signature": "跟着 focus 走，没标记就挑伤员",
        "impl": [
            "目标：tk.focus_enemy(s) 优先；无标记时 min(hp + dist×0.18)；这让它在 5v5 里能配合任何 focus 发布者。",
            "停走：有视线且 d<160px 时停车，否则 BFS 追近；aim 直瞄当前位置、无提前量、6° 容差。",
            "它自己不发 focus；但 GPT-统筹、指挥官、V3 高级 role、GPT 二代等返回的 focus 都能把它拉过去。",
        ],
        "caps": [
            "跟随集火标记",
            "优先追伤员",
            "近中距停车对射",
            "顺带破砖",
            "配合任何 focus 发布者",
        ],
        "responses": [
            ("队友发布了 focus（state['focus'] 有效）", "目标切到该敌人，哪怕它在远处"),
            ("没有标记", "选择 hp + 0.18×距离 最小的敌人，优先追残血"),
            ("有视线且 d<160px", "停车直瞄；否则继续 BFS 追近"),
            ("目标被砖遮挡", "朝其方向开火拆砖；钢墙则停火但继续追"),
        ],
        "strengths": [
            "低级兵里最好的团队配合者",
            "能自动跟随任何 focus 发布者",
            "追残血倾向明显",
        ],
        "weaknesses": [
            "无提前量、无躲弹、无绕圈",
            "focus 目标在钢墙后或太远时会傻追",
            "无提前量/躲弹，输出上限低",
        ],
        "evidence": ["gpt_tactics.py · Basic.decide() 的 role=='跟枪' focus 分支 + tankkit.focus_enemy()"],
    },
})

# ===== GPT 二代（12） ========================================================
CURATED.update({
    "GPT-近卫猛攻": {
        "summary": "二代最低阶近战：priority=-d 只盯最近敌人，lead=0（直瞄当前位置）、ideal=65px 贴脸；不调用 nav.move、无躲弹，纯 orbit_dir 压上。",
        "signature": "零提前量，65px 贴脸直射",
        "impl": [
            "priority(s,...,d,...) = -d：只看距离；anchor 取最残血队友，但 role 0 不使用它跟随。",
            "瞄准：lead 表 r0=0 → 不预判，直接瞄敌人当前位置；开火容差 14px（近距 130px 内 +5），射程内且无遮挡即可击发；首块为砖且 <110px 时允许破砖。",
            "走位：ideal=min(0.76×reach, 65px)，side 由 idx 奇偶决定，orbit_dir 切向幅度 0.12；r<4 不调用 nav.move、无躲弹，也没有视线/射程修正。",
        ],
        "caps": [
            "直线贴脸",
            "最近目标锁定",
            "零提前量直射",
            "近距破砖",
            "无遮挡持续压制",
        ],
        "responses": [
            ("最近敌人在射程内且有视线", "以 65px 为目标半径压上，绕小圈贴脸开火"),
            ("首块是砖且 <110px", "把瞄准点改成砖块，先打穿再贴脸"),
            ("目标被钢墙挡住", "先 nav 绕路接近；不消耗子弹打钢墙"),
            ("自己残血", "没有后撤/躲弹逻辑（r<4），仍然贴脸"),
            ("目标在远处", "直接 nav 向敌人，靠 0.12 切向做小幅绕圈"),
        ],
        "strengths": [
            "接敌最快、贴脸 DPS 直接",
            "逻辑短、行为稳定",
            "残局收近身目标快",
        ],
        "weaknesses": [
            "零提前量，打移动目标靠 14px 容差硬吃",
            "无躲弹，65px 在 5v5 重炮规则下极易被集火",
            "不看血量/护盾/射界，只认最近",
        ],
        "evidence": ["gpt_v2.py · Driver.decide() r=0 的 lead/ideal 表；GPT-近卫猛攻.py · priority"],
    },
    "GPT-补枪": {
        "summary": "二代低级收割手：priority=-hp-0.08d 专追低血量；lead=0.32 半提前量、ideal=130px；无视线修正与躲弹，靠残血权重补刀。",
        "signature": "残血优先，补半拍提前量",
        "impl": [
            "priority = -hp - 0.08×d：血量权重远高于距离，残血目标在远处也会被优先锁定（hp 为当前生命，不含护盾）。",
            "lead 表 r1=0.32；aim 用 lead_point 后直瞄；首块为砖且 <110px 时改打砖；fire 用 14px 容差（近距 +5）。",
            "ideal=130px，side 按 idx 奇偶；r<4 无 nav.move 躲弹、无视线/射程修正、无 focus 加权；走位只有 orbit_dir 或 nav 绕路。",
        ],
        "caps": [
            "优先残血",
            "半提前量补枪",
            "130px 近中距",
            "近距破砖",
            "残局收人头",
        ],
        "responses": [
            ("场上有残血敌人", "即使它更远也优先锁定（-hp 权重 1 对 -0.08×d）"),
            ("目标移动", "按 0.32 系数做部分提前量；对高速目标仍偏保守"),
            ("首块是砖且 <110px", "改瞄砖块打穿；钢墙则绕路"),
            ("目标在 130px 带内", "维持绕圈；比近卫猛攻多一点距离，但依然没有躲弹"),
        ],
        "strengths": [
            "收割残血意识强",
            "半提前量比 r0 更适应移动目标",
            "130px 距离比贴脸稍稳",
        ],
        "weaknesses": [
            "不看护盾/集火/威胁，只认 hp",
            "无躲弹、无视线修正，常被掩体后残血勾走",
            "lead 0.32 对高速目标仍不足",
        ],
        "evidence": ["gpt_v2.py · Driver.decide() r=1；GPT-补枪.py · priority=-hp-d*.08"],
    },
    "GPT-护卫哨": {
        "summary": "二代的跟班：anchor 取最近队友（不是残血），priority=-dist(anchor,e)-0.2d；离 anchor>110px 就跑回去，优先打离保护对象最近的威胁。",
        "signature": "贴着最近队友，打离队友最近的敌人",
        "impl": [
            "anchor 特殊：r==2 时 anchor=离自己最近的队友；priority = -dist(anchor,e) - 0.2×d：先算敌人离队友多近，再考虑自己距离。",
            "跟随：r in (2,6,10) 且 dist(me,anchor)>110 时，走位改为 nav 向 anchor；否则 ideal=160px 绕圈。",
            "lead 表 r2=0.46；r<4 无 nav.move 躲弹、无视线/射程修正；首块为砖且 <110px 时破砖；开火容差 14px。",
        ],
        "caps": [
            "跟最近队友",
            "打队友身边的威胁",
            "半提前量",
            "近距破砖",
            "保持 160px 护卫圈",
        ],
        "responses": [
            ("与跟随对象距离 >110px", "立刻 nav 回队友身边，不继续追敌"),
            ("敌人贴近队友", "优先锁定离队友最近的敌人（-dist(anchor,e) 权重高于自己距离）"),
            ("队友在 110px 内且敌人进入 160px", "绕圈对射，用 0.46 提前量"),
            ("首块是砖且 <110px", "改瞄砖心打穿；钢墙绕路"),
            ("自己被集火", "无躲弹逻辑（r<4），只能靠绕圈与队友火力掩护"),
        ],
        "strengths": [
            "低级兵里唯一有护人行为的",
            "跟随稳定，对贴近队友的敌人反应直接",
            "能跟着任何队友（不挑目标）",
        ],
        "weaknesses": [
            "anchor 是最近队友而非最需要保护者，可能跟着满血队友跑",
            "无躲弹、无高阶目标评分，伤害低",
            "lead 0.46 一般",
        ],
        "evidence": ["gpt_v2.py · Driver 的 r==2 anchor 与 r in (2,6,10) 跟随；GPT-护卫哨.py · priority"],
    },
    "GPT-炮台": {
        "summary": "二代的远距炮台：priority=-3×转炮角-0.25d，专挑炮口转得少的目标；lead=0.98 满提前量、ideal=330px；但没有视线/射程修正与躲弹。",
        "signature": "拉远到 330px，先打转炮角小的",
        "impl": [
            "priority = -turn×3 - 0.25×d，其中 turn=我炮塔当前角与指向目标角的差：优先打已经在准星附近的目标，减少转炮时间。",
            "lead 表 r3=0.98；ideal=min(0.76×reach, 330px)，是二代低级最高距离档；side 按 idx 奇偶，绕圈幅度 0.12。",
            "r<4 不加视线/射程修正、不躲弹；首块为砖且 <110px 才破砖；开火 14px 容差（近距 +5）。",
        ],
        "caps": [
            "远距对枪",
            "低转炮角优先",
            "满提前量",
            "拉距自保",
            "近距破砖",
        ],
        "responses": [
            ("多个目标可选", "优先打炮口转得最少（turn 小）的那个，减少转炮时间"),
            ("距离不足 330px", "用 orbit_dir 保持径向 0.12 的微绕圈并拉开；注意没有 nav.move 躲弹"),
            ("目标横移", "用 0.98 提前量预判（r3 没有变速衰减）"),
            ("弹道首块是砖且 <110px", "改瞄砖块；更远的砖不打"),
            ("被贴脸", "缺乏后撤/躲弹，仍按 330px 理想距离缓慢拉开"),
        ],
        "strengths": [
            "提前量最足的低级 role",
            "远距对站桩/缓动目标命中高",
            "不浪费转炮时间",
        ],
        "weaknesses": [
            "没有视线/射程罚分，可能锁着掩体后目标",
            "无躲弹与高速目标衰减",
            "被近身时很脆",
        ],
        "evidence": ["gpt_v2.py · Driver.decide() r=3；GPT-炮台.py · priority=-turn*3-d*.25"],
    },
    "GPT-游骑追猎": {
        "summary": "二代中级追击手：priority=(v·d̂)-0.6hp-0.3d，偏爱正在远离/逃跑的目标；lead=0.64、ideal=115px，靠 nav.move 躲弹并追到撤退侧。",
        "signature": "谁在逃就追谁，115px 贴追",
        "impl": [
            "priority = (vx·dx+vy·dy)/d - 0.6hp - 0.3d：前项是敌人相对我的径向速度，正值=正在远离，因此优先追「正在逃跑」的目标。",
            "r≥4 修正：+230×LOS -180×（d>reach）+16×锁定；lead 表 r4=0.64（无 r≥8 变速衰减）；ideal=115px，接近近战距离。",
            "走位：r≥4 调用 nav.move(dodge_w=2.0)；首块为砖且 <110px 才破砖；r==4 无锚点跟随、无弹射；返回 focus=锁定目标（但未进入 r≥8 评分）。",
        ],
        "caps": [
            "追逃跑目标",
            "115px 贴追",
            "中距躲弹",
            "有视线修正",
            "发布 focus",
        ],
        "responses": [
            ("目标正在远离（径向速度为正）", "评分提高，把它列为第一追击对象"),
            ("目标残血且距离近", "-0.6hp-0.3d 双重加权，贴到 115px 追死"),
            ("目标有掩体/超射程", "受 -180/+230 修正影响，转而追有视线的目标"),
            ("被弹道威胁", "nav.move 以 dodge_w=2.0 躲弹，同时维持绕圈"),
            ("首块是砖且 <110px", "打穿；钢墙直接绕"),
        ],
        "strengths": [
            "唯一以径向速度为第一项的 GPT 二代",
            "追杀逃跑目标很克制",
            "115px 距离压制力强",
        ],
        "weaknesses": [
            "对正在逼近的敌人评分低，可能放生眼前威胁",
            "115px 贴追在 5v5 易被集火",
            "无保排/弹射/收割加权",
        ],
        "evidence": ["gpt_v2.py · Driver.decide() r=4；GPT-游骑追猎.py · priority=(vx*dx+vy*dy)/d-..."],
    },
    "GPT-破阵锤": {
        "summary": "二代的「破砖 + 压装填」工兵：priority=min(cooldown,1)×90-0.45d-0.3hp；无视线时对所有砖墙（不限 110px）主动破砖；ideal=96px。",
        "signature": "专打装填中的敌车，顺手把砖墙锤开",
        "impl": [
            "priority = min(e.cooldown,1)×90 - 0.45d - 0.3hp：优先选正在装填、距离近、血少的目标。",
            "破砖：r==5 时即使砖墙超过 110px 也允许改瞄砖心开火（通常是 r=5 或 r≥8 或 length<110）；因此它擅长先拆掩体再压制装填中的敌人。",
            "lead 表 r5=0.8；ideal=96px；r≥4 有视线/射程/锁定修正与 nav.move(dodge_w=2.0)；无锚点/弹射/收割分支；返回 focus。",
        ],
        "caps": [
            "破砖开掩体",
            "压装填目标",
            "近距 96px 压制",
            "中距躲弹",
            "发布 focus",
        ],
        "responses": [
            ("目标在装填（cooldown 高）", "评分 +min(cd,1)×90，优先贴上去压制"),
            ("与目标之间是砖墙（无论多远）", "改瞄砖块中心持续开火，先把墙打掉"),
            ("目标在钢墙后", "不消耗炮弹，nav 绕路并保持视线修正后的目标选择"),
            ("被敌方子弹威胁", "nav.move 以 2.0 权重躲弹；96px 距离下容错较低"),
            ("多个目标可选", "优先「装填中 + 近 + 残血」的组合"),
        ],
        "strengths": [
            "砖墙图表现突出",
            "对装填窗口有明确量化",
            "能主动创造射界",
        ],
        "weaknesses": [
            "96px 很近，破砖时容易吃伤害",
            "无弹射/保排；对钢墙无效",
            "开火容差 10px 偏严",
        ],
        "evidence": ["gpt_v2.py · Driver.decide() r=5 的破砖条件；GPT-破阵锤.py · priority"],
    },
    "GPT-护卫反制": {
        "summary": "二代的保镖：anchor 取最残血队友；priority=130×敌炮口瞄着 anchor-0.5×敌到 anchor 距离-0.22hp；离 anchor>110px 就回防，ideal=180px。",
        "signature": "谁瞄着伤员就先打谁，110px 内贴身回防",
        "impl": [
            "anchor 取 hp% 最低 + 距离微调的队友；priority = 130×aimed_at(e, anchor, 16°) - 0.5×dist(e,anchor) - 0.22hp：把「正在瞄准它」的敌人排到最前。",
            "回防：r in (2,6,10) 且 dist(me,anchor)>110 → nav 向 anchor；否则 ideal=180px 绕圈。",
            "lead 表 r6=1.0（满提前量）；r≥4 有视线/射程/锁定修正与 nav.move(dodge_w=2.0)；无护盾/收割/弹射专项；返回 focus。",
        ],
        "caps": [
            "保护残血队友",
            "反制瞄准伤员的敌人",
            "回防锚点",
            "满提前量",
            "中距躲弹",
        ],
        "responses": [
            ("敌人炮口已对准残血队友（16° 内）", "评分 +130，立刻转火"),
            ("离最残血队友 >110px", "先 nav 回防，再谈输出"),
            ("敌人贴近 anchor", "-0.5×距离加权，优先清理贴脸威胁"),
            ("被弹道威胁", "nav.move 以 2.0 权重躲弹"),
            ("砖墙遮挡且距离近", "仅 <110px 才破砖；否则绕路回防"),
        ],
        "strengths": [
            "反制瞄准伤员的反应最直接",
            "回防机制明确",
            "满提前量输出不弱",
        ],
        "weaknesses": [
            "只看 anchor 周围，容易忽略对自身/其他队友的威胁",
            "无护盾道具逻辑",
            "对钢墙/远砖无能",
        ],
        "evidence": ["gpt_v2.py · Driver 的 anchor 与 r=6；GPT-护卫反制.py · priority 的 aimed_at(anchor,16)"],
    },
    "GPT-鹰眼猎手": {
        "summary": "二代的中远距狙击手：priority=2×damage - 横向速度 - 0.65×转炮角 - 0.4hp；专打威力大、横移慢的炮手；lead=1.0、ideal=400px；但未进入 r≥8 高级评分。",
        "signature": "400px 外，先打横移慢的高威力炮手",
        "impl": [
            "priority = e.damage×2 - |vx·dy - vy·dx|/d - turn×0.65 - 0.4hp：第二项是目标相对我的切向速度（横移越慢分越高），配合伤害、转炮、血量权重。",
            "lead 表 r7=1.0 且无 r≥8 变速衰减；ideal=min(0.76×reach, 400px)，是 GPT 二代最远档；r≥4 有视线/射程/锁定修正与 nav.move(dodge_w=2.0)。",
            "破砖规则：r≥8 才全距；r==7 仅 <110px 破砖；无弹射/保排/收割分支；返回 focus 但不享受高级 incoming/lanes 加权。",
        ],
        "caps": [
            "400px 远程狙击",
            "优先高威力炮手",
            "惩罚横移",
            "满提前量",
            "中距躲弹",
        ],
        "responses": [
            ("多个目标可选", "先打 damage 高、横移慢、转炮角小的炮手"),
            ("距离 <400px", "以 ideal=400 拉距绕圈；r≥4 会用 nav.move 躲弹"),
            ("目标高速横移", "切向速度项拉低评分，转向更「站桩」的目标"),
            ("目标在砖后", "仅 <110px 才破砖；远距离砖墙不处理，改换有视线的目标"),
            ("敌方炮弹逼近", "nav.move(dodge_w=2.0)；但没有 r≥8 的 incoming 目标罚分"),
        ],
        "strengths": [
            "高威力目标优先与远程射程结合",
            "惩罚横移/转炮，对慢速重炮手克制",
            "400px 压制",
        ],
        "weaknesses": [
            "无变速衰减，对高速变向目标提前量易过冲",
            "无高级 incoming 修正，残血时仍可能站桩",
            "破砖能力弱（<110px）",
        ],
        "evidence": ["gpt_v2.py · Driver.decide() r=7；GPT-鹰眼猎手.py · priority 的切向速度项"],
    },
    "GPT-指挥协击": {
        "summary": "二代高级的集火指挥：priority=45×min(3,lanes)+65×(focus==e)-130×(incoming≥hp)-0.45hp；结合友军射界与团队标记，避免重复补刀；ideal=245px。",
        "signature": "算队友射界 + 集火标记，防重复补刀",
        "impl": [
            "r≥8 才计算 lanes（曼哈顿距离 ≤760 且 LOS 的友军数）、incoming（队友炮弹 0.45s 内将命中目标的伤害）、risk；priority 对 lanes 封顶 3、对 focus +65、对 incoming≥hp 的目标 -130（别人已能收掉）。",
            "高级评分再加 +95×（0<hp-incoming≤0.8×damage）（队友弹幕压到可收割线）、-0.38×转炮角、-1.2×shield；lead=1.0 带 0.26s 变速衰减；ideal=245px；低血/装填时 +94 拉距；nav.move(dodge_w=3.2)。",
            "破砖：r≥8 全距（首块为砖即打）；无弹射/保排；返回 focus（注意 GPT 初代 Squad 的 ADVANCED 名单不含它，二者互不读取对方分组）。",
        ],
        "caps": [
            "计算友军射界",
            "集火标记加权",
            "避免重复补刀",
            "收割线判断",
            "高权躲弹",
        ],
        "responses": [
            ("队友能直接看到某敌人（lanes 高）", "优先集火；lanes 最多按 3 计"),
            ("目标已被队友弹幕覆盖（incoming≥hp）", "评分 -130，改打别人，避免浪费火力"),
            ("目标即将被队友打到收割线（0<hp-incoming≤0.8×伤害）", "高级评分 +95 抢收，补掉即将进收割线的目标"),
            ("自己残血或装填中", "ideal+94 拉距；nav.move 以 3.2 权重躲弹"),
            ("目标在砖后", "直接打穿首块砖（r≥8）；钢墙绕行"),
        ],
        "strengths": [
            "团队火力分配意识最强的高级 role",
            "防溢出补刀独特",
            "射界/残血/护盾综合",
        ],
        "weaknesses": [
            "依赖队友能提供 lanes/focus；单挑时 +65 focus 与 lanes 项失效",
            "245px 在残局收头不如近战",
            "无弹射/保排",
        ],
        "evidence": ["gpt_v2.py · Driver.decide() r=8 的 lanes/incoming/risk；GPT-指挥协击.py · priority"],
    },
    "GPT-弹球折射": {
        "summary": "二代弹射专精：无视线时用 bank() 镜像求钢墙一次反弹路线；lead=0.92、ideal=270px；priority 更重视残血与存活，躲避 incoming≥hp 的目标。",
        "signature": "隔钢墙算一次折射，绕过掩体补残血",
        "impl": [
            "bank()：对首块钢墙取两轴、7 个偏移（-96..96）构造镜像交点，要求「反弹点→目标」「我→反弹点」两段都通（los）；只接受正面撞墙路径，取最短且 ≤reach 的解；仅 r==9 且 m['cooldown']<0.28 时触发。",
            "priority = -0.7hp - 0.16d - 100×（incoming≥hp）+ 15×lanes；高级评分 +95×（可收割）、-0.38×turn、-1.2×shield；lead 表 r9=0.92 带变速衰减；ideal=270px。",
            "无视线时首块是砖且 r≥8 → 直接破砖；有视线时正常提前量；r≥8 低血/装填 +94 拉距、nav.move(dodge_w=3.2)；返回 focus。",
        ],
        "caps": [
            "钢墙一次折射",
            "绕掩体打残血",
            "砖墙破壁",
            "高权躲弹",
            "集火/收割",
        ],
        "responses": [
            ("首块遮挡是钢墙且装填将好（cooldown<0.28）", "搜索 bank 折射解，优先打残血/被集火目标"),
            ("首块是砖", "直接破砖开视线（r≥8 无距离限制）"),
            ("目标残血且 incoming 不足以致死", "-0.7hp 加权，优先补掉"),
            ("目标 incoming≥hp（队友已能收）", "-100 避让，免得浪费弹道"),
            ("自己血量 <34% 或装填中", "ideal+94 拉距，nav.move 3.2 权重躲弹"),
        ],
        "strengths": [
            "钢墙掩体后的残血目标克星",
            "折射搜索只接受两段通畅的正面路径，命中率有保证",
            "高级评分全面",
        ],
        "weaknesses": [
            "弹射需装填窗口，节奏偏慢",
            "bank 只处理首块钢墙的正面一次反弹",
            "砖/水/草组合下解少；270px 近战弱",
        ],
        "evidence": ["gpt_v2.py · bank() 与 r==9 分支；GPT-弹球折射.py · priority"],
    },
    "GPT-救援拦截": {
        "summary": "二代高级保排位：anchor 取最残血队友；priority=105×敌瞄 anchor-0.32×敌到 anchor+1.7×risk-0.35hp；离 anchor>110px 回防，ideal=195px。",
        "signature": "回防伤员，先打正在瞄他的高威胁炮手",
        "impl": [
            "anchor 取最残血队友；priority 的 risk=e.damage/(0.65+e.cooldown)——装填越快、伤害越高的敌人威胁更大；对 aimed_at(anchor,20°) 的敌人 +105。",
            "跟随：r in (2,6,10) 且 dist(me,anchor)>110 → nav 回防；否则 ideal=195px 绕圈；lead=1.0 带变速衰减；r≥8 有 lanes/incoming/收割/防溢出评分。",
            "r≥8 全距破砖；r==10 不弹射（仅 r==9 用 bank）；低血/装填 +94 拉距；nav.move(dodge_w=3.2)；返回 focus。",
        ],
        "caps": [
            "保护残血友军",
            "拦截正在瞄准的敌人",
            "威胁度加权",
            "破砖",
            "高权躲弹",
        ],
        "responses": [
            ("某敌人正瞄着残血队友（20° 内）", "+105 优先转火；同时按 risk 排序高威胁炮手"),
            ("离 anchor >110px", "先回防到队友身边，再输出"),
            ("目标 incoming≥hp", "高级评分 -130 避让；若自己残血/装填，ideal+94 后撤"),
            ("首块是砖", "全距破砖（r≥8）；钢墙则绕"),
            ("队友被贴脸", "-0.32×距离项让近身威胁优先，配合 nav.move 躲弹"),
        ],
        "strengths": [
            "把「谁在瞄伤员」和「威胁度」结合得最好",
            "回防与输出平衡",
            "高级评分完整",
        ],
        "weaknesses": [
            "不弹射，钢墙后目标无解",
            "anchor 仅按血量选，可能忽略被集火但满血的队友",
            "伤害偏保排而非收割",
        ],
        "evidence": ["gpt_v2.py · Driver 的 anchor 与 r=10；GPT-救援拦截.py · priority 的 risk 项"],
    },
    "GPT-侧袭猎隼": {
        "summary": "二代高级的侧翼刺客：priority=85×孤立+55×敌炮口没瞄我+17×lanes-0.55hp-0.16d；绕圈方向 side 由「我→anchor」与「我→敌人」的叉积比较决定（不再按槽位固定）；lead=1.0、ideal=155px。",
        "signature": "专挑孤立、没瞄我的炮手，从侧后切入",
        "impl": [
            "priority 的孤立项：若目标 175px 内没有其他敌人 → +85；若目标炮口未瞄我（55° 容差）→ +55；lanes×17 鼓励打队友也能看到的；-0.55hp-0.16d 收残血近敌。",
            "绕后：r==11 时 side 不由槽位决定，而按 (e.y-y)×(anchor.x-x) 与 (e.x-x)×(anchor.y-y) 比较取 ±1，让 side 随 anchor 方位变化（不再由槽位固定），从队伍一侧绕向目标侧后；ideal=155px；r≥8 变速衰减提前量、收割/防溢出、nav.move 3.2。",
            "r≥8 全距破砖；r==11 无弹射/保排；低血/装填 +94 拉距；返回 focus。",
        ],
        "caps": [
            "专打孤立目标",
            "避开正面火力",
            "侧后切入",
            "高权躲弹",
            "集火/收割",
        ],
        "responses": [
            ("某敌人 175px 内没有队友", "+85 优先锁定，把它当孤立目标切"),
            ("目标炮口没瞄我（55° 外）", "+55，从它侧后接近；若它转过来瞄我就降低优先级"),
            ("目标有队友照应（lanes 高）", "+17×lanes，跟队友形成夹击"),
            ("自己残血/装填中", "ideal+94 拉距，nav.move 3.2 躲弹"),
            ("目标在砖后", "全距破砖；钢墙绕行找侧翼"),
        ],
        "strengths": [
            "切后排与孤立目标能力突出",
            "side 由 anchor 方位决定，比槽位固定方向更灵活",
            "高级评分完整",
        ],
        "weaknesses": [
            "155px 近身 + 激进绕后，容易与队伍脱节",
            "孤立/未瞄准的条件若被对手盯防就失效",
            "无弹射/保排",
        ],
        "evidence": ["gpt_v2.py · Driver.decide() r=11 的 side 叉积；GPT-侧袭猎隼.py · priority"],
    },
})

# ===== V3 三代（12） =========================================================
CURATED.update({
    "V3-冲锋兵": {
        "summary": "V3 最纯粹的突击手：score_target=-d 只认最近敌人，lead=0 直瞄、ideal=80px 贴脸；无视线/躲弹/保排，靠 16px 宽容差硬冲。",
        "signature": "最近就冲，80px 零提前量",
        "impl": [
            "score_target = -d：只选最近敌人；r=0 不享受 r≥4 的 +210 视线/-160 超射程修正，也没有 r≥8 的收割/incoming 加权。",
            "瞄准：lead 表 r0=0 → 直瞄目标当前位置；开火容差 16px（近距 130px 内 +5），射程内且无遮挡即打；首块为砖且 <105px 才顺带破砖。",
            "走位：ideal=80px，side 按 (idx+0)%2 固定，绕圈切向幅度 0.10；r<4 不调用 nav.move、无躲弹；不发布 focus。",
        ],
        "caps": [
            "最近目标突击",
            "贴脸零提前量",
            "宽容差开火",
            "近距破砖",
            "无遮挡压制",
        ],
        "responses": [
            ("敌人进入射程且有视线", "以 80px 为半径贴脸，按槽位固定方向小幅度绕圈"),
            ("目标移动", "零提前量直瞄当前点，靠 16px 容差命中"),
            ("首块是砖且 <105px", "改瞄砖心先打穿；钢墙绕路"),
            ("被集火或残血", "无躲弹无后撤逻辑，继续冲最近目标"),
        ],
        "strengths": [
            "接敌最快、贴脸压制直接",
            "16px 容差对新手/站桩目标容错高",
            "代码路径短、行为稳定",
        ],
        "weaknesses": [
            "无提前量、无躲弹、无目标权重",
            "5v5 重炮规则下 80px 极易蒸发",
            "被风筝时命中率低",
        ],
        "evidence": ["v3_tactics.py · V3Driver.decide() role 0；V3-冲锋兵.py · score_target=-d"],
    },
    "V3-哨兵": {
        "summary": "V3 的架枪位：score=-1.15d 偏好射程内目标；lead=0.15、ideal=260px；有视线且 d>210px 时原地驻守 (0,0)，等敌人进 210px 才绕圈。",
        "signature": "260px 架枪，>210px 原地不动",
        "impl": [
            "score_target = -d×1.15：距离权重高于冲锋兵，优先打近处；无视线/收割加权。",
            "专属驻守：r==1 且无遮挡（clear）且 d>210px → move=[0,0] 原地架枪（V3Driver 中仅 role 1 有该分支）；进入 210px 后按 ideal=260 绕圈；lead=0.15 仅微量提前量。",
            "r<4 无 nav.move 躲弹、不发布 focus；首块为砖且 <105px 才破砖；开火 16px 容差。",
        ],
        "caps": [
            "中远距架枪",
            "有视线时 210px 外驻守",
            "射程内优先",
            "微量提前量",
            "近距破砖",
        ],
        "responses": [
            ("与目标有视线且距离 >210px", "原地不动 (0,0) 架炮，等敌人靠近；若视线被挡仍会 nav 绕路"),
            ("目标进入 210px", "切换 orbit_dir(260px) 绕圈，开始用 0.15 提前量对射"),
            ("多个目标", "优先打最近者（-1.15d）"),
            ("首块是砖且 <105px", "改瞄砖心打穿；钢墙绕"),
            ("被贴脸", "无躲弹，继续以 260px 为目标半径缓慢绕"),
        ],
        "strengths": [
            "架枪点稳定，中距对枪不吃亏",
            "210px 驻守让预判型对手先暴露",
            "16px 容差提高容错",
        ],
        "weaknesses": [
            "原地驻守等于活靶子，被远程/弹射克制",
            "无躲弹；lead 0.15 对高速目标基本无效",
            "不发布 focus，团队协作弱",
        ],
        "evidence": ["v3_tactics.py · r==1 驻守分支；V3-哨兵.py · score_target=-d*1.15"],
    },
    "V3-拾荒手": {
        "summary": "V3 的道具流：r==2 且 340px 内有道具时优先冲向最近道具，同时把炮口对向 enemies[0]，在有视线、射程内时顺带开火；无道具时 score=-d-0.3hp。",
        "signature": "340px 内有道具就先捡，边跑边打",
        "impl": [
            "专属道具分支（仅 r==2）：s['powerups'] 非空且最近道具 <340px → 直接 nav 向道具，跳过目标评分/走位；瞄准 enemies[0] 当前位置，仅当 LOS 且距离 ≤reach 时开火。",
            "无道具时回退通用驱动：score_target=-d-0.3hp；lead=0.10；ideal=170px；r<4 不躲弹、不发布 focus；首块为砖 <105px 才破砖。",
            "捡道具期间不判断道具类型/敌方 ETA，也不因敌人贴脸而中断，是典型的「先到先得」低级道具观。",
        ],
        "caps": [
            "抢最近道具",
            "抢道具时保持开火",
            "中距对射",
            "顺带破砖",
            "340px 触发范围",
        ],
        "responses": [
            ("340px 内出现任意道具", "立刻 nav 直取，炮口对 enemies[0]，有视线且射程内就开火"),
            ("道具在 340px 外", "按普通逻辑选目标（-d-0.3hp）并靠近"),
            ("没有道具", "ideal=170px 绕圈，lead 0.10 微提前量"),
            ("拾取目标被钢墙挡住", "仍 nav 向道具绕路，不切目标"),
            ("首块为砖且 <105px", "改瞄砖心打穿，不为远砖停留"),
        ],
        "strengths": [
            "道具获取最积极、触发阈值宽松",
            "捡道具时仍输出",
            "拿到增益后滚雪球",
        ],
        "weaknesses": [
            "不看道具价值/风险（治疗与弹射一视同仁）",
            "无躲弹；为 340px 外道具可能脱离战场",
            "lead 0.10 对移动目标差",
        ],
        "evidence": ["v3_tactics.py · role==2 道具分支；V3-拾荒手.py · score_target=-d-hp*.3"],
    },
    "V3-齐射炮": {
        "summary": "V3 的低级火力位：score=-1.4hp-0.35d，偏好剩余生命最少者；lead=0.28、ideal=240px，靠中距火力压制，不破远砖不保排。",
        "signature": "谁血少打谁，240px 中距齐射",
        "impl": [
            "score_target = -1.4×hp - 0.35×d：血量权重是四个低级 role 里最高的，配 0.35 距离权重，优先收残血但也不放太远的目标。",
            "lead 表 r3=0.28；ideal=240px；r<4 无视线/射程修正、无躲弹；首块为砖且 <105px 才破砖；钢墙绕；不发布 focus。",
            "与冲锋兵/哨兵不同，它既不停车也不贴脸：始终以 240px 绕圈，用略高提前量做中距对射。",
        ],
        "caps": [
            "残血优先",
            "240px 中距压制",
            "0.28 提前量",
            "近距破砖",
            "连续火力",
        ],
        "responses": [
            ("有敌人残血", "以 -1.4hp 权重优先锁定，即使稍远"),
            ("目标在 240px 带内", "orbit_dir 绕圈对射，lead 0.28"),
            ("目标高速横移", "0.28 提前量偏保守，仍可能打空（无变速衰减）"),
            ("首块是砖且 <105px", "改瞄砖心；更远的砖不处理"),
            ("被贴脸", "无躲弹/后撤，只能保持 240px 绕圈"),
        ],
        "strengths": [
            "低级里目标筛选最实用（残血优先）",
            "240px 中距比贴脸安全",
            "0.28 提前量适度",
        ],
        "weaknesses": [
            "无躲弹、无视线修正",
            "对高速目标提前量不足",
            "被近身无应对；不发布 focus",
        ],
        "evidence": ["v3_tactics.py · V3Driver lead/ideal 表 r=3；V3-齐射炮.py · score_target=-hp*1.4-d*.35"],
    },
    "V3-拉扯手": {
        "summary": "V3 中级入门风筝手：score=-0.45d-0.7hp；lead=0.72、ideal=290px；首次获得 +210 视线/-160 超射程/锁定 +20 修正与 1.8 权重躲弹。",
        "signature": "290px 外风筝，看得见才开火",
        "impl": [
            "score_target = -0.45d - 0.7hp；r≥4 追加 +210×LOS -160×（d>reach）+20×（锁定），因此会优先选有视线且在射程内的目标。",
            "瞄准/走位：lead=0.72、ideal=290px（r≥4 中距离最远档之一）；无视线时 aim 回落到目标当前位置；开火容差 11px；首块为砖且 <105px 才破砖；r==4 不弹射不保排。",
            "r≥4 开始调用 nav.move(dodge_w=1.8)，具备基础躲弹；不发布 focus；side 按 (idx+4%2)%2，切向幅度 0.68。",
        ],
        "caps": [
            "290px 风筝",
            "基础躲弹",
            "视线/射程筛选",
            "0.72 提前量",
            "锁定保持",
        ],
        "responses": [
            ("目标有视线且在射程内", "+210 加权，优先保持 290px 拉扯"),
            ("目标在掩体后/超射程", "受 -160 惩罚，转打有视线的目标或 nav 接近"),
            ("敌方子弹飞来", "nav.move 以 1.8 权重躲弹（比低级多一层）"),
            ("目标高速变向", "0.72 提前量但没有变速衰减，命中率下降"),
            ("首块是砖且 <105px", "打穿；更远砖墙/钢墙都不处理"),
        ],
        "strengths": [
            "中距离风筝体系完整（视线、射程、锁定、躲弹）",
            "290px 让重炮/狙击有发挥空间",
            "比低级明显更稳",
        ],
        "weaknesses": [
            "无弹射/保排/收割专项",
            "提前量无变速衰减；砖墙只处理近距",
            "不发布 focus，协作弱",
        ],
        "evidence": ["v3_tactics.py · r>=4 修正与 lead/ideal 表 r=4；V3-拉扯手.py · score_target=-d*.45-hp*.7"],
    },
    "V3-破壁者": {
        "summary": "V3 的工兵：r==5 时无视线且首块为砖就改瞄砖心直接打穿（不设距离上限）；score=-0.8d-0.5hp、lead=0.65、ideal=120px，压进推进。",
        "signature": "砖墙挡路就地打穿，120px 压进",
        "impl": [
            "专属破砖分支：r==5 且首块遮挡为砖 → 不要求 blen<105，直接 dist_shot=blen、瞄砖中心开火；这是 V3 中唯一无条件破砖的中级 role。",
            "score_target = -0.8d - 0.5hp；r≥4 有 +210 LOS -160 超射程 +20 锁定；lead=0.65；ideal=120px（近战档）；开火 11px 容差。",
            "走位 r≥4 nav.move(dodge_w=1.8)；无弹射/保排/收割；不发布 focus；钢墙绕行；首块为砖且 <105px 的通用破砖规则也叠加。",
        ],
        "caps": [
            "主动破砖",
            "120px 压进",
            "基础躲弹",
            "视线/射程筛选",
            "锁定保持",
        ],
        "responses": [
            ("与目标之间首块是砖", "立即改瞄砖心开火（不设距离上限），打穿后再压进"),
            ("打穿后出现视线", "以 120px 压进，0.65 提前量 + 11px 容差对射"),
            ("首块是钢墙", "停火，nav 绕行找角度"),
            ("被弹道威胁", "nav.move(dodge_w=1.8)；距离近，躲弹收益高"),
            ("目标在远处", "-0.8d 让它倾向近处目标，不盲目追远"),
        ],
        "strengths": [
            "砖墙图开图效率高",
            "120px 近战压制",
            "同时具备基础躲弹与视线筛选",
        ],
        "weaknesses": [
            "120px 风险高；钢墙无解",
            "无弹射/保排；破砖站桩容易被集火",
            "不发布 focus，团队收益有限",
        ],
        "evidence": ["v3_tactics.py · r==5 破砖分支；V3-破壁者.py · score_target=-d*.8-hp*.5"],
    },
    "V3-补刀手": {
        "summary": "V3 的中级收割位：score=-1.9hp-1.5shield-0.25d，对「残血 + 低护盾」权重最极端；lead=0.80、ideal=185px，自身无破砖/保排专项。",
        "signature": "残血 ×1.9 + 低盾 ×1.5，专收人头",
        "impl": [
            "score_target = -1.9×hp - 1.5×e['shield'] - 0.25×d：血量与护盾同时高权重，专门挑「血少且没盾」的目标；距离只做轻微破平。",
            "lead=0.80、ideal=185px；r≥4 有 +210 LOS -160 超射程 +20 锁定；开火 11px 容差；r==6 不破远砖（仅 <105px）、不弹射、不保排。",
            "走位 r≥4 nav.move(dodge_w=1.8)；不发布 focus；与同级的齐射炮相比，它把护盾也纳入权重，且更靠近（185 vs 240px）。",
        ],
        "caps": [
            "残血收割",
            "低护盾优先",
            "185px 近中距",
            "基础躲弹",
            "锁定保持",
        ],
        "responses": [
            ("有残血/无护盾目标", "以 -1.9hp-1.5shield 双重加权优先锁定，哪怕稍远"),
            ("目标护盾很厚", "评分被显著拉低，转打更脆的目标"),
            ("目标进入 185px", "绕圈对射，0.80 提前量 + 11px 容差"),
            ("目标在砖后", "仅 <105px 才破砖；否则换目标或绕路"),
            ("被弹道威胁", "nav.move(dodge_w=1.8) 躲弹"),
        ],
        "strengths": [
            "收人头效率高",
            "对护盾/残血的双重识别比同类更细",
            "185px 距离兼顾命中与安全",
        ],
        "weaknesses": [
            "不发布 focus，团队协作靠别人",
            "无保排/弹射；对满血高盾目标几乎不感兴趣",
            "破砖弱，仅 <105px 的砖墙会处理",
        ],
        "evidence": ["v3_tactics.py · lead/ideal 表 r=6；V3-补刀手.py · score_target=-hp*1.9-e['shield']*1.5-d*.25"],
    },
    "V3-盾卫者": {
        "summary": "V3 的中级保排位：score=-1.1d-0.5hp；最残血友军距离 >135px 时先 nav 贴近护航（r in (7,10)），否则以 ideal=200px 绕圈；lead=0.76。",
        "signature": "最残血队友 >135px 就贴过去护航",
        "impl": [
            "专属保排（r in (7,10)）：weak_ally=min(allies, hp/max_hp)；若 dist(me,weak_ally)>135px → 本轮走位改为 nav 向该队友，跳过 orbit；进入 135px 内才恢复绕圈。",
            "score_target = -1.1d - 0.5hp；lead=0.76，ideal=200px；r≥4 有视线/射程/锁定修正与 nav.move(dodge_w=1.8)；开火 11px 容差。",
            "不发布 focus（r<8）；不弹射；仅 <105px 砖墙会破；与高级的铁三角共享保排触发条件，但没有 lanes/incoming/收割评分。",
        ],
        "caps": [
            "残血友军护航",
            "近距离反击",
            "基础躲弹",
            "视线/射程筛选",
            "锁定保持",
        ],
        "responses": [
            ("最残血友军离我 >135px", "先 nav 贴过去贴身护航；不继续追远处目标"),
            ("已在 135px 内", "恢复 orbit_dir(200px)，用 0.76 提前量反击贴近队友的敌人"),
            ("敌人贴近残血队友", "-1.1d 让其进入优先目标，但无专门的 aimed_at 加权"),
            ("被弹道威胁", "nav.move(dodge_w=1.8) 躲弹"),
            ("目标在砖后", "仅 <105px 才破砖；否则换目标"),
        ],
        "strengths": [
            "中级里唯一的保排位",
            "135px 护航触发明确",
            "比高级保排更早成型",
        ],
        "weaknesses": [
            "只按血量比例选保护对象，不看谁被瞄准/集火",
            "不发布 focus；破砖/弹射弱；伤害偏低",
            "保排会打断自身绕圈节奏",
        ],
        "evidence": ["v3_tactics.py · r in (7,10) guard_target；V3-盾卫者.py · score_target=-d*1.1-hp*.5"],
    },
    "V3-天穹狙": {
        "summary": "V3 高级狙击：score=3.8×risk-0.6hp-0.15d+40×focus，把「伤害/装填」威胁度作为第一权重；lead=1.0 带变速衰减、ideal=410px；具备 lanes/incoming/收割/防溢出与 focus 发布。",
        "signature": "410px 极限射距，先杀高威胁炮手",
        "impl": [
            "score_target = 3.8×risk - 0.6hp - 0.15d + 40×（focus==e）；risk=e.damage/(0.6+e.cooldown)，即「威力大且装填快」的炮手优先；focus 加权 40。",
            "高级通用：lead=1.0（0.28s 内速度变化越大，提前量最多降到 ×0.35）；ideal=410px（极限档，min(0.78×reach)）；r≥8 加 +85×（0<hp-incoming≤1.1×damage）收割、-110×（incoming≥hp）避让；低血（<35%）/装填（>0.55）时 ideal+95；nav.move(dodge_w=3.4)；发布 focus。",
            "r==8 不弹射不保排；r≥8 全距破砖；开火容差 8.5px；无视线时 aim 回落到目标当前点。",
        ],
        "caps": [
            "410px 极限狙击",
            "威胁度优先",
            "变速预判衰减",
            "集火/收割/防溢出",
            "高权躲弹",
        ],
        "responses": [
            ("某敌人伤害高且装填快（risk 高）", "以 3.8×risk 优先点杀，哪怕它满血"),
            ("目标高速变向（0.28s 内速度变化大）", "提前量自动衰减，避免过冲"),
            ("队友已能收掉目标（incoming≥hp）", "-110 避让；即将进收割线则 +85 抢收"),
            ("自己血 <35% 或装填中", "ideal+95 拉到 500px 级别，nav.move 3.4 躲弹"),
            ("目标在砖后", "全距破砖；钢墙绕行；被 focus 的目标再 +40"),
        ],
        "strengths": [
            "全库最远理想距离之一",
            "威胁度排序独树一帜",
            "高级躲弹/变速预判/集火完整",
        ],
        "weaknesses": [
            "410px 对预判精度要求极高，变速/抖步目标仍会偏",
            "被贴脸后 +95 拉扯未必够；无弹射/保排",
            "低血时输出窗口少",
        ],
        "evidence": ["v3_tactics.py · r>=8 分支 + lead/ideal 表 r=8；V3-天穹狙.py · score_target 的 risk*3.8 与 focus*40"],
    },
    "V3-镜面师": {
        "summary": "V3 的弹射专精：score=35×min(3,lanes)+1.6×risk-0.55hp-0.25d；r==9 且装填将好（cooldown<0.3）时用 _bank_shot 搜索钢墙正面一次折射；lead=0.96、ideal=265px。",
        "signature": "钢墙算一次折射，侧翼火力压制",
        "impl": [
            "专属弹射：r in (9,10) 且首块遮挡、m['bounce'] 为真、cooldown<0.3 时，调用 _bank_shot() 在钢墙两轴×7 个偏移（-96..96）中找镜像点；要求「我→反弹点」和「反弹点→目标」两段 los 都通，取最短且 ≤reach 的解；成功后 dist_shot 改为折线长度并开火。",
            "score_target = 35×min(3,lanes) + 1.6×risk - 0.55hp - 0.25d；r≥8 通用 +85 收割/-110 防溢出；lead=0.96 带变速衰减；ideal=265px；r≥8 全距破砖；dodge_w=3.4；发布 focus。",
            "side 按 (idx+9%2)%2 取；与铁三角共享弹射分支，但没有保排触发，目标更偏「队友能打到 + 残血/高威胁」；注意 score_target 不含 focus 加权（focus 只发布，不反过来加权自己）。",
        ],
        "caps": [
            "钢墙一次折射",
            "侧翼火力",
            "破砖",
            "集火/收割/防溢出",
            "高权躲弹",
        ],
        "responses": [
            ("首块遮挡是钢墙且装填将好（cooldown<0.3）", "搜 _bank_shot 折射解，绕掩体打目标"),
            ("首块是砖", "直接破砖（r≥8 全距），打开正面射界"),
            ("目标有队友射界（lanes 高）", "+35×lanes 优先集火；focus 仅发布，不额外加权"),
            ("目标残血/将被队友收掉", "+85 收割或 -110 避让"),
            ("自己残血/装填中", "ideal+95 拉距 + nav.move 3.4 躲弹"),
        ],
        "strengths": [
            "钢墙掩体后目标处理能力最强的 V3",
            "lanes 与 risk 结合",
            "高级躲弹/破砖完整",
        ],
        "weaknesses": [
            "弹射依赖装填窗口与正面钢墙，条件苛刻",
            "265px 近战一般；无保排/focus 评分",
            "砖/水/草组合下解少",
        ],
        "evidence": ["v3_tactics.py · _bank_shot() / r in (9,10)；V3-镜面师.py · score_target"],
    },
    "V3-铁三角": {
        "summary": "V3 的团队核心：score=55×min(3,lanes)+75×(focus==e)-0.65hp；同时拥有保排（r in (7,10)）与钢墙弹射（r in (9,10)）两条高级分支；lead=0.95、ideal=220px。",
        "signature": "保排 + 集火 + 弹射，三线合一的团队核心",
        "impl": [
            "score_target = 55×min(3,lanes) + 75×（focus==e）- 0.65hp：全 V3 最高的 focus 权重（75）与射界权重（55），配合 -0.65hp 收残血，目标是「全队能打、被标记者优先」。",
            "双高级分支：r in (7,10) → 最残血友军 >135px 时先贴身护航；r in (9,10) → 首块遮挡且装填将好时用 _bank_shot 找钢墙折射；r≥8 全距破砖、dodge_w=3.4、低血/装填 +95 拉距、发布 focus。",
            "lead=0.95；ideal=220px；r≥8 的 +85 收割 / -110 防溢出同样生效；side 按 (idx+10%2)%2。",
        ],
        "caps": [
            "集火核心",
            "保排护航",
            "钢墙弹射",
            "破砖",
            "高权躲弹/收割",
        ],
        "responses": [
            ("队友有射界（lanes 高）或被标记 focus", "55×lanes / 75×focus 双重加权，集中火力"),
            ("最残血友军离我 >135px", "先贴身护航（保排分支），再回到 220px 绕圈"),
            ("首块是钢墙且装填将好", "尝试钢墙折射；首块是砖则直接破砖"),
            ("目标 incoming≥hp", "-110 避让；即将进收割线则 +85 抢收"),
            ("自己残血/装填中", "ideal+95 + nav.move 3.4 躲弹；仍以保排为优先"),
        ],
        "strengths": [
            "协作覆盖最全（集火/保排/弹射/破砖/躲弹）",
            "focus 权重最高，能把队伍火力拉齐",
            "集火/保排/弹射/破砖/躲弹功能最均衡",
        ],
        "weaknesses": [
            "55×lanes 与 75×focus 可能压过残血收割",
            "保排与弹射都会打断 220px 绕圈节奏",
            "条件多，单挑时收益有限",
        ],
        "evidence": ["v3_tactics.py · r in (7,10) + r in (9,10) + r>=8；V3-铁三角.py · score_target"],
    },
    "V3-幽影刺": {
        "summary": "V3 的绕后刺客：score=-1.6hp+2.2risk-0.35d-1.4shield；side 由「我→友军质心」与「我→敌人」的叉积比较决定，从侧后切入；lead=1.0、ideal=135px；残血/装填自动 +95 拉距。",
        "signature": "按友军方位绕后，135px 切脆皮",
        "impl": [
            "score_target = -1.6hp + 2.2risk - 0.35d - 1.4shield：残血、低盾、高威胁（risk）且近的目标优先；与其他高级不同，它没有 lanes/focus 加分，纯猎杀向。",
            "绕后方向：r==11 时比较 (e.y-y)×(友军质心x-x) 与 (e.x-x)×(友军质心y-y) 决定 side（不再按槽位固定），使绕圈方向与友军质心方位绑定；ideal=135px；lead=1.0 带变速衰减；r≥8 全距破砖、收割/防溢出、dodge_w=3.4、发布 focus。",
            "无保排/弹射；低血（<35%）/装填（>0.55）时 ideal+95 自动拉扯；开火容差 8.5px。",
        ],
        "caps": [
            "侧后绕后",
            "切脆皮",
            "残血自动拉扯",
            "高权躲弹",
            "破砖",
        ],
        "responses": [
            ("目标残血/低盾/高威胁", "三项加权（-1.6hp-1.4shield+2.2risk）优先切入"),
            ("需要选接近方向", "按友军质心方位决定绕圈方向，从侧后靠近，与队伍形成夹击"),
            ("自己血 <35% 或装填中", "ideal+95 自动拉开，nav.move 3.4 躲弹，等装填再回切"),
            ("首块是砖", "全距破砖；钢墙绕行找侧翼"),
            ("目标被集火（incoming≥hp）", "-110 避让，改切下一个脆皮"),
        ],
        "strengths": [
            "绕后与切脆皮最锋利",
            "残血自动拉扯",
            "高级躲弹/破砖完整，risk 加权让它主动找高威胁炮手",
        ],
        "weaknesses": [
            "无保排/弹射/集火评分，团队协作弱",
            "135px 近身激进，失误就送",
            "绕后依赖友军质心，单走时方向可能失真；无 focus 加权",
        ],
        "evidence": ["v3_tactics.py · r==11 side 分支 + r>=8；V3-幽影刺.py · score_target"],
    },
})

# ===== 经典框架 · v2 通用内核（6） ===========================================
CURATED.update({
    "全能_均衡": {
        "summary": "经典框架 v2 的基准六边形：170px 控距、0.97 提前量 + 0.55 转向补偿、2.9 躲弹权重、0.8 反瞄准抖动、普适道具偏好；追求没有明显短板。",
        "signature": "六边形基准：控距、预判、躲弹、道具都照顾",
        "impl": [
            "v2 通用内核：BFS 沿格中心寻路 + 16 方向（22.5°）采样，0.72×战术意图 + 0.28×fallback + 惯性 + 躲弹安全 + 队友避让综合打分；_threats 筛 0.72s 内会擦到自己的敌弹，_safety 对每个候选方向算最近间距（<18.5px 重罚）。",
            "基准参数：理想 170px/带宽 40px、侧移 1.2、后撤线 18% 血/78px、提前量 0.97 + 转向补偿 0.55、落点误差 ≤9.5px 才开火；砖墙 290px/8° 内改瞄砖心；被击中或敌炮将准 → 抖步 0.8（11 tick），侧移 36–72 tick 翻边。",
            "目标/道具：距离 + 残血×0.58 − 视线 72 − 击杀 85 + 队友抢目标 30 + 锁定 28 + focus 强优先；道具估值×1.0、门槛 68，治疗/护盾/强化/速射偏好 1.05–1.15。",
        ],
        "caps": [
            "全距离控距对射",
            "提前量/转向补偿",
            "16 方向躲弹",
            "反瞄准抖步",
            "砖墙/道具/集火",
        ],
        "responses": [
            ("敌方炮弹将擦到我（0.72s 内）", "16 方向逐一算最小间距，<18.5px 的方向重罚，优先横移或原地停"),
            ("敌人炮口快对准我的提前点", "触发 0.8 权重抖步，反向变向 11 tick，并翻转侧移"),
            ("目标进入 130–210px 带", "径向 + 切向绕圈；>210px 靠近，<130px 或残血落差大则后撤"),
            ("首块是砖且 ≤290px", "改瞄砖块中心打穿（8° 内）；钢墙则绕路"),
            ("附近有划算道具", "BFS 确认可达、收益 >68 才去；残血时治疗/护盾优先"),
        ],
        "strengths": [
            "没有明显短板，16 方向躲弹 + 抖步 + 砖墙/道具/集火齐全",
            "参数都在中等偏稳，适合当基准",
            "对各类对手都有基本应对",
        ],
        "weaknesses": [
            "没有突出长板：170px 既不够远也不够近",
            "lead 0.97 对高速变向目标略过冲",
            "无弹射/保排/团队指挥",
        ],
        "evidence": ["bots/全能_均衡.py · P 参数表 / _choose_move() / _threats() / _safety()"],
    },
    "全能_大师": {
        "summary": "在均衡内核上把侧移/躲弹/抖步/提前量/集火全面加码：170px 控距 + 1.25 侧移、3.0 躲弹、0.9 抖步、0.65 残血权重、0 队友抢目标惩罚、85 视线/100 击杀、道具门槛降到 45。",
        "signature": "全能加码版：更敢抖、更会抢、更爱集火",
        "impl": [
            "在均衡同一内核上逐项加码：侧移 1.25、躲弹 3.0、抖步 0.9、jitter 提前量 0.6、残血权重 0.65、视线 85/击杀 100/锁定 35；目标评分里队友抢目标惩罚降到 0，意味着不介意和队友打同一目标，配合 focus 强优先形成集火。",
            "道具更积极：pu_bias 1.15、门槛 45、锁道具 45，治疗/护盾/强化/速射全在 1.15–1.25；比均衡更愿意绕路拿增益。",
            "代价是更长的侧移节奏与更高的抖步频率：对预判型对手更难打，但自己也要处理好失位；砖墙 290px/8°、水边卡位 240px 与均衡一致，走位更偏中距 170px。",
        ],
        "caps": [
            "高强度控距",
            "积极躲弹/抖步",
            "集火不抢目标",
            "抢高价值道具",
            "破砖找线",
        ],
        "responses": [
            ("敌我进入 170px 带", "1.25 侧移 + 0.9 抖步持续变向，让对手提前量落空"),
            ("敌弹将命中", "3.0 躲弹权重从 16 方向里挑最安全方向，必要时原地停"),
            ("队友也锁定同一目标", "不扣队友抢目标分（0 惩罚）+ focus 强优先，直接集火"),
            ("高价值道具在 45 收益线上", "更愿意绕路，治疗/护盾/强化/速射优先"),
            ("被击中或敌炮快瞄准", "抖步 + 翻边，下个 36–72 tick 内保持变向"),
        ],
        "strengths": [
            "全能六边形里最锋利：预判、躲弹、集火、道具都高一档",
            "不忌讳与队友同目标，集火自然",
            "中距控距与破砖/卡水完整",
        ],
        "weaknesses": [
            "抖步/长侧移节奏牺牲部分走位效率，被大范围/弹射克制时仍要硬吃",
            "lead 0.97 对高速变向略过冲",
            "无弹射/保排/指挥",
        ],
        "evidence": ["bots/全能_大师.py · P（dodge_w 3.0 / juke 0.9 / ally_target_pen 0 / pu_bias 1.15）"],
    },
    "游骑兵": {
        "summary": "中距高频换边游击手：175px 控距、侧移 1.15、换边周期全库最短之一（22–44 tick）、抖步 0.6、躲弹 2.2、提前量 0.92；速度道具偏好 1.3，不恋战。",
        "signature": "22–44 tick 就翻边，打一枪换个角度",
        "impl": [
            "频率型游击：flip_lo/flip_hi=22/44（经典框架最短翻边周期），配 1.15 侧移与 0.6 抖步；不靠单次高伤害，而靠不断换边让对手提前量失效。",
            "速度道具偏好 1.3、门槛 85、pu_bias 0.9：只顺路捡、不绕远；治疗/护盾仅 0.9，说明它更信走位而不是硬扛。",
            "中距 175px、后撤线 22%/80px、砖墙 240px/7°、不卡水（water_hold False）；目标偏残血（hp_w 0.6）+ 击杀 70 + 视线 60。",
        ],
        "caps": [
            "高频换边",
            "中距游击",
            "反预判走位",
            "顺路道具",
            "破砖",
        ],
        "responses": [
            ("侧移计时到 22–44 tick", "立即翻边，保持 175px 径向距离，不给对手稳定提前量"),
            ("被击中或敌炮将准", "0.6 抖步反向变向，同时翻边"),
            ("没被瞄准", "以 1.15 侧移绕圈，小步逼近或拉远；目标残血时权重 0.6 追"),
            ("前方有砖且 ≤240px", "改瞄砖心；否则绕路"),
            ("附近有速度/强化道具", "收益过 85 就顺路拿；治疗/护盾优先级较低"),
        ],
        "strengths": [
            "走位最飘忽，预判型 AI 难命中",
            "换边频率全库前列",
            "不贪道具、节奏轻快",
        ],
        "weaknesses": [
            "伤害稳定性一般",
            "无卡水、低后撤阈值，被近战黏住后吃亏",
            "lead 0.92 一般；不抢关键道具",
        ],
        "evidence": ["bots/游骑兵.py · P（flip 22–44 / speed 1.3 / water_hold False）"],
    },
    "猛攻": {
        "summary": "纯突进：105px 理想距离、后撤线仅 16% 血/55px，几乎不后退；提前量 0.95、近距容差 +9、砖墙 200px/7°；躲弹 2.4 但侧移仅 0.8，靠贴身泼水。",
        "signature": "105px 一路压脸，不回头",
        "impl": [
            "突进档：ideal=105px（带宽 26）、retreat 仅 55px/16% 血，几乎不主动后撤；侧移 0.8、躲弹 2.4、惯性 0.18（最高之一），走位以直线压进为主。",
            "近战容错：close_extra +9、miss_tol 11.0、close_d 130px；砖墙 200px/7°；目标 hp_w 0.45、击杀 80、队友抢目标 40、视线 30 → 更看距离与击杀，不迷恋残血。",
            "道具冷感：pu_bias 0.75、门槛 120（最高），治疗 0.6/护盾 0.7 几乎不捡；只有速度 1.1/强化 1.0 勉强考虑，把资源全押在贴身对枪。",
        ],
        "caps": [
            "贴脸压制",
            "直线突进",
            "近距大容错",
            "快速接敌",
            "不恋道具",
        ],
        "responses": [
            ("距离 >105px", "直线 BFS 压进，切向摆幅只有 0.8"),
            ("目标进入 130px", "近距容差 +9、miss_tol 11px，开始泼水"),
            ("自己血量低", "只有 55px/16% 后撤线，基本不撤；靠 2.4 躲弹与 0.18 惯性硬顶"),
            ("前方有砖且 ≤200px", "改瞄砖心打穿，继续压"),
            ("附近有道具", "门槛 120，除速度/强化外基本不绕路"),
        ],
        "strengths": [
            "最短时间贴身",
            "近距容错全经典框架最高档之一",
            "直线压进不给对手喘息",
        ],
        "weaknesses": [
            "后撤阈值过低，残血也容易送",
            "无卡水；道具几乎不吃，续航差",
            "对重炮高伤害环境容错低",
        ],
        "evidence": ["bots/猛攻.py · P（ideal 105 / close_extra 9 / pu_gain 120）"],
    },
    "铁壁": {
        "summary": "经典防守位：225px 中距、后撤线 38% 血/130px、躲弹 2.5、惯性 0.2、治疗 1.6/护盾 1.5 道具；卡水 250px；目标靠血量差拖赢。",
        "signature": "225px 卡位固守，残血就后撤喝药",
        "impl": [
            "防守参数：ideal=225px、retreat 130px/38% 血、dodge_w 2.5、cont 0.2（最高）、侧移 0.85；被贴到 130px 内或血量 <38% 且对手更健康就后撤，配合 water_hold 在 250px 内靠水边/掩体卡位。",
            "续航优先：治疗 1.6、护盾 1.5，pu_bias 1.05、门槛 60、锁 45；目标 hp_w 0.55/击杀 75/队友抢目标 45，不抢队友目标。",
            "提前量 0.92、转向补偿 0.55、落点误差 11.5px（偏宽容）；砖墙 260px/7°；靠 16 方向躲弹与 36–72 tick 翻边拖时间。",
        ],
        "caps": [
            "卡位固守",
            "残血后撤",
            "治疗/护盾续航",
            "中距对射",
            "水边卡位",
        ],
        "responses": [
            ("血量 <38% 且目标比我健康", "后撤到 130px 外，优先找治疗/护盾，靠掩体拖"),
            ("敌人逼近到 <130px", "立即后撤（-u 方向 + 侧移），不硬拼"),
            ("水边/掩体在 250px 内", "卡位对射，利用地形减少受击面"),
            ("敌弹将命中", "2.5 权重躲弹 + 0.2 惯性，能躲就躲"),
            ("附近有治疗/护盾", "1.6/1.5 偏好，收益过 60 就去拿"),
        ],
        "strengths": [
            "生存与续航最强档之一",
            "残血后撤果断，水边/掩体利用好",
            "道具偏好合理",
        ],
        "weaknesses": [
            "主动威胁低，依赖对手失误",
            "被远距狙击/弹射克制",
            "lead 0.92 打满血目标效率一般；无弹射/指挥",
        ],
        "evidence": ["bots/铁壁.py · P（ideal 225 / retreat 130,0.38 / pu_pref heal1.6 shield1.5）"],
    },
    "鹰眼": {
        "summary": "经典远程狙击：270px 理想距离、提前量 0.98、转向补偿 0.75、落点误差 9.5px；后撤线 30%/150px；砖墙 430px/8° 远距打穿；躲弹仅 1.75，靠距离和精度赢。",
        "signature": "270px 外精确预判，430px 也敢打穿砖墙",
        "impl": [
            "远程精度档：ideal=270px、lead 0.98、turn_comp 0.75（最高之一）、miss_tol 9.5px、close_extra 4、jitter_lead 0.45；目标权重 hp_w 0.65、los 110（高位，仅次于夜枭 125）、kill 95、锁定 30。",
            "远距破砖：brick_fire True、brick_dist 430（最远之一）、brick_ang 8°、smart_brick True；只要首块是砖且在 430px 内就改瞄砖心，钢墙绕行；卡水 360px。",
            "生存只靠拉距与 1.75 躲弹：retreat 150px/30% 血、flip 36–72、juke 0.4（并列最低，与铁砧同档）、侧移 0.75；被贴脸时用后撤 + 低抖步换距离，而不是贴脸对拼。",
        ],
        "caps": [
            "270px 远程狙击",
            "高精度提前量",
            "远距破砖",
            "拉距自保",
            "高视线优先",
        ],
        "responses": [
            ("目标在 270px 外", "保持距离绕圈，用 0.98 提前量 + 0.75 转向补偿点射"),
            ("首块是砖且在 430px 内", "改瞄砖心远程打穿找视线；钢墙绕行"),
            ("敌人逼近 <150px 或自己 <30% 血", "后撤拉距，不做贴脸对拼"),
            ("目标高速变向", "jitter 提前量 ×0.45，并靠 36–72 tick 翻边保持预判难度"),
            ("被弹道威胁", "1.75 权重躲弹，优先保住远距站位"),
        ],
        "strengths": [
            "远程命中与破砖找线能力突出",
            "高视线权重让它总能找到可打目标",
            "低抖步/低侧移让预判更稳",
        ],
        "weaknesses": [
            "躲弹权重最低档，被贴脸/弹射克制",
            "近战几乎无还手；lead 0.98 对高速变向会过冲",
            "无弹射/保排/指挥",
        ],
        "evidence": ["bots/鹰眼.py · P（ideal 270 / lead .98 / brick_dist 430 / dodge 1.75）"],
    },
})

# ===== 经典框架 · 参数化新锐（12；另自动追加 P 数值档 2 条） ==================
CURATED.update({
    "壁垒": {
        "summary": "经典框架里最硬的防守位：245px 理想距离、后撤线 43% 血/155px（高位，仅次于铁砧 46%）、躲弹 3.2（与残响并列最高）、侧移仅 0.8；治疗 1.7/护盾 1.6 道具偏好拉满，目标是把对局拖进残局血量差。",
        "signature": "残血就退、药盾拉满，把对局拖进残局",
        "impl": [
            "生存优先：血量低于 43% 且对手更健康就后撤，躲弹权重 3.2 与残响并列全经典框架最高；侧移 0.8、惯性 0.06，走位以稳和让弹为主，而不是频繁变向。",
            "续航拉满：治疗 1.7/护盾 1.6（其余 0.6–0.9）、道具门槛 60、锁 48、风险距离 95；治疗/护盾即使离敌人 95px 内也会冒险去拿；目标评分不抢队友目标（惩罚 45）。",
            "与铁壁的区别：更远（245 vs 225px）、更早后撤（43% vs 38%）、更高躲弹（3.2 vs 2.5）；与残响的区别：不主动卖破绽，纯拖血量差。",
        ],
        "caps": [
            "极限生存",
            "早后撤",
            "治疗/护盾续航",
            "卡水/掩体",
            "不抢队友目标",
        ],
        "responses": [
            ("血量 <43% 且目标比我健康", "立刻后撤到 155px 外，优先找治疗/护盾"),
            ("敌弹将命中", "3.2 权重躲弹 + 0.06 惯性，16 方向里选最安全的一条"),
            ("治疗/护盾在 95px 内敌人附近", "仍可能冒险去拿（风险距离 95），拿完靠 245px 距离耗"),
            ("目标在 245px 带内", "0.8 侧移慢绕，靠 0.915 提前量 + 11.2px 容差换血"),
            ("首块是砖且 ≤270px", "改瞄砖心（7° 内）；钢墙绕行"),
        ],
        "strengths": [
            "生存/续航参数组合最强档（3.2 躲弹 + 1.7/1.6 药盾）",
            "残血后撤与药盾偏好明确",
            "水边 260px 卡位、残局血量差打法自洽",
        ],
        "weaknesses": [
            "主动威胁低，输出靠对手失误",
            "lead 0.915 偏低、侧移 0.8 偏慢，容易被持续压制",
            "无弹射/指挥/爆发",
        ],
        "evidence": ["bots/壁垒.py · P（retreat 155/0.43、dodge 3.2、pu_pref 1.7/1.6）"],
    },
    "夜枭": {
        "summary": "比鹰眼更极端的超远程狙击：300px 理想距离、提前量 0.99、转向补偿 0.8、落点误差 8.2px、砖墙 450px/8°；被贴脸果断后撤（34%/165px），靠距离和首发命中赢。",
        "signature": "300px 外极致预判，450px 也敢穿砖",
        "impl": [
            "超远狙击：ideal=300px（最远档之一）、lead 0.99、turn_comp 0.8（最高）、miss_tol 8.2px（最严）、close_extra 4、jitter_lead 0.35；目标 hp_w 0.68、los 125（最高）、kill 100。",
            "远距破砖：brick_dist 450、brick_ang 8°、smart_brick True；卡水 380px；retreat 165px/34% 血，被贴脸就后撤；dodge_w 仅 1.9、juke 0.5（10 tick）。",
            "与鹰眼的区别：更远（300 vs 270px）、更严（8.2 vs 9.5px）、更准（0.99/0.8 vs 0.98/0.75）、破砖更远（450 vs 430）；代价是更怕贴脸。",
        ],
        "caps": [
            "超远狙击",
            "极致预判",
            "远距破砖",
            "拉距后撤",
            "高视线优先",
        ],
        "responses": [
            ("目标在 300px 外且有视线", "卡最远射界，0.99 提前量 + 0.8 转向补偿点射，落点误差要求 8.2px"),
            ("首块是砖且 ≤450px", "改瞄砖心远距打穿；钢墙绕行"),
            ("敌人逼近 <165px 或自己 <34% 血", "后撤拉距；不做近战"),
            ("被弹道威胁", "1.9 权重躲弹，优先维持 300px 站位"),
            ("目标高速变向", "jitter 提前量 ×0.35，仍按当前速度外推"),
        ],
        "strengths": [
            "远程精度与射距上限最高",
            "高视线权重 + 远距破砖",
            "首发命中率高",
        ],
        "weaknesses": [
            "躲弹权重仅 1.9、近战薄弱",
            "lead 0.99 对高速变向容错低",
            "完全依赖队友给空间；无弹射/保排/指挥",
        ],
        "evidence": ["bots/夜枭.py · P（ideal 300 / lead .99 / miss 8.2 / brick 450）"],
    },
    "影刃": {
        "summary": "近战刺客：130px 理想距离、侧移 1.4、换边 24–50 tick、抖步 0.95（仅次于觉醒 1.0）、提前量 0.96、近距容差 +9；目标极端偏向残血（hp_w 0.8/击杀 125/锁定 40），专切后排。",
        "signature": "130px 贴脸变向，专收残血",
        "impl": [
            "近战参数：ideal=130px（带宽 28）、strafe 1.4、flip 24–50（高频档）、juke 0.95（仅次于觉醒 1.0）、cont 0.1、retreat 70px/16% 血；几乎不后撤，靠高频变向贴脸。",
            "目标极端偏残血：hp_w 0.8、kill_bonus 125、lock_bonus 40、ally_target_pen 20；100 血差≈80 分，配合 130px 距离，谁残血就贴谁。",
            "近战容错：close_d 150px、close_extra +9、miss_tol 9.5；砖墙 260px/7°；无卡水；道具偏好伤害 1.2/速度 1.1/弹射 0.8。",
        ],
        "caps": [
            "近战贴脸",
            "高频变向",
            "残血收割",
            "快速换边",
            "破砖",
        ],
        "responses": [
            ("有残血目标", "以 hp_w 0.8 + 击杀 125 + 锁定 40 优先贴上去，哪怕换血"),
            ("目标进入 130–150px", "1.4 侧移 + 0.95 抖步高频变向，近距容差 +9、miss_tol 9.5"),
            ("被击中或敌炮将准", "反向抖步 11 tick + 翻边（24–50 tick），让对手提前量失效"),
            ("首块是砖且 ≤260px", "改瞄砖心打穿；钢墙绕"),
            ("自己血量 <16% 或贴到 70px", "才会后撤；否则继续贴"),
        ],
        "strengths": [
            "近战爆发与侧移强度最高档（strafe 1.4）",
            "残血击杀权重最极端",
            "近距容差 +9，贴脸容错好",
        ],
        "weaknesses": [
            "无卡水、低后撤线，容错低",
            "130px 在 5v5 重炮/集火下易蒸发",
            "lead 0.96 远距一般；无弹射/指挥",
        ],
        "evidence": ["bots/影刃.py · P（ideal 130 / strafe 1.4 / juke .95 / kill 125 / hp_w .8）"],
    },
    "新星": {
        "summary": "新锐里的新手守门员：框架完整但参数全面偏保守——提前量 0.9、转向补偿 0.42、落点误差 12.6px、躲弹 2.2、抖步 0.5、击杀 60、道具门槛 84；适合当新锐基线。",
        "signature": "基础齐全，预判与躲弹还青涩",
        "impl": [
            "低配参数：ideal=175px、lead 0.9、turn_comp 0.42、miss_tol 12.6px（偏宽，仅次于铁砧 12.8）、close_extra +5、jitter_lead 0.4；躲弹 2.2、抖步 0.5、惯性 0.14。",
            "目标/道具保守：hp_w 0.5、kill 60、lock 15、los 50、ally_target_pen 40；道具 pu_bias 0.85、门槛 84、锁 25、风险距离 115（偏怕危险道具）；无卡水。",
            "与均衡的差别：均衡 0.97/0.55/9.5/2.9/0.8 vs 新星 0.9/0.42/12.6/2.2/0.5；它靠更宽的容错和更慢的节奏打球，走位框架却不缺。",
        ],
        "caps": [
            "中距基础对射",
            "16 方向走位",
            "基础躲弹",
            "预算内道具",
            "破砖",
        ],
        "responses": [
            ("目标在 175px 带内", "以 0.9 提前量 + 0.42 转向补偿对射；落点误差 12.6px 才开火，偏宽容"),
            ("敌弹将命中", "2.2 权重躲弹 + 0.5 抖步；能躲但反应偏慢"),
            ("敌人贴近 <78px 或自己 <18% 血", "后撤拉开；无卡水逻辑，靠拉距保命"),
            ("附近有道具", "门槛 84、pu_bias 0.85，只有很顺路才拿；危管道具更谨慎"),
            ("首块是砖且 ≤225px", "改瞄砖心（6° 内）"),
        ],
        "strengths": [
            "框架完整、无致命逻辑漏洞",
            "宽容错让它对新手/慢速目标也稳定",
            "适合作为基线参照",
        ],
        "weaknesses": [
            "预判/躲弹/换边全面偏慢",
            "击杀与视线权重低，目标选择不够锐",
            "道具不积极；无弹射/保排",
        ],
        "evidence": ["bots/新星.py · P（lead .9 / turn .42 / miss 12.6 / dodge 2.2 / juke .5）"],
    },
    "狂澜": {
        "summary": "比猛攻更疯的贴脸流：115px 理想距离、近距容差 +10、后撤线 60px/15% 血、躲弹 2.55、抖步 0.9；伤害/速度道具 1.15，治疗 0.7/护盾 0.8，死了也要换血。",
        "signature": "115px 不躲不撤，死了也要换血",
        "impl": [
            "极限近战：ideal=115px、retreat 60px/15% 血、close_d 140px/close_extra +10、miss_tol 10.6、lead 0.955；侧移 0.95、惯性 0.16、躲弹 2.55、抖步 0.9。",
            "资源全押进攻：pu_pref 伤害 1.15/速度 1.15/弹射 0.7，治疗 0.7/护盾 0.8；pu_gain 110、pu_bias 0.78 → 基本不绕路捡药。",
            "目标偏击杀：hp_w 0.52、kill 100、ally_target_pen 30、los 40；基础 36–72 tick 翻边；砖墙 210px/7°；无卡水。",
        ],
        "caps": [
            "贴脸爆发",
            "高近距容错",
            "换血压制",
            "快速接敌",
            "破砖",
        ],
        "responses": [
            ("距离 >115px", "直接压进，切向摆幅 0.95；不绕远"),
            ("目标进入 140px", "近距容差 +10、miss_tol 10.6，连续泼水"),
            ("自己血量低", "后撤线 60px/15%，基本不撤；靠 2.55 躲弹 + 0.9 抖步硬换"),
            ("首块为砖且 ≤210px", "改瞄砖心打穿，继续压进"),
            ("附近有伤害/速度道具", "1.15 偏好、门槛 110，顺路才拿；治疗/护盾优先级低"),
        ],
        "strengths": [
            "贴脸容错与爆发最高档",
            "换血意志强，近距压节奏",
            "抖步 0.9 让对拼中对手预判困难",
        ],
        "weaknesses": [
            "后撤线过低、药盾偏好低，残血续航差",
            "无卡水；被远程/弹射风筝时无解",
            "lead 0.955 远程一般",
        ],
        "evidence": ["bots/狂澜.py · P（ideal 115 / close_extra 10 / retreat 60,0.15 / pu_pref damage 1.15）"],
    },
    "猎犬": {
        "summary": "极端残血猎杀：hp_w 0.95、kill_bonus 140、lock_bonus 45、ally_target_pen 15；目标几乎只看谁血少，160px 追击；但自身生存参数普通（后撤 78px/18%），属于「换命式」收割。",
        "signature": "谁残血就死咬谁，换命也收人头",
        "impl": [
            "残血权重拉满：hp_w 0.95、kill_bonus 140、lock_bonus 45、ally_target_pen 15；100 血差≈95 分，几乎压过距离，残血目标再远也会被纳入首选。",
            "追击参数：ideal=160px、lead 0.95、miss_tol 9.8、close_extra +6、jitter_lead 0.55；躲弹 2.6、抖步 0.75、侧移 1.2；砖墙 290px/8°、卡水 240px。",
            "生存普通：retreat 78px/18% 血、治疗 1.2/护盾 1.0；它不靠续航，而靠先手收掉残血后滚雪球。",
        ],
        "caps": [
            "极端残血锁定",
            "160px 追击",
            "锁定保持",
            "卡水/破砖",
            "收割滚雪球",
        ],
        "responses": [
            ("场上出现残血目标", "hp_w 0.95 + 击杀 140 让它几乎必定成为目标，哪怕更远"),
            ("目标在 160px 带内", "绕圈追打，0.95 提前量 + 9.8px 容差"),
            ("锁定目标未死", "lock_bonus 45 保持锁定，不轻易换人"),
            ("自己血量 <18% 且目标更健康", "后撤 78px 外；但治疗/护盾偏好一般，续航有限"),
            ("首块是砖且 ≤290px", "改瞄砖心打穿；水边 240px 卡位"),
        ],
        "strengths": [
            "残血目标识别最强，收割效率高",
            "锁定稳定，中距追击参数不错",
            "残血目标几乎不会从视野里丢失",
        ],
        "weaknesses": [
            "为了残血可能追进危险位置",
            "自身生存普通，换命风险高",
            "对满血高盾目标缺乏兴趣；无弹射/指挥",
        ],
        "evidence": ["bots/猎犬.py · P（hp_w 0.95 / kill 140 / lock 45 / ideal 160）"],
    },
    "老兵": {
        "summary": "稳健老将：195px 中距、卡水 250px、躲弹 2.45、抖步 0.55；提前量 0.915、落点误差 11.4px 偏保守，抢道具不激进（门槛 72），比新星难缠但缺一击致命。",
        "signature": "中距稳、少犯错，但缺爆发",
        "impl": [
            "稳健参数：ideal=195px、band 42、strafe 1.05、retreat 100px/24% 血、dodge 2.45、cont 0.13、flip 32–64、juke 0.55；卡水 250px。",
            "预判保守：lead 0.915、turn_comp 0.48、miss_tol 11.4px、close_extra +6、jitter_lead 0.45；目标 hp_w 0.55、kill 78、los 68、ally 35、锁定 22。",
            "道具中庸：pu_bias 0.95、门槛 72、锁 32；治疗 1.15/护盾 1.1，其余 0.65–1.0；比新星更会抓机会，但不为道具冒险。",
        ],
        "caps": [
            "中距稳健对射",
            "水边卡位",
            "合格躲弹",
            "顺路道具",
            "破砖找线",
        ],
        "responses": [
            ("距离 >195px", "靠近并保持 42px 带宽；不勉强追远"),
            ("目标在 195px 带内", "1.05 侧移绕圈，0.915 提前量 + 11.4px 容差换血"),
            ("血量 <24% 且目标更健康", "后撤 100px 外，靠 250px 卡水与 2.45 躲弹拖"),
            ("敌弹将命中", "0.55 抖步 + 16 方向躲弹；反应中规中矩"),
            ("附近有道具", "门槛 72，顺路拿治疗/护盾；不绕远"),
        ],
        "strengths": [
            "失误少、站位稳",
            "卡水/后撤/躲弹都在合格线",
            "不容易被一波带走",
        ],
        "weaknesses": [
            "爆发与极限预判不足（0.915/11.4px）",
            "道具不激进，缺弹射/保排/指挥",
            "对高强度压制缺乏反制",
        ],
        "evidence": ["bots/老兵.py · P（ideal 195 / lead .915 / miss 11.4 / pu_gain 72）"],
    },
    "觉醒": {
        "summary": "在「大师」框架上再压一档：提前量 0.98、转向补偿 0.65、落点误差 8.8px、躲弹 3.15、抖步 1.0、侧移 1.3、击杀 110、视线 95；伤害/治疗/护盾道具 1.15–1.25，是经典框架里进攻性最强的全能王牌之一。",
        "signature": "极限预判 + 最果断抖步，六边形全满",
        "impl": [
            "顶配精度：lead 0.98、turn_comp 0.65（高位，仅次于鹰眼 0.75/夜枭 0.8）、miss_tol 8.8px（偏严，仅次于夜枭 8.2）、close_extra +6、jitter_lead 0.62；躲弹 3.15（仅次于 3.2 档）、抖步 1.0（最高）、侧移 1.3（高位）、惯性 0.07。",
            "进攻参数：hp_w 0.7、kill 110、los 95、lock 40、ally_target_pen 0（不忌与队友同目标）；ideal 165px、retreat 78px/16% 血；卡水 240px。",
            "道具积极：pu_bias 1.2（仅次于火花 1.5）、门槛 42（仅次于火花 32）、锁 48；治疗 1.25/护盾 1.15/伤害 1.2/速射 1.15；砖墙 290px/8°。",
        ],
        "caps": [
            "极限提前量",
            "高权躲弹/抖步",
            "积极集火",
            "抢高价值道具",
            "近中距压制",
        ],
        "responses": [
            ("敌我进入 165px 带", "1.3 侧移 + 1.0 抖步，让对手提前量几乎失效"),
            ("敌弹将命中", "3.15 权重躲弹；在 16 方向里优先保命"),
            ("目标残血/可击杀", "hp_w 0.7 + 击杀 110 + 锁定 40 抢收；与队友同目标也不扣分"),
            ("附近出现高价值道具", "门槛 42、pu_bias 1.2，几乎必抢"),
            ("被击中或敌炮快瞄准", "抖步 + 翻边，立刻进入反打节奏"),
        ],
        "strengths": [
            "经典框架高位参数集合：预判/躲弹/进攻/道具都在高位",
            "不忌同目标，集火强",
            "卡水/破砖齐全",
        ],
        "weaknesses": [
            "低后撤线（16%/78px）+ 高进攻性，被集火时容易换命",
            "无弹射/保排/指挥",
            "偏严开火阈值在高速乱战中会少开枪",
        ],
        "evidence": ["bots/觉醒.py · P（lead .98 / turn .65 / miss 8.8 / dodge 3.15 / juke 1.0 / pu_gain 42）"],
    },
    "重炮": {
        "summary": "中远距稳准炮台：235px 理想距离、侧移仅 0.68、提前量 0.96、转向补偿 0.6、落点误差 9.0px；砖墙 360px/8.5° 敢轰开找线；伤害/速射道具 1.25/1.15，不追人但输出稳定。",
        "signature": "235px 稳准炮台，砖墙也敢轰开",
        "impl": [
            "炮台参数：ideal=235px、band 36、strafe 0.68（最低档）、radial 0.86、retreat 120px/26% 血、dodge 2.2、cont 0.13、flip 34–68、juke 0.5。",
            "稳准输出：lead 0.96、turn_comp 0.6、miss_tol 9.0px、close_extra +7、jitter_lead 0.5；目标 hp_w 0.62、los 100、kill 95、锁定 28；砖墙 360px/8.5° 远距打穿；卡水 270px。",
            "道具偏火力：伤害 1.25、速射 1.15，治疗/护盾 1.05，速度 0.7、弹射 0.6；pu_bias 0.95、门槛 68、锁 35。",
        ],
        "caps": [
            "235px 稳准输出",
            "高精度预判",
            "远距破砖",
            "火力道具偏好",
            "卡位对射",
        ],
        "responses": [
            ("目标在 235px 带内", "以 0.68 小幅侧移稳站，0.96 提前量 + 9px 容差点射"),
            ("首块是砖且 ≤360px", "改瞄砖心（8.5° 内）轰开找线；钢墙绕行"),
            ("敌人贴到 <120px 或自己 <26% 血", "后撤拉回 235px；不贴身"),
            ("伤害/速射道具在附近", "1.25/1.15 偏好，顺路拿；速度类不追"),
            ("目标残血（hp≤伤害）", "击杀 95 + 锁定 28 优先收掉"),
        ],
        "strengths": [
            "中远距命中稳定",
            "破砖找线距离远",
            "火力道具契合炮台定位",
        ],
        "weaknesses": [
            "侧移 0.68 偏慢，容易被预判",
            "躲弹 2.2 一般；被近身时压力大",
            "无弹射/保排/指挥",
        ],
        "evidence": ["bots/重炮.py · P（ideal 235 / strafe .68 / brick_dist 360 / pu_pref damage 1.25）"],
    },
    "铁砧": {
        "summary": "防守位反面教材：255px 远距站位、后撤线 46% 血/165px（最高）、躲弹 2.95 尚可；但提前量 0.885、转向补偿 0.48、落点误差 12.8px、侧移 0.72 都偏慢，靠血厚/护盾拖时间，主动威胁低。",
        "signature": "站得最远、退得最早，靠血量硬扛",
        "impl": [
            "极端保守：ideal=255px、retreat 165px/46% 血、band 44、strafe 0.72、radial 0.9；血量低于 46% 且对手更健康就后撤，卡水 250px。",
            "低威胁输出：lead 0.885（最低档）、turn_comp 0.48、miss_tol 12.8px（最宽）、close_extra +6、jitter_lead 0.3；目标 hp_w 0.5、kill 60、los 50、ally 50、锁定 12 → 不抢队友目标、不追残血。",
            "道具保命：治疗 1.5/护盾 1.45，其余 0.6–0.85；pu_bias 1.0、门槛 75；躲弹 2.95、抖步 0.4、翻边 34–68；砖墙 220px/6°。",
        ],
        "caps": [
            "远距站桩",
            "早后撤",
            "护盾/治疗续航",
            "高权躲弹",
            "不抢队友目标",
        ],
        "responses": [
            ("血量 <46% 且目标更健康", "立即后撤到 165px 外；全库最早撤退线之一"),
            ("敌人逼近 <165px", "后撤并靠 2.95 躲弹拖；不硬拼"),
            ("敌弹将命中", "高躲弹权重 2.95，但抖步仅 0.4、翻边偏慢"),
            ("附近有治疗/护盾", "1.5/1.45 偏好，收益过 75 才拿"),
            ("目标在 255px 外", "不主动追（kill 仅 60、hp_w 0.5）；先保命"),
        ],
        "strengths": [
            "极难被一波带走",
            "后撤与药盾偏好明确",
            "躲弹权重尚可",
        ],
        "weaknesses": [
            "主动威胁全库最低档之一（提前量 0.885 最低、容差 12.8px 最宽、侧移 0.72 偏慢）",
            "几乎不追残血，对局容易拖时间",
            "无弹射/指挥",
        ],
        "evidence": ["bots/铁砧.py · P（ideal 255 / retreat 165,0.46 / lead .885 / miss 12.8）"],
    },
    "火花": {
        "summary": "经典道具狂：pu_bias 1.5（最高）、门槛 32（最低）、锁 58、风险距离 130；治疗/护盾/伤害/速射/速度偏好 1.25–1.6，几乎绕路也要抢增益；拿到后靠 190px 中距 + 2.7 躲弹打架。",
        "signature": "道具优先级拉满，绕路也要抢增益",
        "impl": [
            "道具权重拉满：pu_bias 1.5、pu_gain 32、pu_lock 58、pu_risk_d 130；pu_pref 治疗 1.6/护盾 1.5/伤害 1.3/速射 1.3/速度 1.25/弹射 0.75；几乎任何增益都值得绕路。",
            "战斗参数：ideal=190px、band 40、strafe 1.2、retreat 78px/18% 血、dodge 2.7、cont 0.1、flip 36–72、juke 0.7；lead 0.95、turn_comp 0.52、miss_tol 10.0px。",
            "目标：hp_w 0.55、kill 80、los 72、ally 35、锁定 25；砖墙 300px/8°、卡水 240px；靠道具滚雪球，而不是靠基础数值。",
        ],
        "caps": [
            "极限抢道具",
            "道具滚雪球",
            "190px 中距对射",
            "破砖找线",
            "水边卡位",
        ],
        "responses": [
            ("任意道具出现", "门槛仅 32、pu_bias 1.5，几乎必去；治疗/护盾/伤害/速射最优先"),
            ("抢到增益", "回归 190px 绕圈，用 2.7 躲弹与 0.95 提前量把收益打出来"),
            ("没有道具", "190px 中距对射，不冒险贴脸"),
            ("敌弹将命中", "2.7 权重躲弹 + 0.7 抖步；保命优先"),
            ("首块是砖且 ≤300px", "改瞄砖心打穿；水边 240px 卡位"),
        ],
        "strengths": [
            "道具获取能力全库顶尖",
            "抢到增益后雪球上限高",
            "中距战斗参数不弱，破砖/卡水齐全",
        ],
        "weaknesses": [
            "为了道具容易脱队/冒险（风险距离 130）",
            "无道具局强度明显回落",
            "无弹射/保排/指挥；后撤线偏低",
        ],
        "evidence": ["bots/火花.py · P（pu_bias 1.5 / pu_gain 32 / pu_risk_d 130 / pu_pref）"],
    },
    "游隼": {
        "summary": "最轻快的游击手：换边周期 20–40 tick（最短）、侧移 1.35（高位，仅次于影刃 1.4）、速度道具偏好 1.45（最高）、提前量 0.945、躲弹 2.6；155px 中近距绕圈，靠不停换边让对手预判落空。",
        "signature": "20–40 tick 换边，抢速度道具打乱节奏",
        "impl": [
            "极致机动：flip 20–40（经典框架最短）、strafe 1.35、cont 0.09、juke 0.75、dodge 2.6；ideal=155px、band 30、retreat 80px/20% 血；无卡水。",
            "速度道具优先：pu_pref 速度 1.45（最高）、弹射 0.8、其余 1.0–1.05；pu_bias 0.98、门槛 78、锁 28、风险距离 115；拿到速度就进入高频换边节奏。",
            "精度不差：lead 0.945、turn_comp 0.48、miss_tol 10.2、close_extra +6；目标 hp_w 0.62、kill 85、los 68、锁定 22；砖墙 250px/7°。",
        ],
        "caps": [
            "高频换边",
            "155px 近中距游击",
            "抢速度道具",
            "反预判走位",
            "破砖",
        ],
        "responses": [
            ("侧移计时到 20–40 tick", "立刻翻边，1.35 侧移保持 155px 绕圈，让对手难以建立提前量"),
            ("附近有速度道具", "1.45 偏好优先拿；拿到后换边更频繁"),
            ("被击中或敌炮将准", "0.75 抖步反向 + 翻边；继续贴 155px 绕"),
            ("目标残血", "hp_w 0.62 + 击杀 85 追收，但不超过 155px 节奏"),
            ("首块是砖且 ≤250px", "改瞄砖心；无卡水逻辑"),
        ],
        "strengths": [
            "换边/速度利用最灵活，侧移 1.35 高位",
            "对预判型 AI 干扰强",
            "155px 距离有压迫感",
        ],
        "weaknesses": [
            "无卡水、后撤线 20%/80px 偏低，被黏住吃亏",
            "lead 0.945 对高速目标一般",
            "无弹射/指挥/续航",
        ],
        "evidence": ["bots/游隼.py · P（flip 20–40 / strafe 1.35 / speed 1.45 / ideal 155）"],
    },
})

# ===== 经典框架 · 机制专精（6） ==============================================
CURATED.update({
    "弹球手": {
        "summary": "台球手：按引擎 60Hz 先 X 后 Y 的弹道规则做射线模拟，5° 一档扫 72 个方向找「钢墙反弹 ≥1 次并命中」的解；无视线时主用反弹，有视线时约 2s 试一发；优先捡弹射道具。",
        "signature": "5° 一档扫 72 方向，隔钢墙打人",
        "impl": [
            "物理模拟：_sim_bullet() 复刻引擎——60Hz、先 X 后 Y、子弹按 BULLET_V=500px/s、砖墙吸收、钢墙按轴反射（上限 min(3, me['bounce'])，战术重炮基础 1 次）、命中半径 16px、最多 84 tick；敌人按当前速度外推、撞墙即停（_predict_enemy）。",
            "角度搜索：对最近 3 个敌人，5° 一档扫 72 个方向，只接受至少反弹 1 次的解；评分 100-0.55×t-20×反弹数-0.02×路程，可击杀 +26、锁定 +14；最优解再 ±2.5° 精修。",
            "节奏：无视线每 8 tick 重扫，之后每 tick 用最新位置校验当前解；有视线时约 110+ tick 试一发反弹，不耽误正面输出；炮口与解角差 ≤5.4° 就开火（引擎本帧会先转到 aim）。",
            "保底：有视线时用 0.96 提前量 + 10.2px 容差正常对射；无解则退回 195px 中距绕圈；弹射道具偏好 2.2。",
        ],
        "caps": [
            "钢墙反弹计算",
            "隔墙打人",
            "绕掩体",
            "优先弹射道具",
            "中距对枪保底",
        ],
        "responses": [
            ("没有直接视线且首块可反弹", "扫 72 方向找一次（或多次）反弹解并持续校验，命中即开火"),
            ("有直接视线", "先正常提前量对射；每隔约 2s 试一发反弹，不耽误正面火力"),
            ("场上出现弹射道具", "偏好 2.2、优先去拿（拿到后反射次数上限提高）"),
            ("敌人高速移动", "按当前速度外推其位置（撞墙即停）再算反弹点；变向会让解失效"),
            ("无解或被贴脸", "退回 195px 中距绕圈，用 2.4 躲弹保命"),
        ],
        "strengths": [
            "唯一能在钢墙后稳定输出（隔墙打人）",
            "反弹解经过引擎规则校验，命中率高",
            "弹射道具契合",
        ],
        "weaknesses": [
            "模拟按 500px/s 标准弹速写死；排位战术重炮为 580px/s，快速/远距目标上模拟与实际弹道有偏差",
            "砖墙吸收、变向/抖步目标会让解失效；只处理首块钢墙的一次折射视角",
            "扫描耗 CPU，反弹窗口受装填限制",
        ],
        "evidence": ["bots/弹球手.py · _sim_bullet() / _predict_enemy() / _scan() / BULLET_V=500 / MAX_BOUNCES=3"],
    },
    "爆破手": {
        "summary": "工兵：用「空地 1 分、砖 5 分、钢/水不可过」的加权 Dijkstra 找突破路线；无视线时优先打穿首块砖或突破路线上的下一块砖，有视线则回到 175px 中距对射。",
        "signature": "砖墙算 5 分代价，打穿最近那堵墙",
        "impl": [
            "_breach_path()：加权 Dijkstra（heapq），空地/草 1 分、砖 5 分、钢/水不可过；目标格不可走时在 3×3 内找最近可走格；返回 [(r,c)] 路径。",
            "选砖逻辑：无视线时，若首块是砖且 ≤300px → 拆它；否则走突破路线，若下一格是砖 → 先打它；路线无砖但直线 ≤420px 有砖也拆；_brick_aim() 确认炮口方向首块确实是砖才开火（绝不打钢墙）。",
            "拆墙节奏：距砖 >125px 靠近，≤125px 停下（hold 0.12）专心瞄砖心（9.5px 容差）；破开后自动重算路线；有视线回归 175px 绕圈 + 0.96 提前量 + 10px 容差对射。",
            "目标：focus 优先（-85）、有视线 -70、可击杀 -65、锁定 -18；只顺路捡 150px 内道具（治疗按失血、护盾 1.2）；躲弹 2.45。",
        ],
        "caps": [
            "加权拆墙路线",
            "主动破砖",
            "为队伍开路",
            "中距对射",
            "集火优先",
        ],
        "responses": [
            ("与目标之间首块是砖且 ≤300px", "停下改瞄砖心开火，拆掉它；钢墙绝不浪费子弹"),
            ("突破路线下一格是砖", "先走到砖前打穿再继续推进"),
            ("打穿后出现视线", "回到 175px 绕圈，用 0.96 提前量 + 10px 容差对射"),
            ("目标被集火 focus", "-85 加权，优先拆它面前的墙/打它"),
            ("附近 150px 内有道具", "只顺路捡（治疗/护盾优先），不专门绕路"),
        ],
        "strengths": [
            "拆墙路线最系统（Dijkstra 把砖计入代价）",
            "不会对钢墙浪费子弹",
            "能主动为队伍开路，有视线时对射不弱",
        ],
        "weaknesses": [
            "拆墙站桩时易被集火",
            "钢墙/水阻挡后无解",
            "只顺路捡道具，续航一般；路线只按砖数不按敌情",
        ],
        "evidence": ["bots/爆破手.py · _breach_path()（BRICK_COST=5）/ _brick_aim() / BRICK_RANGE=300 / BREAK_HOLD=125"],
    },
    "伏击者": {
        "summary": "草丛刺客：用 BFS 给所有可达草格打分选埋伏点（离最近敌人约 250px、在敌人来路、离中场近、成片、敌人看不到），进草后静默预瞄；敌人 ≤185px、进草、或自己被瞄准/中弹才爆发。",
        "signature": "蹲草静默预瞄，等敌人进 185px 贴脸爆发",
        "impl": [
            "_choose_grass()：对每个草格用 BFS 距离表（_bfs_dist）算我→草 ETA 与最近敌人到草距离/ETA；评分偏好 ed≈250px、在最近敌人来路（BFS 路径集合）、敌人无视线（+55）、连片草（+20）、近中场；当前草格 +90，但刚中弹 -170；跑不过敌人就扣分。",
            "伏击纪律：进草后 move≈(0,0)（hold 0.46）并持续预瞄；草内不开火，除非 burst（敌 ≤185px 或敌进草 ≤240px）、exposed（敌炮瞄准我 12° 内或我刚中弹）或 d≤260；草外按 10.3px 容差正常开火。",
            "贴脸爆发：d≤185px 或敌进草 ≤240px → burst 80 tick，理想 128px（敌近）或 182px 近身绕打；敌人跑远、脱离 185px 爆发圈且 burst 结束（约 80 tick）后收手；中弹暴露且 d≤330px → 强制 burst 28 tick；中弹/敌远走 >390px → 重新选更近草丛。",
            "无草/草太远则退回 178px 中距对射；目标：有可见敌人时优先可见（无视线且 any_vis 时 +85），focus 有效时 -55；躲弹 2.5。",
        ],
        "caps": [
            "草格 BFS 选点",
            "静默蹲守",
            "预瞄",
            "185px 贴脸爆发",
            "暴露换点",
        ],
        "responses": [
            ("场上有可达草格且敌人距离合适", "BFS 选埋伏点，进草后停住、炮塔预瞄、草内不开火"),
            ("敌人 ≤185px 或也进草", "进入 80 tick 贴脸爆发：128/182px 近身绕打"),
            ("敌人炮口瞄着我或我中弹", "判定暴露，立刻开火并强制 burst 28 tick；中弹后重新选草换位"),
            ("敌人跑远、burst 结束，或被拉远到 >390px", "收手；>390px 时重新找更近草丛换位"),
            ("无草可蹲", "退回 178px 中距对射，保证 1v1 也能打"),
        ],
        "strengths": [
            "唯一利用草丛/信息差的经典 AI",
            "伏击点打分细致（来路、ETA、连片、可见性）",
            "贴脸爆发与换点逻辑完整",
        ],
        "weaknesses": [
            "草少/开阔图强度大降",
            "蹲草期间不输出，队友可能已接战",
            "依赖敌人走位；对反蹲/盲射脆弱；躲弹 2.5 中等",
        ],
        "evidence": ["bots/伏击者.py · _choose_grass() / _bfs_dist() / burst 阈值 185、240、270、390"],
    },
    "护卫": {
        "summary": "保镖：选最需要保护的队友（残血 + 飞向他的子弹 + 敌炮瞄准 + 贴脸敌人 + 后排 + 距离），站到「队友↔最近敌人」连线 66px 处的卡位点；优先打威胁保护对象的敌人；护盾/治疗道具优先。",
        "signature": "卡在队友与敌人之间 66px 挡枪",
        "impl": [
            "_pick_protectee()：need=(1-hp%)×2.3 + 来袭子弹×0.85 + 被瞄准×0.4 + 贴脸敌人×0.45 + 后排 +0.45 + 离我近 +0.3 + 当前对象 +0.35；14 tick 滞回，不频繁换人。",
            "_choose_spot()：沿保护对象→最近敌人方向，在 64/56/72/48/80/90px 与 ±0/16/32/52/76° 共 54 个候选点里选可走、在连线间（+22）、我能直达（+26）、能打到威胁（+30）的卡位点；10 tick 缓存；距离 ≤16px 就位后小幅横移。",
            "目标：在保护对象 140px 内 -75、被炮口瞄着 -55、正被子弹威胁 -25、瞄 focus -70、可击杀 -55；开火只用有视线 10.2px 容差，砖墙交给队友；躲弹 2.65。",
            "道具：治疗 2.0/护盾 1.9，380px 内保命道具优先（把 powerup_value 距离衰减补回）；其余只顺路；无队友时退回 195px 谨慎自保。",
        ],
        "caps": [
            "选保护对象",
            "卡位挡枪",
            "优先清除威胁",
            "保命道具优先",
            "无队友自保",
        ],
        "responses": [
            ("队友残血/被子弹飞向/被敌炮瞄准", "评分升高，切换为其保镖（14 tick 滞回）"),
            ("保护对象被贴近", "优先卡到队友与最近敌人之间 66px 处，必要时 urgent 加速就位"),
            ("敌人靠近保护对象/瞄着它", "目标评分降低，优先转火清威胁；focus 目标再 -70"),
            ("自己残血或附近有治疗/护盾", "偏好 2.0/1.9 去拿；护航中 urgent 时以就位为先"),
            ("队友全灭", "退回 195px 谨慎对射，优先保命道具与有退路的后撤"),
        ],
        "strengths": [
            "保排最系统（对象评分/卡位点/威胁目标/保命道具）",
            "能切实挡枪，保护对象被贴脸时加速就位",
            "无队友也能自保",
        ],
        "weaknesses": [
            "输出偏低、常放弃自身安全卡位",
            "卡位点依赖静态候选，复杂地形可能找不到好点",
            "只打有视线目标，破砖/钢墙无解；被 AOE/弹射克制",
        ],
        "evidence": ["bots/护卫.py · _pick_protectee() / _choose_spot()（GUARD_R=66）/ _pick_pu()"],
    },
    "拾荒者": {
        "summary": "道具猎人：每个道具用 BFS 确认可达与 ETA，用 TTL 与敌方 ETA 判断抢不抢得到；收益足够就优先去捡，途中保持开火；拿到强化后进入 155px 压进期，没道具时 205px 谨慎游击。",
        "signature": "先算 TTL 和敌方 ETA，抢得到才去捡",
        "impl": [
            "_pick_pu()：BFS 确认可达与步数，按 eta=steps×32/speed×1.08+0.25 与 p.ttl-0.30 比较；估值 max(powerup_value/(1-d/380), 类型基础×危险折减)，治疗按失血 0.55+1.9×(1-hp)、<35% 再 ×1.45；敌方 ETA 明显更快时放弃（残血保命道具除外）；门槛 60。",
            "强化期判定：damage/fire_cd/speed/bounce/shield 任一高于 const 基线 → boost=True，理想距离从 205px 压到 155px、带宽从 36 缩到 30；没有道具时更谨慎：后撤 88px 或 <34% 血且目标更健康。",
            "开火不耽误：有视线就用 0.93 提前量（抖步目标 0.48）+ 10.3px 容差顺手打；无视线则 nav 绕路；躲弹 2.75、惯性 0.14、翻边 26–52 tick；目标 focus 优先（-80）。",
        ],
        "caps": [
            "道具可达/ETA 评估",
            "抢道具时输出",
            "强化期压进",
            "谨慎游击",
            "集火优先",
        ],
        "responses": [
            ("道具可达且跑得到、敌方不更快", "优先去捡；治疗/保命道具在残血时优先级暴涨"),
            ("敌方 ETA 明显更快且不是保命道具", "放弃该道具，回 205px 谨慎游击"),
            ("拿到强化（伤害/速射/速度/护盾/弹射）", "进入 155px 压进期，更敢打"),
            ("无道具且血少/被贴近", "后撤拉开，靠 2.75 躲弹与翻边保命"),
            ("有视线时", "捡道具途中也开火，不白挨打"),
        ],
        "strengths": [
            "道具决策最理性（可达性+TTL+敌方 ETA+状态）",
            "捡道具途中输出",
            "强化期压制明确",
        ],
        "weaknesses": [
            "无强化时基础参数普通（205px、0.93 提前量）",
            "为了道具可能仍冒险",
            "无弹射/保排；抢不过的高价值道具只能放弃",
        ],
        "evidence": ["bots/拾荒者.py · _pick_pu() / boost 判定 / IDEAL=205 / PU_PREF"],
    },
    "指挥官": {
        "summary": "集火指挥：给全队算 focus（残血 + 我方可见人数 + 离阵型近 + 可一枪收掉 + 距离），带 1.5s 滞回与 0.75 切换余量；自己保持 265px 中远距、优先打焦点，只捡顺路高价值道具。",
        "signature": "每帧标记集火目标，全队围点打援",
        "impl": [
            "_pick_focus()：score 由 (1-hp%)×3 + 可见友军数×0.45 + 我也可见 0.35 - 离阵型近×1.15 - 我距离×0.5 - 护盾×0.008 + 可一枪收掉 0.5 - 远队 620px 外 0.6 组成；FOCUS_HOLD=90 tick、FOCUS_SWITCH_MARGIN=0.75，且 6 tick 缓存。",
            "输出：每帧返回 {'focus': 目标下标}（引擎写 team_focus）；自己优先打 focus（≤470px 或有视线），否则按距离/残血/视线/可击杀/锁定选；有视线才开火，0.98 提前量 + 0.72 转向补偿 + 9.5px 容差。",
            "走位：265px 中远距，目标 ≤40 血压到 215px、自己 <35% 血拉到 300px；被贴 <145px 或残血且目标更健康 → 后撤并用 tk.open_dir 找有退路的方向；2.6 躲弹；只捡 230px 内高价值顺路道具（1400 倍率、门槛 75）。",
        ],
        "caps": [
            "集火标记",
            "团队目标排序",
            "中远距输出",
            "有退路的后撤",
            "顺路道具",
        ],
        "responses": [
            ("每帧决策", "计算/保持 focus 并返回给引擎；目标死亡或超 90 tick 才重算，新目标需明显更优"),
            ("多敌人可选", "优先「残血 + 我方多人可见 + 离阵型近 + 可一枪收」的目标"),
            ("自己成为焦点/被贴 <145px", "后撤，并用 open_dir 选有退路的开阔方向，不钻死胡同"),
            ("目标 ≤40 血", "理想距离压到 215px 收掉；自己 <35% 血则拉到 300px"),
            ("230px 内有高价值道具", "收益过 75 才顺路拿；不绕远"),
        ],
        "strengths": [
            "唯一自带团队 focus 发布的经典 AI",
            "集火评分兼顾残血/可见性/阵型/距离",
            "走位有退路意识",
        ],
        "weaknesses": [
            "输出依赖队友读 focus；单挑时 focus 退化为对手，收益有限",
            "265px 远距被贴脸后压力大",
            "破砖/钢墙无解；躲弹 2.6 中等",
        ],
        "evidence": ["bots/指挥官.py · _pick_focus()（FOCUS_HOLD=90 / FOCUS_SWITCH_MARGIN=.75）/ _pick_target() / IDEAL=265"],
    },
})

# ===== 残响（1） =============================================================
CURATED.update({
    "残响": {
        "summary": "独立新 AI：卖破绽把敌人诱进队友射界，自己边退边打；专打刚开火/装填中的敌人（反打窗口），残局收紧开火收残血；配合 armor_tactics 的「铁卫 + 诱饵/佯退/孤胆」人设钩子。",
        "signature": "卖破绽 → 引敌 → 反打装填 → 残局收人",
        "impl": [
            "残响专属目标加权：敌方 cooldown>0.30 → counter_reload_bonus 34 + 16×min(1,cd)（反打窗口）；敌炮口瞄我 12° 内 → -26（诱饵目标/先手反打）；敌人正朝我压来（<300px 且径向速度>0.35×速度）→ -18（骗进来打）；残血队友被瞄 → -24。",
            "残局模式：clutch = 存活≤2 或（自己 <34% 血且存活≤3）；此时残血/可一枪收掉目标额外 -70、装填中再 -28；>420px 且 >55% 血的目标按 0.55/px 惩罚；开火容错 ×0.92 更冷静。",
            "开火纪律：反打窗口（敌 cooldown>0.30）容错 +1.6px；健康、非集火、>310px、敌未装填（<0.25）、满血（>55%）高速（>55px/s）目标容错 ×0.86，少空放少暴露；无视线时砖墙 ≤270px 且 7° 内打穿。",
            "走位/道具：ideal 228px、躲弹 3.2、侧移 0.85、抖动 0.7、后撤 145px/40% 血；治疗 1.75/护盾 1.65；focus 强优先；人设钩子：BOT_KIT_PREF 铁卫，BOT_TAC_FAVOR 诱饵钓鱼 0.35 / 佯退反打 0.30 / 残局孤胆 0.35 / 卖血诱敌 0.25 等。",
        ],
        "caps": [
            "反打装填中的敌人",
            "残局收割",
            "诱饵目标识别",
            "收残血/防远追",
            "铁卫/诱饵战术联动",
        ],
        "responses": [
            ("敌人刚开火/装填中（cooldown>0.30）", "目标加权 +34，开火容错 +1.6px，抓反打窗口"),
            ("敌人正朝我压来（<300px）或炮口瞄着我", "把它当诱饵目标（-18/-26），边退边打，引它进队友射界"),
            ("进入残局（存活≤2 或自己 <34% 且存活≤3）", "残血/可收目标再 -70、装填中 -28；容错 ×0.92；不追 >420px 满血目标"),
            ("自己健康、目标 >310px 高速满血且非 focus", "容错 ×0.86 少空放，等敌人靠近再打"),
            ("附近有治疗/护盾", "1.75/1.65 偏好；被集火时靠 3.2 躲弹与 145px 后撤线拖"),
        ],
        "strengths": [
            "反打窗口与残局开火纪律独特",
            "诱饵/装填目标识别细",
            "与铁卫/诱饵战术钩子联动，残局收割强",
        ],
        "weaknesses": [
            "健康期主动开火偏保守（少空放），输出节奏慢",
            "依赖「敌人先开火/进圈」的窗口；无弹射/钢墙处理",
            "残局模式触发条件苛刻，逆风才发力",
        ],
        "evidence": ["bots/残响.py · P 残响专属键（counter_reload_bonus / aimed_me_bonus / clutch_* / bait_*）", "armor_tactics.py · BOT_KIT_PREF / BOT_TAC_FAVOR"],
    },
})

# ===== 训练人机（3；implementation 由 train_tactics.LEVELS 自动生成） =========
CURATED.update({
    "训练_简单": {
        "summary": "入门陪练：移速 0.40、提前量 0、瞄准误差 ±16°（每 110 tick 重掷）、开火间隔 120 tick、不躲弹、不绕圈、每 200 tick 发呆 75 tick；适合第一次上手。",
        "signature": "慢半拍、瞄不准、会发呆，还不躲弹",
        "impl": [],
        "caps": [
            "入门陪练",
            "慢速移动",
            "随机瞄准误差",
            "长开火间隔",
            "发呆/不躲弹",
        ],
        "responses": [
            ("进入 215px 内", "站定或每 150 tick 小步前挪，按 ±16° 误差开火，约 2s 一发"),
            ("距离 >215px", "以 0.4 倍速接近；<133px 则后退拉开"),
            ("每 200 tick 的 75 tick 发呆窗", "原地不动（move=0,0），容易被集火"),
            ("被子弹瞄准", "完全不躲弹（dodge 0），硬吃"),
            ("与目标之间有钢墙", "easy 不做遮挡判断，仍可能对着钢墙开火"),
        ],
        "strengths": [
            "最温和的入门对手",
            "节奏慢、容错高",
            "命中率低，适合练瞄准和走位",
        ],
        "weaknesses": [
            "不躲弹、不绕圈、会发呆",
            "对钢墙浪费火力",
            "±16° 误差几乎打不中移动目标",
        ],
        "evidence": ["train_tactics.py · LEVELS['easy'] 与 if self.level != 'easy' 钢墙判断"],
    },
    "训练_中等": {
        "summary": "进阶陪练：移速 0.56、提前量 0.55、瞄准误差 ±13°（每 48 tick 重掷）、开火间隔 74 tick、轻量躲弹 0.75、绕圈 0.55、每 420 tick 发呆 40 tick；会检查钢墙不浪费弹。",
        "signature": "半个提前量、会绕圈、偶尔躲一下",
        "impl": [],
        "caps": [
            "进阶陪练",
            "半提前量",
            "绕圈走位",
            "轻量躲弹",
            "识别钢墙",
        ],
        "responses": [
            ("距离 >250px", "以 0.56 倍速接近；<155px 则后退拉开"),
            ("处于 155–250px", "绕圈（方向 80–160 tick 随机换边），用 0.55 提前量 + ±13° 误差开火"),
            ("敌方子弹飞到 42px 内", "以 0.75×0.9 权重轻量躲弹，边躲边打"),
            ("首块是钢墙", "停火，不浪费炮弹（与 easy 的差别）"),
            ("每 420 tick 的 40 tick 发呆窗", "原地不动，给玩家输出窗口"),
        ],
        "strengths": [
            "有基本走位与提前量",
            "会绕圈/躲弹/识别钢墙",
            "节奏适中，适合进阶练习",
        ],
        "weaknesses": [
            "瞄准误差 ±13° 仍大",
            "移速 0.56 偏慢",
            "发呆窗与 74 tick 开火间隔给足机会；只打最近、无目标选择",
        ],
        "evidence": ["train_tactics.py · LEVELS['medium'] / orbit 与 dodge 分支"],
    },
    "训练_困难": {
        "summary": "挑战陪练：移速 0.70、提前量 0.85、瞄准误差 ±7.5°（每 30 tick 重掷）、开火间隔 60 tick、躲弹 1.1、绕圈 0.70、不发呆；接近正常节奏但仍有误差与开火间隔。",
        "signature": "会预判、会绕圈、会躲弹，但仍有 ±7.5° 误差",
        "impl": [],
        "caps": [
            "挑战陪练",
            "0.85 提前量",
            "持续绕圈",
            "较积极躲弹",
            "不浪费钢墙弹",
        ],
        "responses": [
            ("距离 >205px", "以 0.70 倍速接近；<127px 后退；205px 带内持续绕圈"),
            ("目标横移", "用 0.85 提前量 + ±7.5° 误差（每 30 tick 重掷）开火，仍有概率打偏"),
            ("敌方子弹飞近", "1.1×0.9 权重躲弹；比中档更积极但只做局部让位"),
            ("首块是钢墙", "停火，换角度不浪费弹药"),
            ("玩家残血", "不会专门收割（只打最近、无目标权重），但 60 tick 开火间隔与 0.85 提前量会持续施压"),
        ],
        "strengths": [
            "三档中最接近正常节奏",
            "会预判/绕圈/躲弹且不发呆",
            "能有效检验玩家走位",
        ],
        "weaknesses": [
            "仍有 ±7.5° 瞄准误差与 60 tick 开火间隔",
            "移速仅 0.70，无技能/道具/目标选择",
            "对高速变向玩家命中率下降",
        ],
        "evidence": ["train_tactics.py · LEVELS['hard'] / aim_err 重掷与 dodge 分支"],
    },
})

# ===========================================================================
# 源码事实提取
# ===========================================================================
def _literal(node):
    try:
        return ast.literal_eval(node)
    except Exception:
        return None


def _fmt(v):
    """数值显示：整数不带 .0，小数保留原精度。"""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float):
        if v.is_integer():
            return str(int(v))
        return ("%.4f" % v).rstrip("0").rstrip(".")
    return str(v)


def _pct(v):
    return "%s%%" % _fmt(round(float(v) * 100.0, 1))


def _dedupe(seq):
    out, seen = [], set()
    for item in seq:
        if item and item not in seen:
            out.append(item)
            seen.add(item)
    return out


def extract_bot_facts(bots_dir):
    """AST 读取 bots/*.py：名称/标签/描述/颜色、docstring、行数、TankAI 基类/role/level、P 与关键常量。"""
    bots_dir = Path(bots_dir)
    out = {}
    for path in sorted(bots_dir.glob("*.py")):
        if path.name.startswith("_") or path.name == "_template.py":
            continue
        src = path.read_text(encoding="utf-8")
        tree = ast.parse(src)
        facts = {
            "id": path.stem,
            "file": path.name,
            "source": "bots/" + path.name,
            "lines": len(src.splitlines()),
            "doc": (ast.get_docstring(tree) or "").strip(),
            "consts": {},
            "funcs": [],
            "methods": [],
            "p": None,
            "base": "",
            "bases": [],
            "role": None,
            "level": None,
            "train": False,
        }
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if not isinstance(tgt, ast.Name):
                        continue
                    if tgt.id in ("NAME", "TAG", "DESC", "COLOR", "TRAIN"):
                        facts[tgt.id.lower()] = _literal(node.value)
                    elif tgt.id == "P":
                        facts["p"] = _literal(node.value)
                    else:
                        val = _literal(node.value)
                        if isinstance(val, (int, float, str, bool, tuple)):
                            facts["consts"][tgt.id] = val
            elif isinstance(node, ast.FunctionDef):
                facts["funcs"].append(node.name)
            elif isinstance(node, ast.ClassDef) and node.name == "TankAI":
                bases = []
                for b in node.bases:
                    if isinstance(b, ast.Name):
                        bases.append(b.id)
                    elif isinstance(b, ast.Attribute):
                        bases.append(b.attr)
                facts["bases"] = bases
                facts["base"] = bases[0] if bases else ""
                for item in node.body:
                    if isinstance(item, ast.Assign):
                        for tgt in item.targets:
                            if isinstance(tgt, ast.Name) and tgt.id in ("role", "level"):
                                facts[tgt.id] = _literal(item.value)
                    elif isinstance(item, ast.FunctionDef):
                        facts["methods"].append(item.name)
        facts["train"] = bool(facts.get("train")) or facts.get("tag") == "训练"
        out[facts["id"]] = facts
    return out


def extract_shared_facts(repo_root):
    """从共享模块提取 role 数值表与训练档位（供 implementation 自动生成；避免手抄漂移）。"""
    root = Path(repo_root)
    v3_src = (root / "v3_tactics.py").read_text(encoding="utf-8")
    g2_src = (root / "gpt_v2.py").read_text(encoding="utf-8")
    train_src = (root / "train_tactics.py").read_text(encoding="utf-8")

    def _tuple(pattern, src, name):
        m = re.search(pattern, src)
        if not m:
            raise ValueError("无法从源码提取 %s（正则失配）" % name)
        val = ast.literal_eval("(" + m.group(1) + ")")
        if not isinstance(val, tuple) or len(val) != 12:
            raise ValueError("%s 期望 12 项，实际 %r" % (name, val))
        return [float(x) for x in val]

    v3_lead = _tuple(r"lead\s*=\s*\(([^)]+)\)\[r\]", v3_src, "v3_tactics.lead")
    v3_ideal = _tuple(r"ideal\s*=\s*min\(reach \* \.78,\s*\(([^)]+)\)\[r\]\)", v3_src, "v3_tactics.ideal")
    g2_lead = _tuple(r"lead=\(([^)]+)\)\[r\]", g2_src, "gpt_v2.lead")
    g2_ideal = _tuple(r"ideal=min\(\.76\*reach,\(([^)]+)\)\[r\]\)", g2_src, "gpt_v2.ideal")

    levels = None
    for node in ast.parse(train_src).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "LEVELS" for t in node.targets):
            levels = _eval_train_levels(node.value)
    if not levels:
        raise ValueError("无法从 train_tactics.py 提取 LEVELS")
    return {
        "v3_lead": v3_lead,
        "v3_ideal": v3_ideal,
        "g2_lead": g2_lead,
        "g2_ideal": g2_ideal,
        "train_levels": levels,
    }


def _eval_train_levels(node):
    """LEVELS 的每档写成 dict(k=..., ...) 调用；这里把 AST 安全转成普通 dict。"""
    if isinstance(node, ast.Dict):
        out = {}
        for k, v in zip(node.keys, node.values):
            out[ast.literal_eval(k)] = _eval_train_levels(v)
        return out
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "dict":
        out = {}
        for kw in node.keywords:
            if kw.arg:
                out[kw.arg] = ast.literal_eval(kw.value)
        return out
    return ast.literal_eval(node)


def validate_source_checks(repo_root):
    """核对档案引用的关键源码事实；返回缺失项列表 [(file, substr, note), ...]。"""
    root = Path(repo_root)
    missing = []
    cache = {}
    for fn, needle, note in SOURCE_CHECKS:
        if fn not in cache:
            p = root / fn
            cache[fn] = p.read_text(encoding="utf-8") if p.exists() else ""
        if needle not in cache[fn]:
            missing.append((fn, needle, note))
    return missing


# ===========================================================================
# 自动追加的数值档 implementation（保证与源码一致）
# ===========================================================================
PU_LABELS = {"heal": "治疗", "shield": "护盾", "damage": "强化", "fire": "速射", "speed": "速度", "bounce": "弹射"}


def _param_kernel_impl(p):
    """经典参数化 AI：从 P 表生成 1 条数值档说明（走位/瞄准 + 目标/道具）。"""
    pref = "、".join("%s %s" % (PU_LABELS.get(k, k), _fmt(v)) for k, v in p.get("pu_pref", {}).items())
    water = "；水边 ≤%spx 可卡位" % _fmt(p.get("water_hold_max", 0)) if p.get("water_hold") else "；不依赖水边卡位"
    b1 = (
        "P 参数数值档：ideal %spx（band %spx）、侧移 strafe %s、后撤线 %s 血 / %spx、躲弹权重 %s、惯性 cont %s、"
        "侧移每 %s–%s tick 翻边、抖步 juke %s（%s tick）；提前量 lead %s + 转向补偿 %s，落点误差 ≤%spx"
        "（<%spx 时 +%spx）才开火，目标抖步时提前量 ×%s。"
        % (
            _fmt(p["ideal"]), _fmt(p["band"]), _fmt(p["strafe"]), _pct(p["retreat_hp"]), _fmt(p["retreat_dist"]),
            _fmt(p["dodge_w"]), _fmt(p["cont"]), _fmt(p["flip_lo"]), _fmt(p["flip_hi"]), _fmt(p["juke"]),
            _fmt(p["juke_ticks"]), _fmt(p["lead"]), _fmt(p["turn_comp"]), _fmt(p["miss_tol"]), _fmt(p["close_d"]),
            _fmt(p["close_extra"]), _fmt(p["jitter_lead"]),
        )
    )
    b2 = (
        "目标/道具档：评分 = 距离 − 残血×%s − 视线 %s − 击杀 %s + 队友抢目标 %s + 锁定 %s，focus 目标强优先；"
        "道具估值 ×%s、门槛 %s、锁 %s、风险距离 %spx，偏好 %s；砖墙 ≤%spx、%s° 内改瞄砖心打穿%s；"
        "被击中或敌炮将准 → 反向抖步（%s tick）。"
        % (
            _fmt(p["hp_w"]), _fmt(p["los_bonus"]), _fmt(p["kill_bonus"]), _fmt(p["ally_target_pen"]),
            _fmt(p["lock_bonus"]), _fmt(p["pu_bias"]), _fmt(p["pu_gain"]), _fmt(p["pu_lock"]),
            _fmt(p.get("pu_risk_d", 0)), pref, _fmt(p["brick_dist"]), _fmt(p["brick_ang"]), water,
            _fmt(p["juke_ticks"]),
        )
    )
    # 合并为 1 条，保证「3 条手写差异 + 1 条 P 数值档」= 4 条（schema 上限 4）
    return [b1 + " " + b2]


def _v3_kernel_impl(role, shared):
    lead = shared["v3_lead"][role]
    ideal = shared["v3_ideal"][role]
    tier = "低级" if role < 4 else ("中级" if role < 8 else "高级")
    tol = 16 if role < 4 else (11 if role < 8 else 8.5)
    if role < 4:
        move_part = "r<4 不调用 nav.move、无躲弹，也不享受视线/超射程/锁定修正，不发布 focus"
    elif role < 8:
        move_part = "r≥4 起调用 nav.move（躲弹权重 1.8），并有 +210×视线 −160×超射程 +20×锁定；不发布 focus，无收割/防溢出加权"
    else:
        move_part = (
            "r≥8 起调用 nav.move（躲弹权重 3.4），并有 +210×视线 −160×超射程 +20×锁定、+85 收割 −110 防溢出、"
            "低血 <35% 或装填 >0.55 时 ideal+95、发布 focus；提前量带 0.28s 变速衰减（最低 ×0.35）"
        )
    return [
        "V3Driver role %s 数值档（%s）：lead=%s、ideal=min(0.78×reach, %spx)、开火容差 %spx（<130px 时 +5px）；%s。"
        % (role, tier, _fmt(lead), _fmt(ideal), _fmt(tol), move_part)
    ]


def _gpt2_kernel_impl(role, shared):
    lead = shared["g2_lead"][role]
    ideal = shared["g2_ideal"][role]
    tier = "低级" if role < 4 else ("中级" if role < 8 else "高级")
    tol = 14 if role < 4 else 10
    if role < 4:
        tail = "r<4 不调用 nav.move、无躲弹，也没有视线/超射程/锁定修正"
    elif role < 8:
        tail = "r≥4 起 +230×视线 −180×超射程 +16×锁定，nav.move 躲弹权重 2.0；无 lanes/incoming/收割等高级评分，lead 无变速衰减"
    else:
        tail = (
            "r≥8 起 +230×视线 −180×超射程 +16×锁定、nav.move 躲弹权重 3.2，并额外计算 lanes/incoming/risk、"
            "+95 收割 −0.38×转炮角 −1.2×护盾；lead 带 0.26s 变速衰减（最低 ×0.33）；低血 <34% 或装填 >0.45 时 ideal+94"
        )
    return [
        "gpt_v2 role %s 数值档（%s）：lead=%s、ideal=min(0.76×reach, %spx)、开火容差 %spx（<130px 时 +5px）；%s。"
        " 首块为砖时 r=5 或 r≥8 或距离 <110px 才改瞄砖块；r==9 且 cooldown<0.28 先试 bank() 钢墙折射；所有 role 都返回 focus=锁定目标。"
        % (role, tier, _fmt(lead), _fmt(ideal), _fmt(tol), tail)
    ]


def _train_impl(level, cfg, facts):
    """训练人机：从 LEVELS 生成 3 条实现说明。"""
    keep = float(cfg["keep"])
    fire_gap = int(cfg["fire_gap"])
    b1 = (
        "Trainer 档位 %s：speed %s（移速比例）、keep %spx、lead %s、aim_err ±%s°（每 %s tick 重掷）、"
        "fire_tol %s°、fire_gap %s tick、dodge %s、orbit %s、idle_every %s / idle_len %s。"
        % (
            level, ("%.2f" % float(cfg["speed"])), _fmt(keep), _fmt(cfg["lead"]), _fmt(cfg["aim_err"]),
            _fmt(cfg["reaim"]), _fmt(cfg["fire_tol"]), fire_gap, _fmt(cfg["dodge"]), _fmt(cfg["orbit"]),
            _fmt(cfg["idle_every"]), _fmt(cfg["idle_len"]),
        )
    )
    base_aim = (
        "lead_aim(me, tgt, 500, %s)" % _fmt(cfg["lead"]) if float(cfg["lead"]) > 0 else "ang_to(me→tgt)（直瞄当前点）"
    )
    steel = (
        "easy 档不做遮挡判断，可能对钢墙开火"
        if level == "easy"
        else "中/困难档若 tk.ray_type==2（钢墙）则不开火，避免浪费炮弹"
    )
    b2 = (
        "瞄准/开火：基础角 = %s，再加每 %s tick 重掷的均匀随机误差 ±%s°；炮口与带误差瞄准角差 ≤%s° 且距上次开火 ≥%s tick 才击发；%s。"
        "目标固定为最近敌人，不做提前量以外的目标筛选。"
        % (base_aim, _fmt(cfg["reaim"]), _fmt(cfg["aim_err"]), _fmt(cfg["fire_tol"]), fire_gap, steel)
    )
    if int(cfg["idle_every"]):
        idle_txt = "每 %s tick 发呆 %s tick（move=0,0）" % (_fmt(cfg["idle_every"]), _fmt(cfg["idle_len"]))
    else:
        idle_txt = "不发呆（idle_every=0）"
    if float(cfg["orbit"]) > 0:
        orbit_txt = "带内以 orbit=%s 绕圈（侧向每 80–160 tick 随机换边，半径 keep×0.8）" % _fmt(cfg["orbit"])
    else:
        orbit_txt = "带内不绕圈：每 150 tick 仅前挪 40 tick（0.4×speed）"
    if float(cfg["dodge"]) > 0:
        dodge_txt = "躲弹：tk.dodge(半径 42px、权重 %s×0.9) 的结果 ×0.55 叠加到移动" % _fmt(cfg["dodge"])
    else:
        dodge_txt = "不躲弹（dodge=0）"
    b3 = (
        "走位：距最近敌人 >%spx 以 %s 倍速接近；<%spx 以 0.85×speed 后撤；%s；%s；%s；最后经 tk.steer() 做蹭墙修正。"
        "随机数种子 = 20261226 + Σord(level)，同一档位的误差序列可复现。"
        % (_fmt(keep), ("%.2f" % float(cfg["speed"])), _fmt(round(keep * 0.62)), orbit_txt, idle_txt, dodge_txt)
    )
    return [b1, b2, b3]


# ===========================================================================
# 分类 / 家族 / 难度 / 组装
# ===========================================================================
def derive_category(f):
    bid, tag = f["id"], f.get("tag", "")
    if bid == "残响":
        return "echo"
    if f.get("train") or tag == "训练":
        return "training"
    if bid.startswith("GPT-") and tag in ("高级协作", "中级", "低级"):
        return "gpt1"
    if tag in ("二代高级", "二代中级", "二代低级"):
        return "gpt2"
    if tag in ("三代低级", "三代中级", "三代高级"):
        return "v3"
    return "classic"


def derive_family(f, category):
    bid = f["id"]
    if category == "gpt1":
        return {"Squad": "gpt1_squad", "Field": "gpt1_field", "Basic": "gpt1_basic"}[f["base"]]
    if category == "gpt2":
        r = int(f["role"])
        return "gpt2_low" if r < 4 else ("gpt2_mid" if r < 8 else "gpt2_high")
    if category == "v3":
        r = int(f["role"])
        return "v3_low" if r < 4 else ("v3_mid" if r < 8 else "v3_high")
    if category == "classic":
        return CLASSIC_FAMILY[bid]
    if category == "echo":
        return "echo"
    if category == "training":
        return "training"
    raise ValueError("未知分类：%s" % category)


def derive_complexity(f, category):
    if category == "training":
        return "训练"
    tag = f.get("tag", "")
    if tag in ("高级协作", "二代高级", "三代高级"):
        return "高"
    if tag in ("中级", "二代中级", "三代中级"):
        return "中"
    if tag in ("低级", "二代低级", "三代低级"):
        return "低"
    return "—"


_V3_ROLE_NAMES = {r["code"]: r["name"] for r in V3_ROLES}


def build_profiles(bots_dir, facts=None, shared=None):
    """组装 64 份 profile（不含 tier/lp/rank 等动态字段；由 build_ai_data.py 合并）。"""
    bots_dir = Path(bots_dir)
    if facts is None:
        facts = extract_bot_facts(bots_dir)
    if shared is None:
        shared = extract_shared_facts(bots_dir.parent)
    profiles = {}
    for bid, f in facts.items():
        cur = CURATED.get(bid)
        if cur is None:
            raise KeyError("缺少策展内容：%s" % bid)
        cat = derive_category(f)
        fam = derive_family(f, cat)
        impl = list(cur.get("impl", []))
        ev = list(cur.get("evidence", []))
        if cat == "v3":
            role = int(f["role"])
            if role not in _V3_ROLE_NAMES:
                raise ValueError("%s 的 role=%r 不在 0–11" % (bid, role))
            role_name = _V3_ROLE_NAMES[role]
            impl = impl + _v3_kernel_impl(role, shared)
            ev = ev + [
                "bots/%s · role=%s + score_target" % (f["file"], role),
                "v3_tactics.py · V3Driver.decide() / lead 表 / ideal 表 / _bank_shot / 保排分支",
            ]
        elif cat == "gpt2":
            ri = int(f["role"])
            if ri not in GPT2_ROLE_NAMES:
                raise ValueError("%s 的 role=%r 不在 0–11" % (bid, ri))
            role = "gpt_v2·%s" % ri
            role_name = GPT2_ROLE_NAMES[ri]
            impl = impl + _gpt2_kernel_impl(ri, shared)
            ev = ev + [
                "bots/%s · role=%s + priority" % (f["file"], ri),
                "gpt_v2.py · Driver.decide() / bank() / lead 表 / ideal 表",
            ]
        elif cat == "gpt1":
            role = "%s·%s" % (f["base"], f["role"])
            if f["role"] not in GPT1_ROLE_NAMES:
                raise ValueError("%s 的 role=%r 无法映射" % (bid, f["role"]))
            role_name = GPT1_ROLE_NAMES[f["role"]]
            ev = ev + [
                "bots/%s · %s 子类 role=%s" % (f["file"], f["base"], f["role"]),
                "gpt_tactics.py · %s 对应分支" % f["base"],
            ]
        elif cat == "training":
            if not f.get("level"):
                raise ValueError("%s 缺少 level" % bid)
            role, role_name = "训练人机", BOT_ROLE[bid][1]
            cfg = shared["train_levels"][f["level"]]
            impl = _train_impl(f["level"], cfg, f) + impl
            ev = ev + [
                "bots/%s · level=%s" % (f["file"], f["level"]),
                "train_tactics.py · LEVELS['%s'] / Trainer.decide()" % f["level"],
            ]
        else:
            role, role_name = BOT_ROLE[bid]
            if fam == "classic_param":
                p = f.get("p")
                if not isinstance(p, dict):
                    raise ValueError("%s 缺少 P 参数表" % bid)
                impl = impl + _param_kernel_impl(p)
                ev = ev + [
                    "bots/%s · P 参数表" % f["file"],
                    "bots/%s · _choose_move() / _threats() / _safety() / TankAI.decide()" % f["file"],
                    "tankkit.py · bfs_path / lead_aim / orbit_dir / powerup_value",
                ]
            elif fam == "classic_v2":
                ev = ev + [
                    "bots/%s · P 参数表 / TankAI.decide()" % f["file"],
                    "tankkit.py · bfs_path / lead_aim / orbit_dir / powerup_value",
                ]
            elif fam == "classic_mech":
                ev = ev + ["bots/%s · TankAI.decide() / 模块级函数" % f["file"]]
            elif fam == "echo":
                ev = ["bots/残响.py · TankAI.decide() / P 残响专属键 / _should_fire()"] + ev
            else:
                raise ValueError("未处理的家族：%s / %s" % (bid, fam))
        responses = [{"when": w, "do": d} for (w, d) in cur["responses"]]
        profiles[bid] = {
            "id": bid,
            "category": cat,
            "family": fam,
            "complexity": derive_complexity(f, cat),
            "role": role,
            "roleName": role_name,
            "summary": cur["summary"],
            "signature": cur["signature"],
            "implementation": impl,
            "capabilities": list(cur["caps"]),
            "responses": responses,
            "strengths": list(cur["strengths"]),
            "weaknesses": list(cur["weaknesses"]),
            "evidence": _dedupe(ev),
        }
    return profiles
