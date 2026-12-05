# ============================================================
#  thucnews_final_judge.py —— 拨槽魔方 + 两阶段判决 + OOD 拒判测试
# ============================================================
import os, re, hashlib, glob
from collections import Counter

DATA_DIR  = r"C:\Users\ZdcUp\Downloads\THUCNews\THUCNews"
PER_TRAIN = 800
PER_TEST  = 200
SLOTS, CAP, MAXLEN = 4096, 100, 500
DELTA, TOPK = 100, 15

def _h(s):
    return int(hashlib.md5(s.encode()).hexdigest(), 16) % SLOTS

def encode(text):
    t = re.sub(r'\s+', '', text)[:MAXLEN]
    v = [0] * SLOTS
    for i, ch in enumerate(t):
        v[_h(ch)] += 1
        if i + 1 < len(t):
            v[_h(t[i:i+2])] += 1
    return [x if x <= CAP else CAP for x in v]

def dissim_scaled(v, c, n):
    l1 = sum(abs(n * a - b) for a, b in zip(v, c))
    s = n * sum(v) + sum(c)
    return (l1 * 1000 // s) if s > 0 else 1000

class AI:
    def __init__(self):
        self.protos = {}
        self.n = Counter()
    def align(self, text, lab):
        v = encode(text)
        if lab not in self.protos:
            self.protos[lab] = v[:]
        else:
            self.protos[lab] = [a + b for a, b in zip(self.protos[lab], v)]
        self.n[lab] += 1
    def ranked(self, text):
        v = encode(text)
        out = [(dissim_scaled(v, c, self.n[name]), name)
               for name, c in self.protos.items()]
        return v, sorted(out)

def fix_label(name):
    try:
        r = name.encode('gbk').decode('utf-8')
        if sum(1 for c in r if ord(c) > 0x4E00) >= 2:
            return r
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    return name

def load_data():
    subs = [d for d in sorted(glob.glob(os.path.join(DATA_DIR, '*')))
            if os.path.isdir(d) and not d.startswith('.')]
    labels = [fix_label(os.path.basename(d)) for d in subs]
    tr, te = {}, {}
    for d, lab in zip(subs, labels):
        files = sorted(glob.glob(os.path.join(d, '*.txt')))[:PER_TRAIN + PER_TEST]
        texts = []
        for fp in files:
            t = open(fp, encoding='utf-8', errors='ignore').read()
            if len(t.strip()) >= 50:
                texts.append(t)
        tr[lab] = texts[:PER_TRAIN]
        te[lab] = texts[PER_TRAIN:PER_TRAIN + PER_TEST]
    return tr, te, labels

def find_best_slots(v, true_c, wrong_c, topk):
    gains = []
    for s in range(SLOTS):
        a = v[s]
        if a == 0: continue
        diff = true_c[s] - wrong_c[s]
        g = abs(diff) * a
        if g > 0:
            gains.append((g, s, diff))
    gains.sort(reverse=True)
    return gains[:topk]

if __name__ == '__main__':
    tr, te, labels = load_data()
    ai = AI()
    for lab in labels:
        for t in tr.get(lab, []):
            ai.align(t, lab)

    cal_set, rep_set = [], []
    for lab in labels:
        items = [(t, lab) for t in te.get(lab, [])]
        cal_set += items[::2]
        rep_set += items[1::2]

    ds = sorted(ai.ranked(t)[1][0][0] for t, _ in cal_set)
    far = ds[-1] + 30
    print(f"[基线] far={far}‰\n")

    # ================= 1. 拨槽阶段 =================
    print(f">>> 正在拨槽: DELTA={DELTA}, TOPK={TOPK} ...")
    for t, y in cal_set:
        v, r = ai.ranked(t)
        if r[0][1] != y and r[0][0] <= far:
            w = r[0][1]
            tc = ai.protos[y]
            wc = ai.protos[w]
            slots_info = find_best_slots(v, tc, wc, TOPK)
            for _, s, diff in slots_info:
                if diff < 0:
                    ai.protos[y][s] = max(0, ai.protos[y][s] + DELTA)
                else:
                    ai.protos[w][s] = max(0, ai.protos[w][s] - DELTA)

    # ================= 2. 重新校准 far 和 margin =================
    # 拨过槽后，距离分布变了，必须重新数阈值
    ds2 = sorted(ai.ranked(t)[1][0][0] for t, _ in cal_set)
    far2 = ds2[-1] + 30
    print(f"[拨槽后重校准] far={far2}‰ (原 {far}‰)")

    ms = []
    for t, y in cal_set:
        _, r = ai.ranked(t)
        if r[0][1] == y:
            ms.append((r[1][0] - r[0][0]) * 1000 // max(1, r[1][0]))
    ms.sort()
    mgn = ms[int(len(ms) * 0.10)] if ms else 0
    print(f"[拨槽后重校准] 两可线 mgn={mgn}‰\n")

    # ================= 3. 两阶段判决测试 =================
    conf, ok, rej, ab = Counter(), 0, 0, 0
    for t, y in rep_set:
        _, r = ai.ranked(t)
        name, d = r[0][1], r[0][0]
        margin = (r[1][0] - d) * 1000 // max(1, r[1][0]) if len(r) >= 2 else 1000
        
        if margin < mgn:
            ab += 1; conf[(y, "两可")] += 1
        elif d > far2:
            rej += 1; conf[(y, "拒判")] += 1
        else:
            conf[(y, name)] += 1
            ok += (name == y)
            
    print("===== 两阶段判决成绩 =====")
    print(f"硬判正确 {ok}/1307 ({ok*100//1307}%) | 两可 {ab} | 拒判 {rej}")

    # ================= 4. OOD 拒判测试 =================
    print("\n===== OOD 拒判测试 (塞入无关文本) =====")
    ood_texts = [
        "This is a completely unrelated English text about quantum physics and black holes.",
        "asdkjfhaskjdfhkajsdfhkajsdfhaksjdfhkajsdfhk",
        "1234567890 !@#$%^&*()_+-=[]{}|;':,./<>?",
        "The quick brown fox jumps over the lazy dog.",
        "Lorem ipsum dolor sit amet, consectetur adipiscing elit."
    ]
    ood_rejected = 0
    for t in ood_texts:
        _, r = ai.ranked(t)
        d = r[0][0]
        is_rej = d > far2
        if is_rej: ood_rejected += 1
        print(f"  OOD 样本 → 距离 {d}‰ {'[拒判]' if is_rej else '[强行归类:' + r[0][1] + ']'}")
    print(f"OOD 拒判率: {ood_rejected}/{len(ood_texts)}")
