# -*- coding: utf-8 -*-
"""5v5 排位（Rank）：段位 / LP / 隐藏分 / 定位赛 / 匹配池

设计要点（尽量不用 Elo）：
- 显性分 LP：青铜 0-99 / 白银 100-199 / 黄金 200-299 / 铂金 300-399 / 钻石 400-499 / 大师 500-599 / 王者 600-699 / 巅峰 700+（玩家）；巅峰 AI 由选拔赛产生，最多三位
- 隐藏分 MMR：新定级时 = LP + 125（"系统觉得你可能更强"）；LP 每局变化 = 20 ± 0.08*(隐藏分-显性分)
  → 刚定级：赢 +30 / 输 -10；隐藏分被拉回来后收敛到 ±20 平衡。
- 输 4 把起加速扣隐藏分，10 连败再重扣（"不属于这个水平"）；连胜 4 把起隐藏分加成（"超过这个段位"）。
- 匹配池按金字塔分布：青铜 6 人（含玩家）/ 白银 4 → … → 大师及以上采用限额混排，连胜/连败不越过高段保护。
- 连胜 ≥4 场：匹配高一档；连胜 ≥10 场：匹配高两档；10 连败：匹配低一档。
- 定位赛 5 场：对手档次随胜场递增（青铜→白银→黄金→铂金），最高定到铂金。
"""
import random
import time

import players

TIERS = ["青铜", "白银", "黄金", "铂金", "钻石", "大师", "王者", "巅峰"]
TIER_FLOOR = {"青铜": 0, "白银": 100, "黄金": 200, "铂金": 300, "钻石": 400, "大师": 500, "王者": 600, "巅峰": 700}
TIER_COLOR = {"青铜": "#c98a5a", "白银": "#b6c2d4", "黄金": "#ffb84d", "铂金": "#4dd0e1",
              "钻石": "#4db8ff", "大师": "#c792ea", "王者": "#ffd166", "巅峰": "#ff7198"}
TIER_W = 100
PLACEMENT_GAMES = 5
MAX_PLACEMENT_TIER = "铂金"
BASE = 20.0            # 平衡点：赢 +20 / 输 -20
K = 0.08               # 隐藏分与显性分每差 1 分，LP 变化 ±0.08
GAP0 = 125.0           # 新定级隐藏分领先量 → 首局 +30 / -10
GAP_MIN, GAP_MAX = -200.0, 200.0

RANKED_SIZE = "medium"
RANKED_STEEL = 50
RANKED_TACTICAL = True      # 与浏览器默认的「战术 · 重炮」一致
RANKED_TIME_LIMIT = 90.0
RANKED_TEAM_SIZE = 5

# v15：5v5 地图按段位放大（用户定档）：青铜/白银小图 → 王者/巅峰超大图。
# 目的：给前后排纵深、侧翼/回防/保排/孤胆留出空间，避免 5v5 在 960×640 里一接触就塌成一团。
SIZE_BY_TIER = {
    "青铜": "small", "白银": "small",
    "黄金": "medium", "铂金": "medium",
    "钻石": "large", "大师": "large",
    "王者": "huge", "巅峰": "huge",
}
SIZE_GROUPS = [
    {"tiers": ["青铜", "白银"], "label": "青铜/白银", "size": "small", "size_label": "小 24×16"},
    {"tiers": ["黄金", "铂金"], "label": "黄金/铂金", "size": "medium", "size_label": "中 30×20"},
    {"tiers": ["钻石", "大师"], "label": "钻石/大师", "size": "large", "size_label": "大 40×26"},
    {"tiers": ["王者", "巅峰"], "label": "王者/巅峰", "size": "huge", "size_label": "超大 48×30"},
]
TIER_SIZE_NOTE = ("5v5 排位/段位内战/5v5 联合作战按段位自动选图：青铜·白银 小 24×16；黄金·铂金 中 30×20；"
                  "钻石·大师 大 40×26；王者·巅峰 超大 48×30（世界赛为全段位混抽、巅峰选拔为 3v3，沿用各自地图）。")


def size_for_tier(tier):
    """段位 → 5v5 地图尺寸；未知/空档回退 RANKED_SIZE（中 30×20）。"""
    return SIZE_BY_TIER.get(str(tier or ""), RANKED_SIZE)


