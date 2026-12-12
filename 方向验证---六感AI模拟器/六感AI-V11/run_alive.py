# -*- coding: utf-8 -*-
"""看一个人怎么过半个月。

    py -3.15 run_alive.py                     跑 24 拍（一年）
    py -3.15 run_alive.py --ticks 48          跑两年
    py -3.15 run_alive.py --trace 周根        盯一个人，拍一拍打归因单
    py -3.15 run_alive.py --seed 11           换一批人

这个脚本只做装配，不含任何世界常数。
人数、口粮、工价、门禁概率，全在 data/56~59 四张表里。
"""

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
for sub in ("core", "geo", "society", "plugins"):
    p = os.path.join(ROOT, sub)
    if p not in sys.path:
        sys.path.insert(0, p)

from sim import load_all                                   # noqa: E402
from plugin import Ctx                                     # noqa: E402
from matterbook import load_book                            # noqa: E402
from terrain import load_geo                                # noqa: E402
from world import load_world                                # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "plugins"))
import importlib.util                                       # noqa: E402

spec = importlib.util.spec_from_file_location(
    "alive_plugin", os.path.join(ROOT, "plugins", "alive.py"))
alive_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(alive_mod)
Alive = alive_mod.Alive


def arg(name, default=None, cast=str):
    if name in sys.argv:
        i = sys.argv.index(name)
        if i + 1 < len(sys.argv):
            return cast(sys.argv[i + 1])
    return default


def main():
    ld = load_all()
    book, _ = load_book(os.path.join(ROOT, "defs"))
    geo, _ = load_geo(os.path.join(ROOT, "defs"))
    w = load_world(os.path.join(ROOT, "defs"))

    a = Alive()
    a.seed = arg("--seed", 7, int)
    a.ticks = arg("--ticks", 24, int)
    a.trace = arg("--trace", None)

    print("=" * 78)
    print("  六感AI · 活着（一拍半个月）")
    print("  种子 %d ｜ %d 拍 ｜ 表 %d 张" % (a.seed, a.ticks, len(ld.t)))
    print("=" * 78)

    ctx = Ctx(ld, w, book, geo)
    a.prepare(ctx)
    a.run(ctx)


if __name__ == "__main__":
    main()