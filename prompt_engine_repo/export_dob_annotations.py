#!/usr/bin/env python3
"""
从 Label Studio 导出 DOB (LLM vs T5) 标注结果
"""
import os
import json
import argparse
import requests
from tqdm import tqdm


# Label Studio 配置
LABEL_STUDIO_URL = 'http://192.168.12.228:8080'
API_KEY = 'e92459cdd68d7f0433082ba21210f0f2809126dd'


def cprint(msg, style="white"):
    """简单的彩色打印"""
    colors = {
        "red": "\033[91m",
        "green": "\033[92m",
        "yellow": "\033[93m",
        "blue": "\033[94m",
        "cyan": "\033[96m",
        "white": "\033[97m",
    }
    reset = "\033[0m"
    color = colors.get(style, colors["white"])
    print(f"{color}{msg}{reset}")


def export_dob_annotations(project_id, output_path, export_format='jsonl'):
    """
    导出 DOB 项目的标注结果

    Args:
        project_id (int): Label Studio项目ID
        output_path (str): 输出文件路径
        export_format (str): 导出格式，支持'json', 'jsonl', 'csv'

    Returns:
        bool: 导出是否成功
    """
    cprint(f"📁 开始导出项目 {project_id} 的标注结果", style="blue")

    # 获取项目的所有任务和标注
    all_tasks = []
    page = 1
    page_size = 100

    while True:
        response = requests.get(
            f'{LABEL_STUDIO_URL}/api/projects/{project_id}/tasks/',
            headers={'Authorization': f'Token {API_KEY}'},
            params={
                'page': page,
                'page_size': page_size,
                'fields': 'all'  # 获取所有字段包括标注
            }
        )

        if response.status_code != 200:
            # 尝试不带分页参数的请求
            if page == 1:
                response = requests.get(
                    f'{LABEL_STUDIO_URL}/api/projects/{project_id}/tasks/',
                    headers={'Authorization': f'Token {API_KEY}'},
                    params={'fields': 'all'}
                )
                if response.status_code != 200:
                    cprint(f"❌ 获取任务失败: {response.status_code} - {response.text}", style="red")
                    return False

                tasks_data = response.json()
                if isinstance(tasks_data, list):
                    all_tasks = tasks_data
                else:
                    all_tasks = tasks_data.get('results', tasks_data.get('tasks', []))
                break
            else:
                break

        tasks_data = response.json()

        if isinstance(tasks_data, list):
            all_tasks.extend(tasks_data)
            if len(tasks_data) < page_size:
                break
        elif isinstance(tasks_data, dict):
            if 'results' in tasks_data:
                tasks = tasks_data['results']
                all_tasks.extend(tasks)
                if not tasks_data.get('next') or len(tasks) < page_size:
                    break
            elif 'tasks' in tasks_data:
                tasks = tasks_data['tasks']
                all_tasks.extend(tasks)
                if len(tasks) < page_size:
                    break
            else:
                # 非分页格式，直接获取所有任务
                all_tasks = tasks_data
                break

        page += 1

        # 防止无限循环
        if page > 1000:
            cprint("⚠️  达到最大页数限制，停止获取", style="yellow")
            break

    if not all_tasks:
        cprint("⚠️  没有找到任何任务", style="yellow")
        return False

    cprint(f"📊 找到 {len(all_tasks)} 个任务", style="white")

    # 按任务ID排序，确保顺序一致
    all_tasks.sort(key=lambda x: x.get('id', 0))

    # 提取标注结果
    export_results = []
    completed_count = 0

    for task in all_tasks:
        annotations = task.get('annotations', [])

        if annotations:  # 只处理有标注的任务
            completed_count += 1

            # 获取最新的标注结果 (通常取最后一个)
            latest_annotation = annotations[-1]
            annotation_result = latest_annotation.get('result', [])

            # 解析标注结果
            extraction_quality = None
            notes = ""
            correct_answer = ""

            for item in annotation_result:
                from_name = item.get('from_name')

                if from_name == 'extraction_quality':
                    # 提取判断结果
                    choices = item.get('value', {}).get('choices', [])
                    if choices:
                        extraction_quality = choices[0]

                elif from_name == 'notes':
                    # 提取备注说明
                    notes_list = item.get('value', {}).get('text', [''])
                    if notes_list:
                        notes = notes_list[0]

                elif from_name == 'correct_answer':
                    # 提取正确答案
                    answer_list = item.get('value', {}).get('text', [''])
                    if answer_list:
                        correct_answer = answer_list[0]

            # 获取原始数据
            task_data = task.get('data', {})
            conversation_id = task_data.get('conversation_id', '')
            idx = task_data.get('idx', 0)

            # 构建导出数据
            export_item = {
                'conversation_id': conversation_id,
                'idx': idx,
                'extraction_quality': extraction_quality,
                'notes': notes,
                'correct_answer': correct_answer
            }

            export_results.append(export_item)

    cprint(f"📈 共有 {completed_count} 个任务已完成标注", style="green")

    if not export_results:
        cprint("⚠️  没有已标注的数据可导出", style="yellow")
        return False

    # 统计标注结果分布
    quality_stats = {}
    for item in export_results:
        quality = item['extraction_quality']
        quality_stats[quality] = quality_stats.get(quality, 0) + 1

    cprint("\n📊 标注结果统计:", style="cyan")
    for quality, count in sorted(quality_stats.items()):
        percentage = (count / len(export_results)) * 100
        cprint(f"  {quality}: {count} ({percentage:.1f}%)", style="white")

    # 保存到文件
    try:
        os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else '.', exist_ok=True)

        if export_format.lower() == 'csv':
            # CSV格式
            import csv
            with open(output_path, 'w', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=['conversation_id', 'idx', 'extraction_quality', 'notes', 'correct_answer'])
                writer.writeheader()
                writer.writerows(export_results)
        elif export_format.lower() == 'jsonl':
            # JSONL格式：每行一个JSON对象
            with open(output_path, 'w', encoding='utf-8') as f:
                for item in export_results:
                    f.write(json.dumps(item, ensure_ascii=False) + '\n')
        else:
            # JSON格式：整个数组
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(export_results, f, ensure_ascii=False, indent=2)

        cprint(f"\n✅ 标注结果已导出到: {output_path}", style="green")
        cprint(f"📊 导出了 {len(export_results)} 条已标注的数据", style="white")
        cprint(f"📋 格式: {export_format.upper()}", style="white")
        return True

    except Exception as e:
        cprint(f"❌ 保存文件失败: {e}", style="red")
        return False


def main():
    parser = argparse.ArgumentParser(description='从 Label Studio 导出 DOB (LLM vs T5) 标注结果')
    parser.add_argument('--project-id', '-p', type=int, required=True,
                        help='Label Studio 项目ID')
    parser.add_argument('--output', '-o',
                        default='./dob_annotations_export.jsonl',
                        help='输出文件路径')
    parser.add_argument('--format', '-f',
                        choices=['json', 'jsonl', 'csv'],
                        default='jsonl',
                        help='导出格式：json, jsonl, csv (默认: jsonl)')

    args = parser.parse_args()

    cprint(f"📁 项目ID: {args.project_id}", style="blue")
    cprint(f"📁 输出文件: {args.output}", style="blue")
    cprint(f"📋 导出格式: {args.format.upper()}", style="blue")

    # 导出标注结果
    success = export_dob_annotations(args.project_id, args.output, args.format)

    if success:
        cprint("\n🎉 导出完成！", style="green")
    else:
        cprint("\n❌ 导出失败", style="red")


if __name__ == "__main__":
    main()