def tier_maps_meta():
    """给 /api/config 与前端用的段位地图表。"""
    return {"groups": [dict(g) for g in SIZE_GROUPS], "size_by_tier": dict(SIZE_BY_TIER),
            "default": RANKED_SIZE, "note": TIER_SIZE_NOTE}

# 匹配池：按「匹配段位」的 10 人构成（含玩家 1 人）；越往上，外来段位越少
LOBBY_COMP = {
    "青铜": {"青铜": 6, "白银": 4},
    "白银": {"白银": 6, "青铜": 2, "黄金": 2},
    "黄金": {"黄金": 6, "白银": 2, "铂金": 2},
    "铂金": {"铂金": 7, "黄金": 2, "钻石": 1},
    "钻石": {"钻石": 8, "铂金": 1, "大师": 1},
    "大师": {"大师": 9, "钻石": 1},
    "王者": {"王者": 10},
    "巅峰": {"巅峰": 10},
}

# 每局只抽一次。大师局保留一个钻石席位，混排时替换一名大师。
MIX = {
    "大师": {"guest": "王者", "chance": 0.10},
    "王者": {"guest": "巅峰", "chance": 0.20},
    "巅峰": {"guest": "王者", "chance": 0.10},
}


def composition(tier, rng):
    counts = dict(LOBBY_COMP[tier])
    rule = MIX.get(tier)
    if rule and rng.random() < rule["chance"]:
        counts[tier] -= 1
        counts[rule["guest"]] = 1
    return counts


# ---------------- 基础工具 ----------------
def tier_index(t):
    return TIERS.index(t) if t in TIERS else 0


def tier_of(lp):
    lp = max(0, int(lp))
    for t in reversed(TIERS):
        if lp >= TIER_FLOOR[t]:
            return t
    return "青铜"


def tier_span(tier):
    i = tier_index(tier)
    lo = TIER_FLOOR[TIERS[i]]
    hi = TIER_FLOOR[TIERS[i + 1]] if i + 1 < len(TIERS) else None
    return lo, hi


def new_state(seed=None):
    return {
        "lp": 0, "mmr": GAP0, "tier": "青铜",
        "placement_left": PLACEMENT_GAMES, "placement_results": [],
        "placement_locked": False,
        "games": 0, "wins": 0, "losses": 0, "draws": 0,
        "win_streak": 0, "loss_streak": 0,
        "best_win_streak": 0, "best_loss_streak": 0,
        "peak_lp": 0, "peak_tier": "青铜",
        "lobby_seed": int(seed) if seed else random.randint(1, 999999),
        "history": [], "last": None, "created": int(time.time()),
    }


def ensure_state(name):
    name = players.sanitize_name(name)
    if not name:
        raise ValueError("玩家名不能为空")
    players.login(name)
    st = players.get_ranked(name)
    if not st:
        st = new_state()
        players.set_ranked(name, st)
    base = new_state(seed=1)
    for k, v in base.items():
        if k not in st:
            st[k] = v
    return st


def reset_ranked(name):
    name = players.sanitize_name(name)
    if not name:
        raise ValueError("玩家名不能为空")
    players.login(name)
    st = new_state()
    players.set_ranked(name, st)
    return st


# ---------------- 隐藏分 / 下一局预览 ----------------
def hidden_info(st):
    if st.get("placement_left", 0) > 0:
        return {"gap": None, "band": "placement",
                "hint": "定位赛进行中 · 5 场后按表现定级（最高铂金）"}
    gap = st["mmr"] - st["lp"]
    if gap >= 90:
        band, hint = "far_above", "隐藏分远高于当前段位 — 赢一把加得多、输一把扣得少"
    elif gap >= 35:
        band, hint = "above", "隐藏分高于当前段位 — 赢得比输得多"
    elif gap > -18:
        band, hint = "even", "隐藏分与当前段位持平 — 输赢基本对半（±20 左右）"
    elif gap > -90:
        band, hint = "below", "隐藏分低于当前段位 — 输得比赢得多"
    else:
        band, hint = "far_below", "隐藏分明显低于当前段位 — 连败惩罚中，需要先赢回来"
    return {"gap": round(gap, 1), "band": band, "hint": hint}


