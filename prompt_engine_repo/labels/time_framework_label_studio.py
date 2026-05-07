#!/usr/bin/env python3
"""
时间框架标注脚本
用于将时间框架相关数据导入Label Studio进行标注

标注任务：
1. 判断当前ctx中，用户是否主动要求提供时间框架
2. 判断texts中话术，哪两条最适合发送（多选标注任务）
3. 判断origin_time_chosen_texts，哪些text存在时间矛盾话术
"""

import os
import json
import random
import click
import requests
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


def process_time_framework_data(data_path, max_size=200):
    """
    处理时间框架数据，随机采样
    
    Args:
        data_path: 输入数据文件路径
        max_size: 最大数量
    """
    data_list = []
    
    with open(data_path, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                data = json.loads(line.strip())
                data_list.append(data)
    
    # 随机采样
    if len(data_list) > max_size:
        data_list = random.sample(data_list, max_size)
        print(f"从 {len(data_list)} 条数据中随机采样 {max_size} 条")
    else:
        print(f"总共 {len(data_list)} 条数据")
    
    return data_list


def convert_to_label_studio_format(data_list):
    """
    转换为Label Studio格式，固定展示5个选项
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
        
        # 处理texts话术选项，固定5个
        texts = item.get('texts', [])
        for idx in range(5):
            if idx < len(texts):
                text_content = texts[idx]
            else:
                text_content = ""  # 空白占位
        
        # 处理origin_time_chosen_texts选项，固定5个
        origin_texts = item.get('origin_time_chosen_texts', [])
        for idx in range(5):
            if idx < len(origin_texts):
                origin_text_content = origin_texts[idx]
            else:
                origin_text_content = ""  # 空白占位
        
        # Label Studio任务格式
        task = {
            "data": {
                "id": str(i + 1),
                "pair_id": item.get('pair_id', ''),
                "msg_idx": str(item.get('msg_idx', 0)),
                "msc_list": dialogue_history,
                # 固定5个texts选项
                "text_0": texts[0] if len(texts) > 0 else "",
                "text_1": texts[1] if len(texts) > 1 else "",
                "text_2": texts[2] if len(texts) > 2 else "",
                "text_3": texts[3] if len(texts) > 3 else "",
                "text_4": texts[4] if len(texts) > 4 else "",
                # 固定5个origin_texts选项
                "origin_text_0": origin_texts[0] if len(origin_texts) > 0 else "",
                "origin_text_1": origin_texts[1] if len(origin_texts) > 1 else "",
                "origin_text_2": origin_texts[2] if len(origin_texts) > 2 else "",
                "origin_text_3": origin_texts[3] if len(origin_texts) > 3 else "",
                "origin_text_4": origin_texts[4] if len(origin_texts) > 4 else "",
                "content": f"任务ID: {i + 1} - 对话分析"
            }
        }
        
        tasks.append(task)
    
    return tasks


def convert_msc_list_to_msc_dict(task_data):
    """
    将msc_list格式转换为msc_dict结构化格式
    根据label_studio_best_practice.md最佳实践实现
    """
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
    
    return msc_dict


def get_label_config():
    """
    获取Label Studio标注配置，使用固定5个选项
    """
    return '''
<View>
  <Header value="时间框架标注任务"/>
  
  <View style="padding: 20px; background-color: #f5f5f5; border-radius: 8px; margin-bottom: 20px;">
    <Text name="task_info" value="任务ID: $id | 对话ID: $pair_id | 消息索引: $msg_idx" />
  </View>
  
  <Header value="对话内容:" style="font-size: 18px; font-weight: bold; color: #333; margin-bottom: 15px;"/>
  <Paragraphs name="prg" value="$msc_list" layout="dialogue" />
  
  <!-- 任务1: 判断用户是否主动要求时间框架 -->
  <View style="padding: 20px; background-color: #e8f4f8; border-radius: 8px; margin: 20px 0;">
    <Header value="任务1: 用户是否主动要求提供时间框架？" style="font-size: 16px; font-weight: bold; color: #2c5282;"/>
    <Text name="task1_desc" value="请判断在当前对话上下文中，用户是否明确或暗示地要求顾问提供具体的时间预测或时间框架。" />
    <Choices name="user_requests_timeframe" toName="prg" choice="single-radio" required="true">
      <Choice value="yes" style="background-color: #C8E6C9; padding: 10px; margin: 5px; border-radius: 5px;">是 - 用户主动要求时间框架</Choice>
      <Choice value="no" style="background-color: #FFCDD2; padding: 10px; margin: 5px; border-radius: 5px;">否 - 用户未要求时间框架</Choice>
      <Choice value="unclear" style="background-color: #FFF9C4; padding: 10px; margin: 5px; border-radius: 5px;">不明确 - 难以判断</Choice>
    </Choices>
  </View>
  
  <!-- 任务2: 选择最适合的话术 -->
  <View style="padding: 20px; background-color: #fff3cd; border-radius: 8px; margin: 20px 0;">
    <Header value="任务2: 请从以下话术中选择最适合发送的两条" style="font-size: 16px; font-weight: bold; color: #856404;"/>
    <Text name="task2_desc" value="请根据对话上下文，选择最恰当、最符合用户需求的两条回复话术。" />
    
    <!-- 固定5个话术选项 -->
    <View style="padding: 10px; margin: 5px; border: 1px solid #ddd; border-radius: 5px; background-color: #fefefe;">
      <Text name="text_0_label" value="选项 text_0:" style="font-weight: bold; color: #856404;" />
      <Text name="text_0_content" value="$text_0" />
    </View>
    <View style="padding: 10px; margin: 5px; border: 1px solid #ddd; border-radius: 5px; background-color: #fefefe;">
      <Text name="text_1_label" value="选项 text_1:" style="font-weight: bold; color: #856404;" />
      <Text name="text_1_content" value="$text_1" />
    </View>
    <View style="padding: 10px; margin: 5px; border: 1px solid #ddd; border-radius: 5px; background-color: #fefefe;">
      <Text name="text_2_label" value="选项 text_2:" style="font-weight: bold; color: #856404;" />
      <Text name="text_2_content" value="$text_2" />
    </View>
    <View style="padding: 10px; margin: 5px; border: 1px solid #ddd; border-radius: 5px; background-color: #fefefe;">
      <Text name="text_3_label" value="选项 text_3:" style="font-weight: bold; color: #856404;" />
      <Text name="text_3_content" value="$text_3" />
    </View>
    <View style="padding: 10px; margin: 5px; border: 1px solid #ddd; border-radius: 5px; background-color: #fefefe;">
      <Text name="text_4_label" value="选项 text_4:" style="font-weight: bold; color: #856404;" />
      <Text name="text_4_content" value="$text_4" />
    </View>
    
    <Choices name="best_texts" toName="prg" choice="multiple" required="true">
      <Choice value="text_0">选择 text_0</Choice>
      <Choice value="text_1">选择 text_1</Choice>
      <Choice value="text_2">选择 text_2</Choice>
      <Choice value="text_3">选择 text_3</Choice>
      <Choice value="text_4">选择 text_4</Choice>
    </Choices>
  </View>
  
  <!-- 任务3: 识别时间矛盾话术 -->
  <View style="padding: 20px; background-color: #f8d7da; border-radius: 8px; margin: 20px 0;">
    <Header value="任务3: 请选择存在时间矛盾的话术" style="font-size: 16px; font-weight: bold; color: #721c24;"/>
    <Text name="task3_desc" value="请识别以下话术中存在时间逻辑矛盾、时间信息不一致或与当前时间不符的内容。" />
    
    <!-- 固定5个原始话术选项 -->
    <View style="padding: 10px; margin: 5px; border: 1px solid #ddd; border-radius: 5px; background-color: #fefefe;">
      <Text name="origin_text_0_label" value="选项 origin_text_0:" style="font-weight: bold; color: #721c24;" />
      <Text name="origin_text_0_content" value="$origin_text_0" />
    </View>
    <View style="padding: 10px; margin: 5px; border: 1px solid #ddd; border-radius: 5px; background-color: #fefefe;">
      <Text name="origin_text_1_label" value="选项 origin_text_1:" style="font-weight: bold; color: #721c24;" />
      <Text name="origin_text_1_content" value="$origin_text_1" />
    </View>
    <View style="padding: 10px; margin: 5px; border: 1px solid #ddd; border-radius: 5px; background-color: #fefefe;">
      <Text name="origin_text_2_label" value="选项 origin_text_2:" style="font-weight: bold; color: #721c24;" />
      <Text name="origin_text_2_content" value="$origin_text_2" />
    </View>
    <View style="padding: 10px; margin: 5px; border: 1px solid #ddd; border-radius: 5px; background-color: #fefefe;">
      <Text name="origin_text_3_label" value="选项 origin_text_3:" style="font-weight: bold; color: #721c24;" />
      <Text name="origin_text_3_content" value="$origin_text_3" />
    </View>
    <View style="padding: 10px; margin: 5px; border: 1px solid #ddd; border-radius: 5px; background-color: #fefefe;">
      <Text name="origin_text_4_label" value="选项 origin_text_4:" style="font-weight: bold; color: #721c24;" />
      <Text name="origin_text_4_content" value="$origin_text_4" />
    </View>
    
    <Choices name="contradictory_texts" toName="prg" choice="multiple">
      <Choice value="origin_text_0">选择 origin_text_0</Choice>
      <Choice value="origin_text_1">选择 origin_text_1</Choice>
      <Choice value="origin_text_2">选择 origin_text_2</Choice>
      <Choice value="origin_text_3">选择 origin_text_3</Choice>
      <Choice value="origin_text_4">选择 origin_text_4</Choice>
    </Choices>
  </View>
  
</View>
'''


@click.group()
def cli():
    """时间框架标注工具"""
    pass


@cli.command()
@click.option('--data-path', '-d', default='/data/shi/repos/light-reward/tmp/time_error_need_to_check_data.jsonl', 
              help='输入数据文件路径')
@click.option('--output-path', '-o', default='./label_tmp/time_framework_labeled_tasks.jsonl', 
              help='输出文件路径')
@click.option('--max-size', '-m', type=int, default=200, 
              help='最大数据量')
def convert(data_path, output_path, max_size):
    """转换数据为Label Studio格式"""
    print(f"处理数据文件: {data_path}")
    
    # 确保输出目录存在
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    # 处理数据
    data_list = process_time_framework_data(data_path, max_size)
    print(f"总共采样 {len(data_list)} 条数据")
    
    # 转换格式
    tasks = convert_to_label_studio_format(data_list)
    
    # 保存
    with open(output_path, 'w', encoding='utf-8') as f:
        for task in tasks:
            f.write(json.dumps(task, ensure_ascii=False) + '\n')
    
    print(f"转换完成，保存到: {output_path}")


@cli.command()
@click.option('--data-path', '-d', help='要导入的数据文件路径（可选）')
@click.option('--max-size', '-m', type=int, default=200, 
              help='最大数据量')
def create_time_framework_project(data_path, max_size):
    """创建时间框架标注项目并导入数据"""
    print("创建时间框架标注项目...")
    
    # 项目配置
    project_config = {
        'title': '时间框架标注项目',
        'description': '对时间框架相关话术进行多任务标注',
        'label_config': get_label_config(),
        'expert_instruction': '''
标注说明：

**任务1: 用户时间框架需求判断**
- 是：用户明确询问或暗示需要时间预测（如"什么时候"、"多久"、"时间框架"等）
- 否：用户未提及时间相关需求
- 不明确：难以确定用户是否需要时间信息

**任务2: 最佳话术选择**
- 请选择最符合用户需求、最恰当的两条回复话术
- 考虑话术的适当性、专业性和针对性

**任务3: 时间矛盾识别**
- 识别存在时间逻辑矛盾的话术
- 包括：时间冲突、过于具体的预测、不合理的时间范围等

请仔细阅读对话内容，根据上下文进行准确标注。
        ''',
        'color': '#2196F3'
    }
    
    # 创建项目
    project_id = create_project(project_config)
    
    if project_id:
        print(f"项目创建成功，项目ID: {project_id}")
        print(f"项目访问地址: {LABEL_STUDIO_URL}/projects/{project_id}/")
        
        # 如果提供了数据路径，则导入数据
        if data_path:
            print(f"开始导入数据: {data_path}")
            
            # 处理和转换数据
            data_list = process_time_framework_data(data_path, max_size)
            tasks = convert_to_label_studio_format(data_list)
            
            # 临时保存转换后的数据
            temp_path = './label_tmp/temp_time_framework_tasks.jsonl'
            os.makedirs(os.path.dirname(temp_path), exist_ok=True)
            
            with open(temp_path, 'w', encoding='utf-8') as f:
                for task in tasks:
                    f.write(json.dumps(task, ensure_ascii=False) + '\n')
            
            # 导入到Label Studio
            success = import_tasks_to_project(project_id, temp_path)
            
            if success:
                print(f"数据导入成功！共导入 {len(tasks)} 条任务")
                print(f"开始标注: {LABEL_STUDIO_URL}/projects/{project_id}/")
            else:
                print("数据导入失败")
    else:
        print("项目创建失败")


@cli.command()
@click.option('--project-id', '-p', required=True, type=int, help='Label Studio项目ID')
@click.option('--output-path', '-o', default='./label_tmp/time_framework_annotations.jsonl', 
              help='输出文件路径')
def export_annotations(project_id, output_path):
    """导出标注结果"""
    print(f"导出项目 {project_id} 的标注结果...")
    
    # 确保输出目录存在
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    try:
        # 获取项目的所有任务
        response = requests.get(
            f'{LABEL_STUDIO_URL}/api/projects/{project_id}/tasks/',
            headers={'Authorization': f'Token {API_KEY}'},
            params={'fields': 'all'}
        )
        
        if response.status_code != 200:
            print(f"获取任务失败: {response.status_code} - {response.text}")
            return
        
        tasks = response.json()
        if isinstance(tasks, dict):
            tasks = tasks.get('results', tasks.get('tasks', []))
        
        # 处理标注结果
        annotated_results = []
        for task in tasks:
            annotations = task.get('annotations', [])
            if not annotations:
                continue
                
            task_data = task.get('data', {})
            latest_annotation = annotations[-1]
            annotation_result = latest_annotation.get('result', [])
            
            # 解析标注结果
            user_requests_timeframe = None
            best_texts_choices = []
            contradictory_texts_choices = []
            
            for item in annotation_result:
                from_name = item.get('from_name', '')
                if from_name == 'user_requests_timeframe':
                    choices = item.get('value', {}).get('choices', [])
                    user_requests_timeframe = choices[0] if choices else None
                elif from_name == 'best_texts':
                    choices = item.get('value', {}).get('choices', [])
                    best_texts_choices = choices if choices else []
                elif from_name == 'contradictory_texts':
                    choices = item.get('value', {}).get('choices', [])
                    contradictory_texts_choices = choices if choices else []
            
            # 获取具体的话术内容（处理Label Studio的选择格式）
            best_texts_content = []
            for choice in best_texts_choices:
                # Label Studio返回的格式是 "选择 text_0"，需要提取实际的key
                if choice.startswith('选择 '):
                    actual_key = choice.replace('选择 ', '')
                    if actual_key in task_data:
                        content = task_data.get(actual_key, '')
                        if content:  # 只添加非空内容
                            best_texts_content.append({
                                'id': actual_key,
                                'content': content
                            })
            
            contradictory_texts_content = []
            for choice in contradictory_texts_choices:
                # Label Studio返回的格式是 "选择 origin_text_0"，需要提取实际的key
                if choice.startswith('选择 '):
                    actual_key = choice.replace('选择 ', '')
                    if actual_key in task_data:
                        content = task_data.get(actual_key, '')
                        if content:  # 只添加非空内容
                            contradictory_texts_content.append({
                                'id': actual_key,
                                'content': content
                            })
            
            # 获取所有可选话术的完整信息（用于分析对比）
            all_texts = []
            all_origin_texts = []
            
            # 将选择转换为实际的key列表，用于匹配
            actual_best_choices = []
            for choice in best_texts_choices:
                if choice.startswith('选择 '):
                    actual_best_choices.append(choice.replace('选择 ', ''))
            
            actual_contradictory_choices = []
            for choice in contradictory_texts_choices:
                if choice.startswith('选择 '):
                    actual_contradictory_choices.append(choice.replace('选择 ', ''))
            
            for i in range(5):
                text_key = f'text_{i}'
                origin_text_key = f'origin_text_{i}'
                
                if text_key in task_data and task_data[text_key]:
                    all_texts.append({
                        'id': text_key,
                        'content': task_data[text_key],
                        'selected': text_key in actual_best_choices
                    })
                
                if origin_text_key in task_data and task_data[origin_text_key]:
                    all_origin_texts.append({
                        'id': origin_text_key,
                        'content': task_data[origin_text_key],
                        'marked_contradictory': origin_text_key in actual_contradictory_choices
                    })
            
            # 转换msc_list为msc_dict格式
            msc_dict = convert_msc_list_to_msc_dict(task_data)
            
            # 构建导出数据
            result = {
                'task_id': task.get('id'),
                'pair_id': task_data.get('pair_id', ''),
                'msg_idx': task_data.get('msg_idx', ''),
                'msc_dict': msc_dict,  # 转换后的对话格式
                
                # 任务1: 用户时间框架需求判断结果
                'user_requests_timeframe': user_requests_timeframe,
                
                # 任务2: 最佳话术选择结果
                'best_texts_choices': best_texts_choices,  # 选择的编号
                'best_texts_content': best_texts_content,  # 具体话术内容
                'all_texts': all_texts,  # 所有可选话术及是否被选择
                
                # 任务3: 时间矛盾话术识别结果
                'contradictory_texts_choices': contradictory_texts_choices,  # 选择的编号
                'contradictory_texts_content': contradictory_texts_content,  # 具体话术内容
                'all_origin_texts': all_origin_texts,  # 所有原始话术及是否被标记为矛盾
                
                # 标注元信息
                'annotated_at': latest_annotation.get('created_at'),
                'annotated_by': latest_annotation.get('created_by', {}).get('email', '')
            }
            annotated_results.append(result)
        
        # 保存结果
        with open(output_path, 'w', encoding='utf-8') as f:
            for result in annotated_results:
                f.write(json.dumps(result, ensure_ascii=False) + '\n')
        
        print(f"成功导出 {len(annotated_results)} 条标注结果到: {output_path}")
        
    except Exception as e:
        print(f"导出失败: {e}")
        print(f"可以手动从Label Studio界面导出: {LABEL_STUDIO_URL}/projects/{project_id}/export")


if __name__ == "__main__":
    cli()