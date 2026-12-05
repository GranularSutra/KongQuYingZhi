# -*- coding: utf-8 -*-
"""
V13 槽世界 · 模拟器 + 日常聊天 + 资料问答 + 自动化标定
铁律：全整数 / 无浮点 / 无梯度 / 学习只发生在事件级修正（数据层）
运行：
  python v13_sim.py        # 快速 T1~T8（内置语料）
  python v13_sim.py auto   # 全自动：THUCNews 索引 → 编码器选型 → 阈值标定 → T1~T12
  python v13_sim.py tui    # 交互
"""
import os, sys, time, random
from collections import Counter
from functools import reduce

# ============ 0. 运行时配置（auto 模式会被标定值覆盖） ============
CFG = {
    'OV_MIN': 300, 'MGN': 60,
    'OV_MIN_CHAT': 300, 'MGN_CHAT': 150,
    'OV_MIN_QA': 200, 'MGN_QA': 100,
    'T1': 600, 'T2': 600, 'FADE': 50,
    'W_STYLE': 1, 'W_REL': 1,
    'ENC_KIND': 'uni',      # 编码器选型后覆盖（意图路由用）
    'QA_ENC': 'qa',         # QA 编码器（疑问词剔除，固定）
    'RATIO': 6,             # 对比扣减比例 ×10（备用，T4 已改走 IDF）
    'THUC_ROOT': r'C:\Users\ZdcUp\Downloads\THUCNews\THUCNews',
    'MAX_PER_CLASS': 200,
}

