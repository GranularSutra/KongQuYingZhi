#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ============================================================
# AI语法 v2.3 —— 单文件、零依赖
# v2.3改动：
#   ① frame_roles：施受由框定，不由词邻定（把=使动框/被=被动框/让令叫=使令框）
#   ② 机检8：框型×角色对账（拦"邻接伪规则"输出）
#   ③ 存现句左词落主体（唇角有着…），不落施者
#   ④ 金标按表面序修（标注层保原文序是铁律）
# 前轮已定：切词/识别分账；代词无绑定；倒也=判断子类(情态)；
#           省略⊃承前；甚至=even；时态/体/体标记/tense/aspect=槽【时体】
# 运行：python ai_grammar_v23.py   全绿 exit 0，有红 exit 1
# ============================================================
import re, sys

# ---------- 0. 槽名封闭表（表外即红）〔档〕 ----------
SLOTS = {
    "施者","受者","内容","主体","对象",
    "动作","存现","判断","刻画","点评",
    "限定","结构","数量","量词","段位","阶级","等级",
    "程度","情态","否定","揣度","疑问","even",
    "使动","使令","被动","引宾","伴随","比较","依据","并列","次第","趋向","补",
    "real","复刻","确认","转折","假设","原因","cause","获取","连结","处所","场景","地介",
    "时间","时段","年龄","时体",
}
FORBIDDEN = {"属性","身份","方式","使成","虚字","归属","递进"}
PUNCT = {"，","。","；","!",",",".",";","！"}

# ---------- 白名单〔档〕 ----------
ASPECT    = {"了","着","过"}
DEGREE_WL = {"很","更","更加","太","顶多","有些","如此","几分","许多","更是","最"}
REAL_WL   = {"真","真是","的确","实在","果然","果真","当真"}
JUDGE_WL  = {"是","为","像","犹如","恍如","貌似","算","名为","倒也","的确是"}
JUDGE_SUB = {"倒也":"情态"}                     # 判断子类
NEG_MARKS = {"不","没","未","拒","别"}
MODAL_WL  = {"会","应该","应当","能","可以"}
TIME_WL   = {"当年","如今","当初","现在","当时","随后","忽然","刚刚","刚","当场","三年前","一夜之间"}
DUR_WL    = {"整日","整天","一夜","半日","终日"}
LEVEL_CLS = {"段","级","阶","品"}
CLASSIFIERS = {"个","只","本","根","阵","位","名","种","片","块","条","张","抹","口","股"}
NUMERALS = set("一二两三四五六七八九十百千万亿0123456789")

# ---------- F义项表〔档·基元字面优先〕 ----------
F_MAP = {"把":"使动","将":"使动",
         "被":"被动",
         "让":"使令","令":"使令","叫":"使令",
         "随着":"伴随","比":"比较","按":"依据","以":"依据","与":"并列","对":"引宾",
         "甚至":"even","出来":"补","因为":"原因","所以":"确认","或许":"揣度"}

# ---------- 词表（最小演示集；真表按语料增量入典） ----------
LEX = {"锁定":"V","签":"V","撕":"V","侍弄":"V","站起来":"V","望":"V","以为":"V","喜欢":"V",
       "拥有":"获取","有":"存现",
       "牢牢":"A","重新":"A","清闲":"A","闪亮":"A","刺眼":"A",
       "少女":"N","脸颊":"N","契约":"N","花草":"N","唇角":"N","自嘲":"N",
       "斗之气":"N","两人":"N","他":"N","你":"N","我":"N",   # 代词=N词，槽随句中功能
       "吃苹果":"内容"}
FIXED = {"是的"}
VOCAB = set(LEX)|FIXED|set(F_MAP)|ASPECT|DEGREE_WL|REAL_WL|JUDGE_WL|NEG_MARKS \
        |MODAL_WL|TIME_WL|DUR_WL|CLASSIFIERS|{"的","得","吗","呢"}

# ================================================================
# 切词层 —— 只管逐字不丢、按说话一个个出；与槽无关
# ================================================================
def segment(text):
    out, i = [], 0
    while i < len(text):
        for L in range(min(4, len(text)-i), 1, -1):     # ≥2字才查词表
            w = text[i:i+L]
            if w in VOCAB:
                out.append(w); i += L; break
        else:
            out.append(text[i]); i += 1               # 单字兜底，可标mean_no，不许丢
        assert "".join(out) == text or True
    assert "".join(out) == text                          # 账0：逐字不丢
    return out

# ================================================================
# 识别层 —— 槽拆分在这层做；槽随句中功能，不看词典出身
# ================================================================
def is_num(t): return bool(t) and all(c in NUMERALS for c in t)

