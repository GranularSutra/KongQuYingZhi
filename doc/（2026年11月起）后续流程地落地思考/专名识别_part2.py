# -*- coding: utf-8 -*-
"""
玄幻专名识别 v7 —— 句子指纹分册驱动
13种指纹归8册：修炼/斗技/称呼/身份/地域/势力/器物/处所
每条指纹 = 骨架(动词+前后字) + 槽位，命中即整锁槽内连续汉字块
"""
import re, math
from collections import Counter
from dataclasses import dataclass, field
from typing import List, Tuple

CJK = r"[\u4e00-\u9fa5]"
SURNAMES = set("赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜戚谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳酆鲍史唐费廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元卜顾孟平黄和穆萧尹姚邵湛汪祁毛禹狄米贝明臧计伏成戴谈宋茅庞熊纪舒屈项祝董梁杜阮蓝闵席季麻强贾路娄危江童颜郭梅盛林刁钟徐邱骆高夏蔡田樊胡凌霍虞万支柯昝管卢莫经房裘缪干解应宗丁宣贲邓郁单杭洪包诸左石崔吉钮龚程嵇邢滑裴陆荣翁荀羊於惠甄曲家封芮羿储靳汲邴糜松井段富巫乌焦巴弓牧隗山谷车侯宓蓬全郗班仰秋仲伊宫宁仇栾暴甘钭厉戎祖武符刘景詹束龙叶幸司韶郜黎蓟薄印宿白怀蒲邰从鄂索咸籍赖卓蔺屠蒙池乔阴鬱胥能苍双闻莘党翟谭贡劳逄姬申扶堵冉宰郦雍卻璩桑桂濮牛寿通边扈燕冀郏浦尚农温别庄晏柴瞿阎充慕连茹习宦艾鱼容向古易慎戈廖庾终暨居衡步都耿满弘匡国文寇广禄阙东欧殳沃利蔚越夔隆师巩厍聂晁勾敖融冷訾辛阚那简饶空曾毋沙乜养鞠须丰巢关蒯相查后荆红游竺权逯盖益桓公")
COMPOUND = {"纳兰","慕容","上官","欧阳","司马","诸葛","皇甫","东方","独孤","南宫","西门","夏侯","公孙","令狐","尉迟","长孙","宇文","司徒","轩辕","端木","百里","呼延","东郭","南门","微生","左丘"}
SYSTEM = {"斗之气","斗气","斗者","斗师","斗灵","斗王","斗皇","斗宗","斗尊","斗圣","斗帝","斗之力","斗技","功法","等级","实力","修炼","炼药","丹药","灵魂","肉体","气息","能量","目光","少年","少女","老者","中年男子","这种","什么","这种","那样"}
FUNC = set("的 了 着 是 在 和 与 或 而 也 都 就 才 又 还 被 把 让 给 对 从 向 到 于 这 那 此 其 之 所 以 为 因 但 却 则 若 如 且 并 及 等 吗 呢 吧 啊 呀 哦 我 你 他 她 它 我们 你们 他们 她们 它们 自己 大家 众人 不 没 很 太 更 最 非常 十分 极其 有些 略微 几乎 完全".split())
PUNCT = set("，。！？：；、…—（）“”‘’ ")

@dataclass
class Noun:
    text: str; category: str; fingerprint: str; count: int = 0; strength: float = 0.0

