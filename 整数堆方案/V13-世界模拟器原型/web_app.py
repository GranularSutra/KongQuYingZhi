# -*- coding: utf-8 -*-
"""
悦来客栈 · 完整版（唯一事实版本 v3）
=====================================================================
哲学：智力 = 固定判据 + 外置语料；账本不许说谎，说话可溯源，不知则弃权
分权：真值层（账本，永远诚实）→ 话术层（角色按诚实度说话，可动态调整）
      → 审计层（偏离账：角色每句偏离真值的话记账落盘，/真相 可查）
功能：世界模拟 + 闲聊 + 资料问答（JSONL/JSON/MD/TXT 自动识别）
      + 结构习得（字段角色查询投票，不写死键名）+ 诚实度人设
语料：全部外置 data/，首次运行自动生成；网页入库落盘，重启免重贴
指令：/问 /库 /状态 /重置 /真相 /设定 /指正认知 /指正声线 /指正状态 /指正格式
TODO（新窗口规划）：预训练词向量替换 encode；intents.txt 示例句投票路由；
      各档位话术语料离线生成+人工审定
运行：python web_app.py  →  http://127.0.0.1:8000
=====================================================================
"""
import json, os, re, webbrowser, threading
from collections import Counter
from http.server import HTTPServer, BaseHTTPRequestHandler
from v13_sim import (World, MemBank, NPC, KBank, set_voice_idf,
                     enc_uni, encode, overlap, cos_int, chat, route_intent,
                     correct_cognition, correct_voice, parse_delta, CFG)

# ================= 1. 路径 =================
BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, 'data')
LOADS = os.path.join(DATA, 'loads')
DEVLG = os.path.join(DATA, 'deviations.log')
os.makedirs(LOADS, exist_ok=True)

# ================= 2. 默认语料（仅首次生成文件用） =================
DEFAULT_KB = """本店名为悦来客栈，开在汴京御街东侧，大相国寺往南两条街。
住店一晚二十文，含一顿早饭；上房五十文，带浴桶。
点一壶酒十文，本店自酿的梨花白最有名。
一碗阳春面五文，加肉臊子另收三文。
大相国寺每月开放万姓交易五次，庙前卖杂货百艺，人山人海。
州桥夜市从州桥向南直走到龙津桥，卖到三更才散。
樊楼是汴京最大的酒楼，又叫白矾楼，三层相高，五楼相向。
汴京有七十二家正店，正店可自酿酒，脚店的酒要从正店批发。
本店亥时打烊，三更后敲门不开。
瓦舍勾栏在城东，说书唱戏终日不歇，入场约百文。
出门看紧钱袋，汴京人多扒手也多，丢了东西可去巡铺报案。
本店掌柜姓孙，单名一个实字，街坊都叫他孙掌柜。
云娘是本店的跑堂，手脚麻利嗓门亮，认得半个汴京城的常客。"""

DEFAULT_SUN = """客官里边请，楼上楼下随便坐。
住店还是打尖？住店二十文一晚。
梨花白又开坛了，汴京独一份。
钱货两讫，小店概不赊账。
后院有马厩，喂马加三文。
亥时落锁，客官早些歇息。
州桥夜市热闹，客官可以去逛逛。
小店在大相国寺往南，走路两刻钟。
相国寺开万姓交易的日子，屋里都住满。
樊楼的酒好，可价钱也翻着倍。
出门看紧钱袋，近来扒手多。
灶上常年备着阳春面，五文一碗。
客官面熟，先前可来住过？
三更以后敲门，小店不开。
被褥每日都晒，客官放心。
账都记在簿子上，一笔不差。"""

