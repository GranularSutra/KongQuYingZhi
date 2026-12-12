# -*- coding: utf-8 -*-
"""四维装配：欲望 × 物质 × 时空 × 法则。

这个文件里没有"事件"。一个事件是四个维度同时成立的那一瞬间：

    有人想要（欲望）
    有东西可要（物质）
    够得着、赶得上（时空）
    做了要付代价，但他认了（法则）

四样缺一样，事情就不发生。所以这个世界不需要写"某某年，某地大旱，饥民造反"，
它只需要每个月问一遍：谁缺什么、够不够得着、值不值得。

维度开关（verify_world.py 用）：
    desire_on  关掉 → 没人想要，只有吃和死
    matter_on  关掉 → 地里长不出东西
    st_on      关掉 → 瞬移 + 全年均产，没有"来不及"
    law_on     关掉 → 没有承载上限、没有追捕、人不老
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "core"))

import act                     # noqa: E402
import desire                  # noqa: E402
import law as lawmod           # noqa: E402
import matter                  # noqa: E402
import spacetime               # noqa: E402
from tables import load_tables   # noqa: E402

YIELD = 2.55          # 一个能种地的人，一年打多少石（够一个人吃两年多）
EATEN = 1.0           # 一人一月一石
BIRTH = 0.0019
SUM_YIELD = 1.395     # 12 / 节令系数之和(8.6)。让"一年总产"与"全年均产"对齐，
                      # 否则开时空比关时空少打 23% 的粮，两个配置根本没法比。

# "动手抢粮"的欲望只有这几个，且只跟"活不活得下去"有关。
# 绝不加"争胜""嫉妒""征服"—— 那是想当老大，不是要吃饭。
# 上一版把它们加进来，世界立刻变成"有点野心就开战"，
# 正是用户批过的那个错。地位的账要另外记（名分、排位），不混进食。
RAID_WANTS = ("攻击", "复仇", "贪婪", "占有", "食欲", "渴")
FLEE_WANTS = ("逃离", "避险")

# 过了这条线叫"成了"，没过叫"翻车"——但翻车也是事件，不是无事发生。
ACTION_FLOOR = 0.10
RASH_WANT = 0.55      # 想得不够狠的人，翻车也不去；这个数决定"绝望"从哪儿开始


class Cell:
    def __init__(self, row, goods_book):
        self.name = row.s("地") or row.name
        self.x, self.y = row.i("x"), row.i("y")
        self.ling = row.i("灵脉")
        self.cap = row.i("承载")
        self.pop = float(row.i("初始人口"))
        self.owner = row.s("归属")
        self.soil = 0.55                       # 草木：0~1，被啃光就长不出粮
        self.goods = matter.Goods(goods_book)
        self.goods.add("粮", self.pop * 6.0)   # 开年半年存粮
        self.goods.add("灵石", self.pop * 0.05)
        self.dead = 0.0
        self.fled = 0.0
        self.raided = 0          # 被抢次数
        self.raided_by = []      # 谁抢过我（记账）
        self.raids = 0           # 我抢过几次
        self.cool = 0            # 冷却到哪个月。刚抢过／刚扑空过，短期内不会再凑人

    def land(self, law):
        """能种地的人。地力随草木走 —— 草没了，人再多也打不出粮。"""
        return min(self.pop, law.land(self.cap, self.soil))

    @property
    def months_of_grain(self):
        return self.goods.get("粮") / max(1.0, self.pop)

    def need_month(self):
        return self.pop * EATEN / 12.0


class World:
    def __init__(self, seed=1, desire_on=True, matter_on=True,
                 st_on=True, law_on=True):
        folder = os.path.join(ROOT, "defs")
        t = load_tables(folder)
        self.book = matter.load_goods(folder)
        self.cells = {}
        for r in t["地"].rows:
            c = Cell(r, self.book)
            self.cells[c.name] = c
        self.st = spacetime.SpaceTime(t["地"].rows, t["节令"].rows, enabled=st_on)
        self.law = lawmod.Law(t["法则"].rows, enabled=law_on)
        self.clock = spacetime.Clock()
        self.on = {"欲望": desire_on, "物质": matter_on,
                   "时空": st_on, "法则": law_on}
        self.rng = random.Random(seed * 977 + 3)
        self.weather = 1.0
        self.chronicle = []
        self.history = []
        self.log = []
        self.rash = 0            # 翻车次数（想动、做不成、还是动手了）

    # ---------- 欲望：这一格这个月想要什么 ----------
    def _mind(self, c):
        """把一格的状态，换算成一个人心里的缺口。

        注意：这里的"人"不是某一户，是这个地方的**集体心思**。
        真要模拟到户，得有几万个有名有姓的人 —— 那是下一步。
        """
        months = c.months_of_grain
        # 饿是有门槛的。存粮两个半月以上的人不慌 —— 他再紧也只是紧，
        # 不会提刀出门。第一版从六个月就开始线性算饿，于是仓里还有
        # 三个多月粮的镇子年年出去抢，那不是饥荒，那是土匪。
        hungry = max(0.0, min(1.0, (2.5 - months) / 2.5))
        gaps = {
            "饱腹": hungry ** 1.5,
            "安全": min(1.0, 0.30 + c.raided * 0.12),
            "财富": 1.0 - min(1.0, c.goods.get("灵石") / max(1.0, c.pop * 0.06)),
            "地位": min(1.0, c.pop / max(1.0, c.cap) - 0.55),
            "亲缘": 0.42,
            "复仇": min(1.0, len(c.raided_by) * 0.40),
            "超越": 0.30 if c.ling >= 60 else 0.05,
        }
        p = desire.Person(
            c.name,
            traits={"食欲": 1.3, "攻击": 1.1, "复仇": 1.2, "逃离": 1.0,
                    "求生": 1.2, "求得": 1.0, "求道": 1.0, "贪婪": 1.0},
            ability={"力": min(1.0, 0.15 + c.pop / 60000.0),
                     "财": min(1.0, c.goods.get("灵石") / max(1.0, c.pop * 0.1)),
                     "名": 0.3, "情": 0.3, "智": min(1.0, 0.2 + c.ling / 150.0)},
            gaps=gaps,
        )
        return p, gaps

    def _scene(self, c, gaps):
        """六根收到什么。文本是从真实数字里长出来的，不是编的。"""
        months = c.months_of_grain
        senses = {}
        if months < 4:
            senses["舌"] = "粥稀得能照见人"
            senses["身"] = "饿，蹲下去要扶墙"
        if months < 1.5:
            senses["眼"] = "仓底只剩一层谷"
        if c.raided:
            senses["耳"] = "有人提起那年被抢的事"
            senses["鼻"] = "空气里有土腥味，烧过的屋子还没盖回来"
        senses["意"] = "离下次开镰还有 %d 个月" % max(0, 8 - self.clock.month) \
            if self.clock.month < 8 else "刚开镰，能喘口气"
        env = {"饱腹": 0.9 if c.goods.get("粮") > 0 else 0.2,
               "安全": 0.6, "财富": 0.5, "地位": 0.3,
               "亲缘": 0.6, "复仇": 0.5, "超越": 0.4}
        return desire.Scene(c.name, senses, env,
                            env_label={"逃离": 0.8, "求道": 0.2, "长生": 0.1})

    # ---------- 物质 ----------
    def _produce(self, c):
        if not self.on["物质"]:
            return 0.0
        land = c.land(self.law)
        season = self.st.season_factor(self.clock.month)
        # 灵脉要真的分出富地和穷地。差 2~3 倍，才有"值得去抢的地方"。
        # 第一版把灵脉的影响写成 ±12%，九块地一样穷一样富，
        # 于是全球同步饥荒 —— 那种世界里根本不会有抢。
        rich = 0.55 + min(1.0, c.ling / 100.0) * 0.95
        per = YIELD * (0.35 + 0.65 * c.soil) * rich
        got = land * per / 12.0 * season * SUM_YIELD * self.weather
        c.goods.add("粮", got)
        # 仓有上限，多了存不住
        cap = c.pop * 8.0
        if c.goods.get("粮") > cap:
            c.goods.qty["粮"] = cap
        # 草木：人多了啃得狠，兔和狼按密度回补一点
        pressure = min(1.0, c.pop / max(1.0, c.cap))
        c.soil += (0.16 * (1 - c.soil) - 0.10 * pressure) / 12.0
        c.soil = max(0.05, min(1.0, c.soil))
        c.goods.spoil(1, enabled=self.law.on)

    # ---------- 人 ----------
    def _consume(self, c):
        need = c.need_month()
        have = c.goods.take("粮", need)
        gap = max(0.0, (need - have) / max(1e-9, need))
        dead = 0.0
        if gap > 0:
            dead = c.pop * gap * 0.28      # 一个月饿死四分之一是核灾，不是饥荒
            c.pop -= dead
            c.dead += dead
        # 挤。超过这块地能养的人数，病和斗会替天行道。
        over = max(0.0, c.pop / max(1.0, c.cap) - 1.0)
        if over > 0 and self.on["法则"]:
            dead2 = c.pop * over * 0.012
            c.pop -= dead2
            c.dead += dead2
        born = c.pop * BIRTH * (1.0 - 0.75 * gap) * (1.0 - min(1.0, over))
        c.pop += born
        return gap, dead

    def _raid_env(self, c):
        """抢的环境项 = 够得着的那些地方，有没有粮。

        这一条写反过一次：第一版用"我自己有没有粮"当环境，
        结果没粮的地方反而不抢 —— 越饿越不动，等于世界没有争斗。
        环境从来不是"我有什么"，是"外面有什么、够不够得着"。
        """
        best = 0.0
        for name in self.st.reachable(c.name):
            best = max(best, self.cells[name].months_of_grain)
        return min(1.0, 0.15 + best / 8.0)

    def _behavior(self, c, p, scene):
        """四维相乘，最后落成一个动作。

        对"抢"这一类，环境项单独算（附近有多少粮），不看自己仓里有没有。
        """
        xs = p.wants(scene, 99)
        if not xs:
            return None, 0.0

        # 不是排队取第一名，是**竞争**：每个想头都算自己的强度，强的那个赢。
        # 只看第一名，会出现"想护家"永远排在"想吃"前面这种荒唐事。
        best, best_s = None, 0.0
        for x in xs[:10]:
            nm = x["欲望"]
            if nm in RAID_WANTS:
                tgt = self._target(c)
                if tgt is None:
                    continue
                permit, _why = self.law.raid_cost(tgt.owner, c.owner)
                s = x["想要"] * x["能力"] * self._raid_env(c) * permit
                x = dict(x, 强度=s, 形态="动手" if s >= 0.10 else "憋着",
                         一句="缺粮 %.1f 个月，去 %s 要走 %d 天，守备许可 %.2f"
                              % (c.months_of_grain, tgt.name,
                                 int(self.st.days(c.name, tgt.name)), permit))
            elif nm in FLEE_WANTS:
                s = x["强度"]
            else:
                continue
            if s > best_s:
                best, best_s = x, s
        return best, best_s

    def _target(self, c):
        """抢谁。有仇先报仇，没仇才挑最富的。

        上一版只挑"粮最多的"，于是丹霞山为了报仇，跑去抢一个
        从没得罪过它的云梦泽。仇报错了人，这在叙事上是硬伤。
        """
        reach = self.st.reachable(c.name)
        foes = [self.cells[n] for n in reach
                if n in c.raided_by and self.cells[n].months_of_grain >= 1.0]
        if foes:
            return max(foes, key=lambda o: o.months_of_grain)
        best, score = None, 0.0
        for name in reach:
            o = self.cells[name]
            if o.months_of_grain < 1.6:
                continue
            if o.months_of_grain > score:
                best, score = o, o.months_of_grain
        return best

    def _raid(self, a, b, power, why="抢粮"):
        take = min(max(a.need_month() * 2.0, 0.0),
                   b.goods.get("粮") * 0.5)
        if take <= 0:
            return
        got = b.goods.take("粮", take)
        a.goods.add("粮", got)
        killed = max(2.0, got * 0.05)
        b.pop -= killed * 0.4
        a.pop -= killed * 0.6
        a.dead += killed * 0.6
        b.dead += killed * 0.4
        a.raids += 1
        b.raided += 1
        a.cool = self.clock.month_no + 6        # 抢一次，半年内不会再抢
        if a.name not in b.raided_by:
            b.raided_by.append(a.name)       # 因果：这笔账记上了
        days = self.st.days(a.name, b.name)
        # 动机由"哪个欲望在动"决定，不由存粮多少决定。
        # 上一版按存粮写动机，把贪婪写的抢也算成"为旧账"，是假的。
        if why == "复仇":
            motive = "为旧账"
        elif why in ("贪婪", "占有"):
            motive = "起了贪心"
        elif a.months_of_grain < 1.0:
            motive = "断粮"
        elif a.months_of_grain < 2.5:
            motive = "粮紧"
        else:
            motive = "起了贪心"
        self.chronicle.append(
            "%s，%s %s（仓里 %.1f 个月粮、%d 口人），往 %s 去。走 %d 天，夺粮 %d 石，死 %d 人。"
            % (self.clock.label(), a.name, motive, a.months_of_grain, int(a.pop),
               b.name, int(days), int(got), int(killed)))
        # 法则：抢完要不要跑得掉
        if self.law.hunt(self.rng.random()):
            fine = got * self.law.罚没
            a.goods.take("粮", fine)
            if self.chronicle:
                self.chronicle[-1] += " 回程被追上，罚没 %d 石。" % int(fine)

    def _find_dest(self, c):
        """跑得了才叫逃。跑不了只能忍着 —— 这一条决定叙事写"有人走了"还是"没人走成"。"""
        if c.months_of_grain > 2.0 and not c.raided_by:
            return None
        for name in self.st.reachable(c.name):
            o = self.cells[name]
            if o.months_of_grain > c.months_of_grain + 2.0:
                return o
        return None

    def decide(self, c):
        """试算一次：这块地这个月想干什么、做不做得成、为什么。

        叙事必须先走这一步。否则会写出"他动手了"，
        而实际上目标根本不存在 —— 那就是编故事，不是模拟。
        """
        p, gaps = self._mind(c)
        scene = self._scene(c, gaps)
        top, st = self._behavior(c, p, scene)
        if top is None:
            return p, scene, None, 0.0, "没有任何想头"
        if st < 0.10:
            return p, scene, top, st, "强度不够，差 %.3f" % (0.10 - st)
        if top["欲望"] in RAID_WANTS:
            t = self._target(c)
            return p, scene, top, st, ("劫 %s" % t.name) if t else "到处都没粮可夺"
        if top["欲望"] in FLEE_WANTS:
            d = self._find_dest(c)
            return p, scene, top, st, ("迁往 %s" % d.name) if d else "没有更好的去处"
        return p, scene, top, st, "做别的去了"

    def _rash(self, c, top, s):
        """想得厉害、但做不成，还是去做了。然后翻车。

        总纲第 8 节写得很死：**为 0 不是刹车，是翻车；翻车也是事件。**
        我第一版这里是 `if strength < 0.10: continue` —— 直接踩刹车，
        一件事都不发生。那正是被批过的"没有事件"。
        真世界里，饿极了的人不会因为"打得过吗"就坐回去；
        他会去，然后死在路上、或者被打回来、或者抢到一点点。
        """
        nm = top["欲望"]
        want = top["想要"]
        fail = 1.0 - min(1.0, s / ACTION_FLOOR)     # 越弱，翻得越惨
        if self.rng.random() > 0.35 * want:          # 不是每个想的人都真去
            return
        self.rash += 1
        c.cool = self.clock.month_no + 9        # 扑空一次，九个月内不会再凑人
        if nm in RAID_WANTS:
            t = self._target(c)
            if t is None:
                # 四面八方都空。刀没处使，就朝自己人使。
                dead = max(1.0, c.pop * 0.0016 * fail) if c.pop > 8 else 0.0
                c.pop -= dead
                c.dead += dead
                self.chronicle.append(
                    "%s，%s 想动手，四野皆空，自己人先打起来，死 %d 人。"
                    % (self.clock.label(), c.name, int(round(dead))))
                return
            dead = max(1.0, c.pop * 0.0035 * fail) if c.pop > 8 else 0.0
            c.pop -= dead
            c.dead += dead
            if c.name not in t.raided_by:
                t.raided_by.append(c.name)
            self.chronicle.append(
                "%s，%s 仓里 %.1f 个月粮，凑人往 %s 去，扑空，被守备打退，死 %d 人。"
                % (self.clock.label(), c.name, c.months_of_grain, t.name,
                   int(round(dead))))
        elif nm in FLEE_WANTS:
            dead = max(1.0, c.pop * 0.0025 * fail) if c.pop > 8 else 0.0
            c.pop -= dead
            c.dead += dead
            self.chronicle.append(
                "%s，%s 有人上路了，没走到，死在半道，%d 口。"
                % (self.clock.label(), c.name, int(round(dead))))

    def _flee(self, c, gaps):
        """逃荒。得真到了活不下去，且走得到，且那边确实好过这边。"""
        dest = self._find_dest(c)
        if dest is None:
            return
        go = c.pop * 0.004                          # 一个月走千分之四，一年约 5%
        c.pop -= go
        c.fled += go
        dest.pop += go
        self.chronicle.append(
            "%s，%s 有人往 %s 去了，%d 口。"
            % (self.clock.label(), c.name, dest.name, int(go)))

    # ---------- 一个月 ----------
    def tick(self):
        self.clock.tick()
        if self.clock.month == 1:
            self.history.append(int(sum(c.pop for c in self.cells.values())))
            self.weather = max(0.55, min(1.35, 1.0 + self.rng.gauss(0, 0.17)))

        for c in self.cells.values():
            self._produce(c)

        for c in self.cells.values():
            gap, dead = self._consume(c)
            if not self.on["欲望"]:
                continue
            if c.cool > self.clock.month_no:
                continue                      # 刚动过手，喘口气
            p, gaps = self._mind(c)
            scene = self._scene(c, gaps)
            top, strength = self._behavior(c, p, scene)
            if top is None:
                continue
            if strength >= ACTION_FLOOR:
                if top["欲望"] in RAID_WANTS:
                    tgt = self._target(c)
                    if tgt is not None:
                        self._raid(c, tgt, strength, top["欲望"])
                elif top["欲望"] in FLEE_WANTS:
                    self._flee(c, gaps)
            elif strength > 0 and top["想要"] >= RASH_WANT:
                self._rash(c, top, strength)   # 想得厉害但做不成，照样去，翻车
        return self

    def run(self, months=120):
        for _ in range(months):
            self.tick()
        return self

    def total(self):
        return sum(c.pop for c in self.cells.values())

    def snapshot(self):
        return {"人口": int(self.total()), "抢掠": sum(c.raids for c in self.cells.values()),
                "被抢": sum(c.raided for c in self.cells.values()),
                "翻车": self.rash,
                "死": int(sum(c.dead for c in self.cells.values())),
                "逃": int(sum(c.fled for c in self.cells.values())),
                "粮": int(sum(c.goods.get("粮") for c in self.cells.values()))}


if __name__ == "__main__":
    w = World(seed=3).run(months=240)
    s = w.snapshot()
    print("二十年：", s)
    print("末月人口：", " ".join("%s %d" % (n, int(c.pop)) for n, c in w.cells.items()))
    for line in w.chronicle[:6]:
        print("  ", line)
    print("  ……共 %d 条" % len(w.chronicle))