# ============================================================
#  整数魔方文字AI Demo v2 —— 修正：归一化距离 + 类中心判决
#  全程仅：整数、加法、比较、整数除法。无浮点/无矩阵乘/零依赖
# ============================================================
import re, random, hashlib
from collections import Counter, defaultdict

SLOTS, CAP = 4096, 100

def _h(s):
    return int(hashlib.md5(s.encode()).hexdigest(), 16) % SLOTS

def encode(text):
    t = re.sub(r'\s+', '', text)
    v = [0] * SLOTS
    for i, ch in enumerate(t):
        v[_h(ch)] += 1
        if i + 1 < len(t):
            v[_h(t[i:i+2])] += 1
    return [x if x <= CAP else CAP for x in v]

def total(v):
    return sum(v)

def dissim(u, v):                     # 千分位不相似度（整数）
    l1 = sum(abs(a - b) for a, b in zip(u, v))
    s = total(u) + total(v)
    return (l1 * 1000 // s) if s else 1000   # 0=完全同, 1000=完全异

NEW_HEAP = 650                        # 不相似 >65% → 开新堆

def pull(center, v):                  # 拨一格
    return [c + (1 if x > c else -1 if x < c else 0)
            for c, x in zip(center, v)]

class RubikTextAI:
    def __init__(self):
        self.clusters, self.clcount = [], []      # 阶段一：无名堆
        self.protos = {}                          # 阶段二：类名→中心向量(整数累加)
        self.proto_n = Counter()

    # 阶段一：无监督归堆（大数据阶段用，阈值已归一化）
    def cluster(self, text, max_k=30):
        v = encode(text)
        if not self.clusters:
            self.clusters.append(v[:]); self.clcount.append(1); return 0
        d = [dissim(v, c) for c in self.clusters]
        best = min(range(len(d)), key=lambda i: d[i])
        if d[best] > NEW_HEAP and len(self.clusters) < max_k:
            self.clusters.append(v[:]); self.clcount.append(1)
            return len(self.clusters) - 1
        for _ in range(3):                        # 拨3格，小样本收敛快些
            self.clusters[best] = pull(self.clusters[best], v)
        self.clcount[best] += 1
        return best

    # 阶段二：有标签 → 直接累计类中心（整数累加+拨格）
    def align(self, text, label):
        v = encode(text)
        if label not in self.protos:
            self.protos[label] = v[:]
            self.proto_n[label] = 1
        else:
            c = self.protos[label]; self.proto_n[label] += 1
            self.protos[label] = [a + b for a, b in zip(c, v)]

    # 判决：比各中心不相似度，取最小档
    def predict(self, text):
        v = encode(text)
        if not self.protos:
            return "无模型", 1000
        best, bd = None, 1001
        for name, c in self.protos.items():
            d = dissim(v, c)
            if d < bd: best, bd = name, d
        return best, bd

class NGramGen:
    def __init__(self, n=3): self.n, self.tab = n, defaultdict(Counter)
    def train(self, text):
        t = list(re.sub(r'\s+', '', text))
        for i in range(len(t) - self.n + 1):
            self.tab[''.join(t[i:i+self.n-1])][t[i+self.n-1]] += 1
    def generate(self, seed, length=60, top_k=3):
        out = list(seed)
        for _ in range(length):
            key = ''.join(out[-(self.n-1):])
            c = self.tab.get(key)
            if not c: break
            out.append(random.choice(sorted(c.items(), key=lambda kv: -kv[1])[:top_k])[0])
        return ''.join(out)

# ==================== 演示：每类8条训练样本 ====================
train = [
 ("央行宣布降准0.5个百分点，释放长期资金约一万亿元，市场流动性将明显改善","财经"),
 ("统计局公布三季度GDP同比增长4.6%，经济运行总体平稳，消费回暖势头明显","财经"),
 ("证监会优化融券制度，鼓励长期资金入市，提振投资者信心稳定资本市场","财经"),
 ("人民币汇率企稳回升，外汇储备规模保持3.3万亿美元上方，跨境资金流动平稳","财经"),
 ("财政部发行超长期特别国债，支持国家重大战略实施，债券市场平稳运行","财经"),
 ("多家银行下调存款利率，居民理财需求上升，银行板块股价应声上涨","财经"),
 ("国际油价波动加剧，国内成品油价格下调，物流运输成本有所回落","财经"),
 ("美联储维持利率不变，全球股市分化，黄金价格创出历史新高","财经"),
 ("梅西梅开二度，巴萨主场3比0完胜对手，积分榜上继续领跑西甲","体育"),
 ("NBA季后赛首轮，库里三分绝杀，勇士险胜对手晋级西部半决赛","体育"),
 ("欧冠八分之一决赛，皇马客场2比1逆转取胜，总比分晋级八强","体育"),
 ("中超联赛第20轮，上海海港客场击败北京国安，继续巩固榜首位置","体育"),
 ("温网男单决赛，阿尔卡拉斯直落三盘夺冠，完成草地赛事卫冕","体育"),
 ("巴黎奥运会乒乓球混双决赛，中国组合逆转夺金，国乒再添一金","体育"),
 ("CBA总决赛，辽宁男篮主场大胜，总比分3比0横扫夺得总冠军","体育"),
 ("F1匈牙利站，维斯塔潘从杆位发车夺冠，红牛车队包揽前二","体育"),
 ("华为发布新款麒麟芯片，采用国产工艺，性能提升三成能耗下降","科技"),
 ("OpenAI推出新一代推理大模型，数学与编程能力大幅增强","科技"),
 ("我国量子计算机原型机通过验收，运算速度较上一代提升千万倍","科技"),
 ("SpaceX星舰第六次试飞成功，助推器被发射塔机械臂回收","科技"),
 ("国产大飞机C919累计交付超百架，开通多条商业航线","科技"),
 ("谷歌发布新一代量子芯片，纠错能力实现关键突破","科技"),
 ("国内脑机接口临床试验成功，瘫痪患者用意念操控机械臂进食","科技"),
 ("新型固态电池研发取得突破，续航一千公里充电仅需十分钟","科技"),
]
test = [
 ("证监会回应市场波动，鼓励长期资金入市",        "财经"),
 ("C罗进球助力球队晋级欧冠八强",                "体育"),
 ("量子计算机原型机通过验收，算力突破",          "科技"),
 ("央行行长表态将适时降息，债券收益率下行",      "财经"),
 ("女排世锦赛中国队3比1力克意大利晋级四强",      "体育"),
 ("苹果发布搭载自研芯片的新款笔记本",            "科技"),
]

if __name__ == '__main__':
    ai = RubikTextAI()
    for t, y in train: ai.align(t, y)          # 类中心累加
    ok = 0
    for t, y in test:
        p, d = ai.predict(t)
        mark = "✓" if p == y else "✗"
        ok += (p == y)
        print(f"{mark} {t} → {p} (不相似度{d}‰, 正确={y})")
    print(f"\n测试准确率: {ok}/{len(test)}")

    corpus = ("央行今日宣布下调金融机构存款准备金率0.5个百分点，此次降准将释放长期资金约一万亿元。"
              "央行负责人表示，本次降准旨在保持流动性合理充裕，加大对实体经济的支持力度。"
              "受降准消息影响，银行板块午后拉升，多只银行股涨幅超过3%。"
              "分析人士认为，央行年内仍有降准降息空间，货币政策将继续保持宽松基调。"
              "债券市场方面，十年期国债收益率下行至历史低位，债市迎来一波上涨行情。")
    g = NGramGen(n=3)
    g.train(corpus)
    print("生成:", g.generate("央行"))