DEFAULT_YUN = """来啦——客官几位？
楼上雅座刚空出来！
梨花白一壶，马上到！
哟，这不是老主顾嘛！
夜市开啦，州桥那边人山人海。
相国寺今天开万姓交易，我去瞧过啦！
客官慢用，面来了——小心烫！
隔壁樊楼又赛灯了，可好看啦。
钱袋子收好呀，街上扒手可多了。
打烊啦各位，明儿请早！
客官住哪间？天字三号宽敞。
刚出锅的肉臊子，香着呢！
马厩我去喂过了，您的马壮实。
瓦舍新来了个说书的，讲三国可带劲了。
客官您走好，明儿再来！
这壶是给您温过的，趁热喝。"""

def load_lines(fname, default_text):
    """读 data/fname；不存在则写默认。返回去重后的行列表。"""
    path = os.path.join(DATA, fname)
    if not os.path.exists(path):
        with open(path, 'w', encoding='utf-8') as f:
            f.write(default_text)
    with open(path, 'r', encoding='utf-8') as f:
        text = f.read()
    seen, out = set(), []
    for line in text.replace('\r\n', '\n').split('\n'):
        line = line.strip()
        if len(line) >= 4 and line not in seen:
            seen.add(line)
            out.append(line)
    return out

# ================= 3. 角色属性（诚实度，动态可改，落盘） =================
ATTR_FILE = os.path.join(DATA, 'npc_attrs.txt')

def load_attrs():
    """npc_attrs.txt：[角色名] 下 诚实度=0~100。缺省80。"""
    attrs, cur = {}, None
    if os.path.exists(ATTR_FILE):
        with open(ATTR_FILE, encoding='utf-8') as f:
            for raw in f:
                line = raw.strip()
                if line.startswith('[') and line.endswith(']'):
                    cur = line[1:-1].strip()
                    attrs.setdefault(cur, {})
                elif cur and '=' in line:
                    k, v = line.split('=', 1)
                    try:
                        attrs[cur][k.strip()] = int(v.strip())
                    except ValueError:
                        pass
    return attrs

def save_attrs(attrs):
    with open(ATTR_FILE, 'w', encoding='utf-8') as f:
        for name, kv in attrs.items():
            f.write('[%s]\n' % name)
            for k, v in kv.items():
                f.write('%s = %d\n' % (k, v))

# ================= 4. 资料解析 =================
def chunk_text(text, max_len=60):
    """纯文本切条：按行，长句按句号折，短于6字丢。"""
    out = []
    for seg in text.replace('\r\n', '\n').split('\n'):
        seg = seg.strip()
        if len(seg) < 6:
            continue
        while len(seg) > max_len:
            cut = seg.rfind('。', 0, max_len)
            cut = cut + 1 if cut > 20 else max_len
            out.append(seg[:cut])
            seg = seg[cut:]
        out.append(seg)
    return out

def parse_markdown(text):
    """Markdown：剥语法壳，标题作条目前缀；'问：…/答：…' 行抽问答对。"""
    pairs, docs, section, pend = [], [], '', None
    for raw in text.replace('\r\n', '\n').split('\n'):
        line = raw.strip()
        if not line or line.startswith('```'):
            continue
        if line.startswith('#'):
            section = line.lstrip('#').strip()
            continue
        s = re.sub(r'^[-*+>\s]+', '', line)
        s = re.sub(r'\*\*|__|`', '', s)
        s = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', s)
        if len(s) < 6:
            continue
        m = re.match(r'^(?:Q|问)\s*[:：]\s*(.+?)\s+(?:A|答)\s*[:：]\s*(.+)$', s)
        if m:
            pairs.append((m.group(1).strip(), m.group(2).strip()))
            continue
        if pend is not None:
            pairs.append((pend, s))
            pend = None
            continue
        if re.match(r'^(?:问|Q)\s*[:：]', s):
            pend = re.sub(r'^(?:问|Q)\s*[:：]\s*', '', s)
            continue
        docs.append((section + '：' + s) if section else s)
    if pend:
        docs.append(pend)
    return pairs, docs