def next_preview(st):
    """下一场（若现在开打）的 LP 变化预览；定位赛返回 None。"""
    if st.get("placement_left", 0) > 0:
        return None
    gap = st["mmr"] - st["lp"]
    win = int(max(10, min(32, round(BASE + K * gap))))
    loss = -int(max(10, min(32, round(BASE - K * gap))))
    return {"win": win, "loss": loss}


def _placement_tier(results):
    """定位赛 5 场 → 初始段位（最高铂金，按胜场 + 场均表现）。"""
    wins = sum(1 for r in results if r.get("win"))
    n = max(1, len(results))
    avg_k = sum(r.get("kills", 0) for r in results) / n
    avg_d = sum(r.get("damage", 0.0) for r in results) / n
    if wins >= 5:
        tier = "铂金"
    elif wins == 4:
        tier = "铂金" if (avg_k >= 1.5 and avg_d >= 150) else "黄金"
    elif wins == 3:
        tier = "黄金" if (avg_k >= 1.0 or avg_d >= 120) else "白银"
    elif wins == 2:
        tier = "黄金" if (avg_k >= 1.5 or avg_d >= 150) else "白银"
    else:
        tier = "白银" if (wins == 1 and (avg_k >= 1.5 or avg_d >= 150)) else "青铜"
    if tier_index(tier) > tier_index(MAX_PLACEMENT_TIER):
        tier = MAX_PLACEMENT_TIER
    return {"tier": tier, "wins": wins, "avg_kills": round(avg_k, 2),
            "avg_damage": round(avg_d, 1)}


# ---------------- 匹配 ----------------
def match_info(st, name=""):
    """下一场的匹配信息（不含具体 AI 名单）：匹配段位 / 玩家实际段位 / 偏移 / 构成。"""
    if st.get("placement_left", 0) > 0:
        wins = sum(1 for r in st.get("placement_results", []) if r.get("win"))
        prov = min(tier_index(MAX_PLACEMENT_TIER), wins)      # 0→青铜 1→白银 2→黄金 3+→铂金
        mt = TIERS[prov]
        return {"placement": True, "tier": mt, "player_tier": "定位中",
                "offset": 0, "streak_tag": "",
                "game": PLACEMENT_GAMES - st["placement_left"] + 1,
                "total": PLACEMENT_GAMES, "comp": LOBBY_COMP[mt]}
    pt = tier_of(st["lp"])
    wi, li = st.get("win_streak", 0), st.get("loss_streak", 0)
    off, tag = 0, ""
    if wi >= 10:
        off, tag = 2, "10 连胜 → 跨两档匹配"
    elif wi >= 4:
        off, tag = 1, "4 连胜 → 跨一档匹配"
    elif li >= 10:
        off, tag = -1, "10 连败 → 降一档匹配"
    # 高段局的跨段名额由 MIX 单独控制，避免连胜越过席位上限。
    mt = pt if pt in MIX else TIERS[max(0, min(tier_index("大师"), tier_index(pt) + off))]
    off = tier_index(mt) - tier_index(pt)
    if not off:
        tag = ""
    elif off == 1:
        tag = "连胜 → 跨一档匹配"
    return {"placement": False, "tier": mt, "player_tier": pt, "offset": off,
            "streak_tag": tag, "game": None, "total": None, "comp": LOBBY_COMP[mt]}


def _bots_by_tier(bots):
    by_tier = {}
    for b in bots or []:
        if not b.get("ok", True):
            continue
        t = b.get("rank", "")
        if t in TIERS:
            by_tier.setdefault(t, []).append(b)
    return by_tier


