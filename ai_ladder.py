# -*- coding: utf-8 -*-
"""AI 实时段位内战 / 定位赛积分系统（动态 LP/MMR + 5 场定级 + MVP/SVP 奖惩，持久化到 ai_ranks.json 并联动 ranks.json）。"""
import json
import os
import threading
import time

import ranked

_BASE = os.path.dirname(os.path.abspath(__file__))
_AI_PATH = os.path.join(_BASE, "ai_ranks.json")
_RANKS_PATH = os.path.join(_BASE, "ranks.json")
_LOCK = threading.Lock()

PLACEMENT_GAMES = 5
PLACEMENT_INIT_LP = 200.0     # 默认黄金起步
PLACEMENT_INIT_MMR = 325.0    # 初始隐藏分 +125 → 赢 +30 / 输 -10
MVP_BONUS = 3                 # 胜方 MVP 额外多加 3 分
SVP_MITIGATION = 3            # 败方 SVP 少扣 3 分


def _load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _new_entry(rank_tier):
    if rank_tier and rank_tier in ranked.TIER_FLOOR:
        lp = float(ranked.TIER_FLOOR[rank_tier] + 50)
        return {
            "lp": lp, "mmr": lp, "tier": rank_tier,
            "placement_left": 0, "games": 0, "wins": 0, "losses": 0, "draws": 0,
            "win_streak": 0, "loss_streak": 0, "mvp_count": 0, "svp_count": 0,
        }
    return {
        "lp": PLACEMENT_INIT_LP, "mmr": PLACEMENT_INIT_MMR, "tier": "黄金",
        "placement_left": PLACEMENT_GAMES, "games": 0, "wins": 0, "losses": 0, "draws": 0,
        "win_streak": 0, "loss_streak": 0, "mvp_count": 0, "svp_count": 0,
    }


def _ensure_store(bot_ids=None):
    store = _load_json(_AI_PATH)
    if not isinstance(store, dict):
        store = {}
    ranks_cfg = _load_json(_RANKS_PATH)
    rank_map = ranks_cfg.get("bots") or {}
    changed = False
    ids = set(rank_map.keys()) | set(bot_ids or [])
    for bid in ids:
        if not bid or bid == "player" or bid.startswith("_"):
            continue
        if bid not in store or not isinstance(store[bid], dict):
            store[bid] = _new_entry(rank_map.get(bid))
            changed = True
    if changed:
        _save_json(_AI_PATH, store)
    return store, ranks_cfg


def placement_target_tier(st):
    """定位赛动态对局段位：第 1~2 把黄金；第 3~4 把视前两把升铂金/降白银；第 5 把前四把极强冲钻石。"""
    left = int(st.get("placement_left", 0))
    if left <= 0:
        return st.get("tier") or ranked.tier_of(st.get("lp", PLACEMENT_INIT_LP))
    played = max(0, PLACEMENT_GAMES - left)
    lp = float(st.get("lp", PLACEMENT_INIT_LP))
    wins = int(st.get("wins", 0))
    losses = int(st.get("losses", 0))
    ws = int(st.get("win_streak", 0))
    if played < 2:
        return "黄金"
    if played < 4:
        if wins >= 2 or (wins > losses and lp >= 240):
            return "铂金"
        if losses >= 2 or lp < 185:
            return "白银"
        return "黄金"
    # 第 5 把（已打 4 把）
    if (wins >= 3 and lp >= 290) or ws >= 3:
        return "钻石"
    if wins >= 3 or lp >= 240:
        return "铂金"
    if lp >= 185:
        return "黄金"
    if lp >= 130:
        return "白银"
    return "青铜"


def enrich_bots(bots):
    """为 /api/bots 列表附带每个 AI 的实时 LP / MMR / 定级剩余场次与定位赛目标段位。"""
    ids = [b["id"] for b in bots if isinstance(b, dict) and b.get("id")]
    with _LOCK:
        store, _ = _ensure_store(ids)
    for b in bots:
        bid = b.get("id")
        st = store.get(bid)
        if not st:
            continue
        b["lp"] = int(round(st.get("lp", 0)))
        b["mmr"] = int(round(st.get("mmr", 0)))
        b["placement_left"] = int(st.get("placement_left", 0))
        b["placement_tier"] = placement_target_tier(st)
        b["tw_games"] = int(st.get("games", 0))
        b["tw_wins"] = int(st.get("wins", 0))
        b["tw_losses"] = int(st.get("losses", 0))
        b["provisional_tier"] = st.get("tier", "黄金")
    return bots


def _perf_score(st):
    return (float(st.get("kills", 0)) * 100.0
            + float(st.get("damage", 0.0))
            + float(st.get("repair", 0.0)) * 0.5
            + float(st.get("hits", 0)) * 2.0)