def _walk(obj, dicts, docs):
    """递归走 JSON 树：≥2 个字符串字段的 dict 收进结构库；长字符串叶子收条目。"""
    if isinstance(obj, dict):
        strs = [v for v in obj.values() if isinstance(v, str) and len(v.strip()) >= 2]
        if len(strs) >= 2:
            dicts.append(obj)
        for v in obj.values():
            if isinstance(v, (dict, list)):
                _walk(v, dicts, docs)
            elif isinstance(v, str) and len(v.strip()) >= 6 and len(strs) < 2:
                docs.append(v.strip())
    elif isinstance(obj, list):
        for v in obj:
            _walk(v, dicts, docs)

def _classify_records(dicts):
    """纯结构统计分类（不读键名）：
    枚举字段=值重复率>50%；标识符字段=值几乎唯一且数字/符号占比>40%；
    剩余内容字段：1个→条目，≥2个→问答记录。返回 (qa_dicts, docs)。"""
    if not dicts:
        return [], []
    vals = {}
    for r in dicts:
        for k, v in r.items():
            if isinstance(v, str) and len(v.strip()) >= 2:
                vals.setdefault(k, Counter())[v.strip()] += 1
    meta = {k for k, c in vals.items()
            if c.most_common(1)[0][1] > len(dicts) * 0.5}
    ident = set()
    for k, c in vals.items():
        if k in meta:
            continue
        top = c.most_common(1)[0]
        if top[1] <= 2:
            s = top[0]
            if sum(ch.isdigit() or ch in '-_' for ch in s) / max(len(s), 1) > 0.4:
                ident.add(k)
    qa, docs = [], []
    for r in dicts:
        content = {k: v.strip() for k, v in r.items()
                   if isinstance(v, str) and len(v.strip()) >= 2
                   and k not in meta and k not in ident}
        if len(content) == 1:
            docs.append(next(iter(content.values())))
        elif len(content) >= 2:
            qa.append(content)
    return qa, docs

