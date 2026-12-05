# ============================================================
#  thucnews_robust_judge.py —— 拨槽 + 重叠率拒判 + 鲁棒两可线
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

# 新增：计算两个向量的非零槽重叠率（千分位）
def overlap_rate(v, c):
    if sum(v) == 0 or sum(c) == 0: return 0
    inter = sum(1 for a, b in zip(v, c) if a > 0 and b > 0)
    union = sum(1 for a, b in zip(v, c) if a > 0 or b > 0)
    return (inter * 1000) // union if union > 0 else 0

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
        out = []
        for name, c in self.protos.items():
            d = dissim_scaled(v, c, self.n[name])
            ov = overlap_rate(v, c)
            out.append((d, ov, name))
        return v, sorted(out)
    # 为兼容之前的逻辑，保留个只拿距离的
    def ranked_dist(self, text):
        v = encode(text)
        out = [(dissim_scaled(v, c, self.n[name]), name) for name, c in self.protos.items()]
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

    # 1. 拨槽
    print(f">>> 拨槽中...")
    for t, y in cal_set:
        v, r = ai.ranked_dist(t)
        if r[0][1] != y and r[0][0] <= 969:  # 用初始 far 找错判
            w = r[0][1]
            slots_info = find_best_slots(v, ai.protos[y], ai.protos[w], TOPK)
            for _, s, diff in slots_info:
                if diff < 0:
                    ai.protos[y][s] = max(0, ai.protos[y][s] + DELTA)
                else:
                    ai.protos[w][s] = max(0, ai.protos[w][s] - DELTA)

    # 2. 校准（基于拨槽后）
    ds = sorted(ai.ranked_dist(t)[1][0][0] for t, _ in cal_set)
    far = ds[-1] + 30
    ovs = sorted(ai.ranked(t)[1][0][1] for t, _ in cal_set)
    # 取重叠率的 5% 分位数作为下限（容忍 5% 的极端短文本）
    ov_min = ovs[int(len(ovs) * 0.05)]
    print(f"[校准] far={far}‰, 最小重叠率下限={ov_min}‰\n")

    # 3. 判决测试
    ok, rej, ab = 0, 0, 0
    for t, y in rep_set:
        v, r = ai.ranked(t)
        d, ov, name = r[0]
        margin = (r[1][0] - d) * 1000 // max(1, r[1][0]) if len(r) >= 2 else 1000
        
        if ov < ov_min:          # 重叠率过低，拒判
            rej += 1
        elif margin < 9:         # 两可线极值
            ab += 1
        else:
            ok += (name == y)

    print(f"===== 鲁棒判决成绩 =====")
    print(f"硬判正确 {ok}/1307 ({ok*100//1307}%) | 两可 {ab} | 拒判 {rej}")

    # 4. OOD 测试
    print("\n===== OOD 测试 =====")
    ood_texts = [
        "This is a completely unrelated English text about quantum physics and black holes.",
        "asdkjfhaskjdfhkajsdfhkajsdfhaksjdfhkajsdfhk",
        "1234567890 !@#$%^&*()_+-=[]{}|;':,./<>?",
        "The quick brown fox jumps over the lazy dog.",
        "Lorem ipsum dolor sit amet, consectetur adipiscing elit."
    ]
    ood_rej = 0
    for t in ood_texts:
        _, r = ai.ranked(t)
        d, ov, name = r[0]
        is_rej = ov < ov_min or d > far
        if is_rej: ood_rej += 1
        print(f"  距离 {d}‰ 重叠 {ov}‰ → {'[拒判]' if is_rej else '强行归类:'+name}")
    print(f"OOD 拒判率: {ood_rej}/{len(ood_texts)}")
