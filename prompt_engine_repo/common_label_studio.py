#!/usr/bin/env python3
"""
Label Studio 通用管理脚本
提供项目列表、删除等常用功能
"""
import os
import sys
import json
import click
import requests
from tqdm import tqdm
from pytools.cli import script
from pytools.tools import cprint

# Label Studio 配置
LABEL_STUDIO_URL = 'http://192.168.12.228:8080'
API_KEY = 'e92459cdd68d7f0433082ba21210f0f2809126dd'


def get_projects():
    """获取所有 Label Studio 项目"""
    response = requests.get(
        f'{LABEL_STUDIO_URL}/api/projects/',
        headers={'Authorization': f'Token {API_KEY}'}
    )
    
    if response.status_code != 200:
        cprint(f"获取项目列表失败: {response.status_code} - {response.text}", style="red")
        return None
    
    projects = response.json()
    # 处理不同的响应格式
    if isinstance(projects, dict):
        projects = projects.get('results', projects)
    
    return projects


def get_project_tasks_stats(project_id):
    """获取项目的任务和标注统计信息"""
    all_tasks = []
    page = 1
    page_size = 100  # 每页最多获取100个任务
    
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
                    return None, None, None
                tasks_data = response.json()
                if isinstance(tasks_data, dict):
                    all_tasks = tasks_data.get('results', tasks_data)
                else:
                    all_tasks = tasks_data
                break
            else:
                return None, None, None
        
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
    
    total_tasks = len(all_tasks)
    completed_tasks = 0
    total_annotations = 0
    
    for task in all_tasks:
        annotations = task.get('annotations', [])
        if annotations:
            completed_tasks += 1
            total_annotations += len(annotations)
    
    return total_tasks, completed_tasks, total_annotations


