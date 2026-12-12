# -*- coding: utf-8 -*-
"""活着 · 一拍半个月，让样本里的人自己过日子

四件东西在这里合上：
    ent     谁          —— 每个聚落抽 n 个，各自背一个权重
    mood    为什么难受  —— 十七条例行，命中哪条写哪条，加总就是情绪
    roam    怎么走      —— A* 天数、门口查验、路上截杀、强闯机关
    ledger  干了什么    —— 一行一条事实，带账、带依据

一拍里一个人只做一件正事：
    先喂饱（粮扣掉，扣成负数就病）
    再算情绪（归因单顺手记下）
    再按「缺口 × 权重」抽一个动作（59_行事）
    动作要出门，就走 roam；天数不够，就进「在路上」，下拍接着走
    落了地，记账，写流水

要紧的一条：**动作不是菜单。**
没有人问玩家「你要干什么」。是这个人缺什么、能做到什么、门口让不让，
三者乘出来只剩一条路。玩家看见的是他走了，不是他选了。
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for sub in ("core", "geo", "social"):
    p = os.path.join(ROOT, sub)
    if p not in sys.path:
        sys.path.insert(0, p)

from plugin import Plugin                        # noqa: E402
from ent import spawn_all, h                     # noqa: E402
import mood                                      # noqa: E402
import roam                                      # noqa: E402
from ledger import Ledger, Fact                  # noqa: E402
import random                                     # noqa: E402
import rumor                                      # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "mind"))
import sense                                     # noqa: E402
import tiered                                    # noqa: E402
import desire                                    # noqa: E402
import roots                                     # noqa: E402
from persona import Mind                         # noqa: E402

# 缺口的两个方向：越缺越急，还是越足越想。
# 这是判断，不是世界常数 —— 所以留在代码里，且只有这一处。
NEED_DOWN = {"饱腹", "安全", "财富", "健康", "复仇", "亲缘", "安宁", "归属"}
EXTREME = {"杀人", "夺宝", "逃", "投靠"}

SEASON = {1: "冬", 2: "冬", 3: "春", 4: "春", 5: "春", 6: "夏",
          7: "夏", 8: "夏", 9: "秋", 10: "秋", 11: "秋", 12: "冬"}


def _F(e, tick, act, obj="", scene="", chg=None, why=""):
    """一条流水。主体带 id —— 同名不同人的，靠 id 分得开。"""
    f = Fact(tick, e.名, act, obj, scene, chg, why)
    f.主体id = e.id
    return f


def _set(ent, k, v, out):
    a = getattr(ent, k)
    if isinstance(a, float):
        v = round(float(v), 2)
    setattr(ent, k, v)
    out.append((k, a, v))
    return out


class Alive(Plugin):
    NAME = "alive"
    TITLE = "活着 · 半月一拍"
    ORDER = 60
    NEEDS = ("人物", "姓氏", "名用字", "聚落", "动作", "欲望",
             "节拍", "情绪", "门禁", "行事")

    ticks = 24
    seed = 7
    trace = None

    # ---------- 准备 ----------
    def prepare(self, ctx):
        ld = ctx.defs
        self.ld = ld
        # 县图包一层：县里的事走县图（一格一公里），出县的事走洲图（一格五十公里）。
        # 不包的时候自动退回单张县图 —— 老脚本不用改。
        try:
            self.geo = tiered.wrap(ctx.geo, ld)
        except Exception:
            self.geo = ctx.geo
        self.beat = {r.s("项"): r.f("值") for r in ld.t["节拍"].rows}
        self.gate = roam.gate_of(ld)
        # 去哪儿，看「要件」：山、坊市、井、衙门……「对象」只在动手时才有（对手/目标）
        self.objs = {r.s("动作"): (r.s("对象") or r.s("要件")) for r in ld.t["动作"].rows}
        self.legal = set(self.objs)
        self.plan = {}
        for r in ld.t["行事"].rows:
            act = r.s("动作")
            if act not in self.legal:
                raise SystemExit("59_行事 里的「%s」不在 11_动作 里" % act)
            self.plan.setdefault(r.s("缺口"), []).append((act, r.f("权重")))
        self.ents = spawn_all(ld, self.geo, self.seed)
        self.book = roots.load()          # 70 条欲望。行为从这里来，不从我的 if 里来
        for e in self.ents:
            self._make_mind(e)
        self.L = Ledger()
        self.拒 = 0
        self.劫 = 0
        self.闯 = 0
        self.死 = 0
        self.药 = {}
        self.葬 = set()
        self.嫁 = set()          # 已经办过身后事的人。一个人只死一次
        self.news = []           # 传到各地的传闻：{地, 月, 版本, 信, 跳}
        self.门外 = 0
        self.样本情绪 = []

    # ---------- 主循环 ----------
    def run(self, ctx):
        self._ctx = ctx
        b = self.beat
        per_tick = b["每拍天数"]
        mouths_food = b["口粮月耗"] / 2.0
        print()
        print("  样本 %d 人，代表 %d 口。一拍 %d 天，跑 %d 拍（%d 个月）。"
              % (len(self.ents), int(sum(e.权重 for e in self.ents)),
                 int(per_tick), self.ticks, self.ticks // 2))
        print()

        for tick in range(1, self.ticks + 1):
            self._tick_now = tick
            y, m, half = self._stamp(tick)
            season = SEASON[m]
            vein = self._vein(ctx, m)

            for e in list(self.ents):
                if not e.活着 or e.id in self.嫁:
                    continue
                self._one(e, tick, season, mouths_food)
                # 人死了不是从这里消失，是从这里开始办后事：谁收尸、地归谁、债谁还
                if not e.活着 and e.id not in self.葬:
                    self._after(e, tick)

            self._make_news(tick)
            self._press_gang(tick)

            if tick % 2 == 0:
                self._month_end(tick)

            if tick in (1, 6, 12, self.ticks):
                self._snapshot(tick)

        return self._report(ctx)

    # ---------- 一拍里的四步 ----------
    def _one(self, e, tick, season, mouths_food):
        """一个人这一拍。吃、买粮、算情绪、走或做。"""
        self._eat(e, mouths_food, tick)
        if not e.活着:
            return
        if e.状态 == "在":
            self._buy_food(e, tick)

        flags = {"_节拍": self.beat, "丧": 99}
        bill = mood.apply(self.ld, e, season, self._vein(self._ctx, self._month()), flags)
        if self.trace and e.名 == self.trace:
            self._show_bill(e, bill, tick)

        if e.状态 == "门外":
            self._at_door(e, tick)
            return
        if e.在途:
            self._on_road(e, tick)
            return
        self._act(e, tick, season, bill)
        self._home(e, tick)

    # 做完当天就回家的事。赶集不是搬家：赶完集还得回去喂猪。
    DAYTRIP = {"卖", "买", "籴粮", "逛坊市", "求医", "报官", "典当", "借钱", "偷", "改嫁"}

    def _widow(self, e):
        """她是不是守寡那个户头。名里带「门」与「氏」，是 _heir 立户时给的。"""
        return e.性别 != "男" and "门" in (e.名 or "") and (e.名 or "").endswith("氏")

    def _marry_out(self, e, tick):
        """改嫁。寡居带两三个孩子，靠一双手是活不下去的 —— 这不是我的判断，是那时候的常识。

        找一个本村还过得去的人家：她带孩子过去，带走一半体己，债带走三成（剩下的族里抹了）。
        这一户就没了。世界少一个等死的人，多一条活路。
        """
        if not e.活着 or e.在途 or e.状态 != "在":
            return False
        home = e.家 or e.场景
        cand = None
        for o in self.ents:
            if o is e or not o.活着 or o.在途 or o.性别 != "男":
                continue
            if (o.家 or o.场景) != home or (o.家口 or 1) < 1:
                continue
            if (o.钱 or 0) < 150:
                continue
            cand = o
            break
        if cand is None:
            return False
        mouths = max(1, int(e.家口 or 1))
        carry = max(0.0, e.钱) * 0.5
        _set(cand, "钱", cand.钱 + carry, [])
        _set(cand, "家口", int(cand.家口) + mouths, [])
        _set(cand, "债", round((cand.债 or 0) + (e.债 or 0) * 0.3, 2), [])
        e.状态 = "改嫁"
        e.家口 = 0
        self.嫁.add(e.id)
        self.L.add(_F(e, tick, "改嫁", cand.名, e.场景, [],
                      "寡居带 %d 口，一个人的工钱不够吃饭（本业+副业 201 元/拍，口粮 201.6 元/拍）；"
                      "带走体己 %.0f 元、三成债 %.0f 元" % (mouths, carry, (e.债 or 0) * 0.3)))
        return True

    def _home(self, e, tick):
        """进了城就赖着不走，是这个模拟器最蠢的错之一：
        一次赶集把四十多口人从村里搬进了天澜城，村里空了，连抓丁都抓不到人。

        赶集、籴粮、求医、报官、典当、借钱，都是一天的事，做完当天往回走。
        路远当天走不回来的（比如去外县），才有"落脚"。
        """
        if not e.活着 or e.在途 or e.状态 != "在" or e.待办:
            return
        home = e.家 or e.场景
        if e.场景 == home or e.行动 not in self.DAYTRIP:
            return
        d = roam.march(e, home, self.geo, self.seed, tick)
        if d.结果 == "走到":
            self.L.add(_F(e, tick, "回家", e.场景, e.场景, [],
                          "赶完集往回走，来回路程 %.1f 天（geo/tiered）"
                          % self.geo.days(home, e.场景)))

    def _eat(self, e, mouths_food, tick):
        need = max(1, int(e.家口 or 1)) * mouths_food
        if e.粮 >= need:
            out = []
            _set(e, "粮", e.粮 - need, out)
            if e.伤 > 0:
                _set(e, "伤", max(0.0, e.伤 - 0.02), out)   # 吃饱了，伤才长得好
            e.病 = max(0, int(e.病 or 0) - 1)
            # 吃饭也记一笔。账要闭合：每一分粮的去处都有行
            self.L.add(_F(e, tick, "·吃粮", "%d 口" % int(e.家口), e.场景, out,
                          "plugins/alive.py:_eat + 56_节拍/口粮月耗"))
            return
        out = []
        _set(e, "粮", 0.0, out)
        _set(e, "伤", min(1.0, e.伤 + 0.05), out)
        e.病 = int(e.病 or 0) + 1
        self.L.add(_F(e, tick, "·断炊", "第%d顿" % e.病, e.场景, out,
                      "plugins/alive.py:_eat + 56_节拍/口粮月耗"))
        if e.病 >= 4:
            e.状态 = "死"
            self.死 += 1
            self.L.add(_F(e, tick, "饿死", "", e.场景, [], "plugins/alive.py:_eat + 56_节拍/口粮月耗"))

    def _buy_food(self, e, tick):
        """缸见底了，手里还有钱，就去籴粮。

        这不是"选择"，是过日子。让一个人因为"没抽到买粮这个动作"饿死，
        那是程序错了，不是世界残酷。
        """
        per = self.beat["口粮月耗"]
        mouths = max(1, int(e.家口 or 1))
        # 缸还剩六成就不动。谁家天天跑粮行？一次买够三个月
        if e.粮 >= mouths * per * 0.6:
            return
        price = max(0.01, self.beat["粮价"])
        want = mouths * per * 3.0 - e.粮
        qty = min(want, max(0.0, e.钱 - 20) / price)
        if qty < 5:
            return
        out = []
        _set(e, "粮", e.粮 + qty, out)
        _set(e, "钱", e.钱 - qty * price, out)
        self.L.add(_F(e, tick, "籴粮", "粮行", e.场景, out,
                        "plugins/alive.py:_buy_food + 56_节拍/粮价"))

    # 一件事要占几天。一拍只有 15 天，占掉的天数就是本业少干的天数。
    # 人没有分身：这半月去赶了集，地里就少锄两天，这是硬账。
    DAYS = {
        "逛坊市": 1, "卖": 1, "买": 1, "籴粮": 1, "求医": 1, "报官": 1,
        "偷": 1, "斗法": 1, "杀人": 1, "挑水": 1, "借钱": 1, "典当": 1,
        "落脚": 7, "戍边": 6, "归家": 7, "采药": 3, "砍柴": 7, "抄经": 6, "守夜": 5, "读书": 4, "打坐": 3,
        "吐纳": 3, "成亲": 2, "逃": 2, "投靠": 2, "闭关": 14, "收徒": 1,
    }

    def _days(self, e, act):
        """这件事占几天（含路上）。路远的，来回就吃掉一拍。"""
        d = self.DAYS.get(act, 2)
        obj = self.objs.get(act, "")
        dst = self._dest(e, act, obj)
        if dst and dst != e.场景:
            try:
                d += int(round(2 * float(self.geo.days(e.场景, dst))))
            except Exception:
                d += 2
        return max(1, min(15, d))

    def _act(self, e, tick, season, bill):
        # 寡居的户头，缸见底了就先想改嫁，而不是等死。
        # 不是"她想通了"，是账算不过来：一个人的工钱养不起三四口人
        if self._widow(e):
            mouths_w = max(1, int(e.家口 or 1))
            if e.粮 < mouths_w * self.beat["口粮月耗"] * 0.6 and e.情绪 < 55:
                if self._marry_out(e, tick):
                    return
        act, gap, why, want = self._choose(e, tick, season)
        used = self._days(e, act) if act not in ("等", "") else 0
        self._base_work(e, tick, freed=used)
        e.行动 = act
        if act != "等":
            self._bored(e, want, tick)      # 干成了，这件事的火先灭一阵
            self._bored(e, "·" + act, tick)  # 动作本身也降火：换了理由，还是同一件事
        else:
            self._bored(e, want, tick)      # 没干成也算想过，一样会腻
        obj = self.objs.get(act, "")
        dst = self._dest(e, act, obj)
        if dst and dst != e.场景:
            src = e.场景
            d = roam.march(e, dst, self.geo, self.seed, tick)
            if d.结果 == "上路":
                e.待办 = act
                self.L.add(_F(e, tick, "上路去" + dst, act, src, [], why))
                return
            if d.结果 == "无路可走":
                self.L.add(_F(e, tick, "走不出去", dst, src, [], why + "；路断了"))
                return
            # 集日：一旬三集，村里人结伴走。一个人扛着货上路，那是自己找抢
            e.结伴 = bool(h(self.seed, tick, src, "集") < 0.45)
            enc = roam.onshort(self.ld, e, src, dst, self.geo, self.seed, tick, gate=self.gate)
            if enc:
                self.劫 += 1
                self.L.add(_F(e, tick, "路上遇匪", dst, dst, enc.chg, enc.依据))
                if not e.活着:
                    self.死 += 1
                    return
                if e.mind is not None and "重伤" in enc.结果:
                    e.mind.memory.put("在去%s的路上被抢，刀口现在还在" % dst,
                                      0.30, -0.85, 0.75, month=self._month())
            if dst == (e.id or "").split("-")[0]:
                # 回自己的地方，没人能拦。门房不认识自家佃户才是笑话
                e.场景_kind = self._kind_of(dst)
                self._do(e, tick, act, gap, why)
                return
            if act in ("采药", "砍柴"):
                # 上山采药、砍柴都不进谁家门，只从寨子边上过
                e.场景_kind = "山"
                self._do(e, tick, act, gap, why)
                return
            adm = roam.admit(self.ld, e, dst, self.seed, tick, gate=self.gate)
            if adm.结果 != "放行":
                self.拒 += 1
                e.状态 = "门外"
                e.场景 = dst
                e.场景_kind = self._kind_of(dst)
                a = e.伤
                e.伤 = min(1.0, e.伤 + 0.02)
                if e.mind is not None:
                    e.mind.memory.put("在%s门口被拦下，门房连眼皮都没抬" % dst,
                                      0.62, -0.18, 0.20, month=self._month())
                self.L.add(_F(e, tick, "被拒入", dst, dst, [("伤", a, e.伤)],
                              adm.依据 + "｜" + why))
                return
            e.场景_kind = self._kind_of(dst)
        self._do(e, tick, act, gap, why)

    def _at_door(self, e, tick):
        dst = e.场景
        adm = roam.admit(self.ld, e, dst, self.seed, tick, gate=self.gate)
        if adm.结果 == "放行":
            e.状态 = "在"
            e.拒次 = 0
            act = e.待办 or "逛坊市"
            e.待办 = None
            self.L.add(_F(e, tick, "进了" + dst, act, dst, [], "58_门禁/放行"))
            return

        # 进不去，还不肯走：翻墙
        # 被拒过一次只是骂两句；被拒两次、身上又没钱，就要翻墙了
        e.拒次 += 1
        p_闯 = 0.0
        if e.拒次 >= 2:
            p_闯 = 0.55
        elif e.情绪 < self.beat["崩溃线"] + 20 or e.钱 < 80:
            p_闯 = 0.35
        if p_闯 and h(self.seed, tick, e.id, "闯") < p_闯:
            d = roam.trespass(self.ld, e, dst, self.seed, tick, gate=self.gate)
            self.闯 += 1
            chg = d.chg
            self.L.add(_F(e, tick, "强闯" + dst, d.结果, dst, chg, d.依据))
            if not e.活着:
                self.死 += 1
                return
            if d.结果 == "闯入":
                e.状态 = "在"
                act = e.待办 or "逛坊市"
                e.待办 = None
                self._do(e, tick, act, "")
            return

        self.门外 += 1
        e.状态 = "在"
        self.L.add(_F(e, tick, "门外过了一夜", dst, dst, [], adm.依据))

    def _on_road(self, e, tick):
        was = e.在途["目标"]
        outs = roam.advance(self.ld, e, self.geo, self.seed, tick, gate=self.gate)
        for d in outs:
            if d.结果 in ("死在路上", "死于机关"):
                self.死 += 1
            if "截杀" in d.依据:
                self.劫 += 1
            label = "路上遇匪" if "截杀" in d.依据 else ("到了" + was if d.结果 == "放行" else d.结果)
            self.L.add(_F(e, tick, label, was, e.场景, d.chg, d.依据))
        if e.在途 is None and e.状态 == "在" and e.待办:
            act = e.待办
            e.待办 = None
            self._do(e, tick, act, "")

    # ---------- 抓丁 ----------
    def _press_gang(self, tick):
        """秋后点丁。这不是我编的规矩：90_聚落 里青牛村一栏写着「壮丁被抓走一半」。

        抓走的人往北边的关去 —— 洲图上天澜城到玄铁关五十八天，
        到了守半年，再走回来。一来一回，一年就没了。家里少一个劳力。
        """
        if tick % 24 != 18:            # 每年九月下，收完秋粮才点
            return
        villages = {r.s("名") for r in self.ld.t["聚落"].rows
                    if r.s("性质") in ("村", "寨")}
        square = "玄铁关"
        if not hasattr(self.geo, "far") or square not in self.geo.mark:
            return
        mouths_g = 1
        for e in list(self.ents):
            if not e.活着 or e.在途 or e.状态 != "在":
                continue
            if e.性别 != "男" or not (18 <= (e.年龄 or 30) <= 45):
                continue
            if (e.力 or 0) < 0.45 or e.场景 not in villages:
                continue
            if h(self.seed, tick, e.id, "丁") > 0.35:
                continue
            # 押送途中吃官粮。没有这一条，被抓丁的人走五十九天就把自家粮吃光，
            # 到了关城买不到粮，四个半月后饿死在关下 —— 那是我的漏账，不是世界的残酷
            _set(e, "粮", e.粮 + mouths_g * self.beat["口粮月耗"] * 1.0, [])
            d = roam.march(e, square, self.geo, self.seed, tick)
            if d.结果 == "上路":
                e.待办 = "戍边"
                self.L.add(_F(e, tick, "被抓丁", square, e.场景, [],
                              "90_聚落/青牛村「壮丁被抓走一半」；geo/tiered 这一趟 %.0f 天"
                              % self.geo.days(e.场景, square)))
            elif d.结果 == "走到":
                e.待办 = "戍边"
                self.L.add(_F(e, tick, "被抓丁", square, e.场景, [],
                              "90_聚落/青牛村「壮丁被抓走一半」"))

    # ---------- 身后事 ----------
    def _after(self, e, tick):
        """人死了，账不能停。

        以前他一死就从流水里消失：四口人、仓里的粮、租的地，下一拍统统没了。
        那是把"死"当成删除键。真实是：死是另一串账的开始 ——
        谁收的尸、剩下几口人、地归谁、债谁接着还。
        """
        self.葬.add(e.id)
        mouths = max(1, int(e.家口 or 1))
        left = mouths - 1
        fee = min(max(0.0, e.钱) * 0.4, 60.0)      # 一口薄棺、一顿席面、几张纸
        lines = []
        h2 = None
        if left >= 1:
            h2 = self._heir(e, left, fee)
            self.ents.append(h2)                   # 下一拍起自己过日子
            lines.append("遗孀 %s 领着 %d 口人接着过" % (h2.名, left))
            land = self._land_after(e, h2)
            if land:
                lines.append(land)
            if e.债 > 1:
                lines.append("欠的 %.0f 元没跟着进土，记到户头上" % h2.债)
        else:
            lines.append("一个人，没人收尸，村里凑了张席子")
            land = self._land_after(e, None)
            if land:
                lines.append(land)
            if e.债 > 1:
                took = min(max(0.0, e.粮) * self.beat["粮价"], e.债)
                lines.append("债主上门，把仓里剩的粮抵了 %.0f 元" % took)
        self.L.add(_F(e, tick, "身后事", "；".join(lines)[:160], e.场景, [],
                      "plugins/alive.py:_after（丧葬 %.0f 元；户头由 %s 接）"
                      % (fee, h2.名 if h2 else "没人接")))

    def _heir(self, e, left, fee):
        """遗孀接户头。她不是原来那个人：力小一半，名望只剩四成，债八成还得还。"""
        from ent import Ent
        sur = self.ld.t["姓氏"].rows
        fu = (e.名 or "某")[0]
        niang = sur[int(h(self.seed, e.id, "娘家") * len(sur))].s("姓")
        nm = "%s门%s氏" % (fu, niang)
        if e.职 in ("佃户", "农夫"):
            job = "闲人"                       # 地没了，就不是种地的人了
        elif (e.技 or 0) >= 0.4:
            job = e.职                        # 手艺还在：铁匠的婆娘会看火
        else:
            job = "闲人"
        h2 = Ent(id=e.id + "·后", 名=nm, 模板=e.模板, 出身=e.出身, 性别="女",
                 年龄=max(18, int(e.年龄 or 30) - 4), 职=job,
                 力=round(0.70 * (e.力 or 0.40), 2),
                 智=round(0.90 * (e.智 or 0.40), 2),
                 德=round(0.90 * (e.德 or 0.40), 2),
                 技=round(0.60 * (e.技 or 0.20), 2),
                 家口=left, 欲主=e.欲主, 欲辅=e.欲辅,
                 场景=e.场景, x=e.x, y=e.y, 权重=e.权重,
                 钱=max(0.0, e.钱 - fee) * 0.5,
                 粮=max(0.0, e.粮) * 0.7,
                 柴=max(0.0, e.柴) * 0.7,
                 伤=0.0, 病=0, 债=round((e.债 or 0) * 0.8, 2), 仇=0.0,
                 名望=round((e.名望 or 0) * 0.4, 3),
                 情绪=45.0, 情绪单=[], 状态="在", 在途=None, 待办=None,
                 行动="", 拒次=0)
        self._make_mind(h2)
        return h2

    def _land_after(self, e, h2):
        """地不是死人的了。佃的地回田主，自耕的地归族里抵丧葬。"""
        if e.职 == "佃户":
            return "田主第二个月就把这块地转租给了隔壁，租子照旧一半"
        if e.职 == "农夫":
            sold = 120.0
            if h2 is not None:
                h2.钱 += sold
            return "族里把地分了、卖了 %.0f 元抵丧葬，地不再姓他家" % sold
        return ""

    # ---------- 传闻 ----------
    # 值得传的事：死人、见血、成亲、被抓。别的事没人愿意多说一句。
    NOTABLE = ("饿死", "死在路上", "死于机关", "死在斗法", "死在杀人",
               "采药摔死", "强闯", "路上遇匪", "成亲", "偷")

    def _make_news(self, tick):
        """这件事往回传：走几天的路，就几天后到；转一手，数字变一次。"""
        month = self._month()
        got = [f for f in self.L.facts if f.拍 == tick and f.动作 in self.NOTABLE][:2]
        places = {k: (0, 0) for k in self.geo.mark}
        for f in got:
            text = "%s在%s%s" % (f.主体, f.场景, f.动作)
            fact = rumor.Fact("%s|%d" % (f.主体id, tick), text, f.场景, month,
                              severity=0.9 if "死" in f.动作 else 0.6)
            rng = random.Random(int(h(self.seed, tick, f.主体id, "闻") * 10 ** 9))
            try:
                res = rumor.spread_by_days(fact, places, f.场景, month,
                                           lambda a, b: self.geo.days(a, b), rng=rng)
            except Exception:
                continue
            for place, v in res.items():
                self.news.append({"地": place, "月": v["月"], "版本": v["版本"],
                                  "信": v["信"], "跳": v["跳"]})
        self.news = [n for n in self.news if n["月"] >= month - 2][-400:]

    def _news_at(self, place, month):
        """这个地方此刻传在耳朵里的几条。三个月以内的才算数。"""
        out = [n for n in self.news
               if n["地"] == place and month - 2 <= n["月"] <= month]
        out.sort(key=lambda n: (-n["信"], -n["跳"]))
        seen, uniq = set(), []
        for n in out:
            if n["版本"] in seen:
                continue
            seen.add(n["版本"])
            uniq.append(n)
        return uniq[:2]

    # ---------- 本业 ----------
    def _base_work(self, e, tick, freed=0):
        """本业按"剩下的天数"结算。

        一拍 15 天。他赶集一天、来回路上一天，地里就只剩 13 天。
        以前这里按整拍算，等于让他既种满半月的地、又逛半月的集 ——
        那不是人，那是分身。
        """
        frac = max(0.0, (15.0 - float(freed)) / 15.0)
        if e.伤 > 0.3:
            frac *= max(0.4, 1.0 - 0.6 * e.伤)      # 带伤下地，干不动
        per = self.beat["口粮月耗"] / 2.0
        mouths = max(1, int(e.家口 or 1))
        out = []
        if frac < 0.15:
            self.L.add(_F(e, tick, "本业上手不足", e.职, e.场景, [],
                          "plugins/alive.py:_base_work；这半月被占 %d 天，只剩 %d 天干活"
                          % (int(freed), 15 - int(freed))))
            return
        if e.职 in ("农夫", "佃户"):
            # 地是拿人种的，不是拿嘴产的。
            # 一劳力治田十亩，亩产稻一百二十公斤 → 一劳力一年一千二百公斤。
            # 一户五口大约两个劳力（人大清史所：5 口 2 劳力 20 亩），
            # 所以从前按"嘴数×1.9"算出来的数，五口之家碰巧对，
            # 一口之家就凭空多产四倍 —— 那是把分家当成扩产。
            labor = 1 if mouths <= 2 else 2
            crop = labor * 50.0 * frac
            if e.职 == "佃户":
                rent = crop * self.beat["租率"]
                crop -= rent
                tag = "种地（交租 %.0f kg 给田主）" % rent
            else:
                tag = "种地"
            _set(e, "粮", e.粮 + crop, out)
            tag = "种地（%d 个劳力）" % labor
        elif e.职 == "樵夫":
            _set(e, "柴", e.柴 + 400 * frac, out)
            tag = "本业砍柴"
        elif e.职 in ("匠人", "郎中", "账房", "差役", "艺人", "脚夫", "闲人"):
            # 一个工一天就是一天的钱。以前按 6 天算，等于半个月只上六天工 —— 那是错的
            days = max(1.0, 15.0 - float(freed)) * 0.8
            _set(e, "钱", e.钱 + self.beat["日工价"] * days, out)
            tag = "本业"
        else:
            return
        self.L.add(_F(e, tick, tag, e.职, e.场景, out,
                        "plugins/alive.py:_base_work + 56_节拍/口粮月耗；占 %d 天，余 %d 天"
                        % (int(freed), 15 - int(freed))))
        # 副业：家里剩下的手不是白吃饭的。织布、纺纱、打短工、养鸡养猪
        # 江南农家光靠田租活不下来，缺口是副业填的（清后期支出 58 两 vs 田入 41 两）
        side = (mouths - 1) * 24.0 * frac
        if side > 1:
            o2 = []
            _set(e, "钱", e.钱 + side, o2)
            self.L.add(_F(e, tick, "·副业", "%d 口人" % (mouths - 1), e.场景, o2,
                          "plugins/alive.py:_base_work；家里织布、打短工，补田租的窟窿"))

    # ---------- 六感：他的六个开关 ----------
    def _kind_of(self, place):
        """这地方摆着什么。城/镇有市，寨在山里，村是家。县外按洲表的性质。"""
        if hasattr(self.geo, "kind_of"):
            return self.geo.kind_of(place)
        rows = self.ld.t["聚落"].rows
        for r in rows:
            if r.s("名") == place:
                k = r.s("性质")
                return {"城": "市", "镇": "市", "寨": "山", "村": "家"}.get(k, "家")
        return "家"

    def _ability(self, e):
        """力 财 名 情 智。全是可查的数，不是印象。

        每一项都要"够得着日常"：一个正常庄稼汉，五样里至少三样在 0.4 以上。
        否则乘出来人人 0.05，全成了"空想"，那不是世界太狠，是刻度错了。
        """
        return {"力": 0.30 + 0.70 * max(0.05, e.力 or 0.3),
                # 财不是"手上有多少钱"，是"能不能挣到钱"：本钱三分，手艺六分
                "财": 0.30 + 0.70 * max(0.15, min(1.0, e.钱 / 1500.0), 0.6 * (e.技 or 0.0)),
                "名": 0.20 + 0.80 * min(1.0, (e.名望 or 0) / 1.0),
                "情": 0.40 + 0.60 * min(1.0, (e.家口 or 1) / 6.0),
                "智": 0.30 + 0.70 * max(0.05, e.智 or 0.3)}

    def _gaps(self, e):
        """处境缺口。记忆那部分由 Mind.gaps_at 加上去，这里只给处境的。"""
        per = self.beat["口粮月耗"]
        mouths = max(1, int(e.家口 or 1))
        g = {}
        g["饱腹"] = max(0.0, min(1.0, 1.0 - e.粮 / (mouths * per * 2.0)))
        g["健康"] = max(0.0, min(1.0, e.伤 + 0.25 * (e.病 or 0)))
        g["财富"] = max(0.0, min(1.0, 1.0 - e.钱 / (self.beat["日工价"] * 15.0)))
        # 亲缘是"缺"，不是"有"。家里五口人不叫缺亲缘；人在外头、进不了门才叫。
        g["亲缘"] = 0.0
        if e.在途 or e.状态 == "门外":
            g["亲缘"] = 0.60
        elif (e.家口 or 1) <= 1:
            g["亲缘"] = 0.30
        g["安全"] = max(0.0, min(0.65, 0.15 + 0.6 * e.伤 + (0.2 if e.在途 else 0)))
        g["地位"] = max(0.0, min(1.0, 0.10 + 0.6 * (1.0 - min(1.0, (e.名望 or 0) / 0.5))))
        g["安宁"] = max(0.0, min(1.0, 0.45 - 0.3 * e.伤))
        g["真相"] = 0.20
        g["归属"] = 0.25
        # 枯燥是真实的缺口，但"忙"不算枯燥 —— 连着干同一件事才算。
        # 半年里换了八样的人不腻；连着四拍做同一件事的人，才会自己去找别的。
        t = self._tick_now
        repeat = 0
        for v in (e.腻 or {}).values():
            repeat = max(repeat, len([x for x in v if t - x <= 6]))
        g["快感"] = max(0.0, min(0.90, 0.20 + 0.15 * repeat))
        g["名望"] = 0.12
        g["情爱"] = 0.35 if 18 <= (e.年龄 or 30) <= 42 else 0.08
        g["超越"] = 0.55 if e.职 in ("闲人", "散修") else 0.06
        g["复仇"] = 0.0                     # 全靠记忆点着
        return g

    def _make_mind(self, e):
        """一个人一个脑子。半衰期按种子抽 3~36 个月，记性有好有坏。"""
        traits = {}
        for label, d in self.book.items():
            if d.缺口 == e.欲主:
                traits[label] = 1.30
            elif d.缺口 == e.欲辅:
                traits[label] = 1.10
            elif d.缺口 in ("安全", "饱腹"):
                traits[label] = 1.00
            else:
                traits[label] = 0.90
        e.mind = Mind(e.名, e.场景, traits, self._ability(e), self._gaps(e),
                      half=3.0 + 33.0 * h(self.seed, e.id, "half"))
        e.场景_kind = self._kind_of(e.场景)

    def _trait(self, e):
        """性格固定，处境会变 —— 每拍只更新 ability/base_gaps，不重建 Mind。"""
        e.mind.place = e.场景
        e.mind.ability = self._ability(e)
        e.mind.base_gaps = self._gaps(e)

    def _person(self, e):
        return desire.Person(e.名, e.mind.traits, e.mind.ability,
                             e.mind.gaps_at(self._month()), default_trait=0.90,
                             license=sense.license_of(e), book=self.book)

    def _month(self):
        return self._tick_now // 2 + 1

    # 欲望落到哪个动作。这是词表，不是行为规则：它只说"这件事在这套动作里叫什么"。
    VOCAB = {
        "饱腹": ("砍柴", "逛坊市", "借钱", "逃"),
        "财富": ("偷", "卖", "采药", "守夜"),
        "健康": ("求医", "打坐"),
        "安全": ("回家", "投靠", "逃"),
        "亲缘": ("回家", "守夜"),
        "归属": ("逛坊市", "守夜"),
        "名望": ("抄经", "读书"),
        "地位": ("抄经", "逛坊市"),
        "复仇": ("斗法", "报官"),
        "安宁": ("打坐", "挑水"),
        "超越": ("打坐", "吐纳"),
        "真相": ("读书", "逛坊市"),
        "情爱": ("逛坊市", "成亲"),
        "快感": ("逛坊市", "打坐"),
    }

    def _feasible(self, e, act):
        """他做得到吗。做不到的不许出现在结果里 —— 那是空想，不是行动。"""
        if not act or act not in self.legal:
            return False
        if act == "求医":
            return e.钱 >= 20
        if act == "砍柴":
            return e.力 >= 0.3 and e.伤 < 0.7
        if act == "卖":
            return e.柴 > 20
        if act == "借钱":
            return e.债 < 200
        if act == "斗法":
            return e.伤 < 0.3
        if act == "成亲":
            return e.钱 >= 80 and (e.家口 or 1) <= 4
        if act == "投靠":
            return e.伤 < 0.5
        if act == "采药":
            return self._herb(e.场景) >= 20 and e.伤 < 0.6
        if act == "偷":
            return e.钱 < 60 and e.伤 < 0.5 and e.场景_kind == "市"
        if act == "逃":
            # 逃荒、逃债、逃命。三种都成立才叫"非走不可"：
            # 仓里不到一个月的口粮，或者债压到一百五以上，或者人已经塌到崩溃线上
            mouths = max(1, int(e.家口 or 1))
            starving = e.粮 < mouths * self.beat["口粮月耗"] * 0.25
            return bool(starving or e.债 > 150 or e.情绪 < self.beat["崩溃线"] + 10)
        return True

    # ---------- 选：六感 → 欲望 → 乘法 → 一条路 ----------
    def _price(self, season):
        """这一拍的粮价。秋收跌，开春涨，冬天最贵。"""
        k = {"冬": 1.25, "春": 1.15, "夏": 1.00, "秋": 0.90}.get(season, 1.0)
        return self.beat["粮价"] * k

    def _bored(self, e, label, tick):
        """他刚干过这件事。干过的越近，越不想再干。

        人不是恒压泵：做成一件事，那件事的火先灭一阵。
        灭多久看记性 —— 半衰期长的，腻得也慢。
        """
        got = e.腻.get(label) or []
        got = [t for t in got if tick - t <= 6]
        e.腻[label] = got + [tick]
        return got

    def _cooldown(self, e, label, tick):
        got = e.腻.get(label) or []
        got = [t for t in got if tick - t <= 6]
        if not got:
            return 1.0
        half = max(2.0, (e.mind.memory.half if e.mind else 6.0) / 4.0)
        w = 0.0
        for t in got:
            w += 0.5 ** ((tick - t) / half)
        return 1.0 / (1.0 + 1.1 * w)

    def _choose(self, e, tick, season):
        """他不"选"，是六根收到的东西只留出一条能走的路。

        返回 (动作, 缺口, 一句话依据, 欲望名)。依据要能看出：哪根开的门、
        想要多大、本事够不够、这地方让不让、这件事他是不是刚干过。
        """
        self._trait(e)
        sc, kind = sense.scene(e, self.L, month=self._month(), season=season,
                               price=self._price(season), wprice=self.beat["柴价"],
                               news=self._news_at(e.场景, self._month()))
        p = self._person(e)
        if e.柴 > self.beat["柴·上限"]:
            return ("卖", "财富",
                    "柴堆到 %.0f 公斤，院里放不下了，这半月只能挑去卖" % e.柴, "渠道")
        xs = p.wants(sc, lim=8)
        if not xs:
            return ("等", "", "六根什么都没收到", "-")

        # 刚干过的降火；干得越勤，降得越狠
        for x in xs:
            x["想要"] = round(x["想要"] * self._cooldown(e, x["欲望"], tick), 3)
            x["强度"] = round(x["想要"] * x["能力"] * x["环境"], 3)
        xs.sort(key=lambda x: (-x["想要"], -x["强度"]))

        top = xs[0]
        line = ("%s根收到「%s」→%s %.2f×%.2f×%.2f=%.2f（%s）"
                % (top["根"], sc.senses.get(top["根"], "")[:16], top["欲望"],
                   top["想要"], top["能力"], top["环境"], top["强度"], top["形态"]))

        # 落子只认头一条。看得最想的那个都做不成，人不会顺手改做第二名的事。
        if top["形态"] == "不动":
            return ("等", top["缺口"], line + "；没这个心", top["欲望"])
        if top["强度"] < 0.10 and top["想要"] < 0.55:
            return ("等", top["缺口"], line + "；想了，做不成，算了", top["欲望"])

        cands = [c for c in self.VOCAB.get(top["缺口"], ()) if self._feasible(e, c)]
        if cands:
            # 刚做过的先靠后：逃过一次的人，这一拍不会接着逃
            fresh = [c for c in cands if self._cooldown(e, "·" + c, tick) >= 0.35]
            pick = (fresh or cands)[0]
            if pick != cands[0]:
                line += "；%s 刚干过，换 %s" % (cands[0], pick)
            return (pick, top["缺口"], line, top["欲望"])
        return ("等", top["缺口"], line + "；想动，可这条路上没有他能干的活", top["欲望"])

    _tick_now = 1

    # ---------- 做 ----------
    def _do(self, e, tick, act, gap, why=""):
        out = []
        obj = self.objs.get(act, "")
        keep = "11_动作/%s" % act
        price_g = self.beat["粮价"]
        price_w = self.beat["柴价"]
        wage = self.beat["日工价"]

        if act in ("等", ""):
            # 没动也是一件事。链上写着为什么没动
            self.L.add(_F(e, tick, "没动", gap, e.场景, [], why))
            return

        if act == "戍边":
            # 守关半年。饷不多，伤不少；半年后往回走，又是两个月
            _set(e, "钱", e.钱 + 40.0 * (0.6 + 0.8 * h(self.seed, tick, e.id, "饷")), out)
            # 守关半年，吃的是关上的粮，不是自家缸里的
            _set(e, "粮", e.粮 + 4.0 * self.beat["口粮月耗"], out)
            _set(e, "伤", min(1.0, e.伤 + 0.12), out)
            if e.mind is not None:
                e.mind.memory.put("在玄铁关守了半年，风把脸吹裂了", 0.45, -0.35, 0.6,
                                  month=self._month())
            home = e.家 or e.场景
            dd = roam.march(e, home, self.geo, self.seed, tick)
            if dd.结果 == "上路":
                e.待办 = "归家"
            tag = "守关半年，往回走 %.0f 天到%s" % (self.geo.days(e.场景, home), home)
        elif act == "归家":
            _set(e, "伤", max(0.0, e.伤 - 0.05), out)
            _set(e, "力", round(max(0.05, (e.力 or 0.4) - 0.02), 2), out)
            tag = "回到家，人瘦了一圈"
        elif act == "落脚":
            # 到了别人的县。身上剩的钱要交路引、要打点门房，一半没在路上就算运气好
            _set(e, "钱", max(0.0, e.钱 * 0.5), out)
            e.职 = "闲人"
            e.场景_kind = self._kind_of(e.场景)
            if e.mind is not None:
                e.mind.memory.put("走到%s，问了三家门，只有一家肯给半碗剩饭" % e.场景,
                                  0.55, -0.45, 0.7, month=self._month())
            tag = "在%s落下脚，成了流民" % e.场景
        elif act == "砍柴":
            _set(e, "柴", e.柴 + 400 * (0.6 + 0.4 * e.力), out)
            _set(e, "伤", min(1.0, e.伤 + 0.03), out)
            tag = "山里有柴"
        elif act == "采药":
            left = self._herb(e.场景, tick)
            if left < 20:
                _set(e, "钱", e.钱 + 0, out)
                tag = "药早被采空了，空手回来"
            else:
                take = min(left, 45.0)
                self._herb_take(e.场景, take, tick)
                gain = take * 0.55
                _set(e, "钱", e.钱 + gain, out)
                # 山不认人：崖、蛇、瘴、走失。越是远山越狠
                roll = h(self.seed, tick, e.id, "山")
                if roll < 0.012:
                    e.状态 = "死"          # 活着 是只读属性，改它必报错。死在账上就是状态
                    self.死 += 1
                    self.L.add(_F(e, tick, "采药摔死", "药", e.场景, out,
                                  "11_动作/采药（踩空，滚下崖）｜" + why))
                    return
                if roll < 0.16:
                    hurt = 0.10 + 0.25 * h(self.seed, tick, e.id, "摔")
                    _set(e, "伤", min(1.0, e.伤 + hurt), out)
                    if e.mind is not None:
                        e.mind.memory.put("上山采药摔了一跤，腿到现在还疼", 0.35, -0.55, 0.5,
                                          month=self._month())
                    tag = "采了 %.0f 公斤药，摔了一跤（伤 +%.2f），卖 %.0f 元" % (take, hurt, gain)
                else:
                    tag = "采了 %.0f 公斤药，卖 %.0f 元" % (take, gain)
        elif act in ("挑水", "打坐", "吐纳", "闭关", "读书", "逛坊市", "守夜"):
            gain = {"挑水": 0, "打坐": 0, "吐纳": 0, "闭关": 0, "读书": 0,
                    "逛坊市": 0, "守夜": 30}[act]
            if gain:
                _set(e, "钱", e.钱 + gain, out)
            if act == "逛坊市":
                # 逛花多少钱，看兜里有多少。看摊子不要钱，吃口热的要钱。
                spend = 0.0
                if e.钱 >= 20:
                    spend = min(e.钱 * 0.06, 8.0)
                _set(e, "钱", max(0.0, e.钱 - spend), out)
                tag = "人流里挤了一天，花 %.1f 元" % spend
                obj = "坊市"
            if act == "守夜":
                _set(e, "名望", min(1.0, e.名望 + 0.01), out)
            tag = "11_动作/动哪本账"
        elif act == "卖":
            qty = min(e.柴, 600.0)
            if qty < 30:
                # 没柴可卖，就粜粮。农户的钱从来是从粮里抠出来的
                have = mouths_for = max(1, int(e.家口 or 1)) * price_g and e.粮
                留粮 = max(1, int(e.家口 or 1)) * (self.beat["口粮月耗"] / 2.0) * 2.0
                if e.粮 - 留粮 > 40:
                    sale = min(e.粮 - 留粮, 120.0)
                    _set(e, "粮", e.粮 - sale, out)
                    _set(e, "钱", e.钱 + sale * price_g, out)
                    tag = "粜粮 %.0f kg × %.2f 元" % (sale, price_g)
                else:
                    _set(e, "钱", e.钱 + wage * 3, out)
                    tag = "打零工"
            else:
                _set(e, "柴", e.柴 - qty, out)
                _set(e, "钱", e.钱 + qty * price_w, out)
                tag = "柴 %.0f kg × %.2f 元" % (qty, price_w)
        elif act == "买":
            qty = min(60.0, e.钱 / max(price_g, 0.01))
            _set(e, "粮", e.粮 + qty, out)
            _set(e, "钱", e.钱 - qty * price_g, out)
            tag = "粮 %.0f kg × %.2f 元" % (qty, price_g)
        elif act == "借钱":
            _set(e, "钱", e.钱 + 100, out)
            _set(e, "债", e.债 + 300, out)
            tag = "借一百，还三百"
        elif act == "典当":
            _set(e, "柴", max(0.0, e.柴 - 60), out)
            _set(e, "钱", e.钱 + 60, out)
            tag = "最后一件也押了"
        elif act == "偷":
            # 伸不伸手，看三样：穷不穷、在不在人多手杂的地方、有没有那个胆
            p = 0.55
            if h(self.seed, e.id, "胆") > 0.6:
                p = 0.20            # 这个人生来手紧，宁可饿
            if h(self.seed, tick, e.id, "偷") < p:
                gain = 10.0 + 40.0 * h(self.seed, tick, e.id, "得")
                _set(e, "钱", e.钱 + gain, out)
                tag = "顺走 %.0f 元，没人看见" % gain
            else:
                _set(e, "钱", max(0.0, e.钱 - 40), out)
                _set(e, "伤", min(1.0, e.伤 + 0.18), out)
                _set(e, "名望", max(0.0, (e.名望 or 0) - 0.03), out)
                if e.mind is not None:
                    e.mind.memory.put("在市上被拿住，挨了一顿打，赔了钱", 0.55, -0.7, 0.6,
                                      month=self._month())
                tag = "被摊主按住，赔了四十，还挨了打"
        elif act == "抄经":
            _set(e, "钱", e.钱 + 30, out)
            tag = "抄一夜，换几斤粮"
        elif act == "收徒":
            _set(e, "名望", min(1.0, e.名望 + 0.05), out)
            tag = "把资源押在别人身上"
        elif act == "报官":
            _set(e, "仇", max(0.0, e.仇 * 0.5), out)
            _set(e, "钱", max(0.0, e.钱 - 20), out)
            tag = "官府管得了贼"
        elif act == "求医":
            _set(e, "伤", max(0.0, e.伤 - 0.5), out)
            _set(e, "钱", max(0.0, e.钱 - 40), out)
            tag = "郎中治得了伤"
        elif act == "成亲":
            _set(e, "家口", int(e.家口) + 1, out)
            _set(e, "钱", max(0.0, e.钱 - 120), out)
            tag = "成了家，攒钱慢一半"
        elif act == "生子":
            _set(e, "家口", int(e.家口) + 1, out)
            _set(e, "粮", max(0.0, e.粮 - 20), out)
            tag = "多一口人"
        elif act == "逃":
            # 本县躲不住了（债压到头上、血仇压不下来、或者塌到崩溃线），
            # 就往县外走。出县是真走：洲图上一千七百里，五十六天，路上按那段路掷截杀。
            mouths = max(1, int(e.家口 or 1))
            starving = e.粮 < mouths * self.beat["口粮月耗"] * 0.25
            # 县外不是想去就去：逃荒的往大城走（听说那里米贱），逃债的往偏僻处走
            far = bool(starving or e.债 > 150 or e.情绪 < self.beat["崩溃线"])
            if far and hasattr(self.geo, "far_target"):
                dst = self.geo.far_target(e.场景, h(self.seed, tick, e.id, "远"))
            else:
                dst = self.geo.neighbor(e.场景)
            src = e.场景
            dt = self.geo.days(src, dst)
            dd = roam.march(e, dst, self.geo, self.seed, tick)
            if dd.结果 == "上路":
                e.职 = "闲人"                 # 地扔下了，就不再是种地的人
                e.待办 = "落脚"
                self.L.add(_F(e, tick, "出县去" + dst, "落脚", e.场景, out,
                              "11_动作/逃 + geo/tiered；这一趟 %.0f 天，一拍走不完" % dt))
                return
            if dd.结果 == "无路可走":
                tag = "路断了，逃不出去"
            else:
                e.场景 = dst
                if dst in self.geo.mark:
                    e.x, e.y = self.geo.mark[dst]
                e.职 = "闲人"
                _set(e, "钱", max(0.0, e.钱 - 80), out)
                obj = dst
                tag = "逃到%s，走了 %.0f 天。逃得掉人，逃不掉债" % (dst, dt)
        elif act == "投靠":
            gain = 60 if e.钱 < 200 else 0
            _set(e, "名望", min(1.0, e.名望 + 0.03), out)
            if gain:
                _set(e, "钱", e.钱 + gain, out)
            tag = "用往后换今天" if gain else "门房没让他进"
        elif act in ("斗法", "杀人"):
            _set(e, "伤", min(1.0, e.伤 + 0.3), out)
            _set(e, "仇", e.仇 + 0.5, out)
            if h(self.seed, tick, e.id, "斗") < 0.08:
                e.状态 = "死"
                self.死 += 1
                self.L.add(_F(e, tick, "死在" + act, "", e.场景, out, keep))
                return
            tag = "动了手就没有回头路"
        else:
            _set(e, "钱", e.钱 + wage * 10, out)
            tag = "干了一天活"

        self.L.add(_F(e, tick, act, obj, e.场景, out,
                      keep + "（" + tag + "）｜" + why))

    # ---------- 山上的药 ----------
    # 药不是泉水，采一次少一片。近处采空，就得往深山走，那才危险。
    def _herb_cap(self, place):
        return {"山": 260.0, "市": 60.0}.get(self._kind_of(place), 40.0)

    def _herb(self, place, tick=None):
        """这一刻这片地方还剩多少药。荒着会慢慢长回来，但长不回来那么快。"""
        cap = self._herb_cap(place)
        cur = self.药.get(place)
        if cur is None:
            self.药[place] = [cap, self._tick_now]
            return cap
        left, last = cur
        if tick is not None and tick > last:
            left = min(cap, left + 6.0 * (tick - last))     # 一拍回 6 公斤
            self.药[place] = [left, tick]
        return left

    def _herb_take(self, place, qty, tick):
        left = self._herb(place, tick)
        self.药[place] = [max(0.0, left - qty), tick]

    # ---------- 位置 ----------
    def _dest(self, e, act, obj):
        if obj in ("山", "药"):
            # 药在山里，不在城里。要采药，就得走到有山的地方去
            return self._near_kind(e.场景, ("寨", "山"))
        if obj in ("坊市", "钱", "货", "物", "衙门", "井", "书", "纸笔"):
            return self._near_city(e.场景)
        if obj == "宗门":
            return "丹霞山"
        if obj == "人":
            return None
        return None

    def _near_kind(self, place, kinds):
        if hasattr(self.geo, "near_kind"):
            return self.geo.near_kind(place, kinds)
        rows = self.ld.t["聚落"].rows
        base = None
        names = []
        for r in rows:
            if r.s("名") == place:
                base = r.s("性质")
            if r.s("性质") in kinds:
                names.append(r.s("名"))
        if base in kinds:
            return place
        if not names:
            return None
        d = self.geo.days
        best, bd = names[0], 1e9
        for n in names:
            x = d(place, n)
            if x < bd:
                bd, best = x, n
        return best

    def _near_city(self, place):
        if hasattr(self.geo, "near_city"):
            return self.geo.near_city(place)
        for r in self.ld.t["聚落"].rows:
            if r.s("性质") in ("城", "镇"):
                if r.s("名") == place:
                    return place
        d = self.geo.days
        best, bd = place, 1e9
        for r in self.ld.t["聚落"].rows:
            if r.s("性质") not in ("城", "镇"):
                continue
            x = d(place, r.s("名"))
            if x < bd:
                bd, best = x, r.s("名")
        return best

    def _neighbor(self, place):
        if hasattr(self.geo, "neighbor"):
            return self.geo.neighbor(place)
        d = self.geo.days
        best, bd = place, 1e9
        for r in self.ld.t["聚落"].rows:
            n = r.s("名")
            if n == place:
                continue
            x = d(place, n)
            if x < bd:
                bd, best = x, n
        return best

    # ---------- 小工具 ----------
    def _stamp(self, tick):
        m = (tick - 1) // 2 + 1
        return (m - 1) // 12 + 1, (m - 1) % 12 + 1, ("上" if tick % 2 else "下")

    def _vein(self, ctx, month):
        v = ctx.shared.get("灵脉余量")
        if v is None:
            return 1.0
        return float(v)

    def _month_end(self, tick):
        pass

    def _show_bill(self, e, bill, tick):
        y, m, half = self._stamp(tick)
        print("  ── 第%d年 %d月%s ｜ %s" % (y, m, half, e.line()))
        print("\n".join(bill.lines()))
        print("    情绪 %.0f ｜ %s" % (bill.score, bill.why()))
        print()

    def _snapshot(self, tick):
        ys = [e for e in self.ents if e.活着]
        if not ys:
            return
        avg = sum(e.情绪 for e in ys) / len(ys)
        low = min(ys, key=lambda e: e.情绪)
        y, m, half = self._stamp(tick)
        print("    %-8s 活 %3d ｜ 均情绪 %4.1f ｜ 最惨 %s %.0f（%s）｜ 流水 %d 条"
              % ("%d年%d月%s" % (y, m, half), len(ys), avg,
                 low.名, low.情绪, low.情绪单[0]["源"] if low.情绪单 else "—",
                 len(self.L.facts)))

    def _report(self, ctx):
        ys = [e for e in self.ents if e.活着]
        print()
        print("─" * 78)
        print("  %d 拍过去了（%d 个月）。" % (self.ticks, self.ticks // 2))
        print()
        print("    活下来      %d / %d" % (len(ys), len(self.ents)))
        starve = sum(1 for f in self.L.facts if f.动作 == "饿死")
        print("    死          %d（饿死 %d，斗殴 %d）"
              % (self.死, starve, self.死 - starve))
        print("    被拒入      %d 次，门外过夜 %d 次" % (self.拒, self.门外))
        print("    路上遇匪    %d 次" % self.劫)
        print("    流水        %d 条" % len(self.L.facts))
        print()
        st = self.L.stats()
        print("    干得最多：%s" % "、".join("%s×%d" % (k, v) for k, v in list(st.items())[:8]))
        if ys:
            rich = max(ys, key=lambda e: e.钱)
            poor = min(ys, key=lambda e: e.粮)
            print("    最有钱：%s（%.0f 元）｜ 最缺粮：%s（%.0f kg，%d 口人）"
                  % (rich.名, rich.钱, poor.名, poor.粮, poor.家口))
        print()
        print("  前六条流水：")
        for f in self.L.facts[:6]:
            print("    " + f.line())

        path = os.path.join(ROOT, "runs", "facts_seed%d.jsonl" % self.seed)
        self.L.dump(path)
        self.L.seal()
        print()
        print("  流水已落盘：%s" % path)

        ctx.shared["样本数"] = len(self.ents)
        ctx.shared["流水条数"] = len(self.L.facts)
        ctx.shared["路上遇匪"] = self.劫
        ctx.shared["被拒入"] = self.拒
        return {"样本": len(self.ents), "流水": len(self.L.facts),
                "死": self.死, "劫": self.劫, "拒": self.拒}