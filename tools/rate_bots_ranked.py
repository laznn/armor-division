# -*- coding: utf-8 -*-
"""AI 段位评级（排位模拟版）：按 5v5 排位规则让当前全部常规 AI（v15：49 个 = 36 原班 + 12 GPT 二代 + 残响；训练 3 固定青铜）互相打，每人 300 场；
按最终 LP 排序 + 原金字塔比例切档（默认，段位保持金字塔形状）；LP 阈值直定档为对照口径。

用法：
    python rate_bots_ranked.py                     # 只模拟并打印（不写 ranks.json）
    python rate_bots_ranked.py --apply             # 模拟并写入 ranks.json
    python rate_bots_ranked.py --games 300 --workers 20 --batch 40 --apply
    python rate_bots_ranked.py --games 60 --workers 12   # 快速试跑（49×60=2940 seat=294 局）
    python rate_bots_ranked.py --serial            # 单进程对照/调试
    python rate_bots_ranked.py --selfcheck         # 只校验结算公式（不跑对局、不写文件）
    python rate_bots_ranked.py --rescore 明细.json --apply   # 不重跑对局，只按当前定段规则重算/写盘
    python rate_bots_ranked.py --tier-mode lp --apply        # 对照口径：按 LP 阈值直接定档 + 池子保底（非金字塔）

规则（全部沿用 ranked.py 现有实现，不另立一套）：
  * 起点：每个 AI 从 ranks.json 现有段位起步（不写回，整轮模拟期间 ranks.json 保持不变，
    armor_ai 的段位行为档位也仍是「现有段位」）：
        lp = TIER_FLOOR[现有段位] + 20，mmr = lp + --start-gap（默认 0：LP=MMR，无系统性上移），
        连胜/连败 = 0；AI 不做定位赛。
        （v12 pass1 曾用 --start-gap 125 复刻「玩家定位赛结束」状态；+125 新手加成 + 300 场
          会让整体 LP 上移、分布两极化（12 王者 / 1 钻石），故正式口径改为 0；见 README。）
  * 匹配：每局挑一个「当前场次最少」的 AI 当 focal（等价于排位里的玩家位），用
    ranked.match_info 算匹配档位（含 4 连胜 +1 档 / 10 连胜 +2 档 / 10 连败 -1 档），
    按 ranked.LOBBY_COMP 凑 10 人：focal 占自己当前段位的一席，其余 9 席按构成抽人；
    某档人不够 → 就近档补，同档池小 → 循环重复（与 build_lobby 一致）。
    尾段优先选没打满 300 场的 AI，保证所有常规 AI 最终都正好 300 场（当前 49 人 ×300=14700 seat=1470 局；
    若只评 36 原班则 36×300=10800 seat=1080 局）。
  * 分队：按当前模拟段位从高到低，尽量让两队段位总和接近（focal 固定 A 队；A 队 4 AI + focal，B 队 5 AI）。
  * 对局：与排位一致 —— 5v5、armor=dict(mode='歼灭', picks=[], fog=True, hills=True)（自动选车）、
    tactical=True、**size=按段位地图（v15）**：青铜/白银 small 24×16、黄金/铂金 medium 30×20、
    钻石/大师 large 40×26、王者/巅峰 huge 48×30；每局地图由 focal 的匹配档位（match_info）决定，
    未知档回退 medium；steel=50、time_limit=90，不录回放。
  * 结算：每个 seat 都算该 AI 的一场，逐 seat 按 ranked.apply_result 的正常排位分支更新
    LP / MMR / 连胜连败（无定位赛）：
        LP 变化 = clamp(round(20 ± 0.08*(mmr-lp)), 10, 32)；LP 下限 0；gap 限幅 ±200
        赢：MMR +20（4 连胜起 +30）   输：MMR -20（4 连败起 -30；10 连败再 -20）
        平：LP 不变、连胜/连败清零
  * 定段（`--tier-mode`）：
      - **pyramid（默认/正式）**：按最终 LP 排序（LP 降序 → 胜场降序 → id）+ **原金字塔比例切档**
        （王者 8% / 大师 8% / 钻石 13% / 铂金 17% / 黄金 19% / 白银 19% / 青铜其余）：
        常规 AI 按比例切档（具体名额由 pyramid_allocate(n) 按最大余数分配；如 36 常规时为
        王者 3 / 大师 3 / 钻石 5 / 铂金 6 / 黄金 7 / 白银 7 / 青铜 5；当前 49 常规由函数计算）；
        训练人机固定青铜、不参与（当前 3 个 → 青铜 +3）。
        与 rate_bots.py 用同一套 PLAN；段位保持金字塔，但排序依据从 1v1 积分换成 300 场 5v5 排位模拟的最终 LP。
      - **lp（对照）**：按 tier_of(最终 LP) 直接定档 + 池子保底/上限（王者 3~8、大师 3~8、
        钻石/铂金/黄金/白银 各 ≥4）—— v12 试验口径，会得到 7 王者/1 大师 等非金字塔分布，仅作对照。
    训练人机固定青铜、不参与模拟与重评。定段调整会打印并写进 ranks.json 的 `_meta`，不会偷偷改。
  * 与 rate_bots.py 的关系：rate_bots.py 是「10 种子 1v1 循环赛 + 金字塔切档」的旧评级/备选；
    正式 AI 段位以本脚本（排位模拟）为准。重跑 rate_bots.py --apply 会用 1v1 结果覆盖 ranks.json。

性能：v15 起地图按段位混跑（small/medium/large/huge）；49 常规 AI × 300 场 = 1470 局。
       dry run（--games 20 --workers 12）实测见 _rankdev/v15_rating_adapt_report.txt；
       主进程负责调度/结算（动态匹配），worker 只跑 run_match。
       CPU 核少时自动减少进程；`--workers N` 可手动指定。
"""
import argparse
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import engine
import ranked

BOTS = os.path.join(HERE, "bots")
RANKS_PATH = os.path.join(HERE, "ranks.json")

# 与 ranked.py 排位一致
ARMOR = {"mode": "歼灭", "picks": [], "fog": True, "hills": True}
TEAM_SIZE = ranked.RANKED_TEAM_SIZE              # 5
SEATS_PER_MATCH = TEAM_SIZE * 2                  # 10
TIME_LIMIT = ranked.RANKED_TIME_LIMIT            # 90.0
TRAIN_TIER = "青铜"


# ---- v15：5v5 地图按段位（lead 在 ranked.py 定义 SIZE_BY_TIER / size_for_tier；这里做向下兼容）----
def _size_for_tier(tier):
    """段位 → 地图；优先用 ranked.size_for_tier，缺省回退 ranked.RANKED_SIZE（medium）。"""
    fn = getattr(ranked, "size_for_tier", None)
    if callable(fn):
        try:
            return fn(tier)
        except Exception:
            pass
    m = getattr(ranked, "SIZE_BY_TIER", None) or {}
    if isinstance(m, dict) and m.get(str(tier or "")):
        return m[str(tier)]
    return getattr(ranked, "RANKED_SIZE", "medium")


def _size_by_tier_map():
    """完整 {段位: 地图}（含所有 TIERS；兼容部分 SIZE_BY_TIER）。"""
    out = {str(t): str(_size_for_tier(t)) for t in getattr(ranked, "TIERS", [])}
    m = getattr(ranked, "SIZE_BY_TIER", None)
    if isinstance(m, dict):
        for k, v in m.items():
            out[str(k)] = str(v)
    return out


def _current_size_rule():
    """v15 地图规则元数据：tier_map + 完整映射 + fallback。"""
    return {"rule": "tier_map", "size_by_tier": _size_by_tier_map(),
            "fallback": getattr(ranked, "RANKED_SIZE", "medium")}


