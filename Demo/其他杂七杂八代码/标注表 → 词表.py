import sys
import re
from collections import defaultdict

def main():
    # 拖拽传入文件路径
    if len(sys.argv) < 2:
        print("请把anno.txt拖拽到本py脚本上运行！")
        input()
        return
    in_path = sys.argv[1]

    word_stat = defaultdict(lambda: defaultdict(int))
    pat = re.compile(r"\{(.+?)｜(.+?)\}")

    with open(in_path, "r", encoding="utf-8") as f:
        content = f.read()
    items = pat.findall(content)

    for word, tag_raw in items:
        tag = tag_raw.strip()
        # 跳过标点标签
        if tag.startswith("f_char_punc"):
            continue
        word_stat[word][tag] += 1

    out_lines = []
    for word in sorted(word_stat.keys()):
        tag_cnt_list = []
        for t, cnt in word_stat[word].items():
            tag_cnt_list.append(f"{t} {cnt}")
        line_inner = " | ".join(tag_cnt_list)
        out_line = f"{{{word} | {line_inner}}}"
        out_lines.append(out_line)

    with open("vocab_result.txt", "w", encoding="utf-8") as fw:
        fw.write("\n".join(out_lines))
    print("输出完成 → vocab_result.txt")

if __name__ == "__main__":
    main()
