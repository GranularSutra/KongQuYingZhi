# -*- coding: utf-8 -*-
"""gen_card：按七个标签编号拼一张人。

用法：
    python gen_card.py ID-01 FAM-19 TOWN-03 SOC-04 BD-14 HL-01 SK-01,SK-04
不给参数就随机取一组。

这是查表，不是计算。七次字典查找，O(1)。
"""
import csv, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = {
    "身份": "01_身份.csv", "家庭境况": "02_家庭境况.csv", "小镇情况": "03_小镇情况.csv",
    "社会情况": "04_社会情况.csv", "体貌": "05_体貌.csv", "康健": "06_康健.csv", "技能": "07_技能.csv",
}
DIMS = list(FILES.keys())


def load():
    lib = {}
    for dim, fn in FILES.items():
        with open(os.path.join(HERE, fn), encoding="utf-8-sig") as f:
            lib[dim] = {r["编号"]: r for r in csv.DictReader(f)}
    return lib


def conflicts(lib, picked):
    """只查两维，不做全局校验。规则来自 08_组合规则.json 的层间约束。"""
    id_, fam, town, soc, body, hl, sk = picked
    rules = [
        (id_.startswith(("ID-31", "ID-32", "ID-33")), fam in ("FAM-33", "FAM-18", "FAM-30"), "军籍须军户或外来户"),
        (id_ == "ID-26", fam == "FAM-34", "灶户须灶籍"),
        (id_ == "ID-46", fam in ("FAM-21", "FAM-30", "FAM-04"), "流民不得有产业"),
        (id_ in ("ID-47", "ID-48"), fam not in ("FAM-21", "FAM-16", "FAM-04"), "读书人家里得供得起"),
        (id_ in ("ID-44", "ID-45"), fam in ("FAM-04", "FAM-16", "FAM-21", "FAM-26", "FAM-32"), "妓乞不得有完整家庭"),
        (id_ == "ID-54", fam == "FAM-11", "赘婿须入赘"),
        (id_ == "ID-55", fam == "FAM-26", "守节须寡居"),
        (id_ in ("ID-22", "ID-23", "ID-28", "ID-31"), hl not in ("HL-03", "HL-06", "HL-10", "HL-24"), "重体力不得致残"),
        (hl in ("HL-09", "HL-08"), id_ not in ("ID-50", "ID-18", "ID-49"), "盲聋不得靠嘴靠眼"),
        (body == "BD-27", id_ not in ("ID-06", "ID-22", "ID-23", "ID-25"), "缠足不得为脚夫短工"),
        (soc == "SOC-08", hl != "HL-01", "疫年不得壮健"),
        (soc == "SOC-06", fam != "FAM-22", "灾年不得有薄田且壮健"),
    ]
    return [msg for trig, ok, msg in rules if trig and not ok]


def card(lib, picked):
    id_, fam, town, soc, body, hl, sk = picked
    skills = [s for s in sk.split(",") if s.strip()]
    d = {
        "身份": lib["身份"].get(id_, {}), "家庭境况": lib["家庭境况"].get(fam, {}),
        "小镇情况": lib["小镇情况"].get(town, {}), "社会情况": lib["社会情况"].get(soc, {}),
        "体貌": lib["体貌"].get(body, {}), "康健": lib["康健"].get(hl, {}),
    }
    missing = [k for k, v in d.items() if not v]
    if missing:
        return None, missing, []
    sk_rows = [lib["技能"].get(s.strip()) for s in skills]
    sk_rows = [r for r in sk_rows if r]

    drives = set()
    for r in list(d.values()) + sk_rows:
        for tok in (r.get("触发欲望组") or "").split():
            if tok and not tok.startswith("5.") and not tok.startswith("6."):
                drives.add(tok)

    return {
        "标签": {"身份": id_, "家庭": fam, "小镇": town, "社会": soc,
                 "体貌": body, "康健": hl, "技能": skills},
        "身份": d["身份"]["名称"], "处境": f'{d["家庭境况"]["名称"]}·{d["小镇情况"]["名称"]}·{d["社会情况"]["名称"]}',
        "身体": f'{d["体貌"]["名称"]}·{d["康健"]["名称"]}',
        "技能": [r["名称"] for r in sk_rows],
        "一句话": f'{d["身份"]["释义"]}；{d["家庭境况"]["释义"]}；{d["小镇情况"]["释义"]}；{d["社会情况"]["释义"]}',
        "主要欲望": sorted(drives),
        "能力": [r.get("能力标签", "") for r in list(d.values()) + sk_rows if r.get("能力标签")],
    }, None, conflicts(lib, picked)


def main():
    lib = load()
    if len(sys.argv) >= 8:
        picked = tuple(sys.argv[1:8])
        c, missing, bad = card(lib, picked)
    else:
        # 随机模式：撞上禁配就重取，最多 500 次
        for _ in range(500):
            picked = (
                random.choice(list(lib["身份"])), random.choice(list(lib["家庭境况"])),
                random.choice(list(lib["小镇情况"])), random.choice(list(lib["社会情况"])),
                random.choice(list(lib["体貌"])), random.choice(list(lib["康健"])),
                ",".join(random.sample(list(lib["技能"]), 2)),
            )
            c, missing, bad = card(lib, picked)
            if not bad and not missing:
                break
    if missing:
        print("标签不存在：" + "、".join(missing)); return
    print(f'身份    {c["身份"]}')
    print(f'处境    {c["处境"]}')
    print(f'身体    {c["身体"]}')
    print(f'技能    {"、".join(c["技能"])}')
    print(f'一句话  {c["一句话"]}')
    print(f'欲望    {" ".join(c["主要欲望"])}')
    print(f'能力    {" ".join([x for x in c["能力"] if x])}')
    print(f'标签    {" / ".join(picked)}')
    if bad:
        print("\n⚠ 违反约束：" + "；".join(bad))
    else:
        print("\n约束检查通过。")


if __name__ == "__main__":
    main()