# -*- coding: utf-8 -*-
"""记忆：一张二维的、会暗下去的图。

不是日志。日志是"发生过什么"，记忆是"我现在还记得多少"。

坐标：
    x = 社会距离   0 是自己，1 是陌生人。越近的越亮。
    y = 利害      -1 是大害，+1 是大利。越极端的越亮。
亮度 = 记忆本身。同一件事，放在 (0.1, -0.9) 能记一辈子；
        放在 (0.8, 0.05) 三个月就没了。

**时间不是轴，是隐藏因子。**
它在亮度里，不在坐标里。所以"十年前的事"和"上个月的事"
可以落在同一个点上 —— 一个亮，一个暗。人的脑子就是这样放的。

亮度公式：
    bright = 情感 × 0.5^(距今月数 / 半衰期) × (1 + 0.35·log2(1+点亮次数))

    半衰期因人而异（3~36 个月）。记仇的人半衰期长，健忘的人短。
    点亮次数：被重新提起一次就 +1。—— 反复被说的事，烂在脑子里。

灰区（0.15 以下）：
    想不起来了，但痕迹还在。强刺激能重新点亮。
    这就是"我好像听谁说过"。

联想：
    一个点亮起来的点，会把它半径 r 内的邻居也点亮一点。
    所以"想起他抢过我"会顺带想起"他那个瘸腿的弟弟"。
"""
import math


GRAY = 0.15          # 灰区阈值
SPILL_R = 0.28       # 联想半径
SPILL = 0.22         # 联想溢出系数


class Mem:
    __slots__ = ("what", "x", "y", "feeling", "hits", "last", "born")

    def __init__(self, what, x, y, feeling, month, hits=0):
        self.what = what
        self.x = x                # 社会距离 0~1
        self.y = y                # 利害 -1~1
        self.feeling = feeling    # 这件事本身多重（0~1），一次刻痕的深浅
        self.hits = hits          # 被点亮过几次
        self.last = month         # 最后一次点亮
        self.born = month

    def bright(self, now, half):
        age = max(0, now - self.last)
        decay = 0.5 ** (age / max(1.0, half))
        boost = 1.0 + 0.25 * math.log2(1 + self.hits)
        return max(0.0, min(1.0, self.feeling * decay * boost))

    def touch(self, now, fidelity=0.7):
        """被重新提起。

        不是原样复原 —— 是**重新刻一遍**。刻得比原来浅一点：
        梗概记得更牢（次数 +1，亮度回升），细节更模糊（feeling 打折）。
        所以记了三十年的仇，一提起来还是火，但已经说不清那天是几月。
        """
        self.feeling *= fidelity
        self.hits += 1
        self.last = now

    def __repr__(self):
        return "<Mem %s hits=%d>" % (self.what, self.hits)


class Memory:
    """一个人的记忆图。半衰期由人格给。"""

    def __init__(self, half=12.0):
        self.half = half          # 半衰期（月）
        self.items = []

    def put(self, what, x, y, feeling, month):
        m = Mem(what, x, y, feeling, month)
        self.items.append(m)
        return m

    def find(self, key):
        return [m for m in self.items if key in m.what]

    def light(self, key, now):
        """被提起。重新点亮，并让邻近的点也亮一点（联想）。"""
        hits = self.find(key)
        for m in hits:
            m.touch(now)
        lit = []
        for m in hits:
            for n in self.items:
                if n is m:
                    continue
                d = math.hypot(n.x - m.x, n.y - m.y)
                if d < SPILL_R and n.bright(now, self.half) > 0:
                    n.feeling = min(1.0, n.feeling + SPILL * 0.1)
                    n.last = now
                    lit.append(n)
        return hits

    def recall(self, now, x0=0.0, x1=1.0, y0=-1.0, y1=1.0, floor=GRAY):
        """注意力区间：只捞出区间内、还亮着的。"""
        out = []
        for m in self.items:
            if not (x0 <= m.x <= x1 and y0 <= m.y <= y1):
                continue
            b = m.bright(now, self.half)
            if b >= floor:
                out.append((b, m))
        out.sort(key=lambda t: -t[0])
        return out

    def gray(self, now):
        """灰区：想不起来，但还在。"""
        return [m for m in self.items
                if 0.02 < m.bright(now, self.half) < GRAY]

    def state(self, now):
        return {"总数": len(self.items),
                "亮着": len(self.recall(now)),
                "灰区": len(self.gray(now)),
                "最亮": round(max([m.bright(now, self.half) for m in self.items] or [0]), 3)}


if __name__ == "__main__":
    mem = Memory(half=18)
    mem.put("白石镇抢了枯骨原，死了三百人", 0.55, -0.92, 0.95, month=1)
    mem.put("那天在集上买过一双草鞋", 0.80, 0.02, 0.20, month=1)
    print("一个半衰期 18 个月的人：")
    for t in (1, 6, 12, 24, 36, 60):
        b1 = mem.items[0].bright(t, mem.half)
        b2 = mem.items[1].bright(t, mem.half)
        print("  %2d 个月后：血仇 %.3f ｜ 草鞋 %.3f" % (t, b1, b2))
    print()
    print("第 60 个月（血仇 %.3f，已在灰区）：" % mem.items[0].bright(60, mem.half),
          "有人再提一次 ——")
    mem.light("抢了枯骨原", 60)
    b = mem.items[0].bright(60, mem.half)
    print("  重新点亮后：情绪 %.3f（细节只剩 %.2f 分，原来 0.95）"
          % (b, mem.items[0].feeling))
    print("  联想：草鞋也被带亮到 %.3f" % mem.items[1].bright(60, mem.half))