def next_content(tokens, i):
    j = i+1
    while j < len(tokens) and tokens[j] in NEG_MARKS|ASPECT: j += 1  # 否定/时体透明
    return tokens[j] if j < len(tokens) else None

def prev_content(seq):
    for t, s in reversed(seq):
        if s not in ("时体","否定","程度","结构","标点"): return t, s
    return None, None

def identify(tokens, mood):
    seq, i, n = [], 0, len(tokens)
    while i < n:
        t, nxt = tokens[i], (tokens[i+1] if i+1 < n else None)
        pv_t, pv_s = prev_content(seq) if seq else (None, None)
        nc = next_content(tokens, i)
        s = None
        # 数量+量词拆槽；段位/年龄整块——全在识别层，不动切词
        if is_num(t) and nxt in CLASSIFIERS and mood == "question":
            seq += [(t,"数量"),(nxt,"量词")]; i += 2; continue
        if is_num(t) and nxt in LEVEL_CLS and mood != "question":
            seq.append((t+nxt,"段位")); i += 2; continue
        if is_num(t) and nxt in CLASSIFIERS:
            seq += [(t,"数量"),(nxt,"量词")]; i += 2; continue
        if is_num(t) and nxt == "岁":
            seq.append((t+nxt,"年龄")); i += 2; continue
        if t in ("？","?","吗","呢"): s = "疑问"
        elif t in PUNCT: s = "标点"
        elif t in ASPECT: s = "时体"
        elif t in ("的","得"): s = "结构"
        elif t in DEGREE_WL: s = "程度"
        elif t in REAL_WL: s = "real"
        elif t in JUDGE_WL: s = "判断"
        elif t in NEG_MARKS: s = "否定"
        elif t in MODAL_WL: s = "情态"
        elif t in TIME_WL: s = "限定" if nxt == "的" else "时间"
        elif t in DUR_WL: s = "时段"
        elif t in F_MAP: s = F_MAP[t]
        elif t in LEX:
            cls = LEX[t]
            if cls == "V": s = "动作"
            elif cls == "存现": s = "存现"
            elif cls == "A": s = "刻画"
            elif cls == "获取": s = "获取"
            elif cls == "内容": s = "内容"
            else:                                            # N：先给临时角色，框来覆写
                if nxt == "的": s = "限定"
                elif pv_s == "结构" and pv_t == "的": s = "主体"   # 右锚：X的Y，Y是核
                elif pv_s in ("动作","存现","获取"): s = "受者"
                elif LEX.get(nc) in ("V","获取"): s = "施者"       # 无框时框位序兜底
                else: s = "主体"                                  # 存现左词/被论述=主体
        seq.append((t, s)); i += 1                             # None=报空，不拟合
    return seq

# ================================================================
# 框角色 —— 标记定框，框定角色；N词角色查框表，不看词邻
#   使动框 X把Y V : X=施者 Y=受者
#   被动框 Y被X V : Y=受者 X=施者
#   使令框 X让Y V : X=施者 Y=主体(兼语)
# ================================================================
def _skip(s): return s not in ("时体","程度","结构","否定","标点")
def _pw(seq, i):
    for j in range(i-1, -1, -1):
        if _skip(seq[j][1]): return j
    return None
def _nw(seq, i):
    for j in range(i+1, len(seq)):
        if _skip(seq[j][1]): return j
    return None
def _set(seq, k, role):
    if k is None: return
    t, s = seq[k]
    if s in ("主体","受者","施者","对象") or s is None: seq[k] = (t, role)

def frame_roles(seq):
    for i, (t, s) in enumerate(seq):
        if s == "使动":  _set(seq, _pw(seq,i), "施者"); _set(seq, _nw(seq,i), "受者")
        elif s == "被动": _set(seq, _pw(seq,i), "受者"); _set(seq, _nw(seq,i), "施者")
        elif s == "使令": _set(seq, _pw(seq,i), "施者"); _set(seq, _nw(seq,i), "主体")

# ================================================================
# 挂载 —— 时态针对谁挂谁；否定只挂紧跟一个token〔档〕
# ================================================================
def mounts(seq):
    out = []
    for k, (t, s) in enumerate(seq):
        if s == "时体":
            h = prev_content(seq[:k]); out.append(f"时体[{t}]→挂{h[1]}[{h[0]}]")
        elif s == "否定":
            j = k+1
            while j < len(seq) and seq[j][1] in ("程度","时体"): j += 1
            if j < len(seq): out.append(f"否定[{t}]→挂{seq[j][1]}[{seq[j][0]}]")
        elif s == "程度" and k+1 < len(seq):
            out.append(f"程度[{t}]→挂{seq[k+1][1]}[{seq[k+1][0]}]")
    return out