def settle_match(match_res, tier_war=None):
    """结算一场内战/定位赛：动态 LP/MMR + MVP(+3) / SVP(减扣3) + 5 场定级并同步 ranks.json。"""
    tanks = match_res.get("tanks") or []
    stats = match_res.get("stats") or []
    result = match_res.get("result") or {}
    winner = result.get("winner")  # 0, 1, or None
    if not tanks or not stats:
        return None
    stat_by_idx = {s["idx"]: s for s in stats if isinstance(s, dict) and "idx" in s}

    # 选出胜方 MVP 与败方 SVP
    mvp_idx = svp_idx = None
    if winner in (0, 1):
        win_units = [t for t in tanks if t.get("team") == winner and not t.get("is_player") and t.get("id")]
        lose_units = [t for t in tanks if t.get("team") == (1 - winner) and not t.get("is_player") and t.get("id")]
        if win_units:
            mvp_idx = max(win_units, key=lambda t: _perf_score(stat_by_idx.get(t["idx"], {})))["idx"]
        if lose_units:
            svp_idx = max(lose_units, key=lambda t: _perf_score(stat_by_idx.get(t["idx"], {})))["idx"]

    ids = [t.get("id") for t in tanks if t.get("id") and not t.get("is_player")]
    rows = []
    with _LOCK:
        store, ranks_cfg = _ensure_store(ids)
        rank_map = ranks_cfg.setdefault("bots", {})
        ranks_dirty = False
        seen_ids = set()

        for t in tanks:
            bid = t.get("id")
            if not bid or t.get("is_player") or bid in seen_ids:
                continue
            seen_ids.add(bid)
            st = store.setdefault(bid, _new_entry(rank_map.get(bid)))
            team = t.get("team")
            old_lp = float(st.get("lp", PLACEMENT_INIT_LP))
            old_mmr = float(st.get("mmr", old_lp))
            old_tier = st.get("tier") or ranked.tier_of(old_lp)
            old_place = int(st.get("placement_left", 0))

            gap = max(-200.0, min(200.0, old_mmr - old_lp))
            badge = ""
            if winner is None:
                delta = 0
                st["draws"] = int(st.get("draws", 0)) + 1
            elif team == winner:
                base = int(max(10, min(32, round(ranked.BASE + ranked.K * gap))))
                if t.get("idx") == mvp_idx:
                    base += MVP_BONUS
                    badge = "MVP"
                    st["mvp_count"] = int(st.get("mvp_count", 0)) + 1
                delta = base
                st["wins"] = int(st.get("wins", 0)) + 1
                st["win_streak"] = int(st.get("win_streak", 0)) + 1
                st["loss_streak"] = 0
                mmr_gain = 16.0 + (10.0 if st["win_streak"] >= 3 else 0.0) + (14.0 if st["win_streak"] >= 6 else 0.0)
                if badge == "MVP":
                    mmr_gain += 4.0
                st["mmr"] = round(max(0.0, old_mmr + mmr_gain), 1)
            else:
                loss = int(max(10, min(32, round(ranked.BASE - ranked.K * gap))))
                if t.get("idx") == svp_idx:
                    loss = max(7, loss - SVP_MITIGATION)
                    badge = "SVP"
                    st["svp_count"] = int(st.get("svp_count", 0)) + 1
                delta = -loss
                st["losses"] = int(st.get("losses", 0)) + 1
                st["loss_streak"] = int(st.get("loss_streak", 0)) + 1
                st["win_streak"] = 0
                mmr_drop = 24.0 + (14.0 if st["loss_streak"] >= 3 else 0.0) + (20.0 if st["loss_streak"] >= 5 else 0.0)
                if badge == "SVP":
                    mmr_drop = max(12.0, mmr_drop - 5.0)
                st["mmr"] = round(max(0.0, old_mmr - mmr_drop), 1)

            new_lp = max(0.0, old_lp + delta)
            st["lp"] = round(new_lp, 1)
            st["games"] = int(st.get("games", 0)) + 1
            if old_place > 0:
                st["placement_left"] = old_place - 1
            new_tier = ranked.tier_of(new_lp)
            # 定位赛期间最高暂定到钻石（或按实际 LP），满 5 场正式写入 ranks.json
            st["tier"] = new_tier
            just_placed = (old_place > 0 and st["placement_left"] == 0)
            if st["placement_left"] == 0:
                if rank_map.get(bid) != new_tier:
                    rank_map[bid] = new_tier
                    ranks_dirty = True

            rows.append({
                "idx": t.get("idx"), "id": bid, "name": t.get("name", bid), "team": team,
                "old_lp": int(round(old_lp)), "new_lp": int(round(new_lp)), "delta": int(delta),
                "old_tier": old_tier, "new_tier": new_tier,
                "placement_left": int(st["placement_left"]),
                "placement_done": just_placed,
                "badge": badge,
            })

        _save_json(_AI_PATH, store)
        if ranks_dirty:
            ranks_cfg.setdefault("_meta", {})["updated_by"] = "ai_ladder"
            ranks_cfg["_meta"]["updated_at"] = int(time.time())
            _save_json(_RANKS_PATH, ranks_cfg)

    return {
        "tier_war": str(tier_war or ""),
        "mvp_idx": mvp_idx,
        "svp_idx": svp_idx,
        "mvp_bonus": MVP_BONUS,
        "svp_mitigation": SVP_MITIGATION,
        "rows": rows,
    }
