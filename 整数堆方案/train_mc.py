# -*- coding: utf-8 -*-
"""
整数魔方 · 训练端
==================
按《矩阵换成整数魔方》§9 施工图实现，全程只用：整数、加法、比较、移位。
零浮点、零矩阵乘、零梯度、零反向传播。

§9 映射逐项落地：
  注意力打分  = 逐槽整数 |差值| 加总（加比）
  softmax    = 排序取前4名，拨档位 {8,4,2,1}
  权重V聚合   = 槽位按档位移位累加 >>4，合成"上下文槽"（上版缺失，已补）
  词嵌入      = 共现频次填锚点槽位表（数频次、填表）
  输出层      = VQ码本条目 → 下一字频次表，整数比较取最大
  训练       = 码本竞争拨槽（赢者向上下文挪整数步，步长按epoch右移衰减）
              + 循环到稳定（码本漂移量=0 自动提前停）
  剪枝       = 粗筛16槽→细筛全槽（§九：比较次数平方级，靠分档剪枝缓解）

用法：
  python train_mc.py C:\\Users\\ZdcUp\\Downloads\\THUCNews\\THUCNews
产物：
  cache/mc_cache.pkl  →  推理端 ai.py 读它
"""

import os, sys, time, pickle
from array import array

# ============ 参数（全是整数） ============
VOCAB   = 3000   # 词表：最高频汉字数
D       = 32     # 槽位数 = 锚点数（§二：固定数量的一排格子）
WIN     = 8      # 注意力窗口：看前8字
TOPK    = 4      # 注意力只取前4名（softmax→分档）
K       = 128    # VQ码本条目数
ETA     = 2      # 拨槽步长（整数），按epoch右移衰减
EPOCHS  = 2      # 拨槽循环遍数；漂移=0提前停
RAD     = 3      # 共现半径（填表窗口）
MAX_DOCS_PER_CAT = 150  # 每类取多少篇；0=全部（全部则慢）
CHARS_PER_DOC    = 128  # 每篇取前多少字
MIN_FREQ = 20    # 入词表最低频次
UNK = 0
HERE  = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache", "mc_cache.pkl")

WEIGHTS = (8, 4, 2, 1)   # 注意力档位（§九）

# ============ 语料读取 ============
def read_text(path):
    for enc in ("utf-8", "gb18030", "gbk"):
        try:
            with open(path, encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, UnicodeError):
            continue
    return ""

def iter_docs(root, per_cat):
    """流式扫语料：类别文件夹名 = 标签（§四：文件夹分类本身就是相似度表彰）"""
    cats = sorted(d for d in os.listdir(root)
                  if os.path.isdir(os.path.join(root, d)))
    if not cats:
        sys.exit("错误：%s 下没有类别文件夹" % root)
    for cat in cats:
        cdir = os.path.join(root, cat)
        n = 0
        for fn in sorted(os.listdir(cdir)):
            if per_cat and n >= per_cat:
                break
            p = os.path.join(cdir, fn)
            if os.path.isfile(p):
                yield cat, read_text(p)
                n += 1

# ============ 第0遍：数频次 → 定词表、定锚点 ============
def scan_freq(root):
    t0 = time.time()
    freq = {}
    ndoc = 0
    for cat, text in iter_docs(root, MAX_DOCS_PER_CAT):
        ndoc += 1
        for ch in text:
            if not ch.isspace():
                freq[ch] = freq.get(ch, 0) + 1
    items = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))
    vocab_chars = [ch for ch, c in items if c >= MIN_FREQ][:VOCAB - 1]
    char2id = {ch: i + 1 for i, ch in enumerate(vocab_chars)}  # 0=UNK
    id2ch = ["<unk>"] + vocab_chars
    print("[第0遍] 文档%d 篇，去重字符%d 个，词表%d 字，耗时%.0fs"
          % (ndoc, len(freq), len(id2ch), time.time() - t0))
    return char2id, id2ch

# ============ 填表：共现频次 → 锚点槽位表（词嵌入=查表/填表） ============
def build_slots(root, char2id):
    t0 = time.time()
    V, D, R = VOCAB, D_, RAD
    anchors = list(range(1, D + 1))          # 锚点 = 词表前 D 个最高频字
    anchor_pos = {a: d for d, a in enumerate(anchors)}
    slots = bytearray(V * D)                 # 整数槽位表
    for _, text in iter_docs(root, MAX_DOCS_PER_CAT):
        ids = [char2id[c] for c in text if c in char2id]
        L = len(ids)
        for i in range(L):
            a = ids[i]
            base = a * D                     # 此处 * 仅作寻址，非模型运算
            hi = i + R + 1 if i + R + 1 < L else L
            for j in range(i + 1, hi):
                d = anchor_pos.get(ids[j])
                if d is not None:
                    ix = base + d
                    if slots[ix] < 255:      # 比较封顶，不溢出
                        slots[ix] += 1
    # 整数压缩：低段保分辨率，高段右移（全程加减比较移位）
    for ix in range(V * D):
        c = slots[ix]
        if c >= 64:
            c = 64 + ((c - 64) >> 2)
            slots[ix] = 255 if c > 255 else c
    print("[填表] 槽位表 %d×%d 建成，耗时%.0fs" % (V, D, time.time() - t0))
    return slots, anchors

D_ = 32  # 槽位常量（build_slots 用）