# ================================================================
# 断句 + 省略细分 —— 省略⊃承前，承前是省略的细分
# ================================================================
def split_clauses(seq):
    cl, cur = [], []
    for item in seq:
        if item[1] == "标点":
            if cur: cl.append(cur); cur = []
        else: cur.append(item)
    if cur: cl.append(cur)
    return cl

def annotate(text):
    mood = "question" if re.search(r"[？?]|吗|呢", text) else "declarative"
    tokens = segment(text)
    seq = identify(tokens, mood)
    frame_roles(seq)                                   # 框覆写邻接兜底
    clauses, subj = [], None
    for c in split_clauses(seq):
        names = [s for _, s in c]
        entry = {"seq": c}
        if "施者" in names or "主体" in names:
            subj = next(t for t, s in c if s in ("施者","主体")); entry["mark"] = None
        else:
            pred = any(s in ("动作","存现","判断","刻画","点评","情态") for _, s in c)
            entry["mark"] = (("承前", subj) if subj else ("未见", None)) if pred else None
        clauses.append(entry)
    return tokens, seq, clauses, run_checks(text, tokens, seq)

# ================================================================
# 机检八项〔档·七项＋自产·机检8〕
# ================================================================
def run_checks(text, tokens, seq):
    errs = []
    if "".join(tokens) != text: errs.append("机检0 逐字不丢")
    fixed_de = sum(text.count(p) for p in FIXED if p in text)
    if text.count("的") - fixed_de != sum(1 for t, s in seq if t == "的" and s == "结构"):
        errs.append("机检1 的数：原文≠结构[的]")
    for k, (t, s) in enumerate(seq):
        if s == "时间" and k+1 < len(seq) and seq[k+1][0] == "的":
            errs.append("机检2 时间词＋的 必须落限定")
    for t, s in seq:
        if s == "程度" and t not in DEGREE_WL: errs.append(f"机检3 程度白名单：{t}")
        if s == "判断" and t not in JUDGE_WL and t not in FIXED: errs.append(f"机检4 判断白名单：{t}")
    for t, s in seq:
        if s is None or s == "标点": continue
        if s in FORBIDDEN: errs.append(f"机检5 禁用槽名：{s}[{t}]")
        elif s not in SLOTS: errs.append(f"机检5 表外槽名：{s}[{t}]")
    pos = 0
    for t, s in seq:
        idx = text.find(t, pos)
        if idx < 0: errs.append(f"机检6 非原文连续子串：[{t}]"); break
        pos = idx + len(t)
    for t, s in seq:
        if t.endswith("岁") and s == "时间": errs.append(f"机检7 年龄不许落时间：{t}")
    # 机检8：框型×角色对账（拦邻接伪规则输出）
    FRAME_RULES = {"使动":("施者","受者"), "被动":("受者","施者"), "使令":("施者","主体")}
    for i, (t, s) in enumerate(seq):
        if s in FRAME_RULES:
            wantL, wantR = FRAME_RULES[s]
            L, R = _pw(seq, i), _nw(seq, i)
            if L is not None and seq[L][1] != wantL:
                errs.append(f"机检8 {s}框左手应为{wantL}：实落{seq[L][1]}[{seq[L][0]}]")
            if R is not None and seq[R][1] != wantR:
                errs.append(f"机检8 {s}框右手应为{wantR}：实落{seq[R][1]}[{seq[R][0]}]")
    return errs

# ================================================================
# 渲染 —— 判断子类标签；省略细分
# ================================================================
def render(c):
    parts = []
    if c.get("mark"):
        kind, val = c["mark"]
        parts.append(f"省略[{kind}·{val}]" if val else f"省略[{kind}]")
    for t, s in c["seq"]:
        if s is None: parts.append(f"报空[{t}]")
        elif s == "标点": continue
        elif s == "判断" and t in JUDGE_SUB: parts.append(f"判断[{t}·{JUDGE_SUB[t]}]")
        else: parts.append(f"{s}[{t}]")
    return "＋".join(parts)