def _size_label(sz):
    lab = (getattr(engine, "ARENA_SIZE_LABEL", None) or {}).get(str(sz))
    return ("%s %s" % (sz, lab)) if lab else str(sz)


def _size_rule_desc(rule):
    """把 size 规则压成一行中文（报告/元数据 note 用）。"""
    if not isinstance(rule, dict):
        return "固定 %s" % _size_label(rule)
    if rule.get("rule") == "tier_map":
        m = rule.get("size_by_tier") or _size_by_tier_map()
        order = list(getattr(ranked, "TIERS", [])) or list(m.keys())
        groups = {}
        for t in order:
            if t in m:
                groups.setdefault(m[t], []).append(t)
        for t, sz in m.items():
            if t not in order:
                groups.setdefault(sz, []).append(t)
        parts = []
        for sz in ("small", "medium", "large", "huge"):
            if sz in groups:
                parts.append("%s %s" % ("/".join(groups[sz]), _size_label(sz)))
        for sz, ts in groups.items():
            if sz not in ("small", "medium", "large", "huge"):
                parts.append("%s %s" % ("/".join(ts), _size_label(sz)))
        return "按段位地图（%s；每局按 focal 匹配档位；未知回退 %s）" % (
            "；".join(parts), rule.get("fallback", getattr(ranked, "RANKED_SIZE", "medium")))
    if rule.get("rule") == "fixed":
        return "固定 %s（旧明细重算；未按 v15 段位地图重跑）" % _size_label(rule.get("size"))
    return "size=%s" % rule


def _map_note(size_rule):
    """ranks.json _note 里的地图规则说明（rescore 旧明细时如实说明未按 v15 重跑）。"""
    if isinstance(size_rule, dict) and size_rule.get("rule") == "tier_map":
        return (" 地图（v15）：5v5 排位按段位自动选图（%s；每局按 focal 匹配档位；未知回退 %s）。" % (
            _size_rule_desc(size_rule), size_rule.get("fallback", getattr(ranked, "RANKED_SIZE", "medium"))))
    return (" 地图：本结果沿用旧明细固定图 %s（--rescore 不重跑对局，未按 v15 段位地图重跑）。" % _size_rule_desc(size_rule))

# 定段方式（--tier-mode）：
#   pyramid（默认/正式）：按最终 LP 排序 + 原金字塔比例切档（与 rate_bots.py 同一套 PLAN）
#   lp：按 LP 阈值直接定档 + 池子保底/上限（v12 试验口径：会得到 7 王者/1 大师 等非金字塔分布，仅作对照）
PYRAMID_PLAN = [("王者", 0.08), ("大师", 0.08), ("钻石", 0.13), ("铂金", 0.17), ("黄金", 0.19), ("白银", 0.19)]

# lp 模式的池子保底 / 上限（避免某档空掉，也避免某档只剩 1~3 人导致排位/段位内战循环重复占席）
MIN_TIER = {"王者": 3, "大师": 3, "钻石": 4, "铂金": 4, "黄金": 4, "白银": 4, "青铜": 0}
MAX_TIER = {"王者": 8, "大师": 8}


def pyramid_allocate(n_regular):
    """按原金字塔比例把 n_regular 个常规 AI 分到各档（与 rate_bots.allocate 同规则）；返回 {段位: 人数}（含青铜）。"""
    counts = {}
    for tier, ratio in PYRAMID_PLAN:
        counts[tier] = max(1, int(round(n_regular * ratio)))
    total = sum(counts.values())
    while total >= n_regular and n_regular > 0:
        for tier, _ in reversed(PYRAMID_PLAN):
            if counts[tier] > 1:
                counts[tier] -= 1
                total -= 1
                break
        else:
            break
    counts["青铜"] = max(0, n_regular - total)
    return counts


# ==========================================================================
# 结算公式（逐字对齐 ranked.apply_result 的正常排位分支；无定位赛）
# ==========================================================================
def apply_seat(st, win, draw):
    """按 ranked.py 现有排位规则结算一场（一个 seat）；返回结算记录。"""
    before_lp = st["lp"]
    before_tier = ranked.tier_of(before_lp)
    gap = st["mmr"] - st["lp"]
    if draw:
        delta = 0
        st["win_streak"] = 0
        st["loss_streak"] = 0
        st["draws"] += 1
    elif win:
        delta = int(max(10, min(32, round(ranked.BASE + ranked.K * gap))))
        st["lp"] = before_lp + delta
        st["win_streak"] = st.get("win_streak", 0) + 1
        st["loss_streak"] = 0
        st["best_win_streak"] = max(st.get("best_win_streak", 0), st["win_streak"])
        st["mmr"] += 20 + (10 if st["win_streak"] >= 4 else 0)
        st["wins"] += 1
    else:
        loss = int(max(10, min(32, round(ranked.BASE - ranked.K * gap))))
        st["lp"] = max(0, before_lp - loss)
        delta = st["lp"] - before_lp
        st["loss_streak"] = st.get("loss_streak", 0) + 1
        st["win_streak"] = 0
        st["best_loss_streak"] = max(st.get("best_loss_streak", 0), st["loss_streak"])
        st["mmr"] -= (20 + (10 if st["loss_streak"] >= 4 else 0)
                      + (20 if st["loss_streak"] >= 10 else 0))
        st["losses"] += 1
    # 隐藏分与显性分差距限幅
    if st["mmr"] - st["lp"] > ranked.GAP_MAX:
        st["mmr"] = st["lp"] + ranked.GAP_MAX
    elif st["mmr"] - st["lp"] < ranked.GAP_MIN:
        st["mmr"] = st["lp"] + ranked.GAP_MIN

    after_tier = ranked.tier_of(st["lp"])
    promoted = ranked.tier_index(after_tier) > ranked.tier_index(before_tier)
    demoted = ranked.tier_index(after_tier) < ranked.tier_index(before_tier)
    if promoted:
        st["promotions"] += 1
    if demoted:
        st["demotions"] += 1
    if st["lp"] > st.get("peak_lp", 0):
        st["peak_lp"] = st["lp"]
        st["peak_tier"] = after_tier
    st["seats"] += 1
    rec = {
        "w": 1 if (win and not draw) else (0 if draw else -1),
        "d": delta,
        "lp": st["lp"],
        "t": after_tier,
        "before_tier": before_tier,
        "mmr": st["mmr"],
        "ws": st["win_streak"],
        "ls": st["loss_streak"],
        "promoted": promoted,
        "demoted": demoted,
    }
    st["history"].append(rec)
    return rec


def preview_delta(lp, mmr):
    """下一局 LP 预览（与 ranked.next_preview 同公式）。"""
    gap = mmr - lp
    return {"win": int(max(10, min(32, round(ranked.BASE + ranked.K * gap)))),
            "loss": -int(max(10, min(32, round(ranked.BASE - ranked.K * gap))))}


