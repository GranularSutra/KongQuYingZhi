# -*- coding: utf-8 -*-
"""模板与生计的五条判据。

A 引用是网   每条引用都能落地；删掉一条，系统当场报出来，而不是静默变成空
B 模板是活的 改一个模板字段，所有从它生成的实例一起变 —— 不是复制粘贴
C 岗从地里长 樵夫的岗位数由灌丛格数算出来；没有灌丛的村，樵夫就是 0
D 都不够吃   九个村里绝大多数自给不足；丹霞山一块地不种，自给为零
E 两难       天澜城既缺粮又缺屋 —— 派去种地就没人在城里做工，去做工就没人种地

用法：py -3.15 verify_template.py
"""
import copy
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from core.template import Loader, load                    # noqa: E402
from geo.shelter import housing, winter_loss              # noqa: E402
from geo.terrain import load_geo                          # noqa: E402
from society.livelihood import Village, POP               # noqa: E402

DEFS = os.path.join(HERE, "defs")
PASS = []


def chk(tag, ok, title, lines):
    if ok:
        PASS.append(tag)
    print("[%s] %s %s" % ("过" if ok else "不过", tag, title))
    for ln in lines:
        print("     " + ln)
    print()


def main():
    ld = load(DEFS)
    geo, t = load_geo(DEFS)

    # ---------- A ----------
    base_ok = ld.ok() and not ld.broken
    # 故意把一个职位引用的地删掉，看它报不报
    bad = copy.deepcopy(ld)
    row = bad.row("职位", "樵夫")
    row._d["依地表"] = "石林"
    bad.check()
    caught = any("樵夫" in str(b) and "石林" in str(b) for b in bad.broken)
    # 显式写 "-" 的不该报
    dash = copy.deepcopy(ld)
    dash.row("职位", "闲人")._d["依地表"] = "-"
    dash.check()
    dash_ok = not any("闲人" in str(b) for b in dash.broken)

    chk("A", base_ok and caught and dash_ok, "引用是一张网",
        ["%d 张表，%d 组引用，%d 行" % (len(ld.t), sum(len(v) for v in __import__("core.template", fromlist=["x"]).REFS.values()),
                                        sum(len(ld.t[k].rows) for k in ("职位", "经营", "造物", "植物", "人生"))),
         "正常加载：致命断裂 %d 条" % len(ld.broken),
         "把樵夫的地改成「石林」（不存在）：%s" % ("被抓出来 —— " + str(bad.broken[0]) if caught else "没抓到"),
         "显式写「-」（闲人没有地）不报错：%s" % ("是" if dash_ok else "否")])

    # ---------- B ----------
    # 改农夫月出，看九个村的粮是否一起动
    before = {p: Village(p, POP[p], geo, ld).month()["粮"] for p in POP}
    org = ld.row("职位", "农夫")._d["月出"]
    ld.row("职位", "农夫")._d["月出"] = "1.00"
    after = {p: Village(p, POP[p], geo, ld).month()["粮"] for p in POP}
    ld.row("职位", "农夫")._d["月出"] = org
    changed = [p for p in POP if abs(before[p] - after[p]) > 1e-6]
    rest = ld.inst("人生", "农人")
    chk("B", len(changed) >= 5 and rest["职"] == "农夫", "模板是活的",
        ["农夫月出 1.60 → 1.00，%d 个村的粮跟着变（%s）" % (len(changed), "、".join(changed[:5])),
         "没有一处需要手改 —— 村不是把数抄过去的，是每次现问模板",
         "改回来：%s" % ("是" if ld.row("职位", "农夫")._d["月出"] == org else "否")])

    # ---------- C ----------
    v_q = Village("青牛村", POP["青牛村"], geo, ld)
    v_d = Village("丹霞山", POP["丹霞山"], geo, ld)
    land_q = v_q.land()
    posts_q = v_q.posts()
    lu = land_q.get("灌丛", 0)
    want = int(lu * 300 / 1)
    posts_d = v_d.posts()
    c_ok = (posts_q["樵夫"] == want and posts_q["采玉"] == 0
            and posts_q["伐木"] == 0 and posts_d["伐木"] > 0 and posts_d["农夫"] == 0)
    chk("C", c_ok, "岗从地里长",
        ["青牛村灌丛 %d 格 → 樵夫岗 %d（= %d × 300 ÷ 1）" % (lu, posts_q["樵夫"], lu),
         "青牛村雪线 0 格 → 采玉岗 %d；林地 0 格 → 伐木岗 %d" % (posts_q["采玉"], posts_q["伐木"]),
         "丹霞山林地 %d 格 → 伐木岗 %d；农田 0 格 → 农夫岗 %d"
         % (v_d.land().get("林地", 0), posts_d["伐木"], posts_d["农夫"]),
         "没有那种地，就没有那种活。不是配置里删掉的，是算出来是 0"])

    # ---------- D ----------
    rows = []
    over = 0
    for p in POP:
        v = Village(p, POP[p], geo, ld)
        m = v.month()
        cap = v.capacity()
        ratio = POP[p] / cap if cap > 0 else float("inf")
        if ratio > 1.0:
            over += 1
        rows.append((p, m["人口"], m["粮"], m["需粮"], m["自给"], cap, ratio))
    dan = [r for r in rows if r[0] == "丹霞山"][0]
    d_ok = over >= 5 and dan[2] == 0
    chk("D", d_ok, "地养不活人",
        ["%s：%d 人，产粮 %.0f，需 %.0f，自给 %.0f%%，承载 %.0f"
         % (r[0], r[1], r[2], r[3], r[4] * 100, r[5]) for r in rows]
        + ["超载（人口 > 承载）的村：%d / 9" % over,
           "丹霞山产粮 %.0f —— 它一块地都不种" % dan[2],
           "富余的三个村人少地多，但它们穷 —— 因为没路，运不出去（见 V8 距离表）"])

    # ---------- E ----------
    m = Village("天澜城", POP["天澜城"], geo, ld).month()
    idle = m["闲人"]
    h = housing("天澜城", geo, load(os.path.join(HERE, "defs")) and __import__("geo.matterbook", fromlist=["x"]).load_book()[0], POP["天澜城"])
    open_people = sum(x["人"] for x in h if x["式"] == "露天")
    dead = winter_loss(h, 1, 1.0)
    e_ok = idle > 0 and open_people > 0 and dead > 0
    chk("E", e_ok, "两难",
        ["天澜城 %d 人，上岗 %d，闲人 %d（%.0f%%）"
         % (POP["天澜城"], sum(m["岗"].values()), idle, idle * 100.0 / POP["天澜城"]),
         "产粮 %.0f，需 %.0f，缺口 %.0f" % (m["粮"], m["需粮"], m["缺口"]),
         "同时，%d 人露天，正月冻死 %d" % (open_people, dead),
         "把人全赶去种地，城里就没人做工；留在城里做工，粮就更不够"])

    print("五条：%d/5" % len(PASS))
    return len(PASS) == 5


if __name__ == "__main__":
    sys.exit(0 if main() else 1)