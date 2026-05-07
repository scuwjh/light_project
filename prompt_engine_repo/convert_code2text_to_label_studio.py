#!/usr/bin/env python3
"""
将 stat_code2text_items.jsonl 转换为 Label Studio 可导入格式
标注部分只需要一个"备注说明"的输入框
非User的消息设置为Advisor
"""
import os
import json
import argparse
import requests
from tqdm import tqdm


# Label Studio 配置
LABEL_STUDIO_URL = 'http://192.168.12.228:8080'
API_KEY = 'e92459cdd68d7f0433082ba21210f0f2809126dd'


# Label Studio 标注配置 - 对话展示 + 备注说明输入框
LABEL_CONFIG = """
<View>
  <Header value="对话内容" />
  <Paragraphs name="conversation" value="$msc_list" layout="dialogue" nameKey="author" textKey="text" />

  <Header value="模型输出候选" />
  <Text name="output_text" value="$output_display" />

  <Header value="备注说明" />
  <TextArea name="notes" toName="conversation"
            placeholder="请输入备注说明..."
            maxSubmissions="1"
            editable="true"
            rows="4" />
</View>
"""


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


def convert_jsonl_to_label_studio_format(input_path, output_path):
    """
    将原始JSONL数据转换为Label Studio可导入的格式

    Args:
        input_path: 输入的JSONL文件路径
        output_path: 输出的JSONL文件路径

    Returns:
        int: 转换的任务数量
    """
    tasks = []

    with open(input_path, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            if not line.strip():
                continue

            try:
                data = json.loads(line.strip())
            except json.JSONDecodeError as e:
                cprint(f"⚠️  第 {line_num} 行 JSON 解析失败: {e}", style="yellow")
                continue

            # 转换 msc_dict 为 Label Studio 对话格式
            msc_list = []
            msc_dict = data.get('msc_dict', [])

            for msg in msc_dict:
                from_user = msg.get('from_user', False)
                text = msg.get('text', '')

                msc_list.append({
                    'author': 'User' if from_user else 'Advisor',
                    'text': text
                })

            # 处理 output 列表，合并为显示文本
            output_list = data.get('output', [])
            output_display = '\n\n'.join([f"[{i+1}] {item}" for i, item in enumerate(output_list)])

            # 构建 Label Studio 任务格式
            task = {
                'data': {
                    'msc_list': msc_list,
                    'output_display': output_display,
                    'order_id': data.get('order_id', ''),
                    'original_output': output_list,  # 保留原始输出列表
                }
            }

            tasks.append(task)

    # 保存转换后的数据
    with open(output_path, 'w', encoding='utf-8') as f:
        for task in tasks:
            f.write(json.dumps(task, ensure_ascii=False) + '\n')

    return len(tasks)


def create_project(project_config):
    """创建 Label Studio 项目"""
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


def main():
    parser = argparse.ArgumentParser(description='将 stat_code2text_items.jsonl 转换为 Label Studio 格式并导入')
    parser.add_argument('--input', '-i',
                        default=os.path.expanduser('~/wjh_project/user_profile/user-profile/data/stat_code2text_items.jsonl'),
                        help='输入的JSONL文件路径')
    parser.add_argument('--output', '-o',
                        default='./code2text_label_studio_tasks.jsonl',
                        help='输出的Label Studio格式JSONL文件路径')
    parser.add_argument('--title', '-t',
                        default='Code2Text 对话标注',
                        help='项目标题')
    parser.add_argument('--description', '-d',
                        default='对话数据标注任务，请查看对话内容和模型输出，填写备注说明',
                        help='项目描述')
    parser.add_argument('--convert-only', action='store_true',
                        help='仅转换数据，不创建项目和导入')

    args = parser.parse_args()

    cprint(f"📁 输入文件: {args.input}", style="blue")
    cprint(f"📁 输出文件: {args.output}", style="blue")

    if not os.path.exists(args.input):
        cprint(f"❌ 输入文件不存在: {args.input}", style="red")
        return

    # 转换数据
    cprint("📝 正在转换数据格式...", style="blue")
    count = convert_jsonl_to_label_studio_format(args.input, args.output)
    cprint(f"✅ 转换完成！共转换 {count} 条数据", style="green")
    cprint(f"📋 输出文件: {args.output}", style="white")

    if args.convert_only:
        return

    # 创建项目
    cprint("\n🚀 开始创建 Label Studio 项目...", style="blue")
    project_config = {
        'title': args.title,
        'description': args.description,
        'label_config': LABEL_CONFIG,
        'expert_instruction': '请查看对话内容和模型输出候选，在备注说明中填写您的评价或意见。',
        'color': '#2196F3'
    }

    project_id = create_project(project_config)
    if project_id is None:
        cprint("❌ 项目创建失败", style="red")
        return

    # 读取转换后的数据并导入
    cprint("📥 正在导入任务...", style="blue")

    tasks = []
    with open(args.output, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                task_data = json.loads(line.strip())
                tasks.append(task_data['data'])  # 只取 data 部分

    # 批量导入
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
            cprint(f"⚠️  批次 {i//batch_size + 1} 导入失败: {response.status_code}", style="yellow")

    cprint(f"\n🎉 完成！", style="green")
    cprint(f"📊 成功导入 {success_count}/{len(tasks)} 条数据", style="white")
    cprint(f"🌐 项目地址: {LABEL_STUDIO_URL}/projects/{project_id}/", style="blue")


if __name__ == "__main__":
    main()