def selfcheck():
    """不跑对局，只校验结算/预览公式与 ranked.py 的已知行为一致。"""
    ok = True

    def expect(name, got, want):
        nonlocal ok
        good = got == want
        ok = ok and good
        print("  %-46s %s  got=%s want=%s" % (name, "OK" if good else "FAIL", got, want))

    print("=== 结算公式自检（对齐 _ranked_test 的已知曲线） ===")
    # 定位黄金后：LP 220、MMR 345 → 首局 胜+30 / 负-10；下一局预览 胜+29 / 负-11
    st = {"lp": 220, "mmr": 345, "win_streak": 0, "loss_streak": 0,
          "best_win_streak": 0, "best_loss_streak": 0, "wins": 0, "losses": 0,
          "draws": 0, "seats": 0, "promotions": 0, "demotions": 0,
          "peak_lp": 220, "peak_tier": "黄金", "history": []}
    expect("黄金 220 / MMR 345 预览", preview_delta(220, 345), {"win": 30, "loss": -10})
    r = apply_seat(st, False, False)
    expect("首败：LP 220→210，-10", (r["lp"], r["d"]), (210, -10))
    expect("首败后预览", preview_delta(st["lp"], st["mmr"]), {"win": 29, "loss": -11})
    r2 = apply_seat(st, False, False)
    r3 = apply_seat(st, False, False)
    expect("三连败：第三场 -12，LP 187，MMR 285", (r3["d"], r3["lp"], r3["mmr"]), (-12, 187, 285))
    expect("三连败后预览", preview_delta(st["lp"], st["mmr"]), {"win": 28, "loss": -12})

    # 连胜：第 4 胜起 MMR +30
    st2 = {"lp": 500, "mmr": 500, "win_streak": 0, "loss_streak": 0,
           "best_win_streak": 0, "best_loss_streak": 0, "wins": 0, "losses": 0,
           "draws": 0, "seats": 0, "promotions": 0, "demotions": 0,
           "peak_lp": 500, "peak_tier": "大师", "history": []}
    mmr_trace, lp_trace = [], []
    for _ in range(4):
        before_mmr, before_lp = st2["mmr"], st2["lp"]
        apply_seat(st2, True, False)
        mmr_trace.append(st2["mmr"] - before_mmr)
        lp_trace.append(st2["lp"] - before_lp)
    expect("4 连胜 MMR 增量（+20,+20,+20,+30）", mmr_trace, [20, 20, 20, 30])
    expect("4 连胜 LP 增量（+20×4）", lp_trace, [20, 20, 20, 20])

    # 连败：4 连败起 -30，10 连败再 -20（-50）
    st3 = {"lp": 500, "mmr": 500, "win_streak": 0, "loss_streak": 0,
           "best_win_streak": 0, "best_loss_streak": 0, "wins": 0, "losses": 0,
           "draws": 0, "seats": 0, "promotions": 0, "demotions": 0,
           "peak_lp": 500, "peak_tier": "大师", "history": []}
    deltas = []
    lps = []
    for _ in range(10):
        before = st3["mmr"]
        apply_seat(st3, False, False)
        deltas.append(st3["mmr"] - before)
        lps.append(st3["lp"])
    expect("4 连败起 MMR 变化", deltas[:4], [-20, -20, -20, -30])
    expect("10 连败 MMR 变化（第 10 场 -50）", deltas[9], -50)
    expect("LP 下限 0", min(lps) >= 0, True)

    # 平局：LP 不变、连胜连败清零
    st4 = {"lp": 300, "mmr": 340, "win_streak": 3, "loss_streak": 0,
           "best_win_streak": 3, "best_loss_streak": 0, "wins": 0, "losses": 0,
           "draws": 0, "seats": 0, "promotions": 0, "demotions": 0,
           "peak_lp": 300, "peak_tier": "铂金", "history": []}
    r = apply_seat(st4, False, True)
    expect("平局：LP 不变、连胜清零", (r["d"], st4["lp"], st4["win_streak"], st4["loss_streak"]),
           (0, 300, 0, 0))

    print("自检%s" % ("通过 ✓" if ok else "失败 ✗"))
    return ok


# ==========================================================================
# 模拟状态 / 匹配 / 分队
# ==========================================================================
def make_state(bot_id, init_tier, start_gap=None):
    lp = ranked.TIER_FLOOR.get(init_tier, 0) + 20
    if start_gap is None:
        start_gap = 0.0
    return {
        "id": bot_id, "init_tier": init_tier, "init_lp": lp,
        "lp": lp, "mmr": lp + start_gap,
        "win_streak": 0, "loss_streak": 0,
        "best_win_streak": 0, "best_loss_streak": 0,
        "seats": 0, "wins": 0, "losses": 0, "draws": 0,
        "promotions": 0, "demotions": 0,
        "peak_lp": lp, "peak_tier": init_tier,
        "placement_left": 0, "history": [],
    }


def _tier_of_state(st):
    return ranked.tier_of(st["lp"])


def _pick_filler(tier, states, planned, games, focal_id, rng):
    """为匹配档位 tier 挑一个座位：同档优先（可重复），不够就近档补；尾段优先未满场次。"""
    def available(ids):
        return [i for i in ids if planned[i] < games and i != focal_id]

    def choose(ids):
        if not ids:
            return None
        low = min(planned[i] for i in ids)
        pool = sorted([i for i in ids if planned[i] == low])
        return rng.choice(pool)

    # 1) 本档（同档池小就循环重复）
    cands = available([i for i in states if _tier_of_state(states[i]) == tier])
    pick = choose(cands)
    if pick is not None:
        return pick, tier
    # 2) 就近档补：先低后高（与 ranked.build_lobby 的兜底顺序一致）
    ti = ranked.tier_index(tier)
    for d in range(1, len(ranked.TIERS)):
        for cand_tier in (ti - d, ti + d):
            if 0 <= cand_tier < len(ranked.TIERS):
                t = ranked.TIERS[cand_tier]
                cands = available([i for i in states if _tier_of_state(states[i]) == t])
                pick = choose(cands)
                if pick is not None:
                    return pick, t
    # 3) 实在没人：任何未满场次、且不是 focal 的 AI
    pick = choose(available(list(states.keys())))
    if pick is not None:
        return pick, _tier_of_state(states[pick])
    # 4) 最后兜底：允许 focal 自己再占一席（只在极尾段可能出现）
    if planned.get(focal_id, 0) < games:
        return focal_id, _tier_of_state(states[focal_id])
    return None, None


def build_lobby(states, planned, games, focal_id, match_idx, base_seed, rng):
    """按排位规则拼一局：focal 当玩家位；返回 {a_ids, b_ids, seats, ...}。"""
    focal = states[focal_id]
    info = ranked.match_info(focal)
    match_tier = info["tier"]
    size = _size_for_tier(match_tier)      # v15：5v5 地图按匹配段位
    comp = ranked.composition(match_tier, rng)
    ftier = _tier_of_state(focal)
    # focal 占自己段位的一席；若匹配档构成里没有自己段位，就占人数最多的档（同 build_lobby）
    if comp.get(ftier, 0) > 0:
        comp[ftier] -= 1
    else:
        best = max(comp.items(), key=lambda kv: (kv[1], ranked.TIER_FLOOR[kv[0]]))[0]
        comp[best] -= 1

    planned[focal_id] = planned.get(focal_id, 0) + 1
    seats = [{"bot": focal_id, "tier": ftier, "team": 0, "role": "focal"}]
    fallback_used = False
    for t in ranked.TIERS:
        need = comp.get(t, 0)
        for _ in range(need):
            pick, actual_tier = _pick_filler(t, states, planned, games, focal_id, rng)
            if pick is None:
                break
            if actual_tier != t:
                fallback_used = True
            planned[pick] = planned.get(pick, 0) + 1
            seats.append({"bot": pick, "tier": actual_tier, "team": -1,
                          "role": "filler", "want_tier": t})

    # 分队：focal 固定 A 队（玩家位）；其余 9 人按当前段位从高到低，尽量两队段位总和接近
    ai_seats = seats[1:]
    # 同段位内随机打散，避免固定偏向某几个 bot
    rng.shuffle(ai_seats)
    ai_seats.sort(key=lambda s: -ranked.tier_index(s["tier"]))
    a_seats, b_seats = [], []
    a_sum = ranked.tier_index(ftier)       # focal 的段位计入 A 队强度
    b_sum = 0
    for s in ai_seats:
        ti = ranked.tier_index(s["tier"])
        if len(a_seats) >= TEAM_SIZE - 1:
            b_seats.append(s)
            b_sum += ti
        elif len(b_seats) >= TEAM_SIZE:
            a_seats.append(s)
            a_sum += ti
        elif a_sum <= b_sum:
            a_seats.append(s)
            a_sum += ti
        else:
            b_seats.append(s)
            b_sum += ti
    team_a = [seats[0]] + a_seats
    team_b = b_seats
    if len(team_a) != TEAM_SIZE or len(team_b) != TEAM_SIZE:
        raise RuntimeError("lobby 分队异常: A=%d B=%d（focal=%s, 需求=%s）" % (
            len(team_a), len(team_b), focal_id, comp))
    for s in team_a:
        s["team"] = 0
    for s in team_b:
        s["team"] = 1

    a_ids = [s["bot"] for s in team_a]
    b_ids = [s["bot"] for s in team_b]
    seed = int(base_seed) + int(match_idx) * 1009
    return {
        "match_idx": match_idx,
        "seed": seed,
        "match_tier": match_tier,
        "size": size,
        "focal": focal_id,
        "focal_tier": ftier,
        "tier_sum": [a_sum, b_sum],
        "fallback": fallback_used,
        "a_ids": a_ids,
        "b_ids": b_ids,
        "seats": team_a + team_b,
    }