@script.command("list_projects")
@click.option('--limit', default=50, help='限制显示的项目数量')
@click.option('--max-size', default=5, help='最多显示的项目数量')
@click.option('--my-only', default=True, help='只显示属于我的项目')
def list_projects(limit, max_size, my_only):
    """列举当前标注项目和进度"""
    cprint("获取 Label Studio 项目列表...", style="blue")
    
    projects = get_projects()
    if projects is None:
        return
    
    if not projects:
        cprint("没有找到任何项目", style="yellow")
        return
    
    # 如果指定了只显示我的项目，则进行过滤
    if my_only:
        # 使用固定的用户邮箱进行过滤
        current_user_email = "shiluan@lightgogogo.com"
        
        # 过滤项目，只显示当前用户创建的项目
        my_projects = [p for p in projects if p.get('created_by', {}).get('email') == current_user_email]
        projects = my_projects
        
        cprint(f"\n找到 {len(projects)} 个属于我的项目 ({current_user_email}):", style="green")
    else:
        cprint(f"\n找到 {len(projects)} 个项目:", style="green")
    
    # 按创建时间降序排序，显示最新的项目
    try:
        projects.sort(key=lambda x: x.get('created_at', ''), reverse=True)
    except Exception as e:
        cprint(f"⚠️  排序失败，使用原始顺序: {e}", style="yellow")
    
    cprint("=" * 100, style="cyan")
    
    for i, project in enumerate(projects[:max_size]):
        project_id = project['id']
        title = project.get('title', '无标题')
        description = project.get('description', '无描述')
        created_at = project.get('created_at', '')
        created_by = project.get('created_by', {})
        creator_name = f"{created_by.get('first_name', '')} {created_by.get('last_name', '')}".strip()
        creator_email = created_by.get('email', '未知')
        
        # 获取详细的任务统计
        total_tasks, completed_tasks, total_annotations = get_project_tasks_stats(project_id)
        
        if total_tasks is not None:
            completion_rate = (completed_tasks / total_tasks * 100) if total_tasks > 0 else 0
            progress_bar = "█" * int(completion_rate // 5) + "░" * (20 - int(completion_rate // 5))
        else:
            completion_rate = 0
            progress_bar = "░" * 20
            total_tasks = project.get('task_number', 0)
            completed_tasks = 0
            total_annotations = project.get('annotation_number', 0)
        
        cprint(f"项目ID: {project_id}", style="white", end=' ')
        cprint(f"标题: {title}", style="yellow")
        cprint(f"描述: {description}", style="white")
        cprint(f"进度: [{progress_bar}] {completion_rate:.1f}%", style="cyan")
        cprint(f"总任务数/完成数/标注数: {total_tasks}/{completed_tasks}/{total_annotations}", style="white")
        cprint(f"创建时间: {created_at}", style="white")
        cprint(f"项目URL: {LABEL_STUDIO_URL}/projects/{project_id}/", style="blue")
        cprint("-" * 100, style="cyan")


@script.command("delete_project")
@click.argument('project_id', type=int)
@click.option('--force', is_flag=True, help='强制删除，跳过确认')
def delete_project(project_id, force):
    """删除指定的标注项目"""
    
    # 首先获取项目信息
    projects = get_projects()
    if projects is None:
        return
    
    project = None
    for p in projects:
        if p['id'] == project_id:
            project = p
            break
    
    if project is None:
        cprint(f"项目 ID {project_id} 不存在", style="red")
        return
    
    title = project.get('title', '无标题')
    
    # 检查是否有标注数据
    total_tasks, completed_tasks, total_annotations = get_project_tasks_stats(project_id)
    
    if total_annotations and total_annotations > 0:
        cprint(f"\n⚠️  警告: 项目 '{title}' (ID: {project_id}) 包含 {total_annotations} 个标注", style="yellow")
        if not force:
            cprint("该项目已有标注数据，删除将永久丢失这些数据！", style="red")
            confirm = click.confirm("您确定要删除这个项目吗？")
            if not confirm:
                cprint("取消删除操作", style="green")
                return
            
            # 二次确认
            cprint(f"\n最后确认: 请输入项目标题 '{title}' 以确认删除:", style="red")
            user_input = click.prompt("请输入项目标题", type=str)
            if user_input != title:
                cprint("项目标题不匹配，取消删除操作", style="red")
                return
    else:
        cprint(f"\n项目 '{title}' (ID: {project_id}) 没有标注数据", style="green")
        if not force:
            confirm = click.confirm("确定要删除这个项目吗？")
            if not confirm:
                cprint("取消删除操作", style="green")
                return
    
    # 执行删除
    cprint(f"正在删除项目 '{title}' (ID: {project_id})...", style="blue")
    
    response = requests.delete(
        f'{LABEL_STUDIO_URL}/api/projects/{project_id}/',
        headers={'Authorization': f'Token {API_KEY}'}
    )
    
    if response.status_code in [200, 204]:
        cprint(f"✅ 项目 '{title}' (ID: {project_id}) 删除成功", style="green")
    else:
        cprint(f"❌ 删除项目失败: {response.status_code} - {response.text}", style="red")


@script.command("project_info")
@click.argument('project_id', type=int)
def project_info(project_id):
    """显示项目详细信息"""
    
    projects = get_projects()
    if projects is None:
        return
    
    project = None
    for p in projects:
        if p['id'] == project_id:
            project = p
            break
    
    if project is None:
        cprint(f"项目 ID {project_id} 不存在", style="red")
        return
    
    title = project.get('title', '无标题')
    description = project.get('description', '无描述')
    created_at = project.get('created_at', '')
    
    # 获取详细统计
    total_tasks, completed_tasks, total_annotations = get_project_tasks_stats(project_id)
    
    if total_tasks is not None:
        completion_rate = (completed_tasks / total_tasks * 100) if total_tasks > 0 else 0
        progress_bar = "█" * int(completion_rate // 5) + "░" * (20 - int(completion_rate // 5))
    else:
        completion_rate = 0
        progress_bar = "░" * 20
        total_tasks = project.get('task_number', 0)
        completed_tasks = 0
        total_annotations = project.get('annotation_number', 0)
    
    cprint(f"\n项目详细信息:", style="blue")
    cprint("=" * 60, style="cyan")
    cprint(f"项目ID: {project_id}", style="white")
    cprint(f"标题: {title}", style="yellow")
    cprint(f"描述: {description}", style="white")
    cprint(f"项目URL: {LABEL_STUDIO_URL}/projects/{project_id}/", style="blue")
    cprint("\n任务统计:", style="blue")
    cprint(f"  总任务数: {total_tasks}", style="white")
    cprint(f"  已完成任务: {completed_tasks}", style="green")
    cprint(f"  未完成任务: {total_tasks - completed_tasks}", style="yellow")
    cprint(f"  完成率: {completion_rate:.1f}%", style="green")
    cprint(f"  进度条: [{progress_bar}]", style="cyan")
    cprint(f"  总标注数: {total_annotations}", style="white")


def create_project(project_config):
    """
    通用的Label Studio项目创建函数
    
    Args:
        project_config (dict): 项目配置，包含以下字段：
            - title (str): 项目标题
            - description (str): 项目描述
            - label_config (str): Label Studio标注配置XML
            - expert_instruction (str, optional): 专家说明
            - color (str, optional): 项目颜色，默认为"#4CAF50"
    
    Returns:
        int: 创建成功的项目ID，失败返回None
    """
    # 构建项目数据
    project_data = {
        "title": project_config['title'],
        "description": project_config['description'],
        "label_config": project_config['label_config'],
        "expert_instruction": project_config.get('expert_instruction', ''),
        "show_instruction": True,
        "show_skip_button": True,
        "enable_empty_annotation": False,
        "show_annotation_history": True,
        "color": project_config.get('color', '#4CAF50')
    }
    
    # 发送创建请求
    response = requests.post(
        f'{LABEL_STUDIO_URL}/api/projects/',
        headers={'Authorization': f'Token {API_KEY}'},
        json=project_data
    )
    
    if response.status_code == 201:
        project_id = response.json()['id']
        cprint(f"✅ 项目创建成功！项目ID: {project_id}", style="green")
        cprint(f"📋 项目标题: {project_config['title']}", style="white")
        cprint(f"🌐 访问地址: {LABEL_STUDIO_URL}/projects/{project_id}/", style="blue")
        return project_id
    else:
        cprint(f"❌ 项目创建失败: {response.status_code} - {response.text}", style="red")
        return None


def import_tasks_to_project(project_id, data_path):
    """
    通用的任务导入函数
    
    Args:
        project_id (int): Label Studio项目ID
        data_path (str): JSONL格式的数据文件路径
    
    Returns:
        bool: 导入是否成功
    """
    cprint(f"📁 开始从 {data_path} 导入任务到项目 {project_id}", style="blue")
    
    # 读取JSONL数据
    tasks = []
    try:
        with open(data_path, 'r', encoding='utf-8') as f:
            for line in f:
                if line.strip():
                    tasks.append(json.loads(line.strip()))
    except Exception as e:
        cprint(f"❌ 读取数据文件失败: {e}", style="red")
        return False
    
    if not tasks:
        cprint("⚠️  数据文件为空，没有任务需要导入", style="yellow")
        return False
    
    cprint(f"📊 准备导入 {len(tasks)} 个任务", style="white")
    
    # 批量导入任务
    batch_size = 50
    success_count = 0
    total_batches = (len(tasks) + batch_size - 1) // batch_size
    
    for i in tqdm(range(0, len(tasks), batch_size), desc="导入任务进度", total=total_batches):
        batch = tasks[i:i+batch_size]
        
        response = requests.post(
            f'{LABEL_STUDIO_URL}/api/projects/{project_id}/import',
            headers={'Authorization': f'Token {API_KEY}'},
            json=batch
        )
        
        if response.status_code == 201:
            success_count += len(batch)
        else:
            cprint(f"⚠️  批次 {i//batch_size + 1} 导入失败: {response.status_code} - {response.text}", style="yellow")
            continue
    
    if success_count == len(tasks):
        cprint(f"🎉 任务导入完成！成功导入 {success_count}/{len(tasks)} 个任务", style="green")
        return True
    else:
        cprint(f"⚠️  任务导入部分成功：成功导入 {success_count}/{len(tasks)} 个任务", style="yellow")
        return success_count > 0


def export_project_annotations(project_id, output_path=None, export_format='json'):
    """
    通用的标注结果导出函数
    
    Args:
        project_id (int): Label Studio项目ID
        output_path (str, optional): 输出文件路径，如果不指定则返回数据
        export_format (str): 导出格式，支持'json', 'jsonl'
    
    Returns:
        list or bool: 如果指定了output_path返回是否成功，否则返回标注数据列表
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
                    return None if output_path else []
                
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
        return [] if not output_path else True
    
    cprint(f"📊 找到 {len(all_tasks)} 个任务", style="white")
    
    # 过滤有标注的任务并处理数据
    annotated_results = []
    completed_count = 0
    
    for task in all_tasks:
        annotations = task.get('annotations', [])
        
        if annotations:  # 只处理有标注的任务
            completed_count += 1
            
            # 获取任务数据
            task_data = task.get('data', {})
            
            # 获取最新的标注结果 (通常取最后一个)
            latest_annotation = annotations[-1]
            annotation_result = latest_annotation.get('result', [])
            
            # 解析标注结果
            empathy_choice = None
            notes = None
            
            for item in annotation_result:
                if item.get('from_name') == 'empathy_need':
                    empathy_choice = item.get('value', {}).get('choices', [])
                    if empathy_choice:
                        empathy_choice = empathy_choice[0]  # 取第一个选择
                elif item.get('from_name') == 'notes':
                    notes = item.get('value', {}).get('text', [''])
                    if notes:
                        notes = notes[0]  # 取第一个文本
            
            # 将msc_list转换回msc_dict格式（如果需要的话）
            msc_dict = []
            msc_list = task_data.get('msc_list', [])
            for msg in msc_list:
                author = msg.get('author', '')
                text = msg.get('text', '')
                
                msc_dict.append({
                    'from_user': author == 'User',
                    'text': text
                })
            if not msc_dict[-1]['from_user']:
                continue
            
            # 构建导出数据
            export_item = {
                'task_id': task.get('id'),
                'conversation_id': task_data.get('conversation_id', ''),
                'res_value': task_data.get('res_value', ''),
                'info_summary': task_data.get('info_summary', ''),
                'sample_info': task_data.get('sample_info', ''),
                'msc_dict': msc_dict,  # 转换后的对话格式
                'msc_list': msc_list,  # 原始Label Studio格式
                'annotation': {
                    'empathy_need': empathy_choice,  # 标注结果：need_empathy 或 no_empathy
                    'notes': notes,  # 备注
                    'annotated_at': latest_annotation.get('created_at'),
                    'annotated_by': latest_annotation.get('created_by', {}).get('email', '')
                }
            }
            
            annotated_results.append(export_item)
    
    cprint(f"📈 共有 {completed_count} 个任务已完成标注", style="green")
    
    # 如果不指定输出路径，直接返回数据
    if not output_path:
        return annotated_results
    
    # 保存到文件
    try:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            if export_format.lower() == 'jsonl':
                # JSONL格式：每行一个JSON对象
                for item in annotated_results:
                    f.write(json.dumps(item, ensure_ascii=False) + '\n')
            else:
                # JSON格式：整个数组
                json.dump(annotated_results, f, ensure_ascii=False, indent=2)
        
        cprint(f"✅ 标注结果已导出到: {output_path}", style="green")
        cprint(f"📊 导出了 {len(annotated_results)} 条已标注的数据", style="white")
        return True
        
    except Exception as e:
        cprint(f"❌ 保存文件失败: {e}", style="red")
        return False


if __name__ == "__main__":
    script()