def build_lobby(bots, st, name, seed=None):
    """按匹配构成抽 9 个 AI + 玩家，分队成 5v5（A 队 = 玩家 + 4 AI，B 队 = 5 AI）。"""
    info = match_info(st, name)
    if seed is None:
        seed = int(st.get("lobby_seed") or random.randint(1, 999999))
    rng = random.Random("%s:%s" % (players.sanitize_name(name), seed))
    by_tier = _bots_by_tier(bots)
    counts = composition(info["tier"], rng)
    rule = MIX.get(info["tier"])
    if rule and counts.get(rule["guest"]) and not by_tier.get(rule["guest"]):
        counts = dict(LOBBY_COMP[info["tier"]])
    info["comp"] = dict(counts)
    pt = info["player_tier"]
    if counts.get(pt, 0) > 0:
        counts[pt] -= 1
    else:
        # 玩家占「人数最多」的那一档（并列取较高档）
        best = max(counts.items(), key=lambda kv: (kv[1], TIER_FLOOR[kv[0]]))[0]
        counts[best] -= 1
    ai = []
    for t in TIERS:
        n = counts.get(t, 0)
        if n <= 0:
            continue
        pool = by_tier.get(t)
        if not pool:
            # 兜底：就近找有人的档
            ti = tier_index(t)
            pool = []
            for d in range(1, len(TIERS)):
                for cand in (ti - d, ti + d):
                    if 0 <= cand <= tier_index("大师") and by_tier.get(TIERS[cand]):
                        pool = by_tier[TIERS[cand]]
                        break
                if pool:
                    break
        if not pool:
            continue
        order = list(pool)
        rng.shuffle(order)
        for i in range(n):
            b = order[i % len(order)]
            ai.append({"bot": b["id"], "name": b["name"], "tier": t,
                       "color": b.get("color", "#999999")})
    # 分队：按段位从高到低，尽量让两边段位总和接近；A 队 4 个 AI，B 队 5 个 AI
    ai.sort(key=lambda x: -tier_index(x["tier"]))
    a_seats, b_seats = [], []
    # 特邀席位随机落在任一队，避免玩家始终获得更高段队友。
    if rule and any(s["tier"] == rule["guest"] for s in ai):
        idx = next(i for i, s in enumerate(ai) if s["tier"] == rule["guest"])
        rng.choice((a_seats, b_seats)).append(ai.pop(idx))
    for s in ai:
        if len(a_seats) >= 4:
            b_seats.append(s)
        elif len(b_seats) >= 5:
            a_seats.append(s)
        elif sum(tier_index(x["tier"]) for x in a_seats) <= sum(tier_index(x["tier"]) for x in b_seats):
            a_seats.append(s)
        else:
            b_seats.append(s)
    a = [{"bot": "player", "name": players.sanitize_name(name), "tier": pt, "player": True}] + a_seats
    b = b_seats
    if len(a) != 5 or len(b) != 5:
        raise ValueError("排位算法池不足，无法配齐两队")
    return {
        "seed": seed,
        "placement": info["placement"],
        "tier": info["tier"],
        "player_tier": pt,
        "offset": info["offset"],
        "streak_tag": info.get("streak_tag", ""),
        "game": info.get("game"),
        "total": info.get("total"),
        "comp": info["comp"],
        "a": a,
        "b": b,
        "size": size_for_tier(info["tier"]),
        "steel": RANKED_STEEL,
        "tactical": RANKED_TACTICAL,
        "time_limit": RANKED_TIME_LIMIT,
    }