# ==========================================================================
# 并行执行（worker 只跑 run_match；主进程调度/结算）
# ==========================================================================
_META_CACHE = {}


def _get_meta(bot_id):
    m = _META_CACHE.get(bot_id)
    if m is None:
        m = engine.get_bot(BOTS, bot_id)
        if not m or not m.get("ok"):
            raise RuntimeError("bot 加载失败: %s (%s)" % (bot_id, (m or {}).get("error", "")))
        _META_CACHE[bot_id] = m
    return m


def _worker_run(job):
    """job = (match_idx, a_ids, b_ids, seed, size)；兼容旧 4 元组（回退 RANKED_SIZE）。返回精简结果。"""
    if len(job) >= 5:
        match_idx, a_ids, b_ids, seed, size = job[:5]
    else:
        match_idx, a_ids, b_ids, seed = job[:4]
        size = getattr(ranked, "RANKED_SIZE", "medium")
    size = str(size or getattr(ranked, "RANKED_SIZE", "medium"))
    try:
        ra = [engine.BotRunner(_get_meta(x)) for x in a_ids]
        rb = [engine.BotRunner(_get_meta(x)) for x in b_ids]
        r = engine.run_match(ra, rb, seed=int(seed), record=False,
                             time_limit=TIME_LIMIT, tactical=True,
                             steel=ranked.RANKED_STEEL, size=size,
                             armor=dict(ARMOR))
        res = r["result"]
        return {
            "match_idx": match_idx,
            "size": size,
            "winner": res["winner"],
            "reason": res["reason"],
            "time": res["time"],
            "hp": res["hp"],
            "errors": [s["errors"] for s in r["stats"]],
            "shots": sum(s["shots"] for s in r["stats"]),
            "hits": sum(s["hits"] for s in r["stats"]),
        }
    except Exception as exc:  # 交给主进程重试/报错
        return {"match_idx": match_idx, "error": "%s: %s" % (type(exc).__name__, exc)}


def _run_batch(ex, jobs):
    """跑一批对局；worker 异常时回退串行重试一次。"""
    if not jobs:
        return []
    if ex is not None:
        futs = [ex.submit(_worker_run, j) for j in jobs]
        outs = [f.result() for f in futs]
    else:
        outs = [_worker_run(j) for j in jobs]
    for i, out in enumerate(outs):
        if out.get("error"):
            print("  ! 对局 #%s 失败，重试一次：%s" % (jobs[i][0], out["error"]))
            retry = _worker_run(jobs[i])
            if retry.get("error"):
                raise RuntimeError("对局 #%s 重试仍失败：%s" % (jobs[i][0], retry["error"]))
            outs[i] = retry
    return outs


# ==========================================================================
# 主模拟
# ==========================================================================
def simulate(states, games, workers, batch, seed, progress=True):
    ids = list(states.keys())
    n = len(ids)
    total_seats = n * games
    total_matches = total_seats // SEATS_PER_MATCH
    planned = {i: 0 for i in ids}
    rng = random.Random(seed)
    errors_by_bot = {i: 0 for i in ids}
    stats = {"matches": 0, "seats": 0, "draws": 0, "fallback_lobbies": 0,
             "errors": 0, "cgame": 0.0, "cgame_n": 0, "winner_a": 0, "winner_b": 0,
             "timeouts": 0, "by_size": {}}
    ex = None
    if workers and workers > 1:
        from concurrent.futures import ProcessPoolExecutor
        ex = ProcessPoolExecutor(max_workers=workers)
    t0 = time.time()
    match_idx = 0
    try:
        while match_idx < total_matches:
            take = min(batch, total_matches - match_idx)
            lobbies = []
            jobs = []
            for _ in range(take):
                # focal：优先选当前计划场次最少的 AI（随机打破平局）
                low = min(planned[i] for i in ids if planned[i] < games)
                pool = sorted([i for i in ids if planned[i] == low])
                focal = rng.choice(pool)
                lob = build_lobby(states, planned, games, focal, match_idx, seed, rng)
                lobbies.append(lob)
                jobs.append((match_idx, lob["a_ids"], lob["b_ids"], lob["seed"], lob["size"]))
                match_idx += 1
            outs = _run_batch(ex, jobs)
            for lob, out in zip(lobbies, outs):
                winner = out["winner"]
                size = str(lob.get("size") or out.get("size") or "?")
                is_timeout = (out.get("reason") == "timeout")
                bs = stats["by_size"].setdefault(size, {
                    "size": size, "matches": 0, "cgame": 0.0, "timeouts": 0,
                    "winner_a": 0, "winner_b": 0, "draws": 0, "errors": 0})
                stats["matches"] += 1
                stats["seats"] += SEATS_PER_MATCH
                stats["cgame"] += out.get("time", 0.0)
                stats["cgame_n"] += 1
                bs["matches"] += 1
                bs["cgame"] += out.get("time", 0.0)
                if is_timeout:
                    stats["timeouts"] += 1
                    bs["timeouts"] += 1
                if winner == 0:
                    stats["winner_a"] += 1
                    bs["winner_a"] += 1
                elif winner == 1:
                    stats["winner_b"] += 1
                    bs["winner_b"] += 1
                else:
                    stats["draws"] += 1
                    bs["draws"] += 1
                if lob["fallback"]:
                    stats["fallback_lobbies"] += 1
                errs = out.get("errors") or []
                for k, e in enumerate(errs):
                    if e:
                        seat = lob["seats"][k]
                        errors_by_bot[seat["bot"]] += e
                        stats["errors"] += e
                        bs["errors"] += e
                # 逐 seat 结算（乱序处理，避免同局重复上场的先后偏差）
                seats = list(lob["seats"])
                random.Random(lob["seed"] ^ 0x5EED).shuffle(seats)
                for seat in seats:
                    draw = winner is None
                    win = (not draw) and (winner == seat["team"])
                    apply_seat(states[seat["bot"]], win, draw)
            if progress:
                done = match_idx
                el = time.time() - t0
                pct = done * 100.0 / total_matches
                eta = el / max(1, done) * (total_matches - done)
                print("  [%4d/%4d 局 %5.1f%%] %5d seat · %5.1fs · 剩约 %.1fmin" % (
                    done, total_matches, pct, done * SEATS_PER_MATCH, el, eta / 60.0))
    finally:
        if ex is not None:
            ex.shutdown(wait=True)
    stats["elapsed"] = time.time() - t0
    stats["errors_by_bot"] = {k: v for k, v in errors_by_bot.items() if v}
    return stats


