#!/usr/bin/env python3
"""
共情SFT数据标注脚本
用于将共情SFT训练数据导入Label Studio进行质量检查标注
"""

import os
import sys
import json
import random
import click
import requests
from collections import defaultdict

# 添加父目录到sys.path以导入通用函数
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from common_label_studio import create_project, import_tasks_to_project, LABEL_STUDIO_URL, API_KEY
from pytools.tools import cprint


def convert_msc_dict_to_msc_list(msc_dict):
    """将msc_dict格式转换为Label Studio对话显示格式"""
    msc_list = []
    for msg in msc_dict:
        author = "User" if msg.get('from_user') else "Advisor"
        text = msg.get('text', '')
        
        msc_list.append({
            "author": author,
            "text": text
        })
    
    return msc_list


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


def get_all_tasks_with_pagination(project_id):
    """
    使用分页API获取项目的所有任务
    根据label_studio_best_practice.md最佳实践实现
    """
    all_tasks = []
    page = 1
    page_size = 100
    
    while True:
        params = {
            'project': project_id,
            'page': page,
            'page_size': page_size,
            'fields': 'all'
        }
        
        response = requests.get(
            f'{LABEL_STUDIO_URL}/api/tasks/',
            headers={'Authorization': f'Token {API_KEY}'},
            params=params
        )
        
        if response.status_code != 200:
            cprint(f"❌ 获取任务失败: {response.status_code} - {response.text}", style="red")
            break
            
        result = response.json()
        tasks = result.get('tasks', [])
        
        if not tasks:
            break
            
        all_tasks.extend(tasks)
        
        if len(tasks) < page_size:
            break
            
        page += 1
        
        # 防止无限循环
        if page > 1000:
            cprint("⚠️  页数超过1000，停止获取", style="yellow")
            break
    
    return all_tasks


def convert_to_label_studio_format(data_list):
    """转换数据为Label Studio标注格式"""
    tasks = []
    
    for i, item in enumerate(data_list):
        # 转换对话格式
        msc_dict = item.get('msc_dict', [])
        msc_list = convert_msc_dict_to_msc_list(msc_dict)
        
        # 截取对话历史（如果太长，保留最后20轮）
        if len(msc_list) > 20:
            msc_list = msc_list[-20:]
        
        # 构建Label Studio任务格式
        task = {
            "data": {
                "msc_list": msc_list,  # 对话显示
                "pair_id": item.get('pair_id', ''),
                "msg_idx": item.get('msg_idx', 0),
                "sample_reason": item.get('sample_reason', ''),
                "task_index": i + 1,
                "total_messages": len(msc_dict)
            }
        }
        
        tasks.append(task)
    
    return tasks