# ---------------- 结果结算 ----------------
def apply_result(name, lobby, perf):
    """结算一场排位（perf: {win, draw, kills, deaths, damage, time}）。"""
    name = players.sanitize_name(name)
    if not name:
        return None
    st = players.get_ranked(name) or new_state()
    draw = bool(perf.get("draw"))
    win = bool(perf.get("win")) and not draw
    kills = int(perf.get("kills", 0))
    damage = round(float(perf.get("damage", 0.0)), 1)
    now = int(time.time())
    lobby = lobby or {}

    if st.get("placement_left", 0) > 0:
        done = PLACEMENT_GAMES - st["placement_left"] + 1
        rec = {"t": now, "win": win, "draw": draw, "kills": kills, "damage": damage,
               "tier": lobby.get("tier", "青铜"), "time": round(float(perf.get("time", 0.0)), 1)}
        st["placement_results"] = list(st.get("placement_results") or []) + [rec]
        st["placement_left"] = max(0, st["placement_left"] - 1)
        st["games"] += 1
        if draw:
            st["draws"] += 1
        elif win:
            st["wins"] += 1
        else:
            st["losses"] += 1
        out = {"placement": True, "game": done, "total": PLACEMENT_GAMES,
               "win": win, "draw": draw, "kills": kills, "damage": damage,
               "match_tier": lobby.get("tier"), "delta": 0}
        if st["placement_left"] <= 0:
            res = _placement_tier(st["placement_results"])
            tier = res["tier"]
            lp = TIER_FLOOR[tier] + 20
            st["tier"] = tier
            st["lp"] = lp
            st["mmr"] = lp + GAP0
            st["placement_locked"] = True
            st["peak_tier"] = tier
            st["peak_lp"] = lp
            st["win_streak"] = 0
            st["loss_streak"] = 0
            st["lobby_seed"] = random.randint(1, 999999)
            rec2 = {"t": now, "placement": True, "placement_done": True,
                    "win": win, "draw": draw, "tier": tier,
                    "match_tier": lobby.get("tier"), "delta": 0,
                    "lp_before": 0, "lp_after": lp, "tier_before": "定位中",
                    "tier_after": tier, "promoted": False, "demoted": False,
                    "kills": kills, "damage": damage, "streak": 0}
            out.update({"done": True, "placement_result": dict(res, lp=lp),
                        "after": {"tier": tier, "lp": lp},
                        "before": {"tier": "定位中", "lp": 0},
                        "next": next_preview(st), "hidden": hidden_info(st)})
        else:
            rec2 = {"t": now, "placement": True, "win": win, "draw": draw,
                    "tier": lobby.get("tier"), "match_tier": lobby.get("tier"),
                    "delta": 0, "tier_after": "定位中", "kills": kills,
                    "damage": damage, "streak": 0}
            out.update({"after": {"tier": "定位中", "lp": 0},
                        "placement_left": st["placement_left"],
                        "next": None, "hidden": hidden_info(st)})
        st["last"] = rec2
        st["history"] = (list(st.get("history") or []) + [rec2])[-40:]
        players.set_ranked(name, st)
        out["state"] = public_state(st)
        return out

    # ---- 正常排位 ----
    pt = tier_of(st["lp"])
    lp_before = st["lp"]
    gap = st["mmr"] - st["lp"]
    if draw:
        delta = 0
        st["win_streak"] = 0
        st["loss_streak"] = 0
    elif win:
        delta = int(max(10, min(32, round(BASE + K * gap))))
        st["lp"] = lp_before + delta
        st["win_streak"] = st.get("win_streak", 0) + 1
        st["loss_streak"] = 0
        st["best_win_streak"] = max(st.get("best_win_streak", 0), st["win_streak"])
        st["mmr"] += 20 + (10 if st["win_streak"] >= 4 else 0)
    else:
        loss = int(max(10, min(32, round(BASE - K * gap))))
        st["lp"] = max(0, lp_before - loss)
        delta = st["lp"] - lp_before
        st["loss_streak"] = st.get("loss_streak", 0) + 1
        st["win_streak"] = 0
        st["best_loss_streak"] = max(st.get("best_loss_streak", 0), st["loss_streak"])
        st["mmr"] -= 20 + (10 if st["loss_streak"] >= 4 else 0) + (20 if st["loss_streak"] >= 10 else 0)
    # 隐藏分与显性分差距限幅
    if st["mmr"] - st["lp"] > GAP_MAX:
        st["mmr"] = st["lp"] + GAP_MAX
    elif st["mmr"] - st["lp"] < GAP_MIN:
        st["mmr"] = st["lp"] + GAP_MIN

    tier_after = tier_of(st["lp"])
    promoted = tier_index(tier_after) > tier_index(pt)
    demoted = tier_index(tier_after) < tier_index(pt)
    if st["lp"] > st.get("peak_lp", 0):
        st["peak_lp"] = st["lp"]
        st["peak_tier"] = tier_after
    st["games"] += 1
    if draw:
        st["draws"] += 1
    elif win:
        st["wins"] += 1
    else:
        st["losses"] += 1
    st["lobby_seed"] = random.randint(1, 999999)
    streak = st["win_streak"] if win else (-st["loss_streak"] if not draw else 0)
    rec = {"t": now, "placement": False, "win": win, "draw": draw,
           "tier": tier_after, "match_tier": lobby.get("tier", tier_after),
           "delta": delta, "lp_before": lp_before, "lp_after": st["lp"],
           "tier_before": pt, "tier_after": tier_after,
           "promoted": promoted, "demoted": demoted,
           "kills": kills, "damage": damage, "streak": streak}
    st["last"] = rec
    st["history"] = (list(st.get("history") or []) + [rec])[-40:]
    players.set_ranked(name, st)
    return {
        "placement": False, "win": win, "draw": draw,
        "delta": delta, "before": {"tier": pt, "lp": lp_before},
        "after": {"tier": tier_after, "lp": st["lp"]},
        "promoted": promoted, "demoted": demoted,
        "win_streak": st["win_streak"], "loss_streak": st["loss_streak"],
        "streak": streak, "kills": kills, "damage": damage,
        "match_tier": lobby.get("tier", tier_after),
        "next": next_preview(st), "hidden": hidden_info(st),
        "state": public_state(st),
    }