# ==========================================================================
# 定段 + 保底
# ==========================================================================
def _assign_tiers_pyramid(states, train_ids):
    """正式口径：按最终 LP 排序 + 原金字塔比例切档（与 rate_bots.py 同一套 PLAN）。

    常规 AI 按比例切档（名额由 pyramid_allocate(n) 按最大余数分配；训练人机固定青铜、不参与）。
    排序：最终 LP 降序 → 胜场降序 → id；训练人机固定青铜、不参与。
    """
    regular = list(states.keys())
    order = sorted(regular, key=lambda i: (-states[i]["lp"], -int(states[i].get("wins", 0)), i))
    counts = pyramid_allocate(len(regular))
    tier_of_bot = {}
    idx = 0
    for tier, _ratio in PYRAMID_PLAN:
        n = counts.get(tier, 0)
        for b in order[idx:idx + n]:
            tier_of_bot[b] = tier
        idx += n
    for b in order[idx:]:
        tier_of_bot[b] = "青铜"
    for i in train_ids:
        tier_of_bot[i] = TRAIN_TIER
    return tier_of_bot, []


def _assign_tiers_lp(states, train_ids, old_ranks):
    """试验口径（--tier-mode lp）：按 LP 阈值直接定档，再做池子保底/上限；返回 (tier_of_bot, fallback列表)。

    池子规则（避免排位/段位内战某档空掉或只剩 1~3 人循环占席）：
      王者 3~8、大师 3~8；钻石/铂金/黄金/白银 各 ≥4；青铜由训练人机保证。
    """
    regular = list(states.keys())
    tier_of_bot = {i: min(_tier_of_state(states[i]), "王者", key=ranked.tier_index) for i in regular}
    fallback = []

    def count(t):
        return sum(1 for i in regular if tier_of_bot[i] == t)

    def move_to(bot, target, reason):
        old = tier_of_bot[bot]
        if old == target:
            return
        tier_of_bot[bot] = target
        fallback.append({"bot": bot, "from": old, "to": target,
                         "lp": states[bot]["lp"], "reason": reason})

    # 1) 上限：王者/大师 超员 → 按 LP 最低者降到下一档（王者→大师→钻石）
    for target in ("王者", "大师"):
        cap = MAX_TIER[target]
        lower = "大师" if target == "王者" else "钻石"
        while count(target) > cap:
            members = sorted([i for i in regular if tier_of_bot[i] == target],
                             key=lambda i: (states[i]["lp"], i))
            move_to(members[0], lower, "池子上限：%s ≤ %d 人，按 LP 最低降到 %s" % (target, cap, lower))

    # 2) 下限：王者/大师 ≥3 → 从相邻档 / 人多的档按 LP 最接近补（源档不破自身保底；
    #    例如 王者 超员降到 大师 后 大师 仍不足 3，可从 王者 的溢出里再调 1 个，而不是把 黄金 硬拉上大师）
    for target in ("王者", "大师"):
        ti = ranked.tier_index(target)
        tmid = (ranked.TIER_FLOOR[target] + 75.0) if target == "王者" else (ranked.TIER_FLOOR[target] + ranked.TIER_W * 0.5)
        while count(target) < MIN_TIER[target]:
            cands = [i for i in regular
                     if tier_of_bot[i] != target
                     and count(tier_of_bot[i]) - 1 >= MIN_TIER.get(tier_of_bot[i], 0)]
            if not cands:
                cands = [i for i in regular if tier_of_bot[i] != target]
            if not cands:
                print("  ! 警告：%s 档不足 %d 人且找不到可提的 AI" % (target, MIN_TIER[target]))
                break
            bot = sorted(cands, key=lambda i: (abs(ranked.tier_index(tier_of_bot[i]) - ti),
                                               abs(states[i]["lp"] - tmid), -states[i]["lp"], i))[0]
            src = tier_of_bot[bot]
            move_to(bot, target, "保底：%s 至少 %d 人，从 %s 按 LP 最近补入" % (target, MIN_TIER[target], src))

    # 3) 中段位（钻石/铂金/黄金/白银）各 ≥4 → 从相邻档/人多的档按 LP 最接近补入
    for target in ("钻石", "铂金", "黄金", "白银"):
        ti = ranked.tier_index(target)
        floor = ranked.TIER_FLOOR[target]
        hi = ranked.TIER_FLOOR.get(ranked.TIERS[ti + 1]) if ti + 1 < len(ranked.TIERS) else floor + ranked.TIER_W
        mid = (floor + hi) / 2.0
        while count(target) < MIN_TIER[target]:
            cands = []
            for i in regular:
                src = tier_of_bot[i]
                if src == target:
                    continue
                if count(src) - 1 < MIN_TIER.get(src, 0):
                    continue
                cands.append(i)
            if not cands:
                print("  ! 警告：%s 档不足 %d 人且找不到可补的 AI" % (target, MIN_TIER[target]))
                break
            bot = sorted(cands, key=lambda i: (abs(ranked.tier_index(tier_of_bot[i]) - ti),
                                               abs(states[i]["lp"] - mid), -states[i]["lp"], i))[0]
            src = tier_of_bot[bot]
            move_to(bot, target, "池子保底：%s ≥ %d 人，从 %s 补入" % (target, MIN_TIER[target], src))

    # 4) 再检查一次上限（步骤 2/3 可能往王者/大师提人；若超限再降）
    for target in ("王者", "大师"):
        cap = MAX_TIER[target]
        lower = "大师" if target == "王者" else "钻石"
        while count(target) > cap:
            members = sorted([i for i in regular if tier_of_bot[i] == target],
                             key=lambda i: (states[i]["lp"], i))
            move_to(members[0], lower, "池子上限复核：%s ≤ %d 人，按 LP 最低降到 %s" % (target, cap, lower))

    # 训练人机固定青铜
    for i in train_ids:
        tier_of_bot[i] = TRAIN_TIER
    return tier_of_bot, fallback


def assign_tiers(states, train_ids, old_ranks, mode="pyramid"):
    """定段入口：mode='pyramid'（默认）按最终 LP 排序 + 金字塔比例切档；mode='lp' 按 LP 阈值 + 池子保底。"""
    if mode == "lp":
        tiers, changes = _assign_tiers_lp(states, train_ids, old_ranks)
    else:
        tiers, changes = _assign_tiers_pyramid(states, train_ids)
    engine.protect_peak(tiers, old_ranks)
    return tiers, changes


# ==========================================================================
# 输出 / 写盘
# ==========================================================================
def _fmt_lp_delta(st):
    return "%d→%d" % (st["init_lp"], st["lp"])


