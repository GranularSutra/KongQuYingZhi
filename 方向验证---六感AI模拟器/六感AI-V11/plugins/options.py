# -*- coding: utf-8 -*-
"""备选：把"他此刻能干什么"从代码里的 elif 搬到表里，然后遍历。

旧的写法是我在 alive._do 里写一串 if act == "采药" / elif act == "砍柴"，
词表 VOCAB 只认那十几个词 —— 那就是全局菜单，樵夫、寡妇、差役看的是同一张单。
这里换过来：

    of(e)        他是谁 → 取这个身份的行 + 通用行（几十条）
    feasible(e)  再按 门（处境/特质/地点）筛，条件的每一条都在流水里能查出数
    score(e)     再用欲望缺口给剩下的每条打分（缺口来自 mind.gaps_at）
    pick(e)      按分数加权抽一条（不是取最大，人不是最优化器）
    apply(e)     效果和风险都按表里的式子结算，写进同一本流水

表在 defs/22_备选.def.txt。
"""
import math
import random

FIELDS = ("钱", "粮", "柴", "伤", "债", "名望", "情绪", "技")


# ---------------- 一、门：他现在够不够得着这件事 ----------------
def _num(x):
    try:
        return float(x)
    except Exception:
        return None


def _season(month):
    return {1: "春", 2: "春", 3: "春", 4: "夏", 5: "夏", 6: "夏",
            7: "秋", 8: "秋", 9: "秋", 10: "冬", 11: "冬", 12: "冬"}.get(month, "春")


class Where:
    """一个人站在哪儿，两三天之内够得着哪些地方。

    备选不是想干什么就有什么：村里没有药铺，山里没有粮行。
    """

    def __init__(self, geo, ld):
        self.geo = geo
        self.kind = {}
        for r in ld.t["聚落"].rows:
            self.kind[r.s("名")] = r.s("性质")
        self._cache = {}

    def of(self, place):
        if place in self._cache:
            return self._cache[place]
        got = {"家", "野"}
        for p, k in self.kind.items():
            if p == place:
                continue
            try:
                d = self.geo.days(place, p)
            except Exception:
                continue
            if d is None or d > 3.0:
                continue
            if k in ("城", "镇"):
                got.add("市")
            if k in ("寨",):
                got.add("山")
            if k in ("渡",):
                got.add("水")
                got.add("渡")
            if k in ("关",):
                got.add("关")
        # 山、泽这类地名本身也是地
        me = self.kind.get(place, "")
        if me == "寨":
            got.add("山")
        self._cache[place] = got
        return got


def _vars(e, days, month):
    return {"日": float(days), "力": e.力 or 0.3, "技": e.技 or 0.2,
            "智": e.智 or 0.3, "名": e.名望 or 0.0, "口": int(e.家口 or 1),
            "债": e.债 or 0.0, "工价": 16.0, "粮价": 3.2, "季": _season(month)}


def check(e, gate, where, month):
    """门。返回 (过不过, 不过的原因)。原因要能写进流水，不然就是黑箱。"""
    if not gate:
        return True, ""
    me = {"季": _season(month),
          "性": "男" if e.性别 == "男" else "女",
          "岁": (e.年龄 if e.年龄 is not None else 30),
          "力": e.力 or 0.0, "技": e.技 or 0.0, "智": e.智 or 0.0,
          "名": e.名望 or 0.0, "伤": e.伤 or 0.0, "口": int(e.家口 or 1),
          "债": e.债 or 0.0, "钱": e.钱 or 0.0, "粮": e.粮 or 0.0,
          "职": e.职 or "闲人",
          "地": "有" if (e.职 in ("农夫", "佃户") or getattr(e, "地", "无") == "有") else "无",
          "家": "有" if int(e.家口 or 1) >= 2 else "无",
          "场景": where}
    for part in gate.split(";"):
        part = part.strip()
        if not part:
            continue
        if ">=" in part:
            k, v = part.split(">=", 1)
            k, v = k.strip(), _num(v)
            if v is None or float(me.get(k, 0) or 0) < v:
                return False, "%s %s < %s" % (k, me.get(k), v)
        elif "<=" in part:
            k, v = part.split("<=", 1)
            k, v = k.strip(), _num(v)
            if v is None or float(me.get(k, 0) or 0) > v:
                return False, "%s %s > %s" % (k, me.get(k), v)
        elif ">" in part:
            k, v = part.split(">", 1)
            k, v = k.strip(), _num(v)
            if v is None or float(me.get(k, 0) or 0) <= v:
                return False, "%s 不到 %s" % (k, v)
        elif "<" in part:
            k, v = part.split("<", 1)
            k, v = k.strip(), _num(v)
            if v is None or float(me.get(k, 0) or 0) >= v:
                return False, "%s 不低于 %s" % (k, v)
        elif "=" in part:
            k, v = part.split("=", 1)
            k, v = k.strip(), v.strip()
            want = v.split("|")
            got = str(me.get(k, ""))
            if k in ("力", "技", "智", "名", "伤", "钱", "粮", "债", "口", "岁"):
                # 数值范围 岁=18-45
                ok = False
                for w in want:
                    if "-" in w:
                        a, b = w.split("-", 1)
                        if _num(a) <= float(got or 0) <= _num(b):
                            ok = True
                    elif _num(w) is not None and abs(float(got or 0) - _num(w)) < 1e-9:
                        ok = True
                if not ok:
                    return False, "%s 不是 %s" % (k, v)
            elif got not in want:
                return False, "%s 不是 %s（实为 %s）" % (k, v, got)
    return True, ""