class FingerprintExtractor:
    def __init__(self, min_freq=1):
        self.min_freq = min_freq
        self.hits: dict[str, Noun] = {}

    # ---------- 工具 ----------
    def _add(self, text, cat, fp):
        text = text.strip()
        if not text or len(text) < 2 or len(text) > 10: return
        if text in FUNC or text in SYSTEM or text in PUNCT: return
        key = (text, cat)
        if key not in self.hits:
            self.hits[key] = Noun(text, cat, fp)
        self.hits[key].count += 1
        self.hits[key].strength += 1.0

    def _scan(self, pattern, text, cat, fp, group=1):
        for m in re.finditer(pattern, text):
            self._add(m.group(group), cat, fp)

    # ==================== 8册 13指纹 ====================

    # 【修炼册】指纹1 测试评级 / 指纹2 修炼里程碑 / 指纹3 实力对比
    def fp_cultivation(self, t):
        # 1 测试评级: X，斗之力，N段
        self._scan(rf"({CJK}{{2,4}})，斗之力，", t, "人物", "1测试评级")
        # 2 修炼里程碑: X岁突破 / 凝聚斗之气旋
        self._scan(rf"({CJK}{{2,4}})岁突破", t, "人物", "2修炼里程碑")
        self._scan(rf"凝聚({CJK}{{2,4}}之旋)", t, "修炼概念", "2修炼里程碑")
        # 3 实力对比: 若(是)?X，谁又敢 / X与Y犹如天壤
        self._scan(rf"若是?({CJK}{{2,4}})[，,]\s*谁又敢", t, "实力", "3实力对比")
        self._scan(rf"({CJK}{{2,4}})与({CJK}{{2,4}})[，,]\s*犹如天壤", t, "实力", "3实力对比", 1)

    # 【斗技册】指纹4 斗技定义 / 指纹5 传授赐予 / 等级式
    def fp_skill(self, t):
        # 4 定义: X：Y斗技 / X：玄阶高级
        for m in re.finditer(rf"({CJK}{{2,6}})：({CJK}{{2,20}})", t):
            left, right = m.group(1), m.group(2)
            if re.search(r"斗技|功法|攻击|防御|身法", right):
                self._add(left, "斗技/功法", "4斗技定义")
            self._add(right, "斗技描述", "4斗技定义")
        # 5 传授: 教你一种X / 名为X / 叫做X / 称作X / 称为X
        for p in [rf"教你一种({CJK}{{2,6}})", rf"名为({CJK}{{2,6}})",
                  rf"叫做({CJK}{{2,6}})", rf"称作({CJK}{{2,6}})", rf"称为({CJK}{{2,6}})"]:
            self._scan(p, t, "斗技/功法", "5传授赐予")
        # 等级: 玄阶高级 / 黄阶斗技
        self._scan(rf"([黄玄地天]阶(?:[低中高]级)?)斗技", t, "斗技/功法", "等级式")
        self._scan(rf"([黄玄地天]阶(?:[低中高]级)?)", t, "功法等级", "等级式")

    # 【称呼册】指纹6 对话归属 / 指纹8 称谓
    def fp_address(self, t):
        # 6 对话: X道 / X笑道 / X问道 / X叹道 / X喝道 / X骂道 / X淡淡地道
        self._scan(rf"({CJK}{{2,4}})(?:淡淡地)?道[：:，,。！!]", t, "人名", "6对话归属")
        for v in ["笑道","问道","叹道","喝道","骂道","叫道","回道","应道"]:
            self._scan(rf"({CJK}{{2,4}}){v}", t, "人名", "6对话归属")
        # 8 称谓: 姓+老/翁/叟 / X小姐 / X哥哥
        self._scan(rf"([{''.join(SURNAMES)}]{CJK}{{0,2}}(?:老|翁|叟))", t, "社交称呼", "8称谓称呼")
        self._scan(rf"({CJK}{{2,4}})(?:小姐|公子|哥哥|姐姐|先生)", t, "社交称呼", "8称谓称呼")

    # 【身份册】指纹7 身份介绍
    def fp_identity(self, t):
        # 7 X是Y的孙女Z / Y的弟子Z / Z是Y的
        for m in re.finditer(rf"({CJK}{{2,4}})是?({CJK}{{2,6}})的(?:孙女|孙子|儿子|女儿|弟子|徒弟)({CJK}{{2,4}})", t):
            self._add(m.group(2), "人物", "7身份介绍")
            self._add(m.group(3), "人物", "7身份介绍")
        self._scan(rf"({CJK}{{2,6}})的(?:孙女|孙子|儿子|女儿|弟子|徒弟)({CJK}{{2,4}})", t, "人物", "7身份介绍", 2)
        self._scan(rf"({CJK}{{2,4}})(?:被|由)({CJK}{{2,6}})(?:亲自)?收做?弟子", t, "人物", "7身份介绍", 2)

    # 【地域册】指纹9 地域指称/隶属
    def fp_region(self, t):
        # 9 X大陆 / X山脉 / X城 / X帝国 / X省
        self._scan(rf"({CJK}{{1,4}}(?:大陆|山脉|平原|沙漠|森林))", t, "地名", "9地域指称")
        self._scan(rf"({CJK}{{1,4}}(?:城|镇|村|省|市|县|帝国|王国|公国))", t, "地名", "9地域指称")
        # 隶属: X隶属于Y / X属于Y
        for m in re.finditer(rf"({CJK}{{2,6}})隶属于({CJK}{{2,6}})", t):
            self._add(m.group(1), "地名", "9地域隶属")
            self._add(m.group(2), "地名", "9地域隶属")

    # 【势力册】指纹10 势力归属/对比 / 指纹11 家族机构
    def fp_faction(self, t):
        # 10 X的人 / X是……一霸
        self._scan(rf"({CJK}{{2,6}})的人", t, "势力", "10势力归属")
        self._scan(rf"({CJK}{{2,6}})是{CJK}{{0,8}}一霸", t, "势力", "10势力对比")
        # 11 X家/X族/X氏/X宗/X门/X派
        self._scan(rf"({CJK}{{1,4}}(?:家|族|氏|宗|门|派|殿|阁))", t, "集体/势力", "11家族机构")
        # 机构: 在X堂登记 / X院 / X校
        self._scan(rf"({CJK}{{1,4}}(?:校|院|所|局|处|科|室|部|厅|署|站|台|社|堂|馆|楼))", t, "集体/机构", "11家族机构")

    # 【器物册】指纹12 器物指称
    def fp_artifact(self, t):
        self._scan(rf"({CJK}{{1,4}}(?:石碑|魔石碑|榜|卷轴|典籍|录|册|塔|殿|剑|刀|枪|鼎|印|符|丹|珠|镜|扇|弓))", t, "器物/文化", "12器物指称")

    # 【处所册】指纹13 处所动作
    def fp_place(self, t):
        self._scan(rf"在({CJK}{{2,6}})处", t, "处所", "13处所动作")
        self._scan(rf"来到({CJK}{{2,6}})", t, "处所", "13处所动作")
        self._scan(rf"(?:轰|砸|拍|打)在({CJK}{{2,6}})上", t, "处所", "13处所动作")

    # ==================== 主流程 ====================
    def extract(self, text):
        self.hits.clear()
        for fn in [self.fp_cultivation, self.fp_skill, self.fp_address,
                   self.fp_identity, self.fp_region, self.fp_faction,
                   self.fp_artifact, self.fp_place]:
            fn(text)
        results = sorted(self.hits.values(), key=lambda x: (-x.count, -len(x.text)))
        # 去冗余
        final = []
        for r in results:
            if not any(r.text != o.text and r.text in o.text and o.count >= r.count and len(o.text) > len(r.text) for o in results):
                final.append(r)
        return final

def find(text, min_freq=1): return FingerprintExtractor(min_freq).extract(text)

def show(ns):
    print(f"{'专名':<14}{'类别':<12}{'指纹':<14}{'次数'}")
    print("-" * 54)
    for n in ns: print(f"{n.text:<16}{n.category:<14}{n.fingerprint:<16}{n.count}")