def print_report(states, tiers, fallback, train_ids, sim_stats, games, args):
    order = sorted(states.keys(), key=lambda i: (-ranked.tier_index(tiers[i]), -states[i]["lp"], i))
    print()
    print("=" * 96)
    print("A. 模拟概况")
    print("  AI：%d 个常规 AI（训练人机 %d 个固定青铜、不参与）· 每人 %d 场 = %d seat · %d 局 5v5" % (
        len(states), len(train_ids), games, len(states) * games, sim_stats["matches"]))
    print("  耗时 %.1fs（%.2f 局/秒）· 平均对局 %.1fs（超时按总血量判胜）· A 胜 %d / B 胜 %d / 平 %d" % (
        sim_stats["elapsed"], sim_stats["matches"] / max(0.01, sim_stats["elapsed"]),
        sim_stats["cgame"] / max(1, sim_stats["cgame_n"]),
        sim_stats["winner_a"], sim_stats["winner_b"], sim_stats["draws"]))
    size_rule = getattr(args, "size_rule", None) or _current_size_rule()
    print("  对局参数：tactical=True · size=%s · steel=%d · time_limit=%s · armor=%s（自动选车）" % (
        _size_rule_desc(size_rule), ranked.RANKED_STEEL, ranked.RANKED_TIME_LIMIT, ARMOR))
    print("  起始：lp=段位底分+20、mmr=lp+%d；focal 当玩家位；匹配档位含连胜/连败跨档；"
          "结算沿用 ranked.py（LP 20±0.08*gap；MMR 胜+20/4连胜+30、负-20/4连败-30/10连败-50）" % int(getattr(args, "start_gap", 0.0)))
    if sim_stats["errors"]:
        print("  ! 对局内 bot 异常总数：%d（%s）" % (sim_stats["errors"], sim_stats["errors_by_bot"]))
    else:
        print("  bot 异常：0")
    print("  构造兜底局数（某档缺人→就近补/重复）：%d / %d" % (sim_stats["fallback_lobbies"], sim_stats["matches"]))
    by_size = sim_stats.get("by_size") or {}
    if by_size:
        order_sz = [s for s in ("small", "medium", "large", "huge") if s in by_size]
        order_sz += [s for s in by_size if s not in order_sz]
        print("  各图对局（按 focal 匹配档位取图；v15 段位地图）：")
        for sz in order_sz:
            v = by_size[sz]
            nm = max(1, v.get("matches", 0))
            print("    %-6s %4d 局（%4.1f%%）· 平均对局 %5.1fs · 超时 %3d（%4.0f%%）· A 胜 %3d / B 胜 %3d / 平 %d · bot 异常 %d" % (
                sz, v.get("matches", 0), v.get("matches", 0) * 100.0 / max(1, sim_stats.get("matches", 0)),
                v.get("cgame", 0.0) / nm, v.get("timeouts", 0), v.get("timeouts", 0) * 100.0 / nm,
                v.get("winner_a", 0), v.get("winner_b", 0), v.get("draws", 0), v.get("errors", 0)))
        print("    合计超时 %d / %d（%.0f%%）；各图平均对局时长见上（按模拟时间计，不含排队/结算开销）" % (
            sim_stats.get("timeouts", 0), sim_stats.get("matches", 0),
            sim_stats.get("timeouts", 0) * 100.0 / max(1, sim_stats.get("matches", 0))))
    print()
    print("B. 最终段位表（按 段位 → 最终 LP 排序）")
    print("  %-4s %-12s %-4s %-10s %-6s %-8s %-6s %-6s %-8s %-7s %-4s" % (
        "段位", "AI", "原段", "LP(初→终)", "LP终", "MMR", "场", "胜/平/负", "胜率", "峰值", "升降"))
    for i in order:
        st = states[i]
        w = st["seats"]
        wr = st["wins"] * 100.0 / max(1, w)
        chg = ranked.tier_index(tiers[i]) - ranked.tier_index(st["init_tier"])
        mark = "↑%d" % chg if chg > 0 else ("↓%d" % (-chg) if chg < 0 else "→")
        print("  %-4s %-12s %-4s %-10s %-6d %-8.0f %-6d %-8s %-6.1f%% %-8s %-4s" % (
            tiers[i], i, st["init_tier"], _fmt_lp_delta(st), st["lp"], st["mmr"], w,
            "%d/%d/%d" % (st["wins"], st["draws"], st["losses"]), wr,
            "%d %s" % (st["peak_lp"], st["peak_tier"]), mark))
    print()
    print("C. 各档人数与名单（训练人机固定青铜）")
    counts = {t: 0 for t in ranked.TIERS}
    for i in order:
        counts[tiers[i]] += 1
    counts[TRAIN_TIER] += len(train_ids)
    for t in reversed(ranked.TIERS):
        members = [i for i in order if tiers[i] == t]
        extra = ""
        if t == TRAIN_TIER:
            members = members + list(train_ids)
        if members:
            extra = "：%s" % "、".join(members)
        print("  %-4s %2d 人%s" % (t, counts[t], extra))
    print()
    print("D. 显著变化（按 段位变化 → LP 变化 排序）")
    up = sorted(states.keys(), key=lambda i: (
        -(ranked.tier_index(tiers[i]) - ranked.tier_index(states[i]["init_tier"])),
        -(states[i]["lp"] - states[i]["init_lp"]), i))[:6]
    down = sorted(states.keys(), key=lambda i: (
        ranked.tier_index(tiers[i]) - ranked.tier_index(states[i]["init_tier"]),
        states[i]["lp"] - states[i]["init_lp"], i))[:6]
    print("  上升：")
    for i in up:
        st = states[i]
        print("    %-12s %s→%s  LP %d→%d  %d 场 %d 胜（%.1f%%）峰值 %d %s" % (
            i, st["init_tier"], tiers[i], st["init_lp"], st["lp"], st["seats"], st["wins"],
            st["wins"] * 100.0 / max(1, st["seats"]), st["peak_lp"], st["peak_tier"]))
    print("  下降：")
    for i in down:
        st = states[i]
        print("    %-12s %s→%s  LP %d→%d  %d 场 %d 胜（%.1f%%）峰值 %d %s" % (
            i, st["init_tier"], tiers[i], st["init_lp"], st["lp"], st["seats"], st["wins"],
            st["wins"] * 100.0 / max(1, st["seats"]), st["peak_lp"], st["peak_tier"]))
    print()
    mode = getattr(args, "tier_mode", "pyramid")
    if mode == "pyramid":
        print("E. 金字塔切档（按最终 LP 排序；王者 8% / 大师 8% / 钻石 13% / 铂金 17% / 黄金 19% / 白银 19% / 青铜其余；训练人机青铜）")
        print("  无需保底调整；切档结果（含 %d 训练人机）：%s" % (
            len(train_ids), " / ".join("%s %d" % (t, counts[t]) for t in reversed(ranked.TIERS))))
    else:
        print("E. 池子保底调整（王者 3~8、大师 3~8、钻石/铂金/黄金/白银 ≥4；训练人机固定青铜）")
        if fallback:
            for x in fallback:
                print("  %-12s %s→%s（LP %d，%s）" % (x["bot"], x["from"], x["to"], x["lp"], x["reason"]))
        else:
            print("  无（按 LP 自然分布已满足池子保底/上限）")
    print("=" * 96)


