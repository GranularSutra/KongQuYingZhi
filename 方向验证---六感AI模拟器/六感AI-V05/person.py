# -*- coding: utf-8 -*-
"""个人层：你只是这个世界里的一个人。

三件事必须同时成立，否则就是假的个人视角：
  1. 你只知道你能感知到的（区域、眼前事、传闻，且传闻有延迟和失真）
  2. 每个行动当场给代价（耗时、耗钱、受伤、得罪人）
  3. 你的选择在别人身上留痕，并且在几个月后回来找你

第四件事是这版新加的：**你说的话要能进世界**。
杀一个人，那个势力的灵石和战力真的掉；救一个人，区域人心真的变。
"""
import random
from typing import Dict, List, Optional

SURNAME = list("赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜")
GIVEN = list("青云山风雨雪松柏江河湖海川峰岳林森然之明远安宁清和元初玄真道微尘"
             "石头铁木生光宗耀祖承志立言修文守正")

REALM_BY_IDX = None   # 由 tables 注入


class NPC:
    __slots__ = ("name", "faction", "tier", "rel", "where", "memory", "alive")

    def __init__(self, name, faction, tier, rel, where):
        self.name = name
        self.faction = faction
        self.tier = tier          # 境界阶 1..10
        self.rel = rel            # -100..100
        self.where = where
        self.memory: List[str] = []
        self.alive = True

    def __repr__(self):
        return "NPC(%s)" % self.name


