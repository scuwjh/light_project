#!/usr/bin/env python3
"""
Empathy Context 标注脚本
用于对共情场景进行标注：需要共情/非共情场景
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
    create_project, import_tasks_to_project, export_project_annotations
)


def process_empathy_data(data_path, max_size=None):
    """
    处理共情数据，过滤无效数据
    
    Args:
        data_path: 输入数据文件路径
        max_size: 最大处理数据量
    """
    valid_data = []
    total_count = 0
    filtered_count = 0
    
    with open(data_path, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                total_count += 1
                try:
                    data = json.loads(line.strip())
                    res = data.get('res', '').strip('*')
                    
                    # 过滤条件：res必须是'True'或'False'
                    if res in ['True', 'False']:
                        valid_data.append(data)
                    else:
                        filtered_count += 1
                        
                except json.JSONDecodeError:
                    filtered_count += 1
                    continue
                
                # 如果设定了最大数量，达到后停止
                if max_size and len(valid_data) >= max_size:
                    break
    
    print(f"总数据量: {total_count}")
    print(f"有效数据量: {len(valid_data)}")
    print(f"过滤数据量: {filtered_count}")
    
    return valid_data


def convert_to_label_studio_format(data_list):
    """
    将数据转换为Label Studio格式
    
    Args:
        data_list: 原始数据列表
    """
    tasks = []
    
    for i, item in enumerate(data_list):
        # 构建对话历史（标准格式）
        dialogue_history = []
        msc_dict = item.get('msc_dict', [])
        
        # 限制对话长度，保留最后23句话
        if len(msc_dict) > 23:
            msc_dict = msc_dict[-23:]
        
        for msg in msc_dict:
            if msg.get('from_user'):
                author = "User"
            else:
                author = "Advisor"
                
            dialogue_history.append({
                "author": author,
                "text": msg.get('text', '')
            })
        
        # 构建Label Studio任务格式
        task = {
            "data": {
                "msc_list": dialogue_history,  # 对话内容，用于Paragraphs组件渲染
                "res_value": item.get('res', ''),  # 原始判断结果
                "info_summary": f"会话ID: {item.get('info', {}).get('unique_id', 'N/A')}",  # info信息摘要
                "sample_info": f"消息索引: {item.get('sample', {}).get('msg_idx', 'N/A')}, 原因: {item.get('sample', {}).get('sample_reason', 'N/A')}",  # sample信息
                "conversation_id": item.get('info', {}).get('unique_id', f'conv_{i}'),  # 对话ID
                "task_id": i + 1
            }
        }
        
        tasks.append(task)
    
    return tasks


def save_tasks_to_file(tasks, output_path):
    """保存任务到JSONL文件"""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        for task in tasks:
            f.write(json.dumps(task, ensure_ascii=False) + '\n')
    
    print(f"已保存 {len(tasks)} 个任务到 {output_path}")


def create_empathy_project_config():
    """创建共情标注项目配置"""
    
    label_config = '''<View>
  <Header value="共情场景标注"/>
  
  <!-- 对话内容显示 -->
  <View style="box-shadow: 2px 2px 5px #999; padding: 20px; margin: 10px; border-radius: 5px;">
    <Header value="对话内容" size="4"/>
    <Paragraphs name="conversation" value="$msc_list" layout="dialogue" />
  </View>
  
  <!-- 辅助信息显示 -->
  <View style="background-color: #f8f9fa; padding: 15px; margin: 10px; border-radius: 5px; border-left: 4px solid #007bff;">
    <Header value="辅助信息" size="4"/>
    <Text name="res_info" value="原始判断: $res_value" />
    <Text name="info_display" value="$info_summary" />
    <Text name="sample_display" value="$sample_info" />
  </View>
  
  <!-- 标注选项 -->
  <View style="margin-top: 20px;">
    <Header value="请判断该对话场景是否需要共情：" size="4"/>
    <Choices name="empathy_need" toName="conversation" required="true">
      <Choice value="need_empathy" style="background-color: #ff6b6b; color: white; padding: 10px 20px; margin: 5px; border-radius: 5px;">需要共情</Choice>
      <Choice value="no_empathy" style="background-color: #28a745; color: white; padding: 10px 20px; margin: 5px; border-radius: 5px;">非共情场景</Choice>
    </Choices>
  </View>
  
  <!-- 可选的备注 -->
  <View style="margin-top: 15px;">
    <Header value="备注（可选）" size="4"/>
    <TextArea name="notes" toName="conversation" placeholder="请填写标注理由或其他说明..." maxSubmissions="1" rows="3"/>
  </View>
</View>'''

    project_config = {
        'title': '共情场景标注项目',
        'description': '对用户与顾问的对话进行共情场景判断，标注是否需要共情回应',
        'label_config': label_config,
        'expert_instruction': '''
# 共情场景标注指南

## 标注原则

**需要共情**的情况：
- 用户表达强烈的负面情绪（伤心、愤怒、绝望等）
- 用户倾诉痛苦经历或困扰
- 用户表现出脆弱、恐惧、焦虑
- 用户表达自我否定、价值感缺失
- 用户描述具体的负面事件后表达情感

**非共情场景**的情况：
- 纯事实性提问或陈述
- 程序性确认或信息查询
- 低强度的日常抱怨
- 用户转向积极思考或计划
- 情绪表达不够直接明确

## 标注说明

1. 重点关注用户的**最新发言**
2. 判断是否存在明显的情感需求
3. 考虑如果顾问忽略这种情感表达，是否会显得冷漠
4. 可在备注中说明判断理由

请仔细阅读对话内容，特别是用户的情感表达，做出准确判断。
        ''',
        'color': '#FF6B6B'  # 暖色调，符合共情主题
    }
    
    return project_config


@click.group()
def cli():
    """共情场景标注工具"""
    pass


@cli.command()
@click.option('--data-path', '-d', default='/data/shi/gen/empathy_ctx_judge.jsonl.0924.done', help='输入数据文件路径')
@click.option('--output-path', '-o', default='./label_tmp/empathy_ctx_tasks.jsonl', help='输出文件路径')
@click.option('--max-size', '-m', type=int, help='最大处理数据量')
def convert(data_path, output_path, max_size):
    """转换数据为Label Studio格式"""
    
    if not os.path.exists(data_path):
        print(f"错误: 输入文件不存在 {data_path}")
        return
    
    print(f"开始处理数据文件: {data_path}")
    
    # 处理数据
    valid_data = process_empathy_data(data_path, max_size)
    
    if not valid_data:
        print("没有有效数据可处理")
        return
    
    # 转换为Label Studio格式
    print("转换为Label Studio格式...")
    tasks = convert_to_label_studio_format(valid_data)
    
    # 保存到文件
    save_tasks_to_file(tasks, output_path)
    
    print(f"转换完成，共处理 {len(tasks)} 条数据")


@cli.command()
@click.option('--data-path', '-d', help='要导入的数据文件路径（可选）')
@click.option('--max-size', '-m', type=int, default=200, help='最大处理数据量（默认200）')
def create_empathy_project(data_path, max_size):
    """创建共情标注项目并可选导入数据"""
    
    # 如果没有指定数据路径，使用默认路径
    if not data_path:
        data_path = '/data/shi/gen/empathy_ctx_judge.jsonl.0924.done'
    
    print(f"创建共情场景标注项目...")
    
    # 创建项目配置
    project_config = create_empathy_project_config()
    
    # 创建Label Studio项目
    project_id = create_project(project_config)
    
    if not project_id:
        print("项目创建失败")
        return
    
    print(f"项目创建成功，ID: {project_id}")
    print(f"项目URL: {LABEL_STUDIO_URL}/projects/{project_id}/")
    
    # 如果数据文件存在，导入数据
    if os.path.exists(data_path):
        print(f"准备导入数据: {data_path}")
        
        # 处理数据
        valid_data = process_empathy_data(data_path, max_size)
        
        if valid_data:
            # 转换格式
            tasks = convert_to_label_studio_format(valid_data)
            
            # 保存临时文件
            temp_file = './label_tmp/empathy_temp.jsonl'
            save_tasks_to_file(tasks, temp_file)
            
            # 导入到Label Studio
            success = import_tasks_to_project(project_id, temp_file)
            
            if success:
                print(f"数据导入成功，共 {len(tasks)} 条")
                # 清理临时文件
                if os.path.exists(temp_file):
                    os.remove(temp_file)
            else:
                print("数据导入失败")
        else:
            print("没有有效数据可导入")
    else:
        print(f"数据文件不存在: {data_path}")
        print("仅创建了空项目")


@cli.command()
@click.option('--project-id', '-p', required=True, type=int, help='Label Studio项目ID')
@click.option('--output-path', '-o', default='./label_tmp/empathy_annotations.jsonl', help='输出文件路径')
@click.option('--format', '-f', default='jsonl', type=click.Choice(['json', 'jsonl']), help='导出格式')
def export_annotations(project_id, output_path, format):
    """导出标注结果"""
    
    print(f"开始导出项目 {project_id} 的标注结果...")
    
    # 调用通用导出函数
    success = export_project_annotations(project_id, output_path, format)
    
    if success:
        print(f"标注结果导出成功: {output_path}")
        
        # 显示一些统计信息
        if os.path.exists(output_path):
            # 统计导出的数据
            try:
                with open(output_path, 'r', encoding='utf-8') as f:
                    if format == 'jsonl':
                        count = sum(1 for line in f if line.strip())
                    else:
                        data = json.load(f)
                        count = len(data) if isinstance(data, list) else 1
                
                print(f"共导出 {count} 条已标注的数据")
                
                # 分析标注分布
                empathy_stats = {'需要共情': 0, '非共情场景': 0}
                
                with open(output_path, 'r', encoding='utf-8') as f:
                    if format == 'jsonl':
                        for line in f:
                            if line.strip():
                                item = json.loads(line.strip())
                                choice = item.get('annotation', {}).get('empathy_need')
                                if choice in empathy_stats:
                                    empathy_stats[choice] += 1
                    else:
                        data = json.load(f)
                        for item in data:
                            choice = item.get('annotation', {}).get('empathy_need')
                            if choice in empathy_stats:
                                empathy_stats[choice] += 1
                
                print(f"标注分布: 需要共情 {empathy_stats['需要共情']} 条, 非共情场景 {empathy_stats['非共情场景']} 条")
                
            except Exception as e:
                print(f"分析导出数据时出错: {e}")
    else:
        print("标注结果导出失败")


if __name__ == "__main__":
    cli()