def build_ranks_payload(states, tiers, fallback, train_ids, sim_stats, games, args, old):
    """生成新的 ranks.json 内容（保留 tiers / 当前全部 bot / 旧字段顺序）。"""
    old_bots = old.get("bots") if isinstance(old.get("bots"), dict) else {}
    metas = engine.list_bots(BOTS)
    bots_out = {}
    for m in metas:
        bid = m["id"]
        if bid in tiers:
            bots_out[bid] = tiers[bid]
        elif bid in old_bots:
            bots_out[bid] = old_bots[bid]
        elif m.get("train"):
            bots_out[bid] = TRAIN_TIER
        else:
            bots_out[bid] = "青铜"
    # 保留 ranks.json 里已有、但 bots/ 暂时扫描不到的条目（不丢人）
    for bid, t in old_bots.items():
        if bid not in bots_out:
            bots_out[bid] = t

    counts = {t: 0 for t in ranked.TIERS}
    for t in bots_out.values():
        if t in counts:
            counts[t] += 1
    pyramid = " / ".join("%s %d" % (t, counts[t]) for t in reversed(ranked.TIERS))
    when = time.strftime("%Y-%m-%d %H:%M")
    tier_mode = getattr(args, "tier_mode", "pyramid")
    size_rule = getattr(args, "size_rule", None) or _current_size_rule()
    tier_rule = ("按最终 LP 排序 + 原金字塔比例切档（王者 8% / 大师 8% / 钻石 13% / 铂金 17% / 黄金 19% / 白银 19% / 青铜其余；"
                 "常规 AI 按比例切档；训练人机固定青铜）") \
        if tier_mode == "pyramid" else \
        ("最终段位=tier_of(最终 LP) + 池子保底/上限（王者 3~8、大师 3~8、钻石/铂金/黄金/白银 各≥4；训练人机固定青铜）")
    meta = {
        "method": "5v5 排位模拟（ranked.py 规则；v15 按段位地图）",
        "generated": when,
        "games_per_ai": games,
        "regular_ais": len(states),
        "seats": sim_stats["seats"],
        "matches": sim_stats["matches"],
        "seed": int(args.seed),
        "elapsed_sec": round(sim_stats["elapsed"], 1),
        "time_limit": TIME_LIMIT,
        "mode": {"tactical": True, "size": size_rule, "steel": ranked.RANKED_STEEL,
                 "armor": dict(ARMOR), "teams": [TEAM_SIZE, TEAM_SIZE]},
        "size_stats": sim_stats.get("by_size") or {},
        # 旧明细（--rescore）没有 timeouts/by_size 字段时保留 None/空，不伪造 0
        "timeouts": sim_stats.get("timeouts"),
        "start": {"lp": "TIER_FLOOR[原段位]+20", "mmr": "lp+%d" % int(args.start_gap),
                  "streaks": 0, "placement": False},
        "start_gap": float(args.start_gap),
        "rules": "ranked.py：LP=20±0.08*(mmr-lp) clamp[10,32]；MMR 胜+20(4连胜+30) "
                 "负-20(4连败-30/10连败再-20)；连胜/连败跨档匹配；平局 LP 不变断连胜",
        "tier_mode": tier_mode,
        "tier_rule": tier_rule,
        "fallback": fallback,
        "scheduler": {"workers": getattr(args, "eff_workers", args.workers),
                      "batch": getattr(args, "eff_batch", args.batch)},
        "tier_counts": counts,
        "note": "正式 AI 段位以本脚本（5v5 排位模拟 LP 排序 + 金字塔切档）为准；rate_bots.py 是 1v1 循环赛 + 同一套金字塔切档的旧/备用评级；--tier-mode lp 为按 LP 阈值直定档的试验口径（非默认）。",
    }
    if tier_mode == "pyramid":
        note = (
            "段位按 v15 排位模拟重评：%d 个常规 AI 从原段位起步（LP=底分+20、MMR=LP，--start-gap 0 无新手加成），按 ranked.py 现有 5v5 排位规则"
            "（LP=20±0.08*(MMR-LP)、4 连胜 MMR+30、4 连败 -30、10 连败 -50、连胜/连败跨档匹配）互相打满每人 %d 场"
            "（共 %d seat / %d 局，5v5 战术重炮·迷雾·高地·自动选车、按段位地图，90s）；再按 **最终 LP 排序 + 原金字塔比例切档**"
            "（王者 8%% / 大师 8%% / 钻石 13%% / 铂金 17%% / 黄金 19%% / 白银 19%% / 青铜其余；训练人机固定青铜）；"
            "训练人机固定青铜、不参与。最终分布：%s（合计 %d）。"
            "运行 python rate_bots_ranked.py --apply 可重新评级；改完刷新页面即可生效（排位匹配池/段位内战也读这里）。"
            "注：rate_bots.py 是 10 种子 1v1 循环赛 + 同一套金字塔切档的旧/备用评级，跑它 --apply 会覆盖本结果；"
            "--tier-mode lp（按 LP 阈值直定档，曾得 7 王者/1 大师 等非金字塔分布）仅作对照，非默认。"
            % (len(states), games, sim_stats["seats"], sim_stats["matches"], pyramid, len(bots_out))
        )
    else:
        note = (
            "段位按 v15 排位模拟重评（试验口径 --tier-mode lp）：%d 个常规 AI 从原段位起步（LP=底分+20、MMR=LP，--start-gap 0），按 ranked.py 现有 5v5 排位规则"
            "互相打满每人 %d 场（共 %d seat / %d 局）；按最终 LP 阈值直接定档 + 池子保底/上限（王者 3~8、大师 3~8、钻石/铂金/黄金/白银 各≥4）；"
            "训练人机固定青铜、不参与。最终分布：%s（合计 %d）。"
            "注：此口径会产生非金字塔分布（如 7 王者/1 大师），正式段位请用默认 --tier-mode pyramid（最终 LP 排序 + 原金字塔切档）。"
            % (len(states), games, sim_stats["seats"], sim_stats["matches"], pyramid, len(bots_out))
        )
    note += _map_note(size_rule)
    out = {
        "_note": note,
        "_meta": meta,
        "tiers": old.get("tiers") or engine.rank_config().get("tiers", []),
        "bots": bots_out,
    }
    return out, counts


def write_ranks(payload):
    tmp = RANKS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, RANKS_PATH)


# ==========================================================================
# 入口
# ==========================================================================
def rescore(args):
    """不重跑对局，只从 --json-out 明细重新做池子保底/定段并（可选）写 ranks.json。

    用于调整池子规则（MIN_TIER/MAX_TIER）后快速重算，不必重跑对局。
    兼容旧明细：旧 `mode.size` 为字符串（如 "medium"）时保留为固定图并如实写入 note/mode；
    新明细（v15，mode.size 为 tier_map dict）原样保留，不重跑、不改地图。
    """
    with open(args.rescore, encoding="utf-8") as f:
        blob = json.load(f)
    states = blob.get("states") or {}
    sim_stats = blob.get("sim") or {}
    meta0 = blob.get("meta") or {}
    metas = engine.list_bots(BOTS)
    regular = [m for m in metas if m.get("ok") and not m.get("train")]
    train = [m for m in metas if m.get("ok") and m.get("train")]
    reg_ids = {m["id"] for m in regular}
    states = {k: v for k, v in states.items() if k in reg_ids}
    missing = reg_ids - set(states)
    if missing:
        print("明细里缺少常规 AI：%s（请用完整 --json-out）" % "、".join(sorted(missing)))
        return 1
    for v in states.values():
        v.setdefault("init_tier", "青铜")
        v.setdefault("init_lp", v.get("lp", 0))
        v.setdefault("mmr", v.get("lp", 0))
        v.setdefault("wins", 0)
        v.setdefault("losses", 0)
        v.setdefault("draws", 0)
        v.setdefault("seats", 0)
        v.setdefault("peak_lp", v.get("lp", 0))
        v.setdefault("peak_tier", "青铜")
        v.setdefault("promotions", 0)
        v.setdefault("demotions", 0)
    games = int(meta0.get("games_per_ai") or args.games)
    old = {}
    try:
        with open(RANKS_PATH, encoding="utf-8") as f:
            old = json.load(f)
    except Exception:
        old = {}

    class _A:
        pass

    a = _A()
    sched = meta0.get("scheduler") or {}
    a.seed = int(meta0.get("seed", args.seed))
    sg = meta0.get("start_gap")
    if sg is None:
        try:
            sg = float(str(meta0.get("start", {}).get("mmr", "lp+0")).split("+")[-1])
        except Exception:
            sg = 0.0
    a.start_gap = float(sg)
    a.workers = int(sched.get("workers", args.workers))
    a.batch = int(sched.get("batch", args.batch))
    a.eff_workers = a.workers
    a.eff_batch = a.batch
    a.tier_mode = args.tier_mode
    # 地图规则：新明细（dict）原样保留；旧明细（字符串/缺失）标为固定图，避免把旧对局误标成 v15 段位地图
    old_mode = meta0.get("mode") if isinstance(meta0.get("mode"), dict) else {}
    _old_size = old_mode.get("size")
    if isinstance(_old_size, dict):
        a.size_rule = _old_size
    elif isinstance(_old_size, str) and _old_size:
        a.size_rule = {"rule": "fixed", "size": _old_size, "fallback": _old_size}
    else:
        _fb = getattr(ranked, "RANKED_SIZE", "medium")
        a.size_rule = {"rule": "fixed", "size": _fb, "fallback": _fb}

    print("=" * 96)
    print("重算定段（不重跑对局）：%s" % args.rescore)
    print("  常规 AI %d · 每人 %d 场 · 明细 seed=%s · 起始 gap=%s · 对局 %s 局" % (
        len(states), games, meta0.get("seed"), sg, sim_stats.get("matches")))
    print("  地图：%s" % _size_rule_desc(a.size_rule))
    print("=" * 96)
    tiers, fallback = assign_tiers(states, [m["id"] for m in train], old.get("bots") or {}, mode=args.tier_mode)
    print_report(states, tiers, fallback, [m["id"] for m in train], sim_stats, games, a)
    payload, counts = build_ranks_payload(states, tiers, fallback, [m["id"] for m in train],
                                          sim_stats, games, a, old)
    payload["_meta"]["rescore_from"] = os.path.basename(args.rescore)
    if not args.apply:
        print("（未写入 ranks.json；确认后加 --apply）")
        return 0
    write_ranks(payload)
    print("已写入 ranks.json：%d 个 bot（%s）" % (
        len(payload["bots"]), " / ".join("%s %d" % (t, counts[t]) for t in reversed(ranked.TIERS))))
    return 0