# ============ 整数注意力 + V聚合 + 码本竞争拨槽 ============
def l1(a, b, dims):
    """加比：逐槽 |差值| 加总，只有减法、比较、加法"""
    s = 0
    for d in range(dims):
        v = a[d] - b[d]
        s += v if v >= 0 else -v
    return s

def attention_agg(ids, t, slots, q):
    """打分→前4名→按档位移位累加→上下文槽（V聚合，输出0~255）"""
    lo = t - WIN if t >= WIN else 0
    scored = []
    for i in range(lo, t):
        c = ids[i]
        row = slots[c * D_: c * D_ + D_]
        scored.append((l1(q, row, D_), t - i, c))   # 平分时近者胜
    scored.sort()
    agg = [0] * D_
    for w, (_, _, c) in zip(WEIGHTS, scored[:TOPK]):
        row = slots[c * D_: c * D_ + D_]
        if w == 8:
            for d in range(D_): agg[d] += row[d] << 3
        elif w == 4:
            for d in range(D_): agg[d] += row[d] << 2
        elif w == 2:
            for d in range(D_): agg[d] += row[d] << 1
        else:
            for d in range(D_): agg[d] += row[d]
    for d in range(D_):
        agg[d] >>= 4                                 # ÷16，压回 0~255
    return agg

def nearest_entry(agg, cb):
    """VQ：粗筛（隔槽）→ 细筛（全槽），分档剪枝"""
    coarse = []
    for e in range(K):
        row = cb[e]
        s = 0
        for d in range(0, D_, 2):
            v = agg[d] - row[d]
            s += v if v >= 0 else -v
        coarse.append((s, e))
    coarse.sort()
    best, bd = coarse[0][1], None
    for _, e in coarse[:8]:
        s = l1(agg, cb[e], D_)
        if bd is None or s < bd:
            bd, best = s, e
    return best

def train_epoch(root, char2id, slots, cb, cb_cnt, bigram, cat_cnt, eta):
    """一遍语料：注意力→VQ→拨槽→填频次。返回码本漂移量（循环到稳定的判据）"""
    drift = tokens = 0
    for cat, text in iter_docs(root, MAX_DOCS_PER_CAT):
        ids = [char2id[c] for c in text[:CHARS_PER_DOC] if c in char2id]
        L = len(ids)
        if L < 2:
            continue
        acc = cat_cnt.get(cat)
        if acc is not None:
            for v in ids:
                acc[v] += 1
        for t in range(1, L):
            prev, nxt = ids[t - 1], ids[t]
            q = slots[prev * D_: prev * D_ + D_]
            agg = attention_agg(ids, t, slots, q)
            e = nearest_entry(agg, cb)
            # 赢者拨槽：整数步长向上下文挪（SOM式竞争更新，无梯度）
            row = cb[e]
            for d in range(D_):
                df = agg[d] - row[d]
                if df:
                    if df > 0:
                        mv = eta if df >= eta else df
                        row[d] += mv; drift += mv
                    else:
                        mv = eta if -df >= eta else -df
                        row[d] -= mv; drift += mv
            cb_cnt[e][nxt] += 1                    # 输出频次表（softmax→计数）
            bigram[prev * VOCAB + nxt] += 1        # 二元辅助表
            tokens += 1
    return drift, tokens

# ============ 主流程 ============
def main():
    if len(sys.argv) < 2:
        sys.exit("用法：python train_mc.py <THUCNews目录>")
    root = sys.argv[1]
    if not os.path.isdir(root):
        sys.exit("错误：目录不存在 %s" % root)

    char2id, id2ch = scan_freq(root)
    slots, anchors = build_slots(root, char2id)

    V, Dn, Kn = VOCAB, D_, K
    cb = [[0] * Dn for _ in range(Kn)]                 # VQ码本
    cb_cnt = [array("i", [0]) * 0 for _ in range(Kn)]
    cb_cnt = [array("i", bytes(4 * V)) for _ in range(Kn)]  # 每条目→下一字频次
    bigram = array("i", bytes(4 * V * V))              # 二元辅助表
    cats = sorted({d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d))})
    cat_cnt = {c: array("i", bytes(4 * V)) for c in cats}  # 分类频次表

    for ep in range(EPOCHS):
        eta = ETA >> ep if (ETA >> ep) >= 1 else 1     # 步长右移衰减
        t0 = time.time()
        drift, tokens = train_epoch(root, char2id, slots, cb, cb_cnt,
                                    bigram, cat_cnt if ep == 0 else {}, eta)
        print("[拨槽循环 %d/%d] token=%d 漂移=%d 步长=%d 耗时%.0fs"
              % (ep + 1, EPOCHS, tokens, drift, eta, time.time() - t0))
        if drift == 0:
            print("码本已稳定，提前停止循环（循环到稳定 ✓）")
            break

    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE, "wb") as f:
        pickle.dump({
            "version": "mc-integer-2.0",
            "params": {"V": V, "D": Dn, "WIN": WIN, "TOPK": TOPK, "K": Kn},
            "char2id": char2id, "id2ch": id2ch, "anchors": anchors,
            "slots": bytes(slots), "cb": cb, "cb_cnt": cb_cnt,
            "bigram": bigram, "cat_cnt": cat_cnt,
        }, f, protocol=4)
    print("缓存已写入：%s（%.1f MB）" % (CACHE, os.path.getsize(CACHE) / 1048576))
    print("下一步：python ai.py")

if __name__ == "__main__":
    main()