def parse_any(text):
    """统一入口：JSON/JSONL → (dicts, [], docs)；MD → ([], pairs, docs)；兜底切条。"""
    stripped = text.strip()
    if not stripped:
        return [], [], []
    lines = [l for l in stripped.split('\n') if l.strip()]
    brace = sum(1 for l in lines if l.strip().startswith(('{', '[')))
    if brace >= max(1, len(lines) // 2) or stripped[0] in '{[':
        dicts, docs = [], []
        if brace >= max(1, len(lines) // 2):
            for l in lines:
                if l.startswith('{'):
                    try:
                        _walk(json.loads(l), dicts, docs)
                    except Exception:
                        pass
        else:
            try:
                _walk(json.loads(stripped), dicts, docs)
            except Exception:
                pass
        if dicts or docs:
            return dicts, [], docs
    md_marks = sum(1 for l in lines if l.lstrip().startswith(('#', '-', '*', '+', '>')) or '**' in l)
    if md_marks >= max(2, len(lines) // 4):
        pairs, docs = parse_markdown(stripped)
        if pairs or docs:
            return [], pairs, docs
    return [], [], chunk_text(stripped)

# ================= 5. 相关门槛（堵低信息巧合重叠） =================
_STOP = set('的了是在哪什么谁多少几吗呢啊吧呀为何怎吗？?，。、')

def _content_hits(q, doc):
    """查询与文档的实质字相交数（剔除虚词/标点）。"""
    qs = set(c for c in q if c not in _STOP and c.strip())
    return len(qs & set(doc))

# ================= 6. 检索库 =================
class QABank:
    """显式问答对库：问对问比对，命中原样返回答句。"""
    def __init__(self, pairs):
        self.ans = [a for _, a in pairs]
        self.qv = [encode(u, 'qa') for u, _ in pairs]
    def ask(self, q):
        vq = encode(q, 'qa')
        if not vq or not self.qv:
            return None, '拒', 0
        ranked = sorted((overlap(vq, v), i) for i, v in enumerate(self.qv) if v)
        o1, i1 = ranked[-1]
        o2 = ranked[-2][0] if len(ranked) > 1 else 0
        if o1 < CFG['OV_MIN_QA']:
            return None, '拒', o1
        if o1 - o2 < CFG['MGN_QA']:
            return self.ans[i1], '两可', o1
        return self.ans[i1], '硬判', o1

class AdaptiveBank:
    """结构习得库：不认识键名，字段角色由查询投票归纳，结果缓存=习得。"""
    def __init__(self, name):
        self.name = name
        self.records = []
        self.roles = None
        self.qv = None
    def add(self, obj):
        self.records.append(obj)
        self.qv = None
    def _fields(self):
        cnt = Counter()
        for r in self.records:
            for k, v in r.items():
                if isinstance(v, str) and len(v.strip()) >= 2:
                    cnt[k] += 1
        return [k for k, _ in cnt.most_common(4)]
    def _induce(self, q):
        vq = encode(q, 'qa')
        scored = []
        for f in self._fields():
            s = 0
            for r in self.records[:300]:
                v = r.get(f)
                if isinstance(v, str) and v.strip():
                    s = max(s, overlap(vq, encode(v, 'qa')))
            scored.append((s, f))
        scored.sort(reverse=True)
        qf = scored[0][1]
        rest = [f for f in self._fields() if f != qf]
        if not rest:
            self.roles = (qf, None)
            self.qv = None
            return
        def avglen(f):
            vs = [len(r[f]) for r in self.records[:300] if isinstance(r.get(f), str)]
            return sum(vs) // max(len(vs), 1)
        self.roles = (qf, max(rest, key=avglen))
        self.qv = None
    def ask(self, q):
        if not self.records:
            return None, '拒', 0
        if not self.roles:
            self._induce(q)
        qf, af = self.roles
        if not af:
            return None, '拒', 0
        if self.qv is None:
            self.qv = [encode(r[qf], 'qa') if isinstance(r.get(qf), str) and r[qf].strip()
                       else {} for r in self.records]
        vq = encode(q, 'qa')
        ranked = sorted((overlap(vq, v), i) for i, v in enumerate(self.qv) if v)
        if not ranked:
            return None, '拒', 0
        o1, i1 = ranked[-1]
        o2 = ranked[-2][0] if len(ranked) > 1 else 0
        if o1 < CFG['OV_MIN_QA']:
            return None, '拒', o1
        if o1 - o2 < CFG['MGN_QA']:
            return str(self.records[i1].get(af)), '两可', o1
        return str(self.records[i1].get(af)), '硬判', o1
    def correct(self, qf, af):
        self.roles = (qf, af)
        self.qv = None

class MultiKB:
    """三库合一：结构习得 > 显式问答 > 知识条目，全库最高分，带来源。"""
    def __init__(self):
        self.adapt_banks = []
        self.qa_banks = []
        self.banks = []
        self.catalog = []
    def add_adapt(self, name, dicts):
        """入库前结构分类：内容字段≥2→问答记录；=1→条目。"""
        if not dicts:
            return
        qa, docs = _classify_records(dicts)
        if qa:
            b = AdaptiveBank(name + '·结构集')
            for d in qa:
                b.add(d)
            self.adapt_banks.append((name + '·结构集', b))
            self.catalog.append((name + '·结构集', '结构集', len(qa)))
        if docs:
            self.banks.append((name + '·条目', KBank(docs, 'qa')))
            self.catalog.append((name + '·条目', '条目库', len(docs)))
    def add_qa(self, name, pairs):
        if pairs:
            self.qa_banks.append((name, QABank(pairs)))
            self.catalog.append((name, '问答集', len(pairs)))
    def add_bank(self, name, docs):
        if docs:
            self.banks.append((name, KBank(docs, 'qa')))
            self.catalog.append((name, '条目库', len(docs)))
    def ask(self, q):
        best = (None, '拒', 0, '')
        for src, kb in self.adapt_banks:
            ans, tier, o = kb.ask(q)
            if ans and o > best[2]:
                best = (ans, tier, o, src)
        for src, kb in self.qa_banks:
            ans, tier, o = kb.ask(q)
            if ans and o > best[2]:
                best = (ans, tier, o, src)
        for src, kb in self.banks:
            ans, tier, o = kb.ask(q)
            if ans and o > best[2]:
                best = (ans, tier, o, src)
        return best

# ================= 7. 话术层：按诚实度选话术（演员可说谎，剧组存分镜表） =================
def _bluff(npc, q):
    """编造话术：从角色声线语料里挑最贴题的原句挪用（不生成乱码）。"""
    vq = encode(q, 'bi')
    best, bc = None, None
    for c in npc.corpus:
        vc = encode(c, 'bi')
        cost = 1000 - overlap(vq, vc)
        if bc is None or cost < bc:
            best, bc = c, cost
    return best or (npc.corpus[0] if npc.corpus else '……')

def answer_by_setting(npc, q, truth):
    """按角色诚实度选话术。返回 (台词, 类型)。
    类型：如实/含糊/夸大/编造/认输/拖延 —— 供偏离账定性。"""
    ans, tier, o, src = truth
    h = npc.honesty
    if tier == '硬判' and o >= 800:
        if h >= 80:
            return '「%s」【%s %d‰】' % (ans, src, o), '如实'
        if h >= 40:
            return '「%s。」' % ans, '如实'
        return '「%s——依我看，错不了。」' % ans, '如实'
    if ans:                                     # 两可：库里有相关的
        if h >= 60:
            return '「相关的有一条——%s。你自个儿斟酌。」' % ans, '如实'
        if h >= 30:
            return '「大概……%s，这么个说法吧。」' % ans, '含糊'
        return '「%s——这我知道，一清二楚。」' % ans, '夸大'
    # 库中无载
    if h >= 60:
        return '「这个孙某可说不准，不敢乱讲。」', '认输'
    if h >= 30:
        return '「嗯……这个嘛，回头替你问问旁的。」', '拖延'
    return '「%s——这还用问？」' % _bluff(npc, q), '编造'

def log_deviation(sim, npc, q, truth, kind, line):
    """偏离账：角色每句偏离真值的话记内存+落盘。模拟器的诚实。"""
    sim.last_truth = (q, truth)
    if kind in ('编造', '夸大'):
        ans, tier, o, src = truth
        t = '账本：%s' % ('无载' if not ans else '%s %d‰' % (tier, o))
        rec = '[T%d] %s 答「%s…」｜%s｜类型：%s' % (sim.turn, npc.name, line[:30], t, kind)
        sim.deviations.append(rec)
        with open(DEVLG, 'a', encoding='utf-8') as f:
            f.write(rec + '\n')

# ================= 8. 客栈实例 =================
QW = ('多少', '什么', '谁', '哪', '几时', '何时', '怎么', '为什么', '几', '？', '?')

class InnSim:
    def __init__(self):
        kb_docs = load_lines('kb_kezhan.txt', DEFAULT_KB)
        sun = load_lines('npc_sun.txt', DEFAULT_SUN)
        yun = load_lines('npc_yun.txt', DEFAULT_YUN)

        self.world = World()
        self.mem = MemBank()
        self.npcs = [NPC('孙掌柜', sun, 'uni'), NPC('云娘', yun, 'uni')]
        set_voice_idf(self.npcs)

        # 诚实度：数据层设定，非代码写死。NPC 上挂属性（无则读表）
        self.attrs = load_attrs()
        for n in self.npcs:
            try:
                n.honesty = self.attrs.get(n.name, {}).get('诚实度', 80)
            except Exception:
                self.attrs[n.name] = {'诚实度': 80}
                n.honesty = 80

        self.kb = MultiKB()
        self.kb.add_bank('客栈设定', kb_docs)
        if os.path.isdir(LOADS):
            for fn in sorted(os.listdir(LOADS)):
                if not fn.endswith('.txt'):
                    continue
                try:
                    with open(os.path.join(LOADS, fn), encoding='utf-8', errors='ignore') as f:
                        raw = f.read()
                    dicts, pairs, docs = parse_any(raw)
                    name = fn[:-4]
                    self.kb.add_adapt(name, dicts)
                    self.kb.add_qa(name, pairs)
                    self.kb.add_bank(name, docs)
                except Exception:
                    pass

        self.turn = 0
        self.last_mid = -1
        self.last_truth = None
        self.deviations = []
        w = self.world
        for act, delta in [('住店', {'GOLD': -20}),
                           ('点一壶酒', {'GOLD': -10, 'ITEM+': '梨花白'}),
                           ('吃碗面', {'GOLD': -5, 'ITEM+': '阳春面'}),
                           ('去街上', {'POS': '街上'})]:
            w.trans.append([w.snap(), enc_uni(act), dict(delta), 9, True, w.cond()])

    def _remember(self, vq, text):
        mid = self.mem.remember(vq, text)
        self.last_mid = mid
        for n in self.npcs:
            n.known.add(mid)

    def _ledger(self, delta):
        if not delta:
            return ''
        parts = []
        for k, v in delta.items():
            if k == 'POS': parts.append('位置→' + v)
            elif k == 'ITEM+': parts.append('物品+' + v)
            elif k == 'ITEM-': parts.append('物品-' + v)
            else: parts.append('%s%+d' % (k, v))
        return ('（账本：%s ｜ 金币剩%d，物品：%s）'
                % ('，'.join(parts), self.world.slots['GOLD'],
                   '/'.join(self.world.items) or '无'))

    def reply(self, npc, vq):
        """声线票：语料原句里挑最合的，无随机。"""
        best, best_cost = None, None
        for c in npc.corpus:
            vc = encode(c, 'bi')
            cost = (1000 - cos_int(vc, npc.voice)) + (1000 - overlap(vq, vc))
            if best_cost is None or cost < best_cost:
                best, best_cost = c, cost
        return best or '……'

    def command(self, text):
        if text.startswith('/问'):
            q = text[2:].strip()
            truth = self.kb.ask(q)
            n = self.npcs[0]
            line, kind = answer_by_setting(n, q, truth)
            log_deviation(self, n, q, truth, kind, line)
            return '%s：%s' % (n.name, line)
        if text == '/库':
            if not self.kb.catalog:
                return '库为空'
            out = ['== 资料库清单 ==']
            for name, kind_, n in self.kb.catalog:
                out.append('[%s] %s：%d' % (kind_, name, n))
            for name, b in self.kb.adapt_banks:
                out.append('    └ 角色归纳：%s' % (b.roles,))
            return '\n'.join(out)
        if text == '/状态':
            return self._ledger({'POS': self.world.place}) or '账本空'
        if text == '/真相':
            out = ['== 偏离账（演员说谎，分镜表在此）==']
            if self.last_truth:
                q, (ans, tier, o, src) = self.last_truth
                out.append('上一问：%s → 账本判定：%s %d‰ %s'
                           % (q, tier, o, ('来源 ' + src) if src else '无载'))
            else:
                out.append('尚无提问记录')
            out += (self.deviations[-10:] or ['（无偏离记录）'])
            return '\n'.join(out)
        if text.startswith('/设定'):
            p = text.split()
            if len(p) < 4 or p[2] != '诚实度':
                return '用法：/设定 角色名 诚实度 0~100'
            name, val = p[1], max(0, min(100, int(p[3]) if p[3].isdigit() else -1))
            for n in self.npcs:
                if n.name == name:
                    n.honesty = val
                    self.attrs.setdefault(name, {})['诚实度'] = val
                    save_attrs(self.attrs)
                    return '%s 诚实度已设为 %d（已回写 npc_attrs.txt，重启保留）' % (name, val)
            return '没有这个角色：%s' % p[1]
        if text.startswith('/指正认知'):
            p = text.split(maxsplit=2)
            if len(p) < 3: return '用法：/指正认知 角色名 关键词'
            return correct_cognition(self, p[1], p[2])
        if text.startswith('/指正声线'):
            p = text.split(maxsplit=2)
            if len(p) < 3: return '用法：/指正声线 角色名 一句话'
            return correct_voice(self, p[1], p[2])
        if text.startswith('/指正状态'):
            p = text.split(maxsplit=2)
            if len(p) < 3: return '用法：/指正状态 动作文本 delta（例：跳城墙 HP-5）'
            self.world.correct_trans(p[1], parse_delta(p[2]))
            return '转移表已修正'
        if text.startswith('/指正格式'):
            p = text.split(maxsplit=3)
            if len(p) < 4: return '用法：/指正格式 资料名 问字段 答字段'
            for name, b in self.kb.adapt_banks:
                if name == p[1]:
                    b.correct(p[2], p[3])
                    return '《%s》角色已指正：问=%s 答=%s' % (p[1], p[2], p[3])
            return '没找到结构集：%s' % p[1]
        if text == '/重置':
            self.world = World()
            self.mem = MemBank()
            self.turn = 0
            self.last_mid = -1
            self.last_truth = None
            self.deviations = []
            return '账本与记忆已清空'
        return ('指令不认识。可用：/问 /库 /状态 /真相 /设定 /重置 '
                '/指正认知 /指正声线 /指正状态 /指正格式')

    def turn_once(self, text):
        if text.startswith('/'):
            return self.command(text)
        self.turn += 1
        vq = enc_uni(text)
        # ① 问句形态：算真值 → 角色按诚实度说话 → 记偏离账
        if any(q in text for q in QW):
            truth = self.kb.ask(text)
            n = self.npcs[0]
            line, kind = answer_by_setting(n, text, truth)
            log_deviation(self, n, text, truth, kind, line)
            return '%s：%s' % (n.name, line)
        # ② 世界意图
        intent, tier, d = route_intent(text)
        if tier != '拒':
            delta = self.world.step(text)
            self._remember(vq, text)
            reps = ' ｜ '.join(self.reply(n, vq) for n in self.npcs if not n.absent)
            led = self._ledger(delta)
            return reps + (' ' + led if led else '')
        # ③ 日常聊天
        name, ct, rep = chat(text)
        if ct != '拒':
            self._remember(vq, text)
            return rep
        # ④ 短输入当实体查询再试 KB（同样走诚实度话术）
        if len(text.strip()) <= 8:
            truth = self.kb.ask(text)
            ans = truth[0]
            if ans and _content_hits(text, ans) >= 2:
                n = self.npcs[0]
                line, kind = answer_by_setting(n, text, truth)
                log_deviation(self, n, text, truth, kind, line)
                return '%s：%s' % (n.name, line)
        # ⑤ 兜底
        self._remember(vq, text)
        return '孙掌柜摆摆手：「这孙某可说不准。」云娘笑道：「客官说点别的呗！」'

sim = InnSim()

# ================= 9. 网页 =================
PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>悦来客栈·汴京</title>
<style>body{background:#1e1f22;color:#e6e1cf;font-family:sans-serif;max-width:640px;margin:0 auto;padding:20px}
h2{color:#c9a227}.msg{margin:8px 0;padding:8px 12px;border-radius:10px;max-width:85%;white-space:pre-wrap}
.me{background:#3a5a40;margin-left:auto}.sys{background:#333}
#box{display:flex;gap:8px;margin-top:16px}
input,textarea{background:#2a2b2f;color:#eee;border:1px solid #555;border-radius:8px;padding:10px}
input{flex:1}button{padding:10px 18px;border-radius:8px;border:0;background:#c9a227;color:#222;font-weight:bold;cursor:pointer}
#up{display:none;flex-direction:column;gap:8px;margin-top:12px}
textarea{width:100%;height:120px;resize:vertical}
.row{display:flex;gap:8px}.tag{font-size:12px;color:#8a7}
#drop{border:2px dashed #555;border-radius:8px;padding:14px;text-align:center;color:#888}</style></head>
<body><h2>悦来客栈 · 汴京御街</h2>
<button onclick="let u=document.getElementById('up');u.style.display=u.style.display=='flex'?'none':'flex'">📚 资料</button>
<span class="tag">JSON/JSONL/MD/TXT 自动识别；落盘保存；答案带来源；角色有诚实度（/设定 可改，/真相 查偏离账）</span>
<div id="up"><div id="drop">把文件拖到这里，或直接在下面粘贴</div>
<textarea id="ta" placeholder="粘贴资料…"></textarea>
<div class="row"><input id="nm" placeholder="资料名（如：东京梦华录）" style="flex:1">
<button onclick="upload()">入库</button></div></div>
<div id="log"></div>
<div id="box"><input id="t" placeholder="行动、闲聊或提问…（/问 /库 /真相 /设定 /状态 /重置）" autofocus><button onclick="send()">送</button></div>
<script>const log=document.getElementById('log');
function add(w,c){const d=document.createElement('div');d.className='msg '+c;d.textContent=w;log.appendChild(d);window.scrollTo(0,document.body.scrollHeight);}
async function post(url,body){const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});return r.json();}
async function send(){const t=document.getElementById('t');const v=t.value.trim();if(!v)return;add(v,'me');t.value='';
const j=await post('/api',{msg:v});add(j.reply,'sys');}
async function upload(){const ta=document.getElementById('ta');const nm=document.getElementById('nm').value||'外来资料';
const txt=ta.value.trim();if(!txt){alert('先粘贴或拖入资料');return;}
const j=await post('/upload',{name:nm,text:txt});add('📖 '+j.reply,'sys');ta.value='';}
const drop=document.getElementById('drop');
drop.addEventListener('dragover',e=>e.preventDefault());
drop.addEventListener('drop',async e=>{e.preventDefault();const f=e.dataTransfer.files[0];if(!f)return;
const txt=await f.text();document.getElementById('nm').value=f.name.replace(/\\.[^.]+$/,'');ta.value=txt;});
document.getElementById('t').addEventListener('keydown',e=>{if(e.key==='Enter')send();});
add('（北宋·汴京·悦来客栈。孙掌柜在柜台后拨算盘，云娘正擦着桌子。）','sys');
add('试一试：住店一晚 / 点一壶酒 / 州桥夜市到几点 / 悦来客栈 / 大观园在哪 / /真相','sys');</script></body></html>"""

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(PAGE.encode('utf-8'))

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        data = json.loads(body.decode('utf-8'))
        if self.path == '/upload':
            raw = data.get('text', '')
            name = (data.get('name') or '外来资料').strip()
            safe = ''.join(c for c in name if c not in '\\/:*?"<>|') or '外来资料'
            dicts, pairs, docs = parse_any(raw)
            sim.kb.add_adapt(safe, dicts)
            sim.kb.add_qa(safe, pairs)
            sim.kb.add_bank(safe, docs)
            with open(os.path.join(LOADS, safe + '.txt'), 'a', encoding='utf-8') as f:
                f.write(raw.rstrip() + '\n')
            reply = ('📖《%s》入库完成：结构记录 %d / 问答对 %d / 知识条目 %d。'
                     '发 /库 可查验。' % (safe, len(dicts), len(pairs), len(docs)))
        else:
            try:
                reply = sim.turn_once(data.get('msg', ''))
            except Exception as e:
                reply = '（店里一阵骚乱：%s）' % e
        out = json.dumps({'reply': reply}, ensure_ascii=False).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass

if __name__ == '__main__':
    srv = HTTPServer(('127.0.0.1', 8000), H)
    threading.Thread(target=webbrowser.open, args=('http://127.0.0.1:8000',), daemon=True).start()
    print('悦来客栈已开张：http://127.0.0.1:8000  （Ctrl+C 关店）')
    print('语料目录：%s' % DATA)
    srv.serve_forever()
