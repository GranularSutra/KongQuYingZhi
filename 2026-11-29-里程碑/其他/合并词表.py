import sys
import re
from collections import defaultdict

def parse_vocab_line(line: str):
    """解析一行 {字词 | tag1 cnt | tag2 cnt}"""
    line = line.strip()
    if not line:
        return None
    m = re.fullmatch(r"\{(.+?) \| (.+?)\}", line)
    if not m:
        return None
    word = m.group(1).strip()
    tag_part = m.group(2).strip()
    tag_items = tag_part.split(" | ")
    res = []
    for ti in tag_items:
        parts = ti.rsplit(" ", maxsplit=1)
        if len(parts) != 2:
            continue
        tag, cnt_str = parts
        try:
            cnt = int(cnt_str)
        except ValueError:
            continue
        res.append((tag, cnt))
    return word, res


def main():
    if len(sys.argv) <= 1:
        print("用法：把一个/多个词表txt文件拖拽到本py脚本图标上！")
        input("回车退出...")
        return

    total_dict = defaultdict(lambda: defaultdict(int))

    for file_path in sys.argv[1:]:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                for line in f:
                    parsed = parse_vocab_line(line)
                    if parsed is None:
                        continue
                    word, tag_list = parsed
                    for tag, cnt in tag_list:
                        total_dict[word][tag] += cnt
        except Exception as e:
            print(f"读取失败 {file_path} : {e}")

    out_lines = []
    for word in sorted(total_dict.keys()):
        tag_cnt_parts = []
        for tag, total_cnt in total_dict[word].items():
            tag_cnt_parts.append(f"{tag} {total_cnt}")
        inner = " | ".join(tag_cnt_parts)
        out_lines.append(f"{{{word} | {inner}}}")

    with open("merged_vocab.txt", "w", encoding="utf-8") as fw:
        fw.write("\n".join(out_lines))
    print(f"合并完成，输出文件：merged_vocab.txt，共 {len(out_lines)} 个词条")


if __name__ == "__main__":
    main()
