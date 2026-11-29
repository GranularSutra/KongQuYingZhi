# test.py
import sys
import os
import time
import json
from because_tool import extract_causal_pairs


def format_time(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.2f}秒"
    elif seconds < 3600:
        return f"{seconds/60:.2f}分钟"
    else:
        return f"{seconds/3600:.2f}小时"


def process_file(input_path: str, output_path: str, line_range: list = None, batch_size: int = 500, encoding: str = "utf-8"):
    """处理文件，支持范围限定和批次输出"""
    print(f"📖 正在读取: {input_path}")
    with open(input_path, 'r', encoding=encoding) as f:
        lines = f.readlines()

    total_lines = len(lines)
    print(f"📊 文件总行数: {total_lines}")

    # 确定实际处理范围
    if line_range is None:
        start, end = 0, total_lines
    else:
        start = max(0, line_range[0])
        end = min(total_lines, line_range[1]) if line_range[1] is not None else total_lines
        if start >= end:
            print(f"⚠️ 范围无效: [{start}, {end}]，请检查输入")
            return

    if end > total_lines:
        end = total_lines
        print(f"⚠️ 范围超出文件容量，已自动截断至 {end} 行")

    actual_lines = end - start
    print(f"📊 实际处理: 第 {start+1} 行 至 第 {end} 行 (共 {actual_lines} 行，占总行数 {actual_lines/total_lines*100:.1f}%)")

    os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)

    all_pairs = []
    total_start = time.time()
    batch_count = 0
    processed = 0

    for batch_start in range(start, end, batch_size):
        batch_end = min(batch_start + batch_size, end)
        batch_lines = lines[batch_start:batch_end]
        batch_text = ''.join(batch_lines)

        batch_start_time = time.time()
        pairs = extract_causal_pairs(batch_text)
        batch_elapsed = time.time() - batch_start_time

        all_pairs.extend(pairs)
        processed += len(batch_lines)
        batch_count += 1
        progress = (processed / actual_lines) * 100
        print(f"✅ 批次 {batch_count}: 已处理 {processed}/{actual_lines} 行 ({progress:.1f}%) | 本批耗时: {format_time(batch_elapsed)} | 本批提取 {len(pairs)} 条")

    total_elapsed = time.time() - total_start

    print("\n" + "="*50)
    print(f"📊 处理完成")
    print(f"   - 总行数: {actual_lines} 行")
    print(f"   - 总批次数: {batch_count} 批")
    print(f"   - 提取因果对: {len(all_pairs)} 条")
    print(f"   - 总耗时: {format_time(total_elapsed)}")
    if batch_count > 0:
        print(f"   - 平均每批耗时: {format_time(total_elapsed / batch_count)}")

    with open(output_path, 'w', encoding=encoding) as f:
        json.dump(all_pairs, f, ensure_ascii=False, indent=2)
    print(f"💾 结果已写入: {output_path}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法: python test.py <输入文件> <输出文件> [范围]")
        print("示例:")
        print("  python test.py input.txt output.json          # 全部处理")
        print("  python test.py input.txt output.json [0,10000] # 处理第0-10000行")
        print("  python test.py input.txt output.json [10000]   # 从10000行开始到末尾")
        sys.exit(1)

    input_path = sys.argv[1]
    output_path = sys.argv[2]

    if not os.path.isfile(input_path):
        print(f"错误: 文件不存在 {input_path}")
        sys.exit(1)

    line_range = None
    if len(sys.argv) >= 4:
        range_str = sys.argv[3].strip('[]')
        parts = range_str.split(',')
        if len(parts) == 1:
            start = int(parts[0].strip())
            line_range = [start, None]
        elif len(parts) == 2:
            start = int(parts[0].strip()) if parts[0].strip() else 0
            end = int(parts[1].strip()) if parts[1].strip() else None
            line_range = [start, end]
        else:
            print(f"错误: 范围格式不正确: {range_str}")
            print("正确格式: [start,end] 或 [start]")
            sys.exit(1)

    process_file(input_path, output_path, line_range)