def sample_data_by_reason(data_path, max_size=300):
    """按sample_reason类型进行均衡采样"""
    cprint(f"📁 正在读取数据文件: {data_path}", style="blue")
    
    # 读取所有数据
    all_data = []
    with open(data_path, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                all_data.append(json.loads(line.strip()))
    
    cprint(f"📊 共读取 {len(all_data)} 条数据", style="white")
    
    # 按sample_reason分类
    reason_groups = defaultdict(list)
    for item in all_data:
        reason = item.get('sample_reason', 'unknown')
        reason_groups[reason].append(item)
    
    # 显示各类型数量
    cprint("\n📋 数据分布情况:", style="blue")
    for reason, items in reason_groups.items():
        cprint(f"  {reason}: {len(items)} 条", style="white")
    
    # 均衡采样
    sampled_data = []
    num_types = len(reason_groups)
    samples_per_type = max_size // num_types
    remaining_samples = max_size % num_types
    
    cprint(f"\n🎯 采样策略: 每类型 {samples_per_type} 条，余 {remaining_samples} 条", style="cyan")
    
    for i, (reason, items) in enumerate(reason_groups.items()):
        # 前面几个类型多分配1条（处理余数）
        current_samples = samples_per_type + (1 if i < remaining_samples else 0)
        
        # 如果该类型数据不足，全部采样
        sample_size = min(len(items), current_samples)
        sampled_items = random.sample(items, sample_size)
        sampled_data.extend(sampled_items)
        
        cprint(f"  ✅ {reason}: 采样 {sample_size} 条", style="green")
    
    # 随机打乱顺序
    random.shuffle(sampled_data)
    
    cprint(f"\n🎉 采样完成，共 {len(sampled_data)} 条数据", style="green")
    return sampled_data


@click.group()
def cli():
    """共情SFT数据标注工具"""
    pass


@cli.command()
@click.option('--data-path', '-d', default='./tmp/empathy_sft_data_need_to_check.jsonl', help='输入数据文件路径')
@click.option('--output-path', '-o', default='./label_tmp/empathy_sft_check_tasks.jsonl', help='输出文件路径')
@click.option('--max-size', '-m', type=int, default=300, help='最大采样数量')
def convert(data_path, output_path, max_size):
    """转换数据为Label Studio格式"""
    
    # 检查输入文件
    if not os.path.exists(data_path):
        cprint(f"❌ 输入文件不存在: {data_path}", style="red")
        return
    
    # 创建输出目录
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    # 采样数据
    sampled_data = sample_data_by_reason(data_path, max_size)
    
    # 转换格式
    cprint("\n🔄 正在转换数据格式...", style="blue")
    tasks = convert_to_label_studio_format(sampled_data)
    
    # 保存结果
    with open(output_path, 'w', encoding='utf-8') as f:
        for task in tasks:
            f.write(json.dumps(task, ensure_ascii=False) + '\n')
    
    cprint(f"✅ 数据转换完成！", style="green")
    cprint(f"📁 输出文件: {output_path}", style="blue")
    cprint(f"📊 转换了 {len(tasks)} 条任务", style="white")


@cli.command()
@click.option('--data-path', '-d', default='./tmp/empathy_sft_data_need_to_check.jsonl', help='要导入的数据文件路径')
@click.option('--max-size', '-m', type=int, default=300, help='最大采样数量')
@click.option('--temp-data-path', default='./label_tmp/empathy_sft_check_tasks.jsonl', help='临时转换数据路径')
def create_empathy_sft_check_project(data_path, max_size, temp_data_path):
    """创建共情SFT数据质量检查项目并导入数据"""
    
    # Label Studio配置 - 简化的三选项共情需求标注
    label_config = """
    <View>
        <Header value="共情SFT数据标注 - 共情需求判断"/>
        
        <!-- 对话内容显示 -->
        <Paragraphs name="prg" value="$msc_list" layout="dialogue" />
        
        <!-- 核心标注选项 -->
        <Choices name="empathy_need" toName="prg" choice="single" showInline="true">
            <Choice value="需要共情" />
            <Choice value="不需要共情" />
            <Choice value="非共情最佳时机" />
            <Choice value="上文已经有高质量共情" />
        </Choices>
        
        <!-- 备注区域 -->
        <TextArea name="notes" toName="prg" placeholder="请输入判断理由或其他说明..." rows="3" />
    </View>
    """
    
    # 项目配置
    project_config = {
        'title': '共情SFT数据标注 - 共情需求判断',
        'description': f'''
        对共情SFT训练数据进行共情需求标注。
        
        📋 标注任务:
        判断当前对话情况下是否需要共情回复
        
        📊 数据规模: {max_size} 条采样数据
        📁 数据来源: {data_path}
        
        🎯 四种标注选项:
        1. 需要共情: 用户表达了情感需求，需要共情回复
        2. 不需要共情: 用户情绪平稳，无需共情
        3. 非共情最佳时机: 当前不是共情的最佳时机
        4. 上文已经有高质量共情: 顾问刚刚已经提供了高质量共情
        
        💡 标注重点:
        根据对话上下文和用户情感状态，准确判断共情需求
        ''',
        'label_config': label_config,
        'expert_instruction': '''
        ## 共情需求标注指南
        
        ### 标注选项说明:
        
        **需要共情 🟢:**
        - 用户表达了负面情绪（难过、焦虑、沮丧等）
        - 用户描述困难处境或挫折经历
        - 用户寻求情感支持和理解
        - 用户表现出脆弱和需要关怀
        
        **不需要共情 🔵:**
        - 用户情绪平稳，进行事实性咨询
        - 用户询问具体信息或操作步骤
        - 对话偏重于理性分析和问题解决
        - 用户表现积极乐观
        
        **非共情最佳时机 🟠:**
        - 用户刚提出问题，还没展现深层情感需求
        - 当前需要先收集更多信息再共情
        - 用户正处于思考或决策状态
        
        **上文已经有高质量共情 🟣:**
        - 顾问在前面的回复中已经提供了恰当的共情
        - 用户的情感需求已经得到了充分的理解和回应
        - 此时继续共情会显得重复或过度
        - 应该转向其他类型的回复（如建议、分析等）
        
        ### 判断原则:
        1. 重点关注用户的最新消息和情感状态
        2. 考虑对话的整体脉络和发展阶段
        3. 平衡情感支持与问题解决的时机
        
        ### 边界情况:
        - 当用户情感表达不明确时，倾向于选择"非共情最佳时机"
        - 当已经提供过共情但用户继续表达情感时，选择"需要共情"
        ''',
        'color': '#E91E63'
    }
    
    cprint("🚀 开始创建共情SFT数据质量检查项目", style="blue")
    
    # 创建项目
    project_id = create_project(project_config)
    
    if not project_id:
        cprint("❌ 项目创建失败", style="red")
        return
    
    # 准备数据
    if not os.path.exists(data_path):
        cprint(f"❌ 输入文件不存在: {data_path}", style="red")
        return
    
    # 采样和转换数据
    cprint("\n📊 正在准备数据...", style="blue")
    sampled_data = sample_data_by_reason(data_path, max_size)
    tasks = convert_to_label_studio_format(sampled_data)
    
    # 保存临时文件
    os.makedirs(os.path.dirname(temp_data_path), exist_ok=True)
    with open(temp_data_path, 'w', encoding='utf-8') as f:
        for task in tasks:
            f.write(json.dumps(task, ensure_ascii=False) + '\n')
    
    # 导入数据
    success = import_tasks_to_project(project_id, temp_data_path)
    
    if success:
        cprint("\n🎉 项目创建和数据导入完成！", style="green")
        cprint(f"🌐 访问地址: http://192.168.12.228:8080/projects/{project_id}/", style="blue")
        cprint(f"📊 导入了 {len(tasks)} 条采样数据", style="white")
        
        # 显示采样统计
        reason_counts = defaultdict(int)
        for item in sampled_data:
            reason = item.get('sample_reason', 'unknown')
            reason_counts[reason] += 1
        
        cprint("\n📋 采样统计:", style="cyan")
        for reason, count in reason_counts.items():
            cprint(f"  {reason}: {count} 条", style="white")
    else:
        cprint("❌ 数据导入失败", style="red")


@click.command()
@click.option('--project-id', '-p', required=True, type=int, help='Label Studio项目ID')
@click.option('--output-path', '-o', help='输出文件路径（可选）')
def export_annotations(project_id, output_path):
    """导出共情SFT标注结果"""
    
    # 默认输出路径（包含项目ID）
    if not output_path:
        output_path = f'./label_tmp/empathy_sft_annotations_project_{project_id}.jsonl'
    
    # 确保输出目录存在
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    cprint(f"📤 开始导出项目 {project_id} 的标注结果...", style="blue")
    
    try:
        # 使用分页API获取所有任务
        cprint("📋 正在获取所有任务...", style="blue")
        all_tasks = get_all_tasks_with_pagination(project_id)
        
        if not all_tasks:
            cprint("⚠️  未找到任何任务", style="yellow")
            return
        
        cprint(f"📊 获取到 {len(all_tasks)} 个任务", style="white")
        
        # 处理标注结果
        annotated_results = []
        annotated_count = 0
        
        for task in all_tasks:
            annotations = task.get('annotations', [])
            if not annotations:
                continue
                
            task_data = task.get('data', {})
            latest_annotation = annotations[-1]
            annotation_result = latest_annotation.get('result', [])
            
            # 解析标注结果
            empathy_need = None
            notes = None
            
            for item in annotation_result:
                from_name = item.get('from_name', '')
                if from_name == 'empathy_need':
                    choices = item.get('value', {}).get('choices', [])
                    empathy_need = choices[0] if choices else None
                elif from_name == 'notes':
                    text_value = item.get('value', {}).get('text', [''])
                    notes = text_value[0] if text_value else None
            
            # 转换msc_list为msc_dict格式
            msc_dict = convert_msc_list_to_msc_dict(task_data)
            
            # 构建导出数据
            result = {
                'task_id': task.get('id'),
                'pair_id': task_data.get('pair_id', ''),
                'msg_idx': task_data.get('msg_idx', ''),
                'sample_reason': task_data.get('sample_reason', ''),
                'msc_dict': msc_dict,  # 转换后的对话格式
                
                # 标注结果
                'empathy_need': empathy_need,
                'notes': notes,
                
                # 标注元信息
                'annotated_at': latest_annotation.get('created_at'),
                'annotated_by': latest_annotation.get('created_by', {}).get('email', ''),
                'task_index': task_data.get('task_index', ''),
                'total_messages': task_data.get('total_messages', 0)
            }
            annotated_results.append(result)
            annotated_count += 1
        
        # 保存结果
        with open(output_path, 'w', encoding='utf-8') as f:
            for result in annotated_results:
                f.write(json.dumps(result, ensure_ascii=False) + '\n')
        
        cprint(f"✅ 导出完成！", style="green")
        cprint(f"📁 输出文件: {output_path}", style="blue")
        cprint(f"📊 已标注任务: {annotated_count}/{len(all_tasks)} 条", style="white")
        
        # 统计标注结果分布
        if annotated_results:
            empathy_counts = defaultdict(int)
            for result in annotated_results:
                label = result.get('empathy_need', '未标注')
                empathy_counts[label] += 1
            
            cprint("\n📋 标注结果分布:", style="cyan")
            for label, count in empathy_counts.items():
                cprint(f"  {label}: {count} 条", style="white")
                
        # 统计sample_reason分布
        if annotated_results:
            reason_counts = defaultdict(int)
            for result in annotated_results:
                reason = result.get('sample_reason', 'unknown')
                reason_counts[reason] += 1
            
            cprint("\n📋 样本原因分布:", style="cyan")
            for reason, count in reason_counts.items():
                cprint(f"  {reason}: {count} 条", style="white")
        
    except Exception as e:
        cprint(f"❌ 导出失败: {e}", style="red")
        cprint(f"💡 可以手动从Label Studio界面导出: {LABEL_STUDIO_URL}/projects/{project_id}/export", style="yellow")


if __name__ == "__main__":
    cli()