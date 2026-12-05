# -*- coding: utf-8 -*-
"""
整数魔方 · 推理端 v2
修复：①打分权重倒转（bigram主力/码本修正）②循环击破+滑窗惩罚 ③分类区分度加权
缓存不需重训。
"""
import os, sys, pickle

HERE  = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache", "mc_cache.pkl")
with open(CACHE, "rb") as f:
    C = pickle.load(f)

V   = C["params"]["V"];  D = C["params"]["D"]
WIN = C["params"]["WIN"]; TOPK = C["params"]["TOPK"]; K = C["params"]["K"]
char2id, id2ch = C["char2id"], C["id2ch"]
slots, cb, cb_cnt  = C["slots"], C["cb"], C["cb_cnt"]
bigram, cat_cnt    = C["bigram"], C["cat_cnt"]
WEIGHTS = (8, 4, 2, 1)

def encode(text):
    return [char2id[c] for c in text if c in char2id]

def l1(a, b, dims):
    s = 0
    for d in range(dims):
        v = a[d] - b[d]
        s += v if v >= 0 else -v
    return s

def attention_agg(ids, t):
    lo = t - WIN if t >= WIN else 0
    q = slots[ids[t-1]*D: ids[t-1]*D + D]
    scored = []
    for i in range(lo, t):
        c = ids[i]
        row = slots[c*D: c*D + D]
        scored.append((l1(q, row, D), t - i, c))
    scored.sort()
    agg = [0]*D
    for w, (_, _, c) in zip(WEIGHTS, scored[:TOPK]):
        row = slots[c*D: c*D + D]
        sh = {8:3, 4:2, 2:1, 1:0}[w]
        for d in range(D): agg[d] += row[d] << sh
    for d in range(D):
        agg[d] >>= 4
    return agg

def nearest(agg):
    coarse = []
    for e in range(K):
        row = cb[e]
        s = 0
        for d in range(0, D, 2):
            v = agg[d] - row[d]
            s += v if v >= 0 else -v
        coarse.append((s, e))
    coarse.sort()
    best, bd = coarse[0][1], None
    for _, e in coarse[:8]:
        s = l1(agg, cb[e], D)
        if bd is None or s < bd:
            bd, best = s, e
    return best

# ---------- 分类 v2：封顶 + 区分度加权（全程移位，无乘法） ----------
def _conc_tables():
    """每字：最大类计数、总计。区分度 = 最大类占比，移位成档 0~3"""
    mx = [0]*V; tot = [0]*V
    for acc in cat_cnt.values():
        for v in range(V):
            c = acc[v]
            if c > mx[v]: mx[v] = c
            tot[v] += c
    shift = [3]*V   # 默认撒匀的字：贡献 >>3 降权
    for v in range(V):
        t = tot[v]
        if t <= 0: continue
        # 占比 = mx<<3 // tot  → 0~8；≥6 档0（全保留），≥3 档1，≥1 档2，否则档3
        r = (mx[v] << 3) // t
        shift[v] = 0 if r >= 6 else 1 if r >= 3 else 2 if r >= 1 else 3
    return shift

SHIFT = _conc_tables()

def classify(text):
    ids = encode(text)
    if not ids:
        return None
    cnt = {}
    for v in ids:
        cnt[v] = cnt.get(v, 0) + 1
    ranks = []
    for cat, acc in cat_cnt.items():
        s = 0
        for v, k in cnt.items():
            # 出现次数封顶4（防止长文被虚词撑爆）+ 区分度移位
            cap = k if k < 4 else 4
            s += (acc[v] >> SHIFT[v]) * cap if False else cap * (acc[v] >> SHIFT[v])
        ranks.append((s, cat))
    ranks.sort(reverse=True)
    (s1, c1), (s2, c2) = ranks[0], ranks[1]
    margin = s1 - s2
    conf = 7 if margin > (s1 >> 1) else 6 if margin > (s1 >> 2) else \
           5 if margin > 0 else 4
    return c1, conf, margin, c2

# ---------- 续写 v2：bigram 主力 + 循环击破 + 滑窗惩罚 ----------
def generate(prompt, n=60):
    ids = encode(prompt)
    if not ids:
        ids = [1]
    out = []
    for _ in range(n):
        t = len(ids)
        agg = attention_agg(ids, t)
        e = nearest(agg)
        cnt = cb_cnt[e]
        base = bigram[ids[-1]*V: ids[-1]*V + V]
        recent = ids[-8:]
        cands = []
        for v in range(1, V):
            s = (base[v] << 3) + cnt[v]        # ① 倒转：bigram×8 主力，码本×1 修正
            if s <= 0:
                continue
            pen = 0
            for r in recent:                   # ② 滑窗惩罚：近8字里每现一次 −24
                if r == v:
                    pen += 24
            cands.append((s - pen, v))
        if not cands:
            break
        cands.sort(reverse=True)
        # ② 循环击破：最后两字与再往前两字成环 → 禁续环候选
        if len(ids) >= 4 and ids[-2:] == ids[-4:-2]:
            banned = {ids[-1], ids[-2]}
            alt = [c for c in cands if c[1] not in banned]
            if alt:
                cands = alt
        s1, b1 = cands[0]
        ids.append(b1); out.append(b1)
    return prompt + "".join(id2ch[v] for v in out)

def main():
    if len(sys.argv) > 1:
        print(generate(" ".join(sys.argv[1:])))
        return
    n = 60
    print("整数魔方 AI v2 已装载（词表 %d，码本 %d）" % (V, K))
    print("指令：/n 数字 改长度，/quit 退出")
    while True:
        try:
            line = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not line: continue
        if line == "/quit": break
        if line.startswith("/n"):
            try:
                n = max(1, int(line.split()[1])); print("长度=%d" % n)
            except IndexError:
                print("用法：/n 100")
            continue
        r = classify(line)
        if r:
            print("【分类】%s（置信 %d/7，领先 %d，次选 %s）" % (r[0], r[1], r[2], r[3]))
        print("【续写】" + generate(line, n))

if __name__ == "__main__":
    main()
