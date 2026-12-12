# -*- coding: utf-8 -*-
"""双视角渲染：同一回合，上头是你能感到的，下头是真实发生的。"""


def bar(s: str, ch: str = "─", width: int = 62) -> str:
    return s + ch * max(0, width - len(s))


def person_block(p) -> str:
    s = p.sense()
    r = s["region"]
    out = []
    out.append(bar("【你】"))
    out.append("  %s ｜ %s ｜ %d岁/%d ｜ %s ｜ 灵石 %d ｜ 名声 %+d ｜ 伤 %d"
               % (p.name, p.root.name, p.age, p.life_limit, p.realm.name,
                  p.stones, p.fame, p.hp_hurt))
    out.append("  眼前：%s —— 灵脉 %.0f，危险 %.0f，归 %s，米价 ×%.2f，%.2f 人一份粮"
               % (r.name, r.ling, r.danger, r.owner, s["price"], s["press"]))
    if s["npcs"]:
        out.append("  人：" + "；".join("%s（%s，%s，关系%+d）"
                   % (n.name, n.faction, p.realms[min(n.tier, 10) - 1].name, n.rel)
                   for n in s["npcs"][:3]))
    for m in s["rumors"][-4:]:
        out.append("  %s：%s" % (m["how"], m["text"]))
    out.append("  我想要的：" + p.want())
    if s.get("conflicts"):
        out.append("  能动手的理由：" + "、".join(s["conflicts"]))
    for x in s["pressure"]:
        out.append("  压着：" + x)
    return "\n".join(out)


def world_block(w) -> str:
    out = [bar("【世】")]
    pop = w.total_pop() / 10000.0
    out.append("  %s ｜ 天下人口 %.2f 万 ｜ 灵气潮汐 ×%.2f ｜ 本局战事 %d 场"
               % (w.date_text(), pop, w.lunar, w.wars))
    parts = []
    for name, f in w.factions.items():
        land = w.faction_regions(name)
        parts.append("%s %s 战力%.0f %d地" % (name, f["道"], w.power(name), len(land)))
    out.append("  势力：" + " ｜ ".join(parts))
    if w.chronicle:
        out.append("  大势：" + w.chronicle[-1])
    return "\n".join(out)


def month_block(p) -> str:
    return person_block(p) + "\n" + world_block(p.world)


def world_report(w, limit: int = 12) -> str:
    out = ["【世界编年史】—— 它不关心你"]
    for line in w.chronicle[-limit:]:
        out.append("  · " + line)
    return "\n".join(out)


def reconcile(p) -> str:
    """对账：世界发生了什么，你听说了几件，你做的事实改了多少世界数字。"""
    w = p.world
    total = len(w.rumors)
    seen = sum(1 for r in w.rumors if r.get("seen"))
    misled = sum(1 for r in w.rumors if r.get("seen") and r["cred"] < 0.6)
    out = ["【对账】"]
    out.append("  世界传出消息 %d 条，你听说了 %d 条（其中 %d 条是道听途说）" %
               (total, seen, misled))
    out.append("  世界大事 %d 件（编年史）" % len(w.chronicle))
    out.append("  你做了 %d 件事，其中 %d 件真的改写了世界数字"
               % (sum(p.actions_taken.values()), p.impacts))
    if p.dead:
        out.append("  结局：%s，%d岁，%s，名声%+d，杀人%d，救人%d，仇家%d"
                   % (p.death_reason, p.age, p.realm.name, p.fame,
                      p.kills, p.helped, len(p.enemies)))
    else:
        out.append("  结局：%d岁，%s，名声%+d，杀人%d，救人%d，仇家%d"
                   % (p.age, p.realm.name, p.fame, p.kills, p.helped, len(p.enemies)))
    return "\n".join(out)