# ---------------- 对外数据 ----------------
def public_state(st):
    placed = st.get("placement_left", 0) <= 0
    tier = tier_of(st["lp"]) if placed else "定位中"
    if tier in TIER_FLOOR:
        lo, hi = tier_span(tier)
        prog = 100.0 if hi is None else round(max(0.0, min(100.0, (st["lp"] - lo) / float(hi - lo) * 100.0)), 1)
    else:
        lo, hi, prog = 0, 100, 0.0
    return {
        "tier": tier,
        "lp": st.get("lp", 0),
        "tier_floor": lo,
        "tier_next": hi,
        "progress": prog,
        "placement_left": st.get("placement_left", 0),
        "placement_total": PLACEMENT_GAMES,
        "placement_results": list(st.get("placement_results") or []),
        "games": st.get("games", 0),
        "wins": st.get("wins", 0),
        "losses": st.get("losses", 0),
        "draws": st.get("draws", 0),
        "win_streak": st.get("win_streak", 0),
        "loss_streak": st.get("loss_streak", 0),
        "best_win_streak": st.get("best_win_streak", 0),
        "best_loss_streak": st.get("best_loss_streak", 0),
        "peak_tier": tier_of(st.get("peak_lp", 0)),
        "peak_lp": st.get("peak_lp", 0),
        "next": next_preview(st),
        "hidden": hidden_info(st),
        "history": list(reversed((st.get("history") or [])[-10:])),
        "last": st.get("last"),
        "lobby_seed": st.get("lobby_seed"),
    }


def ladder(bots):
    counts = {t: 0 for t in TIERS}
    for b in bots or []:
        if b.get("ok", True) and b.get("rank") in counts:
            counts[b["rank"]] += 1
    out = []
    for i, t in enumerate(TIERS):
        out.append({"tier": t, "floor": TIER_FLOOR[t],
                    "next": TIER_FLOOR[TIERS[i + 1]] if i + 1 < len(TIERS) else None,
                    "color": TIER_COLOR[t], "pool": counts[t],
                    "comp": LOBBY_COMP[t], "mix": MIX.get(t)})
    return out


def rules(bots=None):
    pool = {t["tier"]: t["pool"] for t in ladder(bots)} if bots is not None else {}
    return {
        "tiers": TIERS, "tier_width": TIER_W, "floors": dict(TIER_FLOOR),
        "base": BASE, "k": K, "gap0": GAP0,
        "placement_games": PLACEMENT_GAMES, "max_placement_tier": MAX_PLACEMENT_TIER,
        "win_streak_1": 4, "win_streak_2": 10, "loss_streak_down": 10,
        "loss_penalty_from": 4, "loss_penalty_deep": 10,
        "team_size": RANKED_TEAM_SIZE, "size": RANKED_SIZE, "steel": RANKED_STEEL,
        "tactical": RANKED_TACTICAL, "time_limit": RANKED_TIME_LIMIT,
        "size_by_tier": dict(SIZE_BY_TIER), "size_groups": [dict(g) for g in SIZE_GROUPS],
        "tier_size_note": TIER_SIZE_NOTE,
        "pool": pool,
    }


def get_ranked(name, bots):
    name = players.sanitize_name(name)
    if not name:
        return None
    st = ensure_state(name)
    return {
        "name": name,
        "ranked": public_state(st),
        "lobby": build_lobby(bots, st, name),
        "ladder": ladder(bots),
        "rules": rules(bots),
        "tier_order": TIERS,
    }
