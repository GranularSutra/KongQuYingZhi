# because_tool.py
import re
import json

# ========== 配置区 ==========
SELECT_SIGNAL = {"。", "！", "？"}
FORBID_SIGNAL = {"？"}

CAUSE_PAIRS = [
    ("因为", "所以"),
    ("由于", "因此"),
    ("之所以", "是因为"),
    ("既然", "就"),
]

CAUSE_SINGLE = [
    "于是",
    "招致",
    "导致",
    "致使",
]


# ========== 工具函数 ==========
def split_sentences(text: str) -> list[str]:
    """按句号/感叹号/问号切分句子，无标点时返回[text]"""
    if not text:
        return []
    pattern = re.compile(rf'([^{"".join(re.escape(s) for s in SELECT_SIGNAL)}]+?[{ "".join(re.escape(s) for s in SELECT_SIGNAL)}])')
    raw = pattern.findall(text)
    if raw:
        return [s.strip() for s in raw if s.strip()]
    return [text.strip()]


def is_forbidden(sentence: str) -> bool:
    """检查是否以禁止标点结尾"""
    return any(sentence.endswith(sig) for sig in FORBID_SIGNAL)


def extract_causal_pairs(text: str, level: int = 0, source_text: str = None) -> list[dict]:
    """
    递归提取因果对
    - text: 当前处理的文本片段
    - level: 嵌套深度
    - source_text: 来源文本（递归时传入子串）
    """
    if source_text is None:
        source_text = text

    results = []
    sentences = split_sentences(text)

    for sent in sentences:
        if is_forbidden(sent):
            continue

        current_source = sent
        pair_matched = False

        # ---- 成对因果 ----
        for kw1, kw2 in CAUSE_PAIRS:
            pattern = re.compile(rf'{kw1}(.*?){kw2}(.*?)(?=$)', re.DOTALL)
            for cause, effect in pattern.findall(sent):
                cause = cause.strip()
                effect = effect.strip()
                if len(cause) > 1 and len(effect) > 1:
                    pair_matched = True
                    entry = {
                        "level": level,
                        "type": "pair",
                        "keyword": f"{kw1}...{kw2}",
                        "cause": cause,
                        "effect": effect,
                        "source": current_source
                    }
                    results.append(entry)
                    results.extend(extract_causal_pairs(cause, level + 1, cause))
                    results.extend(extract_causal_pairs(effect, level + 1, effect))

        if pair_matched:
            continue

        # ---- 单点因果 ----
        for kw in CAUSE_SINGLE:
            if kw in sent:
                parts = sent.split(kw, 1)
                if len(parts) == 2:
                    before = parts[0].strip()
                    after = parts[1].strip()
                    if len(before) > 1 and len(after) > 1:
                        entry = {
                            "level": level,
                            "type": "single",
                            "keyword": kw,
                            "before": before,
                            "after": after,
                            "source": current_source
                        }
                        results.append(entry)
                        results.extend(extract_causal_pairs(before, level + 1, before))
                        results.extend(extract_causal_pairs(after, level + 1, after))

    # 去重
    seen = set()
    unique = []
    for r in results:
        key = (r.get("cause") or r.get("before"), r.get("effect") or r.get("after"))
        if key not in seen:
            seen.add(key)
            unique.append(r)
    return unique


def extract_from_file(input_path: str, output_path: str, encoding: str = "utf-8"):
    """从文件读取文本，提取因果对，写入 JSON"""
    with open(input_path, 'r', encoding=encoding) as f:
        text = f.read()
    pairs = extract_causal_pairs(text)
    with open(output_path, 'w', encoding=encoding) as f:
        json.dump(pairs, f, ensure_ascii=False, indent=2)