class Person:
    def __init__(self, tables, world, seed: int = 1, auto: bool = False):
        self.tables = tables
        self.world = world
        self.rng = random.Random(seed * 31337 + 5)     # 个人流，与世界流分开
        self.realms = tables["境界"].rows
        self.roots = tables["灵根"].rows

        self.name = self._gen_name()
        self.root = self._roll_root()
        self.wisdom = self.rng.randint(35, 85)          # 悟性
        self.tier = 1                                    # 境界阶
        self.progress = 0.0
        self.age = 16
        self.age_month = 0
        self.hp_hurt = 0                                 # 伤势 0..100
        self.stones = self.rng.randint(20, 60)
        self.fame = 0                                    # 名声 -100..100
        self.region = world.regions[self.rng.choice(list(world.regions))]
        self.npcs: Dict[str, NPC] = {}
        self.enemies: List[str] = []
        self.log: List[str] = []
        self.dead = False
        self.death_reason = ""
        self.impacts = 0            # 真正改写世界数字的次数（verify 用）
        self.drag = 0.0             # 零碎改动的累积：攒够 0.5 才算一次真改写
        self.sensible = True
        self.actions_taken: Dict[str, int] = {}
        self.kills = 0
        self.helped = 0
        self.fight_sources: Dict[str, int] = {}   # 动手的由头各占几次
        self.closed_until = 0
        self.last_seen_rumor = 0
        self.pending_choice: Optional[dict] = None

    # ---------------- 生成 ----------------
    def _gen_name(self) -> str:
        return self.rng.choice(SURNAME) + "".join(self.rng.choice(GIVEN) for _ in range(self.rng.choice([1, 2])))

    def _roll_root(self):
        total = sum(r.i("权重") for r in self.roots)
        x = self.rng.uniform(0, total)
        acc = 0
        for r in self.roots:
            acc += r.i("权重")
            if x <= acc:
                return r
        return self.roots[-1]

    # ---------------- 当前数值 ----------------
    @property
    def realm(self):
        return self.realms[min(self.tier, len(self.realms)) - 1]

    @property
    def life_limit(self) -> int:
        return self.realm.i("寿元")

    @property
    def combat(self) -> float:
        return self.realm.f("战力") * (1 - self.hp_hurt / 160.0)

    def need(self) -> float:
        return max(1.0, self.realm.f("进度"))

    def may_break(self) -> bool:
        return self.progress >= self.need()

    # ---------------- 感知 ----------------
    def sense(self) -> dict:
        w = self.world
        r = self.region
        due = w.rumors_due(self.last_seen_rumor)
        self.last_seen_rumor = w.month_no
        herard = []
        for m in due:
            m["seen"] = True
            cred = m["cred"]
            if cred >= 0.8:
                herard.append({"text": m["text"], "how": "亲见"})
            elif cred >= 0.6:
                herard.append({"text": "听说" + m["text"], "how": "传闻"})
            else:
                # 低可信度：失真
                herard.append({"text": "有人言之凿凿：" + m["text"] + "（说的人眼神躲闪）",
                               "how": "道听"})
        near = [n for n in self.npcs.values() if n.alive and n.where == r.name]
        srcs = self.conflict_sources()
        self.last_sources = srcs
        return {
            "date": w.date_text(),
            "region": r,
            "price": w.price_index(r),
            "rumors": herard,
            "npcs": near,
            "press": r.press,
            "conflicts": [s["name"] for s in srcs],
            "pressure": self.pressure(),
        }

    def pressure(self) -> List[str]:
        ps = []
        left = self.life_limit - self.age
        ps.append("寿元：%d岁，上限%d，还剩%d年" % (self.age, self.life_limit, max(0, left)))
        if self.hp_hurt >= 40:
            ps.append("伤势：%d，再打一场可能就废了" % self.hp_hurt)
        if self.stones < 50:
            ps.append("灵石：%d，撑不了几个月" % self.stones)
        if self.enemies:
            ps.append("仇家：%s（%d人）" % ("、".join(self.enemies[:3]), len(self.enemies)))
        r = self.region
        if r.press > 1.05:
            ps.append("这块地 %.2f 人一份粮 —— 粮价还会涨" % r.press)
        elif r.press < 0.85:
            ps.append("这块地还算宽裕（%.2f 人一份粮）" % r.press)
        if r.danger > 45:
            ps.append("此地危险 %.0f：出门就得看一眼身后" % r.danger)
        if r.chaos > 0.3:
            ps.append("此地在乱：%s 刚换了手，粮价 ×%.2f"
                      % (r.name, self.world.price_index(r)))
        if r.ling < 30:
            ps.append("灵脉只剩 %.0f，在这修炼是在吃老本" % r.ling)
        if not ps:
            ps.append("暂时无虞 —— 这种时候最危险")
        return ps

    def want(self) -> str:
        if self.stones < 50:
            return "弄钱"
        if self.may_break():
            return "突破"
        if self.hp_hurt > 50:
            return "养伤"
        if self.progress < self.need() * 0.8:
            return "积累修为"
        return "找机会"

    # ---------------- 行动 ----------------
    def act(self, action: str, target: Optional[str] = None) -> List[str]:
        self.log = []
        self.actions_taken[action] = self.actions_taken.get(action, 0) + 1
        fn = {
            "修炼": self._do_cultivate,
            "突破": self._do_break,
            "探索": self._do_explore,
            "采药": self._do_gather,
            "交易": self._do_trade,
            "结交": self._do_befriend,
            "争斗": self._do_fight,
            "闭关": self._do_close,
            "迁移": self._do_move,
            "养伤": self._do_rest,
        }.get(action)
        if fn is None:
            return ["（没有这个动作）"]
        fn(target)
        return self.log

    def _say(self, s: str):
        self.log.append(s)

    def _months(self, n: int):
        for _ in range(n):
            if self.dead:
                return
            self.world.advance_month()
            self._tick_month()

    def _tick_month(self):
        self.age_month += 1
        if self.age_month >= 12:
            self.age_month = 0
            self.age += 1
        if self.hp_hurt > 0:
            self.hp_hurt = max(0, self.hp_hurt - 1)
        # 仇家会来找你
        if self.enemies and self.hp_hurt < 80:
            if self.rng.random() < 0.05 + 0.01 * len(self.enemies):
                self._ambush()
        if self.age > self.life_limit:
            self._die("寿元耗尽")
            return
        if not self.dead:
            self._micro()
        if not self.dead and not self.pending_choice:
            self._errand()
        if not self.dead and not self.pending_choice:
            self._npc_visit()

    def _errand(self):
        """世界压到你身上：不是奇遇，是有人上门点你的名。
        点名频率由你待的地方决定 —— 越乱越危险，越有人想起你。"""
        t = self.tables.get("差事")
        if t is None:
            return
        r = self.region
        if self.world.month_no < self.closed_until:
            return
        # 战乱/高危险处的征召概率显著更高
        chance = 0.012 + r.danger / 2600.0 + r.chaos * 0.10
        if self.rng.random() > chance:
            return
        pool = [e for e in t.rows if r.danger >= e.f("最低危险")]
        if not pool:
            return
        # 混乱不是闸门，是加权：越乱，战乱类的差事先找上你
        def w(e):
            base = float(e.i("权重"))
            if e.f("最低混乱") > 0:
                base *= 1.0 + r.chaos * 4.0
            return base
        total = sum(w(e) for e in pool)
        x = self.rng.uniform(0, total)
        acc, ev = 0, pool[-1]
        for e in pool:
            acc += w(e)
            if x <= acc:
                ev = e
                break
        self._say("差事：" + ev.s("文本"))
        go = ev.s("去")
        if "|" in go and ":" in go:      # 这一格自己带分支，别把它当一条效果吞掉
            opts = []
            for part in go.split("|"):
                if ":" not in part:
                    continue
                k, v = part.split(":", 1)
                opts.append((k.strip(), v.strip()))
            self.pending_choice = {"event": ev.name, "opts": opts, "errand": True}
        else:
            self.pending_choice = {"event": ev.name, "opts": [
                ("去", go), ("推", ev.s("推"))], "errand": True}

    # ---------------- 过日子：小事自己找上门 ----------------
    def _near_npcs(self):
        return [n for n in self.npcs.values()
                if n.alive and n.where == self.region.name]

    def _who(self) -> str:
        near = self._near_npcs()
        if near:
            return self.rng.choice(near).name
        return self._spawn_npc(self.region.name).name

    def _micro(self):
        """每月掷一次琐事：危险高的地方，摊上的事不一样。"""
        t = self.tables.get("日常")
        if t is None or self.rng.random() > 0.45:
            return
        if self.world.month_no < self.closed_until:
            return       # 闭关中，门外的事进不来
        r = self.region
        pool = [e for e in t.rows if e.f("最小危险") <= r.danger]
        if not pool:
            return
        total = sum(e.i("权重") for e in pool)
        x = self.rng.uniform(0, total)
        acc, ev = 0, pool[-1]
        for e in pool:
            acc += e.i("权重")
            if x <= acc:
                ev = e
                break
        text = ev.s("文本").replace("%地%", r.name).replace("%人%", self._who())
        eff = ev.s("效果")
        self._say("· " + text)
        if ":" in eff and "|" in eff:
            opts = []
            for part in eff.split("|"):
                if ":" not in part:
                    continue
                k, v = part.split(":", 1)
                opts.append((k.strip(), v.strip()))
            self.pending_choice = {"event": ev.name, "opts": opts}
            self._say("  （要选：%s）" % " / ".join(k for k, _ in opts))
        elif eff.strip():
            self._apply(eff)

    def _npc_visit(self):
        """认识的人会自己找上门 —— 关系不是数字，是会回来敲门的。"""
        near = self._near_npcs()
        if not near or self.rng.random() > 0.07:
            return
        n = self.rng.choice(near)
        if n.rel >= 25:
            if self.hp_hurt > 15:
                self.hp_hurt = max(0, self.hp_hurt - 10)
                n.memory.append("我把药给了%s" % self.name)
                self._say("%s 提着一包药来看你，说听人讲你伤着了。伤 -10。" % n.name)
            elif self.stones < 60:
                self.stones += 40
                n.rel -= 5
                self._say("%s 塞给你四十石，说不用还，但眼睛没看你。" % n.name)
            else:
                n.rel += 3
                self._say("%s 来坐了一晚，说了些旧事，走时天快亮了。" % n.name)
        elif n.rel <= -25:
            self._say("%s 带人堵在门口，说上月的事还没算清。" % n.name)
            self.pending_choice = {"event": "私怨", "opts": [
                ("陪", "灵石-70;关系+10"), ("打", "伤+14;名声+3;关系-15")]}

    def _ambush(self):
        who = self.rng.choice(self.enemies)
        self._say("夜里有人破门而入 —— 是 %s 的人。" % who)
        mine, theirs = self.combat, max(0.5, self.combat * self.rng.uniform(0.7, 1.4))
        if mine >= theirs:
            self.hp_hurt = min(100, self.hp_hurt + self.rng.randint(6, 20))
            self._say("你把他打退了，肋下挨了一记，伤 %d。" % self.hp_hurt)
            self.enemies.remove(who)
            self.fame += 2
        else:
            self.hp_hurt = min(100, self.hp_hurt + self.rng.randint(20, 40))
            self.stones = int(self.stones * 0.6)
            self._say("你被砍翻在地，醒来时储物袋空了，伤 %d。" % self.hp_hurt)
            if self.hp_hurt >= 100:
                self._die("被仇家所杀")
        self.world.personal_impact(self.region, danger=1.0)

    def _drag(self, amount: float):
        """一次改一点点不算数：攒够分量，才算你真的动了这个世界。"""
        self.drag += amount
        while self.drag >= 0.5:
            self.drag -= 0.5
            self.impacts += 1

    # ---------------- 争斗从哪儿来 ----------------
    def conflict_sources(self):
        """算一遍：你现在有没有动手的理由。

        没有理由就没有争斗。这不是玩法设定，是因果：
        占有（他有的我没有）、地位（他不该在我前头）、怕死（我活不长了）、
        报复（他先动的手）、守护（我的人被堵住了）、对比（凭什么是他）。
        """
        t = self.tables.get("冲突源")
        if t is None:
            return []
        r = self.region
        near = self._near_npcs()
        out = []
        for row in t.rows:
            pre = row.s("前置")
            target = None
            if pre == "缺粮":
                if r.press <= 1.10:
                    continue
                target = near[0] if near else None
            elif pre == "缺钱":
                if self.stones >= 45:
                    continue
                target = None
            elif pre == "过载":
                if r.press <= 1.20:
                    continue
                target = None
            elif pre == "争亲":
                if self.age < 20 or r.press <= 0.9:
                    continue
                target = None
            elif pre == "争位":
                cand = [n for n in near if n.tier >= self.tier]
                if not cand:
                    continue
                target = self.rng.choice(cand)
            elif pre == "眼红":
                if self.fame >= 20 or not near:
                    continue
                target = self.rng.choice(near)
            elif pre == "报仇":
                if not self.enemies:
                    continue
                target = None
            elif pre == "怕人":
                cand = [n for n in near if n.tier >= self.tier + 2]
                if not cand:
                    continue
                target = self.rng.choice(cand)
            elif pre == "护人":
                cand = [n for n in near if n.rel >= 30]
                if not cand or r.danger <= 30:
                    continue
                target = self.rng.choice(cand)
            else:
                continue
            if target is None:
                target = self._who_obj()
            out.append({
                "src": row.s("类别"),
                "name": row.name,
                "target": target,
                "text": row.s("叙事").replace("%地%", r.name).replace("%人%", target.name),
                "bonus": row.f("加成"),
                # 越饿，"缺"这一类的理由越硬；"比"和"怕"不随粮食变
                "w": row.i("权重") * (1.0 + max(0.0, r.press - 1.0) * 3.0
                                      if pre in ("缺粮", "过载", "争亲") else 1.0),
            })
        return out

    def _who_obj(self):
        near = self._near_npcs()
        if near:
            return self.rng.choice(near)
        return self._spawn_npc(self.region.name)

    def _do_cultivate(self, _=None):
        rate = (self.root.f("倍率") * (self.region.ling / 50.0)
                * self.world.lunar * (1 + self.wisdom / 100.0) * 10)
        self.progress += rate * self.rng.uniform(0.85, 1.15)
        self._months(1)
        self._say("坐了一月，修为 +%d（%d/%d）。" % (int(rate), int(self.progress), int(self.need())))
        # 修士是蝗虫：一个人吸一月，灵脉就薄一点
        self.world.personal_impact(self.region, ling=-0.03)
        self._drag(0.03)
        if self.may_break():
            self._say("气机已满，可以冲关了 —— 也可能冲断经脉。")

    def _do_break(self, _=None):
        if not self.may_break():
            self._say("修为不够，硬冲是找死。")
            return
        if self.tier >= len(self.realms):
            self._say("已到尽头，再往上，传说里才有路。")
            return
        base = self.realm.i("突破")
        p = base + self.wisdom / 4.0 - self.hp_hurt / 3.0
        p = max(5.0, min(97.0, p))
        self._months(1)
        roll = self.rng.random() * 100
        if roll < p:
            self.tier += 1
            self.progress = 0
            self._say("冲关成功！境界进至 %s（寿元上限 %d）。" % (self.realm.name, self.life_limit))
            self.fame += 6
            self.world.personal_impact(self.region, danger=0.5)
        elif roll < p + 18:
            self.progress *= 0.25
            self.hp_hurt = min(100, self.hp_hurt + self.rng.randint(8, 18))
            self._say("差一线。气散了大半，伤 %d。" % self.hp_hurt)
        else:
            self.progress = 0
            self.hp_hurt = min(100, self.hp_hurt + self.rng.randint(22, 40))
            self._say("走火入魔。经脉里像有火在烧，伤 %d。" % self.hp_hurt)
            if self.hp_hurt >= 100:
                self._die("走火入魔")

    def _do_explore(self, _=None):
        r = self.region
        self._months(1)
        self._say("在%s转了一月。" % r.name)
        self._roll_event()

    def _roll_event(self):
        if self.pending_choice:
            return
        t = self.tables["事件"]
        pool = [e for e in t.rows
                if e.i("最低阶") <= self.tier <= e.i("最高阶")]
        if not pool:
            return
        total = sum(e.i("权重") for e in pool)
        x = self.rng.uniform(0, total)
        acc = 0
        ev = pool[-1]
        for e in pool:
            acc += e.i("权重")
            if x <= acc:
                ev = e
                break
        text = ev.s("文本").replace("%地%", self.region.name)
        eff = ev.s("效果")
        if ":" in eff and "|" in eff:
            opts = []
            for part in eff.split("|"):
                if ":" not in part:
                    continue
                k, v = part.split(":", 1)
                opts.append((k.strip(), v.strip()))
            self._say(text)
            self.pending_choice = {"event": ev.name, "opts": opts}
            self._say("（要选：%s）" % " / ".join(k for k, _ in opts))
            return
        self._say(text)
        self._apply(eff)

    def _do_gather(self, _=None):
        r = self.region
        self._months(1)
        gain = int((10 + r.ling * 0.9) * self.rng.uniform(0.6, 1.4))
        self.stones += gain
        self._say("挖了一月，得灵石 %d（共 %d）。" % (gain, self.stones))
        # 采药是取，取就要付：灵脉被掏，地方越挖越薄
        self.world.personal_impact(r, ling=-0.12)
        self._drag(0.12)
        if self.rng.random() < r.danger / 110.0:
            foe = self._spawn_npc(r.name, hostile=True)
            theirs = (1 + foe.tier) * 1.1 * self.rng.uniform(0.7, 1.3)
            if self.combat >= theirs:
                dmg = self.rng.randint(4, 14)
                self.hp_hurt = min(100, self.hp_hurt + dmg)
                self._say("回程撞上一头%s，你把它宰了，伤 %d。山里安静了些。"
                          % (self.rng.choice(["青狼", "赤睛兽", "瘦蛟", "山魈"]), dmg))
                self.world.personal_impact(r, danger=-1.6)
                self.impacts += 1
            else:
                dmg = self.rng.randint(14, 30)
                self.hp_hurt = min(100, self.hp_hurt + dmg)
                self.stones = int(self.stones * 0.75)
                self._say("回程遇上%s，你拖着伤跑回来，伤 %d，钱掉了些。"
                          % (self.rng.choice(["一头青狼", "两个劫修", "乱兵"]), dmg))
                if self.hp_hurt >= 100:
                    self._die("采药遇袭")

    def _do_trade(self, target=None):
        r = self.region
        p = self.world.price_index(r)
        self._months(1)
        cut = r.chaos > 0.35 or r.danger > 55
        if cut and target != "卖":
            self._say("街口没有行商 —— 商队早跑了。柜上只剩陈年的药渣，掌柜的说等路通了再来。")
            return
        if target == "卖":
            gain = int(60 * p)
            self.stones += gain
            self._say("把存货卖了，得灵石 %d（物价指数 %.2f）。" % (gain, p))
        else:
            cost = int(80 * p)
            if self.stones < cost:
                self._say("丹药要 %d 石，你只有 %d，掌柜的笑着摇头。" % (cost, self.stones))
                return
            self.stones -= cost
            self.progress += 60
            self._say("买了一枚养气丹，修为 +60，花灵石 %d。" % cost)
        self.world.personal_impact(r, wealth=-10 if target != "卖" else 10,
                                   faction=r.owner)

    def _do_befriend(self, _=None):
        self._months(1)
        n = self._spawn_npc(self.region.name)
        n.rel += 15
        self._say("在%s结识了 %s（%s），关系 %d。" % (self.region.name, n.name, n.faction, n.rel))

    def _do_fight(self, target=None):
        """没有理由，就没有争斗。先算理由，再动手。"""
        srcs = self.conflict_sources()
        if not srcs:
            self._months(1)
            self._say("你想动手。站在那儿想了半天，一条理由都想不出来，转身走了。")
            return
        src = max(srcs, key=lambda s: s["w"] * self.rng.uniform(0.6, 1.4))
        foe = src["target"]
        self._say("你找上了 %s。由头：%s。" % (foe.name, src["name"]))
        self._say(src["text"])
        self.fight_sources[src["name"]] = self.fight_sources.get(src["name"], 0) + 1
        self._months(1)
        my = self.combat * (1.0 + src["bonus"])
        his = (1 + foe.tier) * 1.1 * self.rng.uniform(0.7, 1.3)
        kind = src["src"]
        if my >= his:
            self.hp_hurt = min(100, self.hp_hurt + self.rng.randint(4, 14))
            loot = self.rng.randint(40, 120)
            self.stones += loot
            self.kills += 1
            if kind in ("守护", "报复"):
                self.fame += 6
                self._say("你赢了，夺灵石 %d，伤 %d。围上来的人散了，%s 看着你，没说话。"
                          % (loot, self.hp_hurt, foe.name))
            else:
                self.fame -= 3
                self._say("你赢了，夺灵石 %d，伤 %d。没人看见，但这一带会有人打听。"
                          % (loot, self.hp_hurt))
            self.world.personal_impact(self.region, danger=0.6,
                                       faction=foe.faction, power=-1.2,
                                       chaos=0.05)
            self.impacts += 1
            foe.alive = False
            if foe.faction not in self.enemies:
                self.enemies.append(foe.faction)
        else:
            self.hp_hurt = min(100, self.hp_hurt + self.rng.randint(18, 36))
            self.stones = int(self.stones * 0.7)
            self._say("你败了，伤 %d，钱被搜走一半。%s 走的时候说，这事没完。"
                      % (self.hp_hurt, foe.name))
            if foe.faction not in self.enemies:
                self.enemies.append(foe.faction)
            if self.hp_hurt >= 100:
                self._die("争斗身死")

    def _do_close(self, _=None):
        months = 6
        self.closed_until = self.world.month_no + months
        rate = (self.root.f("倍率") * (self.region.ling / 50.0)
                * self.world.lunar * (1 + self.wisdom / 100.0) * 10)
        self._months(months)
        self.progress += rate * 4.2
        self.world.personal_impact(self.region, ling=-0.03 * months)
        self._drag(0.03 * months)
        self._say("闭关六月，修为 +%d（%d/%d）。" % (int(rate * 4.2), int(self.progress), int(self.need())))
        self._say(self.rng.choice([
            "出关时，门口的草已经长到膝盖。",
            "出关时，你瘦了一圈，储物袋也见了底。",
            "出关时，屋里落了一层灰，窗纸被风撕开一道口子。",
            "出关时，山下传来消息，说这半年死了不少人。",
            "出关时，你先蹲在门口看了很久的天，才想起要说话。",
        ]))

    def _do_move(self, target=None):
        names = [n for n in self.world.regions if n != self.region.name]
        dst = target if target in names else self.rng.choice(names)
        self._months(2)
        self.region = self.world.regions[dst]
        self._say("跋涉两月，到了%s（灵脉%.0f，危险%.0f，属%s）。"
                  % (dst, self.region.ling, self.region.danger, self.region.owner))

    def _do_rest(self, _=None):
        before = self.hp_hurt
        self._months(1)
        self.hp_hurt = max(0, self.hp_hurt - 12)
        self._say("静养一月，伤 %d → %d。" % (before, self.hp_hurt))

    # ---------------- 效果 ----------------
    def _apply(self, eff: str):
        if not eff:
            return
        for tok in eff.split(";"):
            tok = tok.strip()
            if not tok or ":" in tok:
                continue
            for k in ("灵石", "修为", "伤", "名声", "悟性", "寿元", "危险", "人口", "关系"):
                if tok.startswith(k):
                    try:
                        v = float(tok[len(k):])
                    except ValueError:
                        continue
                    self._apply_one(k, v)
                    break

    def _apply_one(self, k: str, v: float):
        if k == "灵石":
            self.stones = max(0, int(self.stones + v))
        elif k == "修为":
            self.progress = max(0.0, self.progress + v)
        elif k == "伤":
            self.hp_hurt = max(0, min(100, int(self.hp_hurt + v)))
            if self.hp_hurt >= 100:
                self._die("伤重不治")
        elif k == "名声":
            self.fame = max(-100, min(100, int(self.fame + v)))
        elif k == "悟性":
            self.wisdom = max(1, int(self.wisdom + v))
        elif k == "寿元":
            self.age = max(0, int(self.age - v))
        elif k == "危险":
            self.world.personal_impact(self.region, danger=v)
            self.impacts += 1
        elif k == "人口":
            self.world.personal_impact(self.region, pop=v)
            self.impacts += 1
        elif k == "关系":
            near = None
            for n in self.npcs.values():
                if n.alive and n.where == self.region.name:
                    near = n
                    break
            if near is None:
                near = self._spawn_npc(self.region.name)
            near.rel = max(-100, min(100, near.rel + int(v)))
            near.memory.append("第%d月，%s" % (self.world.month_no,
                                              "你对我不错" if v > 0 else "你欠我一笔"))

    def resolve_choice(self, idx: int):
        self.log = []           # 不清会把上一步的行动重播一遍
        pc = self.pending_choice
        self.pending_choice = None
        if not pc:
            return ["（没有待选的事）"]
        k, v = pc["opts"][min(idx, len(pc["opts"]) - 1)]
        self._say("你选了：%s。" % k)
        self._apply(v)
        # 选完得有个下文，否则就是"点了按钮没反应"
        after = {
            "去": ["三个月后你回来了：鞋底磨穿，掌心多一道新疤，袋子里有东西。",
                   "三个月后你回来了。同行十一个人，回来七个，没人愿意说起路上。",
                   "三个月后你回来了，比走的时候沉默。差事办成了，账也结了。"],
            "推": ["你把令牌推回去。名单换了别人，那人的名字你后来没再听过。",
                   "你推了。执事看了你一眼，什么也没说，把名字划掉了。",
                   "你推了。往后一个月，宗门里有人见了你不打招呼。"],
            "给": ["你把灵石数出去。对方收得利落，临走还说了句客气话。",
                   "你把袋子递过去，那人掂了掂，笑着走了，没再看你一眼。"],
            "打": ["你动了手。事情了结得很快，只是往后这条路上多了几双眼睛。",
                   "你动了手。赢也好，输也好，这一带的规矩你算是记住了。"],
            "顶": ["你站了出来。长老看了你很久，最后只是让你回去。",
                   "你顶了。同门没道谢，只是那天之后，见你就绕着走。"],
            "说": ["你说了实话。屋里安静了一瞬，有人低头，有人看你。",
                   "你说了。长老没说话，事情却记在了账上。"],
            "救": ["你把人背了回去。他活了下来，欠你一条命。",
                   "你救了。他记住了你的脸，这比名声牢靠。"],
            "帮": ["你帮了。对方千恩万谢，你摆摆手，心里却轻了一点。"],
            "抢": ["你抢了。东西到手很快，只是手心里一直粘着。",
                   "你抢了。没人看见，但你走的时候，总觉得背后有人。"],
            "取": ["你取走了。没人知道，除了你自己。"],
            "留": ["你让他留下了。半夜你醒过一次，听见他在外屋翻身。",
                   "你留下了他。第二天他走得很早，锅里有剩饭。"],
            "赶": ["你把他赶走了。他走的时候没回头，你关上门，插好了闩。"],
            "借": ["你把灵石借了出去。他数了两遍，说一定还。"],
            "不理": ["你没理。那人后来自己走了，孩子哭了一路。"],
            "不管": ["你没去。三天后樵夫被抬了回来，脚上还缠着绳。"],
            "陪": ["你把钱赔了。那人收了钱，事情就算了了，但眼神还在。"],
        }.get(k) or []
        if after:
            self._say(self.rng.choice(after))
        if pc.get("errand") and k in ("去", "顶"):
            self._months(3)
        if k in ("救", "帮", "扶"):
            self.helped += 1
            self.world.personal_impact(self.region, pop=20)
            self.impacts += 1
        elif k in ("抢", "取"):
            self.fame -= 4
            self.world.personal_impact(self.region, danger=0.3, chaos=0.03)
            self.impacts += 1
        elif k in ("斗", "打"):
            self.hp_hurt = min(100, self.hp_hurt + 6)
        return self.log

    # ---------------- NPC ----------------
    def _spawn_npc(self, where: str, faction: Optional[str] = None,
                   hostile: bool = False) -> NPC:
        w = self.world
        if faction is None:
            fs = [n for n in w.factions if w.faction_regions(n)]
            faction = w.regions[where].owner if w.regions[where].owner in w.factions else self.rng.choice(fs)
        if faction not in w.factions:
            faction = self.rng.choice(list(w.factions))
        name = self._gen_name()
        while name in self.npcs:
            name = self._gen_name()
        tier = max(1, min(8, self.tier + self.rng.randint(-1, 2)))
        n = NPC(name, faction, tier, 0 if not hostile else -20, where)
        self.npcs[name] = n
        return n

    def _die(self, why: str):
        if self.dead:
            return
        self.dead = True
        self.death_reason = why
        self._say("你死了。%s。" % why)
        self.world.chronicle.append("%s，%s 卒于%s，%s。"
                                    % (self.world.date_text(), self.name,
                                       self.region.name, why))

    # ---------------- 自动行动（压力测试用） ----------------
    def auto_step(self):
        """自动跑的人也得像个活人：会怕、会算计、会搬去灵气厚的地方。
        以前它只会原地修炼 —— 那就是"传统模拟经营"的病：刷条，不做决定。"""
        if self.dead or self.pending_choice:
            return
        r = self.region
        # 1) 快死了先保命
        if self.hp_hurt > 55:
            self.act("养伤")
            return
        # 2) 该冲关了
        if self.may_break():
            if self.hp_hurt > 30:
                return self.act("养伤")
            return self.act("突破")
        # 3) 穷得动不了：先看有没有动手的理由 —— 有就去抢，没有就去干活
        #    粮贵的时候，"穷"的门槛跟着抬：一斤米涨了，你的钱就不算钱了
        poor = 50.0 * (1.0 + max(0.0, r.press - 1.0) * 2.0)
        if self.stones < poor:
            srcs = self.conflict_sources() if self.hp_hurt < 25 else []
            if srcs and self.rng.random() < 0.45:
                return self.act("争斗")
            return self.act("采药")
        # 3.5) 心里有火，且身上没伤：动手
        if self.hp_hurt < 30 and self.rng.random() < 0.10:
            if self.conflict_sources():
                return self.act("争斗")
        # 4) 待的地方不对：危险太高、灵脉太薄，就搬
        if (r.danger > 50 and self.tier < 4) or r.ling < 28 or r.chaos > 0.5:
            best = None
            for x in self.world.regions.values():
                if x.name == r.name:
                    continue
                if x.danger > 45:
                    continue
                score = x.ling - x.danger * 0.6
                if self.tier < 3 and x.danger > 32:
                    score -= 25
                if best is None or score > best[0]:
                    best = (score, x.name)
            if best and self.rng.random() < 0.55:
                self.act("迁移", best[1])
                return
        # 5) 有仇家且打不过：躲
        if self.enemies and self.combat < 4 and self.rng.random() < 0.3:
            return self.act("养伤")
        # 6) 长修
        if self.rng.random() < 0.32:
            return self.act("闭关")
        if self.rng.random() < 0.18:
            return self.act("探索")
        if self.rng.random() < 0.12:
            return self.act("交易")
        if self.rng.random() < 0.10:
            return self.act("结交")
        return self.act("修炼")

    # ---------------- 摘要 ----------------
    def card(self) -> str:
        return ("%s ｜ %s ｜ %s ｜ %d岁/%d ｜ 灵石%d ｜ 名声%d ｜ 伤%d"
                % (self.name, self.root.name, self.realm.name, self.age,
                   self.life_limit, self.stones, self.fame, self.hp_hurt))