def main():
    ap = argparse.ArgumentParser(description="5v5 排位模拟评定 AI 段位（300 场/人）并更新 ranks.json")
    ap.add_argument("--games", type=int, default=300, help="每个常规 AI 模拟场次（默认 300；常规 AI 数×场次须为 10 的倍数，如当前 49 人用 10 的倍数）")
    ap.add_argument("--workers", type=int, default=0, help="并行进程数；0=自动（min(20, CPU核数-1)）")
    ap.add_argument("--batch", type=int, default=40, help="每批调度/结算的局数（默认 40；批内用批首 LP 匹配）")
    ap.add_argument("--seed", type=int, default=20261227, help="调度/对局种子（默认 20261227）")
    ap.add_argument("--start-gap", type=float, default=0.0,
                    help="起始隐藏分领先量 mmr=lp+gap（默认 0：LP=MMR、无系统性上移；125=复刻玩家定位赛结束的新手加成，pass1 口径）")
    ap.add_argument("--serial", action="store_true", help="单进程（调试）")
    ap.add_argument("--apply", action="store_true", help="写入 ranks.json（默认只预览）")
    ap.add_argument("--selfcheck", action="store_true", help="只校验结算公式，不跑对局")
    ap.add_argument("--tier-mode", choices=["pyramid", "lp"], default="pyramid",
                    help="定段方式：pyramid（默认/正式）= 最终 LP 排序 + 原金字塔比例切档；lp = LP 阈值直定档 + 池子保底（试验/对照）")
    ap.add_argument("--rescore", default="", help="不重跑对局：从 --json-out 明细重新定段（配合 --tier-mode/--apply 写盘）")
    ap.add_argument("--json-out", default="", help="可选：把完整模拟结果另存 JSON（调试/归档）")
    args = ap.parse_args()

    if args.selfcheck:
        return 0 if selfcheck() else 1
    if args.rescore:
        return rescore(args)

    metas = engine.list_bots(BOTS)
    regular = [m for m in metas if m.get("ok") and not m.get("train")]
    train = [m for m in metas if m.get("ok") and m.get("train")]
    n = len(regular)
    if n < 2:
        print("常规 AI 太少（%d 个），无法评级" % n)
        return 1
    games = int(args.games)
    if games < 1:
        print("--games 必须 ≥ 1")
        return 1
    total_seats = n * games
    if total_seats % SEATS_PER_MATCH != 0:
        print("常规 AI %d 个 × %d 场 = %d seat，不是 %d 的倍数，无法全部按 5v5 打满；"
              "请把 --games 取为 10 的倍数（当前 %d 个常规 AI；若为偶数则 5 的倍数亦可，如 20/60/300）。" % (
                  n, games, total_seats, SEATS_PER_MATCH, n))
        return 1
    workers = 1 if args.serial else (args.workers if args.workers > 0 else min(20, max(1, (os.cpu_count() or 1) - 1)))
    batch = max(1, min(int(args.batch), total_seats // SEATS_PER_MATCH))
    if workers > total_seats // SEATS_PER_MATCH:
        workers = max(1, total_seats // SEATS_PER_MATCH)

    old = {}
    try:
        with open(RANKS_PATH, encoding="utf-8") as f:
            old = json.load(f)
    except Exception:
        old = {}
    old_ranks = old.get("bots") if isinstance(old.get("bots"), dict) else {}

    states = {}
    for m in regular:
        bid = m["id"]
        init_tier = m.get("rank") if m.get("rank") in ranked.TIERS else "青铜"
        states[bid] = make_state(bid, init_tier, args.start_gap)
    args.eff_workers = workers
    args.eff_batch = batch

    print("=" * 96)
    print("AI 段位评级（排位模拟）：%d 个常规 AI（+%d 训练固定青铜）· 每人 %d 场 = %d seat / %d 局 5v5" % (
        n, len(train), games, total_seats, total_seats // SEATS_PER_MATCH))
    print("并行 %d 进程 · 每批 %d 局 · 种子 %d · 5v5 战术重炮·%s steel=%d 90s 自动选车 · 起始 LP=底分+20 / MMR=LP+%d" % (
        workers, batch, args.seed, _size_rule_desc(_current_size_rule()), ranked.RANKED_STEEL, int(args.start_gap)))
    print("（整轮模拟期间不写 ranks.json；armor_ai 行为档位 = 现有段位；跑完再一次性定段/写盘）")
    print("=" * 96)
    t0 = time.time()
    sim_stats = simulate(states, games, workers, batch, args.seed, progress=True)
    # 最终段位
    tiers, fallback = assign_tiers(states, [m["id"] for m in train], old_ranks, mode=args.tier_mode)
    print_report(states, tiers, fallback, [m["id"] for m in train], sim_stats, games, args)
    payload, counts = build_ranks_payload(states, tiers, fallback, [m["id"] for m in train],
                                          sim_stats, games, args, old)
    print()
    print("总耗时 %.1fs（含模拟 %.1fs）· 最终分布：%s" % (
        time.time() - t0, sim_stats["elapsed"],
        " / ".join("%s %d" % (t, counts[t]) for t in reversed(ranked.TIERS))))

    if args.json_out:
        blob = {
            "meta": payload["_meta"],
            "states": {k: {kk: vv for kk, vv in v.items() if kk != "history"} for k, v in states.items()},
            "history": {k: v["history"] for k, v in states.items()},
            "tiers": tiers,
            "fallback": fallback,
            "sim": sim_stats,
        }
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(blob, f, ensure_ascii=False, indent=2)
        print("已写出模拟明细：%s" % args.json_out)

    if not args.apply:
        print("（未写入 ranks.json；确认后加 --apply）")
        return 0

    write_ranks(payload)
    print("已写入 ranks.json：%d 个 bot（%s）· 方法=%s" % (
        len(payload["bots"]),
        " / ".join("%s %d" % (t, counts[t]) for t in reversed(ranked.TIERS)),
        payload["_meta"]["method"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
