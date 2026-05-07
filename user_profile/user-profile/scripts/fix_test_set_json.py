#!/usr/bin/env python3
"""
修复 test_set.jsonl 中的 JSON 解析错误

修复以下错误：
1. name 字段值缺少引号
2. DOB 值重复拼接
"""
import json
import re
import shutil
from pathlib import Path


def fix_name_quotes(line):
    """修复 name 字段缺少引号的问题"""
    # 匹配 "name": <无引号的单词>
    pattern = r'"name":\s*([a-zA-Z]+)(?=\s*,)'
    replacement = r'"name": "\1"'
    return re.sub(pattern, replacement, line)


def fix_dob_duplication(line):
    """修复 DOB 重复拼接的问题"""
    # 匹配 "dob": "日期日期日期..." 的模式
    # 提取第一个有效日期，删除后面的重复
    def replace_dob(match):
        # 提取第一个日期（10个字符：YYYY-MM-DD）
        first_date = match.group(1)[:10]
        return f'"dob": "{first_date}"'

    # 匹配 "dob": "超长的重复日期字符串"
    pattern = r'"dob":\s*"(\d{4}-\d{2}-\d{2}[^"]*)"'
    return re.sub(pattern, replace_dob, line)


def fix_line(line):
    """尝试修复一行 JSON 数据"""
    # 先尝试解析，如果成功则不需要修复
    try:
        json.loads(line)
        return line, False
    except json.JSONDecodeError:
        pass

    # 应用修复规则
    fixed_line = line
    fixed_line = fix_name_quotes(fixed_line)
    fixed_line = fix_dob_duplication(fixed_line)

    # 验证修复后的行是否可以解析
    try:
        json.loads(fixed_line)
        return fixed_line, True
    except json.JSONDecodeError:
        # 如果仍然无法解析，返回原行
        return line, False


def main():
    input_file = Path('data/dataset/test_set.jsonl')
    backup_file = Path('data/dataset/test_set.jsonl.backup')

    print(f'读取文件: {input_file}')

    # 备份原文件
    if not backup_file.exists():
        print(f'备份原文件到: {backup_file}')
        shutil.copy(input_file, backup_file)
    else:
        print(f'备份文件已存在: {backup_file}')

    # 读取所有行
    with open(input_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    print(f'总行数: {len(lines)}')

    # 修复每一行
    fixed_lines = []
    fixed_count = 0
    error_count = 0

    for line_num, line in enumerate(lines, 1):
        fixed_line, was_fixed = fix_line(line)
        fixed_lines.append(fixed_line)

        if was_fixed:
            fixed_count += 1
            print(f'修复行 {line_num}')

        # 验证修复后的行
        try:
            json.loads(fixed_line)
        except json.JSONDecodeError as e:
            error_count += 1
            print(f'行 {line_num} 仍然有错误: {e}')

    # 写入修复后的数据
    print(f'\n写入修复后的数据到: {input_file}')
    with open(input_file, 'w', encoding='utf-8') as f:
        f.writelines(fixed_lines)

    print(f'\n=== 修复完成 ===')
    print(f'总行数: {len(fixed_lines)}')
    print(f'修复行数: {fixed_count}')
    print(f'仍有错误: {error_count}')

    # 验证所有行
    print(f'\n验证所有行...')
    success_count = 0
    with open(input_file, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            try:
                json.loads(line)
                success_count += 1
            except json.JSONDecodeError as e:
                print(f'行 {line_num} 错误: {e}')

    print(f'成功解析: {success_count}/{len(fixed_lines)} 行')


if __name__ == '__main__':
    main()
