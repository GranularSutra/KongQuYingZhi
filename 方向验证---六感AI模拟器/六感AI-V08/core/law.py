# -*- coding: utf-8 -*-
"""法则：不跟你商量的那些东西。

法则不产生行为。它只做两件事：

    划边界 —— 这件事做了要付代价（抢，要跑得掉；杀，会结仇）
    定期限 —— 这件事等不到（寿元、季节、狼）

所以法则在代码里不是"事件生成器"，是**给每一个行为算代价和许可**。
V6 之前，这个"许可"是我手填的一串数（license）。现在它由这里算出来。

两类必须分开：
    自然法则 —— 谈不了。地就这么多，粮会烂，人会老。
    人间法则 —— 能谈，谈崩了流血。门规、追捕、境压、市价。
自然法则改了世界就换了个世界；人间法则改了只是换了一拨人。所以两类不能混。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from tables import load_tables   # noqa: E402


class Law:
    def __init__(self, rules, enabled=True):
        self.on = enabled
        self.r = {x.name or x.s("法则"): x for x in rules}
        self.追捕 = 0.55 if enabled else 0.0
        self.罚没 = 0.50 if enabled else 0.0
        self.境压 = 2 if enabled else 999

    # ---------- 自然 ----------
    def land(self, cap, soil, enabled=True):
        """地力：草木是分母。草被啃光，同样的地打不出同样的粮。"""
        if not self.on:
            return cap                    # 关了法则，地就没有上限
        return cap * (0.45 + 0.55 * soil)

    def spoil_rate(self):
        return 0.006 if self.on else 0.0

    def lifespan(self, stage=0):
        if not self.on:
            return 10 ** 6
        return [60, 90, 140][min(stage, 2)]

    # ---------- 人间 ----------
    def raid_cost(self, target_owner, my_owner):
        """抢一趟要付什么。返回 (许可, 代价说明)。"""
        if not self.on:
            return 1.0, "无法则：抢了没人管"
        if target_owner == my_owner and my_owner != "散":
            # 同门/同村：门规比王法还硬
            return 0.08, "同门相残，逐出"
        return 0.62, "抢完了还得跑得掉（追捕 %.0f%%）" % (self.追捕 * 100)

    def can_defy(self, my_stage, his_stage):
        """境界差两阶以上，弱者不能反抗。"""
        if not self.on:
            return True
        return (his_stage - my_stage) < self.境压

    def hunt(self, seed):
        """抢完之后，有没有被追上。"""
        if not self.on:
            return False
        return seed < self.追捕


def load_law(folder, enabled=True):
    t = load_tables(folder)
    return Law(t["法则"].rows, enabled=enabled)


if __name__ == "__main__":
    folder = os.path.join(HERE, "..", "defs")
    law = load_law(folder)
    print("承载 30000、草木 0.30 的地，能养多少人：%d" % law.land(30000, 0.30))
    print("抢外村：", law.raid_cost("丹霞", "青牛村"))
    print("抢同门：", law.raid_cost("丹霞", "丹霞"))
    print("凡人能活 %d 岁，练气 %d 岁" % (law.lifespan(0), law.lifespan(1)))
    law.on = False
    print("关掉法则：能养 %d 人，抢外村 %s，能活 %d 岁"
          % (law.land(30000, 0.30), law.raid_cost("丹霞", "青牛村")[1], law.lifespan()))