# ============ 1. 编码器族（全整数） ============
def enc_uni(text, pos=True):
    """unigram（+可选位置桶）"""
    v = {}; n = len(text)
    for i, ch in enumerate(text):
        if ch.strip():
            v[ch] = v.get(ch, 0) + 1
            if pos:
                k = ch + '@' + str(i * 16 // max(n, 1))
                v[k] = v.get(k, 0) + 1
    return v

def enc_bi(text, pos=False):
    """unigram + bigram 哈希到 4096 槽（bigram 是声线真正载体）"""
    v = {}
    s = ''.join(c for c in text if c.strip())
    for i, ch in enumerate(s):
        v[ch] = v.get(ch, 0) + 1
        if i + 1 < len(s):
            bg = s[i:i+2]
            slot = (ord(bg[0]) * 131 + ord(bg[1])) % 4096
            k = 'B' + str(slot)
            v[k] = min(v.get(k, 0) + 1, 100)   # CAP=100 截断
    return v

STOP = set('的了是这那哪一个谁什么啥怎么为什么怎样是不是有没有吗呢吧啊呀哦嗯哈'
           '请问请帮我给你我他她它你们地得着过了几点哪里哪儿时候多长时间多久'
           '和与并在就也都要很非常最再还又只')
def enc_qa(text):
    """QA 专用：剔除疑问词+停用词，让内容字主导"""
    v = {}
    for ch in text:
        if ch.strip() and ch not in STOP:
            v[ch] = v.get(ch, 0) + 1
    return v

def encode(text, kind='uni'):
    if kind == 'uni': return enc_uni(text, pos=False)
    if kind == 'bi':  return enc_bi(text, pos=False)
    if kind == 'qa':  return enc_qa(text)
    return enc_uni(text, pos=False)

# ============ 2. 距离与判决（全整数） ============
def vadd(va, vb):
    r = dict(va)
    for k, c in vb.items(): r[k] = r.get(k, 0) + c
    return r

def dissim(va, vb):
    ta, tb = sum(va.values()), sum(vb.values())
    small, big = (va, vb) if len(va) <= len(vb) else (vb, va)
    inter = 0
    for k, c in small.items():
        c2 = big.get(k, 0)
        if c2: inter += c if c < c2 else c2
    return ta + tb - 2 * inter

def dissim_p(va, vb):
    t = sum(va.values()) + sum(vb.values())
    return dissim(va, vb) * 1000 // t if t else 1000

def overlap(va, vb):
    ta, tb = sum(va.values()), sum(vb.values())
    if not ta or not tb: return 0
    inter = 0
    for k, c in va.items():
        c2 = vb.get(k, 0)
        if c2: inter += c if c < c2 else c2
    return inter * 1000 // min(ta, tb)

def cos_int(va, vb):
    """整数近似 cosine：overlap²×1000 / (|A|·|B|)
    大中心质量大 → 分母大 → 分数小，防止"语料更长反而更近"。"""
    ta, tb = sum(va.values()), sum(vb.values())
    if not ta or not tb: return 0
    inter = 0
    for k, c in va.items():
        c2 = vb.get(k, 0)
        if c2: inter += c if c < c2 else c2
    return inter * inter * 1000 // (ta * tb)

def contrast_ratio(centers, ratio_x10=6):
    """K个中心按比例扣减共享质量（备用；T4 已改走 IDF 拨槽）"""
    names = list(centers); out = {}
    keys = set().union(*(centers[n].keys() for n in names))
    for k in keys:
        vals = {n: centers[n].get(k, 0) for n in names}
        m = min(vals.values())
        for n, c in vals.items():
            keep = c - (m * ratio_x10 // 10)
            if keep > 0: out.setdefault(n, {})[k] = keep
    return out

def judge(vq, centers, ov_min=CFG['OV_MIN'], mgn=CFG['MGN']):
    if not centers: return None, '拒', 0
    ranked = sorted((overlap(vq, v), name) for name, v in centers.items())
    o1, n1 = ranked[-1]
    o2 = ranked[-2][0] if len(ranked) > 1 else 0
    if o1 < ov_min: return n1, '拒', o1
    if o1 - o2 < mgn: return n1, '两可', o1
    return n1, '硬判', o1

# ============ 3. 世界状态引擎 ============
def cdiss(cv, cw):
    ks = set(cv) | set(cw)
    return sum(abs(cv.get(k, 0) - cw.get(k, 0)) for k in ks)

class World:
    """slots/place/items 是权威账本。
    trans 条目: [身份快照, 动作快照, delta, 次数, 已验证, 参数快照]
    动作快照是主判据（x10权重），身份/参数只做扣分平手打破（上限500）。"""
    def __init__(self):
        self.slots = {'HP': 10, 'GOLD': 5}
        self.place = '酒馆'; self.items = []; self.time = 0; self.trans = []
    def snap(self):  return {'POS_' + self.place: 1}
    def cond(self):
        return {'HP' + str(self.slots['HP'] // 3): 1,
                'GOLD' + str(self.slots['GOLD'] // 5): 1,
                'TIME' + str(self.time // 20): 1}
    def apply(self, delta):
        for k, x in delta.items():
            if k == 'POS': self.place = x
            elif k == 'ITEM+': self.items.append(x)
            elif k == 'ITEM-':
                if x in self.items: self.items.remove(x)
            else: self.slots[k] = max(0, self.slots.get(k, 0) + x)
        self.time += 1
    def step(self, action_text):
        av = encode(action_text, 'uni')
        sv, cv = self.snap(), self.cond()
        scored = []
        for t in self.trans:
            da = dissim_p(av, t[1])
            if da >= CFG['T2']: continue
            dp = min(dissim_p(sv, t[0]), 500)
            dc = min(cdiss(cv, t[5]), 500)
            scored.append((da * 10 + dp + dc, t))
        if scored:
            scored.sort(key=lambda x: x[0])
            hit = scored[0][1]; hit[3] += 1
            delta = dict(hit[2])
        else:
            near = [t for t in self.trans if dissim_p(av, t[1]) < CFG['T2']]
            delta = dict(min(near, key=lambda t: dissim_p(av, t[1]))[2]) if near else {}
            self.trans.append([sv, av, delta, 1, False, cv])
        self.apply(delta)
        return delta
    def correct_trans(self, action_text, true_delta):
        av = encode(action_text, 'uni')
        cands = [t for t in self.trans if dissim_p(av, t[1]) < CFG['T2']]
        if cands:
            t = min(cands, key=lambda t: dissim_p(av, t[1]))
            t[3] -= 1
            if t[3] <= 0: self.trans.remove(t)
        self.trans.append([self.snap(), av, dict(true_delta), 3, True, self.cond()])
    def legal(self, text, npcs):
        for n in npcs:
            if n.absent and n.name in text: return False
        return True
    def describe(self):
        return ('回合%d | 位置:%s | HP:%d | 金币:%d | 物品:%s | 转移表:%d条'
                % (self.time, self.place, self.slots['HP'], self.slots['GOLD'],
                   self.items or '无', len(self.trans)))

# ============ 4. 记忆引擎 ============
class MemBank:
    def __init__(self):
        self.mem = []; self.nid = 0
    def remember(self, v, text, src='记载', secret=False):
        self.nid += 1
        self.mem.append({'id': self.nid, 'v': v, 'text': text, 'bright': 7,
                         'times': 1, 'last': 0, 'src': src, 'secret': secret})
        return self.nid
    def recall(self, vq, turn, k=5):
        for m in self.mem:
            fade = min((turn - m['last']) // CFG['FADE'], 4) if m['last'] else 0
            m['bright'] = max(7 - fade, 0)
        scored = sorted(self.mem, key=lambda m: dissim_p(vq, m['v']) - m['bright'] * 100)
        hits = scored[:k]
        for m in hits:
            m['bright'] = min(m['bright'] + 2, 7); m['times'] += 1; m['last'] = turn
        return hits

# ============ 5. NPC 基类 ============
class NPC:
    def __init__(self, name, corpus, enc_kind='uni'):
        self.name = name; self.corpus = list(corpus)
        self.enc_kind = enc_kind
        self.voice_raw = self._voice_raw()
        self.voice = self.voice_raw      # set_voice_idf 后变为 IDF 加权中心
        self.known = set(); self.absent = False; self._ng = None
    def _voice_raw(self):
        v = {}
        for t in self.corpus: v = vadd(v, encode(t, self.enc_kind))
        return v
    def add_line(self, text):
        self.corpus.append(text); self.voice_raw = self._voice_raw()
    def ngram(self, seed, rng, length=12):
        if self._ng is None:
            ng = {}
            for t in self.corpus:
                s = ''.join(t.split())
                for a, b in zip(s, s[1:]): ng.setdefault(a, Counter())[b] += 1
            self._ng = ng
        if not self._ng: return ''
        cur = seed if seed in self._ng else next(iter(self._ng))
        out = [cur]
        for _ in range(length):
            c = self._ng.get(cur)
            if not c: break
            cur = rng.choice(list(c.elements())); out.append(cur)
        return ''.join(out)

# ============ 5.5 声线 v3：IDF 自动拨槽（频次差定权重） ============
VOICE_W = {}

def set_voice_idf(npcs):
    """对全体训练语料统计每个槽的文档频次，W[k] = 1000 // df[k]。
    双方共有的槽压下去，单方独有的槽抬上去——'拨槽判据是频次差'的自动化版本，
    不再人工调扣减比例。"""
    global VOICE_W
    all_lines = []
    for n in npcs: all_lines.extend(n.corpus)
    df = {}
    for t in all_lines:
        for k in enc_bi(t, pos=False):
            df[k] = df.get(k, 0) + 1
    VOICE_W = {k: max(1000 // d, 1) for k, d in df.items()}
    for n in npcs: n.voice = npc_voice(n)

def npc_voice(npc):
    """角色声线中心 = 训练语料的 IDF 加权 bigram 累加。"""
    v = {}
    for t in npc.corpus:
        for k, c in enc_bi(t, pos=False).items():
            v[k] = v.get(k, 0) + c * VOICE_W.get(k, 1)
    return v

def wenc(text):
    """IDF 加权 bigram 编码（判决与声线票共用）"""
    return {k: c * VOICE_W.get(k, 1) for k, c in enc_bi(text, pos=False).items()}

def set_voice_contrast(npcs, ratio_x10=None):
    """旧接口保留（备用），Sim 初始化已改走 set_voice_idf"""
    rx = CFG['RATIO'] if ratio_x10 is None else ratio_x10
    centers = contrast_ratio({n.name: n.voice_raw for n in npcs}, rx)
    for n in npcs: n.voice = centers.get(n.name, {})

# ============ 6. 意图路由（规则优先，判决兜底；编码器走 T10 选型结果） ============
INTENT_SEED = {
    '攻击': ['我拔剑砍他', '出手攻击他', '给他一剑', '冲上去打'],
    '移动': ['我去广场', '去酒馆门口', '走到北门', '前往集市'],
    '交谈': ['你好啊', '跟老板聊聊', '问问他消息', '打个招呼'],
    '交易': ['买一把钢笔', '这个多少钱', '卖掉这把剑', '来壶酒'],
    '休息': ['坐下休息', '睡一觉', '歇一会', '恢复体力'],
}
KW = {
    '交易': ['买', '卖', '多少钱', '金币', '壶'],
    '攻击': ['砍', '杀', '攻击', '拔剑', '打'],
    '移动': ['去', '走', '前往', '回到'],
    '休息': ['休息', '睡', '歇'],
    '交谈': ['说', '问', '聊', '你好', '知道'],
}
def build_intent_centers(enc_kind):
    raw = {k: reduce(vadd, (encode(s, enc_kind) for s in ss)) for k, ss in INTENT_SEED.items()}
    return contrast_ratio(raw, CFG['RATIO'])
INTENT_CENTERS = build_intent_centers('uni')

def route_intent(text):
    for k, ws in KW.items():
        if any(w in text for w in ws): return k, '规则', 0
    name, tier, d = judge(encode(text, CFG['ENC_KIND']), INTENT_CENTERS,
                          CFG['OV_MIN'], CFG['MGN'])
    if tier == '拒': return None, '拒', d
    return name, tier, d

# ============ 7. 日常聊天模块 ============
CHAT_SEED = {
    '问候': ['你好', '幸会幸会', '早上好', '晚上好', '好久不见'],
    '告别': ['再见', '告辞了', '回头见', '后会有期'],
    '感谢': ['多谢款待', '谢谢帮忙', '承蒙关照', '多谢指点和提醒'],
    '闲聊': ['最近生意怎么样', '今天有什么新鲜事', '随便聊聊近况', '街上有什么传闻'],
    '抱怨': ['这酒真难喝', '房间太吵了睡不好', '服务态度太差'],
    '夸赞': ['这酒不错', '真是个好地方', '生意兴隆啊', '店收拾得干净'],
}
CHAT_KW = {
    '问候': ['你好', '幸会', '久仰'], '告别': ['再见', '告辞', '回见', '后会'],
    '感谢': ['谢谢', '多谢', '承蒙'], '抱怨': ['难喝', '太吵', '太差', '太贵'],
    '夸赞': ['不错', '兴隆', '干净', '好地方', '好喝'],
    '闲聊': ['最近', '传闻', '新鲜', '聊聊', '怎么样'],
}
CHAT_TPL = {
    '问候': ['客人来了，随便坐。', '幸会，里头请。'],
    '告别': ['慢走，夜里当心。', '后会有期，路上小心。'],
    '感谢': ['小事一桩，不必挂怀。', '举手之劳。'],
    '闲聊': ['北边的商队上周来过，集市上的传闻一半是真。', '夜里别出门，巷子不清静。'],
    '抱怨': ['小店本钱小，还请担待。', '下次给你换间安静的房。'],
    '夸赞': ['借你吉言。', '老酒老规矩，不敢怠慢。'],
}
def build_chat_centers(enc_kind):
    raw = {k: reduce(vadd, (encode(s, enc_kind) for s in ss)) for k, ss in CHAT_SEED.items()}
    return contrast_ratio(raw, CFG['RATIO'])
CHAT_CENTERS = build_chat_centers('uni')

def pick(seq, x): return seq[len(x) % len(seq)]

def chat(text):
    for k, ws in CHAT_KW.items():
        if any(w in text for w in ws): return k, '硬判', pick(CHAT_TPL[k], text)
    name, tier, o = judge(encode(text, CFG['ENC_KIND']), CHAT_CENTERS,
                          CFG['OV_MIN_CHAT'], CFG['MGN_CHAT'])
    if tier == '拒': return None, '拒', ''
    return name, tier, pick(CHAT_TPL[name], text)

# ============ 8. 资料问答模块（疑问词剔除 + 可标定阈值） ============
KB = [
    '小店营业时间是辰时到亥时，午后歇一个时辰。',
    '赊账需要押一把剑，走时赎回。',
    '北门每晚三更换岗，戌时换第一班。',
    '旅人的剑名叫断水，是他师父所赠。',
    '店里最贵的酒是烧刀子，一杯五枚金币。',
    '老板的独门手艺是腌梅子酒，配方不外传。',
]
class KBank:
    def __init__(self, docs, enc_kind='qa'):
        self.enc_kind = enc_kind
        self.chunks = [d for d in docs if d.strip()]
        self.vecs = [encode(c, enc_kind) for c in self.chunks]
    def ask(self, q):
        vq = encode(q, self.enc_kind)
        if not vq: return None, '拒', 0
        ranked = sorted((overlap(vq, v), i) for i, v in enumerate(self.vecs))
        o1, i1 = ranked[-1]
        o2 = ranked[-2][0] if len(ranked) > 1 else 0
        if o1 < CFG['OV_MIN_QA']: return None, '拒', o1
        if o1 - o2 < CFG['MGN_QA']: return self.chunks[i1], '两可', o1
        return self.chunks[i1], '硬判', o1
KB_ALL = KBank(KB, 'qa')

# ============ 9. 回应生成（三票整数判决） ============
TEMPLATES = {
    '攻击': ['{name}握紧了家伙：「休得放肆！」', '{name}侧身避开，反手一挡。'],
    '移动': ['{name}动身去了{POS}。', '{name}拍拍衣角，朝{POS}走去。'],
    '交谈': ['{name}开口：「{line}」', '{name}看了你一眼：「{line}」'],
    '交易': ['{name}掂了掂钱袋（还剩{GOLD}枚金币）：「成，拿好。」',
             '柜台后一声：「好嘞，{name}的眼光不错。」'],
    '休息': ['{name}找了张凳子坐下歇脚。', '炉火噼啪响了一声，众人安静下来。'],
}
class Sim:
    def __init__(self, npcs, rng_seed=7):
        self.world = World(); self.mem = MemBank(); self.npcs = npcs
        self.turn = 0; self.rng = random.Random(rng_seed)
        set_voice_idf(self.npcs)            # 声线走 IDF 拨槽
    def turn_once(self, text):
        self.turn += 1
        intent, tier, d = route_intent(text)
        if tier == '拒':
            cn, ct, rep = chat(text)
            if ct != '拒': return rep
            ans, qt, o = KB_ALL.ask(text)
            if qt != '拒': return '（翻了翻柜台上的簿子）' + ans
            return '？（没人明白你的意思）'
        if tier == '两可': intent = '交谈'
        self.world.step(text)
        vq = enc_uni(text)
        mid = self.mem.remember(vq, text, src='记载')
        for n in self.npcs:
            if not n.absent: n.known.add(mid)
        hits = self.mem.recall(vq, self.turn, k=5)
        return ' / '.join(self.reply(n, vq, intent, hits) for n in self.npcs if not n.absent)
    def reply(self, npc, vq, intent, hits):
        cands = [m['text'] for m in hits if m['id'] in npc.known]
        seed = next((ch for ch in vq if len(ch) == 1 and ch in (npc._ng or {})), None)
        line = cands[0] if cands else npc.ngram(seed, self.rng)
        for tpl in TEMPLATES.get(intent, TEMPLATES['交谈']):
            cands.append(tpl.format(name=npc.name, POS=self.world.place,
                                    GOLD=self.world.slots['GOLD'],
                                    HP=self.world.slots['HP'], line=line))
        ng = npc.ngram(seed, self.rng)
        if len(ng) >= 4: cands.append(ng)
        best, best_cost = None, None
        for c in cands:
            if not c.strip() or not self.world.legal(c, self.npcs): continue
            vc = wenc(c)                        # IDF 加权 bigram
            style = cos_int(vc, npc.voice)      # cosine 越大越像
            rel = overlap(vq, vc)
            cost = CFG['W_STYLE'] * (1000 - style) + CFG['W_REL'] * (1000 - rel)
            if best_cost is None or cost < best_cost: best, best_cost = c, cost
        return best or '……（沉默）'

# ============ 10. 事件级拨槽修正 ============
def correct_cognition(sim, npc_name, key):
    n = next((x for x in sim.npcs if x.name == npc_name), None)
    if not n: return '没有这个人'
    removed = 0
    for m in sim.mem.mem:
        if key in m['text'] and m['id'] in n.known:
            n.known.discard(m['id']); removed += 1
    return '已从 %s 的认知中移除 %d 条记忆' % (npc_name, removed)

def correct_voice(sim, npc_name, line):
    n = next((x for x in sim.npcs if x.name == npc_name), None)
    if not n: return '没有这个人'
    n.add_line(line)
    set_voice_idf(sim.npcs)               # 补语料 → IDF 权重与声线中心重算
    return '已将语料补入 %s，声线中心重算完成' % npc_name

def parse_delta(s):
    d = {}
    for tok in s.split():
        if tok.startswith('POS='): d['POS'] = tok[4:]
        elif tok.startswith('ITEM+'): d['ITEM+'] = tok[5:]
        elif tok.startswith('ITEM-'): d['ITEM-'] = tok[5:]
        else:
            k = ''.join(c for c in tok if c.isalpha() or c == '_')
            num = ''.join(c for c in tok if c.isdigit() or c == '-')
            if k: d[k] = int(num) if num not in ('', '-') else 0
    return d

# ============ 11. 世界初始角色与资料库（每角色36条：前30训练，末6盲测） ============
BOSS_LINES = [
    '客人来了，随便坐。', '酒要钱，话不要钱。', '小店没秘密，只有老酒。',
    '缺钱就来劈柴，管饭。', '北边的商队上周来过。', '这壶酒温了三遍，趁热。',
    '墙上的剑是压店的家伙。', '夜里别出门，巷子不清静。',
    '一壶浊酒，两个铜板，不还价。', '柜台下的账本记了三十年。',
    '肉包子刚出笼，配酒正好。', '赊账可以，押点什么再走。',
    '楼上的房间一晚十枚金币。', '炉子里的柴快没了，去后院搬。',
    '老主顾都知道，我这酒从不掺水。', '想听消息？先满上这杯。',
    '商队把南边的布匹运来了，价钱公道。', '店里的规矩：喝酒不赊，赊账押剑。',
    '后厨还炖着肉，你赶得巧。', '这条街就我一家营业到半夜。',
    '金币响一响，话就好说。', '屋角那坛埋了十年的陈酒，不卖。',
    '别看小店破，来的都是熟面孔。', '卫兵昨晚来查过店，登记了三个外乡人。',
    '想住店？先看看墙上的价目。', '这碗面管饱，汤随便添。',
    '收摊前把这桌子擦三遍。', '隔壁赌坊又闹事了，跟咱没关系。',
    '老酒越陈越香，人越老越精。', '算盘打得噼啪响，一文都差不得。',
    '客官慢走，下次带朋友来。', '柜台上的酒壶又空了一只。',
    '今晚灶上炖着肉，来的都是客。', '赊的账年前结清，老规矩。',
    '后院的柴垛够烧一个月。', '这壶酒我请了，就当交个朋友。',
]
TRAVELER_LINES = [
    '风尘仆仆的旅人望着远山，久久不语。', '旅途教会人沉默，也教会人观察。',
    '听说山脉以北，还有更古老的国度。', '剑是最后的道理，能不用则不用。',
    '夜色像一封未拆的信，藏着远方。', '旧伤在雨天隐隐作痛，提醒着来路。',
    '集市上的传闻，一半是真，一半是风。', '他向店主举杯，谢过这一夜的炉火。',
    '马蹄声碎了长街的月光。', '沙漠尽头的绿洲，是行者的谎言。',
    '刀口舔过血的人，不再谈勇气。', '故乡的桥塌了，路还在脚下。',
    '星图是他唯一的行李。', '风把篝火吹歪，也把往事吹远。',
    '断水的剑鞘上，刻着师父的名字。', '走过千座山，才认得一座山的沉默。',
    '边关的雪落了三个月，商路断了。', '他数着铜板，够买半壶最贱的酒。',
    '流浪的人不问归期，只问方向。', '悬崖边的栈道，比人心可靠。',
    '旧地图上圈了七个没去过的城。', '雁阵往南，他也往南。',
    '江湖上的恩怨，到坟头就散了。', '靴底磨穿了三双，才换来这段路。',
    '他把残卷藏在行囊最深处。', '渡口的艄公说，对岸有瘟疫。',
    '剑穗是旧友所赠，人已不在。', '长夜赶路，靠北斗辨向。',
    '他见过王朝的旗，也见过旗倒下。', '沙暴过后，驼队少了三峰骆驼。',
    '山那边的烽火，昨夜又亮了。', '旧伤遇阴天就发作，他揉了揉肩。',
    '行囊里的干粮，还够撑到下一座城。', '他把剑横在膝上，守着篝火过夜。',
    '风里有马粪和铁锈味，有军队经过。', '渡船摇了半夜，他才睡着片刻。',
]
def make_npcs(enc_kind=None):
    k = enc_kind or CFG['ENC_KIND']
    npcs = [NPC('老板', BOSS_LINES, k), NPC('旅人', TRAVELER_LINES, k)]
    set_voice_idf(npcs)
    return npcs

# ============ 12. 自动化标定：THUCNews 索引 / 编码器选型 / 阈值标定 ============
def build_corpus_index(root, max_per_class=200, snippet=500):
    """扫描 THUCNews 根目录（<类别>/<id>.txt），每类抽 max_per_class 篇截断 snippet 字。"""
    idx = {}
    if not os.path.isdir(root): return idx
    for cat in sorted(os.listdir(root)):
        cat_dir = os.path.join(root, cat)
        if not os.path.isdir(cat_dir): continue
        texts = []
        files = sorted(f for f in os.listdir(cat_dir) if f.endswith('.txt'))[:max_per_class]
        for fn in files:
            try:
                with open(os.path.join(cat_dir, fn), encoding='utf-8', errors='ignore') as f:
                    t = f.read(snippet).strip()
                if t: texts.append(t)
            except Exception: pass
        if texts: idx[cat] = texts
    return idx

def eval_encoder_on(idx, cat_a, cat_b, enc_kind, train_n=50, test_n=20):
    """两类留出法：前 train_n 训中心，后 test_n 盲测，cos_int 判决。"""
    if cat_a not in idx or cat_b not in idx: return 0
    A, B = idx[cat_a], idx[cat_b]
    if len(A) < train_n + test_n or len(B) < train_n + test_n: return 0
    va = reduce(vadd, (encode(t, enc_kind) for t in A[:train_n]))
    vb = reduce(vadd, (encode(t, enc_kind) for t in B[:train_n]))
    hit = 0
    for t in A[train_n:train_n+test_n]:
        v = encode(t, enc_kind)
        hit += cos_int(v, va) > cos_int(v, vb)
    for t in B[train_n:train_n+test_n]:
        v = encode(t, enc_kind)
        hit += cos_int(v, vb) > cos_int(v, va)
    return hit * 100 // (test_n * 2)

def select_encoder(idx, pairs=None, candidates=None):
    pairs = pairs or [('体育', '财经'), ('教育', '股票'), ('房产', '娱乐')]
    candidates = candidates or ['uni', 'bi']
    scores = {}
    for kind in candidates:
        accs = [eval_encoder_on(idx, a, b, kind) for a, b in pairs]
        scores[kind] = sum(accs) // len(accs) if accs else 0
        print('   %s: %s → 平均 %d%%' % (kind, ['%d%%' % a for a in accs], scores[kind]))
    best = max(scores, key=scores.get)
    CFG['ENC_KIND'] = best
    return best, scores[best]

def calibrate_thresholds(idx):
    """用 THUCNews 跨类样本当负样本，重标 OV_MIN_QA / OV_MIN_CHAT。"""
    all_texts = []
    for cat, texts in idx.items():
        all_texts.extend(texts[:5])
    if not all_texts: return None
    neg_qa = []
    for t in all_texts[:80]:
        vq = encode(t[:30], 'qa')
        if vq:
            neg_qa.append(max(overlap(vq, v) for v in KB_ALL.vecs))
    neg_qa.sort()
    p90 = neg_qa[int(len(neg_qa) * 0.9)] if neg_qa else 200
    CFG['OV_MIN_QA'] = max(200, p90 + 50)
    neg_chat = []
    for t in all_texts[:80]:
        vq = encode(t[:20], CFG['ENC_KIND'])
        if vq:
            neg_chat.append(max(overlap(vq, v) for v in CHAT_CENTERS.values()))
    neg_chat.sort()
    p90c = neg_chat[int(len(neg_chat) * 0.9)] if neg_chat else 300
    CFG['OV_MIN_CHAT'] = max(300, p90c + 50)
    print('   OV_MIN_QA   = %d‰ (负样本P90=%d‰ + 50)' % (CFG['OV_MIN_QA'], p90))
    print('   OV_MIN_CHAT = %d‰ (负样本P90=%d‰ + 50)' % (CFG['OV_MIN_CHAT'], p90c))
    return CFG['OV_MIN_QA'], CFG['OV_MIN_CHAT']

# ============ 13. 验收测试 T1~T12 ============
def banner(s):
    print('\n' + '=' * 62); print(s); print('=' * 62)

def test_t1_state():
    banner('【T1】状态账本：48步脚本化事件，账目零漂移')
    sim = Sim(make_npcs()); w = sim.world
    w.trans.append([w.snap(), enc_uni('拔剑攻击'), {'HP': -3}, 9, True, w.cond()])
    w.trans.append([w.snap(), enc_uni('买酒'), {'GOLD': -2, 'ITEM+': '酒'}, 9, True, w.cond()])
    w.trans.append([w.snap(), enc_uni('前往广场'), {'POS': '广场'}, 9, True, w.cond()])
    w.trans.append([w.snap(), enc_uni('回到酒馆'), {'POS': '酒馆'}, 9, True, w.cond()])
    for act in ['拔剑攻击', '买酒', '前往广场', '回到酒馆'] * 12: w.step(act)
    ok = (w.slots['HP'] == 0 and w.slots['GOLD'] == 0 and w.place == '酒馆'
          and w.items.count('酒') == 12 and len(w.trans) == 4)
    print(w.describe()); print('验收:', 'PASS' if ok else 'FAIL')
    return ok

def test_t2_memory():
    banner('【T2】记忆亮度：回合5埋伏笔 → 回合90相关场景点亮召回')
    sim = Sim(make_npcs())
    v = enc_uni('巷口的黑衣人右脸有一道旧疤', pos=False)
    m = sim.mem.mem[sim.mem.remember(v, '巷口的黑衣人右脸有一道旧疤') - 1]
    m['last'] = 5
    hits = sim.mem.recall(enc_uni('那个右脸有疤的黑衣人出现了', pos=False), 90, k=5)
    ok = (m in hits) and m['bright'] >= 7 and m['times'] == 2
    print('召回:', m['text'], '| 亮度:', m['bright'], '| 点亮:', m['times'])
    print('验收:', 'PASS' if ok else 'FAIL')
    return ok

def test_t3_isolation():
    banner('【T3】认知隔断：密谈只有A在场 → B永不引用')
    sim = Sim(make_npcs()); boss, traveler = sim.npcs
    secret = '密谈内容：北门今晚三更换岗'
    mid = sim.mem.remember(enc_uni(secret, pos=False), secret, secret=True)
    boss.known.add(mid)
    vq = enc_uni('北门换岗的事你知道吗')
    hits = sim.mem.recall(vq, 1, k=5)
    rep_a = sim.reply(boss, vq, '交谈', hits)
    rep_b = sim.reply(traveler, vq, '交谈', hits)
    ok = ('换岗' in rep_a) and ('换岗' not in rep_b)
    print('老板:', rep_a); print('旅人:', rep_b)
    print('验收:', 'PASS' if ok else 'FAIL')
    return ok

def test_t4_voice():
    banner('【T4】声线判决：IDF自动拨槽(频次差定权) + bigram + 语料30训/6盲测')
    boss = NPC('老板', BOSS_LINES[:30])
    traveler = NPC('旅人', TRAVELER_LINES[:30])
    set_voice_idf([boss, traveler])
    tests = ([(BOSS_LINES[i], boss) for i in range(30, 36)]
             + [(TRAVELER_LINES[i], traveler) for i in range(30, 36)])
    hit = 0
    for line, who in tests:
        v = wenc(line)
        sb, st = cos_int(v, boss.voice), cos_int(v, traveler.voice)
        pred = boss if sb > st else traveler
        hit += (pred is who)
        print(' %s ← 判给 %s (boss=%d, trav=%d) %s'
              % (line[:12] + '…', pred.name, sb, st,
                 'OK' if pred is who else '←错'))
    acc = hit * 100 // len(tests)
    print('正确率: %d/%d = %d%%' % (hit, len(tests), acc))
    print('验收:', 'PASS' if acc >= 80 else 'FAIL')
    return acc >= 80

def test_t5_reject():
    banner('【T5】三档拒判：乱码输入 5/5 拒绝')
    ok = True
    for s in ['xyzzy qwrt', '@@##%%&&', 'asdfghjkl', '!!!!?', 'zzzz-123']:
        name, tier, o = route_intent(s)
        rejected = (tier == '拒')
        ok = ok and rejected
        print(' %-12s → 重叠%d‰ %s' % (s, o, '拒' if rejected else '误收'))
    print('验收:', 'PASS' if ok else 'FAIL')
    return ok

def test_t6_correction():
    banner('【T6】事件级拨槽：认知修正 + 状态转移修正')
    sim = Sim(make_npcs()); boss, traveler = sim.npcs
    secret = '密谈内容：北门今晚三更换岗'
    mid = sim.mem.remember(enc_uni(secret, pos=False), secret, secret=True)
    traveler.known.add(mid)
    vq = enc_uni('北门换岗的事你知道吗')
    hits = sim.mem.recall(vq, 1, k=5)
    leak1 = '换岗' in sim.reply(traveler, vq, '交谈', hits)
    msg = correct_cognition(sim, '旅人', '换岗')
    hits = sim.mem.recall(vq, 2, k=5)
    leak2 = '换岗' in sim.reply(traveler, vq, '交谈', hits)
    print(msg, '| 修正前泄漏:', leak1, '→ 修正后泄漏:', leak2)
    ok1 = leak1 and (not leak2)
    w = sim.world; w.step('跳过城墙')
    hp0 = w.slots['HP']
    w.correct_trans('跳过城墙', {'HP': -5})
    w.step('跳过城墙')
    ok2 = (w.slots['HP'] == hp0 - 5)
    print('转移修正: 指正后 HP %d→%d' % (hp0, w.slots['HP']))
    ok = ok1 and ok2
    print('验收:', 'PASS' if ok else 'FAIL')
    return ok

def test_t7_chat():
    banner('【T7】日常聊天：闲聊正常应答，无关/乱码拒判')
    ok = True
    for t in ['幸会幸会', '多谢款待', '告辞了，后会有期', '最近有什么传闻']:
        name, tier, rep = chat(t)
        good = tier != '拒' and bool(rep.strip())
        ok = ok and good
        print(' %-14s → %s/%s：%s' % (t, tier, name, rep[:14]))
    for t in ['你是哪个公司开发的', '帮我写一段Python排序代码', '@@##%%!!']:
        name, tier, rep = chat(t)
        good = tier == '拒'
        ok = ok and good
        print(' %-14s → %s' % (t, '拒' if good else '误收:' + rep))
    print('验收:', 'PASS' if ok else 'FAIL')
    return ok

def test_t8_qa():
    banner('【T8】资料问答：疑问词剔除 + 硬判引用原文 + 库外拒判')
    kb = KBank(KB, 'qa'); ok = True
    for q in ['小店几点开门', '烧刀子一杯多少钱', '北门换岗是什么时候', '断水剑是谁给的']:
        ans, tier, o = kb.ask(q)
        good = tier == '硬判' and bool(ans)
        ok = ok and good
        print(' %-14s → %s(%d‰)：%s' % (q, tier, o, (ans or '')[:18]))
    for q in ['法国的首都是哪里', 'Python怎么写排序', 'asdfgh', 'GDP是什么意思']:
        ans, tier, o = kb.ask(q)
        good = tier == '拒'
        ok = ok and good
        print(' %-14s → %s(%d‰)' % (q, tier, o))
    print('验收:', 'PASS' if ok else 'FAIL')
    return ok

def test_t9_corpus(idx, elapsed):
    banner('【T9】THUCNews 索引构建（<30秒，每类抽200篇）')
    if not idx:
        print('未找到 THUCNews 目录：%s' % CFG['THUC_ROOT'])
        print('验收: FAIL'); return False
    print('耗时: %.1f 秒, %d 类, 共 %d 篇' % (elapsed, len(idx), sum(len(v) for v in idx.values())))
    ok = (elapsed < 30) and len(idx) >= 10
    print('验收:', 'PASS' if ok else 'FAIL')
    return ok

def test_t10_encoder(idx):
    banner('【T10】编码器自动选型（多类对留出法 + cos_int 判决）')
    best, acc = select_encoder(idx)
    ok = acc >= 80
    print('选定编码器: %s (平均 %d%%)' % (best, acc))
    print('验收:', 'PASS' if ok else 'FAIL')
    return ok

def test_t11_thresholds(idx):
    banner('【T11】阈值自标定（负样本 P90 + 安全边距）')
    r = calibrate_thresholds(idx)
    ok = r is not None and CFG['OV_MIN_QA'] >= 200
    print('验收:', 'PASS' if ok else 'FAIL')
    return ok

def test_t12_regression():
    banner('【T12】端到端回归：标定后重跑 T1~T8')
    global INTENT_CENTERS, CHAT_CENTERS
    INTENT_CENTERS = build_intent_centers(CFG['ENC_KIND'])
    CHAT_CENTERS = build_chat_centers(CFG['ENC_KIND'])
    results = [('T1', test_t1_state()), ('T2', test_t2_memory()),
               ('T3', test_t3_isolation()), ('T4', test_t4_voice()),
               ('T5', test_t5_reject()), ('T6', test_t6_correction()),
               ('T7', test_t7_chat()), ('T8', test_t8_qa())]
    npass = sum(ok for _, ok in results)
    ok = npass == len(results)
    print('\n回归通过: %d/8' % npass)
    print('验收:', 'PASS' if ok else 'FAIL')
    return ok

def run_tests():
    print('V13 槽世界 —— 快速验收（内置语料）')
    results = [('T1 状态账本', test_t1_state()), ('T2 记忆亮度', test_t2_memory()),
               ('T3 认知隔断', test_t3_isolation()), ('T4 声线判决', test_t4_voice()),
               ('T5 三档拒判', test_t5_reject()), ('T6 拨槽修正', test_t6_correction()),
               ('T7 日常聊天', test_t7_chat()), ('T8 资料问答', test_t8_qa())]
    banner('【总结】')
    npass = 0
    for name, ok in results:
        print(' %-10s %s' % (name, 'PASS' if ok else 'FAIL')); npass += ok
    print(' 合计 %d/%d' % (npass, len(results)))

def run_auto():
    print('V13 槽世界 —— 全自动标定 + 回归')
    t0 = time.time()
    idx = build_corpus_index(CFG['THUC_ROOT'], CFG['MAX_PER_CLASS'])
    elapsed = time.time() - t0
    t9 = test_t9_corpus(idx, elapsed)
    if not t9:
        print('\nTHUCNews 不可用，退回内置标定值跑 T1~T8')
        run_tests(); return
    t10 = test_t10_encoder(idx)
    t11 = test_t11_thresholds(idx)
    t12 = test_t12_regression()
    banner('【总总结】')
    all_ok = t9 and t10 and t11 and t12
    print(' T9 索引构建  %s' % ('PASS' if t9 else 'FAIL'))
    print(' T10 编码选型 %s' % ('PASS' if t10 else 'FAIL'))
    print(' T11 阈值标定 %s' % ('PASS' if t11 else 'FAIL'))
    print(' T12 端到端回归 %s' % ('PASS' if t12 else 'FAIL'))
    print(' 合计 %d/4 %s' % (sum([t9, t10, t11, t12]),
                              '→ 全流程绿灯' if all_ok else '→ 有红项需排查'))

# ============ 14. 交互模式 ============
HELP = """指令：
 直接输入文字 = 行动/说话/闲聊/提问（级联：世界意图→聊天→资料问答→拒）
 /状态  /问 <问题>
 /指正认知 <角色> <关键词>
 /指正声线 <角色> <一句话>
 /指正状态 <动作文本> <delta>   例：/指正状态 跳过城墙 HP-5
 /退出"""

def tui():
    sim = Sim(make_npcs())
    print(HELP)
    while True:
        try: line = input('> ').strip()
        except (EOFError, KeyboardInterrupt): break
        if not line: continue
        if line == '/退出': break
        if line == '/状态': print(sim.world.describe()); continue
        if line.startswith('/问'):
            ans, tier, o = KB_ALL.ask(line[2:].strip())
            print('(%s %d‰) %s' % (tier, o, ans or '库外，拒')); continue
        if line.startswith('/指正认知'):
            _, name, key = line.split(maxsplit=2); print(correct_cognition(sim, name, key)); continue
        if line.startswith('/指正声线'):
            _, name, text = line.split(maxsplit=2); print(correct_voice(sim, name, text)); continue
        if line.startswith('/指正状态'):
            _, act, delta = line.split(maxsplit=2)
            sim.world.correct_trans(act, parse_delta(delta))
            print('转移表已修正:', parse_delta(delta)); continue
        print(sim.turn_once(line))

if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else ''
    if mode == 'tui': tui()
    elif mode == 'auto': run_auto()
    else: run_tests()