# ---------------- 二、效果与风险 ----------------
def _eval(expr, env):
    try:
        return eval(expr, {"__builtins__": {}}, env)   # 只认表里那几个变量
    except Exception:
        return 0.0


def effects(opt, e, days, month):
    out = {}
    env = _vars(e, days, month)
    for part in (opt["效果"] or "").split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        k, expr = part.split("=", 1)
        k = k.strip()
        if k not in FIELDS:
            continue
        out[k] = out.get(k, 0.0) + _eval(expr, env)
    return out


def risks(opt, seed, tick, e):
    """掷风险。返回 [(后果表达式)]，空表示没撞上。"""
    hits = []
    risk = (opt["风险"] or "").strip()
    if not risk:
        return hits
    rng = random.Random("%s|%s|%s|%s" % (seed, tick, e.id, opt["备选"]))
    for part in risk.split(";"):
        part = part.strip()
        if not part or ":" not in part:
            continue
        p, cons = part.split(":", 1)
        pv = _num(p)
        if pv is None:
            continue
        if rng.random() < pv:
            hits.append(cons.strip())
    return hits


# ---------------- 三、遍历 ----------------
class Options:
    def __init__(self, ld, geo=None, beat=None):
        self.rows = [{"序": r.s("序"), "身份": r.s("身份"), "备选": r.s("备选"), "欲": r.s("欲"),
                      "门": r.s("门"), "场景": r.s("场景"), "天数": _num(r.s("天数")) or 1.0,
                      "效果": r.s("效果"), "风险": r.s("风险"), "说明": r.s("说明")}
                     for r in ld.t["备选"].rows]
        self.gap_of = {}
        for r in ld.t["欲望"].rows:
            self.gap_of[r.s("标签")] = r.s("缺口")
        self.ld = ld
        self.geo = geo
        self.where = Where(geo, ld) if geo is not None else None
        self.beat = beat or {"口粮月耗": 21.0, "日工价": 16.0, "粮价": 3.2}

    def identity(self, e):
        """他是谁。遗孀不是一个职，是一种处境：名里带门、带氏，家里没男丁。"""
        nm = e.名 or ""
        if e.性别 != "男" and "门" in nm and nm.endswith("氏"):
            return "遗孀"
        return e.职 or "闲人"

    def of(self, e):
        who = self.identity(e)
        return [o for o in self.rows if o["身份"] in (who, "通用", "*")]

    def gaps(self, e, month):
        """缺口。除了"今天饿不饿"，还要算"到下次秋收够不够"。

        只算今天的话，缸里有三个月粮的人永远不急，于是永远不下田 ——
        到了七月才发现没粮，那不是世界残酷，是这个脑子不会算到冬天。
        """
        try:
            g = dict(e.mind.gaps_at(month) or {})
        except Exception:
            g = {"饱腹": 0.5}
        mouths = max(1, int(e.家口 or 1))
        to_harvest = (9 - month) % 12 or 12       # 到九月秋收还有几个月
        need = mouths * 21.0 * to_harvest
        plan = max(0.0, min(1.0, 1.0 - (e.粮 or 0.0) / max(1.0, need)))
        g["饱腹"] = max(g.get("饱腹", 0.0), plan)
        return g

    def feasible(self, e, month, place_kinds=None):
        """逐个过门。返回 [(opt, why_pass)]；同时把被拦下的原因也留着，好交代。"""
        out, blocked = [], []
        where = self.where.of(e.场景).copy() if self.where else {"家", "野"}
        if place_kinds:
            where |= place_kinds
        for o in self.of(e):
            ok, why = check(e, o["门"], where, month)
            if ok:
                out.append(o)
            else:
                blocked.append((o, why))
        return out, blocked

    def score(self, e, o, gaps, month=1):
        """欲望缺口 → 这件事有多值得干。缺口乘上"这件事能不能满足它"。"""
        g = gaps.get(self.gap_of.get(o["欲"], o["欲"]), 0.0)
        # 缺得越狠越想，但已经满足过了会腻：这是同一个人反复干同一件事的解药
        bored = 0.0
        try:
            bored = e._cooldown("·" + o["备选"]) if hasattr(e, "_cooldown") else 0.0
        except Exception:
            bored = 0.0
        # 光看缺口不够：挑水和下田都填"饱腹"，可一个挑回来两桶水，
        # 一个打回来几十斤粮。不看收成，人就天天挑水 —— 那不是六感驱动，是没算账。
        gap_name = self.gap_of.get(o["欲"], o["欲"])
        gain = 1.0
        eff = effects(o, e, min(15.0, float(o["天数"] or 1)), month)
        if gap_name == "饱腹":
            need = max(1.0, int(e.家口 or 1) * 10.5)      # 一拍的粮
            got = max(0.0, eff.get("粮", 0.0)) + max(0.0, eff.get("钱", 0.0)) / 3.2
            gain = 1.0 + min(4.0, got / need)
        elif gap_name in ("财富", "安全"):
            got = max(0.0, eff.get("钱", 0.0))
            gain = 1.0 + min(4.0, got / 80.0)
            if eff.get("债", 0.0) > 0:
                gain *= 0.4                                # 借钱不是挣钱
        return max(0.0, g) * gain * max(0.0, 1.0 - min(1.0, bored))

    def pick(self, e, ops, gaps, rng, month=1):
        if not ops:
            return None
        ws = []
        for o in ops:
            s = self.score(e, o, gaps, month)
            ws.append(max(0.02, s))
        tot = sum(ws)
        r = rng.random() * tot
        for o, w in zip(ops, ws):
            r -= w
            if r <= 0:
                return o
        return ops[-1]

    ONCE = {"成亲", "卖身", "卖儿", "改嫁", "托孤", "投军", "置地", "置农具"}

    def apply(self, e, o, state, tick, month):
        """结算。返回 (变动列表, 风险后果列表)。"""
        if o["备选"] in self.ONCE:
            done = state.setdefault("done", set())
            key = (e.id, o["备选"])
            if key in done:
                return [], [], 0.0
            done.add(key)
        days = min(15.0, float(o["天数"]))
        if (e.伤 or 0) > 0.3:
            days = max(1.0, days * max(0.4, 1.0 - 0.6 * (e.伤 or 0)))
        chg = []
        for k, d in effects(o, e, days, month).items():
            a = getattr(e, k)
            b = round(float(a) + d, 2)
            if k in ("伤",):
                b = max(0.0, min(1.0, b))
            if k in ("名望", "技", "智", "力"):
                b = max(0.0, min(1.0, b))
            setattr(e, k, b)
            chg.append((k, a, b))
        hits = risks(o, state.get("seed", 7), tick, e)
        for cons in hits:
            if cons == "死":
                e.状态 = "死"
                break
            if "*" in cons:
                k, f = cons.split("*", 1)
                k = k.strip()
                if k in FIELDS:
                    a = getattr(e, k)
                    b = round(float(a) * _num(f), 2)
                    setattr(e, k, b)
                    chg.append((k, a, b))
            elif "+" in cons or "-" in cons:
                k = cons[0] if cons[0] in "钱粮柴伤债" else cons.split("+")[0].split("-")[0]
                if k not in FIELDS:
                    continue
                sign = 1.0 if "+" in cons else -1.0
                v = _num(cons.split("+", 1)[-1] if "+" in cons else cons.split("-", 1)[-1]) or 0.0
                a = getattr(e, k)
                b = round(float(a) + sign * v, 2)
                setattr(e, k, b)
                chg.append((k, a, b))
        return chg, hits, days