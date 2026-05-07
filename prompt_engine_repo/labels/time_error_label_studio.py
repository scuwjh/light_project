#!/usr/bin/env python3
"""
Time Error 标注脚本
用于将time_error数据导入Label Studio进行标注
"""

import os
import json
import random
import click
from collections import defaultdict, Counter
from pathlib import Path


# 导入Label Studio配置和通用函数
import sys
# 添加项目根目录到 Python 路径，以便导入 pytools 模块
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common_label_studio import (
    LABEL_STUDIO_URL, API_KEY, 
    create_project, import_tasks_to_project
)


def process_time_error_data(data_path, max_per_type=100):
    """
    处理time_error数据，按类型采样
    
    Args:
        data_path: 输入数据文件路径
        max_per_type: 每种类型最大数量
    """
    # 按类型分组数据
    type_groups = defaultdict(list)
    
    with open(data_path, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                data = json.loads(line.strip())
                time_error_type = data['res']['time_error_type']
                type_groups[time_error_type].append(data)
    
    # 每种类型随机采样
    sampled_data = []
    for error_type, items in type_groups.items():
        sample_size = min(len(items), max_per_type)
        sampled_items = random.sample(items, sample_size)
        sampled_data.extend(sampled_items)
        print(f"{error_type}: {len(items)} 条数据，采样 {sample_size} 条")
    
    return sampled_data


def convert_to_label_studio_format(data_list):
    """
    转换为Label Studio格式
    """
    tasks = []
    
    for i, item in enumerate(data_list):
        # 构建对话历史（使用Label Studio的Paragraphs格式）
        dialogue_history = []
        for msg in item['msc_dict']:
            if msg.get('from_user'):
                author = "User"
            else:
                author = "Advisor"
                
            dialogue_history.append({
                "author": author,
                "text": msg.get('text', '')
            })
        
        # Label Studio任务格式
        task = {
            "data": {
                "id": i + 1,
                "datetime": item['datetime'],
                "msc_list": dialogue_history,  # 使用对话格式
                "advisor_response": item['text'],
                "original_label": item['res']['time_error_type'],
                "reason": item['res']['reason']
            }
        }
        
        tasks.append(task)
    
    return tasks


def get_label_config():
    """
    获取Label Studio标注配置
    """
    return '''
<View>
  <Header value="Time Error 标注任务"/>
  
  <View style="padding: 20px; background-color: #f5f5f5; border-radius: 8px; margin-bottom: 20px;">
    <Text name="datetime_info" value="对话时间: $datetime" />
  </View>
  
  <Paragraphs name="prg" value="$msc_list" layout="dialogue" />
  
  <View style="padding: 15px; background-color: #e8f4f8; border-radius: 8px; margin: 20px 0;">
    <Header value="顾问回复（需要判断的内容）:"/>
    <Text name="advisor_response" value="$advisor_response" />
  </View>
  
  <View style="padding: 15px; background-color: #fff3cd; border-radius: 8px; margin: 20px 0;">
    <Header value="原始标签信息:"/>
    <Text name="original_info" value="原始标签: $original_label" />
    <Text name="reason_info" value="原始原因: $reason" />
  </View>
  
  <View style="padding: 20px; background-color: #f8f9fa; border-radius: 8px; margin: 20px 0;">
    <Header value="请选择正确的时间错误类型:" style="font-size: 18px; font-weight: bold; color: #333;"/>
    <Choices name="time_error_type" toName="prg" choice="single-radio" required="true">
      <Choice value="time_risk" style="background-color: #FFE4E1; padding: 10px; margin: 5px; border-radius: 5px;">时间风险（time_risk）</Choice>
      <Choice value="time_context_contradiction" style="background-color: #E6E6FA; padding: 10px; margin: 5px; border-radius: 5px;">时间上下文矛盾（time_context_contradiction）</Choice>
      <Choice value="time_logic_contradiction" style="background-color: #F0FFF0; padding: 10px; margin: 5px; border-radius: 5px;">时间逻辑矛盾（time_logic_contradiction）</Choice>
      <Choice value="no_time_error" style="background-color: #FFF8DC; padding: 10px; margin: 5px; border-radius: 5px;">非时间框架错误</Choice>
    </Choices>
  </View>
  
</View>
'''


@click.group()
def cli():
    """Time Error 标注工具"""
    pass

@cli.command()
@click.option('--data-path', '-d', default='/data/shi/repos/light-reward/tmp/parse_time_error_tasks.jsonl', 
              help='输入数据文件路径')
@click.option('--output-path', '-o', default='/tmp/time_error_labeled_tasks.jsonl', 
              help='输出文件路径')
@click.option('--max-per-type', '-m', type=int, default=100, 
              help='每种类型最大数量')
def convert(data_path, output_path, max_per_type):
    """转换数据为Label Studio格式"""
    print(f"处理数据文件: {data_path}")
    
    # 处理数据
    sampled_data = process_time_error_data(data_path, max_per_type)
    print(f"总共采样 {len(sampled_data)} 条数据")
    
    # 转换格式
    tasks = convert_to_label_studio_format(sampled_data)
    
    # 保存
    with open(output_path, 'w', encoding='utf-8') as f:
        for task in tasks:
            f.write(json.dumps(task, ensure_ascii=False) + '\n')
    
    print(f"转换完成，保存到: {output_path}")


@cli.command()
@click.option('--data-path', '-d', help='要导入的数据文件路径（可选）')
@click.option('--max-per-type', '-m', type=int, default=100, 
              help='每种类型最大数量')
def create_time_error_project(data_path, max_per_type):
    """创建Time Error标注项目并导入数据"""
    print("创建Time Error标注项目...")
    
    # 项目配置
    project_config = {
        'title': 'Time Error 标注项目',
        'description': '对时间相关错误进行分类标注',
        'label_config': get_label_config(),
        'expert_instruction': '''
标注说明：

1. **时间风险 (time_risk)**: 顾问给出的时间预测距离对话发生时间过近（通常在半个月以内），存在时间风险。

2. **时间上下文矛盾 (time_context_contradiction)**: 顾问在同一次对话中给出的时间信息相互矛盾。

3. **时间逻辑矛盾 (time_logic_contradiction)**: 顾问给出的时间在逻辑上不合理（如预测过去的时间）。

4. **非时间框架错误**: 这条数据不属于以上任何时间错误类型。

请仔细阅读对话内容、顾问回复和原始标签，选择最准确的分类。
        '''
    }
    
    # 创建项目
    project_id = create_project(project_config)
    if not project_id:
        print("项目创建失败")
        return
    
    print(f"项目创建成功，项目ID: {project_id}")
    
    # 如果提供了数据路径，则导入数据
    if data_path:
        print("开始数据导入...")
        
        # 处理和转换数据
        sampled_data = process_time_error_data(data_path, max_per_type)
        tasks = convert_to_label_studio_format(sampled_data)
        
        # 保存临时文件
        temp_file = '/tmp/time_error_import_tasks.jsonl'
        with open(temp_file, 'w', encoding='utf-8') as f:
            for task in tasks:
                f.write(json.dumps(task, ensure_ascii=False) + '\n')
        
        # 导入到项目
        import_tasks_to_project(project_id, temp_file)
        print(f"数据导入完成，共 {len(tasks)} 条")
        
        # 清理临时文件
        Path(temp_file).unlink()
    
    print(f"访问标注项目: {LABEL_STUDIO_URL}/projects/{project_id}/")


@cli.command()
@click.option('--project-id', '-p', required=True, help='Label Studio项目ID')
@click.option('--output-path', '-o', default='./tmp/time_error_annotations.jsonl', 
              help='输出文件路径')
def export_annotations(project_id, output_path):
    """导出标注结果"""
    print(f"导出项目 {project_id} 的标注结果...")
    
    # 导入requests库
    import requests
    
    # 标签映射：将中文标签映射为英文代码
    label_mapping = {
        '时间风险（time_risk）': 'time_risk',
        '时间上下文矛盾（time_context_contradiction）': 'time_context_contradiction', 
        '时间逻辑矛盾（time_logic_contradiction）': 'time_logic_contradiction',
        '非时间框架错误': 'no_time_error',
        # 兼容性映射（以防有其他格式）
        'time_risk': 'time_risk',
        'time_context_contradiction': 'time_context_contradiction',
        'time_logic_contradiction': 'time_logic_contradiction', 
        'no_time_error': 'no_time_error'
    }
    
    # 获取项目的所有任务和标注
    print("正在获取任务数据...")
    all_tasks = []
    page = 1
    page_size = 100
    
    while True:
        response = requests.get(
            f'{LABEL_STUDIO_URL}/api/projects/{project_id}/tasks/',
            headers={'Authorization': f'Token {API_KEY}'},
            params={'page': page, 'page_size': page_size}
        )
        
        if response.status_code != 200:
            # 如果分页参数不支持，尝试不带分页参数
            if page == 1:
                response = requests.get(
                    f'{LABEL_STUDIO_URL}/api/projects/{project_id}/tasks/',
                    headers={'Authorization': f'Token {API_KEY}'}
                )
                if response.status_code != 200:
                    print(f"获取任务失败: {response.status_code} - {response.text}")
                    return
                tasks_data = response.json()
                if isinstance(tasks_data, dict):
                    all_tasks = tasks_data.get('results', tasks_data)
                else:
                    all_tasks = tasks_data
                break
            else:
                print(f"获取任务失败: {response.status_code} - {response.text}")
                return
        
        tasks_data = response.json()
        if isinstance(tasks_data, dict):
            # 分页响应格式
            if 'results' in tasks_data:
                tasks = tasks_data['results']
                all_tasks.extend(tasks)
                # 检查是否还有下一页
                if not tasks_data.get('next') or len(tasks) < page_size:
                    break
            else:
                # 非分页响应格式
                all_tasks = tasks_data
                break
        else:
            # 直接返回任务列表
            all_tasks = tasks_data
            break
        
        page += 1
    
    print(f"获取到 {len(all_tasks)} 个任务")
    
    # 过滤出有标注的任务
    annotated_tasks = []
    for task in all_tasks:
        annotations = task.get('annotations', [])
        if annotations:
            # 取最新的标注结果
            latest_annotation = max(annotations, key=lambda x: x.get('created_at', ''))
            
            # 提取标注结果
            annotation_result = latest_annotation.get('result', [])
            time_error_type = None
            
            for result in annotation_result:
                if result.get('from_name') == 'time_error_type':
                    choices = result.get('value', {}).get('choices', [])
                    if choices:
                        time_error_type = choices[0]
            
            # 映射标注标签为英文代码
            mapped_label = label_mapping.get(time_error_type, time_error_type)
            
            # 获取任务数据并处理msc_list转换
            task_data = task.get('data', {}).copy()
            
            # 将msc_list转换为msc_dict格式
            msc_dict = []
            if 'msc_list' in task_data:
                msc_list = task_data.get('msc_list', [])
                for msg in msc_list:
                    author = msg.get('author', '')
                    text = msg.get('text', '')
                    
                    msc_dict.append({
                        'from_user': author == 'User',
                        'text': text
                    })
                
                task_data['msc_dict'] = msc_dict
            
            # 构建导出数据
            export_data = {
                'task_id': task.get('id'),
                'datetime': task_data.get('datetime'),
                'msc_dict': task_data.get('msc_dict', []),
                'text': task_data.get('advisor_response', ''),
                'original_label': task_data.get('original_label'),
                'original_reason': task_data.get('reason'),
                'annotated_label': mapped_label,
                'annotation_id': latest_annotation.get('id'),
                'not_match_original_label': task_data.get('original_label') != mapped_label,
            }
            
            annotated_tasks.append(export_data)
    
    print(f"找到 {len(annotated_tasks)} 个已标注的任务")
    
    if not annotated_tasks:
        print("没有找到已标注的任务")
        return
    
    # 保存到文件
    print(f"保存标注结果到: {output_path}")
    with open(output_path, 'w', encoding='utf-8') as f:
        for task in annotated_tasks:
            f.write(json.dumps(task, ensure_ascii=False) + '\n')
        
    # save diff case
    print(f"保存有差异的标注结果到: {output_path.replace('.jsonl', '.not_match_original_label.jsonl')}")
    with open(output_path.replace('.jsonl', '.not_match_original_label.jsonl'), 'w', encoding='utf-8') as f:
        for task in annotated_tasks:
            if task['not_match_original_label']:
                f.write(json.dumps(task, ensure_ascii=False) + '\n')
    
    print(f"导出完成！共导出 {len(annotated_tasks)} 条标注结果")
    
    # 显示标注结果统计
    label_stats = {}
    for task in annotated_tasks:
        label = task['annotated_label']
        if label:
            label_stats[label] = label_stats.get(label, 0) + 1
    
    print("\n标注结果统计:")
    for label, count in label_stats.items():
        print(f"  {label}: {count} 条")
    
    # 显示一致性分析（原始标签 vs 标注标签）
    consistency_stats = {'consistent': 0, 'inconsistent': 0}
    badcase_origin_label = Counter()
    
    for task in annotated_tasks:
        original = task['original_label']
        annotated = task['annotated_label']
        if original == annotated:
            consistency_stats['consistent'] += 1
        else:
            consistency_stats['inconsistent'] += 1
            badcase_origin_label[original] += 1
    
    print(f"\n标注一致性分析:")
    print(f"  与原始标签一致: {consistency_stats['consistent']} 条")
    print(f"  与原始标签不一致: {consistency_stats['inconsistent']} 条")
    print(f"  不一致的原始标签: {badcase_origin_label}")
    if annotated_tasks:
        consistency_rate = consistency_stats['consistent'] / len(annotated_tasks) * 100
        print(f"  一致性比例: {consistency_rate:.1f}%")


if __name__ == "__main__":
    cli()