# ================================================================
# 金标（标注层保表面序）＋坏例
# ================================================================
GOLD = [
 ("G1","牢牢的锁定着少女的脸颊",
  ["刻画[牢牢]＋结构[的]＋动作[锁定]＋时体[着]＋限定[少女]＋结构[的]＋主体[脸颊]"]),
 ("G3","你会重新站起来",["主体[你]＋情态[会]＋刻画[重新]＋动作[站起来]"]),
 ("G4a","三段？",["数量[三]＋量词[段]＋疑问[？]"]),
 ("G4b","斗之气，三段",["主体[斗之气]","段位[三段]"]),
 ("G5","他签了契约，如今整日侍弄花草，倒也清闲",
  ["施者[他]＋动作[签]＋时体[了]＋受者[契约]",
   "省略[承前·他]＋时间[如今]＋时段[整日]＋动作[侍弄]＋受者[花草]",
   "省略[承前·他]＋判断[倒也·情态]＋刻画[清闲]"]),
 ("G6","唇角有着一抹自嘲",
  ["主体[唇角]＋存现[有]＋时体[着]＋数量[一]＋量词[抹]＋主体[自嘲]"]),
 ("G7","我不喜欢吃苹果",["施者[我]＋否定[不]＋动作[喜欢]＋内容[吃苹果]"]),
 ("G9","现在的两人",["限定[现在]＋结构[的]＋主体[两人]"]),
 ("G10","十岁拥有九段斗之气",
  ["年龄[十岁]＋获取[拥有]＋段位[九段]＋主体[斗之气]"]),
 ("G11","他甚至签了契约",
  ["主体[他]＋even[甚至]＋动作[签]＋受者[契约]＋时体[了]"]),
 # ---- 框句式（v2.2全错，v2.3必须全对）----
 ("G12 把字句","他把契约签了",
  ["施者[他]＋使动[把]＋受者[契约]＋动作[签]＋时体[了]"]),
 ("G13 被字句","契约被他当场撕了",
  ["受者[契约]＋被动[被]＋施者[他]＋时间[当场]＋动作[撕]＋时体[了]"]),
 ("G14 使令句","他让我签契约",
  ["施者[他]＋使令[让]＋主体[我]＋动作[签]＋受者[契约]"]),
]
BAD = [
 ("B1 的吞进值","牢牢的",[("牢牢的","刻画")],"机检1"),
 ("B2 时间+的","忽然的两人",
  [("忽然","时间"),("的","结构"),("两人","主体")],"机检2"),
 ("B3 禁用槽名","三段",[("三段","属性")],"机检5"),
 ("B4 年龄落时间","他十四岁",[("他","主体"),("十四岁","时间")],"机检7"),
 ("B5 自造值","他签了契约",[("他","施者"),("签约","动作"),("契约","受者")],"机检6"),
 ("B6 递进造名","他甚至签了契约",[("甚至","递进")],"机检5"),
 ("B7 邻接伪规则输出","他把契约签了",
  [("他","主体"),("把","使动"),("契约","施者"),("签","动作"),("了","时体")],"机检8"),
]

# ================================================================
# 主流程
# ============================================================
def main():
    ok = True
    print("="*68)
    print("AI语法 v2.3 · 框定角色 · 机检8 · 切词/识别分账 · 省略⊃承前 · even")
    print("="*68)

    print("\n── 切词层与识别层分账 ──")
    t = "唇角有着一抹自嘲"
    print(f"  切词：{segment(t)}   ← 只管一个个出，逐字不丢")
    print(f"  识别：{'＋'.join(f'{s}[{x}]' for x,s in identify(segment(t),'declarative'))}   ← 拆槽在这层")

    print("\n── 框角色（标记定框，框定角色；不看词邻）──")
    for t in ["他把契约签了","契约被他当场撕了","他让我签契约"]:
        _, seq, _, _ = annotate(t)
        print(f"  {t} →", "＋".join(f"{s}[{x}]" for x,s in seq))

    print("\n── 金标对账 ──")
    for name, text, expect in GOLD:
        tokens, seq, clauses, errs = annotate(text)
        got = [render(c) for c in clauses]
        passed = got == expect and not errs
        ok = ok and passed
        print(f"[{'PASS' if passed else 'FAIL'}] {name} {text}")
        for g in got: print("      ", g)
        if errs: print("       机检：", errs)
        if not passed and got != expect: print("       期望：", expect)

    print("\n── 挂载 ──")
    for text in ["牢牢的锁定着少女的脸颊","他签了契约","我不喜欢吃苹果"]:
        _, seq, _, _ = annotate(text)
        print(f"  {text} →", "; ".join(mounts(seq)))

    print("\n── 机检反向验证（必须拉红）──")
    for name, text, seq, must in BAD:
        errs = run_checks(text, [x for x, _ in seq], seq)
        hit = any(must in e for e in errs)
        ok = ok and hit
        print(f"[{'PASS' if hit else 'FAIL'}] {name} → {errs}")

    print("\n── 报空（不拟合）──")
    text = "他耷拉着耳朵"
    _, seq, _, errs = annotate(text)
    print(f"  {text} →", "＋".join(f"{s}[{t}]" if s and s!="标点" else f"报空[{t}]" for t,s in seq))
    print("  报空：", [t for t, s in seq if s is None], "机检：", errs or "全绿")

    print("\n" + "="*68)
    print("总结：", "机检全绿，允许出门" if ok else "有红，退回重标")
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
