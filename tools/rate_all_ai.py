# -*- coding: utf-8 -*-
"""v18 全量 AI 段位评测：64 个 AI（61 常规 + 3 训练）-> 8 段位。

在 v15 的 5v5 排位模拟规则（ranked.py；按段位地图；战术重炮/迷雾/高地/自动选车；90s；
--start-gap 0）基础上，对 bots/ 全部 64 个 AI 做一轮全量重评，并写出：
  - ranks.json      64 个 id->段位（tiers 保留；_note/_meta 记录本轮口径）
  - ai_ranks.json   仅 64 个 bot id 键（常规用模拟终值；训练固定青铜 lp 30/50/70、games 0）
  - ai_rating.json  完整报告（排名 1..64、分布、旧->新变化表、阶段统计）
默认只模拟并打印，不保留任何线上文件改动；加 --apply 才写上述三个文件。

定段规则（本轮）：
  * 保留现有 3 个巅峰（GPT-救援、GPT-破阵、GPT-统筹；3v3 选拔赛前三，本轮不重选）。
  * 其余 58 个常规 AI 按最终 LP 降序 -> 胜场降序 -> id 排序，依次：
      王者 4 / 大师 5 / 钻石 8 / 铂金 10 / 黄金 11 / 白银 11 / 青铜 9
  * 3 个训练人机固定青铜（不参与模拟）。
    合计：巅峰 3 / 王者 4 / 大师 5 / 钻石 8 / 铂金 10 / 黄金 11 / 白银 11 / 青铜 12 = 64。
起点：
  * 非 V3：用起点 ranks.json（默认当前 ranks.json）的段位；LP=底分+20、MMR=LP（--start-gap 0）。
  * 12 个 V3：按 role 设临时起点（0-3 白银 / 4-7 黄金 / 8-11 钻石；含原未定级的
    V3-铁三角/齐射炮/镜面师），仅用于本轮模拟与行为档位对齐，不写回起点段位。
  * 训练人机不参与模拟。

【重要】armor_ai 的行为档位来自 armor_tactics.tier_level(bot_id) -> engine.rank_config()
读取磁盘 ranks.json（未知按 0.5 中性）。因此本脚本在模拟开始前会先把「V3 角色临时起点 +
其余 bot 起点段位」写入 ranks.json（临时状态，_meta.temporary=true），使匹配段位与行为档位
一致；模拟结束后：
  * --apply：用最终 64 人段位覆盖 ranks.json（并写 ai_ranks.json / ai_rating.json）；
  * 预览（不加 --apply）：按字节还原评测前的 ranks.json（不保留任何线上改动）；
  * 任何异常：finally 回滚 ranks.json / ai_ranks.json / ai_rating.json 到运行前快照。
评测前快照另存 _v18_work/rating/ranks.pre_eval.<时间戳>.json（每次运行单独留档，不覆盖历次运行）；
仓库自带的本轮评测前快照在 tools/ranks_pre_v18.json（--start-ranks 传它可逐位复现 v18）。

用法（在仓库根或任意目录均可；Windows 用 python -B）：
    # 预览（不改线上文件；模拟期间临时写 ranks.json，结束后还原）
    python -B tools/rate_all_ai.py --games 80 --seed 20261229 --workers 20 --batch 40
    # 正式写盘
    python -B tools/rate_all_ai.py --games 80 --seed 20261229 --workers 20 --batch 40 ^
        --start-ranks tools/ranks_pre_v18.json --apply ^
        --log audit/v18_rating.log ^
        --detail-out audit/v18_rating_detail.json
    # 校验已写出的 ranks/ai_ranks/ai_rating（不模拟、不写盘）
    python -B tools/rate_all_ai.py --check-only

可复现性：模拟只由 seed、起点快照、场次、batch 与代码决定（对局按 focal 匹配档位确定地图；
每个 bot 的结算顺序由对局 seed 决定）；与 workers 无关（已实测 workers=4/10 同 batch 逐项一致），
但 batch 会影响匹配时序（批内用批首 LP 匹配；已实测 batch 10 与 20 结果不同），复跑须用相同
--batch（默认 40）。--apply 之后 ranks.json 已是新段位，因此正式命令显式用 --start-ranks 固定
评测前快照（与评测时 ranks.json 逐字节相同），可原样复跑。

说明：tools/rate_bots_ranked.py 以 __file__ 所在目录为 HERE 拼 BOTS/RANKS 路径，放进 tools/
后 BOTS/RANKS 会指向 tools/bots、tools/ranks.json；本脚本 import 后把这两个模块级路径改回
仓库根（不改其规则语义；simulate/apply_seat/build_lobby 原样复用）。ProcessPoolExecutor 在
Windows 用 spawn，子进程会 import 本脚本为 __mp_main__，模块顶层的路径修正同样生效。
"""
import argparse
import copy
import json
import os
import subprocess
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
ROOT = os.path.dirname(REPO)
for _p in (REPO, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import engine
import ranked
import rate_bots_ranked as rb

BOTS_DIR = os.path.join(REPO, "bots")
RANKS_PATH = os.path.join(REPO, "ranks.json")
AI_RANKS_PATH = os.path.join(REPO, "ai_ranks.json")
REPORT_PATH = os.path.join(REPO, "ai_rating.json")
WORK_RATING_DIR = os.path.join(ROOT, "_v18_work", "rating")
DEFAULT_OLD_RANKS = os.path.join(REPO, "tools", "ranks_pre_v18.json")
if not os.path.isfile(DEFAULT_OLD_RANKS):
    DEFAULT_OLD_RANKS = os.path.join(ROOT, "_v18_work", "backup", "ranks.json")


def pre_eval_ranks_path(started_at):
    """本次运行独有的评测前 ranks.json 快照路径（不覆盖历次运行；本轮快照见 tools/ranks_pre_v18.json）。"""
    stamp = str(started_at).replace("-", "").replace(":", "").replace(" ", "-")
    return os.path.join(WORK_RATING_DIR, "ranks.pre_eval.%s.json" % stamp)


def _patch_rb_paths():
    """rate_bots_ranked 在 tools/ 下时 HERE=tools，BOTS/RANKS 会指错；改回仓库根（规则不变）。"""
    rb.BOTS = BOTS_DIR
    rb.RANKS_PATH = RANKS_PATH


# 模块顶层执行：spawn 子进程 import 本脚本为 __mp_main__ 时也要完成路径修正，worker 才能加载 bots/。
_patch_rb_paths()

TEAM_SIZE = ranked.RANKED_TEAM_SIZE
SEATS_PER_MATCH = TEAM_SIZE * 2
TRAIN_TIER = "青铜"
TRAIN_LP = {"训练_简单": 30, "训练_中等": 50, "训练_困难": 70}
TRAIN_ORDER = ["训练_简单", "训练_中等", "训练_困难"]
ALLOCATION = [("王者", 4), ("大师", 5), ("钻石", 8), ("铂金", 10),
              ("黄金", 11), ("白银", 11), ("青铜", 9)]
PEAK_WINNERS = ["GPT-救援", "GPT-破阵", "GPT-统筹"]
# 巅峰席内展示顺序 = 3v3 选拔赛名次（peak_cup：破阵 29 胜 / 统筹 26 胜 / 救援 25 胜）
PEAK_CUP_ORDER = ["GPT-破阵", "GPT-统筹", "GPT-救援"]
RANKING_RULE = (
    "排名 1..64 按段位序（巅峰->王者->大师->钻石->铂金->黄金->白银->青铜）；"
    "巅峰席内按 3v3 选拔赛名次（GPT-破阵 > GPT-统筹 > GPT-救援，不按本轮 LP 重排）；"
    "其余段位内按最终 LP 降序->胜场降序->id；"
    "训练人机固定列青铜末位（简单/中等/困难；lp=30/50/70、games=0）")
TOP12_RULE = "Top 12 = 巅峰 3 + 王者 4 + 大师 5（ranking 前 12 名；巅峰席内按 3v3 选拔赛名次）"
V3_PREFIX = "V3-"
ROLE_TIER = {0: "白银", 1: "白银", 2: "白银", 3: "白银",
             4: "黄金", 5: "黄金", 6: "黄金", 7: "黄金",
             8: "钻石", 9: "钻石", 10: "钻石", 11: "钻石"}
EXPECTED_DIST = {"巅峰": 3, "王者": 4, "大师": 5, "钻石": 8, "铂金": 10,
                 "黄金": 11, "白银": 11, "青铜": 12}
EXPECTED_REGULAR_DIST = {"巅峰": 3, "王者": 4, "大师": 5, "钻石": 8, "铂金": 10,
                         "黄金": 11, "白银": 11, "青铜": 9}
EXPECTED_CATEGORIES = {"GPT 初代": 12, "GPT 二代": 12, "V3 三代": 12,
                       "经典算法": 24, "残响": 1, "训练人机": 3}
REQUIRED_META = ["method", "generated", "games_per_ai", "regular_ais", "seats", "matches",
                 "seed", "elapsed_sec", "start", "tier_rule", "allocation", "peak_winners",
                 "v3_seeding", "script", "fallback"]
REQUIRED_REPORT = ["generated", "method", "games_per_ai", "seed", "matches", "elapsed_sec",
                   "distribution", "peak_winners", "ranking", "changes"]
REQUIRED_RANKING = ["rank", "id", "name", "tier", "lp", "mmr", "wins", "losses",
                    "draws", "games", "win_rate", "source_file", "lines"]
AI_RANK_FIELDS = ["lp", "mmr", "tier", "placement_left", "games", "wins", "losses",
                  "draws", "win_streak", "loss_streak", "mvp_count", "svp_count"]


# ==========================================================================
# 小工具
# ==========================================================================
class Tee(object):
    """把 stdout/stderr 同时写到控制台和 UTF-8 日志文件。"""

    def __init__(self, *streams):
        self._streams = streams

    def write(self, text):
        for s in self._streams:
            try:
                s.write(text)
            except Exception:
                pass
        return len(text)

    def flush(self):
        for s in self._streams:
            try:
                s.flush()
            except Exception:
                pass

    def isatty(self):
        return False


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_bytes(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except Exception:
        return None


def write_bytes(path, data):
    folder = os.path.dirname(os.path.abspath(path))
    if folder and not os.path.isdir(folder):
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def write_json(path, data):
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    write_bytes(path, text.encode("utf-8"))


def count_lines(path):
    try:
        with open(path, encoding="utf-8") as f:
            return sum(1 for _ in f)
    except Exception:
        return 0


def category_of(meta):
    """与 task-2 的 6 类口径一致：GPT 初代 12 / GPT 二代 12 / V3 三代 12 / 经典 24 / 残响 1 / 训练 3。"""
    bid = meta["id"]
    tag = meta.get("tag") or ""
    if meta.get("train"):
        return "训练人机"
    if bid.startswith(V3_PREFIX):
        return "V3 三代"
    if tag.startswith("二代"):
        return "GPT 二代"
    if bid.startswith("GPT-"):
        return "GPT 初代"
    if bid == "残响":
        return "残响"
    return "经典算法"


def display_width(text):
    return sum(2 if ord(ch) >= 0x2E80 else 1 for ch in str(text))


def _pad(text, width):
    s = str(text)
    return s + " " * max(0, width - display_width(s))


def print_table(headers, rows):
    widths = [display_width(h) for h in headers]
    for row in rows:
        for i, c in enumerate(row):
            widths[i] = max(widths[i], display_width(c))
    print("  ".join(_pad(h, widths[i]) for i, h in enumerate(headers)).rstrip())
    print("  ".join("-" * widths[i] for i in range(len(headers))).rstrip())
    for row in rows:
        print("  ".join(_pad(c, widths[i]) for i, c in enumerate(row)).rstrip())


def regular_ids(states):
    return list(states.keys())


# ==========================================================================
# 起点 / 临时段位 / 状态
# ==========================================================================
def prepare_regulars(metas, start_bots, start_gap):
    """按起点规则构造 61 个常规 AI 的模拟状态；返回 regular/train/states/start_info/role_map。"""
    regular, train = [], []
    states, start_info, role_map = {}, {}, {}
    for m in metas:
        bid = m["id"]
        if m.get("train"):
            train.append(m)
            continue
        full = rb._get_meta(bid)
        role = getattr(full.get("cls"), "role", None)
        if bid.startswith(V3_PREFIX):
            if not isinstance(role, int) or role not in ROLE_TIER:
                raise RuntimeError("V3 bot %s 的 role 无法识别：%r" % (bid, role))
            init_tier = ROLE_TIER[role]
            source = "v3_role:%d" % role
            role_map[bid] = role
        else:
            if bid not in start_bots:
                raise RuntimeError("非 V3 bot %s 不在起点 ranks.json 中，无法确定起点段位" % bid)
            init_tier = start_bots[bid]
            if init_tier not in ranked.TIERS:
                raise RuntimeError("bot %s 起点段位非法：%r" % (bid, init_tier))
            source = "start_ranks"
            role = None
        st = rb.make_state(bid, init_tier, start_gap)
        states[bid] = st
        start_info[bid] = {
            "start_tier": init_tier, "start_lp": int(st["init_lp"]), "mmr": int(st["mmr"]),
            "role": role, "source": source, "old_tier": start_bots.get(bid, "未定级"),
        }
        regular.append(m)
    return regular, train, states, start_info, role_map


def build_temp_tiers(metas, start_bots, role_map):
    """临时起点段位（64 个）：V3 用 role 临时段位；其余沿用起点 ranks.json；训练青铜。"""
    temp = {}
    for m in metas:
        bid = m["id"]
        if bid in role_map:
            temp[bid] = ROLE_TIER[role_map[bid]]
        elif m.get("train"):
            temp[bid] = TRAIN_TIER
        elif bid in start_bots and start_bots[bid] in ranked.TIERS:
            temp[bid] = start_bots[bid]
        else:
            raise RuntimeError("无法为 %s 确定临时起点段位" % bid)
    return temp


def build_temp_ranks(start_obj, temp_tiers, role_map):
    """模拟期间写入 ranks.json 的临时内容：让 armor_ai 行为档位与匹配/临时起点段位对齐。"""
    order = list((start_obj.get("bots") or {}).keys())
    for bid in temp_tiers:
        if bid not in order:
            order.append(bid)
    temp_bots = {bid: temp_tiers[bid] for bid in order if bid in temp_tiers}
    v3_map = {}
    for bid in sorted(role_map):
        role = role_map[bid]
        tier = temp_tiers[bid]
        v3_map[bid] = {"role": role, "tier": tier,
                       "lp": ranked.TIER_FLOOR[tier] + 20}
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    return {
        "_note": (
            "【临时状态 · v18 全量评测进行中】%s 由 tools/rate_all_ai.py 写入：12 个 V3 按 role 设临时起点"
            "（0-3 白银 / 4-7 黄金 / 8-11 钻石），其余 bot 沿用起点段位，使 armor_ai 行为档位与匹配段位一致；"
            "模拟结束后将自动还原（预览）或覆盖为最终 64 人段位（--apply）。请勿据此发布。"
            % now),
        "_meta": {
            "temporary": True,
            "purpose": "v18 评测临时起点：armor_ai 行为档位（armor_tactics.tier_level -> engine.rank_config -> ranks.json）与模拟匹配段位对齐",
            "generated": now,
            "script": "tools/rate_all_ai.py",
            "v3_role_rule": "role 0-3 白银 / 4-7 黄金 / 8-11 钻石",
            "v3_role_tiers": v3_map,
            "restore": "评测结束自动还原（预览）或用最终 64 人段位覆盖（--apply）",
            "backup": DEFAULT_OLD_RANKS,
        },
        "tiers": start_obj.get("tiers") or engine.rank_config().get("tiers", []),
        "bots": temp_bots,
    }


def probe_behavior_alignment(role_map, temp_tiers):
    """独立子进程验证：armor_ai 行为档位（armor_tactics.tier_level 读盘 ranks.json）= 临时起点。

    与 worker 进程走同一条路径（新进程 -> import armor_tactics -> engine.rank_config 读盘），
    若临时写入未生效/被缓存，这里会立刻失败，避免"匹配按临时段位、行为按中性 0.5"的失真。
    """
    import armor_tactics
    ids = sorted(role_map)
    code = (
        "import sys, json\n"
        "sys.path.insert(0, %r)\n"
        "import armor_tactics\n"
        "ids = %r\n"
        "print(json.dumps({b: armor_tactics.tier_level(b) for b in ids}, ensure_ascii=False))\n"
    ) % (REPO, ids)
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run([sys.executable, "-B", "-c", code], cwd=REPO, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, encoding="utf-8", errors="replace", timeout=180)
    if proc.returncode != 0:
        raise RuntimeError("行为档位探针失败（子进程 exit %s）：%s" % (
            proc.returncode, (proc.stderr or "").strip()[-500:]))
    lines = [ln for ln in (proc.stdout or "").strip().splitlines() if ln.strip()]
    if not lines:
        raise RuntimeError("行为档位探针无输出：%s" % (proc.stderr or "").strip()[-500:])
    got = json.loads(lines[-1])
    want = {b: armor_tactics.TIER_LEVEL.get(temp_tiers[b], 0.5) for b in ids}
    bad = {}
    for b in ids:
        try:
            if abs(float(got.get(b, -1.0)) - float(want[b])) > 1e-9:
                bad[b] = {"got": got.get(b), "want": want[b]}
        except Exception:
            bad[b] = {"got": got.get(b), "want": want[b]}
    return (not bad), got, want, bad


# ==========================================================================
# 定段
# ==========================================================================
def change_of(old_tier, new_tier):
    """旧段位 -> 新段位方向；旧值不在 TIERS（如未定级）视为新定级。"""
    if old_tier not in ranked.TIERS:
        return "新定级", None
    delta = ranked.tier_index(new_tier) - ranked.tier_index(old_tier)
    if delta > 0:
        return "升", delta
    if delta < 0:
        return "降", delta
    return "不变", 0


def assign_tiers(states, peak_ids, train_ids):
    """保留巅峰；其余 58 常规按 最终 LP 降序->胜场降序->id 依次切名额；训练固定青铜。"""
    others = [b for b in states if b not in peak_ids]
    order = sorted(others, key=lambda b: (-states[b]["lp"], -int(states[b].get("wins", 0)), b))
    tier_of = {}
    for b in peak_ids:
        tier_of[b] = "巅峰"
    idx = 0
    for tier, n in ALLOCATION:
        for b in order[idx:idx + n]:
            tier_of[b] = tier
        idx += n
    if idx != len(order):
        raise RuntimeError("定段名额合计 %d 与待分配常规 AI %d 不一致" % (idx, len(order)))
    for b in train_ids:
        tier_of[b] = TRAIN_TIER
    return tier_of, order


def tier_counts(tier_of, ids=None):
    out = {t: 0 for t in reversed(ranked.TIERS)}
    for b, t in tier_of.items():
        if ids is not None and b not in ids:
            continue
        out[t] = out.get(t, 0) + 1
    return out


def validate_sim(states, sim_stats, games, expected_matches, regular_ids):
    """模拟结果硬校验：每人打满、胜平负合计、对局/seat 数、bot 异常。返回 issues 列表。"""
    issues = []
    for bid in regular_ids:
        st = states[bid]
        if int(st["seats"]) != games:
            issues.append("%s 场次 %s != %d" % (bid, st["seats"], games))
        if int(st["seats"]) == 0:
            issues.append("%s 0 场" % bid)
        wl = int(st["wins"]) + int(st["losses"]) + int(st["draws"])
        if wl != int(st["seats"]):
            issues.append("%s 胜平负合计 %d != 场次 %d" % (bid, wl, st["seats"]))
    if int(sim_stats.get("matches", 0)) != expected_matches:
        issues.append("对局数 %s != 预期 %d" % (sim_stats.get("matches"), expected_matches))
    expected_seats = len(regular_ids) * games
    if int(sim_stats.get("seats", 0)) != expected_seats:
        issues.append("seat 数 %s != 预期 %d" % (sim_stats.get("seats"), expected_seats))
    if int(sim_stats.get("errors", 0)) != 0:
        issues.append("bot 异常 %s 次：%s" % (sim_stats.get("errors"), sim_stats.get("errors_by_bot")))
    return issues


def build_ranking(metas_by_id, states, tier_of, start_info, old_bots, train_ids, games):
    """排名 1..64：段位序（巅峰->青铜）内排序；巅峰席内按 3v3 选拔赛名次；青铜训练列末位。"""
    tier_order = list(reversed(ranked.TIERS))
    regular_ids = list(states.keys())
    groups = {}
    for t in tier_order:
        if t == "巅峰":
            head = [b for b in PEAK_CUP_ORDER if tier_of.get(b) == "巅峰"]
            rest = sorted([b for b in regular_ids if tier_of.get(b) == "巅峰" and b not in head])
            groups[t] = head + rest
        else:
            ids = sorted([b for b in regular_ids if tier_of.get(b) == t],
                         key=lambda b: (-states[b]["lp"], -int(states[b]["wins"]), b))
            if t == "青铜":
                extra = [b for b in TRAIN_ORDER if b in train_ids]
                extra += sorted([b for b in train_ids if b not in extra])
                ids += extra
            groups[t] = ids
    ranking, rank = [], 0
    for t in tier_order:
        for bid in groups[t]:
            rank += 1
            meta = metas_by_id[bid]
            old_t = old_bots.get(bid, "未定级")
            entry = {
                "rank": rank,
                "id": bid,
                "name": meta.get("name") or bid,
                "category": category_of(meta),
                "tier": tier_of[bid],
                "source_file": "bots/%s.py" % bid,
                "lines": count_lines(os.path.join(BOTS_DIR, bid + ".py")),
            }
            if bid in train_ids:
                lp = TRAIN_LP.get(bid, 0)
                ch, _delta = change_of(old_t, tier_of[bid])
                entry.update({
                    "lp": int(lp), "mmr": int(lp),
                    "wins": 0, "losses": 0, "draws": 0, "games": 0, "win_rate": 0.0,
                    "start_tier": None, "start_lp": None,
                    "old_tier": old_t, "change": ch,
                    "note": "训练人机固定青铜，不参与模拟（lp=%d、games=0）" % lp,
                })
            else:
                st = states[bid]
                g = int(st["seats"])
                wins, losses, draws = int(st["wins"]), int(st["losses"]), int(st["draws"])
                ch, delta = change_of(old_t, tier_of[bid])
                entry.update({
                    "lp": int(st["lp"]), "mmr": int(st["mmr"]),
                    "wins": wins, "losses": losses, "draws": draws, "games": g,
                    "win_rate": round(wins * 100.0 / g, 1) if g else 0.0,
                    "start_tier": start_info[bid]["start_tier"],
                    "start_lp": start_info[bid]["start_lp"],
                    "old_tier": old_t, "change": ch,
                })
                if delta is not None:
                    entry["tier_delta"] = delta
            ranking.append(entry)
    return ranking, groups


def build_changes(ranking, old_source):
    table, summary = [], {"升": 0, "降": 0, "不变": 0, "新定级": 0}
    ups, downs, newly = [], [], []
    for e in ranking:
        ch = e["change"]
        summary[ch] = summary.get(ch, 0) + 1
        row = {"rank": e["rank"], "id": e["id"], "name": e["name"], "category": e["category"],
               "old_tier": e["old_tier"], "new_tier": e["tier"], "change": ch}
        if "tier_delta" in e:
            row["tier_delta"] = e["tier_delta"]
        table.append(row)
        if ch == "升":
            ups.append(row)
        elif ch == "降":
            downs.append(row)
        elif ch == "新定级":
            newly.append(row)
    ups.sort(key=lambda r: (-abs(r.get("tier_delta", 0)), r["rank"]))
    downs.sort(key=lambda r: (-abs(r.get("tier_delta", 0)), r["rank"]))
    return {
        "old_source": old_source,
        "rule": "旧值取自评测前 ranks.json 备份；未在旧文件中的 bot 记为「未定级」->「新定级」；段位差按 TIERS 序（青铜0..巅峰7）计算",
        "summary": summary,
        "ups": ups,
        "downs": downs,
        "newly_rated": newly,
        "table": table,
    }


# ==========================================================================
# 输出载荷
# ==========================================================================
def build_reproduce(args, games, seed, workers, batch, start_source, old_source, report_path):
    def _q(p):
        return '"%s"' % p if (" " in p or "\\" in p) else p

    base = ["python", "-B", "tools/rate_all_ai.py",
            "--games", str(games), "--seed", str(seed),
            "--workers", str(workers), "--batch", str(batch)]
    if start_source and os.path.abspath(start_source) != os.path.abspath(RANKS_PATH):
        base += ["--start-ranks", _q(start_source)]
    if old_source and os.path.abspath(old_source) != os.path.abspath(DEFAULT_OLD_RANKS):
        base += ["--old-ranks", _q(old_source)]
    preview = " ".join(base)
    apply_cmd = " ".join(base + ["--apply"])
    if args.log:
        apply_cmd += " --log " + _q(args.log)
    if args.detail_out:
        apply_cmd += " --detail-out " + _q(args.detail_out)
    return {
        "preview": preview,
        "apply": apply_cmd,
        "check": "python -B tools/rate_all_ai.py --check-only",
        "note": ("模拟只由 seed/起点快照/场次/batch/代码决定，与 workers 无关（实测 4/10 进程同 batch 逐项一致）；"
                 "batch 影响匹配时序（批内用批首 LP 匹配，实测 batch 10 与 20 结果不同），复跑须保留 --batch；"
                 "--apply 后 ranks.json 已是新段位，"
                 "复跑请保留本命令（--start-ranks 固定评测前快照，与评测时 ranks.json 逐字节相同）；"
                 "若省略 --start-ranks，则默认以当时的 ranks.json 为起点（新一轮评测）。"),
    }


def build_ranks_payload(start_obj, old_bots, tier_of, metas, counts, regular_counts,
                        peaks, train_ids, start_info, role_map, states, sim_stats,
                        games, seed, workers, batch, elapsed_sec, total_elapsed_sec,
                        when, start_source, old_source, start_equals_old, reproduces,
                        started_at, started_epoch, finished_at, finished_epoch):
    order = list((start_obj.get("bots") or {}).keys())
    for m in metas:
        if m["id"] not in order:
            order.append(m["id"])
    for bid in tier_of:
        if bid not in order:
            order.append(bid)
    bots_out = {bid: tier_of[bid] for bid in order if bid in tier_of}
    # 历史遗留：旧文件有、bots/ 扫不到的 id 不丢（当前无）
    for bid, t in (old_bots or {}).items():
        if bid not in bots_out:
            bots_out[bid] = t
    alloc = {t: n for t, n in ALLOCATION}
    v3_ids = sorted(role_map)
    v3_seeding = {
        "rule": "12 个 V3 按 role 设临时起点：role 0-3 白银 / 4-7 黄金 / 8-11 钻石（仅本轮模拟与行为档位对齐，不写回段位）",
        "role_tier_map": {str(k): v for k, v in ROLE_TIER.items()},
        "bots": {bid: {"role": role_map[bid], "start_tier": start_info[bid]["start_tier"],
                       "start_lp": start_info[bid]["start_lp"],
                       "old_tier": old_bots.get(bid, "未定级")} for bid in v3_ids},
        "previously_unranked": [bid for bid in v3_ids if bid not in old_bots],
        "final_tiers": {bid: tier_of[bid] for bid in v3_ids},
        "behavior_alignment": ("模拟开始前已把 V3 临时起点 + 其余 bot 起点段位写入 ranks.json"
                               "（armor_ai 行为档位随 ranks.json）；模拟结束写最终 64 人段位"),
    }
    peak_cup = {
        "format": "3v3", "games": 50, "retained": True,
        "note": "巅峰 = 王者组 3v3 选拔赛前三；沿用既有选拔结果，本轮不重选、不参与 58 人排序",
        "order": list(PEAK_CUP_ORDER),
        "table": [
            {"name": "GPT-破阵", "wins": 29, "losses": 20, "draws": 1},
            {"name": "GPT-统筹", "wins": 26, "losses": 23, "draws": 1},
            {"name": "GPT-救援", "wins": 25, "losses": 24, "draws": 1},
        ],
    }
    tier_rule = (
        "保留现有 3 个巅峰（GPT-救援、GPT-破阵、GPT-统筹；3v3 选拔赛前三，本轮不重选、不参与排序）；"
        "其余 58 个常规 AI 按最终 LP 降序->胜场降序->id 排序，依次：王者 4 / 大师 5 / 钻石 8 / 铂金 10 / "
        "黄金 11 / 白银 11 / 青铜 9；3 个训练人机固定青铜、不参与模拟。合计：巅峰 3 / 王者 4 / 大师 5 / "
        "钻石 8 / 铂金 10 / 黄金 11 / 白银 11 / 青铜 12 = 64。"
    )
    start_src_desc = ("当前 ranks.json" if os.path.abspath(start_source) == os.path.abspath(RANKS_PATH)
                      else start_source)
    note = (
        "v18 全量 AI 段位评测（开始 %s，完成 %s）：64 个 AI = 61 常规 + 3 训练。61 常规按现有 5v5 排位规则（ranked.py；"
        "按段位地图、90s、战术重炮·迷雾·高地·自动选车、--start-gap 0）每人打满 %d 场，共 %d seat / %d 局"
        "（seed %d，%d 进程，batch %d，模拟耗时 %.1fs，全流程 %.1fs）。"
        "起点：非 V3 用评测前 ranks.json 段位（快照：%s）；12 个 V3 按 role 设临时起点（0-3 白银 / 4-7 黄金 / "
        "8-11 钻石，含原未定级的 V3-铁三角、V3-齐射炮、V3-镜面师），模拟前已写入 ranks.json 使 armor_ai 行为档位"
        "与匹配段位对齐，模拟结束后以最终段位覆盖；3 训练不参赛。"
        "定段：%s"
        "最终分布：巅峰 3 / 王者 4 / 大师 5 / 钻石 8 / 铂金 10 / 黄金 11 / 白银 11 / 青铜 12（合计 64）。"
        "脚本 tools/rate_all_ai.py（--apply 才写盘）；完整排名、V3 明细与旧段位->新段位变化见 ai_rating.json。"
        % (started_at, finished_at, games, sim_stats["seats"], sim_stats["matches"], seed, workers, batch,
           elapsed_sec, total_elapsed_sec, start_src_desc, tier_rule)
    )
    meta = {
        "method": ("v18 全量 AI 段位评测：61 个常规 AI 按 ranked.py 现有 5v5 排位规则模拟（按段位地图、90s、"
                   "战术重炮/迷雾/高地/自动选车、--start-gap 0）+ 本轮名额定段；3 个训练人机固定青铜；"
                   "保留 3 个巅峰（3v3 选拔赛前三）不重选"),
        "generated": when,
        "generated_at": started_epoch,
        "started_at": started_at,
        "finished_at": finished_at,
        "finished_at_epoch": finished_epoch,
        "games_per_ai": games,
        "regular_ais": len(states),
        "training_ais": len(train_ids),
        "total_ais": len(tier_of),
        "seats": sim_stats["seats"],
        "matches": sim_stats["matches"],
        "seed": seed,
        "elapsed_sec": round(elapsed_sec, 1),
        "total_elapsed_sec": round(total_elapsed_sec, 1),
        "time_limit": rb.TIME_LIMIT,
        "mode": {
            "tactical": True,
            "size": rb._current_size_rule(),
            "steel": ranked.RANKED_STEEL,
            "armor": dict(rb.ARMOR),
            "teams": [TEAM_SIZE, TEAM_SIZE],
        },
        "size_stats": sim_stats.get("by_size") or {},
        "timeouts": sim_stats.get("timeouts"),
        "start": {
            "lp": "TIER_FLOOR[起点段位]+20",
            "mmr": "lp+%d" % int(round(0.0)),
            "streaks": 0,
            "placement": False,
            "start_gap": 0.0,
            "start_ranks_source": start_source,
            "old_ranks_source": old_source,
            "start_matches_old": bool(start_equals_old),
            "non_v3": "评测前 ranks.json 段位（快照）",
            "v3": "按 role 临时起点：0-3 白银 / 4-7 黄金 / 8-11 钻石（仅本轮模拟；不写回起点段位）",
            "training": "3 个训练人机不参与模拟、固定青铜",
            "behavior_alignment": ("模拟前临时写入 ranks.json（V3 role 临时段位 + 其余起点段位），"
                                   "使 armor_ai 行为档位与匹配段位一致；结束后写最终 64 人段位"),
            "peak_retained": list(PEAK_WINNERS),
        },
        "start_gap": 0.0,
        "rules": ("ranked.py：LP=20±0.08*(mmr-lp) clamp[10,32]；MMR 胜+20(4连胜+30) 负-20(4连败-30/10连败再-20)；"
                  "连胜/连败跨档匹配；平局 LP 不变断连胜；按 focal 匹配档位选段位地图（青铜/白银 small、"
                  "黄金/铂金 medium、钻石/大师 large、王者/巅峰 huge）"),
        "tier_rule": tier_rule,
        "ranking_rule": RANKING_RULE,
        "allocation": alloc,
        "allocation_note": "allocation 仅分配给除 3 巅峰外的 58 个常规 AI；3 训练另计青铜；合计 64",
        "peak_winners": list(PEAK_WINNERS),
        "peak_cup": peak_cup,
        "v3_seeding": v3_seeding,
        "script": "tools/rate_all_ai.py",
        "reproduce": reproduces,
        "fallback": [],
        "fallback_note": "本轮无池子保底/上限调整；除保留 3 巅峰外，其余全部按最终 LP 排序切名额",
        "tier_counts": counts,
        "regular_tier_counts": regular_counts,
        "old_ranks_source": old_source,
        "start_ranks_source": start_source,
        "errors": sim_stats.get("errors", 0),
        "errors_by_bot": sim_stats.get("errors_by_bot") or {},
        "fallback_lobbies": sim_stats.get("fallback_lobbies", 0),
        "draws": sim_stats.get("draws", 0),
        "winner_a": sim_stats.get("winner_a", 0),
        "winner_b": sim_stats.get("winner_b", 0),
        "scheduler": {"workers": workers, "batch": batch},
        "old_to_new": {},
        "notes": ("V3 12 个的旧段位来自少量 runtime 对局，本轮全部按 role 重置临时起点；"
                  "3 个原未定级 V3（V3-铁三角/V3-齐射炮/V3-镜面师）首次定级。"
                  "训练人机固定青铜：ai_ranks lp=30/50/70、games=0、placement_left=0（已定级）。"
                  "可复现性：结果与 workers 无关（实测 4/10 进程同 batch 逐项一致），但受 batch 影响"
                  "（批内用批首 LP 匹配；实测 batch 10 与 20 结果不同），复跑须保留 --batch 40。"),
    }
    payload = {
        "_note": note,
        "_meta": meta,
        "tiers": start_obj.get("tiers") or engine.rank_config().get("tiers", []),
        "bots": bots_out,
    }
    return payload


def build_ai_ranks_payload(ranking, states, tier_of, train_ids):
    out = {}
    for e in ranking:
        bid = e["id"]
        if bid in train_ids:
            lp = TRAIN_LP.get(bid, 0)
            out[bid] = {
                "lp": float(lp), "mmr": float(lp), "tier": TRAIN_TIER,
                "placement_left": 0, "games": 0, "wins": 0, "losses": 0, "draws": 0,
                "win_streak": 0, "loss_streak": 0, "mvp_count": 0, "svp_count": 0,
            }
        else:
            st = states[bid]
            out[bid] = {
                "lp": float(st["lp"]), "mmr": float(st["mmr"]), "tier": tier_of[bid],
                "placement_left": 0,
                "games": int(st["seats"]), "wins": int(st["wins"]),
                "losses": int(st["losses"]), "draws": int(st["draws"]),
                "win_streak": 0, "loss_streak": 0, "mvp_count": 0, "svp_count": 0,
            }
    return out


def build_report_payload(when, games, seed, workers, batch, sim_stats, elapsed_sec,
                         total_elapsed_sec, ranking, groups, counts, regular_counts,
                         changes, start_info, role_map, old_bots, start_source, old_source,
                         start_equals_old, tier_rule, alloc, reproduces, args, files_info,
                         started_at, started_epoch, finished_at, finished_epoch):
    v3_ids = sorted(role_map)
    v3_tiers = {}
    for bid in v3_ids:
        v3_tiers[bid] = {
            "role": role_map[bid], "start_tier": start_info[bid]["start_tier"],
            "start_lp": start_info[bid]["start_lp"], "tier": None,
            "lp": None, "mmr": None, "wins": None, "losses": None, "draws": None,
            "games": None, "win_rate": None, "old_tier": old_bots.get(bid, "未定级"),
        }
    for e in ranking:
        if e["id"] in v3_tiers:
            v3_tiers[e["id"]].update({
                "tier": e["tier"], "lp": e["lp"], "mmr": e["mmr"],
                "wins": e["wins"], "losses": e["losses"], "draws": e["draws"],
                "games": e["games"], "win_rate": e["win_rate"],
            })
    v3_dist = {t: 0 for t in reversed(ranked.TIERS)}
    for bid in v3_ids:
        v3_dist[v3_tiers[bid]["tier"]] = v3_dist.get(v3_tiers[bid]["tier"], 0) + 1
    tier_members = {t: [e["id"] for e in ranking if e["tier"] == t] for t in reversed(ranked.TIERS)}
    report = {
        "generated": when,
        "generated_at": started_epoch,
        "started_at": started_at,
        "finished_at": finished_at,
        "finished_at_epoch": finished_epoch,
        "version": "v18",
        "method": ("61 个常规 AI 按 ranked.py 现有 5v5 排位规则（按段位地图、90s、战术重炮/迷雾/高地/自动选车、"
                   "--start-gap 0）每人 %d 场；保留 3 巅峰；其余 58 按最终 LP 降序->胜场降序->id 分名额；"
                   "3 训练固定青铜" % games),
        "games_per_ai": games,
        "seed": seed,
        "matches": sim_stats["matches"],
        "seats": sim_stats["seats"],
        "regular_ais": len(start_info),
        "training_ais": 3,
        "elapsed_sec": round(elapsed_sec, 1),
        "total_elapsed_sec": round(total_elapsed_sec, 1),
        "workers": workers,
        "batch": batch,
        "start_gap": 0.0,
        "time_limit": rb.TIME_LIMIT,
        "size": rb._current_size_rule(),
        "tier_rule": tier_rule,
        "ranking_rule": RANKING_RULE,
        "top12_rule": TOP12_RULE,
        "allocation": alloc,
        "peak_winners": list(PEAK_WINNERS),
        "peak_cup": {
            "format": "3v3", "games": 50, "retained": True,
            "note": "巅峰 = 王者组 3v3 选拔赛前三；本轮沿用既有结果，不重选",
            "ranking_order": list(PEAK_CUP_ORDER),
            "table": [
                {"name": "GPT-破阵", "wins": 29, "losses": 20, "draws": 1},
                {"name": "GPT-统筹", "wins": 26, "losses": 23, "draws": 1},
                {"name": "GPT-救援", "wins": 25, "losses": 24, "draws": 1},
            ],
        },
        "v3_seeding": {
            "rule": "role 0-3 白银 / 4-7 黄金 / 8-11 钻石（临时起点，仅本轮模拟与行为档位对齐）",
            "role_tier_map": {str(k): v for k, v in ROLE_TIER.items()},
            "previously_unranked": [b for b in v3_ids if b not in old_bots],
            "bots": v3_tiers,
            "tier_distribution": v3_dist,
        },
        "distribution": counts,
        "distribution_regular": regular_counts,
        "distribution_note": ("distribution 为全部 64 个 AI（含 3 训练）；distribution_regular 为 61 个常规 AI；"
                              "等级人数：巅峰 3 / 王者 4 / 大师 5 / 钻石 8 / 铂金 10 / 黄金 11 / 白银 11 / 青铜 12"),
        "tier_members": tier_members,
        "top12": [e["id"] for e in ranking[:12]],
        "ranking": ranking,
        "changes": changes,
        "start": {
            "start_ranks_source": start_source,
            "old_ranks_source": old_source,
            "start_matches_old": bool(start_equals_old),
            "start_gap": 0.0,
            "non_v3": "评测前 ranks.json 段位（快照）",
            "v3": "按 role 临时起点（0-3 白银 / 4-7 黄金 / 8-11 钻石）；模拟前写入 ranks.json 对齐 armor_ai 行为档位",
            "peak_retained": list(PEAK_WINNERS),
        },
        "sim": {
            "matches": sim_stats.get("matches"),
            "seats": sim_stats.get("seats"),
            "winner_a": sim_stats.get("winner_a"),
            "winner_b": sim_stats.get("winner_b"),
            "draws": sim_stats.get("draws"),
            "timeouts": sim_stats.get("timeouts"),
            "fallback_lobbies": sim_stats.get("fallback_lobbies"),
            "errors": sim_stats.get("errors"),
            "errors_by_bot": sim_stats.get("errors_by_bot") or {},
            "by_size": sim_stats.get("by_size") or {},
            "cgame_avg": round(sim_stats.get("cgame", 0.0) / max(1, sim_stats.get("cgame_n", 0)), 1),
        },
        "files": files_info,
        "script": "tools/rate_all_ai.py",
        "reproduce": reproduces,
        "validation": {"ok": None, "issues": []},
    }
    return report


# ==========================================================================
# 校验（写盘前内存校验 / --check-only 磁盘校验共用）
# ==========================================================================
def validate_objects(ranks, ai_ranks, report, old_bots=None, check_old=True):
    issues = []

    def add(msg):
        issues.append(msg)

    # ---- ranks.json ----
    if not isinstance(ranks, dict):
        return ["ranks.json 不是对象"]
    bots = ranks.get("bots")
    if not isinstance(bots, dict):
        return ["ranks.json 缺少 bots 字典"]
    if len(bots) != 64:
        add("ranks.json bots 数 %d != 64" % len(bots))
    tiers_cfg = ranks.get("tiers")
    if not isinstance(tiers_cfg, list) or len(tiers_cfg) != len(ranked.TIERS):
        add("ranks.json tiers 配置异常（应为 8 个段位）")
    elif [t.get("id") for t in tiers_cfg] != list(reversed(ranked.TIERS)):
        add("ranks.json tiers 顺序/内容被改动：%s" % [t.get("id") for t in tiers_cfg])
    if not ranks.get("_note") or not str(ranks.get("_note")).strip():
        add("ranks.json _note 为空")
    meta = ranks.get("_meta") or {}
    for k in REQUIRED_META:
        if k not in meta:
            add("ranks.json _meta 缺字段 %s" % k)
    dist = {}
    for bid, t in bots.items():
        dist[t] = dist.get(t, 0) + 1
        if t not in ranked.TIERS:
            add("rank bot %s 段位非法：%r" % (bid, t))
    if dist != EXPECTED_DIST:
        add("ranks 分布 %s != 预期 %s" % (dist, EXPECTED_DIST))
    for bid in PEAK_WINNERS:
        if bots.get(bid) != "巅峰":
            add("巅峰保留错误：%s -> %r" % (bid, bots.get(bid)))
    if meta.get("peak_winners") != PEAK_WINNERS:
        add("_meta.peak_winners 错误：%r" % (meta.get("peak_winners"),))
    non_peak = [b for b, t in bots.items() if t == "巅峰" and b not in PEAK_WINNERS]
    if non_peak:
        add("出现非保留巅峰：%s" % non_peak)
    for bid in TRAIN_LP:
        if bots.get(bid) != TRAIN_TIER:
            add("训练 %s 段位 %r != 青铜" % (bid, bots.get(bid)))
    if set(TRAIN_LP) - set(bots):
        add("训练人机缺失：%s" % sorted(set(TRAIN_LP) - set(bots)))
    alloc = meta.get("allocation") or {}
    if alloc != {t: n for t, n in ALLOCATION}:
        add("_meta.allocation 错误：%r" % (alloc,))
    if sum(alloc.values()) != 58:
        add("_meta.allocation 合计 %s != 58" % sum(alloc.values()))
    if meta.get("games_per_ai") != report.get("games_per_ai"):
        add("_meta.games_per_ai 与报告不一致")
    if meta.get("matches") != report.get("matches"):
        add("_meta.matches 与报告不一致")
    if meta.get("seed") != report.get("seed"):
        add("_meta.seed 与报告不一致")
    for k in ("method", "generated", "regular_ais", "seats", "elapsed_sec", "start",
              "tier_rule", "peak_winners", "v3_seeding", "script", "fallback"):
        if k not in meta:
            add("_meta 缺 %s" % k)
    v3s = meta.get("v3_seeding") or {}
    if len(v3s.get("bots") or {}) != 12:
        add("_meta.v3_seeding.bots 数 %d != 12" % len(v3s.get("bots") or {}))
    v3_bots = [b for b in bots if b.startswith(V3_PREFIX)]
    if len(v3_bots) != 12:
        add("ranks 中 V3 数量 %d != 12" % len(v3_bots))
    for bid in v3_bots:
        info = (v3s.get("bots") or {}).get(bid) or {}
        if info.get("start_tier") != ROLE_TIER.get(info.get("role")):
            add("V3 %s 临时起点与 role 规则不符：%r" % (bid, info))
    if meta.get("script") != "tools/rate_all_ai.py":
        add("_meta.script 异常：%r" % (meta.get("script"),))
    if "fallback" not in meta:
        add("_meta 缺 fallback")

    # ---- ai_ranks.json ----
    if not isinstance(ai_ranks, dict):
        add("ai_ranks.json 不是对象")
        ai_ranks = {}
    if set(ai_ranks.keys()) != set(bots.keys()):
        add("ai_ranks 键与 ranks 不一致：多 %s / 缺 %s" % (
            sorted(set(ai_ranks) - set(bots)), sorted(set(bots) - set(ai_ranks))))
    games_per_ai = report.get("games_per_ai")
    for bid, st in ai_ranks.items():
        if not isinstance(st, dict):
            add("ai_ranks[%s] 不是对象" % bid)
            continue
        if set(st.keys()) != set(AI_RANK_FIELDS):
            add("ai_ranks[%s] 字段不符：%s" % (bid, sorted(set(st.keys()) ^ set(AI_RANK_FIELDS))))
            continue
        if st.get("tier") != bots.get(bid):
            add("ai_ranks[%s].tier %r != ranks %r" % (bid, st.get("tier"), bots.get(bid)))
        if st.get("placement_left") != 0:
            add("ai_ranks[%s].placement_left != 0（未显示已定级）" % bid)
        if bid in TRAIN_LP:
            if st.get("tier") != TRAIN_TIER:
                add("训练 %s tier != 青铜" % bid)
            if st.get("lp") != TRAIN_LP[bid]:
                add("训练 %s lp %r != %d" % (bid, st.get("lp"), TRAIN_LP[bid]))
            if st.get("games") != 0 or st.get("wins") or st.get("losses") or st.get("draws"):
                add("训练 %s 应为 games=0/无战绩" % bid)
        else:
            if st.get("games") != games_per_ai:
                add("ai_ranks[%s].games %r != %r" % (bid, st.get("games"), games_per_ai))
            total = int(st.get("wins", 0)) + int(st.get("losses", 0)) + int(st.get("draws", 0))
            if total != int(st.get("games", 0)):
                add("ai_ranks[%s] 胜平负合计 %d != games %s" % (bid, total, st.get("games")))
        for f in ("win_streak", "loss_streak", "mvp_count", "svp_count"):
            if st.get(f) != 0:
                add("ai_ranks[%s].%s 应为 0" % (bid, f))

    # ---- ai_rating.json ----
    for k in REQUIRED_REPORT:
        if k not in report:
            add("ai_rating.json 缺字段 %s" % k)
    if report.get("distribution") != EXPECTED_DIST:
        add("report.distribution %s != 预期 %s" % (report.get("distribution"), EXPECTED_DIST))
    if report.get("distribution_regular") != EXPECTED_REGULAR_DIST:
        add("report.distribution_regular %s != 预期 %s" % (
            report.get("distribution_regular"), EXPECTED_REGULAR_DIST))
    if set(report.get("peak_winners") or []) != set(PEAK_WINNERS):
        add("report.peak_winners 错误：%r" % (report.get("peak_winners"),))
    ranking = report.get("ranking") or []
    if len(ranking) != 64:
        add("ranking 数量 %d != 64" % len(ranking))
    ranks_seen = sorted(int(e.get("rank", -1)) for e in ranking)
    if ranks_seen != list(range(1, 65)):
        add("ranking.rank 不是 1..64")
    ids = [e.get("id") for e in ranking]
    if len(set(ids)) != len(ids):
        add("ranking 存在重复 id")
    if set(ids) != set(bots.keys()):
        add("ranking 与 ranks bots 不一致：多 %s / 缺 %s" % (
            sorted(set(ids) - set(bots)), sorted(set(bots) - set(ids))))
    # 排序校验：段位单调不升；巅峰席内按 3v3 名次；非训练同段内 LP/胜场/id 排序
    last_ti = 99
    for e in ranking:
        ti = ranked.tier_index(e.get("tier"))
        if ti > last_ti:
            add("ranking 段位顺序错误：%s(%s) 出现在更高段位之后" % (e.get("id"), e.get("tier")))
        last_ti = ti
    peak_seq = [e.get("id") for e in ranking if e.get("tier") == "巅峰"]
    if peak_seq != PEAK_CUP_ORDER:
        add("巅峰席顺序 %s != %s" % (peak_seq, PEAK_CUP_ORDER))
    train_set = set(TRAIN_LP)
    for t in reversed(ranked.TIERS):
        if t in ("巅峰", "青铜"):
            continue
        seq = [e for e in ranking if e.get("tier") == t]
        keys = [(-e["lp"], -e["wins"], e["id"]) for e in seq]
        if keys != sorted(keys):
            add("%s 段内排序不符合 LP 降序->胜场降序->id" % t)
    bronze = [e for e in ranking if e.get("tier") == "青铜"]
    reg_bronze = [e for e in bronze if e["id"] not in train_set]
    tr_bronze = [e for e in bronze if e["id"] in train_set]
    keys = [(-e["lp"], -e["wins"], e["id"]) for e in reg_bronze]
    if keys != sorted(keys):
        add("青铜常规段内排序不符合 LP 降序->胜场降序->id")
    if [e["id"] for e in tr_bronze] != TRAIN_ORDER:
        add("青铜训练顺序 %s != %s" % ([e["id"] for e in tr_bronze], TRAIN_ORDER))
    if [e["id"] for e in bronze] != [e["id"] for e in reg_bronze] + [e["id"] for e in tr_bronze]:
        add("训练人机应排在青铜常规之后")
    # 每条 ranking 字段与数据一致
    for e in ranking:
        bid = e.get("id")
        for k in REQUIRED_RANKING:
            if k not in e:
                add("ranking[%s] 缺字段 %s" % (bid, k))
        if e.get("tier") != bots.get(bid):
            add("ranking[%s].tier != ranks" % bid)
        ast = ai_ranks.get(bid) or {}
        if abs(float(e.get("lp", 0)) - float(ast.get("lp", 0))) > 1e-6:
            add("ranking[%s].lp != ai_ranks" % bid)
        if abs(float(e.get("mmr", 0)) - float(ast.get("mmr", 0))) > 1e-6:
            add("ranking[%s].mmr != ai_ranks" % bid)
        for k in ("wins", "losses", "draws", "games"):
            if int(e.get(k, -1)) != int(ast.get(k, -2)):
                add("ranking[%s].%s != ai_ranks" % (bid, k))
        g = int(e.get("games", 0))
        exp_wr = round(int(e.get("wins", 0)) * 100.0 / g, 1) if g else 0.0
        if abs(float(e.get("win_rate", -1)) - exp_wr) > 1e-6:
            add("ranking[%s].win_rate 错误" % bid)
        src = os.path.join(REPO, str(e.get("source_file", "")))
        if not os.path.isfile(src):
            add("ranking[%s].source_file 不存在：%s" % (bid, e.get("source_file")))
        if int(e.get("lines", 0)) <= 0:
            add("ranking[%s].lines <= 0" % bid)
        if bid in TRAIN_LP:
            if e.get("games") != 0 or e.get("lp") != TRAIN_LP[bid]:
                add("ranking 训练 %s 条目异常" % bid)
        else:
            if e.get("games") != games_per_ai:
                add("ranking[%s].games != games_per_ai" % bid)
            if e.get("start_tier") not in ranked.TIERS:
                add("ranking[%s].start_tier 非法" % bid)
    # category 统计
    cats = {}
    for e in ranking:
        cats[e.get("category")] = cats.get(e.get("category"), 0) + 1
    if cats != EXPECTED_CATEGORIES:
        add("category 统计 %s != 预期 %s" % (cats, EXPECTED_CATEGORIES))
    # changes 表
    changes = report.get("changes") or {}
    ctab = changes.get("table") or []
    if len(ctab) != 64:
        add("changes.table 数量 %d != 64" % len(ctab))
    if set(r.get("id") for r in ctab) != set(ids):
        add("changes.table 与 ranking id 不一致")
    csum = {"升": 0, "降": 0, "不变": 0, "新定级": 0}
    by_id = {e["id"]: e for e in ranking}
    for r in ctab:
        bid = r.get("id")
        e = by_id.get(bid) or {}
        if r.get("new_tier") != e.get("tier"):
            add("changes[%s].new_tier != ranking tier" % bid)
        if r.get("old_tier") != e.get("old_tier"):
            add("changes[%s].old_tier != ranking old_tier" % bid)
        exp_ch, _d = change_of(e.get("old_tier"), e.get("tier"))
        if r.get("change") != exp_ch:
            add("changes[%s].change %r != %r" % (bid, r.get("change"), exp_ch))
        csum[r.get("change")] = csum.get(r.get("change"), 0) + 1
        if old_bots is not None and check_old:
            exp_old = old_bots.get(bid, "未定级")
            if e.get("old_tier") != exp_old:
                add("ranking[%s].old_tier %r != 备份旧值 %r" % (bid, e.get("old_tier"), exp_old))
    if changes.get("summary") != csum:
        add("changes.summary %r != 实算 %r" % (changes.get("summary"), csum))
    if csum["新定级"] != 3:
        add("新定级数量 %d != 3（应为 3 个原未定级 V3）" % csum["新定级"])
    if [r.get("id") for r in (changes.get("newly_rated") or [])] != [
            "V3-铁三角", "V3-镜面师", "V3-齐射炮"] and \
            set(r.get("id") for r in (changes.get("newly_rated") or [])) != {
                "V3-铁三角", "V3-镜面师", "V3-齐射炮"}:
        add("newly_rated 集合异常：%s" % [r.get("id") for r in (changes.get("newly_rated") or [])])
    # 文件信息
    if not isinstance(report.get("files"), dict):
        add("report.files 缺失")
    return issues


def verify_written_files(report_path, old_bots, check_old=True):
    """从磁盘读回三个文件并校验一致性。返回 (issues, ranks, ai_ranks, report)。"""
    issues = []
    objs = {}
    for name, path in (("ranks", RANKS_PATH), ("ai_ranks", AI_RANKS_PATH), ("report", report_path)):
        try:
            objs[name] = load_json(path)
        except Exception as exc:
            issues.append("读取 %s 失败：%s" % (path, exc))
            objs[name] = None
    if issues:
        return issues, objs["ranks"], objs["ai_ranks"], objs["report"]
    issues = validate_objects(objs["ranks"], objs["ai_ranks"], objs["report"],
                              old_bots=old_bots, check_old=check_old)
    return issues, objs["ranks"], objs["ai_ranks"], objs["report"]


# ==========================================================================
# 打印报告
# ==========================================================================
def _fmt_by_size(by_size):
    parts = []
    for sz in ("small", "medium", "large", "huge"):
        if sz in by_size:
            b = by_size[sz]
            m = max(1, int(b.get("matches", 0)))
            parts.append("%s %d 局 均 %.1fs 超时 %d 异常 %d" % (
                sz, int(b.get("matches", 0)), b.get("cgame", 0.0) / m,
                int(b.get("timeouts", 0)), int(b.get("errors", 0))))
    for sz, b in by_size.items():
        if sz not in ("small", "medium", "large", "huge"):
            parts.append("%s %d 局" % (sz, int(b.get("matches", 0))))
    return " / ".join(parts)


def print_header(games, seed, workers, batch, start_source, old_source, start_equals_old, args):
    print("=" * 100)
    print("v18 全量 AI 段位评测：64 个 AI（61 常规 + 3 训练）-> 8 段位")
    print("开始时间：%s · 脚本：tools/rate_all_ai.py · 仓库：%s" % (
        time.strftime("%Y-%m-%d %H:%M:%S"), REPO))
    print("规则：ranked.py 现有 5v5 排位（按段位地图、90s、战术重炮/迷雾/高地/自动选车、--start-gap 0）；"
          "每人 %d 场 · seed %d · %d 进程 · batch %d" % (games, seed, workers, batch))
    print("定段：保留 3 巅峰（GPT-救援、GPT-破阵、GPT-统筹；3v3 选拔赛前三，本轮不重选）；"
          "其余 58 常规按最终 LP 降序->胜场降序->id 分 王者4/大师5/钻石8/铂金10/黄金11/白银11/青铜9；"
          "训练 3 固定青铜")
    print("起点：%s%s；旧段位表：%s%s" % (
        start_source, "（与旧备份一致）" if start_equals_old else "（与旧备份不同！）",
        old_source, "" if start_equals_old else "；旧→新表仍按备份计算"))
    print("行为档位：模拟前临时写 ranks.json（V3 role 临时段位 + 其余起点段位）-> armor_ai 读盘；"
          "结束后%s" % ("覆盖为最终 64 人段位" if args.apply else "按字节还原（预览）"))
    print("=" * 100)


def print_sim_section(sim_stats, states, regular_ids, games, elapsed_sec):
    avg = sim_stats.get("cgame", 0.0) / max(1, sim_stats.get("cgame_n", 0))
    print("-" * 100)
    print("[模拟完成] %d 局 / %d seat · 模拟耗时 %.1fs · 平均对局 %.1fs · A 胜 %d / B 胜 %d / 平 %d · "
          "超时 %d · 兜底局 %d · bot 异常 %d" % (
              int(sim_stats.get("matches", 0)), int(sim_stats.get("seats", 0)),
              elapsed_sec, avg, int(sim_stats.get("winner_a", 0)),
              int(sim_stats.get("winner_b", 0)), int(sim_stats.get("draws", 0)),
              int(sim_stats.get("timeouts", 0) or 0), int(sim_stats.get("fallback_lobbies", 0)),
              int(sim_stats.get("errors", 0))))
    by_size = sim_stats.get("by_size") or {}
    if by_size:
        print("  各图：%s" % _fmt_by_size(by_size))
    print("[校验] %d 个常规 AI 全部打满 %d 场、胜平负合计=场次、对局/seat 数吻合、bot 异常 0 -> OK" % (
        len(regular_ids), games))


def print_ranking_sections(ranking, changes, groups, counts, v3_info):
    tier_order = list(reversed(ranked.TIERS))
    print("-" * 100)
    print("[定段结果] 最终分布（64 = 61 常规 + 3 训练）：%s（合计 %d）" % (
        " / ".join("%s %d" % (t, counts[t]) for t in tier_order), sum(counts.values())))
    for t in tier_order:
        members = groups.get(t) or []
        print("  %s %d：%s" % (t, len(members), "、".join(members)))
    print()
    print("[Top 12]（巅峰 3 + 王者 4 + 大师 5；巅峰席内按 3v3 选拔赛名次 破阵/统筹/救援）")
    rows = []
    for e in ranking[:12]:
        rows.append([str(e["rank"]), e["id"], e["tier"], str(e["lp"]), str(e["mmr"]),
                     "%d-%d-%d" % (e["wins"], e["losses"], e["draws"]),
                     "%.1f%%" % e["win_rate"], e["start_tier"] or "-",
                     "%s->%s" % (e["old_tier"], e["tier"])])
    print_table(["#", "id", "段位", "LP", "MMR", "胜-负-平", "胜率", "起点", "旧->新"], rows)
    print()
    print("[完整排名 1..64]（段位序；同段内 LP 降序->胜场降序->id；巅峰按 3v3 名次；训练列青铜末位）")
    rows = []
    for e in ranking:
        rows.append([str(e["rank"]), e["id"], e["tier"], str(e["lp"]), str(e["mmr"]),
                     "%d-%d-%d" % (e["wins"], e["losses"], e["draws"]),
                     "%.1f%%" % e["win_rate"], e["start_tier"] or "-",
                     "%s->%s" % (e["old_tier"], e["tier"]), e["category"]])
    print_table(["#", "id", "段位", "LP", "MMR", "胜-负-平", "胜率", "起点", "旧->新", "类别"], rows)
    print()
    print("[V3 12 个]（role 临时起点 -> 最终段位；全部按 role 重置起点，非旧 ranks 段位）")
    rows = []
    for bid in sorted(v3_info):
        v = v3_info[bid]
        rows.append([bid, str(v["role"]), v["start_tier"], v["tier"], str(v["lp"]),
                     str(v["mmr"]), "%d-%d-%d" % (v["wins"], v["losses"], v["draws"]),
                     "%.1f%%" % v["win_rate"], "%s->%s" % (v["old_tier"], v["tier"])])
    print_table(["id", "role", "起点", "最终", "LP", "MMR", "胜-负-平", "胜率", "旧->新"], rows)
    print()
    print("[旧段位 -> 新段位] 旧值：%s · 汇总：升 %d / 降 %d / 不变 %d / 新定级 %d" % (
        changes["old_source"], changes["summary"].get("升", 0), changes["summary"].get("降", 0),
        changes["summary"].get("不变", 0), changes["summary"].get("新定级", 0)))
    if changes["ups"]:
        print("  升：%s" % "、".join(
            "%s %s->%s(%+d)" % (r["id"], r["old_tier"], r["new_tier"], r.get("tier_delta", 0))
            for r in changes["ups"]))
    if changes["downs"]:
        print("  降：%s" % "、".join(
            "%s %s->%s(%+d)" % (r["id"], r["old_tier"], r["new_tier"], r.get("tier_delta", 0))
            for r in changes["downs"]))
    if changes["newly_rated"]:
        print("  新定级：%s" % "、".join(
            "%s->%s" % (r["id"], r["new_tier"]) for r in changes["newly_rated"]))
    big = [r for r in changes["ups"] + changes["downs"] if abs(r.get("tier_delta", 0)) >= 2]
    if big:
        big.sort(key=lambda r: (-abs(r.get("tier_delta", 0)), r["rank"]))
        print("  显著升降（|Δ段位|>=2）：%s" % "、".join(
            "%s %s->%s(%+d)" % (r["id"], r["old_tier"], r["new_tier"], r["tier_delta"]) for r in big))


# ==========================================================================
# 主流程
# ==========================================================================
def run(args, t0):
    started_at = time.strftime("%Y-%m-%d %H:%M:%S")
    started_epoch = int(time.time())
    when = time.strftime("%Y-%m-%d %H:%M")
    if abs(float(args.start_gap)) > 1e-9:
        raise RuntimeError("本轮口径固定 --start-gap 0（LP=MMR，无系统性上移）；收到 %r" % args.start_gap)
    # ---- 1) 读快照 ----
    if not os.path.isfile(RANKS_PATH):
        raise RuntimeError("找不到 %s" % RANKS_PATH)
    orig_bytes = read_bytes(RANKS_PATH)
    current_ranks = load_json(RANKS_PATH)
    current_bots = current_ranks.get("bots") or {}
    start_source = os.path.abspath(args.start_ranks) if args.start_ranks else RANKS_PATH
    if not os.path.isfile(start_source):
        raise RuntimeError("找不到起点段位文件：%s" % start_source)
    start_obj = load_json(start_source)
    start_bots = start_obj.get("bots") or {}
    old_source = os.path.abspath(args.old_ranks) if args.old_ranks else (
        DEFAULT_OLD_RANKS if os.path.isfile(DEFAULT_OLD_RANKS) else start_source)
    if not os.path.isfile(old_source):
        raise RuntimeError("找不到旧段位文件：%s" % old_source)
    old_bots = load_json(old_source).get("bots") or {}
    start_equals_old = start_bots == old_bots

    # ---- 2) 机器人清单 ----
    metas = engine.list_bots(BOTS_DIR)
    bad = [m["id"] for m in metas if not m.get("ok")]
    if bad:
        raise RuntimeError("bot 加载失败：%s" % bad)
    metas_by_id = {m["id"]: m for m in metas}
    print_header(args.games, args.seed, args.workers, args.batch,
                 start_source, old_source, start_equals_old, args)
    if len(metas) != 64:
        raise RuntimeError("bots/ 扫描到 %d 个 bot，预期 64（61 常规 + 3 训练）" % len(metas))

    # ---- 3) 起点/临时段位 ----
    regular, train, states, start_info, role_map = prepare_regulars(
        metas, start_bots, args.start_gap)
    train_ids = [m["id"] for m in train]
    if len(regular) != 61 or len(train) != 3:
        raise RuntimeError("常规/训练数量异常：常规 %d、训练 %d（预期 61 / 3）" % (len(regular), len(train)))
    if set(train_ids) != set(TRAIN_LP):
        raise RuntimeError("训练人机集合异常：%s" % train_ids)
    peaks = [b for b in regular_ids(states) if start_bots.get(b) == "巅峰"]
    if set(peaks) != set(PEAK_WINNERS) or len(peaks) != 3:
        raise RuntimeError("起点 ranks.json 的巅峰集合为 %s，预期 %s（本轮保留 3 巅峰不重选）" % (
            peaks, PEAK_WINNERS))
    # 巅峰保留顺序（3v3 名次）
    peaks = [b for b in PEAK_CUP_ORDER if b in peaks] + [b for b in peaks if b not in PEAK_CUP_ORDER]
    temp_tiers = build_temp_tiers(metas, start_bots, role_map)
    g = int(args.games)
    total_seats = len(regular) * g
    if total_seats % SEATS_PER_MATCH != 0:
        raise RuntimeError("常规 AI %d × %d 场 = %d seat，不是 %d 的倍数；请把 --games 取为 10 的倍数（如 60/80）" % (
            len(regular), g, total_seats, SEATS_PER_MATCH))
    total_matches = total_seats // SEATS_PER_MATCH
    workers = args.workers if args.workers > 0 else min(20, os.cpu_count() or 1)
    workers = max(1, min(int(workers), total_matches))
    batch = max(1, min(int(args.batch), total_matches))

    # 起点段位分布
    start_dist = tier_counts({b: start_info[b]["start_tier"] for b in states})
    print("[起点] 61 常规起点分布：%s" % " / ".join(
        "%s %d" % (t, start_dist[t]) for t in reversed(ranked.TIERS)))
    print("  V3 12 个按 role 临时起点：%s" % "、".join(
        "%s(role%d)->%s" % (b, role_map[b], ROLE_TIER[role_map[b]]) for b in sorted(role_map)))
    print("  巅峰保留（不参与 58 人排序）：%s（3v3 选拔赛名次：%s）" % (
        "、".join(PEAK_WINNERS), " > ".join(PEAK_CUP_ORDER)))
    print("  原未定级 V3（本轮首次定级）：%s" % "、".join(
        b for b in sorted(role_map) if b not in old_bots))
    print("  临时起点写入 ranks.json -> armor_ai 行为档位对齐；训练 3 个（%s）固定青铜、不参赛" % "、".join(train_ids))

    # ---- 4) 快照 + 临时写 ranks.json ----
    report_path = os.path.abspath(args.report_out) if args.report_out else REPORT_PATH
    snaps = {
        RANKS_PATH: orig_bytes,
        AI_RANKS_PATH: read_bytes(AI_RANKS_PATH),
        report_path: read_bytes(report_path),
    }
    committed = False
    temp_written = False
    sim_stats = None
    ranking = changes = None
    pre_eval_path = pre_eval_ranks_path(started_at)
    try:
        # 保存评测前快照（留档，便于复跑；不修改 backup）
        try:
            write_bytes(pre_eval_path, orig_bytes)
        except Exception as exc:
            print("  ! 未能保存评测前快照 %s：%s（不影响评测）" % (pre_eval_path, exc))
        temp_payload = build_temp_ranks(start_obj, temp_tiers, role_map)
        write_json(RANKS_PATH, temp_payload)
        temp_written = True
        engine._RANKS["mtime"] = 0.0  # 强制父进程下次 rank_config 重读（串行模式用）
        cfg = engine.rank_config()
        lvl_mismatch = [b for b in role_map
                        if (cfg.get("bots") or {}).get(b) != temp_payload["bots"].get(b)]
        if lvl_mismatch:
            raise RuntimeError("临时 ranks.json 未生效：%s" % lvl_mismatch)
        align_ok, align_got, _align_want, align_bad = probe_behavior_alignment(role_map, temp_tiers)
        if not align_ok:
            raise RuntimeError("armor_ai 行为档位未对齐（临时 ranks.json 未生效）：%s" % align_bad)
        print("  行为档位探针（独立子进程读盘）：V3 12 个 tier_level 全部 = 临时起点档位 -> OK"
              "（例：%s）" % "、".join(
                  "%s=%s(%.2f)" % (b, temp_payload["bots"][b], align_got[b])
                  for b in ("V3-铁三角", "V3-齐射炮", "V3-镜面师") if b in align_got))
        print("-" * 100)
        print("[模拟开始] %s · 61 常规 × %d 场 = %d seat / %d 局 · 20 进程上限当前 %d · batch %d · seed %d" % (
            time.strftime("%H:%M:%S"), g, total_seats, total_matches, workers, batch, args.seed))
        print("  临时 ranks.json 已生效（temporary=true）：V3 行为档位 = role 临时起点（例：V3-铁三角=%s、"
              "V3-齐射炮=%s、V3-镜面师=%s）；模拟结束%s" % (
                  temp_payload["bots"].get("V3-铁三角"), temp_payload["bots"].get("V3-齐射炮"),
                  temp_payload["bots"].get("V3-镜面师"),
                  "覆盖为最终段位" if args.apply else "按字节还原"))
        print("-" * 100)
        sys.stdout.flush()
        sim_stats = rb.simulate(states, g, workers, batch, args.seed, progress=True)
        elapsed_sec = float(sim_stats.get("elapsed", 0.0))

        # ---- 5) 校验模拟 ----
        issues = validate_sim(states, sim_stats, g, total_matches, regular_ids(states))
        if issues:
            raise RuntimeError("模拟结果异常（不写盘）：\n  - " + "\n  - ".join(issues))
        print_sim_section(sim_stats, states, regular_ids(states), g, elapsed_sec)

        # ---- 6) 定段 ----
        tier_of, order58 = assign_tiers(states, peaks, train_ids)
        counts = tier_counts(tier_of)
        regular_counts = tier_counts(tier_of, ids=set(states))
        if counts != EXPECTED_DIST:
            raise RuntimeError("最终分布 %s != 预期 %s" % (counts, EXPECTED_DIST))
        if regular_counts != EXPECTED_REGULAR_DIST:
            raise RuntimeError("常规分布 %s != 预期 %s" % (regular_counts, EXPECTED_REGULAR_DIST))
        ranking, groups = build_ranking(metas_by_id, states, tier_of, start_info,
                                        old_bots, train_ids, g)
        changes = build_changes(ranking, old_source)
        # V3 明细（打印用）
        v3_print = {}
        for e in ranking:
            if e["id"] in role_map:
                v3_print[e["id"]] = {
                    "role": role_map[e["id"]], "start_tier": e["start_tier"],
                    "tier": e["tier"], "lp": e["lp"], "mmr": e["mmr"],
                    "wins": e["wins"], "losses": e["losses"], "draws": e["draws"],
                    "win_rate": e["win_rate"], "old_tier": e["old_tier"],
                }
        print_ranking_sections(ranking, changes, groups, counts, v3_print)

        # ---- 7) 载荷 ----
        elapsed_now = time.time() - t0
        finished_at = time.strftime("%Y-%m-%d %H:%M:%S")
        finished_epoch = int(time.time())
        reports = build_reproduce(args, g, args.seed, workers, batch,
                                  start_source, old_source, report_path)
        ranks_payload = build_ranks_payload(
            start_obj, old_bots, tier_of, metas, counts, regular_counts, peaks, train_ids,
            start_info, role_map, states, sim_stats, g, args.seed, workers, batch,
            elapsed_sec, elapsed_now, when, start_source, old_source,
            start_equals_old, reports,
            started_at, started_epoch, finished_at, finished_epoch)
        ranks_payload["_meta"]["old_to_new"] = changes["summary"]
        ranks_payload["_meta"]["newly_rated"] = [r["id"] for r in changes["newly_rated"]]
        ranks_payload["_meta"]["v3_tiers"] = {b: tier_of[b] for b in sorted(role_map)}
        ranks_payload["_meta"]["top12"] = [e["id"] for e in ranking[:12]]
        ranks_payload["_meta"]["peak_order"] = list(PEAK_CUP_ORDER)
        ai_ranks_payload = build_ai_ranks_payload(ranking, states, tier_of, train_ids)
        files_info = {
            "ranks": os.path.relpath(RANKS_PATH, REPO).replace("\\", "/"),
            "ai_ranks": os.path.relpath(AI_RANKS_PATH, REPO).replace("\\", "/"),
            "report": os.path.relpath(report_path, REPO).replace("\\", "/")
            if os.path.abspath(report_path).startswith(os.path.abspath(REPO) + os.sep) else report_path,
            "script": "tools/rate_all_ai.py",
            "log": os.path.abspath(args.log) if args.log else None,
            "detail": os.path.abspath(args.detail_out) if args.detail_out else None,
            "pre_eval_ranks_snapshot": pre_eval_path,
            "backup_ranks": DEFAULT_OLD_RANKS,
        }
        tier_rule = ranks_payload["_meta"]["tier_rule"]
        report_payload = build_report_payload(
            when, g, args.seed, workers, batch, sim_stats, elapsed_sec, elapsed_now,
            ranking, groups, counts, regular_counts, changes, start_info, role_map,
            old_bots, start_source, old_source, start_equals_old, tier_rule,
            {t: n for t, n in ALLOCATION}, reports, args, files_info,
            started_at, started_epoch, finished_at, finished_epoch)
        detail_payload = {
            "meta": ranks_payload["_meta"],
            "generated": when,
            "started_at": started_at,
            "finished_at": finished_at,
            "start": {
                "start_ranks_source": start_source, "old_ranks_source": old_source,
                "start_matches_old": start_equals_old,
                "start_bots": start_bots, "temp_tiers": temp_tiers,
                "states_start": {b: {"start_tier": start_info[b]["start_tier"],
                                     "start_lp": start_info[b]["start_lp"],
                                     "mmr": start_info[b]["mmr"],
                                     "role": start_info[b]["role"],
                                     "source": start_info[b]["source"]}
                                 for b in states},
            },
            "states": {b: {k: v for k, v in st.items() if k != "history"} for b, st in states.items()},
            "tiers": tier_of,
            "ranking": ranking,
            "changes": changes,
            "sim": {k: v for k, v in sim_stats.items() if k != "errors_by_bot"},
            "errors_by_bot": sim_stats.get("errors_by_bot") or {},
            "reproduce": reports,
        }

        # ---- 8) 写盘前校验 ----
        issues = validate_objects(ranks_payload, ai_ranks_payload, report_payload,
                                  old_bots=old_bots, check_old=True)
        report_payload["validation"] = {"ok": not issues, "issues": issues}
        if issues:
            raise RuntimeError("写盘前校验失败（不写盘）：\n  - " + "\n  - ".join(issues))
        print("-" * 100)
        print("[数据校验] 写盘前校验通过：64 个全有段位/训练=青铜/巅峰 3 个正确/分布 3-4-5-8-10-11-11-12/"
              "V3 12 个在列/ranks 与 ai_ranks 一致/排名 1..64 与旧->新表一致/类别 12-12-12-24-1-3")

        # ---- 9) 写盘 / 还原 ----
        if args.apply:
            write_json(report_path, report_payload)
            write_json(AI_RANKS_PATH, ai_ranks_payload)
            write_json(RANKS_PATH, ranks_payload)  # 最后覆盖临时 ranks
            temp_written = False
            # 读回磁盘校验
            w_issues, _r, _ar, _rp = verify_written_files(report_path, old_bots, check_old=True)
            if w_issues:
                raise RuntimeError("写盘后校验失败（将回滚）：\n  - " + "\n  - ".join(w_issues))
            committed = True
            print("[写入] ranks.json（64 bot；tiers 保留；_note/_meta）OK")
            print("       ai_ranks.json（%d 键；训练 lp 30/50/70、games 0；全部 placement_left=0 已定级）OK" % len(ai_ranks_payload))
            print("       ai_rating.json（排名 1..64、分布、V3 明细、旧->新变化表）OK -> %s" % report_path)
            print("[写盘后校验] 读回三文件一致，OK")
        else:
            # 预览：不改线上文件（ranks.json 按字节还原；ai_ranks/report 本就没写）
            temp_written = False
            write_bytes(RANKS_PATH, orig_bytes)
            engine._RANKS["mtime"] = 0.0
            print("[预览] 未写入 ranks.json / ai_ranks.json / ai_rating.json（ranks.json 已按字节还原）；确认后加 --apply")
        if args.detail_out:
            write_json(args.detail_out, detail_payload)
            print("[明细] 已写出模拟明细：%s" % os.path.abspath(args.detail_out))
        print("-" * 100)
        print("[复跑] %s" % reports["apply"])
        print("[校验] %s" % reports["check"])
        print("[完成] 总耗时 %.1fs（模拟 %.1fs）· 最终分布：%s" % (
            time.time() - t0, elapsed_sec,
            " / ".join("%s %d" % (t, counts[t]) for t in reversed(ranked.TIERS))))
        return 0
    finally:
        if not committed:
            # 回滚：恢复运行前快照（预览/异常时确保线上文件不被留下临时状态）
            for path, data in snaps.items():
                if data is None:
                    try:
                        if os.path.exists(path):
                            os.remove(path)
                    except Exception:
                        pass
                else:
                    try:
                        write_bytes(path, data)
                    except Exception:
                        pass
            engine._RANKS["mtime"] = 0.0
            if temp_written:
                print("[回滚] 已恢复运行前 ranks.json（模拟异常或中断，未保留临时起点）")


def check_only(args):
    """只校验已写出的三个文件（不模拟、不写盘）。"""
    report_path = os.path.abspath(args.report_out) if args.report_out else REPORT_PATH
    print("=" * 100)
    print("v18 全量 AI 段位评测 · 仅校验（不模拟、不写盘）")
    print("  ranks: %s" % RANKS_PATH)
    print("  ai_ranks: %s" % AI_RANKS_PATH)
    print("  report: %s" % report_path)
    print("=" * 100)
    report = None
    try:
        report = load_json(report_path)
    except Exception as exc:
        print("读取 ai_rating.json 失败：%s" % exc)
    old_bots = None
    src = None
    if report:
        src = ((report.get("changes") or {}).get("old_source") or "")
    check_old = False
    if src and os.path.isfile(src):
        try:
            old_bots = load_json(src).get("bots") or {}
            check_old = True
        except Exception:
            old_bots = None
    elif os.path.isfile(DEFAULT_OLD_RANKS):
        old_bots = load_json(DEFAULT_OLD_RANKS).get("bots") or {}
        check_old = True
    issues, ranks, ai_ranks, report = verify_written_files(report_path, old_bots, check_old=check_old)
    if issues:
        print("校验失败（%d 项）：" % len(issues))
        for it in issues:
            print("  - %s" % it)
        return 1
    bots = ranks.get("bots") or {}
    dist = {}
    for t in bots.values():
        dist[t] = dist.get(t, 0) + 1
    print("[校验通过] 64 个 AI 全部有段位；训练 3 = 青铜；巅峰 3 = %s；分布 = %s" % (
        "、".join(b for b in PEAK_WINNERS if bots.get(b) == "巅峰"),
        " / ".join("%s %d" % (t, dist[t]) for t in reversed(ranked.TIERS))))
    print("  ranks 与 ai_ranks 键/段位一致；ai_ranks 全部 placement_left=0（已定级）；"
          "训练 lp=30/50/70、games=0")
    v3 = [b for b in bots if b.startswith(V3_PREFIX)]
    v3d = {}
    for b in v3:
        v3d[bots[b]] = v3d.get(bots[b], 0) + 1
    print("  V3 12 个全部在列：%s" % " / ".join(
        "%s %d" % (t, v3d[t]) for t in reversed(ranked.TIERS) if v3d.get(t)))
    ranking = report.get("ranking") or []
    print("  Top 12：%s" % "、".join(
        "%s(%s)" % (e["id"], e["tier"]) for e in ranking[:12]))
    ch = report.get("changes") or {}
    print("  旧->新：升 %d / 降 %d / 不变 %d / 新定级 %d" % (
        ch.get("summary", {}).get("升", 0), ch.get("summary", {}).get("降", 0),
        ch.get("summary", {}).get("不变", 0), ch.get("summary", {}).get("新定级", 0)))
    print("[OK] 全部校验通过")
    return 0


def main():
    ap = argparse.ArgumentParser(
        description="v18 全量 AI 段位评测（64 AI = 61 常规 5v5 排位模拟 + 3 训练固定青铜）")
    ap.add_argument("--games", type=int, default=80,
                    help="每个常规 AI 模拟场次（默认 80；61 常规时须为 10 的倍数，如 60/80）")
    ap.add_argument("--seed", type=int, default=20261229, help="调度/对局种子（默认 20261229）")
    ap.add_argument("--workers", type=int, default=0, help="并行进程数；0=自动 min(20, CPU 核数)")
    ap.add_argument("--batch", type=int, default=40, help="每批调度/结算局数（默认 40）")
    ap.add_argument("--start-gap", type=float, default=0.0, help="起始 MMR=LP+gap（默认 0）")
    ap.add_argument("--start-ranks", default="",
                    help="起点段位来源（默认当前 ranks.json；复现本轮可传 tools/ranks_pre_v18.json）")
    ap.add_argument("--old-ranks", default="",
                    help="旧段位表来源（默认 tools/ranks_pre_v18.json；缺省回退起点快照）")
    ap.add_argument("--apply", action="store_true",
                    help="写入 ranks.json / ai_ranks.json / ai_rating.json（默认只预览，不改线上文件）")
    ap.add_argument("--report-out", default=REPORT_PATH, help="ai_rating.json 输出路径（默认仓库根）")
    ap.add_argument("--detail-out", default="", help="可选：保存完整模拟明细 JSON")
    ap.add_argument("--log", default="", help="可选：stdout/stderr 同时写入 UTF-8 日志文件")
    ap.add_argument("--check-only", action="store_true", help="只校验已写出的文件（不模拟、不写盘）")
    args = ap.parse_args()
    if args.check_only:
        return check_only(args)
    t0 = time.time()
    log_f = None
    old_stdout, old_stderr = sys.stdout, sys.stderr
    if args.log:
        log_dir = os.path.dirname(os.path.abspath(args.log))
        if log_dir and not os.path.isdir(log_dir):
            os.makedirs(log_dir, exist_ok=True)
        log_f = open(args.log, "w", encoding="utf-8", newline="\n")
        sys.stdout = Tee(old_stdout, log_f)
        sys.stderr = Tee(old_stderr, log_f)
    rc = 1
    try:
        rc = run(args, t0)
    except SystemExit:
        raise
    except Exception:
        print("评测失败：")
        traceback.print_exc()
        rc = 1
    finally:
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:
            pass
        sys.stdout, sys.stderr = old_stdout, old_stderr
        if log_f is not None:
            try:
                log_f.flush()
                log_f.close()
            except Exception:
                pass
        if args.log:
            print("日志已写入：%s" % os.path.abspath(args.log))
    return rc


if __name__ == "__main__":
    sys.exit(main())
